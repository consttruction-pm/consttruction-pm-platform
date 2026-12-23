"""Project administration preferences, dictionaries and their audit trail.

Administration facts are project-scoped: one revision-guarded preference record
per project and a code-namespaced dictionary whose entries carry their own
revision. Every accepted write appends an immutable audit event and creates are
idempotent. Role grants are not stored here; they are read from the single
authorization policy so the administration screen cannot drift from enforcement.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from itertools import takewhile
from typing import Any, Protocol

# The Exception Site List rules live in their own module so the tab's stored rows and the
# launch check read the same printed page (ch. 12 printed p. 4, ch. 14 printed p. 62).
from .p6_data_limits import (
    DATA_LIMIT_KINDS,
    DATA_LIMIT_RANGES,
    DataLimits,
)
from .p6_id_lengths import ID_LENGTH_KINDS, IdLengths
from .p6_earned_value_defaults import EarnedValueDefaults
from .p6_summarize_periods import SummarizePeriods
from .p6_time_periods import (
    TIME_PERIOD_ABBREVIATION_KINDS,
    TIME_PERIOD_ABBREVIATION_MAX,
    TIME_PERIOD_KINDS,
    TIME_PERIOD_RANGES,
    TimePeriods,
)
from .exception_sites import (
    ExceptionSite,
    parse_exception_sites,
    sites_from_json,
    sites_to_json,
)

# G57530-01 §5 p.45: the WBS category has one administrative name and the
# guide's default is "Project Phase".
WBS_CATEGORY_DEFAULT_NAME = "Project Phase"

# ch. 14 printed p. 108 spells the URL the field ships with, verbatim: "By default, the P6
# Professional Online Help URL field is populated with the version hosted by Oracle,
# http://docs.oracle.com/cd/E63417_01_01/client_help/." It is kept as one constant so the
# Python default, both DDLs and the SQLite converge pass cannot drift from the printed page.
ONLINE_HELP_DEFAULT_URL = "http://docs.oracle.com/cd/E63417_01_01/client_help/"

PREFERENCE_DEFAULTS = {
    "currency": "USD",
    "unit_of_measure": "day",
    "date_display": "gregorian",
    "decimal_places": 2,
    "fiscal_year_start_month": 1,
    "wbs_category_name": WBS_CATEGORY_DEFAULT_NAME,
    # G57535-02 ch.14 printed p.72 is the only page that prints a starting value for a
    # General/Options control at all: "The Enable password policy checkbox is marked by
    # default… password limitations are not put into effect until this checkbox is
    # marked. If this checkbox is not marked, passwords can be up to 20 characters in
    # length, according to the original password policy." So a project whose
    # administrator never opened the dialog ships with the 8-character/alpha+numeric
    # rule of G57530-01 p.59 in force, and clearing the box is the deliberate act that
    # relaxes it to 1-20 (Decision Register D-605 row 2).
    "password_policy_enabled": True,
    # G57535-02 ch.12 printed p.5 and ch.14 printed p.72 (General tab - Admin
    # Preference dialog box). Help prints what each control does but prints no
    # starting value for any of them, so an unset General tab keeps the product's
    # own behaviour until the administrator types one (Decision Register D-601).
    "code_separator": "",
    "week_start_day": "",
    "default_activity_duration": "",
    # ch. 12 printed p. 3 / ch. 14 printed p. 108 record the seven types as what
    # Oracle recommends an administrator enter, not as a shipped value, so an unset
    # field blocks nothing here and the recommendation is the field's hint.
    "invalid_document_types": "",
    # Options tab, Online Help section. Unlike every other General/Options control, this
    # one prints a shipped value: ch. 14 printed p. 108 — "By default, the P6 Professional
    # Online Help URL field is populated with the version hosted by Oracle,
    # http://docs.oracle.com/cd/E63417_01_01/client_help/." — and ch. 12 printed p. 8 gives
    # the cleared state its printed meaning: "Remove the URL to disable the Online Help
    # option from the Help menu for all users. Users will only be able to access the local
    # version of the help." So the URL arrives filled in and blanking it is the
    # administrator's deliberate act (Decision Register D-611).
    "online_help_url": ONLINE_HELP_DEFAULT_URL,
    # The checkbox beside it prints the opposite starting state, in the same words on both
    # pages: "The Always launch Online Help for the F1 shortcut key and context-sensitive
    # help option is not selected by default. By default, local help will launch when you
    # use the F1 key and help shortcut icons" (ch. 14 printed p. 108, ch. 12 printed p. 8).
    "online_help_f1_enabled": False,
    # Industry tab. Neither ch. 12 printed p. 9 nor ch. 14 printed p. 91 prints a starting
    # industry: "After installing P6 Professional, you must set the industry type" is a
    # first-run instruction, not a shipped value, so an unset row stays empty and derives
    # nothing (D-612).
    "industry_type": "",
}

# ch.14 printed p.72: "Starting Day of Week: The first day of the week for global,
# project, and resource calendars. You can select a new weekday." Seven weekdays,
# keyed the way the product's other weekday keys are keyed.
WEEK_START_DAYS = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)

# G57535-02 ch. 14 printed p. 91 (Industry tab - Admin Preferences dialog box) names the
# four choices and says the choice "causes the application to use terminology and default
# settings for calculations that most closely align with the selected industry"; ch. 12
# printed p. 9 prints the procedure and the table that spells the two effects this product
# can carry, and p. 10 repeats it. The p. 9 row "High-Technology, Manufacturing" and the
# p. 10/p. 91 row "High-Technology, Manufacturing, and Others" are one choice; the
# dialog's own field definition (p. 91) is the longer name. Keys follow the product's
# other enum spellings.
INDUSTRY_TYPES = (
    "engineering_construction",
    "government_aerospace_defense",
    "high_technology_manufacturing_others",
    "utilities_oil_gas",
)
# The two columns of the p. 9 table, in its order: terminology examples and the default
# startup window. No printed page gives an industry any other effect, so nothing beyond
# these two values is derived (D-612).
INDUSTRY_EFFECTS = {
    "engineering_construction": ("budgeted", "activities"),
    "government_aerospace_defense": ("planned", "projects"),
    "high_technology_manufacturing_others": ("planned", "projects"),
    "utilities_oil_gas": ("budgeted", "projects"),
}
# The first column of that same p. 9 table, split into the three labels it prints. Two rows
# read "Budgeted Units Budgeted Cost Original Duration" and two read "Planned Units Planned
# Cost Planned Duration", so the spellings are keyed on the derived terminology and not on the
# industry: utilities_oil_gas is budgeted although its window is Projects. This is the whole
# terminology vocabulary of the printed page; a caption the page never prints for a field is
# left to the surface that owns it, and nothing here renames a stored field (D-612, D-615).
INDUSTRY_TERMINOLOGY_LABELS = {
    "budgeted": {
        "units": "Budgeted Units",
        "cost": "Budgeted Cost",
        "duration": "Original Duration",
    },
    "planned": {
        "units": "Planned Units",
        "cost": "Planned Cost",
        "duration": "Planned Duration",
    },
}

# ch.12 printed p.5: "type a default activity duration in minutes, hours, days,
# weeks, months, or years" — the six units the product already spells m, h, d, w,
# mo, y (RATE_UNITS), so a stored duration is "<count><unit>".
ACTIVITY_DURATION_UNITS = ("m", "h", "d", "w", "mo", "y")


def split_activity_duration(value: object) -> tuple[str, str] | None:
    """Split a stored General-tab default duration into (count, unit).

    ch.12 printed p.5 types the default "in minutes, hours, days, weeks, months,
    or years" and its note makes it the duration of activities added after the
    change, so a consumer needs the count and the unit separately. ``None`` means
    there is nothing to apply: the empty string the field stores while unset
    (D-601), and any value the General tab would not have accepted, both leave the
    caller's own behaviour untouched rather than guessing a duration.
    """
    if not isinstance(value, str) or value == "":
        return None
    digits = "".join(takewhile(str.isdigit, value))
    unit = value[len(digits):]
    if not digits or unit not in ACTIVITY_DURATION_UNITS:
        return None
    return digits, unit


# ch. 12 printed p. 3 and ch. 14 printed p. 108 name the same Options-tab field:
# "Invalid document types: Provide a comma-separated list of file types P6
# Professional should not accept for upload of documents. Oracle recommends that at
# least the default values of .exe, .com, .bat, .cmd, .vbs, .js, and .msi should be
# entered in this field." Those seven are printed as Oracle's recommendation for what
# an administrator should enter, not as a value the dialog ships filled in, so the
# stored field starts empty (D-601) and the list is what the field offers as its hint.
RECOMMENDED_INVALID_DOCUMENT_TYPES = (
    ".exe",
    ".com",
    ".bat",
    ".cmd",
    ".vbs",
    ".js",
    ".msi",
)

# The printed list uses one shape per entry: a dot and the type, with a space after
# each comma. The dot-and-length rule is the one document_storage.py already holds for
# a server-derived extension, so a stored type and a derived one are comparable.
_INVALID_DOCUMENT_TYPE = re.compile(r"^\.[a-z0-9]{1,8}$")

# document_storage.py maps image/jpeg onto the shorter of the two spellings, so an
# administrator who types .jpeg means the type the product stores as .jpg.
_DOCUMENT_TYPE_ALIASES = {".jpeg": ".jpg"}


def parse_invalid_document_types(value: object) -> frozenset[str] | None:
    """Split the stored "Invalid document types" list into comparable extensions.

    An empty field is an empty set: nothing is blocked and the shipped accept-list
    decides on its own (ch. 12 printed p. 3 records the field as the administrator's
    list, and D-601 keeps an unset General/Options value inert). ``None`` means the
    stored text is not a list the field would have accepted, so a caller blocks
    nothing rather than guessing which entry was meant.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text == "":
        return frozenset()
    types: set[str] = set()
    for entry in text.split(","):
        candidate = entry.strip().lower()
        if not _INVALID_DOCUMENT_TYPE.match(candidate):
            return None
        types.add(_DOCUMENT_TYPE_ALIASES.get(candidate, candidate))
    return frozenset(types)


def online_help_available(value: object) -> bool:
    """Whether the stored URL leaves the printed Online Help option on.

    ch. 14 printed p. 108: "If the P6 Professional Online Help URL field is blank, the
    Online Help option on the Help menu is disabled for all users", and the same page says
    the F1 option "is disabled and local help will always launch" in that state. Blank
    means blank - the route trims every typed field, so a value of spaces is the same
    decision as an empty one. This is the only derivation the page asks for; the field
    itself is stored exactly as the administrator typed it.
    """

    return isinstance(value, str) and bool(value.strip())


DATE_DISPLAY_VALUES = ("gregorian", "jalali")

DICTIONARY_CODES = (
    "baseline_type",
    "cost_category",
    "risk_category",
    "issue_type",
    "document_type",
    "document_status",
    "expense_category",
    "notebook_topic",
    "unit_of_measure",
    "wbs_category",
)

