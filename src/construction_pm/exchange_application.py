"""Authoritative CSV/XLSX export and validated register import.

The exchange service reads the same authoritative stores the registers use; it
never re-derives facts. Supported imports are the resource master, the WBS
hierarchy, activity master rows, resource assignments and cost/expense records:
every file is parsed and fully validated against stored state before apply, and
apply runs through the canonical APIs inside one transaction so a failing row
rolls the whole batch back.
"""

from __future__ import annotations

import base64
import zipfile
import binascii
import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Sequence

from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .backend_p0.models import BackendScope
from .calendar_exception_repository import (
    EXCEPTION_DETAILED_WORK_HOURS,
    EXCEPTION_NONWORK,
    EXCEPTION_RESET_STANDARD,
    EXCEPTION_TOTAL_WORK_HOURS,
    CalendarException,
)
from .calendar_master_repository import (
    CalendarMaster,
    CalendarPersistenceError,
)
from .calendar_work_hours_repository import (
    WORK_HOUR_KINDS,
    CalendarWorkHourRule,
)
from .constraint_master_repository import (
    ConstraintMaster,
    ConstraintPersistenceError,
)
from .exchange_persistence import (
    ExchangeIdempotencyRecord,
    ExchangeIdempotencyReuse,
    ExchangeImportRun,
    ExchangeStore,
)
from .observability import OperationalMetrics
from .risk_persistence import (
    RISK_CATEGORIES,
    RISK_STATUSES,
    RISK_STRATEGIES,
    Risk,
    risk_exposure_level,
)
from .production_readiness import StructuredEventLogger
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_baseline_api import P6BaselineAPI
from .p6_baseline_repository import P6Baseline, P6BaselinePersistenceError
from .p6_baseline_activity_repository import (
    P6BaselineActivity,
    P6BaselineActivityPersistenceError,
)
from .p6_calendar_api import P6CalendarAPI, P6CalendarAPIError
from .p6_constraint_api import (
    CONSTRAINT_UNSUPPORTED_ACTIVITY_TYPES,
    P6ConstraintAPI,
)
from .p6_data_limits import P6DataLimitError
from .p6_code_api import P6CodeAPI, P6CodeAssignmentAPI
from .p6_code_assignment_repository import (
    P6CodeAssignment,
    P6CodeAssignmentPersistenceError,
)
from .p6_code_repository import (
    GLOBAL_SCOPE_KIND,
    P6CodeDefinition,
    P6CodePersistenceError,
    P6CodeValue,
    global_catalogue_scope,
)
from .p6_expense_repository import P6Expense, P6ExpenseApplicationService
from .p6_field_registry import P6FieldType
from .p6_relationship_api import P6RelationshipAPI
from .p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
)
from .p6_resource_master_api import P6ResourceAPI
from .p6_resource_master_repository import RESOURCE_TYPES, P6Resource
from .p6_role_repository import P6Role, P6RolePersistenceError
from .p6_udf_value_api import P6UserDefinedFieldValueAPI
from .p6_user_defined_field_values_repository import (
    P6DurationValue,
    P6UserDefinedFieldValue,
    P6UserDefinedFieldValueApplicationService,
    P6UserDefinedFieldValuePersistenceError,
)
from .p6_user_defined_fields_repository import (
    P6UserDefinedFieldApplicationService,
    P6UserDefinedFieldDefinition,
    P6UserDefinedFieldPersistenceError,
)
from .p6_wbs_master_api import P6WBSMasterAPI
from .relationship_master_repository import (
    RelationshipMaster,
    RelationshipPersistenceError,
)
from .scheduling.activity import ActivityStatus, ActivityType
from .scheduling.calendar_system import CalendarSystem
from .scheduling.constraints import ConstraintType
from .scheduling.relationships import RelationshipType
from .scheduling.time_duration import DurationUnit
from .wbs_master_repository import WBSMaster, WBSParentKind, WBSPersistenceError

RESOURCE_COLUMNS = (
    "resource_id",
    "name",
    "resource_type",
    "parent_resource_id",
    "calendar_id",
    "default_units_per_time",
    "unit_of_measure",
    "email",
    "is_active",
)
ACTIVITY_COLUMNS = (
    "activity_id",
    "name",
    "activity_type",
    "status",
    "actual_start",
    "expected_finish",
    "duration_value",
    "duration_unit",
    "percent_complete",
    "wbs_id",
)
RISK_COLUMNS = (
    "risk_id",
    "title",
    "description",
    "category",
    "status",
    "probability",
    "impact",
    "score",
    "exposure",
    "owner",
    "response_strategy",
    "date_identified",
    "response_owner",
    "response_due_date",
    "responsible_manager",
    "closure_note",
)
WBS_COLUMNS = (
    "wbs_id",
    "code",
    "name",
    "parent_wbs_id",
    "sequence_number",
)
ASSIGNMENT_COLUMNS = (
    "assignment_id",
    "activity_id",
    "resource_id",
    "role_id",
    "units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "unit",
    "currency",
    "calendar_id",
)
COST_COLUMNS = (
    "expense_id",
    "name",
    "category",
    "activity_id",
    "wbs_id",
    "expense_date",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "currency",
    "note",
)
CALENDAR_COLUMNS = (
    "calendar_id",
    "calendar_version",
    "name",
    "kind",
    "calendar_type",
    "base_calendar_id",
    "base_calendar_version",
    "definition_present",
    "system",
    "working_weekdays",
    "holidays",
    "daily_intervals",
    "hours_per_day",
    "hours_per_week",
    "hours_per_month",
    "hours_per_year",
    "exceptions",
    "work_hours",
)
RELATIONSHIP_COLUMNS = (
    "relationship_id",
    "predecessor_id",
    "successor_id",
    "relationship_type",
    "lag_value",
    "lag_unit",
)
# A constraint is a scheduling *input* that pins one activity to one date. It is
# kept in its own sheet, never folded into the activity row, so a stored
# constraint stays distinguishable from the dates the scheduler calculates.
CONSTRAINT_COLUMNS = (
    "constraint_id",
    "activity_id",
    "constraint_type",
    "constraint_date",
)
# A code dictionary is stored as one immutable record whose values keep their
# order, so the sheet is one row per *value* with the dictionary's own identity
# repeated. Row order is the dictionary order, which a single flat row per code
# could not carry.
CODE_DEFINITION_COLUMNS = (
    "code_id",
    "value_id",
    "name",
    "subject_area",
    "scope_kind",
    "scope_key",
    "value",
    "description",
)
# The assignment key is the full primary key of the register; no surrogate id
# exists in the canonical model, so none is invented here.
CODE_ASSIGNMENT_COLUMNS = (
    "code_id",
    "value_id",
    "owner_type",
    "owner_id",
    "metadata",
)
CODE_SCOPE_KINDS = frozenset({"GLOBAL", "PROJECT", "EPS"})
# UDF definitions are immutable per revision, so the sheet carries the full
# definition metadata; allowed_values is a JSON array for ENUM types.
UDF_DEFINITION_COLUMNS = (
    "udf_id",
    "subject_area",
    "display_name",
    "data_type",
    "writable",
    "nullable",
    "unit",
    "allowed_values",
)
# UDF values are keyed by (udf_id, object_type, object_id); value_type is the
# discriminator that tells the importer how to decode the value column.
UDF_VALUE_COLUMNS = (
    "udf_id",
    "object_type",
    "object_id",
    "value_type",
    "value",
)
UDF_REGISTRY_VERSION = "p6-field-registry.v1"
UDF_SUPPORTED_DATA_TYPES = frozenset({
    "string", "date", "datetime", "duration", "decimal", "double", "cost",
    "percentage", "integer", "boolean", "enum",
})
# A baseline is a named snapshot of project state at a point in time. The
# baseline_type discriminator records whether it is the primary, secondary,
# tertiary or user-selected baseline.
BASELINE_COLUMNS = (
    "baseline_id",
    "name",
    "baseline_type",
    "source_revision",
    "created_at",
    "notes",
)
# A baseline activity value is the planned state of one activity as captured
# when the baseline was taken. The identity is (baseline_id, activity_id).
BASELINE_ACTIVITY_VALUE_COLUMNS = (
    "baseline_id",
    "activity_id",
    "planned_start",
    "planned_finish",
    "budgeted_cost",
    "currency",
    "wbs_id",
    "earned_value_technique",
)
# A role is a skill that can be assigned to activities before a named resource
# is known. parent_role_id organises the dictionary as a hierarchy.
ROLE_COLUMNS = (
    "role_id",
    "name",
    "description",
    "parent_role_id",
    "calculate_costs_from_units",
)
# How an import resolves the file's WBS root against the one project-parent
# node the target project is allowed to have.
WBS_ROOT_POLICIES = ("reject", "map")
EXCHANGE_DATASETS: dict[str, dict[str, Any]] = {
    "activities": {"columns": ACTIVITY_COLUMNS, "importable": True},
    "resources": {"columns": RESOURCE_COLUMNS, "importable": True},
    "risks": {"columns": RISK_COLUMNS, "importable": True},
    "wbs": {
        "columns": WBS_COLUMNS,
        "importable": True,
        "root_policies": WBS_ROOT_POLICIES,
    },
    "assignments": {"columns": ASSIGNMENT_COLUMNS, "importable": True},
    "costs": {"columns": COST_COLUMNS, "importable": True},
    "calendars": {"columns": CALENDAR_COLUMNS, "importable": True},
    "relationships": {"columns": RELATIONSHIP_COLUMNS, "importable": True},
    "constraints": {"columns": CONSTRAINT_COLUMNS, "importable": True},
    "code_definitions": {"columns": CODE_DEFINITION_COLUMNS, "importable": True},
    "code_assignments": {"columns": CODE_ASSIGNMENT_COLUMNS, "importable": True},
    "udf_definitions": {"columns": UDF_DEFINITION_COLUMNS, "importable": True},
    "udf_values": {"columns": UDF_VALUE_COLUMNS, "importable": True},
    "baselines": {"columns": BASELINE_COLUMNS, "importable": True},
    "baseline_activity_values": {"columns": BASELINE_ACTIVITY_VALUE_COLUMNS, "importable": True},
    "roles": {"columns": ROLE_COLUMNS, "importable": True},
}
MAX_IMPORT_CHARS = 1_000_000
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
_XLSX_READ_CHUNK = 64 * 1024
MAX_XLSX_ROWS = 50_000
PREVIEW_ROWS = 20
EXCHANGE_EXPORT_FORMATS = ("csv", "xlsx")
_XLSX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
_DECIMAL = re.compile(r"^-?\d+(\.\d+)?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_TYPED_XLSX_COLUMNS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "activities": (
        frozenset({"duration_value", "percent_complete"}),
        frozenset({"actual_start", "expected_finish"}),
    ),
    "resources": (frozenset({"default_units_per_time"}), frozenset()),
    "risks": (
        frozenset({"probability", "impact", "score"}),
        frozenset({"date_identified", "response_due_date"}),
    ),
    "wbs": (frozenset({"sequence_number"}), frozenset()),
    "assignments": (
        frozenset(
            {
                "units",
                "actual_units",
                "remaining_units",
                "planned_cost",
                "actual_cost",
                "remaining_cost",
            }
        ),
        frozenset(),
    ),
    "costs": (
        frozenset({"planned_cost", "actual_cost", "remaining_cost"}),
        frozenset({"expense_date"}),
    ),
    "calendars": (
        frozenset(
            {"hours_per_day", "hours_per_week", "hours_per_month", "hours_per_year"}
        ),
        frozenset(),
    ),
    "relationships": (frozenset({"lag_value"}), frozenset()),
    "constraints": (frozenset(), frozenset({"constraint_date"})),
}
CALENDAR_KINDS = frozenset({"working-day", "working-time"})
CALENDAR_TYPES = frozenset({"global", "resource", "project"})
CALENDAR_SYSTEMS = frozenset({"gregorian", "jalali"})
CALENDAR_EXCEPTION_MODES = frozenset(
    {
        EXCEPTION_NONWORK,
        EXCEPTION_TOTAL_WORK_HOURS,
        EXCEPTION_DETAILED_WORK_HOURS,
        EXCEPTION_RESET_STANDARD,
    }
)

# -- whole-project workbook ---------------------------------------------------
# The workbook is a container over the datasets above: one sheet per dataset,
# named exactly like its dataset code, so a file carries the same columns whether
# it arrives as a sheet or as its own upload, and every sheet is validated by the
# same ``_validate_import`` path.
PROJECT_COLUMNS = (
    "project_id",
    "name",
    "description",
    "start_date",
    "date_system",
    "primary_calendar_id",
    "status",
    "business_domain",
    "obs_responsible_manager",
    "website_url",
    "default_activity_type",
    "default_percent_complete_type",
    "default_duration_type",
    "activity_id_prefix",
    "activity_id_suffix",
    "activity_id_increment",
    "increment_activity_id",
    "checkout_state",
)
# Every reference a row points at has to exist before the row is written.
WORKBOOK_IMPORT_ORDER = (
    "calendars",
    "resources",
    "roles",
    "wbs",
    "udf_definitions",
    "activities",
    "udf_values",
    "constraints",
    "code_definitions",
    "code_assignments",
    "assignments",
    "costs",
    "relationships",
    "baselines",
    "baseline_activity_values",
    "risks",
)
WORKBOOK_SHEET_ORDER = ("project",) + WORKBOOK_IMPORT_ORDER
WORKBOOK_MANIFEST_SHEET = "manifest"
MANIFEST_COLUMNS = (
    "kind",
    "name",
    "fields",
    "field_count",
    "row_count",
    "importable",
    "note",
)
# Sheets that travel with the workbook for provenance but are never written by an
# import. Saying so is what stops a skipped sheet from being a silent discard.
WORKBOOK_READ_ONLY_SHEETS = {
    "project": "WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY",
    "manifest": "WORKBOOK_SHEET_MANIFEST_READONLY",
}
# Entities the mission asks a round trip to carry but no dataset covers yet. They
# are stated in the manifest so their absence is a known gap, not a hidden one.
WORKBOOK_UNEXPORTED_ENTITIES = ()
WORKBOOK_SCHEMA_VERSION = "p6-exchange-workbook.v1"
_TYPED_XLSX_COLUMNS["project"] = (
    frozenset({"activity_id_increment"}),
    frozenset({"start_date"}),
)
# Domain errors whose message is a stable code the caller can act on. An apply
# failure outside this set is reported as a generic apply failure.
_KNOWN_APPLY_ERRORS = (
    WBSPersistenceError,
    ActivityPersistenceError,
    RelationshipPersistenceError,
    ConstraintPersistenceError,
    P6CodePersistenceError,
    P6CodeAssignmentPersistenceError,
    CalendarPersistenceError,
    P6CalendarAPIError,
    P6DataLimitError,
    P6UserDefinedFieldPersistenceError,
    P6UserDefinedFieldValuePersistenceError,
    P6BaselinePersistenceError,
    P6BaselineActivityPersistenceError,
    P6RolePersistenceError,
)


class ExchangeError(ValueError):
    """Raised when a dataset, request or file violates the exchange contract."""


class ExchangeAuthorizationError(ValueError):
    """Raised when the caller cannot export or import in this scope."""


def _enum(value: object) -> str:
    return str(getattr(value, "value", value))


def _iso(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _literal(text: str) -> str:
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def _unliteral(text: str) -> str:
    """Reverse :func:`_literal` so an escaped value arrives unchanged.

    Export prefixes a quote to anything a spreadsheet would evaluate, so without
    the matching strip here a name beginning with ``-`` or ``=`` comes back
    carrying a character that was never part of the stored record.
    """
    if text.startswith("'") and text[1:2] in _FORMULA_PREFIXES:
        return text[1:]
    return text


def _csv_cell(value: object, *, numeric: bool = False) -> str:
    text = _cell_text(value)
    if numeric and _DECIMAL.match(text):
        # A signed number is data, not a formula: escaping it would make the
        # exported lead/lag unreadable on the way back in.
        return text
    return _literal(text)


def _csv(
    columns: Sequence[str],
    rows: Sequence[Mapping[str, object]],
    *,
    numeric: frozenset[str] = frozenset(),
) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                column: _csv_cell(row.get(column), numeric=column in numeric)
                for column in columns
            }
        )
    return buffer.getvalue()


def _decimal_text(value: object) -> str | None:
    if value is None:
        return None
    return format(value, "f") if isinstance(value, Decimal) else str(value)


def _encode_udf_value(data_type: P6FieldType, value: object) -> tuple[str, str]:
    """Encode a typed UDF value for workbook transport.

    Returns (value_type, value_text) where value_type is the discriminator and
    value_text is the JSON-encoded value. The encoding matches the repository's
    _encode_value so the round trip is lossless.
    """
    if value is None:
        return "null", "null"
    if data_type is P6FieldType.STRING:
        return "string", json.dumps(value)
    if data_type is P6FieldType.DATE:
        return "date", json.dumps(value.isoformat())
    if data_type is P6FieldType.DATETIME:
        return "datetime", json.dumps(value.isoformat())
    if data_type in {P6FieldType.DECIMAL, P6FieldType.DOUBLE, P6FieldType.COST, P6FieldType.PERCENTAGE}:
        return "decimal", json.dumps(str(value))
    if data_type is P6FieldType.INTEGER:
        return "integer", json.dumps(value)
    if data_type is P6FieldType.BOOLEAN:
        return "boolean", json.dumps(value)
    if data_type is P6FieldType.ENUM:
        return "enum", json.dumps(value)
    if data_type is P6FieldType.DURATION:
        return "duration", json.dumps({"value": str(value.value), "unit": value.unit}, sort_keys=True)
    return "unknown", "null"


def _decode_udf_value(data_type: P6FieldType, value_type: str, value_text: str) -> object:
    """Decode a typed UDF value from workbook transport.

    The encoding matches the repository's _decode_value so the round trip is
    lossless. Returns the typed Python value (str, date, datetime, Decimal, int,
    bool, P6DurationValue, or None).
    """
    if value_type == "null" or value_text == "null":
        return None
    try:
        raw = json.loads(value_text)
    except (TypeError, ValueError):
        raw = value_text
    if data_type is P6FieldType.STRING:
        return str(raw) if raw is not None else None
    if data_type is P6FieldType.DATE:
        return date.fromisoformat(str(raw))
    if data_type is P6FieldType.DATETIME:
        return datetime.fromisoformat(str(raw))
    if data_type in {P6FieldType.DECIMAL, P6FieldType.DOUBLE, P6FieldType.COST, P6FieldType.PERCENTAGE}:
        return Decimal(str(raw))
    if data_type is P6FieldType.INTEGER:
        return int(raw)
    if data_type is P6FieldType.BOOLEAN:
        return bool(raw)
    if data_type is P6FieldType.ENUM:
        return str(raw)
    if data_type is P6FieldType.DURATION:
        return P6DurationValue(Decimal(str(raw["value"])), str(raw["unit"]))
    return None