# G57530-01 §5 (printed pp.43-51) enumerates the tabs of the Admin Categories
# dialog and the commands each tab offers. ``ordering`` is Shift Up/Down,
# ``hierarchy`` adds Shift Right (demote) and Shift Left (promote), and
# ``renameable_category`` marks the WBS Category tab, whose own name is editable
# while its values and their assignments stay unchanged (p.45). ``cost_category``
# and ``issue_type`` are CUBI dictionaries that predate this crosswalk; they stay
# available and follow the guide's tabs.
ADMIN_CATEGORY_TABS: tuple[dict[str, object], ...] = (
    {
        "code": "baseline_type",
        "en": "Baseline Types",
        "fa": "انواع خط‌مبنا",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "expense_category",
        "en": "Expense Categories",
        "fa": "دسته‌های هزینه",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "wbs_category",
        "en": "WBS Category",
        "fa": "دستهٔ WBS",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "renameable_category": True,
    },
    {
        "code": "document_type",
        "en": "Document Categories",
        "fa": "دسته‌های سند",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "document_status",
        "en": "Document Status",
        "fa": "وضعیت سند",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "risk_category",
        "en": "Risk Categories",
        "fa": "دسته‌های ریسک",
        "ordering": True,
        "hierarchy": True,
        "create": True,
        "rename": True,
        "delete": True,
        "cascade_delete": True,
    },
    {
        "code": "notebook_topic",
        "en": "Notebook Topics",
        "fa": "موضوعات دفترچه",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "attributes": ("eps", "project", "wbs", "activity"),
    },
    {
        "code": "unit_of_measure",
        "en": "Units of Measure",
        "fa": "واحدهای اندازه‌گیری",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "in_use_confirm": True,
    },
    {
        "code": "cost_category",
        "en": "Cost Categories",
        "fa": "دسته‌های هزینه ساخت",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "issue_type",
        "en": "Issue Types",
        "fa": "انواع مسئله",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
)

CATEGORY_TAB_CODES = tuple(str(tab["code"]) for tab in ADMIN_CATEGORY_TABS)

CATEGORY_TAB_BY_CODE: dict[str, dict[str, object]] = {
    str(tab["code"]): tab for tab in ADMIN_CATEGORY_TABS
}

HIERARCHICAL_DICTIONARY_CODES = tuple(
    str(code) for code in CATEGORY_TAB_CODES
    if CATEGORY_TAB_BY_CODE[str(code)].get("hierarchy")
)

# Notebook Topics carry one boolean per view the guide lists (p.50: "Mark the
# checkbox in the appropriate column to make the new notebook available in EPS,
# Project, WBS, or Activity views").
ENTRY_ATTRIBUTE_SCHEMA: dict[str, tuple[str, ...]] = {
    "notebook_topic": ("eps", "project", "wbs", "activity"),
}

CATEGORY_MOVE_DIRECTIONS = ("up", "down", "right", "left")

MAX_CATEGORY_DEPTH = 8


def _check_parent(
    entries: "tuple[DictionaryEntry, ...]",
    dictionary_code: str,
    entry_id: str,
    parent_entry_id: str | None,
) -> None:
    """Enforce the Admin Categories hierarchy rules for one parent change.

    ``entries`` is the current sibling set of the same dictionary. A parent must
    exist, the dictionary must be one the guide gives hierarchy to, the chain
    must stay acyclic and within ``MAX_CATEGORY_DEPTH``.
    """
    if parent_entry_id is None:
        return
    if dictionary_code not in HIERARCHICAL_DICTIONARY_CODES:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_HIERARCHICAL")
    by_id = {entry.entry_id: entry for entry in entries}
    if parent_entry_id not in by_id:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_NOT_FOUND")
    if parent_entry_id == entry_id:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_IS_SELF")
    depth = 1
    cursor: str | None = parent_entry_id
    seen: set[str] = set()
    while cursor is not None:
        if cursor == entry_id or cursor in seen:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_CYCLE")
        seen.add(cursor)
        parent = by_id.get(cursor)
        cursor = parent.parent_entry_id if parent is not None else None
        depth += 1
    if depth > MAX_CATEGORY_DEPTH:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_TOO_DEEP")


def _attribute_names(dictionary_code: str) -> tuple[str, ...]:
    return ENTRY_ATTRIBUTE_SCHEMA.get(dictionary_code, ())


def _dump_attributes(attributes: object) -> str:
    return json.dumps(dict(attributes or {}), sort_keys=True)


def _load_attributes(raw: object) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    try:
        decoded = json.loads(str(raw))
    except (TypeError, ValueError):
        return {}
    return decoded if isinstance(decoded, dict) else {}



def _normalize_attributes(
    dictionary_code: str, attributes: object
) -> dict[str, bool]:
    """Validate per-code attributes into a complete ``{name: bool}`` mapping."""
    names = _attribute_names(dictionary_code)
    if attributes is None:
        return {name: False for name in names}
    if not isinstance(attributes, dict):
        raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
    unknown = set(attributes) - set(names)
    if unknown:
        raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
    resolved: dict[str, bool] = {}
    for name in names:
        value = attributes.get(name, False)
        if not isinstance(value, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
        resolved[name] = value
    return resolved



class AdministrationPersistenceError(ValueError):
    """Raised when an administration fact violates its contract."""


class AdministrationRevisionConflict(AdministrationPersistenceError):
    """Raised when a write carries a stale record revision."""


class AdministrationIdempotencyReuse(AdministrationPersistenceError):
    """Raised when an idempotency key is reused for different content."""


def _required_text(value: object, code: str, maximum: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AdministrationPersistenceError(code)
    if len(value) > maximum:
        raise AdministrationPersistenceError(code)
    return value.strip()


def _iso(occurred_at: datetime) -> str:
    if not isinstance(occurred_at, datetime) or occurred_at.tzinfo is None:
        raise AdministrationPersistenceError("INVALID_ADMIN_OCCURRED_AT")
    return occurred_at.isoformat()


def _actor(actor_id: str) -> str:
    return _required_text(actor_id, "INVALID_ADMIN_ACTOR")


@dataclass(frozen=True)
class AdministrationPreferences:
    tenant_id: str
    project_id: str
    currency: str = PREFERENCE_DEFAULTS["currency"]
    unit_of_measure: str = PREFERENCE_DEFAULTS["unit_of_measure"]
    date_display: str = PREFERENCE_DEFAULTS["date_display"]
    decimal_places: int = PREFERENCE_DEFAULTS["decimal_places"]
    fiscal_year_start_month: int = PREFERENCE_DEFAULTS["fiscal_year_start_month"]
    wbs_category_name: str = PREFERENCE_DEFAULTS["wbs_category_name"]
    view_currency: str = ""
    password_policy_enabled: bool = PREFERENCE_DEFAULTS["password_policy_enabled"]
    # General tab of Admin Preferences (ch.12 printed p.5, ch.14 printed p.72).
    code_separator: str = PREFERENCE_DEFAULTS["code_separator"]
    week_start_day: str = PREFERENCE_DEFAULTS["week_start_day"]
    default_activity_duration: str = PREFERENCE_DEFAULTS["default_activity_duration"]
    # Options tab, Document Security section: the administrator's own list of file
    # types an upload must not accept (ch. 12 printed p. 3, ch. 14 printed p. 108).
    invalid_document_types: str = PREFERENCE_DEFAULTS["invalid_document_types"]
    # The Exception Site List of the same tab (ch. 12 printed p. 4, ch. 14 printed
    # p. 62): one row per template with the "launchable" checkbox beside it, kept in
    # list order because the printed list is sortable. An empty list launches nothing.
    exception_sites: tuple[ExceptionSite, ...] = ()
    # G57530-01 §4 p. 39: the ID Lengths tab of the same dialog sets the maximum
    # characters per code. One JSON cell keeps the six fields beside the record
    # instead of widening the table for six integers.
    id_lengths: IdLengths = field(default_factory=IdLengths.defaults)
    # G57530-01 §4 pp. 38-39: the Data Limits tab of the same dialog caps the levels
    # a hierarchy may reach and the codes and baselines a project may hold.
    data_limits: DataLimits = field(default_factory=DataLimits.defaults)
    # G57530-01 §4 p. 39: the Time Periods tab of the same dialog holds the
    # conversion factors and the checkbox that lets an assigned calendar override
    # them. One JSON cell again, for the same reason as the two tabs above it.
    time_periods: TimePeriods = field(default_factory=TimePeriods.defaults)
    # Options tab, Online Help section (ch. 12 printed p. 8, ch. 14 printed p. 108). The
    # stored value is what the administrator typed; an empty string is a real state, not a
    # missing one, because a removed URL is how the Help menu's Online Help option is turned
    # off for every user.
    online_help_url: str = PREFERENCE_DEFAULTS["online_help_url"]
    online_help_f1_enabled: bool = PREFERENCE_DEFAULTS["online_help_f1_enabled"]
    # Industry tab (ch. 12 printed p. 9, ch. 14 printed p. 91): one of the four printed
    # keys, or "" while the administrator has not chosen. The choice itself is stored; its
    # printed terminology and startup window are derived in the DTO, never stored twice.
    industry_type: str = PREFERENCE_DEFAULTS["industry_type"]
    # Options tab, "Select summarization periods" section (ch. 11 printed p. 9 of 31, ch. 12
    # printed p. 7 of 49, ch. 14 printed p. 108 of 187): the two checkboxes and the two
    # interval fields that decide which resource spreads the next summarization run stores.
    # One JSON cell, for the same reason as the three tabs above it. Before this field the
    # section had no storage at all, which summarize.py stated in its own catalogue
    # ("Admin > Preferences summarization periods are not stored by this build").
    summarize_periods: SummarizePeriods = field(default_factory=SummarizePeriods.defaults)
    # Earned Value tab, the three sections ch. 14 printed p. 57 lists (ch. 12 printed
    # p. 7 of 49 carries the same dialog). Each is a default under the answer a lower
    # level gives, which is why the record holds the technique the tab prints rather than
    # a copy of a WBS or project setting. One JSON cell again, for the same reason as the
    # four tabs above it.
    earned_value: EarnedValueDefaults = field(default_factory=EarnedValueDefaults.defaults)
    revision: int = 0
    updated_at: str | None = None
    updated_by: str | None = None
    # Whether a row was actually read. ``read_preferences`` answers a project that never saved with a record
    # of shipped defaults, which is the right DTO and the wrong premise: construction code has to know that
    # nobody chose these values, or the application-wide fallback of ``administration_scope`` could not tell
    # "unset" from "saved as the defaults". The stores set it; a hand-built record keeps it False.
    row_present: bool = False

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        currency = _required_text(self.currency, "INVALID_ADMIN_CURRENCY", 3)
        if len(currency) != 3 or not currency.isalpha() or not currency.isupper():
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY")
        # §6 pp.52-53 keeps a second currency choice beside the base one: the
        # view currency only changes how amounts display. An empty value means
        # "display in the base currency", which is the shipped default.
        if not isinstance(self.view_currency, str) or self.view_currency != (
            self.view_currency.strip()
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_VIEW_CURRENCY")
        if self.view_currency:
            view = self.view_currency
            if (
                len(view) != CURRENCY_ID_LENGTH
                or not view.isalpha()
                or not view.isupper()
            ):
                raise AdministrationPersistenceError("INVALID_ADMIN_VIEW_CURRENCY")
        _required_text(self.unit_of_measure, "INVALID_ADMIN_UNIT", 20)
        if self.date_display not in DATE_DISPLAY_VALUES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DATE_DISPLAY")
        if isinstance(self.decimal_places, bool) or not isinstance(
            self.decimal_places, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_DECIMAL_PLACES")
        if not 0 <= self.decimal_places <= 4:
            raise AdministrationPersistenceError("INVALID_ADMIN_DECIMAL_PLACES")
        if isinstance(self.fiscal_year_start_month, bool) or not isinstance(
            self.fiscal_year_start_month, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_FISCAL_MONTH")
        if not 1 <= self.fiscal_year_start_month <= 12:
            raise AdministrationPersistenceError("INVALID_ADMIN_FISCAL_MONTH")
        _required_text(self.wbs_category_name, "INVALID_ADMIN_WBS_CATEGORY", 80)
        # Stored as 0/1 in both engines and accepted as a real boolean here, so a
        # payload cannot smuggle a truthy string into the policy flag (p. 59).
        if not isinstance(self.password_policy_enabled, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_PASSWORD_POLICY")
        # p.5 step 2 types "a new code separator character", so one character is the
        # whole field; it has to be something a code can be split on, which rules out
        # the blank and any space the code itself carries. Empty means the
        # administrator has not set one (D-601).
        if not isinstance(self.code_separator, str) or len(self.code_separator) > 1:
            raise AdministrationPersistenceError("INVALID_ADMIN_CODE_SEPARATOR")
        if self.code_separator and (
            self.code_separator.isspace()
            or not self.code_separator.isprintable()
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_CODE_SEPARATOR")
        # p.5 step 3 selects a weekday, and the same page's note says the choice
        # applies to all global, project, and resource calendars.
        if self.week_start_day not in WEEK_START_DAYS + ("",):
            raise AdministrationPersistenceError("INVALID_ADMIN_WEEK_START_DAY")
        duration = self.default_activity_duration
        if not isinstance(duration, str):
            raise AdministrationPersistenceError("INVALID_ADMIN_ACTIVITY_DURATION")
        if duration != "" and split_activity_duration(duration) is None:
            # p.5 step 3 types a duration "in minutes, hours, days, weeks, months, or
            # years", so the stored form is a whole count and one of those six units.
            raise AdministrationPersistenceError("INVALID_ADMIN_ACTIVITY_DURATION")
        # p. 3 step 2 types "a comma-separated list of file types", and every printed
        # example is a dot plus the type, so an entry the upload path could never
        # compare against is refused instead of stored and silently ignored.
        if parse_invalid_document_types(self.invalid_document_types) is None:
            raise AdministrationPersistenceError("INVALID_ADMIN_DOCUMENT_TYPES")
        # ch. 12 printed p. 4 gives the list two hard rules - a template begins with one
        # of the six printed protocols and carries no space ("use %20 in place of a
        # space") - so a row that breaks them is refused on save instead of stored as a
        # template that could never match a site.
        if parse_exception_sites(self.exception_sites) is None:
            raise AdministrationPersistenceError("INVALID_ADMIN_SITE_TEMPLATE")
        # p. 39 gives the range the tab accepts; a value outside it never reaches
        # the row, so the write paths can trust what they read.
        for kind in ID_LENGTH_KINDS:
            value = getattr(self.id_lengths, kind)
            if isinstance(value, bool) or not isinstance(value, int):
                raise AdministrationPersistenceError("INVALID_ADMIN_ID_LENGTH")
            if not 1 <= value <= 40:
                raise AdministrationPersistenceError("ADMIN_ID_LENGTH_OUT_OF_RANGE")
        # p. 38-39 give each field its own range; baselines_per_project is the one
        # field with no upper bound, so an unset ceiling is legal only there.
        for kind in DATA_LIMIT_KINDS:
            value = getattr(self.data_limits, kind)
            if value is None:
                if DATA_LIMIT_RANGES[kind][1] is not None:
                    raise AdministrationPersistenceError("INVALID_ADMIN_DATA_LIMIT")
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                raise AdministrationPersistenceError("INVALID_ADMIN_DATA_LIMIT")
            minimum, maximum = DATA_LIMIT_RANGES[kind]
            if value < minimum or (maximum is not None and value > maximum):
                raise AdministrationPersistenceError("ADMIN_DATA_LIMIT_OUT_OF_RANGE")
        # p. 39 puts four conversion factors on the Time Periods tab and G57535-02
        # p. 607 gives each its own range; the checkbox is a real boolean.
        for kind in TIME_PERIOD_KINDS:
            value = getattr(self.time_periods, kind)
            if isinstance(value, bool) or not isinstance(value, int):
                raise AdministrationPersistenceError("INVALID_ADMIN_TIME_PERIOD_HOURS")
            minimum, maximum = TIME_PERIOD_RANGES[kind]
            if value < minimum or value > maximum:
                raise AdministrationPersistenceError(
                    "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"
                )
        if not isinstance(self.time_periods.use_assigned_calendar_hours, bool):
            raise AdministrationPersistenceError(
                "INVALID_ADMIN_USE_ASSIGNED_CALENDAR_HOURS"
            )
        for kind in TIME_PERIOD_ABBREVIATION_KINDS:
            value = getattr(self.time_periods, kind)
            if (
                not isinstance(value, str)
                or len(value) > TIME_PERIOD_ABBREVIATION_MAX
                or any(ord(character) < 32 for character in value)
            ):
                raise AdministrationPersistenceError(
                    "INVALID_ADMIN_TIME_PERIOD_ABBREVIATION"
                )
        # The URL is typed, not picked, and no printed page gives it a format rule the way
        # ch. 12 printed p. 4 gives the site templates six protocols - so nothing here
        # invents one. What the pages do print is the shape of the value: text the route has
        # trimmed, and a boolean the dialog marks.
        if not isinstance(self.online_help_url, str) or self.online_help_url != (
            self.online_help_url.strip()
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_ONLINE_HELP")
        if not isinstance(self.online_help_f1_enabled, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_ONLINE_HELP")
        # ch. 14 printed p. 108 makes the checkbox unreachable once the URL is blank: "If
        # the P6 Professional Online Help URL field is blank, this option is disabled and
        # local help will always launch." A row that both clears the URL and marks the
        # checkbox describes a dialog that cannot be shown, so it is refused on save the way
        # a broken site template is refused, rather than quietly unmarked for the
        # administrator (D-606 precedent).
        if self.online_help_f1_enabled and not online_help_available(
            self.online_help_url
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_ONLINE_HELP")
        # ch. 14 printed p. 91 lists the four choices of the Industry tab. p. 9's "you
        # must set the industry type" is a first-run instruction, not a starting value,
        # so "" is a legal stored state; a value outside the four is refused rather than
        # normalised (D-612).
        if self.industry_type not in INDUSTRY_TYPES + ("",):
            raise AdministrationPersistenceError("INVALID_ADMIN_INDUSTRY_TYPE")
        # The "Select summarization periods" section of the Options tab validates its own
        # four fields (two checkboxes, two intervals). Its error is left to propagate rather
        # than collapsed into AdministrationPersistenceError: it is a ValueError, so every
        # caller's generic handling still holds, while the preferences route answers with the
        # printed label of the exact control that was refused.
        self.summarize_periods.validate()
        self.earned_value.validate()
        if not isinstance(self.revision, int) or self.revision < 0:
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")

    def as_dict(self) -> dict[str, Any]:
        # The p. 9 table is the whole mapping; an unset choice derives nothing rather than
        # inventing a default industry (D-612).
        effects = INDUSTRY_EFFECTS.get(self.industry_type)
        return {
            "currency": self.currency,
            "unit_of_measure": self.unit_of_measure,
            "date_display": self.date_display,
            "decimal_places": self.decimal_places,
            "fiscal_year_start_month": self.fiscal_year_start_month,
            "wbs_category_name": self.wbs_category_name,
            "view_currency": self.view_currency,
            "password_policy_enabled": self.password_policy_enabled,
            "code_separator": self.code_separator,
            "week_start_day": self.week_start_day,
            "default_activity_duration": self.default_activity_duration,
            "invalid_document_types": self.invalid_document_types,
            # The DTO carries the normalized rows, so a client reads back exactly the
            # template the store keeps and the checkbox state printed for it.
            "exception_sites": [
                site.as_dict()
                for site in (parse_exception_sites(self.exception_sites) or ())
            ],
            "id_lengths": self.id_lengths.as_dict(),
            "data_limits": self.data_limits.as_dict(),
            "time_periods": self.time_periods.as_dict(),
            # The section's four controls, under the storage keys the dialog sends and reads.
            # The modes ride beside them as the derived list of spread kinds the next
            # summarization run may write, so the Tools ▸ Summarize dialog states the rule
            # without re-deriving it from two checkboxes.
            "summarize_periods": self.summarize_periods.as_dict(),
            "summarize_periods_modes": list(self.summarize_periods.modes()),
            "earned_value": self.earned_value.as_dict(),
            # The dialog prints the wording ch. 14 printed p. 57 prints rather than a
            # second copy of the labels, the same way the summarization section answers
            # its derived mode list from the record.
            "earned_value_labels": self.earned_value.labels(),
            "online_help_url": self.online_help_url,
            "online_help_f1_enabled": self.online_help_f1_enabled,
            # Derived, never stored: the printed page decides the Help menu's option from
            # the URL alone ("If the P6 Professional Online Help URL field is blank, the
            # Online Help option on the Help menu is disabled for all users", ch. 14 printed
            # p. 108), so a client that renders the menu reads this instead of re-deriving
            # the rule from a string.
            "online_help_enabled": online_help_available(self.online_help_url),
            "industry_type": self.industry_type,
            # Derived, never stored: p. 9 prints exactly these two effects for each choice.
            "industry_terminology": effects[0] if effects else None,
            "industry_startup_window": effects[1] if effects else None,
            # Derived, never stored: the three spellings the same printed column lists for that
            # terminology, so a page can print the one the choice names instead of a caption that
            # could mean either of them. Null while no industry is set, exactly like the pair.
            "industry_labels": (
                INDUSTRY_TERMINOLOGY_LABELS.get(effects[0]) if effects else None
            ),
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }


@dataclass(frozen=True)
class DictionaryEntry:
    tenant_id: str
    project_id: str
    dictionary_code: str
    entry_id: str
    label: str
    sequence: int = 0
    is_active: bool = True
    revision: int = 1
    updated_at: str | None = None
    updated_by: str | None = None
    parent_entry_id: str | None = None
    attributes: dict[str, bool] = field(default_factory=dict)

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        if self.dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        entry_id = _required_text(
            self.entry_id, "INVALID_ADMIN_DICTIONARY_ENTRY", 32
        )
        if not all(
            character.isalnum() or character in "_-" for character in entry_id
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ENTRY")
        _required_text(self.label, "INVALID_ADMIN_DICTIONARY_LABEL", 80)
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int):
            raise AdministrationPersistenceError("INVALID_ADMIN_SEQUENCE")
        if not 0 <= self.sequence <= 9999:
            raise AdministrationPersistenceError("INVALID_ADMIN_SEQUENCE")
        if not isinstance(self.is_active, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_ACTIVE")
        if not isinstance(self.revision, int) or self.revision < 1:
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        if self.parent_entry_id is not None:
            parent = _required_text(
                self.parent_entry_id, "INVALID_ADMIN_DICTIONARY_PARENT", 32
            )
            if parent == self.entry_id:
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_IS_SELF")
            if self.dictionary_code not in HIERARCHICAL_DICTIONARY_CODES:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_NOT_HIERARCHICAL"
                )
        normalized = _normalize_attributes(
            self.dictionary_code, self.attributes
        )
        if normalized != self.attributes:
            # The entry is frozen, so the completed attribute set is written
            # back through the dataclass escape hatch rather than a new object.
            object.__setattr__(self, "attributes", normalized)

    def as_dict(self) -> dict[str, Any]:
        return {
            "dictionary_code": self.dictionary_code,
            "entry_id": self.entry_id,
            "label": self.label,
            "sequence": self.sequence,
            "is_active": self.is_active,
            "parent_entry_id": self.parent_entry_id,
            "attributes": dict(self.attributes),
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }

    def sibling_key(self) -> str | None:
        """Entries sharing a parent share one ordering group (Shift Up/Down)."""
        return self.parent_entry_id


# G57530-01 §6 (printed pp.52-53) describes one currency record: the General tab
# takes an ID, a name, a symbol and a global exchange rate, and the Appearance tab
# takes the decimal separator, the thousands separator, the number of decimal
# places and the positive/negative format. The guide fixes the base rate at 1.0
# and makes the Base check box read-only, so the flags below are the whole legal
# vocabulary of that dialog. The ID follows the code shape every other cost
# surface already enforces (cost_persistence._CURRENCY_RE, budget_persistence and
# backend_p0.models all require exactly three uppercase letters), so a currency
# defined here is usable by an expense or budget line without a second mapping.
CURRENCY_ID_LENGTH = 3
CURRENCY_NAME_MAX = 60
CURRENCY_SYMBOL_MAX = 6
CURRENCY_DECIMAL_SEPARATORS = (".", ",")
CURRENCY_THOUSANDS_SEPARATORS = (",", ".", " ", "-")
# The guide lists none/one/two as examples; CUBI already accepts the same 0-4
# span for the project-wide decimal places preference, so a currency cannot be
# narrower than the preference it feeds.
CURRENCY_DECIMAL_PLACES_MAX = 4
CURRENCY_NEGATIVE_FORMATS = ("minus", "parentheses", "trailing_minus")
BASE_EXCHANGE_RATE = Decimal("1")


@dataclass(frozen=True)
class AdminCurrency:
    """One row of Admin, Currencies: a view currency, or the single base one."""

    tenant_id: str
    project_id: str
    currency_id: str
    name: str
    symbol: str
    exchange_rate: Decimal
    is_base: bool = False
    decimal_separator: str = "."
    thousands_separator: str = ","
    decimal_places: int = 2
    negative_format: str = "minus"
    revision: int = 1
    updated_at: str | None = None
    updated_by: str | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        currency_id = _required_text(
            self.currency_id, "INVALID_ADMIN_CURRENCY_ID", CURRENCY_ID_LENGTH
        )
        if (
            len(currency_id) != CURRENCY_ID_LENGTH
            or not currency_id.isalpha()
            or not currency_id.isupper()
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_ID")
        _required_text(self.name, "INVALID_ADMIN_CURRENCY_NAME", CURRENCY_NAME_MAX)
        symbol = _required_text(
            self.symbol, "INVALID_ADMIN_CURRENCY_SYMBOL", CURRENCY_SYMBOL_MAX
        )
        if any(character.isspace() for character in symbol):
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_SYMBOL")
        if not isinstance(self.exchange_rate, Decimal):
            raise AdministrationPersistenceError("INVALID_ADMIN_EXCHANGE_RATE")
        if not self.exchange_rate.is_finite() or self.exchange_rate <= 0:
            raise AdministrationPersistenceError("INVALID_ADMIN_EXCHANGE_RATE")
        if self.exchange_rate.normalize().as_tuple().exponent < -9:
            raise AdministrationPersistenceError("INVALID_ADMIN_EXCHANGE_RATE")
        if not isinstance(self.is_base, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_BASE")
        if self.is_base and self.exchange_rate != BASE_EXCHANGE_RATE:
            # §6: "The exchange rate for the base currency is always 1.0."
            raise AdministrationPersistenceError("INVALID_ADMIN_EXCHANGE_RATE")
        if self.decimal_separator not in CURRENCY_DECIMAL_SEPARATORS:
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_SEPARATOR")
        if self.thousands_separator not in CURRENCY_THOUSANDS_SEPARATORS:
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_SEPARATOR")
        if self.decimal_separator == self.thousands_separator:
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_SEPARATOR")
        if (
            isinstance(self.decimal_places, bool)
            or not isinstance(self.decimal_places, int)
            or not 0 <= self.decimal_places <= CURRENCY_DECIMAL_PLACES_MAX
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_PLACES")
        if self.negative_format not in CURRENCY_NEGATIVE_FORMATS:
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_FORMAT")
        if not isinstance(self.revision, int) or self.revision < 1:
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")

    def to_view(self, base_amount: object) -> Decimal:
        """Convert a stored base-currency amount into this currency (§6 p.52).

        The guide's worked example is the contract: base USD, view EUR, rate
        ``0.75 = $1``, so a stored ``10`` displays as ``7.5``.
        """

        amount = base_amount if isinstance(base_amount, Decimal) else Decimal(
            str(base_amount)
        )
        if not amount.is_finite():
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_AMOUNT")
        quantum = Decimal(1).scaleb(-self.decimal_places)
        return (amount * self.exchange_rate).quantize(
            quantum, rounding=ROUND_HALF_UP
        )

    def to_base(self, view_amount: object) -> Decimal:
        """Convert an amount typed in this currency back to the base currency.

        §6 p.52 states the reverse of the display rule: "if you enter 7.5 in a
        cost field, it is stored in the database as $10". Cost columns keep four
        decimals, so the result is rounded into that scale.
        """

        amount = view_amount if isinstance(view_amount, Decimal) else Decimal(
            str(view_amount)
        )
        if not amount.is_finite():
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_AMOUNT")
        if self.exchange_rate == 0:
            raise AdministrationPersistenceError("INVALID_ADMIN_EXCHANGE_RATE")
        return (amount / self.exchange_rate).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

    def format_amount(self, base_amount: object) -> str:
        """Render a stored base amount with this currency's Appearance settings.

        §6 pp.52-53 gives the four controls the Appearance tab owns: the decimal
        separator, the thousands separator, the decimal places and the
        positive/negative format. The currency symbol is not prepended here; the
        cost fields show it beside the value.
        """

        value = self.to_view(base_amount)
        text = str(abs(value))
        whole, _, fraction = text.partition(".")
        groups: list[str] = []
        while len(whole) > 3:
            groups.insert(0, whole[-3:])
            whole = whole[:-3]
        groups.insert(0, whole)
        rendered = self.thousands_separator.join(groups)
        if self.decimal_places:
            fraction = (fraction + "0" * self.decimal_places)[: self.decimal_places]
            rendered = f"{rendered}{self.decimal_separator}{fraction}"
        if value >= 0:
            return rendered
        if self.negative_format == "parentheses":
            return f"({rendered})"
        if self.negative_format == "trailing_minus":
            return f"{rendered}-"
        return f"-{rendered}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "currency_id": self.currency_id,
            "name": self.name,
            "symbol": self.symbol,
            "exchange_rate": str(self.exchange_rate),
            "is_base": self.is_base,
            "decimal_separator": self.decimal_separator,
            "thousands_separator": self.thousands_separator,
            "decimal_places": self.decimal_places,
            "negative_format": self.negative_format,
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }


# ---------------------------------------------------------------- consent notices
# G57535-02 ch.14 printed p.38 of 187, "Consent Notice tab - Admin Preferences
# dialog box (P6 Professional Only)", names the list that ch.12 printed p.2 only
# refers to as "a consent type from the list". It prints exactly five types, each
# with the action it gates:
#
#   "Add resources: ... a user must accept before they add, copy and paste, or
#        import Resources in P6 Professional or check in a project."
#   "Add users: ... before they can create new users or add users from LDAP."
#   "Download data: ... before they export projects, publish project websites,
#        run or schedule reports, or print from P6 Professional."
#   "Login page: ... a user must accept to log into P6 Professional."
#   "Visualizer login: ... before they log into P6 Visualizer."
#
# The same page states the re-prompt rule that decides whether an old answer still
# counts: "Once a user has accepted a consent notice type, they will no longer see
# that consent notice unless the text has been modified since the last time they
# accepted the consent notice." An acceptance therefore stores the text it was
# given (ConsentAcceptance.accepted_text_hash) and is only worth its decision
# while the configured message still hashes to it.
CONSENT_TYPES: tuple[str, ...] = (
    "add_resources",
    "add_users",
    "download_data",
    "login_page",
    "visualizer_login",
)
# The labels the Consent Type list shows, quoted from the same page.
CONSENT_TYPE_LABELS = {
    "add_resources": "Add resources",
    "add_users": "Add users",
    "download_data": "Download data",
    "login_page": "Login page",
    "visualizer_login": "Visualizer login",
}
CONSENT_MESSAGE_MAX = 4000
# ch.14 printed p.168, "Status of User Acceptance tab": "Status: Shows whether the
# user has Accepted, Rejected, or Not Responded to this consent notice type." The
# stored row only ever holds the answer the user gave, so Not Responded is the
# absence of a still-valid one (never answered, or answered against text that has
# since been modified, or reset by Forget All User Acceptance).
CONSENT_DECISIONS = ("accepted", "rejected")
CONSENT_STATUS_UNRESPONDED = "not_responded"


def consent_text_hash(message: str) -> str:
    """The identity of a consent message for the re-prompt rule on printed p.38."""

    return hashlib.sha256(message.encode("utf-8")).hexdigest()[:32]



@dataclass(frozen=True)
class ConsentNotice:
    """One consent type of the organization: its message and whether it is shown.

    ch.12 printed p.2, step 4: "Enter and format the text for the consent notice in
    the Consent Message area. Select Enable Consent Notice to allow the notice to be
    shown to users of the selected consent type."
    """

    tenant_id: str
    project_id: str
    consent_type: str
    message: str = ""
    is_enabled: bool = False
    revision: int = 1
    updated_at: str | None = None
    updated_by: str | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        if self.consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        if not isinstance(self.message, str) or len(self.message) > CONSENT_MESSAGE_MAX:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_MESSAGE")
        if not isinstance(self.is_enabled, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_ENABLED")
        # p.2 step 4b enables a notice "to be shown to users"; an empty Consent
        # Message would show them a blank dialog and ask for consent to nothing.
        if self.is_enabled and not self.message.strip():
            raise AdministrationPersistenceError("ADMIN_CONSENT_MESSAGE_REQUIRED")
        if (
            not isinstance(self.revision, int)
            or isinstance(self.revision, bool)
            or self.revision < 0
        ):
            # Revision 0 is the draft row of a type nobody has configured yet, the
            # same "not stored yet" convention §6 p.53 uses for a base currency that
            # exists only as a projection. A write always lands at revision >= 1.
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")

    @property
    def label(self) -> str:
        """The name the Consent Type list shows for this row (ch.14 printed p.38)."""

        return CONSENT_TYPE_LABELS.get(self.consent_type, self.consent_type)

    @property
    def text_hash(self) -> str:
        return consent_text_hash(self.message)

    def as_dict(self) -> dict[str, Any]:
        return {
            "consent_type": self.consent_type,
            "label": self.label,
            "message": self.message,
            "text_hash": self.text_hash,
            "is_enabled": self.is_enabled,
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }


@dataclass(frozen=True)
class ConsentAcceptance:
    """One user's answer to one consent type, and the text that answer was given to.

    ch.1 printed p.1 of 93 (About Consent Notices) gives the two answers and their
    consequence: accepting covers the collection, processing, storage and transmission
    of personal information, and refusing means "you will be denied access to P6
    Professional". ch.14 printed p.38 makes the answer expire when the message
    changes, which is why the hash of the text is part of the row and not something
    recomputed from the notice.
    """

    tenant_id: str
    project_id: str
    consent_type: str
    user_id: str
    decision: str
    responded_at: str
    responded_by: str
    accepted_text_hash: str = ""

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        if self.consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        _required_text(self.user_id, "INVALID_ADMIN_CONSENT_USER")
        _required_text(self.responded_by, "INVALID_ADMIN_CONSENT_USER")
        _required_text(self.responded_at, "INVALID_ADMIN_CONSENT_TIMESTAMP")
        if self.decision not in CONSENT_DECISIONS:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_DECISION")
        if self.accepted_text_hash and len(self.accepted_text_hash) != 32:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TEXT_HASH")

    def is_current(self, notice: ConsentNotice | None) -> bool:
        """Whether this answer still applies to the message the notice holds now."""

        return notice is not None and self.accepted_text_hash == notice.text_hash

    def status_for(self, notice: ConsentNotice | None) -> str:
        """The Status column of the Status of User Acceptance tab (ch.14 p.168).

        "they will no longer see that consent notice unless the text has been
        modified since the last time they accepted" (p.38): an answer given to
        different text is no answer at all, so the tab reports Not Responded.
        """

        return self.decision if self.is_current(notice) else CONSENT_STATUS_UNRESPONDED

    def as_dict(self) -> dict[str, Any]:
        return {
            "consent_type": self.consent_type,
            "user_id": self.user_id,
            "decision": self.decision,
            "responded_at": self.responded_at,
            "responded_by": self.responded_by,
            "accepted_text_hash": self.accepted_text_hash,
        }


# ---------------------------------------------------------------- the Notebook
#
# ch. 12 printed p. 17 of 49 ("Use notebooks to set up general categories for
# activity, project, EPS, and WBS notes") and p. 50 ("Mark the checkbox in the
# appropriate column to make the new notebook available in EPS, Project, WBS, or
# Activity views") define the topic half of the notebook, which this module has
# stored as ``notebook_topic`` for a long time. The note itself was never stored:
# it lived in one browser's ``cubi:workspace-comments:v1`` (the register's
# D-702), so ch. 14 printed p. 67 of 68's Notebook tab showed a colleague's
# notebook as empty on the next machine, and the double-click gesture of printed
# p. 4 could not reach a website nobody else had written down. ``NotebookNote``
# is that missing half. Its ``entity_kind`` is deliberately the topic
# dictionary's own view-flag vocabulary, so "this topic is not offered to the
# Activity view" and "this activity cannot carry this note" are one fact read
# from one place rather than two rules that can drift apart.
NOTEBOOK_ENTITY_KINDS: tuple[str, ...] = ENTRY_ATTRIBUTE_SCHEMA["notebook_topic"]
NOTEBOOK_ID_MAX = 32
NOTEBOOK_BODY_MAX = 4000
NOTEBOOK_AUTHOR_MAX = 80
NOTEBOOK_SUBJECT_MAX = 120
# No printed page caps how many notes one record carries. The number below is
# the request-guard convention its neighbour already uses for a batch of urls
# (``SITE_URL_LIST_TOO_LONG`` at 200 in project_lifecycle_routes.py), not a
# printed limit: it bounds one caller, never a recorded fact.
NOTEBOOKS_PER_SUBJECT_MAX = 200


@dataclass(frozen=True)
class NotebookNote:
    """One stored notebook entry: a topic, its text, and who wrote it when.

    ``topic_code`` is a ``notebook_topic`` entry id rather than free text,
    because printed p. 17 makes the categories the thing an administrator sets
    up and printed p. 67 shows the note under its topic column. Whether the
    topic is active and marked for ``entity_kind`` is a dictionary question, so
    the service that can read the dictionary answers it; this record answers the
    shape questions only, which is what lets a stored row be read back by a
    connection that has no administration rows loaded.
    """

    tenant_id: str
    project_id: str
    note_id: str
    entity_kind: str
    entity_id: str
    topic_code: str
    body: str
    author: str
    created_at: str = ""
    revision: int = 1
    updated_at: str | None = None
    updated_by: str | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        _notebook_id(self.note_id, "INVALID_NOTEBOOK_ID")
        if self.entity_kind not in NOTEBOOK_ENTITY_KINDS:
            raise AdministrationPersistenceError("INVALID_NOTEBOOK_ENTITY_KIND")
        _required_text(self.entity_id, "INVALID_NOTEBOOK_SUBJECT", NOTEBOOK_SUBJECT_MAX)
        _notebook_id(self.topic_code, "INVALID_NOTEBOOK_TOPIC")
        # The tab's Add command writes a note, so an empty body is not a note.
        # Whitespace counts as empty here for the same reason the consent
        # message at ADMIN_CONSENT_MESSAGE_REQUIRED refuses it: the row would
        # paint an entry the reader has nothing to read.
        if not isinstance(self.body, str) or not self.body.strip():
            raise AdministrationPersistenceError("INVALID_NOTEBOOK_BODY")
        if len(self.body) > NOTEBOOK_BODY_MAX:
            raise AdministrationPersistenceError("INVALID_NOTEBOOK_BODY")
        _required_text(self.author, "INVALID_NOTEBOOK_AUTHOR", NOTEBOOK_AUTHOR_MAX)
        if (
            isinstance(self.revision, bool)
            or not isinstance(self.revision, int)
            or self.revision < 1
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")

    def as_dict(self) -> dict[str, Any]:
        return {
            "note_id": self.note_id,
            "entity_kind": self.entity_kind,
            "entity_id": self.entity_id,
            "topic_code": self.topic_code,
            "body": self.body,
            "author": self.author,
            "created_at": self.created_at,
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }


def _notebook_id(value: object, code: str) -> str:
    """A note id or a topic code: the dictionary-entry shape, not a free string.

    Both are ids the administrator or the server types into a field that other
    surfaces quote back (the topic column of a note, the delete confirmation of
    a dictionary row), so they take the same alphabet the entry id above takes.
    """

    text = _required_text(value, code, NOTEBOOK_ID_MAX)
    if not all(character.isalnum() or character in "_-" for character in text):
        raise AdministrationPersistenceError(code)
    return text


@dataclass(frozen=True)
class AdministrationAuditEvent:
    tenant_id: str
    project_id: str
    entity_kind: str
    entity_id: str
    action: str
    actor_id: str
    occurred_at: str
    revision: int
    details: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "entity_kind": self.entity_kind,
            "entity_id": self.entity_id,
            "action": self.action,
            "actor_id": self.actor_id,
            "occurred_at": self.occurred_at,
            "revision": self.revision,
            "details": self.details,
        }


@dataclass(frozen=True)
class ReferenceSource:
    """One place where a dictionary entry id is assigned to project data.

    ``column`` names a plain code column; when ``json_field`` is set the column
    holds the record's JSON blob and the assignment lives inside it.
    """

    table: str
    column: str
    label: str
    json_field: str | None = None


# G57530-01 §5 p.51 prompts when a unit of measure "is still in use", and the
# risk/document sections assign these codes, so the Admin Categories grid has to
# count the real assignments instead of guessing. Codes without a stored
# assignment column in this build (cost_category, wbs_category). notebook_topic
# had none until HS-010 stored the note itself, and now counts the notes that
# choose it (project_administration_notebook_note.topic_code), so deleting a
# topic that is in use asks instead of guessing.
# are intentionally absent: their count is unknown, never zero.
REFERENCE_SOURCES: dict[str, tuple[ReferenceSource, ...]] = {
    "unit_of_measure": (
        ReferenceSource("p6_resource_master", "unit_of_measure", "resources"),
    ),
    "expense_category": (
        ReferenceSource("p6_expense", "category", "expenses"),
    ),
    "baseline_type": (
        ReferenceSource("p6_baseline", "baseline_type", "baselines"),
    ),
    "issue_type": (
        ReferenceSource("p6_issue", "issue_type", "issues"),
    ),
    "risk_category": (
        ReferenceSource("project_risk", "risk_json", "risks", json_field="category"),
    ),
    "document_type": (
        ReferenceSource(
            "project_documents",
            "document_json",
            "documents",
            json_field="resource_type",
        ),
    ),
    "document_status": (
        ReferenceSource(
            "project_documents",
            "document_json",
            "documents",
            json_field="status",
        ),
    ),
    "notebook_topic": (
        ReferenceSource(
            "project_administration_notebook_note", "topic_code", "notebook notes"
        ),
    ),
}


def _table_present(
    connection: object, *, postgres: bool, table: str
) -> bool:
    """Whether an assignment table exists in this database."""
    if postgres:
        present = connection.execute("SELECT to_regclass(%s)", (table,)).fetchone()
        return present is not None and present[0] is not None
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = ? AND name = ?",
            ("table", table),
        ).fetchone()
        is not None
    )


def _validate_entry_parent(store: object, entry: "DictionaryEntry") -> None:
    """Guard the hierarchy before a dictionary write reaches the database.

    G57530-01 §5 p.49 lets only the risk categories nest, so the read runs on
    the requests that actually name a parent and leaves the flat tabs alone.
    """
    if entry.parent_entry_id is None:
        return
    _check_parent(
        store.list_dictionary(
            entry.tenant_id,
            entry.project_id,
            dictionary_code=entry.dictionary_code,
        ),
        entry.dictionary_code,
        entry.entry_id,
        entry.parent_entry_id,
    )


def _count_entry_references(
    connection: object,
    *,
    postgres: bool,
    tenant_id: str,
    project_id: str,
    dictionary_code: str,
    entry_ids: tuple[str, ...],
) -> dict[str, int]:
    """Count live assignments for ``entry_ids`` across the project database."""
    sources = REFERENCE_SOURCES.get(dictionary_code, ())
    wanted = tuple(
        entry_id for entry_id in entry_ids if isinstance(entry_id, str) and entry_id
    )
    if not sources or not wanted:
        return {}
    placeholder = "%s" if postgres else "?"
    counts: dict[str, int] = {}
    for source in sources:
        if not _table_present(connection, postgres=postgres, table=source.table):
            continue
        if source.json_field:
            expression = (
                f"({source.column}::json ->> '{source.json_field}')"
                if postgres
                else f"json_extract({source.column}, '$.{source.json_field}')"
            )
        else:
            expression = source.column
        markers = ", ".join([placeholder] * len(wanted))
        rows = connection.execute(
            f"SELECT {expression}, COUNT(*) FROM {source.table} "
            f"WHERE tenant_id={placeholder} AND project_id={placeholder} "
            f"AND {expression} IN ({markers}) GROUP BY {expression}",
            (tenant_id, project_id, *wanted),
        ).fetchall()
        for row in rows:
            key = str(row[0])
            counts[key] = counts.get(key, 0) + int(row[1])
    return counts


# G57530-01 §5 p.51 spells out one detach rule: "The unit of measure is deleted
# from the resource, but the resource remains."  Other dictionaries keep their
# historic value, so their assignments are only counted, never rewritten.
DETACHABLE_SOURCES: dict[str, tuple[ReferenceSource, ...]] = {
    "unit_of_measure": REFERENCE_SOURCES["unit_of_measure"],
}


def _detach_entry_assignments(
    connection: object,
    *,
    postgres: bool,
    tenant_id: str,
    project_id: str,
    dictionary_code: str,
    entry_ids: tuple[str, ...],
) -> dict[str, int]:
    """Blank the plain-column assignments of ``entry_ids``, per source label."""
    sources = DETACHABLE_SOURCES.get(dictionary_code, ())
    wanted = tuple(
        entry_id for entry_id in entry_ids if isinstance(entry_id, str) and entry_id
    )
    if not sources or not wanted:
        return {}
    placeholder = "%s" if postgres else "?"
    detached: dict[str, int] = {}
    for source in sources:
        if source.json_field:
            continue
        if not _table_present(connection, postgres=postgres, table=source.table):
            continue
        markers = ", ".join([placeholder] * len(wanted))
        result = connection.execute(
            f"UPDATE {source.table} SET {source.column} = NULL "
            f"WHERE tenant_id={placeholder} AND project_id={placeholder} "
            f"AND {source.column} IN ({markers})",
            (tenant_id, project_id, *wanted),
        )
        detached[source.label] = detached.get(source.label, 0) + int(
            getattr(result, "rowcount", 0) or 0
        )
    return detached


class AdministrationStore(Protocol):
    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences: ...

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences: ...

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]: ...

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry: ...

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry: ...

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry: ...

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...

    def list_consent_notices(
        self, tenant_id: str, project_id: str
    ) -> tuple[ConsentNotice, ...]: ...

    def read_consent_notice(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> ConsentNotice | None: ...

    def save_consent_notice(
        self,
        notice: ConsentNotice,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> ConsentNotice: ...

    def list_consent_acceptances(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[ConsentAcceptance, ...]: ...

    def record_consent_acceptance(
        self, acceptance: ConsentAcceptance
    ) -> ConsentAcceptance: ...

    def list_user_consent_status(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[tuple[str, str, str], ...]: ...

    def consent_user_status(
        self, tenant_id: str, project_id: str, consent_type: str, user_id: str
    ) -> str: ...

    def forget_all_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> int: ...

    def forget_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        user_id: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> bool: ...

    def record_consent_email_request(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
        recipients: tuple[str, ...],
    ) -> int: ...

    def list_currencies(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdminCurrency, ...]: ...

    def read_currency(
        self, tenant_id: str, project_id: str, currency_id: str
    ) -> AdminCurrency: ...

    def ensure_base_currency(
        self,
        tenant_id: str,
        project_id: str,
        *,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency: ...

    def create_currency(
        self,
        currency: AdminCurrency,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency: ...

    def update_currency(
        self,
        currency: AdminCurrency,
        *,
        current_currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency: ...

    def delete_currency(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...

    def list_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> tuple[NotebookNote, ...]: ...

    def read_notebook_note(
        self, tenant_id: str, project_id: str, note_id: str
    ) -> NotebookNote | None: ...

    def count_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> int: ...

    def create_notebook_note(
        self, note: NotebookNote, *, actor_id: str, occurred_at: datetime
    ) -> NotebookNote: ...

    def update_notebook_note(
        self,
        note: NotebookNote,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> NotebookNote: ...

    def delete_notebook_note(
        self,
        tenant_id: str,
        project_id: str,
        note_id: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]: ...

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]: ...

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]: ...


_CURRENCY_COLUMNS = """currency_id, name, symbol, exchange_rate, is_base,
                      decimal_separator, thousands_separator, decimal_places,
                      negative_format, revision, updated_at, updated_by"""

# G57530-01 §6 p.53: "The base currency, by default, is U.S. dollars." A database
# that has never opened Admin, Currencies still needs its one base row, so it is
# seeded from the stored base-currency preference with the guide's names for the
# common codes and the code itself otherwise.
CURRENCY_SEED_NAMES = {
    "USD": ("U.S. Dollar", "$"),
    "EUR": ("Euro", "\u20ac"),
    "GBP": ("British Pound", "\u00a3"),
    "IRR": ("Iranian Rial", "IR"),
}


def _currency_from_row(tenant_id: str, project_id: str, row: Any) -> AdminCurrency:
    return AdminCurrency(
        tenant_id=tenant_id,
        project_id=project_id,
        currency_id=row[0],
        name=row[1],
        symbol=row[2],
        exchange_rate=Decimal(str(row[3])),
        is_base=bool(row[4]),
        decimal_separator=row[5],
        thousands_separator=row[6],
        decimal_places=row[7],
        negative_format=row[8],
        revision=row[9],
        updated_at=row[10],
        updated_by=row[11],
    )


def _currency_request_hash(currency: AdminCurrency) -> str:
    return hashlib.sha256(
        json.dumps(currency.as_dict(), sort_keys=True).encode("utf-8")
    ).hexdigest()


_CONSENT_COLUMNS = """consent_type, message, is_enabled, revision, updated_at,
                    updated_by"""

_CONSENT_ACCEPTANCE_COLUMNS = """consent_type, user_id, decision, responded_at,
                                responded_by, accepted_text_hash"""


_NOTEBOOK_COLUMNS = """note_id, entity_kind, entity_id, topic_code, body, author,
                       created_at, revision, updated_at, updated_by"""


def _notebook_from_row(tenant_id: str, project_id: str, row: Any) -> NotebookNote:
    return NotebookNote(
        tenant_id=tenant_id,
        project_id=project_id,
        note_id=row[0],
        entity_kind=row[1],
        entity_id=row[2],
        topic_code=row[3],
        body=row[4],
        author=row[5],
        created_at=row[6],
        revision=row[7],
        updated_at=row[8] or None,
        updated_by=row[9] or None,
    )


def _consent_from_row(tenant_id: str, project_id: str, row: Any) -> ConsentNotice:
    return ConsentNotice(
        tenant_id=tenant_id,
        project_id=project_id,
        consent_type=row[0],
        message=row[1],
        is_enabled=bool(row[2]),
        revision=row[3],
        updated_at=row[4],
        updated_by=row[5],
    )


def _consent_acceptance_from_row(
    tenant_id: str, project_id: str, row: Any
) -> ConsentAcceptance:
    return ConsentAcceptance(
        tenant_id=tenant_id,
        project_id=project_id,
        consent_type=row[0],
        user_id=row[1],
        decision=row[2],
        responded_at=row[3],
        responded_by=row[4],
        accepted_text_hash=row[5] or "",
    )


def _currency_from_payload(tenant_id: str, project_id: str, payload: dict) -> AdminCurrency:
    return AdminCurrency(
        tenant_id=tenant_id,
        project_id=project_id,
        currency_id=payload["currency_id"],
        name=payload["name"],
        symbol=payload["symbol"],
        exchange_rate=Decimal(str(payload["exchange_rate"])),
        is_base=payload["is_base"],
        decimal_separator=payload["decimal_separator"],
        thousands_separator=payload["thousands_separator"],
        decimal_places=payload["decimal_places"],
        negative_format=payload["negative_format"],
        revision=payload["revision"],
        updated_at=payload["updated_at"],
        updated_by=payload["updated_by"],
    )


def base_currency_projection(
    preferences: AdministrationPreferences,
) -> AdminCurrency:
    """The §6 base row as implied by the stored base-currency preference.

    §6 treats the base currency as always present, but a project that has never
    saved a currency has no row yet. The dialog still has one base currency to
    show, so it is projected here with revision ``0`` meaning "not stored yet";
    the first save materialises it. Reading must not write.
    """

    currency_id = preferences.currency
    name, symbol = CURRENCY_SEED_NAMES.get(currency_id, (currency_id, currency_id))
    return AdminCurrency(
        tenant_id=preferences.tenant_id,
        project_id=preferences.project_id,
        currency_id=currency_id,
        name=name,
        symbol=symbol,
        exchange_rate=BASE_EXCHANGE_RATE,
        is_base=True,
        decimal_places=preferences.decimal_places,
        revision=0,
    )


def consent_notice_projection(
    tenant_id: str, project_id: str, consent_type: str
) -> ConsentNotice:
    """The row the Consent Notice tab shows for a type nobody has configured.

    ch.14 printed p.38 lists the five types whether or not an administrator has
    written them, and "If this is not checked, users will not see the consent
    notices you have configured for this consent notice type" makes an unwritten
    type a disabled notice with no text. Like the §6 base row it carries revision
    ``0`` ("not stored yet") so the first save materialises it; reading never writes.
    """

    return ConsentNotice(
        tenant_id=tenant_id,
        project_id=project_id,
        consent_type=consent_type,
        message="",
        is_enabled=False,
        revision=0,
    )


class SQLiteAdministrationStore:
    """SQLite implementation shared by the preview runtime and API tests."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")

    def initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS project_administration_preferences (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                unit_of_measure TEXT NOT NULL,
                date_display TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                fiscal_year_start_month INTEGER NOT NULL,
                wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
                view_currency TEXT NOT NULL DEFAULT '',
                password_policy_enabled INTEGER NOT NULL DEFAULT 1,
                code_separator TEXT NOT NULL DEFAULT '',
                week_start_day TEXT NOT NULL DEFAULT '',
                default_activity_duration TEXT NOT NULL DEFAULT '',
                invalid_document_types TEXT NOT NULL DEFAULT '',
                exception_sites TEXT NOT NULL DEFAULT '[]',
                id_lengths TEXT NOT NULL DEFAULT '{}',
                data_limits TEXT NOT NULL DEFAULT '{}',
                time_periods TEXT NOT NULL DEFAULT '{}',
                online_help_url TEXT NOT NULL DEFAULT 'http://docs.oracle.com/cd/E63417_01_01/client_help/',
                online_help_f1_enabled INTEGER NOT NULL DEFAULT 0,
                industry_type TEXT NOT NULL DEFAULT '',
                summarize_periods TEXT NOT NULL DEFAULT '{}',
                earned_value TEXT NOT NULL DEFAULT '{}',
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_currency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency_id TEXT NOT NULL,
                name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                exchange_rate TEXT NOT NULL,
                is_base INTEGER NOT NULL,
                decimal_separator TEXT NOT NULL,
                thousands_separator TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                negative_format TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, currency_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_consent_notice (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                consent_type TEXT NOT NULL,
                message TEXT NOT NULL,
                is_enabled INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, consent_type)
            );
            CREATE TABLE IF NOT EXISTS project_administration_consent_acceptance (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                consent_type TEXT NOT NULL,
                user_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                responded_at TEXT NOT NULL,
                responded_by TEXT NOT NULL,
                accepted_text_hash TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (tenant_id, project_id, consent_type, user_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_dictionary (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                dictionary_code TEXT NOT NULL,
                entry_id TEXT NOT NULL,
                label TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                is_active INTEGER NOT NULL,
                parent_entry_id TEXT,
                attributes TEXT NOT NULL DEFAULT '{}',
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, dictionary_code, entry_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                details TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_administration_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, idempotency_key)
            );
            CREATE TABLE IF NOT EXISTS project_administration_notebook_note (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                note_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                topic_code TEXT NOT NULL,
                body TEXT NOT NULL,
                author TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (tenant_id, project_id, note_id)
            );
            CREATE INDEX IF NOT EXISTS admin_notebook_note_subject
                ON project_administration_notebook_note
                   (tenant_id, project_id, entity_kind, entity_id, created_at);
            """
        )
        # Databases created before the Admin Categories work carry neither the
        # WBS category name nor the hierarchy/attribute columns. Add them
        # in place so an existing project keeps its stored entries.
        preference_columns = {
            str(row[1])
            for row in self.connection.execute(
                "PRAGMA table_info(project_administration_preferences)"
            ).fetchall()
        }
        if "wbs_category_name" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN wbs_category_name TEXT NOT NULL"
                " DEFAULT 'Project Phase'"
            )
        if "view_currency" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN view_currency TEXT NOT NULL DEFAULT ''"
            )
        # Migration step 33 only reaches a Postgres deployment, so a stored
        # SQLite database predating the Admin Users window has no flag column and
        # every preferences read would fail on it. Converge it the same way, seeded
        # with the marked state ch.14 printed p.72 gives the checkbox ("The Enable
        # password policy checkbox is marked by default"): a database that never had
        # the column never had a chance to decide otherwise. A database that already
        # has it keeps its rows, because clearing the box is an administrator's
        # decision and p.72 prints no rule for retro-fitting one.
        if "password_policy_enabled" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN password_policy_enabled INTEGER NOT NULL DEFAULT 1"
            )
        # Migration steps 37 and 38 only reach a Postgres deployment, so a stored
        # SQLite database predating the General tab and the Options-tab document list
        # has none of these columns and every preferences read would fail on it.
        # Converge them the same way.
        for column in (
            "code_separator",
            "week_start_day",
            "default_activity_duration",
            "invalid_document_types",
        ):
            if column not in preference_columns:
                self.connection.execute(
                    "ALTER TABLE project_administration_preferences"
                    f" ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"
                )
        # The site list is an array, so it converges on its empty-array default
        # rather than the empty string the four scalar columns above use.
        if "exception_sites" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN exception_sites TEXT NOT NULL DEFAULT '[]'"
            )
        # The three JSON tabs of the same dialog (G57530-01 §4 p. 39) converge on
        # their unset-tab default, exactly like the scalar columns above. The fourth
        # JSON cell is the Options tab's "Select summarization periods" section, whose
        # unset default is the printed one: By calendar marked, both intervals at month,
        # By financial period cleared (ch. 14 printed p. 108).
        for column in (
            "id_lengths",
            "data_limits",
            "time_periods",
            "summarize_periods",
            "earned_value",
        ):
            if column not in preference_columns:
                self.connection.execute(
                    "ALTER TABLE project_administration_preferences"
                    f" ADD COLUMN {column} TEXT NOT NULL DEFAULT '{{}}'"
                )
        # The Online Help pair converges on the printed page rather than on the empty
        # string: ch. 14 printed p. 108 says the URL field "is populated with the version
        # hosted by Oracle" by default, so a database that never had the column never had a
        # chance to remove it - the same reasoning as the password-policy column above. The
        # F1 checkbox is the reverse case, printed as "not selected by default", so it
        # arrives unmarked.
        if "online_help_url" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN online_help_url TEXT NOT NULL DEFAULT"
                f" '{ONLINE_HELP_DEFAULT_URL}'"
            )
        if "online_help_f1_enabled" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN online_help_f1_enabled INTEGER NOT NULL DEFAULT 0"
            )
        # The Industry tab's choice converges on the empty string: neither ch. 12 printed
        # p. 9 nor ch. 14 printed p. 91 prints a starting industry, so a database that
        # never had the column has not made a choice either (D-612).
        if "industry_type" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN industry_type TEXT NOT NULL DEFAULT ''"
            )
        dictionary_columns = {
            str(row[1])
            for row in self.connection.execute(
                "PRAGMA table_info(project_administration_dictionary)"
            ).fetchall()
        }
        if "parent_entry_id" not in dictionary_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_dictionary"
                " ADD COLUMN parent_entry_id TEXT"
            )
        if "attributes" not in dictionary_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_dictionary"
                " ADD COLUMN attributes TEXT NOT NULL DEFAULT '{}'"
            )
        self.connection.commit()

    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences:
        row = self.connection.execute(
            """SELECT currency, unit_of_measure, date_display, decimal_places,
                      fiscal_year_start_month, wbs_category_name, view_currency,
                      password_policy_enabled, code_separator, week_start_day,
                      default_activity_duration, invalid_document_types,
                      exception_sites, id_lengths, data_limits, time_periods,
                      online_help_url, online_help_f1_enabled, industry_type,
                      revision, updated_at, updated_by, summarize_periods,
                      earned_value
               FROM project_administration_preferences
               WHERE tenant_id = ? AND project_id = ?""",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return AdministrationPreferences(
                tenant_id=tenant_id, project_id=project_id
            )
        return AdministrationPreferences(
            tenant_id=tenant_id,
            project_id=project_id,
            currency=row[0],
            unit_of_measure=row[1],
            date_display=row[2],
            decimal_places=row[3],
            fiscal_year_start_month=row[4],
            wbs_category_name=row[5],
            view_currency=row[6],
            password_policy_enabled=bool(row[7]),
            code_separator=row[8],
            week_start_day=row[9],
            default_activity_duration=row[10],
            invalid_document_types=row[11],
            exception_sites=sites_from_json(row[12]),
            id_lengths=IdLengths.from_json(row[13]),
            data_limits=DataLimits.from_json(row[14]),
            time_periods=TimePeriods.from_json(row[15]),
            online_help_url=row[16],
            online_help_f1_enabled=bool(row[17]),
            industry_type=row[18],
            revision=row[19],
            updated_at=row[20],
            updated_by=row[21],
            # The section is read last so the twenty indices above keep their meaning for
            # every existing row and every existing reader.
            summarize_periods=SummarizePeriods.from_json(row[22]),
            # The tab is read last for the same reason the section above it is: every
            # index a reader already relies on keeps its meaning.
            earned_value=EarnedValueDefaults.from_json(row[23]),
            # A row came back, so the values above are the administrator's and not the shipped defaults.
            row_present=True,
        )

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        preferences.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_preferences(
                preferences.tenant_id, preferences.project_id
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_PREFERENCES_REVISION_CONFLICT"
                )
            revision = current.revision + 1
            self.connection.execute(
                """INSERT INTO project_administration_preferences
                       (tenant_id, project_id, currency, unit_of_measure,
                        date_display, decimal_places, fiscal_year_start_month,
                        wbs_category_name, view_currency,
                        password_policy_enabled, code_separator,
                        week_start_day, default_activity_duration,
                        invalid_document_types,
                        exception_sites, id_lengths, data_limits, time_periods,
                        online_help_url, online_help_f1_enabled,
                        industry_type,
                        revision, updated_at,
                        updated_by, summarize_periods,
                        earned_value)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (tenant_id, project_id) DO UPDATE SET
                       currency = excluded.currency,
                       unit_of_measure = excluded.unit_of_measure,
                       date_display = excluded.date_display,
                       decimal_places = excluded.decimal_places,
                       fiscal_year_start_month = excluded.fiscal_year_start_month,
                       wbs_category_name = excluded.wbs_category_name,
                       view_currency = excluded.view_currency,
                       password_policy_enabled = excluded.password_policy_enabled,
                       code_separator = excluded.code_separator,
                       week_start_day = excluded.week_start_day,
                       default_activity_duration = excluded.default_activity_duration,
                       invalid_document_types = excluded.invalid_document_types,
                       exception_sites = excluded.exception_sites,
                       id_lengths = excluded.id_lengths,
                       data_limits = excluded.data_limits,
                       time_periods = excluded.time_periods,
                       online_help_url = excluded.online_help_url,
                       online_help_f1_enabled = excluded.online_help_f1_enabled,
                       industry_type = excluded.industry_type,
                       revision = excluded.revision,
                       updated_at = excluded.updated_at,
                       updated_by = excluded.updated_by,
                       summarize_periods = excluded.summarize_periods,
                       earned_value = excluded.earned_value""",
                (
                    preferences.tenant_id,
                    preferences.project_id,
                    preferences.currency,
                    preferences.unit_of_measure,
                    preferences.date_display,
                    preferences.decimal_places,
                    preferences.fiscal_year_start_month,
                    preferences.wbs_category_name,
                    preferences.view_currency,
                    1 if preferences.password_policy_enabled else 0,
                    preferences.code_separator,
                    preferences.week_start_day,
                    preferences.default_activity_duration,
                    preferences.invalid_document_types,
                    sites_to_json(preferences.exception_sites),
                    preferences.id_lengths.to_json(),
                    preferences.data_limits.to_json(),
                    preferences.time_periods.to_json(),
                    preferences.online_help_url,
                    1 if preferences.online_help_f1_enabled else 0,
                    preferences.industry_type,
                    revision,
                    stamp,
                    actor,
                    preferences.summarize_periods.to_json(),
                preferences.earned_value.to_json(),
                ),
            )
            self._append_audit(
                preferences.tenant_id,
                preferences.project_id,
                "preferences",
                "project-preferences",
                "updated",
                actor,
                stamp,
                revision,
                "",
            )
        return AdministrationPreferences(
            tenant_id=preferences.tenant_id,
            project_id=preferences.project_id,
            currency=preferences.currency,
            unit_of_measure=preferences.unit_of_measure,
            date_display=preferences.date_display,
            decimal_places=preferences.decimal_places,
            fiscal_year_start_month=preferences.fiscal_year_start_month,
            wbs_category_name=preferences.wbs_category_name,
            view_currency=preferences.view_currency,
            password_policy_enabled=preferences.password_policy_enabled,
            code_separator=preferences.code_separator,
            week_start_day=preferences.week_start_day,
            default_activity_duration=preferences.default_activity_duration,
            invalid_document_types=preferences.invalid_document_types,
            exception_sites=parse_exception_sites(preferences.exception_sites) or (),
            id_lengths=preferences.id_lengths,
            data_limits=preferences.data_limits,
            time_periods=preferences.time_periods,
            online_help_url=preferences.online_help_url,
            online_help_f1_enabled=preferences.online_help_f1_enabled,
            industry_type=preferences.industry_type,
            summarize_periods=preferences.summarize_periods,
            earned_value=preferences.earned_value,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            # The write just stored this row, so the record the caller reads back is a saved one.
            row_present=True,
        )

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]:
        if dictionary_code is not None and dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        query = (
            """SELECT dictionary_code, entry_id, label, sequence, is_active,
                      revision, updated_at, updated_by, parent_entry_id,
                      attributes
               FROM project_administration_dictionary
               WHERE tenant_id = ? AND project_id = ?"""
        )
        params: list[object] = [tenant_id, project_id]
        if dictionary_code:
            query += " AND dictionary_code = ?"
            params.append(dictionary_code)
        if not include_inactive:
            query += " AND is_active = 1"
        if search:
            pattern = f"%{search}%"
            query += " AND (entry_id LIKE ? OR label LIKE ?)"
            params.extend([pattern, pattern])
        query += " ORDER BY dictionary_code, sequence, entry_id"
        return tuple(
            DictionaryEntry(
                tenant_id=tenant_id,
                project_id=project_id,
                dictionary_code=row[0],
                entry_id=row[1],
                label=row[2],
                sequence=row[3],
                is_active=bool(row[4]),
                revision=row[5],
                updated_at=row[6],
                updated_by=row[7],
                parent_entry_id=row[8],
                attributes=_normalize_attributes(row[0], _load_attributes(row[9])),
            )
            for row in self.connection.execute(query, tuple(params)).fetchall()
        )

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry:
        row = self.connection.execute(
            """SELECT label, sequence, is_active, revision, updated_at, updated_by,
                      parent_entry_id, attributes
               FROM project_administration_dictionary
               WHERE tenant_id = ? AND project_id = ?
                 AND dictionary_code = ? AND entry_id = ?""",
            (tenant_id, project_id, dictionary_code, entry_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
        return DictionaryEntry(
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_id=entry_id,
            label=row[0],
            sequence=row[1],
            is_active=bool(row[2]),
            revision=row[3],
            updated_at=row[4],
            updated_by=row[5],
            parent_entry_id=row[6],
            attributes=_normalize_attributes(
                dictionary_code, _load_attributes(row[7])
            ),
        )

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "dictionary_code": entry.dictionary_code,
                    "entry_id": entry.entry_id,
                    "label": entry.label,
                    "sequence": entry.sequence,
                    "is_active": entry.is_active,
                    "parent_entry_id": entry.parent_entry_id,
                    "attributes": dict(entry.attributes),
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        with self.connection:
            cached = self.connection.execute(
                """SELECT request_hash, response_json
                   FROM project_administration_idempotency
                   WHERE tenant_id = ? AND project_id = ?
                     AND idempotency_key = ?""",
                (entry.tenant_id, entry.project_id, key),
            ).fetchone()
            if cached is not None:
                if cached[0] != request_hash:
                    raise AdministrationIdempotencyReuse(
                        "ADMIN_IDEMPOTENCY_KEY_REUSE"
                    )
                payload = json.loads(cached[1])
                return DictionaryEntry(
                    tenant_id=entry.tenant_id,
                    project_id=entry.project_id,
                    dictionary_code=payload["dictionary_code"],
                    entry_id=payload["entry_id"],
                    label=payload["label"],
                    sequence=payload["sequence"],
                    is_active=payload["is_active"],
                    revision=payload["revision"],
                    updated_at=payload["updated_at"],
                    updated_by=payload["updated_by"],
                    parent_entry_id=payload.get("parent_entry_id"),
                    attributes=_normalize_attributes(
                        payload["dictionary_code"],
                        _load_attributes(payload.get("attributes")),
                    ),
                )
            existing = self.connection.execute(
                """SELECT 1 FROM project_administration_dictionary
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                ),
            ).fetchone()
            if existing is not None:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_ID_ALREADY_EXISTS"
                )
            _validate_entry_parent(self, entry)
            revision = 1
            self.connection.execute(
                """INSERT INTO project_administration_dictionary
                       (tenant_id, project_id, dictionary_code, entry_id, label,
                        sequence, is_active, revision, updated_at, updated_by,
                        parent_entry_id, attributes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                    entry.label,
                    entry.sequence,
                    1 if entry.is_active else 0,
                    revision,
                    stamp,
                    actor,
                    entry.parent_entry_id,
                    _dump_attributes(entry.attributes),
                ),
            )
            stored = DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=entry.dictionary_code,
                entry_id=entry.entry_id,
                label=entry.label,
                sequence=entry.sequence,
                is_active=entry.is_active,
                revision=revision,
                updated_at=stamp,
                updated_by=actor,
                parent_entry_id=entry.parent_entry_id,
                attributes=dict(entry.attributes),
            )
            self.connection.execute(
                """INSERT INTO project_administration_idempotency
                       (tenant_id, project_id, idempotency_key, request_hash,
                        response_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    key,
                    request_hash,
                    json.dumps(stored.as_dict(), sort_keys=True),
                ),
            )
            self._append_audit(
                entry.tenant_id,
                entry.project_id,
                "dictionary",
                f"{entry.dictionary_code}/{entry.entry_id}",
                "created",
                actor,
                stamp,
                revision,
                stored.label,
            )
        return stored

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_dictionary_entry(
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_DICTIONARY_REVISION_CONFLICT"
                )
            _validate_entry_parent(self, entry)
            revision = current.revision + 1
            self.connection.execute(
                """UPDATE project_administration_dictionary
                   SET label = ?, sequence = ?, is_active = ?, revision = ?,
                       updated_at = ?, updated_by = ?, parent_entry_id = ?,
                       attributes = ?
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (
                    entry.label,
                    entry.sequence,
                    1 if entry.is_active else 0,
                    revision,
                    stamp,
                    actor,
                    entry.parent_entry_id,
                    _dump_attributes(entry.attributes),
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                ),
            )
            stored = DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=entry.dictionary_code,
                entry_id=entry.entry_id,
                label=entry.label,
                sequence=entry.sequence,
                is_active=entry.is_active,
                revision=revision,
                updated_at=stamp,
                updated_by=actor,
                parent_entry_id=entry.parent_entry_id,
                attributes=dict(entry.attributes),
            )
            self._append_audit(
                entry.tenant_id,
                entry.project_id,
                "dictionary",
                f"{entry.dictionary_code}/{entry.entry_id}",
                "updated",
                actor,
                stamp,
                revision,
                stored.label,
            )
        return stored

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_dictionary_entry(
                tenant_id, project_id, dictionary_code, entry_id
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_DICTIONARY_REVISION_CONFLICT"
                )
            self.connection.execute(
                """DELETE FROM project_administration_dictionary
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (tenant_id, project_id, dictionary_code, entry_id),
            )
            self._append_audit(
                tenant_id,
                project_id,
                "dictionary",
                f"{dictionary_code}/{entry_id}",
                "deleted",
                actor,
                stamp,
                current.revision + 1,
                current.label,
            )

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]:
        rows = self.connection.execute(
            """SELECT entity_kind, entity_id, action, actor_id, occurred_at,
                      revision, details
               FROM project_administration_audit
               WHERE tenant_id = ? AND project_id = ?
               ORDER BY occurred_at DESC, revision DESC""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            AdministrationAuditEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                entity_kind=row[0],
                entity_id=row[1],
                action=row[2],
                actor_id=row[3],
                occurred_at=row[4],
                revision=row[5],
                details=row[6],
            )
            for row in rows
        )

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _count_entry_references(
            self.connection,
            postgres=False,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _detach_entry_assignments(
            self.connection,
            postgres=False,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def list_currencies(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdminCurrency, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CURRENCY_COLUMNS}
               FROM project_administration_currency
               WHERE tenant_id = ? AND project_id = ?
               ORDER BY is_base DESC, currency_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            _currency_from_row(tenant_id, project_id, row) for row in rows
        )

    def read_currency(
        self, tenant_id: str, project_id: str, currency_id: str
    ) -> AdminCurrency:
        row = self.connection.execute(
            f"""SELECT {_CURRENCY_COLUMNS}
               FROM project_administration_currency
               WHERE tenant_id = ? AND project_id = ? AND currency_id = ?""",
            (tenant_id, project_id, currency_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_CURRENCY_NOT_FOUND")
        return _currency_from_row(tenant_id, project_id, row)

    def ensure_base_currency(
        self, tenant_id: str, project_id: str, *, actor_id: str, occurred_at: datetime
    ) -> AdminCurrency:
        """Create the one base row from the stored base-currency preference."""
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        with self.connection:
            existing = self.connection.execute(
                """SELECT currency_id FROM project_administration_currency
                   WHERE tenant_id = ? AND project_id = ? AND is_base = 1
                   LIMIT 1""",
                (tenant_id, project_id),
            ).fetchone()
            if existing is not None:
                return self.read_currency(tenant_id, project_id, str(existing[0]))
            preferences = self.read_preferences(tenant_id, project_id)
            stored = replace(
                base_currency_projection(preferences),
                revision=1,
                updated_at=stamp,
                updated_by=actor,
            )
            stored.validate()
            self._insert_currency(stored)
            self._append_audit(
                tenant_id,
                project_id,
                "currency",
                stored.currency_id,
                "created",
                actor,
                stamp,
                1,
                "base",
            )
        return stored

    def _insert_currency(self, currency: AdminCurrency) -> None:
        self.connection.execute(
            """INSERT INTO project_administration_currency
                   (tenant_id, project_id, currency_id, name, symbol,
                    exchange_rate, is_base, decimal_separator,
                    thousands_separator, decimal_places, negative_format,
                    revision, updated_at, updated_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                currency.tenant_id,
                currency.project_id,
                currency.currency_id,
                currency.name,
                currency.symbol,
                str(currency.exchange_rate),
                1 if currency.is_base else 0,
                currency.decimal_separator,
                currency.thousands_separator,
                currency.decimal_places,
                currency.negative_format,
                currency.revision,
                currency.updated_at,
                currency.updated_by,
            ),
        )

    def create_currency(
        self,
        currency: AdminCurrency,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        currency.validate()
        if currency.is_base:
            # §6 p.53: "You cannot mark or clear this check box."
            raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_LOCKED")
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = _currency_request_hash(currency)
        with self.connection:
            cached = self.connection.execute(
                """SELECT request_hash, response_json
                   FROM project_administration_idempotency
                   WHERE tenant_id = ? AND project_id = ?
                     AND idempotency_key = ?""",
                (currency.tenant_id, currency.project_id, key),
            ).fetchone()
            if cached is not None:
                if cached[0] != request_hash:
                    raise AdministrationIdempotencyReuse(
                        "ADMIN_IDEMPOTENCY_KEY_REUSE"
                    )
                return _currency_from_payload(
                    currency.tenant_id, currency.project_id, json.loads(cached[1])
                )
            if not self.list_currencies(currency.tenant_id, currency.project_id):
                raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_MISSING")
            existing = self.connection.execute(
                """SELECT 1 FROM project_administration_currency
                   WHERE tenant_id = ? AND project_id = ? AND currency_id = ?""",
                (currency.tenant_id, currency.project_id, currency.currency_id),
            ).fetchone()
            if existing is not None:
                raise AdministrationPersistenceError(
                    "ADMIN_CURRENCY_ID_ALREADY_EXISTS"
                )
            stored = replace(
                currency, revision=1, updated_at=stamp, updated_by=actor
            )
            self._insert_currency(stored)
            self.connection.execute(
                """INSERT INTO project_administration_idempotency
                       (tenant_id, project_id, idempotency_key, request_hash,
                        response_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    currency.tenant_id,
                    currency.project_id,
                    key,
                    request_hash,
                    json.dumps(stored.as_dict(), sort_keys=True),
                ),
            )
            self._append_audit(
                currency.tenant_id,
                currency.project_id,
                "currency",
                stored.currency_id,
                "created",
                actor,
                stamp,
                1,
                stored.name,
            )
        return stored

    def update_currency(
        self,
        currency: AdminCurrency,
        *,
        current_currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        currency.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_currency(
                currency.tenant_id, currency.project_id, current_currency_id
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_CURRENCY_REVISION_CONFLICT"
                )
            if current.is_base:
                # §6 p.53: reconfiguring the base row may change its ID, name,
                # symbol and appearance; the rate stays 1.0 and the Base check
                # box stays marked because it cannot be cleared.
                currency = replace(
                    currency, exchange_rate=BASE_EXCHANGE_RATE, is_base=True
                )
            elif currency.is_base:
                raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_LOCKED")
            if currency.currency_id != current.currency_id:
                taken = self.connection.execute(
                    """SELECT 1 FROM project_administration_currency
                       WHERE tenant_id = ? AND project_id = ?
                         AND currency_id = ?""",
                    (
                        currency.tenant_id,
                        currency.project_id,
                        currency.currency_id,
                    ),
                ).fetchone()
                if taken is not None:
                    raise AdministrationPersistenceError(
                        "ADMIN_CURRENCY_ID_ALREADY_EXISTS"
                    )
            revision = current.revision + 1
            stored = replace(
                currency,
                revision=revision,
                updated_at=stamp,
                updated_by=actor,
            )
            self.connection.execute(
                """UPDATE project_administration_currency
                   SET currency_id = ?, name = ?, symbol = ?, exchange_rate = ?,
                       is_base = ?, decimal_separator = ?, thousands_separator = ?,
                       decimal_places = ?, negative_format = ?, revision = ?,
                       updated_at = ?, updated_by = ?
                   WHERE tenant_id = ? AND project_id = ? AND currency_id = ?""",
                (
                    stored.currency_id,
                    stored.name,
                    stored.symbol,
                    str(stored.exchange_rate),
                    1 if stored.is_base else 0,
                    stored.decimal_separator,
                    stored.thousands_separator,
                    stored.decimal_places,
                    stored.negative_format,
                    revision,
                    stamp,
                    actor,
                    currency.tenant_id,
                    currency.project_id,
                    current_currency_id,
                ),
            )
            self._append_audit(
                currency.tenant_id,
                currency.project_id,
                "currency",
                stored.currency_id,
                "updated",
                actor,
                stamp,
                revision,
                stored.name,
            )
            if stored.currency_id != current.currency_id:
                # Both preferences fields hold a currency code, so a re-keyed row
                # (§6 p.53 changes the base currency by retyping its ID) has to
                # carry them with it instead of leaving a dangling code behind.
                # A project that never saved preferences gets its row here too:
                # the defaults it reads *are* the currency it is using.
                self._retarget_preferences_currency(
                    currency.tenant_id,
                    currency.project_id,
                    old_currency_id=current_currency_id,
                    new_currency_id=stored.currency_id,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
        return stored

    def _retarget_preferences_currency(
        self,
        tenant_id: str,
        project_id: str,
        *,
        old_currency_id: str,
        new_currency_id: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        """Follow a currency re-key inside the preferences row."""

        preferences = self.read_preferences(tenant_id, project_id)
        if (
            preferences.currency != old_currency_id
            and preferences.view_currency != old_currency_id
        ):
            return
        self.write_preferences(
            replace(
                preferences,
                currency=(
                    new_currency_id
                    if preferences.currency == old_currency_id
                    else preferences.currency
                ),
                view_currency=(
                    new_currency_id
                    if preferences.view_currency == old_currency_id
                    else preferences.view_currency
                ),
            ),
            expected_revision=preferences.revision,
            actor_id=actor_id,
            occurred_at=occurred_at,
        )

    def delete_currency(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_currency(tenant_id, project_id, currency_id)
            if current.is_base:
                # §6 p.53: the base row is reconfigured, not deleted.
                raise AdministrationPersistenceError("ADMIN_CURRENCY_IS_BASE")
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_CURRENCY_REVISION_CONFLICT"
                )
            self.connection.execute(
                """DELETE FROM project_administration_currency
                   WHERE tenant_id = ? AND project_id = ? AND currency_id = ?""",
                (tenant_id, project_id, currency_id),
            )
            # A view currency that disappears cannot stay selected for display.
            self.connection.execute(
                """UPDATE project_administration_preferences
                   SET view_currency = ''
                   WHERE tenant_id = ? AND project_id = ? AND view_currency = ?""",
                (tenant_id, project_id, currency_id),
            )
            self._append_audit(
                tenant_id,
                project_id,
                "currency",
                currency_id,
                "deleted",
                actor,
                stamp,
                current.revision + 1,
                current.name,
            )

    # ------------------------------------------------------------ consent notices
    # Admin, Admin Preferences, Consent Notice tab (printed p.2) and the answers
    # users give it, read back on the Status of User Acceptance tab (printed p.3).

    def list_consent_notices(
        self, tenant_id: str, project_id: str
    ) -> tuple[ConsentNotice, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CONSENT_COLUMNS}
               FROM project_administration_consent_notice
               WHERE tenant_id = ? AND project_id = ?
               ORDER BY consent_type""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_consent_from_row(tenant_id, project_id, row) for row in rows)

    def read_consent_notice(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> ConsentNotice | None:
        row = self.connection.execute(
            f"""SELECT {_CONSENT_COLUMNS}
               FROM project_administration_consent_notice
               WHERE tenant_id = ? AND project_id = ? AND consent_type = ?""",
            (tenant_id, project_id, consent_type),
        ).fetchone()
        return None if row is None else _consent_from_row(tenant_id, project_id, row)

    def save_consent_notice(
        self,
        notice: ConsentNotice,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> ConsentNotice:
        """Write the Consent Message and Enable Consent Notice of one type (p.2)."""

        notice.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_consent_notice(
                notice.tenant_id, notice.project_id, notice.consent_type
            )
            if current is None:
                # Revision 0 is the draft the tab shows for a type nobody has
                # configured yet; anything else means the caller read a stale row.
                if expected_revision:
                    raise AdministrationRevisionConflict(
                        "ADMIN_CONSENT_REVISION_CONFLICT"
                    )
                stored = replace(notice, revision=1, updated_at=stamp, updated_by=actor)
                self.connection.execute(
                    """INSERT INTO project_administration_consent_notice
                           (tenant_id, project_id, consent_type, message,
                            is_enabled, revision, updated_at, updated_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        stored.tenant_id,
                        stored.project_id,
                        stored.consent_type,
                        stored.message,
                        1 if stored.is_enabled else 0,
                        stored.revision,
                        stamp,
                        actor,
                    ),
                )
                action = "created"
            else:
                if current.revision != expected_revision:
                    raise AdministrationRevisionConflict(
                        "ADMIN_CONSENT_REVISION_CONFLICT"
                    )
                stored = replace(
                    notice,
                    revision=current.revision + 1,
                    updated_at=stamp,
                    updated_by=actor,
                )
                cursor = self.connection.execute(
                    """UPDATE project_administration_consent_notice
                       SET message = ?, is_enabled = ?, revision = ?,
                           updated_at = ?, updated_by = ?
                       WHERE tenant_id = ? AND project_id = ?
                         AND consent_type = ? AND revision = ?""",
                    (
                        stored.message,
                        1 if stored.is_enabled else 0,
                        stored.revision,
                        stamp,
                        actor,
                        notice.tenant_id,
                        notice.project_id,
                        notice.consent_type,
                        current.revision,
                    ),
                )
                if getattr(cursor, "rowcount", 1) != 1:
                    raise AdministrationRevisionConflict(
                        "ADMIN_CONSENT_REVISION_CONFLICT"
                    )
                action = "updated"
            self._append_audit(
                notice.tenant_id,
                notice.project_id,
                "consent_notice",
                notice.consent_type,
                action,
                actor,
                stamp,
                stored.revision,
                f"{stored.text_hash} "
                f"{'enabled' if stored.is_enabled else 'disabled'}",
            )
        return stored

    def list_consent_acceptances(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[ConsentAcceptance, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CONSENT_ACCEPTANCE_COLUMNS}
               FROM project_administration_consent_acceptance
               WHERE tenant_id = ? AND project_id = ? AND consent_type = ?
               ORDER BY user_id""",
            (tenant_id, project_id, consent_type),
        ).fetchall()
        return tuple(
            _consent_acceptance_from_row(tenant_id, project_id, row) for row in rows
        )

    def record_consent_acceptance(
        self, acceptance: ConsentAcceptance
    ) -> ConsentAcceptance:
        """Store one user's answer against the text they were shown (p.38, p.168).

        A later answer replaces the earlier one, which is how the user-side Forget
        User Acceptance and a re-consent after an edit both land.
        """

        acceptance.validate()
        with self.connection:
            notice = self.read_consent_notice(
                acceptance.tenant_id,
                acceptance.project_id,
                acceptance.consent_type,
            )
            if notice is None:
                raise AdministrationPersistenceError("ADMIN_CONSENT_NOTICE_NOT_FOUND")
            stored = replace(acceptance, accepted_text_hash=notice.text_hash)
            self.connection.execute(
                """INSERT INTO project_administration_consent_acceptance
                       (tenant_id, project_id, consent_type, user_id, decision,
                        responded_at, responded_by, accepted_text_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (tenant_id, project_id, consent_type, user_id)
                   DO UPDATE SET decision = excluded.decision,
                                 responded_at = excluded.responded_at,
                                 responded_by = excluded.responded_by,
                                 accepted_text_hash = excluded.accepted_text_hash""",
                (
                    stored.tenant_id,
                    stored.project_id,
                    stored.consent_type,
                    stored.user_id,
                    stored.decision,
                    stored.responded_at,
                    stored.responded_by,
                    stored.accepted_text_hash,
                ),
            )
            self._append_audit(
                stored.tenant_id,
                stored.project_id,
                "consent_acceptance",
                f"{stored.consent_type}/{stored.user_id}",
                stored.decision,
                _actor(stored.responded_by),
                stored.responded_at,
                1,
                stored.consent_type,
            )
        return stored

    def list_user_consent_status(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[tuple[str, str, str], ...]:
        """(user_id, Status, Modified Date) for the Status of User Acceptance tab.

        ch.14 printed p.168 gives the column pair this serves, and ch.12 printed p.3
        the three states it reports; an answer given to text that has since been
        edited counts as Not Responded, per the rule on printed p.38.
        """

        notice = self.read_consent_notice(tenant_id, project_id, consent_type)
        return tuple(
            (row.user_id, row.status_for(notice), row.responded_at)
            for row in self.list_consent_acceptances(
                tenant_id, project_id, consent_type
            )
        )

    def consent_user_status(
        self, tenant_id: str, project_id: str, consent_type: str, user_id: str
    ) -> str:
        """The one-user read the login and action gates ask before proceeding."""

        row = self.connection.execute(
            f"""SELECT {_CONSENT_ACCEPTANCE_COLUMNS}
               FROM project_administration_consent_acceptance
               WHERE tenant_id = ? AND project_id = ? AND consent_type = ?
                 AND user_id = ?""",
            (tenant_id, project_id, consent_type, user_id),
        ).fetchone()
        if row is None:
            return CONSENT_STATUS_UNRESPONDED
        acceptance = _consent_acceptance_from_row(tenant_id, project_id, row)
        return acceptance.status_for(
            self.read_consent_notice(tenant_id, project_id, consent_type)
        )

    def forget_all_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> int:
        """ch.12 printed p.3: "To reset all users status of this consent notice
        type, click Forget All User Acceptance." ch.14 printed p.168 makes the scope
        explicit: it sets the status for all users "for this consent notice type"."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        with self.connection:
            cursor = self.connection.execute(
                """DELETE FROM project_administration_consent_acceptance
                   WHERE tenant_id = ? AND project_id = ? AND consent_type = ?""",
                (tenant_id, project_id, consent_type),
            )
            removed = int(getattr(cursor, "rowcount", 0) or 0)
            self._append_audit(
                tenant_id,
                project_id,
                "consent_notice",
                consent_type,
                "forget_all",
                actor,
                stamp,
                1,
                str(removed),
            )
        return removed

    def forget_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        user_id: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> bool:
        """ch.14 printed p.112: "Click this button if you want to withdraw your
        previous agreements to consent notices" (User Preferences, Personal
        Information tab)."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        with self.connection:
            cursor = self.connection.execute(
                """DELETE FROM project_administration_consent_acceptance
                   WHERE tenant_id = ? AND project_id = ? AND consent_type = ?
                     AND user_id = ?""",
                (tenant_id, project_id, consent_type, user_id),
            )
            removed = bool(getattr(cursor, "rowcount", 0))
            self._append_audit(
                tenant_id,
                project_id,
                "consent_acceptance",
                f"{consent_type}/{user_id}",
                "forgotten",
                actor,
                stamp,
                1,
                consent_type,
            )
        return removed

    def record_consent_email_request(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
        recipients: tuple[str, ...],
    ) -> int:
        """ch.12 printed p.3: "To email users who have rejected or not responded to
        a consent notice click Email."

        The page names the button and its audience; what the platform does with the
        request is nowhere in the corpus, so the conservative path is to record it -
        the type, the actor, how many users it names - and claim no delivery, because
        CUBI ships no mail transport (row 113 "Enter email settings" is the blocker).
        Send Email on a status-update card already answers the same way
        (src/construction_pm/status_update.py:1242-1269).
        """

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        with self.connection:
            self._append_audit(
                tenant_id,
                project_id,
                "consent_notice",
                consent_type,
                "email",
                actor,
                stamp,
                1,
                str(len(recipients)),
            )
        return len(recipients)

    def list_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> tuple[NotebookNote, ...]:
        """One subject's notebook, oldest entry first (printed p. 67's row order)."""

        rows = self.connection.execute(
            f"""SELECT {_NOTEBOOK_COLUMNS}
               FROM project_administration_notebook_note
               WHERE tenant_id = ? AND project_id = ?
                 AND entity_kind = ? AND entity_id = ?
               ORDER BY created_at, note_id""",
            (tenant_id, project_id, entity_kind, entity_id),
        ).fetchall()
        return tuple(_notebook_from_row(tenant_id, project_id, row) for row in rows)

    def read_notebook_note(
        self, tenant_id: str, project_id: str, note_id: str
    ) -> NotebookNote | None:
        row = self.connection.execute(
            f"""SELECT {_NOTEBOOK_COLUMNS}
               FROM project_administration_notebook_note
               WHERE tenant_id = ? AND project_id = ? AND note_id = ?""",
            (tenant_id, project_id, note_id),
        ).fetchone()
        return None if row is None else _notebook_from_row(tenant_id, project_id, row)

    def count_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> int:
        return int(
            self.connection.execute(
                """SELECT COUNT(*) FROM project_administration_notebook_note
                   WHERE tenant_id = ? AND project_id = ?
                     AND entity_kind = ? AND entity_id = ?""",
                (tenant_id, project_id, entity_kind, entity_id),
            ).fetchone()[0]
        )

    def create_notebook_note(
        self, note: NotebookNote, *, actor_id: str, occurred_at: datetime
    ) -> NotebookNote:
        """Add one entry to a subject's notebook (p. 67: "Click Add")."""

        note.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        with self.connection:
            if self.count_notebook_notes(
                note.tenant_id, note.project_id, note.entity_kind, note.entity_id
            ) >= NOTEBOOKS_PER_SUBJECT_MAX:
                raise AdministrationPersistenceError("NOTEBOOK_NOTE_LIMIT_REACHED")
            stored = replace(
                note, created_at=stamp, updated_at=stamp, updated_by=actor, revision=1
            )
            self.connection.execute(
                """INSERT INTO project_administration_notebook_note
                       (tenant_id, project_id, note_id, entity_kind, entity_id,
                        topic_code, body, author, created_at, revision,
                        updated_at, updated_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    stored.tenant_id,
                    stored.project_id,
                    stored.note_id,
                    stored.entity_kind,
                    stored.entity_id,
                    stored.topic_code,
                    stored.body,
                    stored.author,
                    stored.created_at,
                    stored.revision,
                    stored.updated_at,
                    stored.updated_by,
                ),
            )
            self._append_audit(
                stored.tenant_id,
                stored.project_id,
                "notebook_note",
                stored.note_id,
                "created",
                actor,
                stamp,
                stored.revision,
                f"{stored.entity_kind}:{stored.entity_id} topic={stored.topic_code}",
            )
        return stored

    def update_notebook_note(
        self,
        note: NotebookNote,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> NotebookNote:
        """Modify one stored entry, guarded on the revision the caller read."""

        note.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_notebook_note(
                note.tenant_id, note.project_id, note.note_id
            )
            if current is None:
                raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
            # The subject is not editable from the tab: a note belongs to the
            # record it was written on, and moving one between records would
            # make the row's own identity depend on a click order no page prints.
            stored = replace(
                note,
                entity_kind=current.entity_kind,
                entity_id=current.entity_id,
                created_at=current.created_at,
                author=current.author,
                revision=current.revision + 1,
                updated_at=stamp,
                updated_by=actor,
            )
            cursor = self.connection.execute(
                """UPDATE project_administration_notebook_note
                      SET topic_code = ?, body = ?, revision = ?,
                          updated_at = ?, updated_by = ?
                   WHERE tenant_id = ? AND project_id = ?
                     AND note_id = ? AND revision = ?""",
                (
                    stored.topic_code,
                    stored.body,
                    stored.revision,
                    stamp,
                    actor,
                    note.tenant_id,
                    note.project_id,
                    note.note_id,
                    current.revision,
                ),
            )
            if getattr(cursor, "rowcount", 1) != 1:
                raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
            self._append_audit(
                stored.tenant_id,
                stored.project_id,
                "notebook_note",
                stored.note_id,
                "updated",
                actor,
                stamp,
                stored.revision,
                f"{stored.entity_kind}:{stored.entity_id} topic={stored.topic_code}",
            )
        return stored

    def delete_notebook_note(
        self,
        tenant_id: str,
        project_id: str,
        note_id: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        """Remove one entry (p. 67: "Click Delete"). The audit row survives it."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_notebook_note(tenant_id, project_id, note_id)
            if current is None:
                raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
            cursor = self.connection.execute(
                """DELETE FROM project_administration_notebook_note
                   WHERE tenant_id = ? AND project_id = ?
                     AND note_id = ? AND revision = ?""",
                (tenant_id, project_id, note_id, current.revision),
            )
            if getattr(cursor, "rowcount", 1) != 1:
                raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
            self._append_audit(
                tenant_id,
                project_id,
                "notebook_note",
                note_id,
                "deleted",
                actor,
                stamp,
                current.revision,
                f"{current.entity_kind}:{current.entity_id} topic={current.topic_code}",
            )

    def _append_audit(
        self,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        action: str,
        actor_id: str,
        occurred_at: str,
        revision: int,
        details: str,
    ) -> None:
        self.connection.execute(
            """INSERT INTO project_administration_audit
                   (tenant_id, project_id, entity_kind, entity_id, action,
                    actor_id, occurred_at, revision, details)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tenant_id,
                project_id,
                entity_kind,
                entity_id,
                action,
                actor_id,
                occurred_at,
                revision,
                details,
            ),
        )


class PostgresAdministrationStore:
    """PostgreSQL twin of :class:`SQLiteAdministrationStore`.

    The store uses ``%s`` placeholders and never commits implicitly: the
    application's transaction manager owns the transaction, so a preference or
    dictionary change, its idempotency record and its audit row either all
    become visible or all roll back together. Writes carry their expected
    revision into the statement so a stale editor cannot overwrite a newer
    record.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_preferences (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                unit_of_measure TEXT NOT NULL,
                date_display TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                fiscal_year_start_month INTEGER NOT NULL,
                wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
                view_currency TEXT NOT NULL DEFAULT '',
                password_policy_enabled INTEGER NOT NULL DEFAULT 1,
                code_separator TEXT NOT NULL DEFAULT '',
                week_start_day TEXT NOT NULL DEFAULT '',
                default_activity_duration TEXT NOT NULL DEFAULT '',
                invalid_document_types TEXT NOT NULL DEFAULT '',
                exception_sites TEXT NOT NULL DEFAULT '[]',
                id_lengths TEXT NOT NULL DEFAULT '{}',
                data_limits TEXT NOT NULL DEFAULT '{}',
                time_periods TEXT NOT NULL DEFAULT '{}',
                online_help_url TEXT NOT NULL DEFAULT 'http://docs.oracle.com/cd/E63417_01_01/client_help/',
                online_help_f1_enabled INTEGER NOT NULL DEFAULT 0,
                industry_type TEXT NOT NULL DEFAULT '',
                summarize_periods TEXT NOT NULL DEFAULT '{}',
                earned_value TEXT NOT NULL DEFAULT '{}',
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_currency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency_id TEXT NOT NULL,
                name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                exchange_rate TEXT NOT NULL,
                is_base INTEGER NOT NULL,
                decimal_separator TEXT NOT NULL,
                thousands_separator TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                negative_format TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, currency_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_consent_notice (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                consent_type TEXT NOT NULL,
                message TEXT NOT NULL,
                is_enabled INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, consent_type)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_consent_acceptance (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                consent_type TEXT NOT NULL,
                user_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                responded_at TEXT NOT NULL,
                responded_by TEXT NOT NULL,
                accepted_text_hash TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (tenant_id, project_id, consent_type, user_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_dictionary (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                dictionary_code TEXT NOT NULL,
                entry_id TEXT NOT NULL,
                label TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                is_active INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                parent_entry_id TEXT,
                attributes TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (tenant_id, project_id, dictionary_code, entry_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                details TEXT NOT NULL
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, idempotency_key)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_notebook_note (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                note_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                topic_code TEXT NOT NULL,
                body TEXT NOT NULL,
                author TEXT NOT NULL,
                created_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (tenant_id, project_id, note_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS admin_notebook_note_subject
               ON project_administration_notebook_note
                  (tenant_id, project_id, entity_kind, entity_id, created_at)"""
        )
        # Databases created before the Notebook work have neither the table nor
        # its index. CREATE ... IF NOT EXISTS is the whole convergence: the note
        # is a new object with no older shape to migrate from, so an existing
        # project keeps its rows and simply starts storing the next one.
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_admin_audit_scope
               ON project_administration_audit
                  (tenant_id, project_id, occurred_at DESC)"""
        )
        # Databases created before the Admin Categories work get the new columns
        # in place; G57530-01 §5 keeps the WBS category name and the hierarchy
        # beside the existing rows rather than requiring a rebuild. §6 adds the
        # view currency beside the base one.
        for statement in (
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase'",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS view_currency TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS id_lengths TEXT NOT NULL DEFAULT '{}'",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS data_limits TEXT NOT NULL DEFAULT '{}'",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS time_periods TEXT NOT NULL DEFAULT '{}'",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS online_help_url TEXT NOT NULL DEFAULT"
            f" '{ONLINE_HELP_DEFAULT_URL}'",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS online_help_f1_enabled INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS industry_type TEXT NOT NULL DEFAULT ''",
            # Options tab, "Select summarization periods" section: one JSON cell beside the
            # three tab cells above it, defaulting to the unset section ch. 14 printed p. 108
            # describes (By calendar marked, both intervals at month).
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS summarize_periods TEXT NOT NULL DEFAULT '{}'",
            # Earned Value tab: one JSON cell beside the summarization section, defaulting
            # to the three values CUBI measured with before the tab existed, which is what
            # EarnedValueDefaults.from_json reads an empty cell as.
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS earned_value TEXT NOT NULL DEFAULT '{}'",
            "ALTER TABLE project_administration_dictionary ADD COLUMN IF NOT"
            " EXISTS parent_entry_id TEXT",
            "ALTER TABLE project_administration_dictionary ADD COLUMN IF NOT"
            " EXISTS attributes TEXT NOT NULL DEFAULT '{}'",
        ):
            self.connection.execute(statement)

    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences:
        row = self.connection.execute(
            """SELECT currency, unit_of_measure, date_display, decimal_places,
                      fiscal_year_start_month, wbs_category_name, view_currency,
                      password_policy_enabled, code_separator, week_start_day,
                      default_activity_duration, invalid_document_types,
                      exception_sites, id_lengths, data_limits, time_periods,
                      online_help_url, online_help_f1_enabled, industry_type,
                      revision, updated_at, updated_by, summarize_periods,
                      earned_value
               FROM project_administration_preferences
               WHERE tenant_id = %s AND project_id = %s""",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return AdministrationPreferences(
                tenant_id=tenant_id, project_id=project_id
            )
        return AdministrationPreferences(
            tenant_id=tenant_id,
            project_id=project_id,
            currency=row[0],
            unit_of_measure=row[1],
            date_display=row[2],
            decimal_places=row[3],
            fiscal_year_start_month=row[4],
            wbs_category_name=row[5],
            view_currency=row[6],
            password_policy_enabled=bool(row[7]),
            code_separator=row[8],
            week_start_day=row[9],
            default_activity_duration=row[10],
            invalid_document_types=row[11],
            exception_sites=sites_from_json(row[12]),
            id_lengths=IdLengths.from_json(row[13]),
            data_limits=DataLimits.from_json(row[14]),
            time_periods=TimePeriods.from_json(row[15]),
            online_help_url=row[16],
            online_help_f1_enabled=bool(row[17]),
            industry_type=row[18],
            revision=row[19],
            updated_at=row[20],
            updated_by=row[21],
            # The section is read last so the twenty indices above keep their meaning for
            # every existing row and every existing reader.
            summarize_periods=SummarizePeriods.from_json(row[22]),
            # The tab is read last for the same reason the section above it is: every
            # index a reader already relies on keeps its meaning.
            earned_value=EarnedValueDefaults.from_json(row[23]),
            # A row came back, so the values above are the administrator's and not the shipped defaults.
            row_present=True,
        )

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        preferences.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        revision = expected_revision + 1
        result = self.connection.execute(
            """INSERT INTO project_administration_preferences
                   (tenant_id, project_id, currency, unit_of_measure,
                    date_display, decimal_places, fiscal_year_start_month,
                    wbs_category_name, view_currency,
                    password_policy_enabled, code_separator, week_start_day,
                    default_activity_duration, invalid_document_types,
                    exception_sites, id_lengths, data_limits, time_periods,
                    online_help_url, online_help_f1_enabled,
                    industry_type,
                    revision, updated_at, updated_by, summarize_periods,
                    earned_value)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id) DO UPDATE SET
                   currency = EXCLUDED.currency,
                   unit_of_measure = EXCLUDED.unit_of_measure,
                   date_display = EXCLUDED.date_display,
                   decimal_places = EXCLUDED.decimal_places,
                   fiscal_year_start_month = EXCLUDED.fiscal_year_start_month,
                   wbs_category_name = EXCLUDED.wbs_category_name,
                   view_currency = EXCLUDED.view_currency,
                   password_policy_enabled = EXCLUDED.password_policy_enabled,
                   code_separator = EXCLUDED.code_separator,
                   week_start_day = EXCLUDED.week_start_day,
                   default_activity_duration = EXCLUDED.default_activity_duration,
                   invalid_document_types = EXCLUDED.invalid_document_types,
                   exception_sites = EXCLUDED.exception_sites,
                   id_lengths = EXCLUDED.id_lengths,
                   data_limits = EXCLUDED.data_limits,
                   time_periods = EXCLUDED.time_periods,
                   online_help_url = EXCLUDED.online_help_url,
                   online_help_f1_enabled = EXCLUDED.online_help_f1_enabled,
                   industry_type = EXCLUDED.industry_type,
                   revision = EXCLUDED.revision,
                   updated_at = EXCLUDED.updated_at,
                   updated_by = EXCLUDED.updated_by,
                   summarize_periods = EXCLUDED.summarize_periods,
                   earned_value = EXCLUDED.earned_value
               WHERE project_administration_preferences.revision = %s""",
            (
                preferences.tenant_id,
                preferences.project_id,
                preferences.currency,
                preferences.unit_of_measure,
                preferences.date_display,
                preferences.decimal_places,
                preferences.fiscal_year_start_month,
                preferences.wbs_category_name,
                preferences.view_currency,
                1 if preferences.password_policy_enabled else 0,
                preferences.code_separator,
                preferences.week_start_day,
                preferences.default_activity_duration,
                preferences.invalid_document_types,
                sites_to_json(preferences.exception_sites),
                preferences.id_lengths.to_json(),
                preferences.data_limits.to_json(),
                preferences.time_periods.to_json(),
                preferences.online_help_url,
                1 if preferences.online_help_f1_enabled else 0,
                preferences.industry_type,
                revision,
                stamp,
                actor,
                preferences.summarize_periods.to_json(),
                preferences.earned_value.to_json(),
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_PREFERENCES_REVISION_CONFLICT"
            )
        self._append_audit(
            preferences.tenant_id,
            preferences.project_id,
            "preferences",
            "project-preferences",
            "updated",
            actor,
            stamp,
            revision,
            "",
        )
        return AdministrationPreferences(
            tenant_id=preferences.tenant_id,
            project_id=preferences.project_id,
            currency=preferences.currency,
            unit_of_measure=preferences.unit_of_measure,
            date_display=preferences.date_display,
            decimal_places=preferences.decimal_places,
            fiscal_year_start_month=preferences.fiscal_year_start_month,
            wbs_category_name=preferences.wbs_category_name,
            view_currency=preferences.view_currency,
            password_policy_enabled=preferences.password_policy_enabled,
            code_separator=preferences.code_separator,
            week_start_day=preferences.week_start_day,
            default_activity_duration=preferences.default_activity_duration,
            invalid_document_types=preferences.invalid_document_types,
            exception_sites=parse_exception_sites(preferences.exception_sites) or (),
            id_lengths=preferences.id_lengths,
            data_limits=preferences.data_limits,
            time_periods=preferences.time_periods,
            online_help_url=preferences.online_help_url,
            online_help_f1_enabled=preferences.online_help_f1_enabled,
            industry_type=preferences.industry_type,
            summarize_periods=preferences.summarize_periods,
            earned_value=preferences.earned_value,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            # The write just stored this row, so the record the caller reads back is a saved one.
            row_present=True,
        )

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]:
        if dictionary_code is not None and dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        query = (
            """SELECT dictionary_code, entry_id, label, sequence, is_active,
                      revision, updated_at, updated_by, parent_entry_id,
                      attributes
               FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s"""
        )
        params: list[object] = [tenant_id, project_id]
        if dictionary_code:
            query += " AND dictionary_code = %s"
            params.append(dictionary_code)
        if not include_inactive:
            query += " AND is_active = 1"
        if search:
            pattern = f"%{search}%"
            query += " AND (entry_id LIKE %s OR label LIKE %s)"
            params.extend([pattern, pattern])
        query += " ORDER BY dictionary_code, sequence, entry_id"
        return tuple(
            DictionaryEntry(
                tenant_id=tenant_id,
                project_id=project_id,
                dictionary_code=row[0],
                entry_id=row[1],
                label=row[2],
                sequence=row[3],
                is_active=bool(row[4]),
                revision=row[5],
                updated_at=row[6],
                updated_by=row[7],
                parent_entry_id=row[8],
                attributes=_normalize_attributes(row[0], _load_attributes(row[9])),
            )
            for row in self.connection.execute(query, tuple(params)).fetchall()
        )

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry:
        row = self.connection.execute(
            """SELECT label, sequence, is_active, revision, updated_at, updated_by,
                      parent_entry_id, attributes
               FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s""",
            (tenant_id, project_id, dictionary_code, entry_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
        return DictionaryEntry(
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_id=entry_id,
            label=row[0],
            sequence=row[1],
            is_active=bool(row[2]),
            revision=row[3],
            updated_at=row[4],
            updated_by=row[5],
            parent_entry_id=row[6],
            attributes=_normalize_attributes(
                dictionary_code, _load_attributes(row[7])
            ),
        )

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "dictionary_code": entry.dictionary_code,
                    "entry_id": entry.entry_id,
                    "label": entry.label,
                    "sequence": entry.sequence,
                    "is_active": entry.is_active,
                    "parent_entry_id": entry.parent_entry_id,
                    "attributes": dict(entry.attributes),
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        cached = self.connection.execute(
            """SELECT request_hash, response_json
               FROM project_administration_idempotency
               WHERE tenant_id = %s AND project_id = %s
                 AND idempotency_key = %s""",
            (entry.tenant_id, entry.project_id, key),
        ).fetchone()
        if cached is not None:
            if cached[0] != request_hash:
                raise AdministrationIdempotencyReuse("ADMIN_IDEMPOTENCY_KEY_REUSE")
            payload = json.loads(cached[1])
            return DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=payload["dictionary_code"],
                entry_id=payload["entry_id"],
                label=payload["label"],
                sequence=payload["sequence"],
                is_active=payload["is_active"],
                revision=payload["revision"],
                updated_at=payload["updated_at"],
                updated_by=payload["updated_by"],
                parent_entry_id=payload.get("parent_entry_id"),
                attributes=_normalize_attributes(
                    payload["dictionary_code"],
                    _load_attributes(payload.get("attributes")),
                ),
            )
        _validate_entry_parent(self, entry)
        revision = 1
        result = self.connection.execute(
            """INSERT INTO project_administration_dictionary
                   (tenant_id, project_id, dictionary_code, entry_id, label,
                    sequence, is_active, revision, updated_at, updated_by,
                    parent_entry_id, attributes)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, dictionary_code, entry_id)
               DO NOTHING""",
            (
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
                entry.label,
                entry.sequence,
                1 if entry.is_active else 0,
                revision,
                stamp,
                actor,
                entry.parent_entry_id,
                _dump_attributes(entry.attributes),
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationPersistenceError(
                "ADMIN_DICTIONARY_ID_ALREADY_EXISTS"
            )
        stored = DictionaryEntry(
            tenant_id=entry.tenant_id,
            project_id=entry.project_id,
            dictionary_code=entry.dictionary_code,
            entry_id=entry.entry_id,
            label=entry.label,
            sequence=entry.sequence,
            is_active=entry.is_active,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            parent_entry_id=entry.parent_entry_id,
            attributes=dict(entry.attributes),
        )
        self.connection.execute(
            """INSERT INTO project_administration_idempotency
                   (tenant_id, project_id, idempotency_key, request_hash,
                    response_json)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, idempotency_key) DO NOTHING""",
            (
                entry.tenant_id,
                entry.project_id,
                key,
                request_hash,
                json.dumps(stored.as_dict(), sort_keys=True),
            ),
        )
        self._append_audit(
            entry.tenant_id,
            entry.project_id,
            "dictionary",
            f"{entry.dictionary_code}/{entry.entry_id}",
            "created",
            actor,
            stamp,
            revision,
            stored.label,
        )
        return stored

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_dictionary_entry(
            entry.tenant_id,
            entry.project_id,
            entry.dictionary_code,
            entry.entry_id,
        )
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        _validate_entry_parent(self, entry)
        revision = current.revision + 1
        result = self.connection.execute(
            """UPDATE project_administration_dictionary
               SET label = %s, sequence = %s, is_active = %s, revision = %s,
                   updated_at = %s, updated_by = %s, parent_entry_id = %s,
                   attributes = %s
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s
                 AND revision = %s""",
            (
                entry.label,
                entry.sequence,
                1 if entry.is_active else 0,
                revision,
                stamp,
                actor,
                entry.parent_entry_id,
                _dump_attributes(entry.attributes),
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        stored = DictionaryEntry(
            tenant_id=entry.tenant_id,
            project_id=entry.project_id,
            dictionary_code=entry.dictionary_code,
            entry_id=entry.entry_id,
            label=entry.label,
            sequence=entry.sequence,
            is_active=entry.is_active,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            parent_entry_id=entry.parent_entry_id,
            attributes=dict(entry.attributes),
        )
        self._append_audit(
            entry.tenant_id,
            entry.project_id,
            "dictionary",
            f"{entry.dictionary_code}/{entry.entry_id}",
            "updated",
            actor,
            stamp,
            revision,
            stored.label,
        )
        return stored

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_dictionary_entry(
            tenant_id, project_id, dictionary_code, entry_id
        )
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        result = self.connection.execute(
            """DELETE FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s
                 AND revision = %s""",
            (
                tenant_id,
                project_id,
                dictionary_code,
                entry_id,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        self._append_audit(
            tenant_id,
            project_id,
            "dictionary",
            f"{dictionary_code}/{entry_id}",
            "deleted",
            actor,
            stamp,
            current.revision + 1,
            current.label,
        )

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]:
        rows = self.connection.execute(
            """SELECT entity_kind, entity_id, action, actor_id, occurred_at,
                      revision, details
               FROM project_administration_audit
               WHERE tenant_id = %s AND project_id = %s
               ORDER BY occurred_at DESC, revision DESC""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            AdministrationAuditEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                entity_kind=row[0],
                entity_id=row[1],
                action=row[2],
                actor_id=row[3],
                occurred_at=row[4],
                revision=row[5],
                details=row[6],
            )
            for row in rows
        )

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _count_entry_references(
            self.connection,
            postgres=True,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _detach_entry_assignments(
            self.connection,
            postgres=True,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def list_currencies(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdminCurrency, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CURRENCY_COLUMNS}
               FROM project_administration_currency
               WHERE tenant_id = %s AND project_id = %s
               ORDER BY is_base DESC, currency_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            _currency_from_row(tenant_id, project_id, row) for row in rows
        )

    def read_currency(
        self, tenant_id: str, project_id: str, currency_id: str
    ) -> AdminCurrency:
        row = self.connection.execute(
            f"""SELECT {_CURRENCY_COLUMNS}
               FROM project_administration_currency
               WHERE tenant_id = %s AND project_id = %s AND currency_id = %s""",
            (tenant_id, project_id, currency_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_CURRENCY_NOT_FOUND")
        return _currency_from_row(tenant_id, project_id, row)

    def ensure_base_currency(
        self, tenant_id: str, project_id: str, *, actor_id: str, occurred_at: datetime
    ) -> AdminCurrency:
        """Create the one base row from the stored base-currency preference."""
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        existing = self.connection.execute(
            """SELECT currency_id FROM project_administration_currency
               WHERE tenant_id = %s AND project_id = %s AND is_base = 1
               LIMIT 1""",
            (tenant_id, project_id),
        ).fetchone()
        if existing is not None:
            return self.read_currency(tenant_id, project_id, str(existing[0]))
        preferences = self.read_preferences(tenant_id, project_id)
        stored = replace(
            base_currency_projection(preferences),
            revision=1,
            updated_at=stamp,
            updated_by=actor,
        )
        stored.validate()
        inserted = self.connection.execute(
            """INSERT INTO project_administration_currency
                   (tenant_id, project_id, currency_id, name, symbol,
                    exchange_rate, is_base, decimal_separator,
                    thousands_separator, decimal_places, negative_format,
                    revision, updated_at, updated_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, currency_id) DO NOTHING""",
            (
                stored.tenant_id,
                stored.project_id,
                stored.currency_id,
                stored.name,
                stored.symbol,
                str(stored.exchange_rate),
                1,
                stored.decimal_separator,
                stored.thousands_separator,
                stored.decimal_places,
                stored.negative_format,
                1,
                stamp,
                actor,
            ),
        )
        if getattr(inserted, "rowcount", 1) == 1:
            self._append_audit(
                tenant_id,
                project_id,
                "currency",
                stored.currency_id,
                "created",
                actor,
                stamp,
                1,
                "base",
            )
        return self.read_currency(
            tenant_id, project_id, stored.currency_id
        )

    def create_currency(
        self,
        currency: AdminCurrency,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        currency.validate()
        if currency.is_base:
            # §6 p.53: "You cannot mark or clear this check box."
            raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_LOCKED")
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = _currency_request_hash(currency)
        cached = self.connection.execute(
            """SELECT request_hash, response_json
               FROM project_administration_idempotency
               WHERE tenant_id = %s AND project_id = %s AND idempotency_key = %s""",
            (currency.tenant_id, currency.project_id, key),
        ).fetchone()
        if cached is not None:
            if cached[0] != request_hash:
                raise AdministrationIdempotencyReuse("ADMIN_IDEMPOTENCY_KEY_REUSE")
            return _currency_from_payload(
                currency.tenant_id, currency.project_id, json.loads(cached[1])
            )
        if not self.list_currencies(currency.tenant_id, currency.project_id):
            raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_MISSING")
        revision = 1
        result = self.connection.execute(
            """INSERT INTO project_administration_currency
                   (tenant_id, project_id, currency_id, name, symbol,
                    exchange_rate, is_base, decimal_separator,
                    thousands_separator, decimal_places, negative_format,
                    revision, updated_at, updated_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, currency_id) DO NOTHING""",
            (
                currency.tenant_id,
                currency.project_id,
                currency.currency_id,
                currency.name,
                currency.symbol,
                str(currency.exchange_rate),
                0,
                currency.decimal_separator,
                currency.thousands_separator,
                currency.decimal_places,
                currency.negative_format,
                revision,
                stamp,
                actor,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationPersistenceError(
                "ADMIN_CURRENCY_ID_ALREADY_EXISTS"
            )
        stored = replace(
            currency, revision=revision, updated_at=stamp, updated_by=actor
        )
        self.connection.execute(
            """INSERT INTO project_administration_idempotency
                   (tenant_id, project_id, idempotency_key, request_hash,
                    response_json)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, idempotency_key) DO NOTHING""",
            (
                currency.tenant_id,
                currency.project_id,
                key,
                request_hash,
                json.dumps(stored.as_dict(), sort_keys=True),
            ),
        )
        self._append_audit(
            currency.tenant_id,
            currency.project_id,
            "currency",
            stored.currency_id,
            "created",
            actor,
            stamp,
            revision,
            stored.name,
        )
        return stored

    def update_currency(
        self,
        currency: AdminCurrency,
        *,
        current_currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        currency.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_currency(
            currency.tenant_id, currency.project_id, current_currency_id
        )
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict("ADMIN_CURRENCY_REVISION_CONFLICT")
        if current.is_base:
            # §6 p.53: reconfiguring the base row may change its ID, name,
            # symbol and appearance; the rate stays 1.0 and the Base check box
            # stays marked because it cannot be cleared.
            currency = replace(currency, exchange_rate=BASE_EXCHANGE_RATE, is_base=True)
        elif currency.is_base:
            raise AdministrationPersistenceError("ADMIN_CURRENCY_BASE_LOCKED")
        if currency.currency_id != current.currency_id:
            taken = self.connection.execute(
                """SELECT 1 FROM project_administration_currency
                   WHERE tenant_id = %s AND project_id = %s AND currency_id = %s""",
                (currency.tenant_id, currency.project_id, currency.currency_id),
            ).fetchone()
            if taken is not None:
                raise AdministrationPersistenceError(
                    "ADMIN_CURRENCY_ID_ALREADY_EXISTS"
                )
        revision = current.revision + 1
        stored = replace(
            currency, revision=revision, updated_at=stamp, updated_by=actor
        )
        result = self.connection.execute(
            """UPDATE project_administration_currency
               SET currency_id = %s, name = %s, symbol = %s, exchange_rate = %s,
                   is_base = %s, decimal_separator = %s,
                   thousands_separator = %s, decimal_places = %s,
                   negative_format = %s, revision = %s, updated_at = %s,
                   updated_by = %s
               WHERE tenant_id = %s AND project_id = %s AND currency_id = %s
                 AND revision = %s""",
            (
                stored.currency_id,
                stored.name,
                stored.symbol,
                str(stored.exchange_rate),
                1 if stored.is_base else 0,
                stored.decimal_separator,
                stored.thousands_separator,
                stored.decimal_places,
                stored.negative_format,
                revision,
                stamp,
                actor,
                currency.tenant_id,
                currency.project_id,
                current_currency_id,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict("ADMIN_CURRENCY_REVISION_CONFLICT")
        if stored.currency_id != current.currency_id:
            # Both preferences fields hold a currency code, so a re-keyed row
            # (§6 p.53 changes the base currency by retyping its ID) has to carry
            # them with it instead of leaving a dangling code behind.
            self._retarget_preferences_currency(
                currency.tenant_id,
                currency.project_id,
                old_currency_id=current_currency_id,
                new_currency_id=stored.currency_id,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
        self._append_audit(
            currency.tenant_id,
            currency.project_id,
            "currency",
            stored.currency_id,
            "updated",
            actor,
            stamp,
            revision,
            stored.name,
        )
        return stored

    def _retarget_preferences_currency(
        self,
        tenant_id: str,
        project_id: str,
        *,
        old_currency_id: str,
        new_currency_id: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        """Follow a currency re-key inside the preferences row."""

        preferences = self.read_preferences(tenant_id, project_id)
        if (
            preferences.currency != old_currency_id
            and preferences.view_currency != old_currency_id
        ):
            return
        self.write_preferences(
            replace(
                preferences,
                currency=(
                    new_currency_id
                    if preferences.currency == old_currency_id
                    else preferences.currency
                ),
                view_currency=(
                    new_currency_id
                    if preferences.view_currency == old_currency_id
                    else preferences.view_currency
                ),
            ),
            expected_revision=preferences.revision,
            actor_id=actor_id,
            occurred_at=occurred_at,
        )

    def delete_currency(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_currency(tenant_id, project_id, currency_id)
        if current.is_base:
            # §6 p.53: the base row is reconfigured, not deleted.
            raise AdministrationPersistenceError("ADMIN_CURRENCY_IS_BASE")
        result = self.connection.execute(
            """DELETE FROM project_administration_currency
               WHERE tenant_id = %s AND project_id = %s AND currency_id = %s
                 AND revision = %s""",
            (tenant_id, project_id, currency_id, expected_revision),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict("ADMIN_CURRENCY_REVISION_CONFLICT")
        # A view currency that disappears cannot stay selected for display.
        self.connection.execute(
            """UPDATE project_administration_preferences SET view_currency = ''
               WHERE tenant_id = %s AND project_id = %s AND view_currency = %s""",
            (tenant_id, project_id, currency_id),
        )
        self._append_audit(
            tenant_id,
            project_id,
            "currency",
            currency_id,
            "deleted",
            actor,
            stamp,
            current.revision + 1,
            current.name,
        )

    # ------------------------------------------------------------ consent notices
    # The Consent Notice tab configures one type (ch.12 printed p.2, ch.14 printed
    # p.38) and the Status of User Acceptance tab reads the answers back (ch.12
    # printed p.3, ch.14 printed p.168). Placeholder style is the only difference
    # from the SQLite twin.

    def list_consent_notices(
        self, tenant_id: str, project_id: str
    ) -> tuple[ConsentNotice, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CONSENT_COLUMNS}
               FROM project_administration_consent_notice
               WHERE tenant_id = %s AND project_id = %s
               ORDER BY consent_type""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_consent_from_row(tenant_id, project_id, row) for row in rows)

    def read_consent_notice(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> ConsentNotice | None:
        row = self.connection.execute(
            f"""SELECT {_CONSENT_COLUMNS}
               FROM project_administration_consent_notice
               WHERE tenant_id = %s AND project_id = %s AND consent_type = %s""",
            (tenant_id, project_id, consent_type),
        ).fetchone()
        return None if row is None else _consent_from_row(tenant_id, project_id, row)

    def save_consent_notice(
        self,
        notice: ConsentNotice,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> ConsentNotice:
        """Write the Consent Message and Enable Consent Notice of one type (p.2)."""

        notice.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_consent_notice(
            notice.tenant_id, notice.project_id, notice.consent_type
        )
        if current is None:
            # Revision 0 is the draft the tab shows for a type nobody has
            # configured yet; anything else means the caller read a stale row.
            if expected_revision:
                raise AdministrationRevisionConflict("ADMIN_CONSENT_REVISION_CONFLICT")
            stored = replace(notice, revision=1, updated_at=stamp, updated_by=actor)
            self.connection.execute(
                """INSERT INTO project_administration_consent_notice
                       (tenant_id, project_id, consent_type, message,
                        is_enabled, revision, updated_at, updated_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    stored.tenant_id,
                    stored.project_id,
                    stored.consent_type,
                    stored.message,
                    1 if stored.is_enabled else 0,
                    stored.revision,
                    stamp,
                    actor,
                ),
            )
            action = "created"
        else:
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict("ADMIN_CONSENT_REVISION_CONFLICT")
            stored = replace(
                notice,
                revision=current.revision + 1,
                updated_at=stamp,
                updated_by=actor,
            )
            cursor = self.connection.execute(
                """UPDATE project_administration_consent_notice
                   SET message = %s, is_enabled = %s, revision = %s,
                       updated_at = %s, updated_by = %s
                   WHERE tenant_id = %s AND project_id = %s
                     AND consent_type = %s AND revision = %s""",
                (
                    stored.message,
                    1 if stored.is_enabled else 0,
                    stored.revision,
                    stamp,
                    actor,
                    notice.tenant_id,
                    notice.project_id,
                    notice.consent_type,
                    current.revision,
                ),
            )
            if getattr(cursor, "rowcount", 1) != 1:
                raise AdministrationRevisionConflict("ADMIN_CONSENT_REVISION_CONFLICT")
            action = "updated"
        self._append_audit(
            notice.tenant_id,
            notice.project_id,
            "consent_notice",
            notice.consent_type,
            action,
            actor,
            stamp,
            stored.revision,
            f"{stored.text_hash} "
            f"{'enabled' if stored.is_enabled else 'disabled'}",
        )
        return stored

    def list_consent_acceptances(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[ConsentAcceptance, ...]:
        rows = self.connection.execute(
            f"""SELECT {_CONSENT_ACCEPTANCE_COLUMNS}
               FROM project_administration_consent_acceptance
               WHERE tenant_id = %s AND project_id = %s AND consent_type = %s
               ORDER BY user_id""",
            (tenant_id, project_id, consent_type),
        ).fetchall()
        return tuple(
            _consent_acceptance_from_row(tenant_id, project_id, row) for row in rows
        )

    def record_consent_acceptance(
        self, acceptance: ConsentAcceptance
    ) -> ConsentAcceptance:
        """Store one user's answer against the text they were shown (p.38, p.168)."""

        acceptance.validate()
        notice = self.read_consent_notice(
            acceptance.tenant_id, acceptance.project_id, acceptance.consent_type
        )
        if notice is None:
            raise AdministrationPersistenceError("ADMIN_CONSENT_NOTICE_NOT_FOUND")
        stored = replace(acceptance, accepted_text_hash=notice.text_hash)
        self.connection.execute(
            """INSERT INTO project_administration_consent_acceptance
                   (tenant_id, project_id, consent_type, user_id, decision,
                    responded_at, responded_by, accepted_text_hash)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, consent_type, user_id)
               DO UPDATE SET decision = excluded.decision,
                             responded_at = excluded.responded_at,
                             responded_by = excluded.responded_by,
                             accepted_text_hash = excluded.accepted_text_hash""",
            (
                stored.tenant_id,
                stored.project_id,
                stored.consent_type,
                stored.user_id,
                stored.decision,
                stored.responded_at,
                stored.responded_by,
                stored.accepted_text_hash,
            ),
        )
        self._append_audit(
            stored.tenant_id,
            stored.project_id,
            "consent_acceptance",
            f"{stored.consent_type}/{stored.user_id}",
            stored.decision,
            _actor(stored.responded_by),
            stored.responded_at,
            1,
            stored.consent_type,
        )
        return stored

    def list_user_consent_status(
        self, tenant_id: str, project_id: str, consent_type: str
    ) -> tuple[tuple[str, str, str], ...]:
        """(user_id, Status, Modified Date) for the Status of User Acceptance tab."""

        notice = self.read_consent_notice(tenant_id, project_id, consent_type)
        return tuple(
            (row.user_id, row.status_for(notice), row.responded_at)
            for row in self.list_consent_acceptances(
                tenant_id, project_id, consent_type
            )
        )

    def consent_user_status(
        self, tenant_id: str, project_id: str, consent_type: str, user_id: str
    ) -> str:
        """The one-user read the login and action gates ask before proceeding."""

        row = self.connection.execute(
            f"""SELECT {_CONSENT_ACCEPTANCE_COLUMNS}
               FROM project_administration_consent_acceptance
               WHERE tenant_id = %s AND project_id = %s AND consent_type = %s
                 AND user_id = %s""",
            (tenant_id, project_id, consent_type, user_id),
        ).fetchone()
        if row is None:
            return CONSENT_STATUS_UNRESPONDED
        acceptance = _consent_acceptance_from_row(tenant_id, project_id, row)
        return acceptance.status_for(
            self.read_consent_notice(tenant_id, project_id, consent_type)
        )

    def forget_all_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> int:
        """p.3: "To reset all users status of this consent notice type, click Forget
        All User Acceptance." p.168: it "sets the acceptance status for all users to
        Not Responded for this consent notice type", so it is scoped to one type."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        cursor = self.connection.execute(
            """DELETE FROM project_administration_consent_acceptance
               WHERE tenant_id = %s AND project_id = %s AND consent_type = %s""",
            (tenant_id, project_id, consent_type),
        )
        removed = int(getattr(cursor, "rowcount", 0) or 0)
        self._append_audit(
            tenant_id,
            project_id,
            "consent_notice",
            consent_type,
            "forget_all",
            actor,
            stamp,
            1,
            str(removed),
        )
        return removed

    def forget_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        user_id: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> bool:
        """ch.14 printed p.112: Forget User Acceptance withdraws the user's answers."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        cursor = self.connection.execute(
            """DELETE FROM project_administration_consent_acceptance
               WHERE tenant_id = %s AND project_id = %s AND consent_type = %s
                 AND user_id = %s""",
            (tenant_id, project_id, consent_type, user_id),
        )
        removed = bool(getattr(cursor, "rowcount", 0))
        self._append_audit(
            tenant_id,
            project_id,
            "consent_acceptance",
            f"{consent_type}/{user_id}",
            "forgotten",
            actor,
            stamp,
            1,
            consent_type,
        )
        return removed

    def record_consent_email_request(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        actor_id: str,
        occurred_at: datetime,
        recipients: tuple[str, ...],
    ) -> int:
        """ch.12 printed p.3: "To email users who have rejected or not responded to
        a consent notice click Email."

        The page names the button and its audience; what the platform does with the
        request is nowhere in the corpus, so the conservative path is to record it -
        the type, the actor, how many users it names - and claim no delivery, because
        CUBI ships no mail transport (row 113 "Enter email settings" is the blocker).
        Send Email on a status-update card already answers the same way
        (src/construction_pm/status_update.py:1242-1269).
        """

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        self._append_audit(
            tenant_id,
            project_id,
            "consent_notice",
            consent_type,
            "email",
            actor,
            stamp,
            1,
            str(len(recipients)),
        )
        return len(recipients)

    def list_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> tuple[NotebookNote, ...]:
        """One subject's notebook, oldest entry first (printed p. 67's row order)."""

        rows = self.connection.execute(
            f"""SELECT {_NOTEBOOK_COLUMNS}
               FROM project_administration_notebook_note
               WHERE tenant_id = %s AND project_id = %s
                 AND entity_kind = %s AND entity_id = %s
               ORDER BY created_at, note_id""",
            (tenant_id, project_id, entity_kind, entity_id),
        ).fetchall()
        return tuple(_notebook_from_row(tenant_id, project_id, row) for row in rows)

    def read_notebook_note(
        self, tenant_id: str, project_id: str, note_id: str
    ) -> NotebookNote | None:
        row = self.connection.execute(
            f"""SELECT {_NOTEBOOK_COLUMNS}
               FROM project_administration_notebook_note
               WHERE tenant_id = %s AND project_id = %s AND note_id = %s""",
            (tenant_id, project_id, note_id),
        ).fetchone()
        return None if row is None else _notebook_from_row(tenant_id, project_id, row)

    def count_notebook_notes(
        self, tenant_id: str, project_id: str, entity_kind: str, entity_id: str
    ) -> int:
        return int(
            self.connection.execute(
                """SELECT COUNT(*) FROM project_administration_notebook_note
                   WHERE tenant_id = %s AND project_id = %s
                     AND entity_kind = %s AND entity_id = %s""",
                (tenant_id, project_id, entity_kind, entity_id),
            ).fetchone()[0]
        )

    def create_notebook_note(
        self, note: NotebookNote, *, actor_id: str, occurred_at: datetime
    ) -> NotebookNote:
        """Add one entry to a subject's notebook (p. 67: "Click Add")."""

        note.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if self.count_notebook_notes(
            note.tenant_id, note.project_id, note.entity_kind, note.entity_id
        ) >= NOTEBOOKS_PER_SUBJECT_MAX:
            raise AdministrationPersistenceError("NOTEBOOK_NOTE_LIMIT_REACHED")
        stored = replace(
            note, created_at=stamp, updated_at=stamp, updated_by=actor, revision=1
        )
        self.connection.execute(
            """INSERT INTO project_administration_notebook_note
                   (tenant_id, project_id, note_id, entity_kind, entity_id,
                    topic_code, body, author, created_at, revision,
                    updated_at, updated_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                stored.tenant_id,
                stored.project_id,
                stored.note_id,
                stored.entity_kind,
                stored.entity_id,
                stored.topic_code,
                stored.body,
                stored.author,
                stored.created_at,
                stored.revision,
                stored.updated_at,
                stored.updated_by,
            ),
        )
        self._append_audit(
            stored.tenant_id,
            stored.project_id,
            "notebook_note",
            stored.note_id,
            "created",
            actor,
            stamp,
            stored.revision,
            f"{stored.entity_kind}:{stored.entity_id} topic={stored.topic_code}",
        )
        return stored

    def update_notebook_note(
        self,
        note: NotebookNote,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> NotebookNote:
        """Modify one stored entry, guarded on the revision the caller read."""

        note.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_notebook_note(
            note.tenant_id, note.project_id, note.note_id
        )
        if current is None:
            raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
        # The subject is not editable from the tab: a note belongs to the
        # record it was written on, and moving one between records would
        # make the row's own identity depend on a click order no page prints.
        stored = replace(
            note,
            entity_kind=current.entity_kind,
            entity_id=current.entity_id,
            created_at=current.created_at,
            author=current.author,
            revision=current.revision + 1,
            updated_at=stamp,
            updated_by=actor,
        )
        cursor = self.connection.execute(
            """UPDATE project_administration_notebook_note
                  SET topic_code = %s, body = %s, revision = %s,
                      updated_at = %s, updated_by = %s
               WHERE tenant_id = %s AND project_id = %s
                 AND note_id = %s AND revision = %s""",
            (
                stored.topic_code,
                stored.body,
                stored.revision,
                stamp,
                actor,
                note.tenant_id,
                note.project_id,
                note.note_id,
                current.revision,
            ),
        )
        if getattr(cursor, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
        self._append_audit(
            stored.tenant_id,
            stored.project_id,
            "notebook_note",
            stored.note_id,
            "updated",
            actor,
            stamp,
            stored.revision,
            f"{stored.entity_kind}:{stored.entity_id} topic={stored.topic_code}",
        )
        return stored

    def delete_notebook_note(
        self,
        tenant_id: str,
        project_id: str,
        note_id: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        """Remove one entry (p. 67: "Click Delete"). The audit row survives it."""

        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_notebook_note(tenant_id, project_id, note_id)
        if current is None:
            raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
        cursor = self.connection.execute(
            """DELETE FROM project_administration_notebook_note
               WHERE tenant_id = %s AND project_id = %s
                 AND note_id = %s AND revision = %s""",
            (tenant_id, project_id, note_id, current.revision),
        )
        if getattr(cursor, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict("NOTEBOOK_NOTE_REVISION_CONFLICT")
        self._append_audit(
            tenant_id,
            project_id,
            "notebook_note",
            note_id,
            "deleted",
            actor,
            stamp,
            current.revision,
            f"{current.entity_kind}:{current.entity_id} topic={current.topic_code}",
        )
    def _append_audit(
        self,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        action: str,
        actor_id: str,
        occurred_at: str,
        revision: int,
        details: str,
    ) -> None:
        self.connection.execute(
            """INSERT INTO project_administration_audit
                   (tenant_id, project_id, entity_kind, entity_id, action,
                    actor_id, occurred_at, revision, details)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                tenant_id,
                project_id,
                entity_kind,
                entity_id,
                action,
                actor_id,
                occurred_at,
                revision,
                details,
            ),
        )