def _json_text(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _json_field(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> Any:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}_JSON"))
        return None


def _reaches(adjacency: Mapping[str, set[str]], start: str, target: str) -> bool:
    """Whether ``target`` is reachable from ``start`` over predecessor→successor edges."""
    if start == target:
        return True
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for neighbour in adjacency.get(node, ()):
            if neighbour == target:
                return True
            stack.append(neighbour)
    return False


def _validate_calendar_exception(
    line: int, item: object
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if not isinstance(item, Mapping):
        return None, [_row_error(line, "exceptions", "INVALID_CALENDAR_EXCEPTION")]
    raw_date = item.get("date")
    try:
        parsed_date = date.fromisoformat(str(raw_date))
    except (TypeError, ValueError):
        parsed_date = None
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_DATE"))
    mode = str(item.get("mode") or "")
    if mode not in CALENDAR_EXCEPTION_MODES:
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_MODE"))
    system = str(item.get("system") or "gregorian")
    if system not in CALENDAR_SYSTEMS:
        errors.append(_row_error(line, "exceptions", "INVALID_CALENDAR_SYSTEM"))
    hours = item.get("total_work_hours")
    if hours is not None:
        try:
            hours = format(Decimal(str(hours)), "f")
        except (InvalidOperation, ValueError):
            hours = None
            errors.append(
                _row_error(line, "exceptions", "INVALID_EXCEPTION_TOTAL_WORK_HOURS")
            )
    raw_intervals = item.get("intervals") or []
    intervals: list[list[str]] = []
    if not isinstance(raw_intervals, (list, tuple)):
        errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS"))
    else:
        for pair in raw_intervals:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                errors.append(
                    _row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS")
                )
                continue
            try:
                time.fromisoformat(str(pair[0]))
                time.fromisoformat(str(pair[1]))
            except ValueError:
                errors.append(
                    _row_error(line, "exceptions", "INVALID_EXCEPTION_INTERVALS")
                )
                continue
            intervals.append([str(pair[0]), str(pair[1])])
    # The stored model rejects a payload that does not match its mode; the file
    # must say so before persistence instead of failing halfway through a batch.
    if mode == EXCEPTION_TOTAL_WORK_HOURS:
        if hours is None:
            errors.append(_row_error(line, "exceptions", "TOTAL_WORK_HOURS_REQUIRED"))
        if intervals:
            errors.append(
                _row_error(line, "exceptions", "TOTAL_WORK_HOURS_CANNOT_HAVE_INTERVALS")
            )
    elif mode == EXCEPTION_DETAILED_WORK_HOURS:
        if not intervals:
            errors.append(
                _row_error(line, "exceptions", "DETAILED_WORK_HOURS_REQUIRED")
            )
        if hours is not None:
            errors.append(
                _row_error(line, "exceptions", "DETAILED_WORK_HOURS_CANNOT_HAVE_TOTAL")
            )
    elif hours is not None or intervals:
        errors.append(_row_error(line, "exceptions", "EXCEPTION_PAYLOAD_NOT_ALLOWED"))
    if errors:
        return None, errors
    return (
        {
            "date": parsed_date.isoformat(),
            "mode": mode,
            "system": system,
            "total_work_hours": hours,
            "intervals": intervals,
        },
        errors,
    )


def _validate_work_hour_rule(
    line: int, item: object
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if not isinstance(item, Mapping):
        return None, [_row_error(line, "work_hours", "INVALID_WORK_HOUR_RULE")]
    kind = str(item.get("kind") or "")
    if kind not in WORK_HOUR_KINDS:
        errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_KIND"))
    weekday = item.get("weekday")
    if weekday is not None and (
        isinstance(weekday, bool)
        or not isinstance(weekday, int)
        or not 0 <= weekday <= 6
    ):
        errors.append(_row_error(line, "work_hours", "INVALID_WEEKDAY"))
        weekday = None
    is_working_day = item.get("is_working_day")
    if is_working_day is not None and not isinstance(is_working_day, bool):
        errors.append(_row_error(line, "work_hours", "INVALID_WORKING_DAY"))
        is_working_day = None
    hours = item.get("total_work_hours")
    if hours is not None:
        try:
            hours = format(Decimal(str(hours)), "f")
        except (InvalidOperation, ValueError):
            hours = None
            errors.append(_row_error(line, "work_hours", "INVALID_TOTAL_WORK_HOURS"))
    raw_intervals = item.get("intervals") or []
    intervals: list[list[str]] = []
    if not isinstance(raw_intervals, (list, tuple)):
        errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL"))
    else:
        for pair in raw_intervals:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                errors.append(
                    _row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL")
                )
                continue
            intervals.append([str(pair[0]), str(pair[1])])
    if hours is not None and Decimal(hours) < 0:
        errors.append(_row_error(line, "work_hours", "INVALID_TOTAL_WORK_HOURS"))
    for pair in intervals:
        if pair[0] >= pair[1]:
            errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOUR_INTERVAL"))
            break
    for previous, following in zip(intervals, intervals[1:]):
        if following[0] < previous[1]:
            errors.append(_row_error(line, "work_hours", "OVERLAP_WORK_HOUR_INTERVAL"))
            break
    if kind in {"standard_work_week", "standard_detailed_work_hours", "detailed_work_hours"} and weekday is None:
        errors.append(_row_error(line, "work_hours", "WEEKDAY_REQUIRED"))
    if kind == "total_work_hours":
        if weekday is not None:
            errors.append(
                _row_error(line, "work_hours", "TOTAL_WORK_HOURS_IS_CALENDAR_LEVEL")
            )
        if hours is None:
            errors.append(_row_error(line, "work_hours", "TOTAL_WORK_HOURS_REQUIRED"))
    if kind in {"standard_detailed_work_hours", "detailed_work_hours"} and not intervals:
        errors.append(_row_error(line, "work_hours", "DETAILED_WORK_HOURS_REQUIRED"))
    if errors:
        return None, errors
    return (
        {
            "kind": kind,
            "weekday": weekday,
            "is_working_day": is_working_day,
            "total_work_hours": hours,
            "intervals": intervals,
        },
        errors,
    )


def _pending_ids(
    pending: Mapping[str, Iterable[str]] | None, dataset: str
) -> set[str]:
    """Identities another sheet of the same workbook is about to write."""
    return set(pending.get(dataset, ())) if pending else set()


def _raw_text(raw: Mapping[str, Any], field: str) -> str:
    value = raw.get(field)
    if value is None:
        return ""
    return _unliteral(str(value).strip())


def _decimal_field_value(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> str | None:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        value = None
    if value is None or not value.is_finite():
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}"))
        return None
    return format(value, "f")


def _parse_date(value: str | None) -> date | None:
    return None if value in (None, "") else date.fromisoformat(value)


def _parse_decimal(value: str | None) -> Decimal | None:
    return None if value in (None, "") else Decimal(value)


def _date_text(
    raw: Mapping[str, Any], field: str, line: int, errors: list[dict[str, Any]]
) -> str | None:
    text = _raw_text(raw, field)
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        errors.append(_row_error(line, field, f"INVALID_{field.upper()}"))
        return None


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


@dataclass(frozen=True)
class _SheetSpec:
    """One worksheet: a sheet name, its canonical columns and its rows."""

    name: str
    columns: Sequence[str]
    rows: Sequence[Mapping[str, object]]
    numeric: frozenset[str] = frozenset()
    dates: frozenset[str] = frozenset()


def _xlsx_cell(
    value: object, *, numeric: bool, date_value: bool
) -> object:
    if value is None or value == "":
        return None
    if isinstance(value, (bool, int, float, datetime, date)):
        return value
    text = str(value)
    if numeric:
        try:
            number = Decimal(text)
        except (InvalidOperation, ValueError):
            return _literal(text)
        typed: object = (
            int(number) if number == number.to_integral_value() else float(number)
        )
        # A numeric cell is only safe when it reads back as the same text the
        # register holds: 10.50 written as a number comes back as 10.5, which is
        # the same quantity in a different scale, and the register keeps scale.
        if str(typed) != text:
            return _literal(text)
        return typed
    if date_value:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return _literal(text)
    return _literal(text)


def _openpyxl():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise ExchangeError("EXCHANGE_XLSX_UNAVAILABLE") from exc
    return Workbook, Font, get_column_letter


def _fill_sheet(
    sheet,
    columns: Sequence[str],
    rows: Sequence[Mapping[str, object]],
    *,
    numeric: frozenset[str],
    dates: frozenset[str],
    Font,
    get_column_letter,
) -> None:
    sheet.append(list(columns))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(
            [
                _xlsx_cell(
                    row.get(column),
                    numeric=column in numeric,
                    date_value=column in dates,
                )
                for column in columns
            ]
        )
    for index, column in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(
            48, max(12, len(column) + 2)
        )
    sheet.freeze_panes = "A2"
    if rows:
        sheet.auto_filter.ref = sheet.dimensions


def _workbook(sheets: Sequence[_SheetSpec]) -> bytes:
    """Write every sheet of a workbook through one writer.

    A sheet with no rows is still written: an absent sheet cannot be told apart
    from a sheet the writer dropped, and the manifest is meant to be trustworthy.
    """
    Workbook, Font, get_column_letter = _openpyxl()
    workbook = Workbook()
    for index, spec in enumerate(sheets):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = spec.name
        _fill_sheet(
            sheet,
            spec.columns,
            spec.rows,
            numeric=spec.numeric,
            dates=spec.dates,
            Font=Font,
            get_column_letter=get_column_letter,
        )
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _xlsx(
    columns: Sequence[str],
    rows: Sequence[Mapping[str, object]],
    *,
    numeric: frozenset[str] = frozenset(),
    dates: frozenset[str] = frozenset(),
) -> bytes:
    return _workbook(
        [
            _SheetSpec(
                "exchange", columns, rows, numeric=numeric, dates=dates
            )
        ]
    )


def _assert_xlsx_inflates_within_bound(archive: zipfile.ZipFile) -> None:
    """Count real inflated bytes; declared central-directory sizes are untrusted.

    A small workbook can declare tiny member sizes while its deflate streams
    inflate far beyond ``MAX_XLSX_UNCOMPRESSED_BYTES``. Members are therefore
    read through the decompressor in bounded chunks and the total is checked
    as it grows. A member whose stream disagrees with its declared size or CRC
    is refused as invalid rather than trusted.
    """
    total = 0
    for info in archive.infolist():
        if info.is_dir():
            continue
        try:
            with archive.open(info) as stream:
                while True:
                    chunk = stream.read(_XLSX_READ_CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_XLSX_UNCOMPRESSED_BYTES:
                        raise ExchangeError("EXCHANGE_XLSX_TOO_LARGE")
        except ExchangeError:
            raise
        except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
            raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc


def _xlsx_values(content: str) -> tuple[int, list[tuple[str, list[tuple[Any, ...]]]]]:
    """Decode a base64 XLSX payload into ``(active_index, [(sheet, rows), ...])``.

    The archive is inspected before openpyxl loads it: a workbook whose
    declared or actual uncompressed payload exceeds the bound is refused,
    macro projects are refused, and row iteration stops at a fixed limit that
    covers the whole workbook rather than one sheet. This keeps a small
    compressed payload from expanding without bound in memory.
    """
    try:
        payload = base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            infos = archive.infolist()
            if any(
                info.filename.lower().endswith("vbaproject.bin")
                for info in infos
            ):
                raise ExchangeError("EXCHANGE_XLSX_MACROS_REJECTED")
            if sum(info.file_size for info in infos) > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ExchangeError("EXCHANGE_XLSX_TOO_LARGE")
            _assert_xlsx_inflates_within_bound(archive)
    except ExchangeError:
        raise
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(
            io.BytesIO(payload),
            data_only=True,
            read_only=True,
            keep_links=False,
        )
    except Exception as exc:  # noqa: BLE001 - bounded file boundary
        raise ExchangeError("EXCHANGE_XLSX_INVALID") from exc
    try:
        sheets: list[tuple[str, list[tuple[Any, ...]]]] = []
        budget = MAX_XLSX_ROWS
        for sheet in workbook.worksheets:
            values: list[tuple[Any, ...]] = []
            for row in sheet.iter_rows(values_only=True):
                if budget <= 0:
                    raise ExchangeError("EXCHANGE_XLSX_TOO_MANY_ROWS")
                budget -= 1
                values.append(row)
            sheets.append((str(sheet.title), values))
        try:
            active_index = workbook.index(workbook.active)
        except Exception:  # noqa: BLE001 - fall back to declaration order
            active_index = 0
        return active_index, sheets
    finally:
        close = getattr(workbook, "close", None)
        if callable(close):
            close()


def _used_width(values: Sequence[tuple[Any, ...]]) -> int:
    """The widest column any row of the sheet actually fills."""
    width = 0
    for row in values:
        for index, value in enumerate(row):
            if index >= width and value is not None and _cell_text(value) != "":
                width = index + 1
    return width


def _sheet_rows(
    values: Sequence[tuple[Any, ...]],
) -> tuple[list[str], list[dict[str, Any]]]:
    """Turn raw sheet values into headers plus DictReader-shaped rows.

    A spreadsheet reader pads every row to the widest one in the sheet, so the
    header row can end in empty cells while a lower row still fills that column.
    Such a value has no label rather than a broken label: it is reported per row
    as a shape problem, which keeps the refusal with the line the operator can fix.
    A blank label *between* labelled columns does break the mapping, so that sheet
    is refused outright.
    """
    if not values:
        return [], []
    header_row = values[0]
    width = _used_width(values)
    headers = [
        _cell_text(header_row[index]).strip() if index < len(header_row) else ""
        for index in range(width)
    ]
    labelled = 0
    while labelled < width and headers[labelled]:
        labelled += 1
    if labelled == 0 and width > 0:
        raise ExchangeError("EXCHANGE_XLSX_INVALID_HEADERS")
    if any(header for header in headers[labelled:]):
        raise ExchangeError("EXCHANGE_XLSX_INVALID_HEADERS")
    names = headers[:labelled]
    if len(set(names)) != len(names):
        raise ExchangeError("EXCHANGE_XLSX_DUPLICATE_HEADERS")
    rows: list[dict[str, Any]] = []
    for values_row in values[1:]:
        if all(value is None or _cell_text(value) == "" for value in values_row):
            continue
        raw = {
            header: _cell_text(value)
            for header, value in zip(names, values_row)
        }
        if any(
            value is not None and _cell_text(value) != ""
            for value in values_row[len(names):]
        ):
            raw[None] = "extra"
        rows.append(raw)
    return names, rows


def _decode_xlsx(content: str) -> tuple[list[str], list[dict[str, Any]]]:
    """Decode the active sheet of a base64 XLSX payload."""
    active_index, sheets = _xlsx_values(content)
    if not sheets:
        return [], []
    return _sheet_rows(sheets[active_index][1] if active_index < len(sheets) else [])


def _format(value: object) -> str:
    if value in (None, ""):
        return "csv"
    if not isinstance(value, str) or value not in EXCHANGE_EXPORT_FORMATS:
        raise ExchangeError("EXCHANGE_FORMAT_UNSUPPORTED")
    return value


def _row_error(row: int, field: str, code: str) -> dict[str, Any]:
    return {"row": row, "field": field, "code": code}


def _repeats_a_stored_definition(
    stored: P6CodeDefinition, shape: tuple[str, str, str, str], value_rows: list[tuple[str, str, str]]
) -> bool:
    """Whether this sheet reproduces, field for field, a definition already stored.

    ADM-004p made a Global dictionary tenant-wide, so a workbook exported from one project
    carries rows the destination project does not own but the tenant does, and applying it is a
    no-op rather than a create. The exemption follows the register's own rule instead of
    inventing one: ``upsert`` accepts a byte-identical re-save and refuses any change with
    IMMUTABLE_CODE_DEFINITION, so the preview refuses the file exactly when the apply would be
    refused. A project-scoped row is never exempt - the create-only contract it has always
    been checked against is unchanged.
    """

    if stored.scope_kind != GLOBAL_SCOPE_KIND:
        return False
    if (stored.name, stored.subject_area, stored.scope_kind, stored.scope_key) != shape:
        return False
    return [(v.value_id, v.value, v.description or "") for v in stored.values] == list(value_rows)


def _is_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _code_assignment_key(row: Mapping[str, Any]) -> str:
    """The register's own primary key as one reportable string.

    ``p6_code_assignment`` has no surrogate id, so an import names a written row
    by the four columns that make it unique rather than inventing a fifth.
    """
    return "|".join(
        str(row[field])
        for field in ("code_id", "value_id", "owner_type", "owner_id")
    )


@dataclass(frozen=True)
class ExchangeService:
    store: ExchangeStore
    activity_repository: object
    resource_repository: object
    resource_api: P6ResourceAPI
    risk_store: object
    authorization_policy: AuthorizationPolicy
    # Import/export dependencies for the canonical registers. They are optional
    # so a deployment that only exposes activities/resources/risks keeps the
    # original contract; importing a dataset without its dependency fails closed.
    wbs_repository: object | None = None
    activity_api: P6ActivityMasterAPI | None = None
    wbs_api: P6WBSMasterAPI | None = None
    assignment_service: P6ResourceAssignmentApplicationService | None = None
    expense_service: P6ExpenseApplicationService | None = None
    transaction_manager: object | None = None
    calendar_api: P6CalendarAPI | None = None
    relationship_api: P6RelationshipAPI | None = None
    constraint_api: P6ConstraintAPI | None = None
    code_api: P6CodeAPI | None = None
    code_assignment_api: P6CodeAssignmentAPI | None = None
    udf_definition_service: P6UserDefinedFieldApplicationService | None = None
    udf_value_service: P6UserDefinedFieldValueApplicationService | None = None
    baseline_api: P6BaselineAPI | None = None
    baseline_activity_repository: object | None = None
    role_repository: object | None = None
    metrics: OperationalMetrics | None = None
    logger: StructuredEventLogger | None = None

    def _record_exchange(
        self,
        operation: str,
        dataset: str,
        *,
        status: str,
        result: Mapping[str, Any] | None = None,
        run_id: str | None = None,
        content_sha256: str | None = None,
    ) -> None:
        """Emit bounded exchange telemetry; never includes file content."""
        if self.metrics is not None:
            try:
                self.metrics.increment(
                    "exchange_runs_total",
                    labels={
                        "operation": operation,
                        "dataset": dataset,
                        "status": status,
                    },
                )
            except ValueError:
                pass
        if self.logger is not None:
            fields: dict[str, Any] = {
                "operation": operation,
                "dataset": dataset,
                "status": status,
                "run_id": run_id or "none",
            }
            if result is not None:
                fields.update(
                    {
                        "format": result.get("format", "csv"),
                        "valid": bool(result.get("valid", False)),
                        "row_count": int(result.get("row_count", 0)),
                        "accepted": int(result.get("accepted", 0)),
                        "rejected": int(result.get("rejected", 0)),
                    }
                )
            if content_sha256 is not None:
                fields["content_sha256"] = content_sha256
            self.logger.emit("exchange.run", fields=fields)

    # -- catalogue and export -------------------------------------------------

    def catalogue(self) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "dataset": code,
                "columns": list(spec["columns"]),
                "importable": bool(spec["importable"]),
                # A caller has to be able to discover that the WBS import can
                # resolve a root, otherwise the option is unusable.
                **(
                    {"root_policies": list(spec["root_policies"])}
                    if "root_policies" in spec
                    else {}
                ),
            }
            for code, spec in EXCHANGE_DATASETS.items()
        )

    def export(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        context: AuthorizationContext,
        generated_at: datetime,
        export_format: str = "csv",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_READ)
        resolved = _format(export_format)
        columns, rows, warnings = self._export_rows(scope, dataset, context)
        result: dict[str, Any] = {
            "dataset": dataset,
            "format": resolved,
            "columns": list(columns),
            "rows": [dict(row) for row in rows[:PREVIEW_ROWS]],
            "row_count": len(rows),
            "generated_at": generated_at.isoformat(),
            "project_revision": scope.project_revision,
            "warnings": warnings,
        }
        numeric, dates = _TYPED_XLSX_COLUMNS.get(dataset, (frozenset(), frozenset()))
        if resolved == "csv":
            content = _csv(columns, rows, numeric=numeric)
            result["content"] = content
            result["content_type"] = "text/csv; charset=utf-8"
            result["content_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        else:
            document = _xlsx(
                columns, rows, numeric=numeric, dates=dates
            )
            result["content_base64"] = base64.b64encode(document).decode("ascii")
            result["content_type"] = _XLSX_CONTENT_TYPE
            result["content_sha256"] = hashlib.sha256(document).hexdigest()
        self._record_exchange(
            "export",
            dataset,
            status="succeeded",
            result=result,
            content_sha256=result.get("content_sha256"),
        )
        return result

    def _export_rows(
        self, scope: BackendScope, dataset: str, context: AuthorizationContext
    ) -> tuple[tuple[str, ...], list[dict[str, object]], list[str]]:
        spec = EXCHANGE_DATASETS.get(dataset)
        if spec is None:
            raise ExchangeError("EXCHANGE_DATASET_UNKNOWN")
        warnings: list[str] = []
        if dataset == "activities":
            rows = [
                {
                    "activity_id": item.activity_id,
                    "name": item.name,
                    "activity_type": _enum(item.activity_type),
                    "status": _enum(item.status),
                    "actual_start": _iso(item.actual_start),
                    "expected_finish": _iso(item.expected_finish),
                    "duration_value": str(item.duration_value),
                    "duration_unit": _enum(item.duration_unit),
                    "percent_complete": (
                        "" if item.percent_complete is None else item.percent_complete
                    ),
                    "wbs_id": item.wbs_id,
                }
                for item in sorted(
                    self.activity_repository.list(scope),
                    key=lambda item: item.activity_id,
                )
            ]
            return ACTIVITY_COLUMNS, rows, warnings
        if dataset == "resources":
            rows = [
                {
                    "resource_id": item.resource_id,
                    "name": item.name,
                    "resource_type": item.resource_type,
                    "parent_resource_id": item.parent_resource_id,
                    "calendar_id": item.calendar_id,
                    "default_units_per_time": item.default_units_per_time,
                    "unit_of_measure": item.unit_of_measure,
                    "email": item.email,
                    "is_active": "true" if item.is_active else "false",
                }
                for item in sorted(
                    self.resource_repository.list(
                        scope.tenant_id, scope.project_id, scope.project_revision
                    ),
                    key=lambda item: item.resource_id,
                )
            ]
            return RESOURCE_COLUMNS, rows, warnings
        if dataset == "wbs":
            if self.wbs_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "wbs_id": item.wbs_id,
                    "code": item.code,
                    "name": item.name,
                    "parent_wbs_id": item.parent_wbs_id,
                    "sequence_number": item.sequence_number,
                }
                for item in sorted(
                    self.wbs_repository.list(scope),
                    key=lambda item: item.wbs_id,
                )
            ]
            return WBS_COLUMNS, rows, warnings
        if dataset == "assignments":
            if self.assignment_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "assignment_id": item.assignment_id,
                    "activity_id": item.activity_id,
                    "resource_id": item.resource_id,
                    "role_id": item.role_id,
                    "units": _decimal_text(item.units),
                    "actual_units": _decimal_text(item.actual_units),
                    "remaining_units": _decimal_text(item.remaining_units),
                    "planned_cost": _decimal_text(item.planned_cost),
                    "actual_cost": _decimal_text(item.actual_cost),
                    "remaining_cost": _decimal_text(item.remaining_cost),
                    "unit": item.unit,
                    "currency": item.currency,
                    "calendar_id": item.calendar_id,
                }
                for item in sorted(
                    self.assignment_service.list(scope),
                    key=lambda item: item.assignment_id,
                )
            ]
            return ASSIGNMENT_COLUMNS, rows, warnings
        if dataset == "costs":
            if self.expense_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "expense_id": item.expense_id,
                    "name": item.name,
                    "category": item.category,
                    "activity_id": item.activity_id,
                    "wbs_id": item.wbs_id,
                    "expense_date": item.expense_date,
                    "planned_cost": _decimal_text(item.planned_cost),
                    "actual_cost": _decimal_text(item.actual_cost),
                    "remaining_cost": _decimal_text(item.remaining_cost),
                    "currency": item.currency,
                    "note": item.note,
                }
                for item in sorted(
                    self.expense_service.list(scope),
                    key=lambda item: item.expense_id,
                )
            ]
            return COST_COLUMNS, rows, warnings
        if dataset == "calendars":
            if self.calendar_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = []
            for item in self.calendar_api.list(scope, auth_context=context)[
                "calendars"
            ]:
                rows.append(self._calendar_row(scope, item, context, warnings))
            rows.sort(key=lambda row: (row["calendar_id"], row["calendar_version"]))
            return CALENDAR_COLUMNS, rows, warnings
        if dataset == "relationships":
            if self.relationship_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "relationship_id": item["relationship_id"],
                    "predecessor_id": item["predecessor_id"],
                    "successor_id": item["successor_id"],
                    "relationship_type": item["relationship_type"],
                    "lag_value": item["lag_value"],
                    "lag_unit": item["lag_unit"],
                }
                for item in sorted(
                    (
                        dto["relationship"]
                        for dto in self.relationship_api.list(
                            scope, auth_context=context
                        )
                    ),
                    key=lambda item: item["relationship_id"],
                )
            ]
            return RELATIONSHIP_COLUMNS, rows, warnings
        if dataset == "constraints":
            if self.constraint_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "constraint_id": item["constraint_id"],
                    "activity_id": item["activity_id"],
                    "constraint_type": item["constraint_type"],
                    "constraint_date": item["constraint_date"],
                }
                for item in sorted(
                    (
                        dto["constraint"]
                        for dto in self.constraint_api.list(
                            scope, auth_context=context
                        )
                    ),
                    key=lambda item: item["constraint_id"],
                )
            ]
            return CONSTRAINT_COLUMNS, rows, warnings
        if dataset == "code_definitions":
            if self.code_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            # ``list`` is ordered by code_id and each definition keeps its values in
            # stored order, so the sheet's row order *is* the dictionary order. The
            # rows are deliberately not re-sorted by value_id.
            rows = []
            for dto in self.code_api.list(scope, auth_context=context):
                code = dto["code"]
                if not code["values"]:
                    rows.append(
                        {
                            "code_id": code["code_id"],
                            "value_id": "",
                            "name": code["name"],
                            "subject_area": code["subject_area"],
                            "scope_kind": code["scope_kind"],
                            "scope_key": code["scope_key"],
                            "value": "",
                            "description": "",
                        }
                    )
                    continue
                for item in code["values"]:
                    rows.append(
                        {
                            "code_id": code["code_id"],
                            "value_id": item["value_id"],
                            "name": code["name"],
                            "subject_area": code["subject_area"],
                            "scope_kind": code["scope_kind"],
                            "scope_key": code["scope_key"],
                            "value": item["value"],
                            # A missing description is a real state, not an empty
                            # one, so it is written as an empty cell and read back
                            # as None.
                            "description": item["description"] or "",
                        }
                    )
            return CODE_DEFINITION_COLUMNS, rows, warnings
        if dataset == "code_assignments":
            if self.code_assignment_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "code_id": item["code_id"],
                    "value_id": item["value_id"],
                    "owner_type": item["owner_type"],
                    "owner_id": item["owner_id"],
                    "metadata": item["metadata"] or "",
                }
                for item in sorted(
                    (
                        dto["assignment"]
                        for dto in self.code_assignment_api.list(
                            scope, auth_context=context
                        )
                    ),
                    key=lambda item: (
                        item["code_id"],
                        item["value_id"],
                        item["owner_type"],
                        item["owner_id"],
                    ),
                )
            ]
            return CODE_ASSIGNMENT_COLUMNS, rows, warnings
        if dataset == "udf_definitions":
            if self.udf_definition_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            definitions = self.udf_definition_service.list_definitions(
                scope, UDF_REGISTRY_VERSION, None
            )
            rows = [
                {
                    "udf_id": d.udf_id,
                    "subject_area": d.subject_area,
                    "display_name": d.display_name,
                    "data_type": d.data_type.value,
                    "writable": "true" if d.writable else "false",
                    "nullable": "true" if d.nullable else "false",
                    "unit": d.unit or "",
                    "allowed_values": json.dumps(list(d.allowed_values)),
                }
                for d in sorted(definitions, key=lambda d: d.udf_id)
            ]
            return UDF_DEFINITION_COLUMNS, rows, warnings
        if dataset == "udf_values":
            if self.udf_value_service is None or self.udf_definition_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            definitions = self.udf_definition_service.list_definitions(
                scope, UDF_REGISTRY_VERSION, None
            )
            activities = sorted(
                self.activity_repository.list(scope),
                key=lambda a: a.activity_id,
            )
            rows = []
            for activity in activities:
                for definition in definitions:
                    if definition.subject_area.lower() != "activity":
                        continue
                    loaded = self.udf_value_service.read_value(
                        scope, definition.udf_id, "activity", activity.activity_id
                    )
                    if loaded is None:
                        continue
                    value_type, value_text = _encode_udf_value(
                        definition.data_type, loaded.value
                    )
                    rows.append(
                        {
                            "udf_id": definition.udf_id,
                            "object_type": "activity",
                            "object_id": activity.activity_id,
                            "value_type": value_type,
                            "value": value_text,
                        }
                    )
            rows.sort(key=lambda r: (r["object_id"], r["udf_id"]))
            return UDF_VALUE_COLUMNS, rows, warnings
        if dataset == "baselines":
            if self.baseline_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "baseline_id": dto["baseline"]["baseline_id"],
                    "name": dto["baseline"]["name"],
                    "baseline_type": dto["baseline"]["baseline_type"],
                    "source_revision": dto["baseline"]["source_revision"],
                    "created_at": dto["baseline"]["created_at"],
                    "notes": dto["baseline"].get("notes") or "",
                }
                for dto in sorted(
                    self.baseline_api.list(scope, auth_context=context),
                    key=lambda dto: dto["baseline"]["baseline_id"],
                )
            ]
            return BASELINE_COLUMNS, rows, warnings
        if dataset == "baseline_activity_values":
            if self.baseline_api is None or self.baseline_activity_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = []
            for dto in self.baseline_api.list(scope, auth_context=context):
                baseline_id = dto["baseline"]["baseline_id"]
                values = self.baseline_activity_repository.list(scope, baseline_id)
                for v in sorted(values, key=lambda v: v.activity_id):
                    rows.append(
                        {
                            "baseline_id": baseline_id,
                            "activity_id": v.activity_id,
                            "planned_start": v.planned_start.isoformat(),
                            "planned_finish": v.planned_finish.isoformat(),
                            "budgeted_cost": _decimal_text(v.budgeted_cost),
                            "currency": v.currency,
                            "wbs_id": v.wbs_id or "",
                            "earned_value_technique": v.earned_value_technique,
                        }
                    )
            rows.sort(key=lambda r: (r["baseline_id"], r["activity_id"]))
            return BASELINE_ACTIVITY_VALUE_COLUMNS, rows, warnings
        if dataset == "roles":
            if self.role_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            rows = [
                {
                    "role_id": item.role_id,
                    "name": item.name,
                    "description": item.description or "",
                    "parent_role_id": item.parent_role_id or "",
                    "calculate_costs_from_units": "true" if item.calculate_costs_from_units else "false",
                }
                for item in sorted(
                    self.role_repository.list(
                        scope.tenant_id, scope.project_id, scope.project_revision
                    ),
                    key=lambda item: item.role_id,
                )
            ]
            return ROLE_COLUMNS, rows, warnings
        stored = sorted(
            self.risk_store.list_risks(scope.tenant_id, scope.project_id),
            key=lambda item: item.risk.risk_id,
        )
        rows = [
            {
                "risk_id": item.risk.risk_id,
                "title": item.risk.title,
                "description": item.risk.description,
                "category": item.risk.category,
                "status": item.risk.status,
                "probability": item.risk.probability,
                "impact": item.risk.impact,
                "score": item.risk.score,
                "exposure": item.risk.exposure_level,
                "owner": item.risk.owner,
                "response_strategy": item.risk.response_strategy,
                "date_identified": item.risk.date_identified,
                "response_owner": item.risk.response_owner or "",
                "response_due_date": item.risk.response_due_date or "",
                "responsible_manager": item.risk.responsible_manager or "",
                "closure_note": item.risk.closure_note or "",
            }
            for item in stored
        ]
        return RISK_COLUMNS, rows, warnings

    def _calendar_row(
        self,
        scope: BackendScope,
        item: Mapping[str, Any],
        context: AuthorizationContext,
        warnings: list[str],
    ) -> dict[str, object]:
        """Flatten one stored calendar, keeping every fact the target must restore."""
        assert self.calendar_api is not None
        calendar_id = str(item["calendar_id"])
        calendar_version = str(item["calendar_version"])
        definition = self.calendar_api.get_definition(
            scope, calendar_id, calendar_version, auth_context=context
        )
        snapshot = None if definition is None else definition["definition"]
        if snapshot is None:
            warnings.append(f"CALENDAR_DEFINITION_ABSENT:{calendar_id}:{calendar_version}")
        exceptions = [
            {
                "date": exception["date"],
                "mode": exception["mode"],
                "system": exception["system"],
                "total_work_hours": exception["total_work_hours"],
                "intervals": exception["intervals"],
            }
            for exception in self.calendar_api.list_exceptions(
                scope, calendar_id, calendar_version, auth_context=context
            )
        ]
        work_hours: list[dict[str, object]] = []
        try:
            for kind in sorted(WORK_HOUR_KINDS):
                work_hours.extend(
                    {
                        "kind": rule["kind"],
                        "weekday": rule["weekday"],
                        "is_working_day": rule["is_working_day"],
                        "total_work_hours": rule["total_work_hours"],
                        "intervals": rule["intervals"],
                    }
                    for rule in self.calendar_api.list_work_hours(
                        scope, calendar_id, calendar_version, kind, auth_context=context
                    )
                )
        except P6CalendarAPIError as exc:
            # A deployment without the work-hour contract cannot carry those
            # rules; the export says so instead of silently omitting them.
            warnings.append(
                f"CALENDAR_WORK_HOURS_UNAVAILABLE:{calendar_id}:{calendar_version}:{exc}"
            )
        factors = {} if snapshot is None else dict(snapshot.get("time_period_factors", {}))
        return {
            "calendar_id": calendar_id,
            "calendar_version": calendar_version,
            "name": item["name"],
            "kind": item["kind"],
            "calendar_type": item["calendar_type"],
            "base_calendar_id": item["base_calendar_id"],
            "base_calendar_version": item["base_calendar_version"],
            "definition_present": "true" if snapshot is not None else "false",
            "system": "" if snapshot is None else snapshot.get("system", ""),
            "working_weekdays": "" if snapshot is None else _json_text(snapshot["working_weekdays"]),
            "holidays": "" if snapshot is None else _json_text(snapshot["holidays"]),
            "daily_intervals": (
                "" if snapshot is None else _json_text(snapshot.get("daily_intervals", {}))
            ),
            "hours_per_day": factors.get("hours_per_day", ""),
            "hours_per_week": factors.get("hours_per_week", ""),
            "hours_per_month": factors.get("hours_per_month", ""),
            "hours_per_year": factors.get("hours_per_year", ""),
            "exceptions": _json_text(exceptions),
            "work_hours": _json_text(work_hours),
        }

    # -- whole-project workbook -----------------------------------------------

    def export_workbook(
        self,
        *,
        scope: BackendScope,
        context: AuthorizationContext,
        generated_at: datetime,
        project: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Write one workbook with a sheet per exchange dataset.

        A dataset with no rows keeps its sheet: a sheet that vanished from the
        file cannot be told apart from one the writer never tried to write, and
        the manifest is supposed to be readable on its own.
        """
        self._check(scope, context, Permission.PROJECT_READ)
        specs: list[_SheetSpec] = []
        entries: list[dict[str, Any]] = []
        warnings: list[str] = []
        for name in WORKBOOK_SHEET_ORDER:
            numeric, dates = _TYPED_XLSX_COLUMNS.get(name, (frozenset(), frozenset()))
            if name == "project":
                columns: Sequence[str] = PROJECT_COLUMNS
                rows: list[dict[str, object]] = [
                    {column: project.get(column, "") for column in PROJECT_COLUMNS}
                ]
                sheet_warnings: list[str] = []
                importable = False
            else:
                columns, rows, sheet_warnings = self._export_rows(scope, name, context)
                importable = bool(EXCHANGE_DATASETS[name]["importable"])
            warnings.extend(f"{name}: {text}" for text in sheet_warnings)
            specs.append(_SheetSpec(name, columns, rows, numeric=numeric, dates=dates))
            entries.append(
                {
                    "sheet": name,
                    "dataset": name,
                    "fields": list(columns),
                    "field_count": len(columns),
                    "row_count": len(rows),
                    "importable": importable,
                    "warnings": [f"{name}: {text}" for text in sheet_warnings],
                    **(
                        {"reason": WORKBOOK_READ_ONLY_SHEETS[name]}
                        if name in WORKBOOK_READ_ONLY_SHEETS
                        else {}
                    ),
                }
            )
        manifest_rows = [
            {
                "kind": "schema",
                "name": WORKBOOK_SCHEMA_VERSION,
                "fields": "",
                "field_count": 0,
                "row_count": 0,
                "importable": "false",
                "note": f"project_revision={scope.project_revision}",
            }
        ]
        for entry in entries:
            manifest_rows.append(
                {
                    "kind": "sheet",
                    "name": entry["sheet"],
                    "fields": ",".join(entry["fields"]),
                    "field_count": entry["field_count"],
                    "row_count": entry["row_count"],
                    "importable": "true" if entry["importable"] else "false",
                    "note": entry.get("reason") or "; ".join(entry["warnings"]),
                }
            )
        for item in WORKBOOK_UNEXPORTED_ENTITIES:
            manifest_rows.append(
                {
                    "kind": "unsupported_entity",
                    "name": item["entity"],
                    "fields": "",
                    "field_count": 0,
                    "row_count": 0,
                    "importable": "false",
                    "note": item["code"],
                }
            )
        specs.append(
            _SheetSpec(WORKBOOK_MANIFEST_SHEET, MANIFEST_COLUMNS, manifest_rows)
        )
        document = _workbook(specs)
        content_type = _XLSX_CONTENT_TYPE
        result: dict[str, Any] = {
            "kind": "workbook",
            "schema_version": WORKBOOK_SCHEMA_VERSION,
            "format": "xlsx",
            "generated_at": generated_at.isoformat(),
            "project_revision": scope.project_revision,
            "manifest": {
                "sheets": entries,
                "sheet_count": len(specs),
                "dataset_count": len(entries) - 1,
                "total_records": sum(
                    int(entry["row_count"])
                    for entry in entries
                    if entry["sheet"] != "project"
                ),
                "unsupported_entities": [dict(item) for item in WORKBOOK_UNEXPORTED_ENTITIES],
                "warnings": warnings,
            },
            "content_type": content_type,
            "content_base64": base64.b64encode(document).decode("ascii"),
            "content_sha256": hashlib.sha256(document).hexdigest(),
        }
        self._record_exchange(
            "export",
            "workbook",
            status="succeeded",
            result={"format": "xlsx", "row_count": result["manifest"]["total_records"]},
            content_sha256=result["content_sha256"],
        )
        return result

    def _validate_workbook(
        self,
        scope: BackendScope,
        content: str,
        *,
        root_policy: str,
    ) -> dict[str, Any]:
        """Validate every sheet through the single-dataset importer.

        Each sheet is re-encoded as canonical CSV before it reaches
        ``_validate_import`` because that is the product's only importer: giving
        the validation code a second entry shape would be the competing
        architecture. The re-encode keeps the sheet's own headers, so a missing or
        unknown column is reported by exactly the code that reports it for a
        standalone upload.
        """
        if root_policy not in WBS_ROOT_POLICIES:
            raise ExchangeError("EXCHANGE_WBS_ROOT_POLICY_UNKNOWN")
        # The catalogue publishes one payload bound and the standalone importer
        # enforces it, so the workbook is held to the same limit before any of its
        # sheets are decoded.
        if len(content) > MAX_IMPORT_CHARS:
            raise ExchangeError("EXCHANGE_CONTENT_TOO_LARGE")
        _, sheets = _xlsx_values(content)
        entries: dict[str, dict[str, Any]] = {}
        sheet_order: list[str] = []
        parsed: dict[str, dict[str, Any]] = {}
        errors: list[dict[str, Any]] = []
        warnings: list[str] = []
        pending: dict[str, set[str]] = {}
        sheets_by_dataset: dict[str, tuple[list[str], list[list[Any]]]] = {}
        seen: set[str] = set()
        for title, values in sheets:
            name = title.strip().lower()
            if name in seen:
                errors.append(
                    {
                        "sheet": title,
                        "dataset": name,
                        "row": 1,
                        "field": "sheet",
                        "code": "WORKBOOK_SHEET_DUPLICATE",
                    }
                )
                continue
            seen.add(name)
            sheet_order.append(name)
            headers, rows = _sheet_rows(values)
            if name in WORKBOOK_READ_ONLY_SHEETS:
                entries[name] = {
                    "sheet": name,
                    "dataset": name,
                    "columns": headers,
                    "row_count": len(rows),
                    "importable": False,
                    "valid": True,
                    "accepted": 0,
                    "rejected": 0,
                    "errors": [],
                    "warnings": [],
                    "reason": WORKBOOK_READ_ONLY_SHEETS[name],
                }
                if rows:
                    warnings.append(
                        f"{name}: {len(rows)} row(s) not imported "
                        f"({WORKBOOK_READ_ONLY_SHEETS[name]})"
                    )
                continue
            if name not in EXCHANGE_DATASETS:
                errors.append(
                    {
                        "sheet": title,
                        "dataset": name,
                        "row": 1,
                        "field": "sheet",
                        "code": "WORKBOOK_SHEET_UNKNOWN",
                    }
                )
                continue
            for index, row in enumerate(rows, start=2):
                if None in row:
                    errors.append(
                        {
                            "sheet": name,
                            "dataset": name,
                            "row": index,
                            "field": "row",
                            "code": "EXCHANGE_ROW_ARITY",
                        }
                    )
            if not headers:
                entries[name] = {
                    "sheet": name,
                    "dataset": name,
                    "columns": list(EXCHANGE_DATASETS[name]["columns"]),
                    "row_count": 0,
                    "importable": True,
                    "valid": True,
                    "accepted": 0,
                    "rejected": 0,
                    "errors": [],
                    "warnings": [],
                    "mapped_columns": 0,
                    "unknown_columns": [],
                    "missing_columns": list(EXCHANGE_DATASETS[name]["columns"]),
                }
                warnings.append(f"{name}: sheet has no header row, nothing to import")
                continue
            sheets_by_dataset[name] = (headers, rows)

        # Producers are validated ahead of the sheets that point at them, so a row
        # may reference an identity another sheet of the same file creates. The
        # report keeps the file's own sheet order; only validation is sequenced.
        for dataset in WORKBOOK_IMPORT_ORDER:
            sheet = sheets_by_dataset.pop(dataset, None)
            if sheet is None:
                continue
            headers, rows = sheet
            numeric = _TYPED_XLSX_COLUMNS.get(dataset, (frozenset(), frozenset()))[0]
            result = self._validate_import(
                scope,
                dataset,
                _csv(headers, rows, numeric=numeric),
                "csv",
                # Only the WBS sheet holds a project-parent row, so only it can
                # take a root policy; the importer refuses the pair elsewhere.
                root_policy=root_policy if dataset == "wbs" else "reject",
                pending={name: set(identities) for name, identities in pending.items()},
                pending_rows=parsed,
            )
            canonical = list(EXCHANGE_DATASETS[dataset]["columns"])
            mapped = [column for column in headers if column in canonical]
            entry = {
                "sheet": dataset,
                "dataset": dataset,
                "columns": canonical,
                "row_count": int(result["row_count"]),
                "importable": True,
                "valid": bool(result["valid"]),
                "accepted": int(result["accepted"]),
                "rejected": int(result["rejected"]),
                "errors": [
                    {**error, "sheet": dataset, "dataset": dataset}
                    for error in result["errors"]
                ],
                "warnings": [],
                "mapped_columns": len(mapped),
                "unknown_columns": [
                    column for column in headers if column not in canonical
                ],
                "missing_columns": [
                    column for column in canonical if column not in headers
                ],
            }
            if result.get("wbs_root") is not None:
                entry["wbs_root"] = result["wbs_root"]
            entries[dataset] = entry
            errors.extend(entry["errors"])
            parsed[dataset] = result
            identity = canonical[0]
            written = {str(row[identity]) for row in result["parsed_rows"]}
            root_plan = result.get("root_plan")
            if root_plan is not None and root_plan["action"] != "create":
                # The file's root row is folded into the target's own root, so no
                # node in the target will ever carry the id the file gave it.
                written.discard(str(root_plan["source_root_id"]))
            pending[dataset] = written
        ordered = [entries[name] for name in sheet_order if name in entries]
        totals = {
            field: sum(
                int(entry.get(field, 0))
                for entry in ordered
                if entry.get("importable", False)
            )
            for field in ("row_count", "accepted", "rejected")
        }
        return {
            "kind": "workbook",
            "schema_version": WORKBOOK_SCHEMA_VERSION,
            "format": "xlsx",
            "sheets": [entry["sheet"] for entry in ordered],
            "datasets": ordered,
            "row_count": totals["row_count"],
            "accepted": totals["accepted"],
            "rejected": totals["rejected"],
            "valid": not errors and all(bool(entry["valid"]) for entry in ordered),
            "errors": errors,
            "warnings": warnings,
            "parsed_rows": parsed,
        }
    def _calendar_conflicts(
        self,
        scope: BackendScope,
        context: AuthorizationContext,
        parsed: Mapping[str, Mapping[str, Any]],
    ):
        """Protect the calendars already stored in the target, if any are incoming.

        Versioned calendars are additions rather than replacements, and
        ``_check_calendars`` already refuses an exact identity, so a conflict here
        is evidence the operator reads, not a new refusal.
        """
        from .importing.calendar_baseline_protection import (
            CalendarBaselineProtector,
            CalendarIdentity,
        )

        rows = list((parsed.get("calendars") or {}).get("parsed_rows") or [])
        if not rows or self.calendar_api is None:
            return None

        def identity(row: Mapping[str, Any]) -> CalendarIdentity:
            def sequence(field: str) -> list[Any]:
                value = row.get(field)
                if isinstance(value, str):
                    try:
                        value = json.loads(value or "[]")
                    except (TypeError, ValueError):
                        value = []
                return list(value) if isinstance(value, (list, tuple)) else []

            base = row.get("base_calendar_id")
            return CalendarIdentity(
                calendar_id=str(row.get("calendar_id") or ""),
                name=str(row.get("name") or ""),
                working_weekdays=tuple(
                    int(item) for item in sequence("working_weekdays")
                ),
                holiday_count=len(sequence("holidays")),
                hours_per_day=str(row.get("hours_per_day") or ""),
                parent_calendar_id=None if not base else str(base),
                scope_tenant=scope.tenant_id,
                scope_project=scope.project_id,
            )

        existing_rows = self._export_rows(scope, "calendars", context)[1]
        protector = CalendarBaselineProtector(
            existing_calendars={
                str(row["calendar_id"]): identity(row) for row in existing_rows
            }
        )
        return protector.run_full_check(
            [identity(row) for row in rows], [], authorized_calendar_overwrites=()
        )

    def _stage_workbook(
        self,
        *,
        scope: BackendScope,
        session_id: str,
        checked: Mapping[str, Any],
        outcome: str,
        protection_report=None,
        created: Mapping[str, Sequence[str]] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Drive the seven staging stages from counters the run really produced.

        The staging workflow records what happened; it does not decide what
        happens. COMMIT is only completed for a batch that was written, and a
        rolled-back batch stops at COMMIT with the rollback in its audit trail.
        """
        from .importing.calendar_baseline_protection import (
            CalendarBaselineProtectionReport,
        )
        from .importing.staging_workflow import ImportStagingWorkflow, StagingStage

        entries = list(checked["datasets"])
        importable = [entry for entry in entries if entry.get("importable", False)]
        workflow = ImportStagingWorkflow(
            session_id=session_id,
            project_id=scope.project_id,
            tenant_id=scope.tenant_id,
        )
        workflow.complete_upload(
            file_name=f"{scope.project_id}-exchange.xlsx",
            file_format="xlsx",
            sheet_count=len(entries),
            total_rows=int(checked["row_count"]),
        )
        workflow.advance_to(StagingStage.MAPPING)
        unmapped = [
            {"entity": entry["dataset"], "field": field, "reason": "SOURCE_FIELD_UNKNOWN"}
            for entry in importable
            for field in entry.get("unknown_columns", [])
        ] + [
            {"entity": entry["dataset"], "field": field, "reason": "TARGET_COLUMN_MISSING"}
            for entry in importable
            for field in entry.get("missing_columns", [])
        ]
        workflow.complete_mapping(
            entity_mappings_applied=len(importable),
            fields_mapped=sum(int(entry.get("mapped_columns", 0)) for entry in importable),
            fields_unmapped=len(unmapped),
            unmapped_fields=unmapped,
        )
        workflow.advance_to(StagingStage.VALIDATION)
        # One row is one validation pass: the row is the unit the importer accepts
        # or refuses. Error counts stay at the file level, because a missing column
        # is a defect of the sheet rather than of any row in it.
        workflow.complete_validation(
            total_checks=sum(int(entry["row_count"]) for entry in importable),
            passed=sum(int(entry["accepted"]) for entry in importable),
            warnings=len(checked.get("warnings", [])),
            errors=len(checked.get("errors", [])),
        )
        if outcome == "blocked":
            return self._staging_dict(workflow)
        workflow.advance_to(StagingStage.CONFLICT_DETECTION)
        workflow.complete_conflict_detection(
            protection_report=(
                protection_report
                if protection_report is not None
                else CalendarBaselineProtectionReport()
            )
        )
        workflow.advance_to(StagingStage.PREVIEW)
        workflow.complete_preview(
            entities_to_import={
                entry["dataset"]: int(entry["accepted"])
                for entry in importable
                if int(entry["accepted"])
            },
            total_records=int(checked["accepted"]),
        )
        if outcome == "preview":
            # A preview stops at the tab the operator is still deciding on.
            # Advancing it to COMMIT would write a completion for a batch that
            # nothing persisted.
            return self._staging_dict(workflow)
        workflow.advance_to(StagingStage.COMMIT)
        if outcome == "rolled_back":
            # Nothing was committed, so the trail records the refusal rather than a
            # completion that the transaction undid.
            workflow.rollback_commit(reason or "EXCHANGE_APPLY_FAILED")
            return self._staging_dict(workflow)
        written = {str(key): list(value) for key, value in (created or {}).items()}
        workflow.complete_commit(
            records_persisted=sum(len(value) for value in written.values()),
            entities_persisted={key: len(value) for key, value in written.items()},
            transaction_id=session_id,
        )
        workflow.advance_to(StagingStage.RESULTS)
        workflow.complete_results()
        return self._staging_dict(workflow)

    @staticmethod
    def _staging_dict(workflow) -> dict[str, Any]:
        """Serialize a staging session with its audit trail.

        ``to_dict`` omits the session's own ``audit_log`` unless a results summary
        was produced, and the trail is the part this run has to keep.
        """
        payload = workflow.session.to_dict()
        payload["audit_entries"] = list(workflow.session.audit_log)
        return payload

    def preview_workbook(
        self,
        *,
        scope: BackendScope,
        content: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        wbs_root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_READ)
        result = self._validate_workbook(scope, content, root_policy=wbs_root_policy)
        parsed = result.pop("parsed_rows")
        report = self._calendar_conflicts(scope, context, parsed)
        result["conflicts"] = (
            [] if report is None else [conflict.to_dict() for conflict in report.conflicts]
        )
        result["staging"] = self._stage_workbook(
            scope=scope,
            session_id=self._request_sha("workbook", content, "xlsx", wbs_root_policy)[:16],
            checked=result,
            outcome="preview" if result["valid"] else "blocked",
            protection_report=report,
        )
        self._record_run(
            scope=scope,
            dataset="workbook",
            mode="preview",
            content=content,
            import_format="xlsx",
            actor_id=context.user_id,
            occurred_at=occurred_at,
            result=result,
            idempotency_key=None,
            root_policy=wbs_root_policy,
        )
        self._record_exchange(
            "preview", "workbook", status="succeeded" if result["valid"] else "failed",
            result={"format": "xlsx", "valid": result["valid"],
                    "row_count": result["row_count"], "accepted": result["accepted"],
                    "rejected": result["rejected"]},
        )
        return result

    def apply_workbook(
        self,
        *,
        scope: BackendScope,
        content: str,
        idempotency_key: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        wbs_root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_WRITE)
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ExchangeError("EXCHANGE_IDEMPOTENCY_KEY_REQUIRED")
        key = idempotency_key.strip()
        request_sha = self._request_sha("workbook", content, "xlsx", wbs_root_policy)
        session_id = request_sha[:16]
        existing = self.store.read_idempotency(scope.tenant_id, scope.project_id, key)
        if existing is not None:
            if existing.request_sha256 != request_sha:
                raise ExchangeIdempotencyReuse("EXCHANGE_IDEMPOTENCY_KEY_REUSE")
            run = self.store.read_run(scope.tenant_id, scope.project_id, existing.run_id)
            if run is None:
                raise ExchangeError("EXCHANGE_RUN_NOT_FOUND")
            self._record_exchange(
                "apply", "workbook", status="replayed", run_id=run.run_id
            )
            return {**run.result, "run_id": run.run_id, "replayed": True}

        checked = self._validate_workbook(
            scope, content, root_policy=wbs_root_policy
        )
        parsed = checked.pop("parsed_rows")
        report = self._calendar_conflicts(scope, context, parsed)
        checked["conflicts"] = (
            [] if report is None else [conflict.to_dict() for conflict in report.conflicts]
        )
        if not checked["valid"]:
            checked["atomic"] = True
            checked["replayed"] = False
            # Nothing was written, so there was nothing to undo: this is the
            # difference between a refused file and a rolled-back transaction.
            checked["rolled_back"] = False
            checked["staging"] = self._stage_workbook(
                scope=scope,
                session_id=session_id,
                checked=checked,
                outcome="blocked",
            )
            self._record_run(
                scope=scope,
                dataset="workbook",
                mode="apply",
                content=content,
                import_format="xlsx",
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=checked,
                idempotency_key=key,
                root_policy=wbs_root_policy,
            )
            self._record_exchange("apply", "workbook", status="failed", result=checked)
            return checked
        if self.transaction_manager is None:
            raise ExchangeError("EXCHANGE_TRANSACTION_UNAVAILABLE")

        try:
            with self.transaction_manager.transaction():
                created: dict[str, list[str]] = {}
                for dataset in WORKBOOK_IMPORT_ORDER:
                    entry = parsed.get(dataset)
                    if entry is None or not entry["parsed_rows"]:
                        continue
                    created[dataset] = self._apply_rows(
                        scope,
                        dataset,
                        entry["parsed_rows"],
                        context,
                        root_plan=entry.get("root_plan"),
                        occurred_at=occurred_at,
                        idempotency_key=key,
                    )
                applied = dict(checked)
                applied["created"] = created
                applied["created_count"] = sum(len(rows) for rows in created.values())
                applied["atomic"] = True
                applied["replayed"] = False
                applied["valid"] = True
                applied["staging"] = self._stage_workbook(
                    scope=scope,
                    session_id=session_id,
                    checked=checked,
                    outcome="committed",
                    protection_report=report,
                    created=created,
                )
                run = self._record_run(
                    scope=scope,
                    dataset="workbook",
                    mode="apply",
                    content=content,
                    import_format="xlsx",
                    actor_id=context.user_id,
                    occurred_at=occurred_at,
                    result=applied,
                    idempotency_key=key,
                    commit=False,
                    root_policy=wbs_root_policy,
                )
        except Exception as exc:  # noqa: BLE001 - the whole workbook is one unit
            known_code = (
                str(exc)
                if isinstance(exc, _KNOWN_APPLY_ERRORS)
                else "EXCHANGE_APPLY_FAILED"
            )
            failed = self._invalid(
                "workbook",
                (),
                int(checked.get("row_count", 0)),
                [],
                [{"row": 0, "field": "apply", "code": known_code}],
            )
            failed["kind"] = "workbook"
            failed["format"] = "xlsx"
            failed["atomic"] = True
            failed["rolled_back"] = True
            failed["datasets"] = checked["datasets"]
            failed["conflicts"] = checked["conflicts"]
            failed["warnings"] = checked["warnings"]
            failed["staging"] = self._stage_workbook(
                scope=scope,
                session_id=session_id,
                checked=checked,
                outcome="rolled_back",
                protection_report=report,
                reason=known_code,
            )
            # A rolled-back workbook does not reserve the key: the operator fixes
            # the sheet and retries with the same one.
            self._record_run(
                scope=scope,
                dataset="workbook",
                mode="apply",
                content=content,
                import_format="xlsx",
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=failed,
                idempotency_key=None,
                root_policy=wbs_root_policy,
            )
            self._record_exchange("apply", "workbook", status="failed", result=failed)
            return failed
        applied["run_id"] = run.run_id
        self._record_exchange(
            "apply", "workbook", status="succeeded", result=applied, run_id=run.run_id
        )
        return applied

    # -- import ---------------------------------------------------------------

    def preview_import(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        content: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_READ)
        result = self._validate_import(
            scope, dataset, content, import_format, root_policy=root_policy
        )
        # ``wbs_root`` is the caller-facing statement of the root decision;
        # ``root_plan`` is the same fact in apply-internal form.
        result.pop("root_plan", None)
        self._record_run(
            scope=scope,
            dataset=dataset,
            mode="preview",
            content=content,
            import_format=import_format,
            actor_id=context.user_id,
            occurred_at=occurred_at,
            result=result,
            idempotency_key=None,
            root_policy=root_policy,
        )
        self._record_exchange(
            "preview", dataset, status="succeeded" if result["valid"] else "failed", result=result
        )
        return result

    def apply_import(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        content: str,
        idempotency_key: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> dict[str, Any]:
        self._check(scope, context, Permission.PROJECT_WRITE)
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ExchangeError("EXCHANGE_IDEMPOTENCY_KEY_REQUIRED")
        key = idempotency_key.strip()
        request_sha = self._request_sha(
            dataset, content, import_format, root_policy
        )
        existing = self.store.read_idempotency(
            scope.tenant_id, scope.project_id, key
        )
        if existing is not None:
            if existing.request_sha256 != request_sha:
                raise ExchangeIdempotencyReuse("EXCHANGE_IDEMPOTENCY_KEY_REUSE")
            run = self.store.read_run(scope.tenant_id, scope.project_id, existing.run_id)
            if run is None:
                raise ExchangeError("EXCHANGE_RUN_NOT_FOUND")
            self._record_exchange(
                "apply", dataset, status="replayed", run_id=run.run_id
            )
            return {**run.result, "run_id": run.run_id, "replayed": True}

        result = self._validate_import(
            scope, dataset, content, import_format, root_policy=root_policy
        )
        if not result["valid"]:
            result["atomic"] = True
            self._record_run(
                scope=scope,
                dataset=dataset,
                mode="apply",
                content=content,
                import_format=import_format,
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=result,
                idempotency_key=key,
                root_policy=root_policy,
            )
            self._record_exchange("apply", dataset, status="failed", result=result)
            return result
        if self.transaction_manager is None:
            raise ExchangeError("EXCHANGE_TRANSACTION_UNAVAILABLE")

        try:
            with self.transaction_manager.transaction():
                created = self._apply_rows(
                    scope,
                    dataset,
                    result["parsed_rows"],
                    context,
                    root_plan=result.get("root_plan"),
                    occurred_at=occurred_at,
                    idempotency_key=key,
                )
                applied = {
                    field: value
                    for field, value in result.items()
                    if field not in {"parsed_rows", "root_plan"}
                }
                applied["created"] = created
                applied["valid"] = True
                applied["atomic"] = True
                applied["replayed"] = False
                run = self._record_run(
                    scope=scope,
                    dataset=dataset,
                    mode="apply",
                    content=content,
                    import_format=import_format,
                    actor_id=context.user_id,
                    occurred_at=occurred_at,
                    result=applied,
                    idempotency_key=key,
                    commit=False,
                    root_policy=root_policy,
                )
        except Exception as exc:  # noqa: BLE001 - the batch is rolled back as a unit
            # A known domain error carries a stable code the caller can act on;
            # anything else is reported as a generic apply failure.
            known_code = (
                str(exc)
                if isinstance(exc, _KNOWN_APPLY_ERRORS)
                else "EXCHANGE_APPLY_FAILED"
            )
            failed = self._invalid(
                dataset,
                EXCHANGE_DATASETS[dataset]["columns"],
                int(result.get("row_count", 0)),
                list(result.get("rows", [])),
                [
                    {
                        "row": 0,
                        "field": "apply",
                        "code": known_code,
                    }
                ],
            )
            failed["format"] = result.get("format", "csv")
            failed["atomic"] = True
            if result.get("wbs_root") is not None:
                # The rolled-back batch still says which root decision it acted
                # on, so the failure is interpretable.
                failed["wbs_root"] = result["wbs_root"]
            # A rolled-back batch does not reserve the idempotency key: the
            # caller can correct the file and retry with the same key.
            self._record_run(
                scope=scope,
                dataset=dataset,
                mode="apply",
                content=content,
                import_format=import_format,
                actor_id=context.user_id,
                occurred_at=occurred_at,
                result=failed,
                idempotency_key=None,
                root_policy=root_policy,
            )
            self._record_exchange("apply", dataset, status="failed", result=failed)
            return failed
        applied["run_id"] = run.run_id
        self._record_exchange(
            "apply", dataset, status="succeeded", result=applied, run_id=run.run_id
        )
        return applied

    def _apply_rows(
        self,
        scope: BackendScope,
        dataset: str,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
        root_plan: Mapping[str, Any] | None = None,
        occurred_at: datetime | None = None,
        idempotency_key: str | None = None,
    ) -> list[str]:
        if dataset == "resources":
            created: list[str] = []
            for row in self._apply_order(rows):
                resource = P6Resource(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    project_revision=scope.project_revision,
                    resource_id=row["resource_id"],
                    name=row["name"],
                    resource_type=row["resource_type"],
                    parent_resource_id=row["parent_resource_id"],
                    calendar_id=row["calendar_id"],
                    default_units_per_time=row["default_units_per_time"],
                    unit_of_measure=row["unit_of_measure"],
                    email=row["email"],
                    is_active=row["is_active"],
                )
                self.resource_api.create(resource, auth_context=context)
                created.append(row["resource_id"])
            return created

        if dataset == "wbs":
            if self.wbs_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in self._wbs_apply_order(rows):
                parent = self._wbs_effective_parent(row, root_plan)
                if (
                    root_plan is not None
                    and root_plan["action"] != "create"
                    and row["wbs_id"] == root_plan["source_root_id"]
                    and row["parent_wbs_id"] is None
                ):
                    # The project already has its one allowed root; the file's
                    # root identity resolves onto it instead of being written.
                    continue
                item = WBSMaster(
                    scope,
                    row["wbs_id"],
                    WBSParentKind.WBS if parent is not None else WBSParentKind.PROJECT,
                    parent,
                    row["code"],
                    row["name"],
                    int(row["sequence_number"]),
                )
                self.wbs_api.create(item, auth_context=context)
                created.append(row["wbs_id"])
            return created

        if dataset == "activities":
            if self.activity_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["activity_id"]):
                activity = ActivityMaster(
                    scope=scope,
                    activity_id=row["activity_id"],
                    duration_value=Decimal(row["duration_value"] or "0"),
                    duration_unit=DurationUnit(row["duration_unit"]),
                    actual_start=_parse_date(row["actual_start"]),
                    expected_finish=_parse_date(row["expected_finish"]),
                    percent_complete=(
                        None
                        if row["percent_complete"] is None
                        else float(Decimal(row["percent_complete"]))
                    ),
                    name=row["name"],
                    activity_type=ActivityType(row["activity_type"]),
                    status=ActivityStatus(row["status"]),
                    wbs_id=row["wbs_id"],
                )
                self.activity_api.create(activity, auth_context=context)
                created.append(row["activity_id"])
            return created

        if dataset == "assignments":
            if self.assignment_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["assignment_id"]):
                assignment = P6ResourceAssignment(
                    scope=scope,
                    assignment_id=row["assignment_id"],
                    activity_id=row["activity_id"],
                    resource_id=row["resource_id"],
                    role_id=row["role_id"],
                    units=_parse_decimal(row["units"]),
                    actual_units=_parse_decimal(row["actual_units"]),
                    remaining_units=_parse_decimal(row["remaining_units"]),
                    planned_cost=_parse_decimal(row["planned_cost"]),
                    actual_cost=_parse_decimal(row["actual_cost"]),
                    remaining_cost=_parse_decimal(row["remaining_cost"]),
                    unit=row["unit"],
                    currency=row["currency"],
                    calendar_id=row["calendar_id"],
                )
                self.assignment_service.save(assignment)
                created.append(row["assignment_id"])
            return created

        if dataset == "calendars":
            if self.calendar_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created: list[str] = []
            for row in self._calendar_apply_order(rows):
                calendar_id = row["calendar_id"]
                calendar_version = row["calendar_version"]
                calendar = CalendarMaster(
                    scope=scope,
                    calendar_id=calendar_id,
                    calendar_version=calendar_version,
                    kind=row["kind"],
                    name=row["name"],
                    base_calendar_id=row["base_calendar_id"],
                    base_calendar_version=row["base_calendar_version"],
                    calendar_type=row["calendar_type"],
                )
                exceptions = tuple(
                    CalendarException(
                        scope,
                        calendar_id,
                        calendar_version,
                        date.fromisoformat(item["date"]),
                        item["mode"],
                        item["total_work_hours"],
                        tuple(
                            (time.fromisoformat(start), time.fromisoformat(end))
                            for start, end in item["intervals"]
                        ),
                        CalendarSystem(item["system"]),
                    )
                    for item in row["exceptions"]
                )
                rules = tuple(
                    CalendarWorkHourRule(
                        scope,
                        calendar_id,
                        calendar_version,
                        item["kind"],
                        item["weekday"],
                        item["is_working_day"],
                        None
                        if item["total_work_hours"] is None
                        else Decimal(item["total_work_hours"]),
                        tuple((str(start), str(end)) for start, end in item["intervals"]),
                    )
                    for item in row["work_hours"]
                )
                self.calendar_api.import_calendar(
                    scope,
                    calendar=calendar,
                    definition=row["definition"],
                    exceptions=exceptions,
                    work_hours=rules,
                    auth_context=context,
                )
                created.append(f"{calendar_id}:{calendar_version}")
            return created

        if dataset == "relationships":
            if self.relationship_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["relationship_id"]):
                relationship = RelationshipMaster(
                    scope=scope,
                    relationship_id=row["relationship_id"],
                    predecessor_id=row["predecessor_id"],
                    successor_id=row["successor_id"],
                    relationship_type=RelationshipType(row["relationship_type"]),
                    lag_value=Decimal(row["lag_value"]),
                    lag_unit=DurationUnit(row["lag_unit"]),
                )
                self.relationship_api.create(relationship, auth_context=context)
                created.append(row["relationship_id"])
            self._verify_relationships(scope, rows, context)
            return created

        if dataset == "constraints":
            if self.constraint_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["constraint_id"]):
                constraint = ConstraintMaster(
                    scope=scope,
                    constraint_id=row["constraint_id"],
                    activity_id=row["activity_id"],
                    constraint_type=ConstraintType(row["constraint_type"]),
                    constraint_date=_parse_date(row["constraint_date"]),
                )
                self.constraint_api.create(constraint, auth_context=context)
                created.append(row["constraint_id"])
            self._verify_constraints(scope, rows, context)
            return created

        if dataset == "code_definitions":
            if self.code_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            # One row per value, one write per dictionary: the register stores a
            # definition together with its ordered value list and refuses to amend
            # it later, so the rows of a code are folded back into that record.
            order: list[str] = []
            shapes: dict[str, tuple[str, str, str, str]] = {}
            values: dict[str, list[P6CodeValue]] = {}
            for row in rows:
                code_id = row["code_id"]
                if code_id not in shapes:
                    order.append(code_id)
                    shapes[code_id] = (
                        row["name"],
                        row["subject_area"],
                        row["scope_kind"],
                        row["scope_key"],
                    )
                    values[code_id] = []
                if row["value_id"]:
                    values[code_id].append(
                        P6CodeValue(
                            value_id=row["value_id"],
                            value=row["value"],
                            # An empty cell is the register's NULL, not a string.
                            description=(
                                None if not row["description"] else row["description"]
                            ),
                        )
                    )
            created = []
            for code_id in order:
                name, subject_area, scope_kind, scope_key = shapes[code_id]
                if scope_kind == GLOBAL_SCOPE_KIND:
                    # ADM-004p: a sheet that says Global means the tenant catalogue, because
                    # that is where the workbook read put the row in the first place - the
                    # export merges the catalogue into every project's sheet. Filed at the
                    # destination project it would be exactly the label-only record D-729
                    # describes as the before-state, invisible from every other project.
                    stored = self.code_api.service.read_global(scope.tenant_id, code_id)
                    reused = stored is not None and _repeats_a_stored_definition(
                        stored,
                        (name, subject_area, scope_kind, scope_key),
                        [(v.value_id, v.value, v.description or "") for v in values[code_id]],
                    )
                    self.code_api.create_global(
                        P6CodeDefinition(
                            scope=global_catalogue_scope(scope.tenant_id),
                            code_id=code_id,
                            name=name,
                            subject_area=subject_area,
                            scope_kind=scope_kind,
                            scope_key=scope_key,
                            values=tuple(values[code_id]),
                        ),
                        project_scope=scope,
                        auth_context=context,
                    )
                    # "created" is the list of records this apply wrote, and the workbook's own
                    # consistency claim (created_count == rows the tables gained) depends on it
                    # staying that way. Reusing a dictionary the tenant already publishes is the
                    # no-op the register's immutability rule is built for, so it is not a create
                    # - which is also what the operator needs to hear: the second project linked
                    # a global code, it did not invent one.
                    if not reused:
                        created.append(code_id)
                    continue
                self.code_api.create(
                    P6CodeDefinition(
                        scope=scope,
                        code_id=code_id,
                        name=name,
                        subject_area=subject_area,
                        scope_kind=scope_kind,
                        scope_key=scope_key,
                        values=tuple(values[code_id]),
                    ),
                    auth_context=context,
                )
                created.append(code_id)
            self._verify_code_definitions(scope, rows, context)
            return created

        if dataset == "code_assignments":
            if self.code_assignment_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in rows:
                assignment = P6CodeAssignment(
                    scope=scope,
                    code_id=row["code_id"],
                    value_id=row["value_id"],
                    owner_type=row["owner_type"],
                    owner_id=row["owner_id"],
                    metadata=row["metadata"],
                )
                self.code_assignment_api.create(assignment, auth_context=context)
                created.append(_code_assignment_key(row))
            self._verify_code_assignments(scope, rows, context)
            return created

        if dataset == "udf_definitions":
            if self.udf_definition_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["udf_id"]):
                data_type = P6FieldType(row["data_type"])
                allowed_values_text = row["allowed_values"] or "[]"
                try:
                    allowed_values = tuple(json.loads(allowed_values_text))
                except (TypeError, ValueError):
                    allowed_values = ()
                definition = P6UserDefinedFieldDefinition(
                    scope=scope,
                    registry_version=UDF_REGISTRY_VERSION,
                    udf_id=row["udf_id"],
                    subject_area=row["subject_area"],
                    display_name=row["display_name"],
                    data_type=data_type,
                    writable=row["writable"] == "true",
                    nullable=row["nullable"] == "true",
                    unit=row["unit"] or None,
                    allowed_values=allowed_values,
                )
                self.udf_definition_service.save_definition(definition)
                created.append(row["udf_id"])
            self._verify_udf_definitions(scope, rows)
            return created

        if dataset == "udf_values":
            if self.udf_value_service is None or self.udf_definition_service is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in rows:
                definition = self.udf_definition_service.read_definition(
                    scope, UDF_REGISTRY_VERSION, row["udf_id"]
                )
                if definition is None:
                    raise ExchangeError("EXCHANGE_UDF_DEFINITION_NOT_FOUND")
                value = _decode_udf_value(definition.data_type, row["value_type"], row["value"])
                field_value = P6UserDefinedFieldValue(
                    scope=scope,
                    udf_id=row["udf_id"],
                    object_type=row["object_type"],
                    object_id=row["object_id"],
                    value=value,
                )
                self.udf_value_service.save_value(field_value)
                created.append(f"{row['udf_id']}|{row['object_type']}|{row['object_id']}")
            self._verify_udf_values(scope, rows)
            return created

        if dataset == "baselines":
            if self.baseline_api is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["baseline_id"]):
                baseline = P6Baseline(
                    scope=scope,
                    baseline_id=row["baseline_id"],
                    name=row["name"],
                    baseline_type=row["baseline_type"],
                    source_revision=int(row["source_revision"]),
                    created_at=row["created_at"],
                    notes=row["notes"] or None,
                )
                self.baseline_api.create(baseline, auth_context=context)
                created.append(row["baseline_id"])
            return created

        if dataset == "baseline_activity_values":
            if self.baseline_activity_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            # Group values by baseline_id so save_many can batch them.
            by_baseline: dict[str, list[P6BaselineActivity]] = {}
            created = []
            for row in rows:
                value = P6BaselineActivity(
                    scope=scope,
                    baseline_id=row["baseline_id"],
                    activity_id=row["activity_id"],
                    planned_start=date.fromisoformat(row["planned_start"]),
                    planned_finish=date.fromisoformat(row["planned_finish"]),
                    budgeted_cost=_parse_decimal(row["budgeted_cost"]),
                    currency=row["currency"],
                    wbs_id=row["wbs_id"] or None,
                    earned_value_technique=row["earned_value_technique"],
                )
                by_baseline.setdefault(row["baseline_id"], []).append(value)
                created.append(f"{row['baseline_id']}|{row['activity_id']}")
            for baseline_id, values in by_baseline.items():
                self.baseline_activity_repository.save_many(values)
            return created

        if dataset == "roles":
            if self.role_repository is None:
                raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
            created = []
            for row in sorted(rows, key=lambda item: item["role_id"]):
                role = P6Role(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    project_revision=scope.project_revision,
                    role_id=row["role_id"],
                    name=row["name"],
                    description=row["description"] or None,
                    parent_role_id=row["parent_role_id"] or None,
                    calculate_costs_from_units=row["calculate_costs_from_units"] == "true",
                )
                self.role_repository.save(role)
                created.append(row["role_id"])
            return created

        if dataset == "risks":
            if occurred_at is None or idempotency_key is None:
                raise ExchangeError("EXCHANGE_IDEMPOTENCY_KEY_REQUIRED")
            created = []
            for row in sorted(rows, key=lambda item: item["risk_id"]):
                risk = Risk(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    risk_id=row["risk_id"],
                    title=row["title"],
                    description=row["description"],
                    category=row["category"],
                    status=row["status"],
                    probability=int(row["probability"]),
                    impact=int(row["impact"]),
                    response_strategy=row["response_strategy"],
                    owner=row["owner"],
                    date_identified=row["date_identified"],
                    response_owner=row["response_owner"] or None,
                    response_due_date=row["response_due_date"] or None,
                    responsible_manager=row["responsible_manager"] or None,
                    closure_note=row["closure_note"] or None,
                )
                self.risk_store.create_risk(
                    risk,
                    idempotency_key=f"{idempotency_key}:{row['risk_id']}",
                    actor_id=context.user_id,
                    occurred_at=occurred_at,
                )
                created.append(row["risk_id"])
            return created

        if self.expense_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        created = []
        for row in sorted(rows, key=lambda item: item["expense_id"]):
            expense = P6Expense(
                scope=scope,
                expense_id=row["expense_id"],
                name=row["name"],
                category=row["category"],
                activity_id=row["activity_id"],
                wbs_id=row["wbs_id"],
                expense_date=row["expense_date"],
                planned_cost=_parse_decimal(row["planned_cost"]),
                actual_cost=_parse_decimal(row["actual_cost"]),
                remaining_cost=_parse_decimal(row["remaining_cost"]),
                currency=row["currency"],
                note=row["note"],
            )
            self.expense_service.save(expense)
            created.append(row["expense_id"])
        return created

    @staticmethod
    def _wbs_apply_order(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        by_id = {row["wbs_id"]: row for row in rows}

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            parent = row["parent_wbs_id"]
            seen: set[str] = set()
            while parent in by_id and parent not in seen:
                seen.add(parent)
                value += 1
                parent = by_id[parent]["parent_wbs_id"]
            return value

        return sorted(rows, key=lambda row: (depth(row), row["wbs_id"]))

    @staticmethod
    def _calendar_apply_order(
        rows: Sequence[Mapping[str, Any]]
    ) -> list[Mapping[str, Any]]:
        """Order calendars bases-first so an inheritance reference resolves."""
        by_identity = {
            (row["calendar_id"], row["calendar_version"]): row for row in rows
        }

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            cursor = (row["base_calendar_id"], row["base_calendar_version"])
            seen: set[tuple[str, str]] = set()
            while cursor in by_identity and cursor not in seen:
                seen.add(cursor)
                value += 1
                parent = by_identity[cursor]
                cursor = (parent["base_calendar_id"], parent["base_calendar_version"])
            return value

        return sorted(
            rows,
            key=lambda row: (
                depth(row),
                row["calendar_id"],
                row["calendar_version"],
            ),
        )

    def _verify_relationships(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
    ) -> None:
        """Re-read the stored network so a silent write defect cannot pass."""
        assert self.relationship_api is not None
        stored = {
            dto["relationship"]["relationship_id"]: dto["relationship"]
            for dto in self.relationship_api.list(scope, auth_context=context)
        }
        for row in rows:
            item = stored.get(row["relationship_id"])
            if item is None:
                raise ExchangeError("EXCHANGE_RELATIONSHIP_NOT_PERSISTED")
            if (
                item["predecessor_id"],
                item["successor_id"],
                item["relationship_type"],
                item["lag_value"],
                item["lag_unit"],
            ) != (
                row["predecessor_id"],
                row["successor_id"],
                row["relationship_type"],
                row["lag_value"],
                row["lag_unit"],
            ):
                raise ExchangeError("EXCHANGE_RELATIONSHIP_VERIFICATION_FAILED")

    def _verify_constraints(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
    ) -> None:
        """Re-read the stored constraints so a silent write defect cannot pass."""
        assert self.constraint_api is not None
        stored = {
            dto["constraint"]["constraint_id"]: dto["constraint"]
            for dto in self.constraint_api.list(scope, auth_context=context)
        }
        for row in rows:
            item = stored.get(row["constraint_id"])
            if item is None:
                raise ExchangeError("EXCHANGE_CONSTRAINT_NOT_PERSISTED")
            if (
                item["activity_id"],
                item["constraint_type"],
                item["constraint_date"],
            ) != (
                row["activity_id"],
                row["constraint_type"],
                row["constraint_date"],
            ):
                raise ExchangeError("EXCHANGE_CONSTRAINT_VERIFICATION_FAILED")

    def _verify_code_definitions(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
    ) -> None:
        """Re-read each dictionary, its fields and its value order, after writing.

        Value order is part of what the sheet claims to carry, so it is compared as
        a sequence and not as a set.
        """
        assert self.code_api is not None
        stored = {
            dto["code"]["code_id"]: dto["code"]
            for dto in self.code_api.list(scope, auth_context=context)
        }
        expected: dict[str, list[tuple[str, str, str | None]]] = {}
        for row in rows:
            slot = expected.setdefault(row["code_id"], [])
            if row["value_id"]:
                slot.append(
                    (
                        row["value_id"],
                        row["value"],
                        row["description"] or None,
                    )
                )
        for row in rows:
            item = stored.get(row["code_id"])
            if item is None:
                raise ExchangeError("EXCHANGE_CODE_NOT_PERSISTED")
            if (
                item["name"],
                item["subject_area"],
                item["scope_kind"],
                item["scope_key"],
            ) != (
                row["name"],
                row["subject_area"],
                row["scope_kind"],
                row["scope_key"],
            ):
                raise ExchangeError("EXCHANGE_CODE_VERIFICATION_FAILED")
        for code_id, wanted in expected.items():
            item = stored[code_id]
            got = [
                (value["value_id"], value["value"], value["description"])
                for value in item["values"]
            ]
            if got != wanted:
                raise ExchangeError("EXCHANGE_CODE_VALUE_ORDER_FAILED")

    def _verify_code_assignments(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        context: AuthorizationContext,
    ) -> None:
        """Re-read the assignment register so a silent write defect cannot pass."""
        assert self.code_assignment_api is not None
        stored = {
            _code_assignment_key(dto["assignment"]): dto["assignment"]
            for dto in self.code_assignment_api.list(scope, auth_context=context)
        }
        for row in rows:
            item = stored.get(_code_assignment_key(row))
            if item is None:
                raise ExchangeError("EXCHANGE_CODE_ASSIGNMENT_NOT_PERSISTED")
            if (item["metadata"] or "") != (row["metadata"] or ""):
                raise ExchangeError("EXCHANGE_CODE_ASSIGNMENT_VERIFICATION_FAILED")

    def _verify_udf_definitions(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
    ) -> None:
        """Re-read each UDF definition after writing so a silent defect cannot pass."""
        assert self.udf_definition_service is not None
        for row in rows:
            stored = self.udf_definition_service.read_definition(
                scope, UDF_REGISTRY_VERSION, row["udf_id"]
            )
            if stored is None:
                raise ExchangeError("EXCHANGE_UDF_DEFINITION_NOT_PERSISTED")
            if (
                stored.subject_area != row["subject_area"]
                or stored.display_name != row["display_name"]
                or stored.data_type.value != row["data_type"]
                or (stored.writable != (row["writable"] == "true"))
                or (stored.nullable != (row["nullable"] == "true"))
                or (stored.unit or "") != (row["unit"] or "")
            ):
                raise ExchangeError("EXCHANGE_UDF_DEFINITION_VERIFICATION_FAILED")

    def _verify_udf_values(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
    ) -> None:
        """Re-read each UDF value after writing so a silent defect cannot pass."""
        assert self.udf_value_service is not None
        assert self.udf_definition_service is not None
        for row in rows:
            definition = self.udf_definition_service.read_definition(
                scope, UDF_REGISTRY_VERSION, row["udf_id"]
            )
            if definition is None:
                raise ExchangeError("EXCHANGE_UDF_DEFINITION_NOT_PERSISTED")
            stored = self.udf_value_service.read_value(
                scope, row["udf_id"], row["object_type"], row["object_id"]
            )
            if stored is None:
                raise ExchangeError("EXCHANGE_UDF_VALUE_NOT_PERSISTED")
            value_type, value_text = _encode_udf_value(definition.data_type, stored.value)
            if value_type != row["value_type"] or value_text != row["value"]:
                raise ExchangeError("EXCHANGE_UDF_VALUE_VERIFICATION_FAILED")

    def imports(
        self,
        *,
        scope: BackendScope,
        context: AuthorizationContext,
        limit: int = 50,
    ) -> tuple[dict[str, Any], ...]:
        self._check(scope, context, Permission.PROJECT_READ)
        return tuple(
            run.as_dict()
            for run in self.store.list_runs(
                scope.tenant_id, scope.project_id, limit=limit
            )
        )

    def _validate_import(
        self,
        scope: BackendScope,
        dataset: str,
        content: str,
        import_format: str = "csv",
        root_policy: str = "reject",
        pending: Mapping[str, Iterable[str]] | None = None,
        pending_rows: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Validate one register.

        ``pending`` is the set of identities a whole-workbook run has already
        accepted in the sheets ahead of this one. A standalone upload has none,
        so a reference to an id the file has not created yet stays an error; a
        workbook sheet may point at a row its own calendar, WBS, resource or
        activity sheet is about to write.

        ``pending_rows`` carries those sheets' parsed rows, for a check that
        needs a referenced record's attributes rather than only its identity.
        """
        spec = EXCHANGE_DATASETS.get(dataset)
        if spec is None:
            raise ExchangeError("EXCHANGE_DATASET_UNKNOWN")
        if not spec["importable"]:
            raise ExchangeError("EXCHANGE_DATASET_READ_ONLY")
        if root_policy not in WBS_ROOT_POLICIES:
            raise ExchangeError("EXCHANGE_WBS_ROOT_POLICY_UNKNOWN")
        if root_policy != "reject" and dataset != "wbs":
            raise ExchangeError("EXCHANGE_WBS_ROOT_POLICY_NOT_APPLICABLE")
        resolved = _format(import_format)
        if not isinstance(content, str) or not content.strip():
            empty = self._invalid(dataset, spec["columns"], 0, [], [
                {"row": 1, "field": "content", "code": "EXCHANGE_CONTENT_EMPTY"}
            ])
            empty["format"] = resolved
            return empty
        if len(content) > MAX_IMPORT_CHARS:
            raise ExchangeError("EXCHANGE_CONTENT_TOO_LARGE")

        columns = spec["columns"]
        if resolved == "csv":
            reader = csv.DictReader(io.StringIO(content))
            fieldnames = list(reader.fieldnames or [])
            source_rows: list[tuple[int, Mapping[str, Any]]] = list(
                enumerate(reader, start=2)
            )
        else:
            fieldnames, decoded = _decode_xlsx(content)
            source_rows = list(enumerate(decoded, start=2))

        errors: list[dict[str, Any]] = []
        for column in columns:
            if column not in fieldnames:
                errors.append(_row_error(1, column, "EXCHANGE_COLUMN_MISSING"))
        for column in fieldnames:
            if column not in columns:
                errors.append(_row_error(1, column, "EXCHANGE_COLUMN_UNKNOWN"))

        clean_rows: list[tuple[int, Mapping[str, Any]]] = []
        for offset, raw in source_rows:
            if None in raw:
                errors.append(_row_error(offset, "row", "EXCHANGE_ROW_ARITY"))
                continue
            if not any((value or "").strip() for value in raw.values()):
                continue
            clean_rows.append((offset, raw))

        if dataset == "resources":
            parsed, row_errors, root_plan = self._validate_resource_dataset(
                scope, clean_rows, pending=pending
            )
        else:
            parsed, row_errors, root_plan = self._validate_register_dataset(
                scope,
                dataset,
                clean_rows,
                root_policy=root_policy,
                pending=pending,
                pending_rows=pending_rows,
            )
        errors.extend(row_errors)

        row_count = len(clean_rows)
        result = {
            "dataset": dataset,
            "format": resolved,
            "columns": list(columns),
            "row_count": row_count,
            "accepted": max(0, row_count - len({e["row"] for e in errors if e["row"] > 1})),
            "rejected": len({e["row"] for e in errors if e["row"] > 1}),
            "valid": not errors,
            "errors": errors,
            "rows": [
                {key: value for key, value in row.items() if key != "_row"}
                for row in parsed[:PREVIEW_ROWS]
            ],
            "parsed_rows": parsed,
        }
        if root_plan is not None:
            result["root_plan"] = root_plan
            result["wbs_root"] = {"policy": root_policy, **root_plan}
        return result

    def _validate_resource_dataset(
        self,
        scope: BackendScope,
        rows: Sequence[tuple[int, Mapping[str, Any]]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], None]:
        errors: list[dict[str, Any]] = []
        parsed: list[dict[str, Any]] = []
        known_calendars = {
            item.calendar_id for item in self.resource_api.calendar_repository.list(scope)
        } | _pending_ids(pending, "calendars")
        for offset, raw in rows:
            row, row_errors = self._validate_resource_row(
                scope, offset, raw, known_calendars=known_calendars
            )
            errors.extend(row_errors)
            if not row_errors:
                parsed.append(row)

        existing = {
            item.resource_id: item
            for item in self.resource_repository.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        }
        incoming = {row["resource_id"]: row for row in parsed}
        for row in parsed:
            resource_id = row["resource_id"]
            if resource_id in existing:
                errors.append(
                    _row_error(row["_row"], "resource_id", "RESOURCE_ALREADY_EXISTS")
                )
            parent = row["parent_resource_id"]
            if parent is not None and parent not in existing and parent not in incoming:
                errors.append(
                    _row_error(row["_row"], "parent_resource_id", "RESOURCE_PARENT_NOT_FOUND")
                )
        duplicate_seen: set[str] = set()
        for row in parsed:
            if row["resource_id"] in duplicate_seen:
                errors.append(
                    _row_error(row["_row"], "resource_id", "RESOURCE_ID_DUPLICATE_IN_FILE")
                )
            duplicate_seen.add(row["resource_id"])
        cycles = self._cycles(existing, incoming)
        for resource_id in cycles:
            row = incoming.get(resource_id)
            if row is not None:
                errors.append(
                    _row_error(row["_row"], "parent_resource_id", "RESOURCE_HIERARCHY_CYCLE")
                )
        return parsed, errors, None

    def _validate_register_dataset(
        self,
        scope: BackendScope,
        dataset: str,
        rows: Sequence[tuple[int, Mapping[str, Any]]],
        *,
        root_policy: str = "reject",
        pending: Mapping[str, Iterable[str]] | None = None,
        pending_rows: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
        errors: list[dict[str, Any]] = []
        parsed: list[dict[str, Any]] = []
        validator = {
            "activities": self._validate_activity_row,
            "wbs": self._validate_wbs_row,
            "assignments": self._validate_assignment_row,
            "costs": self._validate_cost_row,
            "calendars": self._validate_calendar_row,
            "relationships": self._validate_relationship_row,
            "constraints": self._validate_constraint_row,
            "code_definitions": self._validate_code_definition_row,
            "code_assignments": self._validate_code_assignment_row,
            "udf_definitions": self._validate_udf_definition_row,
            "udf_values": self._validate_udf_value_row,
            "baselines": self._validate_baseline_row,
            "baseline_activity_values": self._validate_baseline_activity_value_row,
            "roles": self._validate_role_row,
            "risks": self._validate_risk_row,
        }[dataset]
        for offset, raw in rows:
            row, row_errors = validator(offset, raw)
            errors.extend(row_errors)
            if not row_errors:
                parsed.append(row)

        root_plan: dict[str, Any] | None = None
        if dataset == "activities":
            self._check_activities(scope, parsed, errors, pending=pending)
        elif dataset == "wbs":
            root_plan = self._check_wbs(
                scope, parsed, errors, root_policy=root_policy
            )
        elif dataset == "assignments":
            self._check_assignments(scope, parsed, errors, pending=pending)
        elif dataset == "calendars":
            self._check_calendars(scope, parsed, errors)
        elif dataset == "relationships":
            self._check_relationships(scope, parsed, errors, pending=pending)
        elif dataset == "constraints":
            self._check_constraints(
                scope, parsed, errors, pending=pending, pending_rows=pending_rows
            )
        elif dataset == "code_definitions":
            self._check_code_definitions(scope, parsed, errors)
        elif dataset == "code_assignments":
            self._check_code_assignments(
                scope, parsed, errors, pending=pending, pending_rows=pending_rows
            )
        elif dataset == "udf_definitions":
            self._check_udf_definitions(scope, parsed, errors)
        elif dataset == "udf_values":
            self._check_udf_values(
                scope, parsed, errors, pending=pending, pending_rows=pending_rows
            )
        elif dataset == "baselines":
            self._check_baselines(scope, parsed, errors)
        elif dataset == "baseline_activity_values":
            self._check_baseline_activity_values(
                scope, parsed, errors, pending=pending
            )
        elif dataset == "roles":
            self._check_roles(scope, parsed, errors)
        elif dataset == "risks":
            self._check_risks(scope, parsed, errors)
        else:
            self._check_costs(scope, parsed, errors, pending=pending)
        return parsed, errors, root_plan

    def _check_activities(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        existing = {item.activity_id for item in self.activity_repository.list(scope)}
        wbs_ids = {
            item.wbs_id
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        } | _pending_ids(pending, "wbs")
        seen: set[str] = set()
        for row in rows:
            activity_id = row["activity_id"]
            if activity_id in existing:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ACTIVITY_ALREADY_EXISTS")
                )
            if activity_id in seen:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ACTIVITY_ID_DUPLICATE_IN_FILE")
                )
            seen.add(activity_id)
            wbs_id = row["wbs_id"]
            if wbs_id is not None and wbs_id not in wbs_ids:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "ACTIVITY_WBS_NOT_FOUND")
                )

    @staticmethod
    def _wbs_effective_parent(
        row: Mapping[str, Any], plan: Mapping[str, Any] | None
    ) -> str | None:
        """Where this row really hangs once the file root has been resolved."""

        if plan is None:
            return row["parent_wbs_id"]
        if row["wbs_id"] == plan["source_root_id"] and row["parent_wbs_id"] is None:
            # A project-parent node has no sibling-code rule, whatever the action.
            return None
        parent = row["parent_wbs_id"]
        if plan["action"] == "map" and parent == plan["source_root_id"]:
            return str(plan["target_root_id"])
        return parent

    def _check_wbs(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        root_policy: str,
    ) -> dict[str, Any] | None:
        existing = {
            item.wbs_id: item
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        }
        incoming = {row["wbs_id"]: row for row in rows}
        roots = [row for row in rows if row["parent_wbs_id"] is None]
        # ``uq_wbs_master_project_root`` allows exactly one project-parent node
        # per project, so the file's root has to be resolved against the target
        # root before any row is written: a conflict belongs in the preview,
        # not in a rolled-back apply.
        target_root = next(
            (
                item.wbs_id
                for item in existing.values()
                if item.parent_kind is WBSParentKind.PROJECT
            ),
            None,
        )
        plan: dict[str, Any] | None = None
        if roots:
            for extra in roots[1:]:
                errors.append(
                    _row_error(extra["_row"], "parent_wbs_id", "WBS_MULTIPLE_SOURCE_ROOTS")
                )
            root_row = roots[0]
            root_id = str(root_row["wbs_id"])
            if len(roots) == 1:
                if target_root is None:
                    plan = {
                        "action": "create",
                        "source_root_id": root_id,
                        "target_root_id": root_id,
                        "notes": [
                            "the target project has no WBS root, so the file root "
                            "becomes the project-parent node"
                        ],
                    }
                elif root_id == target_root:
                    plan = {
                        "action": "reuse",
                        "source_root_id": root_id,
                        "target_root_id": root_id,
                        "notes": [
                            "the file root and the target project root are the same "
                            "node; only its children are written"
                        ],
                    }
                elif root_policy == "map":
                    plan = {
                        "action": "map",
                        "source_root_id": root_id,
                        "target_root_id": target_root,
                        "notes": [
                            "the file root row is not written; its children attach to "
                            "the target project root " + str(target_root),
                            "the target root keeps its own code, name and sequence: no "
                            "existing WBS node is overwritten",
                        ],
                    }
                else:
                    errors.append(
                        _row_error(root_row["_row"], "parent_wbs_id", "WBS_ROOT_CONFLICT")
                    )
        seen: set[str] = set()
        for row in rows:
            wbs_id = str(row["wbs_id"])
            claims_root = (
                plan is not None
                and wbs_id == plan["source_root_id"]
                and row["parent_wbs_id"] is None
            )
            if wbs_id in seen:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "WBS_ID_DUPLICATE_IN_FILE")
                )
            seen.add(wbs_id)
            if claims_root and wbs_id in existing and plan is not None:
                if plan["action"] != "reuse":
                    # The identity the file calls its root already belongs to an
                    # ordinary node: absorbing it would re-parent live data.
                    errors.append(
                        _row_error(row["_row"], "wbs_id", "WBS_ROOT_IDENTITY_COLLISION")
                    )
            elif not claims_root and wbs_id == target_root:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "WBS_ROOT_IDENTITY_COLLISION")
                )
            elif wbs_id in existing:
                errors.append(_row_error(row["_row"], "wbs_id", "WBS_ALREADY_EXISTS"))
            parent = row["parent_wbs_id"]
            if parent is not None and parent not in existing and parent not in incoming:
                errors.append(
                    _row_error(row["_row"], "parent_wbs_id", "WBS_PARENT_NOT_FOUND")
                )
        parents: dict[str, str | None] = {wbs_id: None for wbs_id in existing}
        for row in rows:
            parents[str(row["wbs_id"])] = self._wbs_effective_parent(row, plan)
        for wbs_id in incoming:
            seen_path: set[str] = set()
            cursor: str | None = wbs_id
            while cursor is not None:
                if cursor in seen_path:
                    errors.append(
                        _row_error(
                            incoming[wbs_id]["_row"], "parent_wbs_id",
                            "WBS_HIERARCHY_CYCLE",
                        )
                    )
                    break
                seen_path.add(cursor)
                cursor = parents.get(cursor)
        sibling_codes: dict[str, set[str]] = {}
        for item in existing.values():
            if item.parent_kind is WBSParentKind.WBS and item.parent_wbs_id is not None:
                sibling_codes.setdefault(item.parent_wbs_id, set()).add(item.code)
        for row in rows:
            parent = self._wbs_effective_parent(row, plan)
            if parent is None:
                continue
            code = str(row["code"])
            taken = sibling_codes.setdefault(parent, set())
            if code in taken:
                errors.append(
                    _row_error(row["_row"], "code", "WBS_SIBLING_CODE_CONFLICT")
                )
            else:
                taken.add(code)
        return plan

    def _check_assignments(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        if self.assignment_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            item.assignment_id for item in self.assignment_service.list(scope)
        }
        activity_ids = {
            item.activity_id for item in self.activity_repository.list(scope)
        } | _pending_ids(pending, "activities")
        resource_ids = {
            item.resource_id
            for item in self.resource_repository.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        } | _pending_ids(pending, "resources")
        seen: set[str] = set()
        for row in rows:
            assignment_id = row["assignment_id"]
            if assignment_id in existing:
                errors.append(
                    _row_error(row["_row"], "assignment_id", "ASSIGNMENT_ALREADY_EXISTS")
                )
            if assignment_id in seen:
                errors.append(
                    _row_error(
                        row["_row"], "assignment_id", "ASSIGNMENT_ID_DUPLICATE_IN_FILE"
                    )
                )
            seen.add(assignment_id)
            if row["activity_id"] not in activity_ids:
                errors.append(
                    _row_error(row["_row"], "activity_id", "ASSIGNMENT_ACTIVITY_NOT_FOUND")
                )
            if row["resource_id"] not in resource_ids:
                errors.append(
                    _row_error(row["_row"], "resource_id", "ASSIGNMENT_RESOURCE_NOT_FOUND")
                )

    def _check_costs(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        if self.expense_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {item.expense_id for item in self.expense_service.list(scope)}
        activity_ids = {
            item.activity_id for item in self.activity_repository.list(scope)
        } | _pending_ids(pending, "activities")
        wbs_ids = {
            item.wbs_id
            for item in (
                self.wbs_repository.list(scope)
                if self.wbs_repository is not None
                else ()
            )
        } | _pending_ids(pending, "wbs")
        seen: set[str] = set()
        for row in rows:
            expense_id = row["expense_id"]
            if expense_id in existing:
                errors.append(
                    _row_error(row["_row"], "expense_id", "EXPENSE_ALREADY_EXISTS")
                )
            if expense_id in seen:
                errors.append(
                    _row_error(row["_row"], "expense_id", "EXPENSE_ID_DUPLICATE_IN_FILE")
                )
            seen.add(expense_id)
            activity_id = row["activity_id"]
            if activity_id is not None and activity_id not in activity_ids:
                errors.append(
                    _row_error(row["_row"], "activity_id", "EXPENSE_ACTIVITY_NOT_FOUND")
                )
            wbs_id = row["wbs_id"]
            if wbs_id is not None and wbs_id not in wbs_ids:
                errors.append(
                    _row_error(row["_row"], "wbs_id", "EXPENSE_WBS_NOT_FOUND")
                )

    def _check_calendars(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.calendar_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            (item.calendar_id, item.calendar_version)
            for item in self.calendar_api.calendar_repository.list(scope)
        }
        incoming: dict[tuple[str, str], Mapping[str, Any]] = {}
        for row in rows:
            identity = (row["calendar_id"], row["calendar_version"])
            if identity in existing:
                errors.append(
                    _row_error(row["_row"], "calendar_id", "CALENDAR_ALREADY_EXISTS")
                )
            if identity in incoming:
                errors.append(
                    _row_error(
                        row["_row"], "calendar_id", "CALENDAR_ID_DUPLICATE_IN_FILE"
                    )
                )
            incoming[identity] = row
            base_id = row["base_calendar_id"]
            base_version = row["base_calendar_version"]
            if base_id is not None and (base_id, base_version) == identity:
                errors.append(
                    _row_error(
                        row["_row"], "base_calendar_id", "CALENDAR_CANNOT_INHERIT_ITSELF"
                    )
                )
            elif base_id is not None and (base_id, base_version) not in existing:
                if (base_id, base_version) not in incoming:
                    errors.append(
                        _row_error(
                            row["_row"], "base_calendar_id", "CALENDAR_BASE_NOT_FOUND"
                        )
                    )
        bases = {
            identity: (row["base_calendar_id"], row["base_calendar_version"])
            for identity, row in incoming.items()
        }
        for identity, row in incoming.items():
            if bases.get(identity) == identity:
                # Already reported as self-inheritance; one defect, one error.
                continue
            seen = {identity}
            cursor = bases.get(identity)
            while cursor is not None and cursor in bases:
                if cursor in seen:
                    errors.append(
                        _row_error(row["_row"], "base_calendar_id", "CALENDAR_BASE_CYCLE")
                    )
                    break
                seen.add(cursor)
                cursor = bases.get(cursor)

    def _check_relationships(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        if self.relationship_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = list(self.relationship_api.repository.list(scope))
        existing_ids = {item.relationship_id for item in existing}
        activity_ids = {
            item.activity_id for item in self.activity_repository.list(scope)
        } | _pending_ids(pending, "activities")
        links = {
            (item.predecessor_id, item.successor_id, item.relationship_type.value)
            for item in existing
        }
        adjacency: dict[str, set[str]] = {}
        for item in existing:
            adjacency.setdefault(item.predecessor_id, set()).add(item.successor_id)
        seen: set[str] = set()
        for row in rows:
            relationship_id = row["relationship_id"]
            if relationship_id in existing_ids:
                errors.append(
                    _row_error(
                        row["_row"], "relationship_id", "RELATIONSHIP_ALREADY_EXISTS"
                    )
                )
            if relationship_id in seen:
                errors.append(
                    _row_error(
                        row["_row"],
                        "relationship_id",
                        "RELATIONSHIP_ID_DUPLICATE_IN_FILE",
                    )
                )
            seen.add(relationship_id)
            for field in ("predecessor_id", "successor_id"):
                if row[field] not in activity_ids:
                    errors.append(
                        _row_error(row["_row"], field, "RELATIONSHIP_ACTIVITY_NOT_FOUND")
                    )
            link = (
                row["predecessor_id"],
                row["successor_id"],
                row["relationship_type"],
            )
            if link in links:
                errors.append(
                    _row_error(row["_row"], "relationship_type", "DUPLICATE_RELATIONSHIP")
                )
            links.add(link)
            adjacency.setdefault(row["predecessor_id"], set()).add(row["successor_id"])
        for row in rows:
            if _reaches(adjacency, row["successor_id"], row["predecessor_id"]):
                errors.append(
                    _row_error(row["_row"], "predecessor_id", "RELATIONSHIP_CYCLE")
                )

    def _check_constraints(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
        pending_rows: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        """Refuse, per row, what the write boundary would refuse on apply.

        A constraint's target may be a row the same file's activity sheet is
        about to write, so the sheet's parsed rows are read for the activity
        *type* as well as its identity: pinning a level-of-effort or summary
        row is a combination the scheduler cannot honour.
        """
        if self.constraint_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = list(self.constraint_api.repository.list(scope))
        existing_ids = {item.constraint_id for item in existing}
        pairs = {
            (item.activity_id, item.constraint_type.value) for item in existing
        }
        targets = {
            item.activity_id: _enum(item.activity_type)
            for item in self.activity_repository.list(scope)
        }
        activity_sheet = (pending_rows or {}).get("activities") or {}
        for row in activity_sheet.get("parsed_rows", ()):
            targets.setdefault(row["activity_id"], row["activity_type"])
        seen: set[str] = set()
        for row in rows:
            constraint_id = row["constraint_id"]
            if constraint_id in existing_ids:
                errors.append(
                    _row_error(row["_row"], "constraint_id", "CONSTRAINT_ALREADY_EXISTS")
                )
            if constraint_id in seen:
                errors.append(
                    _row_error(
                        row["_row"],
                        "constraint_id",
                        "CONSTRAINT_ID_DUPLICATE_IN_FILE",
                    )
                )
            seen.add(constraint_id)
            activity_id = row["activity_id"]
            if activity_id not in targets:
                errors.append(
                    _row_error(row["_row"], "activity_id", "CONSTRAINT_ACTIVITY_NOT_FOUND")
                )
            elif targets[activity_id] in CONSTRAINT_UNSUPPORTED_ACTIVITY_TYPES:
                errors.append(
                    _row_error(
                        row["_row"],
                        "activity_id",
                        f"CONSTRAINT_ACTIVITY_TYPE_UNSUPPORTED:{targets[activity_id]}",
                    )
                )
            pair = (activity_id, row["constraint_type"])
            if pair in pairs:
                errors.append(
                    _row_error(row["_row"], "constraint_type", "DUPLICATE_CONSTRAINT_TYPE")
                )
            pairs.add(pair)

    def _validate_calendar_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        calendar_id = _raw_text(raw, "calendar_id")
        calendar_version = _raw_text(raw, "calendar_version")
        if not calendar_id or len(calendar_id) > 64:
            errors.append(_row_error(line, "calendar_id", "INVALID_CALENDAR_ID"))
        if not calendar_version or len(calendar_version) > 64:
            errors.append(
                _row_error(line, "calendar_version", "INVALID_CALENDAR_VERSION")
            )
        kind = _raw_text(raw, "kind")
        if kind not in CALENDAR_KINDS:
            errors.append(_row_error(line, "kind", "INVALID_CALENDAR_KIND"))
        calendar_type = _raw_text(raw, "calendar_type") or "project"
        if calendar_type not in CALENDAR_TYPES:
            errors.append(_row_error(line, "calendar_type", "INVALID_CALENDAR_TYPE"))
        base_id = _raw_text(raw, "base_calendar_id") or None
        base_version = _raw_text(raw, "base_calendar_version") or None
        if (base_id is None) != (base_version is None):
            errors.append(
                _row_error(
                    line, "base_calendar_id", "INCOMPLETE_BASE_CALENDAR_REFERENCE"
                )
            )
        present_text = _raw_text(raw, "definition_present").lower()
        if present_text and present_text not in {"true", "1", "yes", "false", "0", "no"}:
            errors.append(
                _row_error(
                    line, "definition_present", "INVALID_DEFINITION_PRESENT_FLAG"
                )
            )
        definition_present = present_text in {"true", "1", "yes"}

        definition: dict[str, Any] | None = None
        if definition_present:
            system = _raw_text(raw, "system") or "gregorian"
            if system not in CALENDAR_SYSTEMS:
                errors.append(_row_error(line, "system", "INVALID_CALENDAR_SYSTEM"))
            weekdays = _json_field(raw, "working_weekdays", line, errors)
            if (
                not isinstance(weekdays, list)
                or not weekdays
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or not 0 <= value <= 6
                    for value in weekdays
                )
            ):
                errors.append(
                    _row_error(line, "working_weekdays", "INVALID_WORKING_WEEKDAYS")
                )
                weekdays = []
            holidays = _json_field(raw, "holidays", line, errors) or []
            if not isinstance(holidays, list) or any(
                not isinstance(value, str) for value in holidays
            ):
                errors.append(_row_error(line, "holidays", "INVALID_HOLIDAYS"))
                holidays = []
            intervals = _json_field(raw, "daily_intervals", line, errors) or {}
            if not isinstance(intervals, dict):
                errors.append(
                    _row_error(line, "daily_intervals", "INVALID_DAILY_INTERVALS")
                )
                intervals = {}
            if kind == "working-day" and intervals:
                errors.append(
                    _row_error(
                        line,
                        "daily_intervals",
                        "CALENDAR_DAILY_INTERVALS_UNSUPPORTED_FOR_KIND",
                    )
                )
            if kind == "working-time" and not intervals:
                errors.append(
                    _row_error(
                        line, "daily_intervals", "CALENDAR_DEFINITION_INTERVALS_REQUIRED"
                    )
                )
            factors: dict[str, str] = {}
            for field in (
                "hours_per_day",
                "hours_per_week",
                "hours_per_month",
                "hours_per_year",
            ):
                value = _decimal_field_value(raw, field, line, errors)
                if value is None:
                    errors.append(
                        _row_error(line, field, "CALENDAR_PERIOD_FACTOR_REQUIRED")
                    )
                    value = "0"
                factors[field] = value
            definition = {
                "system": system,
                "working_weekdays": sorted(set(weekdays)),
                "holidays": holidays,
                "time_period_factors": factors,
            }
            if kind == "working-time" and intervals:
                definition["daily_intervals"] = intervals

        raw_exceptions = _json_field(raw, "exceptions", line, errors) or []
        exceptions: list[dict[str, Any]] = []
        if not isinstance(raw_exceptions, list):
            errors.append(_row_error(line, "exceptions", "INVALID_EXCEPTIONS"))
            raw_exceptions = []
        for item in raw_exceptions:
            parsed_item, item_errors = _validate_calendar_exception(line, item)
            errors.extend(item_errors)
            if parsed_item is not None:
                exceptions.append(parsed_item)

        raw_rules = _json_field(raw, "work_hours", line, errors) or []
        work_hours: list[dict[str, Any]] = []
        if not isinstance(raw_rules, list):
            errors.append(_row_error(line, "work_hours", "INVALID_WORK_HOURS"))
            raw_rules = []
        for item in raw_rules:
            parsed_item, item_errors = _validate_work_hour_rule(line, item)
            errors.extend(item_errors)
            if parsed_item is not None:
                work_hours.append(parsed_item)

        return (
            {
                "_row": line,
                "calendar_id": calendar_id,
                "calendar_version": calendar_version,
                "name": _raw_text(raw, "name"),
                "kind": kind,
                "calendar_type": calendar_type,
                "base_calendar_id": base_id,
                "base_calendar_version": base_version,
                "definition": definition,
                "exceptions": exceptions,
                "work_hours": work_hours,
            },
            errors,
        )

    def _validate_relationship_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        relationship_id = _raw_text(raw, "relationship_id")
        if not relationship_id or len(relationship_id) > 64:
            errors.append(_row_error(line, "relationship_id", "INVALID_RELATIONSHIP_ID"))
        predecessor_id = _raw_text(raw, "predecessor_id")
        successor_id = _raw_text(raw, "successor_id")
        if not predecessor_id or not successor_id:
            errors.append(
                _row_error(line, "predecessor_id", "INVALID_RELATIONSHIP_ENDPOINT")
            )
        elif predecessor_id == successor_id:
            errors.append(_row_error(line, "successor_id", "SELF_RELATIONSHIP"))
        relationship_type = (
            _raw_text(raw, "relationship_type") or RelationshipType.FS.value
        )
        if relationship_type not in {item.value for item in RelationshipType}:
            errors.append(
                _row_error(line, "relationship_type", "INVALID_RELATIONSHIP_TYPE")
            )
        lag_unit = _raw_text(raw, "lag_unit") or DurationUnit.WORKING_DAY.value
        try:
            DurationUnit(lag_unit)
        except ValueError:
            errors.append(_row_error(line, "lag_unit", "INVALID_LAG_UNIT"))
        lag_value = _decimal_field_value(raw, "lag_value", line, errors)
        return (
            {
                "_row": line,
                "relationship_id": relationship_id,
                "predecessor_id": predecessor_id,
                "successor_id": successor_id,
                "relationship_type": relationship_type,
                "lag_value": lag_value if lag_value is not None else "0",
                "lag_unit": lag_unit,
            },
            errors,
        )

    def _validate_constraint_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        constraint_id = _raw_text(raw, "constraint_id")
        if not constraint_id or len(constraint_id) > 64:
            errors.append(_row_error(line, "constraint_id", "INVALID_CONSTRAINT_ID"))
        activity_id = _raw_text(raw, "activity_id")
        if not activity_id or len(activity_id) > 64:
            errors.append(_row_error(line, "activity_id", "INVALID_ACTIVITY_ID"))
        # Unlike a relationship, whose type P6 defaults to finish-to-start, a
        # constraint row without a type has no meaning to infer.
        constraint_type = _raw_text(raw, "constraint_type")
        if constraint_type not in {item.value for item in ConstraintType}:
            errors.append(
                _row_error(line, "constraint_type", "INVALID_CONSTRAINT_TYPE")
            )
        # The canonical record cannot store a constraint without the date it
        # pins to, so an empty cell is refused here rather than guessed at.
        constraint_date = _date_text(raw, "constraint_date", line, errors)
        if constraint_date is None and not _raw_text(raw, "constraint_date"):
            errors.append(_row_error(line, "constraint_date", "CONSTRAINT_DATE_REQUIRED"))
        return (
            {
                "_row": line,
                "constraint_id": constraint_id,
                "activity_id": activity_id,
                "constraint_type": constraint_type,
                "constraint_date": constraint_date or "",
            },
            errors,
        )

    def _validate_code_definition_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        code_id = _raw_text(raw, "code_id")
        if not code_id:
            errors.append(_row_error(line, "code_id", "INVALID_CODE_ID"))
        name = _raw_text(raw, "name")
        if not name:
            errors.append(_row_error(line, "name", "INVALID_NAME"))
        subject_area = _raw_text(raw, "subject_area")
        if not subject_area:
            errors.append(_row_error(line, "subject_area", "INVALID_SUBJECT_AREA"))
        scope_kind = _raw_text(raw, "scope_kind")
        if scope_kind not in CODE_SCOPE_KINDS:
            errors.append(_row_error(line, "scope_kind", "INVALID_SCOPE_KIND"))
        scope_key = _raw_text(raw, "scope_key")
        if not scope_key:
            errors.append(_row_error(line, "scope_key", "INVALID_SCOPE_KEY"))
        # A row with no value_id is the dictionary on its own, which the register
        # can store; a row with a value but no value_id cannot be stored.
        value_id = _raw_text(raw, "value_id")
        value = _raw_text(raw, "value")
        description = _raw_text(raw, "description")
        if not value_id:
            if value or description:
                errors.append(
                    _row_error(line, "value_id", "CODE_VALUE_ID_REQUIRED")
                )
        elif not value:
            errors.append(_row_error(line, "value", "INVALID_VALUE"))
        return (
            {
                "_row": line,
                "code_id": code_id,
                "value_id": value_id,
                "name": name,
                "subject_area": subject_area,
                "scope_kind": scope_kind,
                "scope_key": scope_key,
                "value": value,
                "description": description,
            },
            errors,
        )

    def _validate_code_assignment_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        row: dict[str, Any] = {"_row": line}
        for field, code in (
            ("code_id", "INVALID_CODE_ID"),
            ("value_id", "INVALID_VALUE_ID"),
            ("owner_type", "INVALID_OWNER_TYPE"),
            ("owner_id", "INVALID_OWNER_ID"),
        ):
            value = _raw_text(raw, field)
            if not value:
                errors.append(_row_error(line, field, code))
            row[field] = value
        # Metadata is the one column the register stores as NULL, so an empty cell
        # is a value here and not a missing one.
        row["metadata"] = _raw_text(raw, "metadata") or None
        return row, errors

    def _check_code_definitions(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        """Refuse, per row, what the immutable register refuses on apply.

        The register stores a definition with its whole ordered value list and
        refuses any later change to it, so a file that gives one ``code_id`` two
        different names, or repeats a value inside one dictionary, cannot be
        applied without discarding something. Both are refused here instead.
        """
        if self.code_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        # definitions(), not service.list(): after ADM-004p a Global dictionary belongs to the
        # tenant, so it is present in this project's read without being owned by the project,
        # and the sheet an export produces contains it. What the create-only contract then
        # means is decided per code below, against the stored record.
        stored = {item.code_id: item for item in self.code_api.definitions(scope)}
        shapes: dict[str, tuple[str, str, str, str]] = {}
        values: dict[str, dict[str, str]] = {}
        ids: dict[str, set[str]] = {}
        blank_rows: dict[str, int] = {}
        valued: set[str] = set()
        # The sheet is pre-folded because the question "does this file reproduce the record the
        # register already stores?" needs a dictionary's whole value list, and the loop below
        # sees one row at a time.
        folded: dict[str, list[tuple[str, str, str]]] = {}
        for row in rows:
            if row["value_id"]:
                folded.setdefault(row["code_id"], []).append(
                    (row["value_id"], row["value"], row["description"] or "")
                )
        for row in rows:
            code_id = row["code_id"]
            shape = (
                row["name"],
                row["subject_area"],
                row["scope_kind"],
                row["scope_key"],
            )
            if code_id in shapes and shapes[code_id] != shape:
                errors.append(
                    _row_error(
                        row["_row"], "code_id", "CODE_DEFINITION_CONFLICT_IN_FILE"
                    )
                )
            shapes.setdefault(code_id, shape)
            if code_id in stored and not _repeats_a_stored_definition(
                stored[code_id], shape, folded.get(code_id, [])
            ):
                errors.append(
                    _row_error(row["_row"], "code_id", "CODE_ALREADY_EXISTS")
                )
            value_id = row["value_id"]
            if not value_id:
                # A value-less row is a dictionary on its own. If the same code
                # also has value rows, one of them is being ignored, so the file
                # is refused rather than quietly resolved in favour of the values.
                blank_rows.setdefault(code_id, row["_row"])
                continue
            valued.add(code_id)
            seen_ids = ids.setdefault(code_id, set())
            seen_values = values.setdefault(code_id, {})
            if value_id in seen_ids or row["value"] in seen_values:
                errors.append(
                    _row_error(row["_row"], "value_id", "DUPLICATE_CODE_VALUE")
                )
            seen_ids.add(value_id)
            seen_values.setdefault(row["value"], value_id)
        for code_id, line in sorted(blank_rows.items()):
            if code_id in valued:
                errors.append(
                    _row_error(line, "value_id", "CODE_DEFINITION_MIXED_ROWS")
                )

    def _check_code_assignments(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
        pending_rows: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        """Resolve every assignment against stored codes and the file's own sheets.

        An assignment names a value inside a dictionary, so identity alone is not
        enough: the value has to belong to the code the row points at. A code or an
        activity the same file is about to create counts as present.
        """
        if self.code_api is None or self.code_assignment_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        stored_values = {
            item.code_id: {value.value_id for value in item.values}
            # A value of a Global dictionary is assignable from any project, so the
            # catalogue has to be part of the set this compares against.
            for item in self.code_api.definitions(scope)
        }
        sheet = (pending_rows or {}).get("code_definitions") or {}
        for row in sheet.get("parsed_rows", ()):
            if row["value_id"]:
                stored_values.setdefault(row["code_id"], set()).add(row["value_id"])
        owners: dict[str, set[str]] = {
            "ACTIVITY": {item.activity_id for item in self.activity_repository.list(scope)}
        }
        activity_sheet = (pending_rows or {}).get("activities") or {}
        for row in activity_sheet.get("parsed_rows", ()):
            owners["ACTIVITY"].add(row["activity_id"])
        stored_pairs = {
            (
                item.code_id,
                item.value_id,
                item.owner_type,
                item.owner_id,
            )
            for item in self.code_assignment_api.service.list(scope)
        }
        seen: set[tuple[str, str, str, str]] = set()
        for row in rows:
            key = (row["code_id"], row["value_id"], row["owner_type"], row["owner_id"])
            if key in stored_pairs:
                errors.append(
                    _row_error(row["_row"], "code_id", "CODE_ASSIGNMENT_ALREADY_EXISTS")
                )
            if key in seen:
                errors.append(
                    _row_error(row["_row"], "code_id", "CODE_ASSIGNMENT_DUPLICATE_IN_FILE")
                )
            seen.add(key)
            if row["code_id"] not in stored_values:
                errors.append(
                    _row_error(row["_row"], "code_id", "CODE_ASSIGNMENT_CODE_NOT_FOUND")
                )
            elif row["value_id"] not in stored_values[row["code_id"]]:
                errors.append(
                    _row_error(
                        row["_row"], "value_id", "CODE_ASSIGNMENT_VALUE_NOT_FOUND"
                    )
                )
            owner_kind = row["owner_type"].strip().upper()
            if owner_kind in owners and row["owner_id"] not in owners[owner_kind]:
                errors.append(
                    _row_error(row["_row"], "owner_id", "CODE_ASSIGNMENT_OWNER_NOT_FOUND")
                )

    def _validate_udf_definition_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        udf_id = _raw_text(raw, "udf_id")
        if not udf_id:
            errors.append(_row_error(line, "udf_id", "INVALID_UDF_ID"))
        subject_area = _raw_text(raw, "subject_area")
        if not subject_area:
            errors.append(_row_error(line, "subject_area", "INVALID_SUBJECT_AREA"))
        display_name = _raw_text(raw, "display_name")
        if not display_name:
            errors.append(_row_error(line, "display_name", "INVALID_DISPLAY_NAME"))
        data_type = _raw_text(raw, "data_type")
        if data_type not in UDF_SUPPORTED_DATA_TYPES:
            errors.append(_row_error(line, "data_type", "INVALID_DATA_TYPE"))
        writable = _raw_text(raw, "writable") or "true"
        if writable not in ("true", "false"):
            errors.append(_row_error(line, "writable", "INVALID_WRITABLE"))
        nullable = _raw_text(raw, "nullable") or "true"
        if nullable not in ("true", "false"):
            errors.append(_row_error(line, "nullable", "INVALID_NULLABLE"))
        unit = _raw_text(raw, "unit")
        allowed_values = _raw_text(raw, "allowed_values") or "[]"
        return (
            {
                "_row": line,
                "udf_id": udf_id,
                "subject_area": subject_area,
                "display_name": display_name,
                "data_type": data_type,
                "writable": writable,
                "nullable": nullable,
                "unit": unit,
                "allowed_values": allowed_values,
            },
            errors,
        )

    def _validate_udf_value_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        row: dict[str, Any] = {"_row": line}
        for field, code in (
            ("udf_id", "INVALID_UDF_ID"),
            ("object_type", "INVALID_OBJECT_TYPE"),
            ("object_id", "INVALID_OBJECT_ID"),
            ("value_type", "INVALID_VALUE_TYPE"),
        ):
            value = _raw_text(raw, field)
            if not value:
                errors.append(_row_error(line, field, code))
            row[field] = value
        row["value"] = _raw_text(raw, "value")
        return row, errors

    def _check_udf_definitions(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        """Refuse, per row, what the immutable register refuses on apply.

        The register stores a definition as immutable per revision, so a file
        that defines the same udf_id twice or tries to redefine an existing one
        is refused here instead of failing at apply time.
        """
        if self.udf_definition_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            d.udf_id
            for d in self.udf_definition_service.list_definitions(
                scope, UDF_REGISTRY_VERSION, None
            )
        }
        seen: set[str] = set()
        for row in rows:
            udf_id = row["udf_id"]
            if udf_id in existing:
                errors.append(
                    _row_error(row["_row"], "udf_id", "UDF_ALREADY_EXISTS")
                )
            if udf_id in seen:
                errors.append(
                    _row_error(row["_row"], "udf_id", "UDF_ID_DUPLICATE_IN_FILE")
                )
            seen.add(udf_id)

    def _check_udf_values(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
        pending_rows: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        """Resolve every UDF value against stored definitions and the file's sheets.

        A value references a definition by udf_id and an activity by object_id.
        Both must exist (or be about to be created by the same file).
        """
        if self.udf_definition_service is None or self.udf_value_service is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        stored_definitions = {
            d.udf_id: d
            for d in self.udf_definition_service.list_definitions(
                scope, UDF_REGISTRY_VERSION, None
            )
        }
        sheet = (pending_rows or {}).get("udf_definitions") or {}
        for row in sheet.get("parsed_rows", ()):
            if row["udf_id"] not in stored_definitions:
                try:
                    allowed_values = tuple(json.loads(row["allowed_values"] or "[]"))
                except (TypeError, ValueError):
                    allowed_values = ()
                stored_definitions[row["udf_id"]] = P6UserDefinedFieldDefinition(
                    scope=scope,
                    registry_version=UDF_REGISTRY_VERSION,
                    udf_id=row["udf_id"],
                    subject_area=row["subject_area"],
                    display_name=row["display_name"],
                    data_type=P6FieldType(row["data_type"]),
                    writable=row["writable"] == "true",
                    nullable=row["nullable"] == "true",
                    unit=row["unit"] or None,
                    allowed_values=allowed_values,
                )
        activities = {item.activity_id for item in self.activity_repository.list(scope)}
        activity_sheet = (pending_rows or {}).get("activities") or {}
        for row in activity_sheet.get("parsed_rows", ()):
            activities.add(row["activity_id"])
        seen: set[tuple[str, str, str]] = set()
        for row in rows:
            key = (row["udf_id"], row["object_type"], row["object_id"])
            if key in seen:
                errors.append(
                    _row_error(row["_row"], "udf_id", "UDF_VALUE_DUPLICATE_IN_FILE")
                )
            seen.add(key)
            if row["udf_id"] not in stored_definitions:
                errors.append(
                    _row_error(row["_row"], "udf_id", "UDF_DEFINITION_NOT_FOUND")
                )
            owner_kind = row["object_type"].strip().lower()
            if owner_kind == "activity" and row["object_id"] not in activities:
                errors.append(
                    _row_error(row["_row"], "object_id", "UDF_VALUE_OWNER_NOT_FOUND")
                )

    def _validate_baseline_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        baseline_id = _raw_text(raw, "baseline_id")
        if not baseline_id:
            errors.append(_row_error(line, "baseline_id", "INVALID_BASELINE_ID"))
        name = _raw_text(raw, "name")
        if not name:
            errors.append(_row_error(line, "name", "INVALID_BASELINE_NAME"))
        baseline_type = _raw_text(raw, "baseline_type")
        if baseline_type not in {"PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"}:
            errors.append(_row_error(line, "baseline_type", "INVALID_BASELINE_TYPE"))
        source_revision = _raw_text(raw, "source_revision")
        if not source_revision:
            errors.append(_row_error(line, "source_revision", "INVALID_SOURCE_REVISION"))
        created_at = _raw_text(raw, "created_at")
        if not created_at:
            errors.append(_row_error(line, "created_at", "INVALID_CREATED_AT"))
        return (
            {
                "_row": line,
                "baseline_id": baseline_id,
                "name": name,
                "baseline_type": baseline_type,
                "source_revision": source_revision,
                "created_at": created_at,
                "notes": _raw_text(raw, "notes"),
            },
            errors,
        )

    def _validate_baseline_activity_value_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        row: dict[str, Any] = {"_row": line}
        for field, code in (
            ("baseline_id", "INVALID_BASELINE_ID"),
            ("activity_id", "INVALID_ACTIVITY_ID"),
            ("planned_start", "INVALID_PLANNED_START"),
            ("planned_finish", "INVALID_PLANNED_FINISH"),
            ("budgeted_cost", "INVALID_BUDGETED_COST"),
            ("currency", "INVALID_CURRENCY"),
            ("earned_value_technique", "INVALID_EARNED_VALUE_TECHNIQUE"),
        ):
            value = _raw_text(raw, field)
            if not value:
                errors.append(_row_error(line, field, code))
            row[field] = value
        row["wbs_id"] = _raw_text(raw, "wbs_id")
        return row, errors

    def _validate_role_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        role_id = _raw_text(raw, "role_id")
        if not role_id:
            errors.append(_row_error(line, "role_id", "INVALID_ROLE_ID"))
        name = _raw_text(raw, "name")
        if not name:
            errors.append(_row_error(line, "name", "INVALID_ROLE_NAME"))
        calculate_costs = _raw_text(raw, "calculate_costs_from_units") or "true"
        if calculate_costs not in ("true", "false"):
            errors.append(_row_error(line, "calculate_costs_from_units", "INVALID_COST_FLAG"))
        return (
            {
                "_row": line,
                "role_id": role_id,
                "name": name,
                "description": _raw_text(raw, "description"),
                "parent_role_id": _raw_text(raw, "parent_role_id"),
                "calculate_costs_from_units": calculate_costs,
            },
            errors,
        )

    def _check_baselines(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.baseline_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        # Use the repository directly to avoid needing an AuthorizationContext.
        if hasattr(self.baseline_api, 'service') and hasattr(self.baseline_api.service, 'list'):
            existing = {
                b.baseline_id
                for b in self.baseline_api.service.list(scope)
            }
        else:
            existing = set()
        seen: set[str] = set()
        for row in rows:
            baseline_id = row["baseline_id"]
            if baseline_id in existing:
                errors.append(
                    _row_error(row["_row"], "baseline_id", "BASELINE_ALREADY_EXISTS")
                )
            if baseline_id in seen:
                errors.append(
                    _row_error(row["_row"], "baseline_id", "BASELINE_ID_DUPLICATE_IN_FILE")
                )
            seen.add(baseline_id)

    def _check_baseline_activity_values(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
        *,
        pending: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        if self.baseline_api is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        # Use the repository directly to avoid needing an AuthorizationContext.
        if hasattr(self.baseline_api, 'service') and hasattr(self.baseline_api.service, 'list'):
            baselines = {
                b.baseline_id
                for b in self.baseline_api.service.list(scope)
            } | _pending_ids(pending, "baselines")
        else:
            baselines = set(_pending_ids(pending, "baselines"))
        activities = {
            item.activity_id for item in self.activity_repository.list(scope)
        } | _pending_ids(pending, "activities")
        seen: set[tuple[str, str]] = set()
        for row in rows:
            key = (row["baseline_id"], row["activity_id"])
            if key in seen:
                errors.append(
                    _row_error(row["_row"], "activity_id", "BASELINE_ACTIVITY_DUPLICATE_IN_FILE")
                )
            seen.add(key)
            if row["baseline_id"] not in baselines:
                errors.append(
                    _row_error(row["_row"], "baseline_id", "BASELINE_NOT_FOUND")
                )
            if row["activity_id"] not in activities:
                errors.append(
                    _row_error(row["_row"], "activity_id", "BASELINE_ACTIVITY_NOT_FOUND")
                )

    def _check_roles(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        if self.role_repository is None:
            raise ExchangeError("EXCHANGE_DATASET_UNAVAILABLE")
        existing = {
            item.role_id
            for item in self.role_repository.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        }
        seen: set[str] = set()
        incoming = {row["role_id"]: row for row in rows}
        for row in rows:
            role_id = row["role_id"]
            if role_id in existing:
                errors.append(
                    _row_error(row["_row"], "role_id", "ROLE_ALREADY_EXISTS")
                )
            if role_id in seen:
                errors.append(
                    _row_error(row["_row"], "role_id", "ROLE_ID_DUPLICATE_IN_FILE")
                )
            seen.add(role_id)
            parent = row["parent_role_id"]
            if parent and parent not in existing and parent not in incoming:
                errors.append(
                    _row_error(row["_row"], "parent_role_id", "ROLE_PARENT_NOT_FOUND")
                )

    def _validate_risk_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Validate one risk row against the same rules the risk model enforces.

        ``score`` and ``exposure`` are derived facts: the file may state them, but
        they must agree with ``probability`` and ``impact`` rather than being
        trusted, so one truth survives the round trip.
        """
        errors: list[dict[str, Any]] = []
        risk_id = _raw_text(raw, "risk_id")
        if not risk_id or len(risk_id) > 64:
            errors.append(_row_error(line, "risk_id", "INVALID_RISK_ID"))
        title = _raw_text(raw, "title")
        if not title:
            errors.append(_row_error(line, "title", "INVALID_RISK_TITLE"))
        owner = _raw_text(raw, "owner")
        if not owner:
            errors.append(_row_error(line, "owner", "INVALID_RISK_OWNER"))
        category = _raw_text(raw, "category")
        if category not in RISK_CATEGORIES:
            errors.append(_row_error(line, "category", "INVALID_RISK_CATEGORY"))
        status = _raw_text(raw, "status")
        if status not in RISK_STATUSES:
            errors.append(_row_error(line, "status", "INVALID_RISK_STATUS"))
        strategy = _raw_text(raw, "response_strategy")
        if strategy not in RISK_STRATEGIES:
            errors.append(_row_error(line, "response_strategy", "INVALID_RISK_STRATEGY"))

        def rating(field: str) -> int | None:
            text = _raw_text(raw, field)
            value: object = text
            if text and text.lstrip("-").isdigit():
                value = int(text)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
                errors.append(_row_error(line, field, f"INVALID_RISK_{field.upper()}"))
                return None
            return int(value)

        probability = rating("probability")
        impact = rating("impact")
        score_text = _raw_text(raw, "score")
        exposure = _raw_text(raw, "exposure")
        if probability is not None and impact is not None:
            expected_score = probability * impact
            if score_text and score_text.lstrip("-").isdigit() and int(score_text) != expected_score:
                errors.append(_row_error(line, "score", "INVALID_RISK_SCORE"))
            expected_exposure = risk_exposure_level(probability, impact)
            if exposure and exposure != expected_exposure:
                errors.append(_row_error(line, "exposure", "INVALID_RISK_EXPOSURE"))

        def risk_date(field: str, code: str) -> str:
            # A date cell reaches the validator as a datetime; the model keeps the
            # date the file stated, so only the date part survives.
            text = _raw_text(raw, field)
            if not text:
                return ""
            try:
                return date.fromisoformat(text[:10]).isoformat()
            except ValueError:
                errors.append(_row_error(line, field, code))
                return text

        date_identified = risk_date("date_identified", "INVALID_RISK_DATE_IDENTIFIED")
        if not date_identified:
            errors.append(_row_error(line, "date_identified", "INVALID_RISK_DATE_IDENTIFIED"))
        identified_ok = bool(date_identified) and _is_iso_date(date_identified)
        response_due_date = risk_date("response_due_date", "INVALID_RISK_RESPONSE_DUE_DATE")
        if response_due_date and identified_ok and response_due_date < date_identified:
            errors.append(_row_error(line, "response_due_date", "RISK_DATE_ORDER_INVALID"))
        closure_note = _raw_text(raw, "closure_note")
        if status == "closed" and not closure_note:
            errors.append(_row_error(line, "closure_note", "RISK_CLOSURE_NOTE_REQUIRED"))
        response_owner = _raw_text(raw, "response_owner")
        responsible_manager = _raw_text(raw, "responsible_manager")
        return (
            {
                "_row": line,
                "risk_id": risk_id,
                "title": title,
                "description": _raw_text(raw, "description"),
                "category": category,
                "status": status,
                "probability": probability if probability is not None else 0,
                "impact": impact if impact is not None else 0,
                "owner": owner,
                "response_strategy": strategy,
                "date_identified": date_identified,
                "response_owner": response_owner,
                "response_due_date": response_due_date,
                "responsible_manager": responsible_manager,
                "closure_note": closure_note,
            },
            errors,
        )

    def _check_risks(
        self,
        scope: BackendScope,
        rows: Sequence[Mapping[str, Any]],
        errors: list[dict[str, Any]],
    ) -> None:
        existing = {
            item.risk.risk_id
            for item in self.risk_store.list_risks(scope.tenant_id, scope.project_id)
        }
        seen: set[str] = set()
        for row in rows:
            risk_id = row["risk_id"]
            if risk_id in existing:
                errors.append(_row_error(row["_row"], "risk_id", "RISK_ALREADY_EXISTS"))
            if risk_id in seen:
                errors.append(_row_error(row["_row"], "risk_id", "RISK_ID_DUPLICATE_IN_FILE"))
            seen.add(risk_id)

    def _validate_activity_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        activity_id = _raw_text(raw, "activity_id")
        if not activity_id or len(activity_id) > 64:
            errors.append(_row_error(line, "activity_id", "INVALID_ACTIVITY_ID"))
        activity_type = _raw_text(raw, "activity_type") or ActivityType.TASK_DEPENDENT.value
        try:
            ActivityType(activity_type)
        except ValueError:
            errors.append(_row_error(line, "activity_type", "INVALID_ACTIVITY_TYPE"))
        status = _raw_text(raw, "status") or ActivityStatus.NOT_STARTED.value
        try:
            ActivityStatus(status)
        except ValueError:
            errors.append(_row_error(line, "status", "INVALID_ACTIVITY_STATUS"))
        duration_unit = _raw_text(raw, "duration_unit") or DurationUnit.WORKING_DAY.value
        try:
            DurationUnit(duration_unit)
        except ValueError:
            errors.append(_row_error(line, "duration_unit", "INVALID_DURATION_UNIT"))
        duration = _decimal_field_value(raw, "duration_value", line, errors)
        if duration is not None and Decimal(duration) < 0:
            errors.append(_row_error(line, "duration_value", "INVALID_DURATION_VALUE"))
        percent = _decimal_field_value(raw, "percent_complete", line, errors)
        if percent is not None and not (Decimal("0") <= Decimal(percent) <= Decimal("100")):
            errors.append(_row_error(line, "percent_complete", "INVALID_PERCENT_COMPLETE"))
        wbs_id = _raw_text(raw, "wbs_id") or None
        if wbs_id is None:
            errors.append(_row_error(line, "wbs_id", "ACTIVITY_WBS_REQUIRED"))
        actual_start = _date_text(raw, "actual_start", line, errors)
        expected_finish = _date_text(raw, "expected_finish", line, errors)
        row = {
            "_row": line,
            "activity_id": activity_id,
            "name": _raw_text(raw, "name"),
            "activity_type": activity_type,
            "status": status,
            "actual_start": actual_start,
            "expected_finish": expected_finish,
            "duration_value": duration if duration is not None else "",
            "duration_unit": duration_unit,
            "percent_complete": percent,
            "wbs_id": wbs_id,
        }
        if duration is None:
            row["duration_value"] = ""
        return row, errors

    def _validate_wbs_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        wbs_id = _raw_text(raw, "wbs_id")
        if not wbs_id or len(wbs_id) > 64:
            errors.append(_row_error(line, "wbs_id", "INVALID_WBS_ID"))
        code = _raw_text(raw, "code")
        if not code or len(code) > 40:
            errors.append(_row_error(line, "code", "INVALID_WBS_CODE"))
        name = _raw_text(raw, "name")
        if not name:
            errors.append(_row_error(line, "name", "INVALID_WBS_NAME"))
        sequence_text = _raw_text(raw, "sequence_number") or "0"
        try:
            sequence = int(sequence_text)
            if sequence < 0 or str(sequence) != sequence_text.lstrip("+"):
                raise ValueError
            sequence_text = str(sequence)
        except ValueError:
            errors.append(
                _row_error(line, "sequence_number", "INVALID_WBS_SEQUENCE_NUMBER")
            )
            sequence_text = "0"
        return (
            {
                "_row": line,
                "wbs_id": wbs_id,
                "code": code,
                "name": name,
                "parent_wbs_id": _raw_text(raw, "parent_wbs_id") or None,
                "sequence_number": sequence_text,
            },
            errors,
        )

    def _validate_assignment_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        assignment_id = _raw_text(raw, "assignment_id")
        activity_id = _raw_text(raw, "activity_id")
        resource_id = _raw_text(raw, "resource_id")
        if not assignment_id or len(assignment_id) > 64:
            errors.append(_row_error(line, "assignment_id", "INVALID_ASSIGNMENT_ID"))
        if not activity_id:
            errors.append(_row_error(line, "activity_id", "INVALID_ACTIVITY_ID"))
        if not resource_id:
            errors.append(_row_error(line, "resource_id", "INVALID_RESOURCE_ID"))
        values = {
            field: _decimal_field_value(raw, field, line, errors)
            for field in (
                "units",
                "actual_units",
                "remaining_units",
                "planned_cost",
                "actual_cost",
                "remaining_cost",
            )
        }
        return (
            {
                "_row": line,
                "assignment_id": assignment_id,
                "activity_id": activity_id,
                "resource_id": resource_id,
                "role_id": _raw_text(raw, "role_id") or None,
                **values,
                "unit": _raw_text(raw, "unit") or None,
                "currency": _raw_text(raw, "currency") or None,
                "calendar_id": _raw_text(raw, "calendar_id") or None,
            },
            errors,
        )

    def _validate_cost_row(
        self, line: int, raw: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        expense_id = _raw_text(raw, "expense_id")
        name = _raw_text(raw, "name")
        category = _raw_text(raw, "category")
        if not expense_id or len(expense_id) > 64:
            errors.append(_row_error(line, "expense_id", "INVALID_EXPENSE_ID"))
        if not name:
            errors.append(_row_error(line, "name", "INVALID_EXPENSE_NAME"))
        if not category:
            errors.append(_row_error(line, "category", "INVALID_EXPENSE_CATEGORY"))
        expense_date = _date_text(raw, "expense_date", line, errors)
        values = {
            field: _decimal_field_value(raw, field, line, errors)
            for field in ("planned_cost", "actual_cost", "remaining_cost")
        }
        return (
            {
                "_row": line,
                "expense_id": expense_id,
                "name": name,
                "category": category,
                "activity_id": _raw_text(raw, "activity_id") or None,
                "wbs_id": _raw_text(raw, "wbs_id") or None,
                "expense_date": expense_date,
                **values,
                "currency": _raw_text(raw, "currency") or None,
                "note": _raw_text(raw, "note") or None,
            },
            errors,
        )

    def _validate_resource_row(
        self,
        scope: BackendScope,
        line: int,
        raw: Mapping[str, Any],
        *,
        known_calendars: set[str] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []

        def text(field: str) -> str | None:
            return _raw_text(raw, field) or None

        resource_id = text("resource_id")
        if resource_id is None or len(resource_id) > 64:
            errors.append(_row_error(line, "resource_id", "INVALID_RESOURCE_ID"))
        name = text("name")
        if name is None or len(name) > 120:
            errors.append(_row_error(line, "name", "INVALID_RESOURCE_NAME"))
        resource_type = text("resource_type") or "labor"
        if resource_type not in RESOURCE_TYPES:
            errors.append(_row_error(line, "resource_type", "INVALID_RESOURCE_TYPE"))
        parent = text("parent_resource_id")
        calendar_id = text("calendar_id")
        if calendar_id is not None:
            known = (
                {
                    item.calendar_id
                    for item in self.resource_api.calendar_repository.list(scope)
                }
                if known_calendars is None
                else known_calendars
            )
            if calendar_id not in known:
                errors.append(
                    _row_error(line, "calendar_id", "RESOURCE_CALENDAR_NOT_FOUND")
                )
        units = text("default_units_per_time")
        if units is not None and (not _DECIMAL.match(units) or float(units) < 0):
            errors.append(
                _row_error(line, "default_units_per_time", "INVALID_RESOURCE_DEFAULT_UNITS")
            )
        email = text("email")
        if email is not None and ("@" not in email or len(email) > 160):
            errors.append(_row_error(line, "email", "INVALID_RESOURCE_EMAIL"))
        active_text = text("is_active")
        if active_text is None or active_text.lower() in {"true", "1", "yes"}:
            is_active = True
        elif active_text.lower() in {"false", "0", "no"}:
            is_active = False
        else:
            is_active = True
            errors.append(_row_error(line, "is_active", "INVALID_RESOURCE_ACTIVE_FLAG"))
        row = {
            "_row": line,
            "resource_id": resource_id or "",
            "name": name or "",
            "resource_type": resource_type,
            "parent_resource_id": parent,
            "calendar_id": calendar_id,
            "default_units_per_time": units,
            "unit_of_measure": text("unit_of_measure"),
            "email": email,
            "is_active": is_active,
        }
        return row, errors

    @staticmethod
    def _apply_order(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        """Order accepted rows parents-first so a parent exists before its child."""
        by_id = {row["resource_id"]: row for row in rows}

        def depth(row: Mapping[str, Any]) -> int:
            value = 0
            parent = row["parent_resource_id"]
            seen: set[str] = set()
            while parent in by_id and parent not in seen:
                seen.add(parent)
                value += 1
                parent = by_id[parent]["parent_resource_id"]
            return value

        return sorted(rows, key=lambda row: (depth(row), row["resource_id"]))

    @staticmethod
    def _cycles(
        existing: Mapping[str, P6Resource], incoming: Mapping[str, Mapping[str, Any]]
    ) -> set[str]:
        parents: dict[str, str | None] = {
            resource_id: item.parent_resource_id
            for resource_id, item in existing.items()
        }
        for resource_id, row in incoming.items():
            parents[resource_id] = row["parent_resource_id"]
        cyclic: set[str] = set()
        for resource_id in incoming:
            seen: set[str] = set()
            cursor: str | None = resource_id
            while cursor is not None:
                if cursor in seen:
                    cyclic.add(resource_id)
                    break
                seen.add(cursor)
                cursor = parents.get(cursor)
        return cyclic

    def _invalid(
        self,
        dataset: str,
        columns: Sequence[str],
        row_count: int,
        rows: list[dict[str, Any]],
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "dataset": dataset,
            "columns": list(columns),
            "row_count": row_count,
            "accepted": 0,
            "rejected": 0,
            "valid": False,
            "errors": errors,
            "rows": rows,
            "parsed_rows": [],
        }

    def _record_run(
        self,
        *,
        scope: BackendScope,
        dataset: str,
        mode: str,
        content: str,
        import_format: str,
        actor_id: str,
        occurred_at: datetime,
        result: Mapping[str, Any],
        idempotency_key: str | None,
        commit: bool = True,
        root_policy: str = "reject",
    ) -> ExchangeImportRun:
        content_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        stored_result = {
            key: value
            for key, value in result.items()
            if key not in {"parsed_rows", "root_plan"}
        }
        stored_result["format"] = import_format
        run = ExchangeImportRun(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            run_id=self.store.next_run_id(scope.tenant_id, scope.project_id, dataset),
            dataset=dataset,
            mode=mode,
            row_count=int(result.get("row_count", 0)),
            accepted=int(result.get("accepted", 0)),
            rejected=int(result.get("rejected", 0)),
            content_sha256=content_sha,
            actor_id=actor_id,
            occurred_at=occurred_at.isoformat(),
            idempotency_key=idempotency_key,
            result=dict(stored_result),
        )
        self.store.save_run(run)
        if idempotency_key is not None and result.get("valid"):
            self.store.save_idempotency(
                ExchangeIdempotencyRecord(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    idempotency_key=idempotency_key,
                    request_sha256=self._request_sha(
                        dataset, content, import_format, root_policy
                    ),
                    run_id=run.run_id,
                    occurred_at=occurred_at.isoformat(),
                )
            )
        if commit:
            commit_store = getattr(self.store, "commit", None)
            if callable(commit_store):
                commit_store()
        return run

    @staticmethod
    def _request_sha(
        dataset: str,
        content: str,
        import_format: str = "csv",
        root_policy: str = "reject",
    ) -> str:
        # The root policy changes what the same bytes would write, so it belongs
        # in the request fingerprint: a replay must not answer for a different
        # decision about the project root.
        return hashlib.sha256(
            f"{dataset}\n{import_format}\n{root_policy}\n{content}".encode("utf-8")
        ).hexdigest()

    def _check(
        self,
        scope: BackendScope,
        context: AuthorizationContext,
        permission: Permission,
    ) -> None:
        scope.validate()
        context.validate()
        if (
            context.tenant_id != scope.tenant_id
            or context.project_id != scope.project_id
        ):
            raise ExchangeAuthorizationError("CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise ExchangeAuthorizationError("EXCHANGE_PERMISSION_DENIED")


__all__ = [
    "ACTIVITY_COLUMNS",
    "ASSIGNMENT_COLUMNS",
    "CALENDAR_COLUMNS",
    "CONSTRAINT_COLUMNS",
    "COST_COLUMNS",
    "EXCHANGE_DATASETS",
    "ExchangeAuthorizationError",
    "ExchangeError",
    "ExchangeService",
    "RELATIONSHIP_COLUMNS",
    "RESOURCE_COLUMNS",
    "RISK_COLUMNS",
    "WBS_COLUMNS",
    "WBS_ROOT_POLICIES",
]
