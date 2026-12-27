r"""Project Web Site Publisher (PUB-001) — Help v26 Ch.10, printed pp.1-5 of 5 (PDF 419-423).

Help describes a publisher that writes a project plan to a static HTML site:

* "you can publish project plans in HTML format using the Project Web Site Publisher"
  (G57535-02 Ch.10 "Publishing Project Web sites", printed "Page 1 of 5", `pages.txt:22733`);
* "You can use the default Web site template, or 'scheme,' to build your project Web site. You can
  customize the existing scheme or create your own, adding or changing graphics, fonts, and colors."
  (printed p.1 of 5, `pages.txt:22753-22755`);
* the Publish procedure walks General (Web Site Name, Web Site Description, Publish Directory, Edit
  Scheme), Topics (activity detail sections; "If you clear all checkboxes, then the General activity
  information option is automatically selected", printed p.3 of 5), Graphics and Reports, then
  Publish with the warning "If the folder you selected contains older Web site files or other files,
  a message warns you that those files will be deleted. Choose Yes to continue or No to cancel."
  (printed p.3 of 5, `pages.txt:22843-22845`);
* Save As replaces a scheme when the existing name is typed, or creates a separate scheme under a new
  name (printed p.4 of 5, `pages.txt:22906-22908`), and Delete removes the scheme selected in the
  Scheme field (printed p.5 of 5, `pages.txt:22958-22962`).

What this module builds in CUBI's deployment shape, and what it discloses as divergence:

* **Publish directory.** A browser cannot choose a folder on the operator's disk, and the deployment
  exposes no EPPM web tier. CUBI therefore owns a server-side publish directory per project: a short
  relative name validated here; the rendered site is stored with the publication and retrieved from
  the product's own route (``/files/index.html``). Re-publishing into an occupied directory answers
  ``WEBSITE_DIRECTORY_NOT_EMPTY`` until the operator confirms with ``overwrite: true`` — the "Choose
  Yes to continue or No to cancel" prompt of printed p.3.
* **Schemes.** The built-in ``Default`` scheme stands for Help's default Web site template; Save As
  with the same name replaces it, a new name creates another scheme, and Delete refuses only the
  built-in scheme so a publish always has a template to render with. ``Splash`` and ``Main`` settings
  are the scheme's splash text, accent/background colours and font family, and the Web Site Display
  Properties dialog edits the site element by element (procedure printed p.4 of 5, dialog printed p.186
  of 187, Splash tab printed p.167 of 187, Main Form tab printed p.97 of 187): every element this module
  paints takes a colour, a format colour, two location offsets, a font, a size and B/I, and a scheme
  that customizes nothing renders as it rendered before the feature existed. What stays unlike Help is
  the gesture rather than the model: its Location field sets "the location of a graphical element to add
  to the splash page", and this site has no element the operator adds, so the two offsets move the
  element the layout already places with ``position:relative`` instead of dragging a new one on.
* **Navigation.** The published site carries the WBS, Activities (with a page per activity whose
  sections follow the Topics selection), Resources, Roles, Work Products and Documents, Issues and —
  when the Graphics tab is ticked and layouts are assigned — one graphical report page per assigned
  layout, and — when the Reports tab is ticked and reports are assigned — one page per assigned report
  over the latest run the project stored, the navigation Help lists on printed pp.1-2 of 5 plus the
  Graphics step (:22839, printed p.3 of 5) and the Reports step (:22841, printed p.3 of 5).
  Activity-code navigation is not built in this unit; it is recorded as the row's remaining gap rather
  than painted as a dead control.
* **Permission.** The privilege box already in the project privilege catalogue —
  ``project.publish_project_website``, "Publish Project Web site" (G57530-01 p.71) — governs every
  write; reads need the ordinary project read.

All page text is HTML-escaped; no operator-supplied markup is rendered raw.
"""

from __future__ import annotations

import html
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from construction_pm.report_persistence import SUBJECT_LABELS

#: A published site is stored inside its own register row, so a report with a very large run prints its
#: leading rows and says how many it left out rather than silently truncating the operator's report.
MAX_REPORT_ROWS_PUBLISHED = 500

P6_PROJECT_WEBSITE_CONTRACT = "p6-project-website.v1"
WEBSITE_PRIVILEGE = "project.publish_project_website"

#: The activity-detail topics the Topics tab offers (Help printed p.2-3 of 5: the checkboxes
#: "determine what Activity Details are available on the project Web site"). Each key renders one
#: section of the activity page from fields the snapshot already carries.
WEBSITE_TOPICS: tuple[tuple[str, str], ...] = (
    ("general", "General Activity Information"),
    ("status", "Status"),
    ("dates", "Activity Dates"),
    ("codes", "Codes and WBS"),
    ("resources", "Resources"),
)
TOPIC_KEYS: tuple[str, ...] = tuple(key for key, _ in WEBSITE_TOPICS)
TOPIC_LABELS: dict[str, str] = dict(WEBSITE_TOPICS)

WEBSITE_SCHEME_FONTS: tuple[str, ...] = ("sans", "serif", "monospace")
DEFAULT_SCHEME_ID = "default"
DEFAULT_SCHEME_NAME = "Default"
DEFAULT_SCHEME_SPLASH = "Project Web Site"
DEFAULT_ACCENT = "#1f5f8b"
DEFAULT_BACKGROUND = "#ffffff"
DEFAULT_FONT = "sans"

#: The two tabs Help gives the dialog, whose two bullets are the sections the element inventory below is
#: filed under, are "The Web Site Display Properties dialog box contains two tabs" (printed p.186 of 187,
#: ``pages.txt:37557-37559``).
WEBSITE_SCHEME_TABS: tuple[tuple[str, str], ...] = (("splash", "Splash"), ("main", "Main Form"))

#: Every element the dialog's Item field can name, with its tab and its label. Help prints the fields and
#: the interaction ("Item: Select the item you want to customize, or click the item in the sample area",
#: printed p.167 of 187 ``pages.txt:36582``; the same eight lines for the Main Form at printed p.97 of 187
#: ``pages.txt:33041-33049``) and never the inventory, so an element is listed here only when this module's
#: own renderer paints it: the splash block carries the first three, the page body the last four. An element
#: nobody can see in the published page would be a dead control.
WEBSITE_SCHEME_ELEMENTS: tuple[tuple[str, str, str], ...] = (
    ("site-name", "splash", "Web Site Name"),
    ("splash-text", "splash", "Splash Text"),
    ("description", "splash", "Web Site Description"),
    ("navigation", "main", "Navigation"),
    ("page-heading", "main", "Page Heading"),
    ("table-heading", "main", "Table Heading"),
    ("body-text", "main", "Body Text"),
)

#: The node each element's customization is written onto, in the order the rules appear in the page. The two
#: selectors for ``navigation`` are why the element exists at all: the pane links carry their own colour in
#: the base stylesheet, so an element that styled only the ``nav`` would paint nothing an operator could see
#: change. Two of these are conditional in the page rather than in the rule: the description paragraph is
#: only painted for a site that has a description (``:967``) and the table cells only on the pages that hold
#: a table, so such a customization is inert on a page with nothing to customize rather than an error.
ELEMENT_SELECTORS: dict[str, tuple[str, ...]] = {
    "site-name": ("header.splash h1",),
    "splash-text": ("header.splash p.splash-text",),
    "description": ("header.splash p.description",),
    "navigation": ("nav.panes", "nav.panes a"),
    "page-heading": ("main h2",),
    "table-heading": ("main th",),
    "body-text": ("main td",),
}

ELEMENT_TABS: dict[str, str] = {name: tab for name, tab, _ in WEBSITE_SCHEME_ELEMENTS}
ELEMENT_LABELS: dict[str, str] = {name: label for name, _, label in WEBSITE_SCHEME_ELEMENTS}

#: The dialog's fields in Help's printed order: Item, Color, Location, Font, Size, Color, B, I
#: (``pages.txt:36582-36589``). ``color`` is Help's first Color ("Specify a color for the selected item"),
#: ``format_color`` its second ("Format the selected item").
ELEMENT_FIELDS: tuple[str, ...] = (
    "color",
    "format_color",
    "x",
    "y",
    "font",
    "size",
    "bold",
    "italic",
)

MIN_ELEMENT_SIZE = 6
MAX_ELEMENT_SIZE = 96
MIN_ELEMENT_OFFSET = -200
MAX_ELEMENT_X = 1200
MAX_ELEMENT_Y = 800

MAX_WEBSITE_NAME = 120
MAX_WEBSITE_DESCRIPTION = 500
MAX_SCHEME_NAME = 60
MAX_SPLASH_TEXT = 200
MAX_DIRECTORY = 64

_DIRECTORY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

_BAD_REQUEST = frozenset(
    {
        "WEBSITE_BODY_INVALID",
        "WEBSITE_CHANGES_REQUIRED",
        "WEBSITE_NO_CHANGES",
        "WEBSITE_FIELD_UNKNOWN",
    }
)
_NOT_FOUND = frozenset(
    {
        "WEBSITE_NOT_FOUND",
        "WEBSITE_FILE_NOT_FOUND",
        "WEBSITE_SCHEME_NOT_FOUND",
        "WEBSITE_LAYOUT_NOT_FOUND",
        "WEBSITE_REPORT_NOT_FOUND",
    }
)
_CONFLICT = frozenset(
    {
        "WEBSITE_DIRECTORY_NOT_EMPTY",
        "WEBSITE_STALE_REVISION",
        "WEBSITE_SCHEME_DEFAULT_REQUIRED",
    }
)

PUBLISH_FIELDS = frozenset(
    {
        "name",
        "description",
        "directory",
        "scheme_id",
        "topics",
        "include_graphics",
        "activity_layouts",
        "tracking_layouts",
        "include_reports",
        "report_ids",
        "auto_launch_preview",
        "overwrite",
    }
)
UPDATE_FIELDS = frozenset(
    {
        "name",
        "description",
        "scheme_id",
        "topics",
        "include_graphics",
        "activity_layouts",
        "tracking_layouts",
        "include_reports",
        "report_ids",
        "auto_launch_preview",
        "revision",
    }
)
SCHEME_FIELDS = frozenset(
    {"name", "splash_text", "accent_color", "background_color", "font_family", "elements"}
)


class ProjectWebsiteError(ValueError):
    """A refusal with a stable code and an optional structured detail."""

    def __init__(self, code: str, detail: Any = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- validation helpers


def _require_text(value: Any, code: str, *, limit: int) -> str:
    if not isinstance(value, str):
        raise ProjectWebsiteError(code, {"field": code})
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ProjectWebsiteError(code, {"field": code})
    if len(cleaned) > limit:
        raise ProjectWebsiteError(code, {"field": code, "max": limit})
    return cleaned


def _optional_text(value: Any, code: str, *, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectWebsiteError(code, {"field": code})
    cleaned = " ".join(value.split())
    if len(cleaned) > limit:
        raise ProjectWebsiteError(code, {"field": code, "max": limit})
    return cleaned


def _bool(value: Any, code: str, *, default: bool = False) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ProjectWebsiteError(code, {"field": code})
    return value


def validate_directory(value: Any) -> str:
    if not isinstance(value, str):
        raise ProjectWebsiteError("INVALID_WEBSITE_DIRECTORY", {"field": "directory"})
    cleaned = value.strip()
    if not _DIRECTORY_RE.match(cleaned):
        raise ProjectWebsiteError("INVALID_WEBSITE_DIRECTORY", {"field": "directory"})
    return cleaned


def validate_color(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _COLOR_RE.match(value.strip()):
        raise ProjectWebsiteError("INVALID_WEBSITE_COLOR", {"field": field_name})
    return value.strip().lower()


def validate_font(value: Any) -> str:
    if not isinstance(value, str) or value.strip() not in WEBSITE_SCHEME_FONTS:
        raise ProjectWebsiteError("INVALID_WEBSITE_FONT", {"field": "font_family"})
    return value.strip()


def _element_number(value: Any, *, element: str, field: str, low: int, high: int, code: str) -> int | None:
    # One of the dialog's two number fields, or None when the operator left it alone.
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProjectWebsiteError(code, {"element": element, "field": field})
    if not low <= value <= high:
        raise ProjectWebsiteError(code, {"element": element, "field": field, "min": low, "max": high})
    return value


def _element_color(value: Any, *, element: str, field: str) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return validate_color(value, f"elements.{element}.{field}")


def _element_font(value: Any, *, element: str) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or value.strip() not in WEBSITE_SCHEME_FONTS:
        raise ProjectWebsiteError("INVALID_WEBSITE_FONT", {"element": element, "field": "font"})
    return value.strip()


def _element_flag(value: Any, *, element: str, field: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ProjectWebsiteError("INVALID_WEBSITE_ELEMENT_FLAG", {"element": element, "field": field})
    return value


def normalize_scheme_elements(value: Any) -> dict[str, "SchemeElementStyle"]:
    """The per-element settings the Web Site Display Properties dialog produced, keyed by element id.

    An unknown id is refused rather than dropped. Help's Item field is a closed list ("Select the item you
    want to customize, or click the item in the sample area", printed p.167 of 187), and a dropped id would
    tell the operator the scheme kept a customization no published page can ever show. Absent fields stay
    ``None`` so the element inherits the scheme, and the result is ordered by ``WEBSITE_SCHEME_ELEMENTS``
    rather than by the request, so two operators who set the same three fields in the same way store the
    same bytes.
    """

    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ProjectWebsiteError("INVALID_WEBSITE_SCHEME_ELEMENTS", {"field": "elements"})
    styles: dict[str, SchemeElementStyle] = {}
    for raw_name, raw_style in value.items():
        element = str(raw_name).strip()
        if element not in ELEMENT_TABS:
            raise ProjectWebsiteError("INVALID_WEBSITE_SCHEME_ELEMENT", {"element": element})
        if raw_style is None:
            continue
        if not isinstance(raw_style, Mapping):
            raise ProjectWebsiteError("INVALID_WEBSITE_SCHEME_ELEMENTS", {"element": element})
        unknown = sorted(str(key) for key in raw_style if str(key) not in ELEMENT_FIELDS)
        if unknown:
            raise ProjectWebsiteError("INVALID_WEBSITE_ELEMENT_FIELD", {"element": element, "fields": unknown})
        styles[element] = SchemeElementStyle(
            color=_element_color(raw_style.get("color"), element=element, field="color"),
            format_color=_element_color(raw_style.get("format_color"), element=element, field="format_color"),
            x=_element_number(
                raw_style.get("x"),
                element=element,
                field="x",
                low=MIN_ELEMENT_OFFSET,
                high=MAX_ELEMENT_X,
                code="INVALID_WEBSITE_LOCATION",
            ),
            y=_element_number(
                raw_style.get("y"),
                element=element,
                field="y",
                low=MIN_ELEMENT_OFFSET,
                high=MAX_ELEMENT_Y,
                code="INVALID_WEBSITE_LOCATION",
            ),
            font=_element_font(raw_style.get("font"), element=element),
            size=_element_number(
                raw_style.get("size"),
                element=element,
                field="size",
                low=MIN_ELEMENT_SIZE,
                high=MAX_ELEMENT_SIZE,
                code="INVALID_WEBSITE_SIZE",
            ),
            bold=_element_flag(raw_style.get("bold"), element=element, field="bold"),
            italic=_element_flag(raw_style.get("italic"), element=element, field="italic"),
        )
    return {name: styles[name] for name, _, _ in WEBSITE_SCHEME_ELEMENTS if name in styles}


def normalize_topics(value: Any) -> tuple[str, ...]:
    if value is None:
        raw: list[Any] = []
    elif isinstance(value, (list, tuple, set, frozenset)):
        raw = list(value)
    else:
        raise ProjectWebsiteError("INVALID_WEBSITE_TOPICS", {"field": "topics"})
    chosen: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or entry not in TOPIC_KEYS:
            raise ProjectWebsiteError("INVALID_WEBSITE_TOPIC", {"field": "topics"})
        if entry not in chosen:
            chosen.append(entry)
    ordered = tuple(key for key in TOPIC_KEYS if key in chosen)
    # Help printed p.3 of 5: clearing every Topics checkbox auto-selects General activity information.
    return ordered or ("general",)


#: The two layout families the Graphics tab assigns (Help printed p.3 of 5: "specify which activity or
#: tracking layouts to include"; printed p.85 of 187: "the activity and tracking layouts").
GRAPHICS_FAMILIES: tuple[str, ...] = ("activity", "tracking")


def normalize_layout_selection(value: Any, *, field: str) -> tuple[str, ...]:
    """The layout ids the Graphics tab assigned, in the order given, trimmed and de-duplicated."""

    code = f"INVALID_WEBSITE_{field.upper()}"
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ProjectWebsiteError(code, {"field": field})
    chosen: list[str] = []
    for entry in value:
        if not isinstance(entry, str) or not entry.strip():
            raise ProjectWebsiteError(code, {"field": field})
        cleaned = " ".join(entry.split())
        if cleaned not in chosen:
            chosen.append(cleaned)
    return tuple(chosen)


def graphics_enabled(value: Any) -> bool:
    """The "Include in project web site" checkbox (Help printed p.85 of 187, :32411-32414)."""

    return _bool(value, "INVALID_WEBSITE_INCLUDE_GRAPHICS")


def _graphics_nav_entry(layouts: Sequence["WebsiteLayout"]) -> str:
    """The index's Graphics line, present only when a layout was actually assigned.

    Implicit string concatenation binds tighter than ``+``, so the entry is appended by the caller
    rather than written as another literal: a site with no graphics keeps the byte-identical index it
    had before this unit.
    """

    if not layouts:
        return ""
    return f'<li><a href="graphics/index.html">Graphics</a> — {len(layouts)} layout(s)</li>'


def reports_enabled(value: Any) -> bool:
    """The Reports tab's "Include in project web site" checkbox (Help printed p.129 of 187, :34716-34718)."""

    return _bool(value, "INVALID_WEBSITE_INCLUDE_REPORTS")


def _reports_nav_entry(reports: Sequence["WebsiteReport"]) -> str:
    """The index's Reports line, present only when a report was actually assigned."""

    if not reports:
        return ""
    return f'<li><a href="reports/index.html">Reports</a> — {len(reports)} report(s)</li>'


def _revision(value: Any, code: str = "INVALID_WEBSITE_REVISION") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProjectWebsiteError(code, {"field": "revision"})
    return value


def _now_iso(clock: Callable[[], datetime] | None) -> str:
    moment = clock() if clock is not None else datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat()


def _scheme_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:40] or "scheme"


# --------------------------------------------------------------------------- value objects


@dataclass(frozen=True)
class SchemeElementStyle:
    """One element of a scheme, as the Web Site Display Properties dialog leaves it.

    Every field is optional and ``None`` means untouched, which is what makes the record a statement about
    the dialog rather than a second stylesheet: an element nobody selects contributes no rule at all, and a
    scheme nobody customized renders as it rendered before this existed. The two colours are Help's two
    Color lines ("Color: Specify a color for the selected item", printed p.167 of 187 ``pages.txt:36583``,
    then "Color: Format the selected item" at ``:36587`` - Help gives the pair the same label and different
    sentences); the two offsets are its Location line ("Location: Specify the location of a graphical
    element to add to the splash page" at ``:36584``); font, size and the two flags are "Font: Specify a
    font for the selected item" and "Size: Select a size for the selected item" (``:36585-36586``) and "B:
    Apply bold formatting to the selected item" and "I: Apply italic formatting to the selected item"
    (``:36588-36589``).
    """

    color: str | None = None
    format_color: str | None = None
    x: int | None = None
    y: int | None = None
    font: str | None = None
    size: int | None = None
    bold: bool | None = None
    italic: bool | None = None

    def as_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in ELEMENT_FIELDS}

    def is_empty(self) -> bool:
        return all(getattr(self, name) is None for name in ELEMENT_FIELDS)

    def css(self) -> str:
        # The declarations this element contributes to the page, in Help's field order.
        rules: list[str] = []
        if self.color is not None:
            rules.append(f"background:{self.color}")
        if self.format_color is not None:
            rules.append(f"color:{self.format_color}")
        if self.x is not None or self.y is not None:
            rules.append(f"position:relative;left:{self.x or 0}px;top:{self.y or 0}px")
        if self.font is not None:
            rules.append(f"font-family:{_FONT_STACKS[self.font]}")
        if self.size is not None:
            rules.append(f"font-size:{self.size}px")
        if self.bold:
            rules.append("font-weight:700")
        if self.italic:
            rules.append("font-style:italic")
        return ";".join(rules)


@dataclass(frozen=True)
class WebsiteScheme:
    tenant_id: str
    scheme_id: str
    name: str
    splash_text: str = DEFAULT_SCHEME_SPLASH
    accent_color: str = DEFAULT_ACCENT
    background_color: str = DEFAULT_BACKGROUND
    font_family: str = DEFAULT_FONT
    elements: Mapping[str, "SchemeElementStyle"] = field(default_factory=dict)
    is_default: bool = False
    revision: int = 1
    created_at: str | None = None
    updated_at: str | None = None
    contract_version: str = P6_PROJECT_WEBSITE_CONTRACT

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "scheme_id": self.scheme_id,
            "name": self.name,
            "splash_text": self.splash_text,
            "accent_color": self.accent_color,
            "background_color": self.background_color,
            "font_family": self.font_family,
            "elements": {name: style.as_dict() for name, style in self.elements.items()},
            "is_default": self.is_default,
            "revision": self.revision,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class PublishedWebsite:
    tenant_id: str
    project_id: str
    website_id: str
    directory: str
    name: str
    description: str
    scheme_id: str
    scheme_name: str
    topics: tuple[str, ...]
    auto_launch_preview: bool
    revision: int
    page_count: int
    files: Mapping[str, str]
    published_by: str
    published_at: str
    include_graphics: bool = False
    activity_layouts: tuple[str, ...] = ()
    tracking_layouts: tuple[str, ...] = ()
    include_reports: bool = False
    report_ids: tuple[str, ...] = ()
    created_at: str | None = None
    updated_at: str | None = None
    contract_version: str = P6_PROJECT_WEBSITE_CONTRACT

    def as_dict(self, *, include_files: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "contract_version": self.contract_version,
            "website_id": self.website_id,
            "directory": self.directory,
            "name": self.name,
            "description": self.description,
            "scheme_id": self.scheme_id,
            "scheme_name": self.scheme_name,
            "topics": list(self.topics),
            "auto_launch_preview": self.auto_launch_preview,
            "include_graphics": self.include_graphics,
            "activity_layouts": list(self.activity_layouts),
            "tracking_layouts": list(self.tracking_layouts),
            "include_reports": self.include_reports,
            "report_ids": list(self.report_ids),
            "revision": self.revision,
            "page_count": self.page_count,
            "published_by": self.published_by,
            "published_at": self.published_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "entry_path": "index.html",
            "file_count": len(self.files),
        }
        if include_files:
            data["files"] = sorted(self.files.keys())
        return data


# --------------------------------------------------------------------------- snapshot source


@dataclass(frozen=True)
class WebsiteWbs:
    wbs_id: str
    code: str
    name: str
    parent_wbs_id: str | None
    sequence_number: int = 0
    status: str = ""


@dataclass(frozen=True)
class WebsiteActivity:
    activity_id: str
    name: str
    wbs_id: str | None = None
    activity_type: str = ""
    status: str = ""
    duration: str = ""
    duration_type: str = ""
    percent_complete: str = ""
    percent_complete_type: str = ""
    start: str = ""
    finish: str = ""
    expected_finish: str = ""
    actual_start: str = ""
    actual_finish: str = ""
    suspend_date: str = ""
    resume_date: str = ""
    primary_resource_id: str = ""
    cost_account_id: str = ""


@dataclass(frozen=True)
class WebsiteResource:
    resource_id: str
    name: str
    resource_type: str = ""
    parent_resource_id: str | None = None
    unit_of_measure: str = ""


@dataclass(frozen=True)
class WebsiteRole:
    role_id: str
    name: str
    description: str = ""


@dataclass(frozen=True)
class WebsiteDocument:
    document_id: str
    title: str
    status: str = ""
    category: str = ""


@dataclass(frozen=True)
class WebsiteIssue:
    issue_id: str
    title: str
    status: str = ""
    priority: str = ""


@dataclass(frozen=True)
class WebsiteLayout:
    """One layout the Graphics tab may assign, reduced to what a static page can draw.

    ``columns`` carries the layout's own column order as ``(registry field id, printed header)`` pairs;
    a header is what the page prints, the field id is what the published snapshot is read through.
    """

    layout_id: str
    name: str
    family: str
    columns: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class WebsiteLayouts:
    """Every layout the operator may assign, in the two families Help names."""

    activity: tuple[WebsiteLayout, ...] = ()
    tracking: tuple[WebsiteLayout, ...] = ()


class WebsiteLayoutSource(Protocol):
    """Resolves the assignable layouts for one request, under the caller's own visibility."""

    def __call__(self, context: Any, auth_context: Any) -> WebsiteLayouts: ...


@dataclass(frozen=True)
class WebsiteReport:
    """One report the Reports tab may assign, with the latest run the project actually stored.

    ``columns`` is the run's own column order as ``(field id, printed header)`` pairs and ``rows`` the
    stored cells already reduced to display text, so the renderer never reaches into the report
    register. A report with no stored run carries its definition's columns and no rows: Help assigns
    the report to the site, not a fabricated result, so the page prints "never run" instead of an
    empty table that reads as a true zero.
    """

    report_id: str
    name: str
    subject: str
    columns: tuple[tuple[str, str], ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    run_id: str = ""
    generated_at: str = ""
    generated_by: str = ""
    stored_row_count: int = 0


class WebsiteReportSource(Protocol):
    """Resolves the assignable reports under the caller's own visibility.

    ``wanted`` names the ids whose stored run the read must carry. ``None`` means every report the
    caller may list: the tab stamps each entry with its run state, so "never run" has to be the
    deployment's fact and not an artefact of the read. A publish passes the ids it actually assigns,
    because reading a stored run is the expensive half of this call.
    """

    def __call__(
        self, context: Any, auth_context: Any, wanted: Sequence[str] | None
    ) -> tuple[WebsiteReport, ...]: ...


#: Registry field ids (``p6_field_registry.py``) whose value the published activity snapshot carries.
#: A column outside this map still prints its header — the layout's shape is what Help publishes — and
#: answers with an empty cell rather than an invented one, so a layout over cost or earned-value columns
#: does not silently become a cost report (Help printed p.71 keeps those privileges apart).
LAYOUT_SNAPSHOT_FIELDS: dict[str, str] = {
    # The registry answers both spellings (``p6_field_registry.py:489-490`` maps the long alias onto the
    # canonical id), and a stored layout may carry either, so both read the same snapshot member.
    "activity.id": "activity_id",
    "activity.name": "name",
    "activity.percent_complete": "percent_complete",
    # The canonical spellings too (``p6_field_registry.py:361,368``), since a stored layout may carry
    # either the canonical id or the long alias resolved onto it at ``:489-491``.
    "activity.status": "status",
    "activity.type": "activity_type",
    "activity.activity_id": "activity_id",
    "activity.activity_name": "name",
    "activity.activity_status": "status",
    "activity.activity_type": "activity_type",
    "activity.wbs": "wbs_id",
    "activity.planned_start": "start",
    "activity.planned_finish": "finish",
    "activity.planned_duration": "duration",
    "activity.expected_finish": "expected_finish",
    "activity.actual_start": "actual_start",
    "activity.actual_finish": "actual_finish",
    "activity.suspend_date": "suspend_date",
    "activity.resume_date": "resume_date",
    "activity.duration_percent_complete": "percent_complete",
    "activity.percent_complete_type": "percent_complete_type",
    "activity.primary_resource": "primary_resource_id",
}


def _layout_cell(activity: Any, field_id: str) -> str:
    attribute = LAYOUT_SNAPSHOT_FIELDS.get(field_id, "")
    if not attribute:
        return ""
    return _esc(str(getattr(activity, attribute, "") or ""))


@dataclass(frozen=True)
class WebsiteSnapshot:
    project_id: str
    project_name: str
    wbs: tuple[WebsiteWbs, ...] = ()
    activities: tuple[WebsiteActivity, ...] = ()
    resources: tuple[WebsiteResource, ...] = ()
    roles: tuple[WebsiteRole, ...] = ()
    documents: tuple[WebsiteDocument, ...] = ()
    issues: tuple[WebsiteIssue, ...] = ()

    def with_project(self, project_id: str, project_name: str) -> "WebsiteSnapshot":
        return WebsiteSnapshot(
            project_id=project_id,
            project_name=project_name,
            wbs=self.wbs,
            activities=self.activities,
            resources=self.resources,
            roles=self.roles,
            documents=self.documents,
            issues=self.issues,
        )


class WebsiteSnapshotSource(Protocol):
    def __call__(self, context: Any, auth_context: Any) -> WebsiteSnapshot: ...


# --------------------------------------------------------------------------- register protocol


class ProjectWebsiteRegister(Protocol):
    def list_sites(self, tenant_id: str, project_id: str) -> tuple[PublishedWebsite, ...]: ...
    def get_site(self, tenant_id: str, project_id: str, website_id: str) -> PublishedWebsite | None: ...
    def find_by_directory(self, tenant_id: str, project_id: str, directory: str) -> PublishedWebsite | None: ...
    def save_site(self, website: PublishedWebsite) -> PublishedWebsite: ...
    def delete_site(self, tenant_id: str, project_id: str, website_id: str) -> None: ...
    def list_schemes(self, tenant_id: str) -> tuple[WebsiteScheme, ...]: ...
    def get_scheme(self, tenant_id: str, scheme_id: str) -> WebsiteScheme | None: ...
    def find_scheme_by_name(self, tenant_id: str, name: str) -> WebsiteScheme | None: ...
    def save_scheme(self, scheme: WebsiteScheme) -> WebsiteScheme: ...
    def delete_scheme(self, tenant_id: str, scheme_id: str) -> None: ...


def default_scheme(tenant_id: str, *, now: str | None = None) -> WebsiteScheme:
    return WebsiteScheme(
        tenant_id=tenant_id,
        scheme_id=DEFAULT_SCHEME_ID,
        name=DEFAULT_SCHEME_NAME,
        splash_text=DEFAULT_SCHEME_SPLASH,
        accent_color=DEFAULT_ACCENT,
        background_color=DEFAULT_BACKGROUND,
        font_family=DEFAULT_FONT,
        is_default=True,
        revision=1,
        created_at=now,
        updated_at=now,
    )


class InMemoryProjectWebsiteRegister:
    """The register the model tests drive; same semantics as the SQLite and Postgres twins."""

    def __init__(self) -> None:
        self._sites: dict[tuple[str, str, str], PublishedWebsite] = {}
        self._schemes: dict[tuple[str, str], WebsiteScheme] = {}

    def list_sites(self, tenant_id: str, project_id: str) -> tuple[PublishedWebsite, ...]:
        rows = [
            site
            for (tenant, project, _), site in self._sites.items()
            if tenant == tenant_id and project == project_id
        ]
        rows.sort(key=lambda site: (site.directory, site.website_id))
        return tuple(rows)

    def get_site(self, tenant_id: str, project_id: str, website_id: str) -> PublishedWebsite | None:
        return self._sites.get((tenant_id, project_id, website_id))

    def find_by_directory(self, tenant_id: str, project_id: str, directory: str) -> PublishedWebsite | None:
        for site in self.list_sites(tenant_id, project_id):
            if site.directory.lower() == directory.lower():
                return site
        return None

    def save_site(self, website: PublishedWebsite) -> PublishedWebsite:
        key = (website.tenant_id, website.project_id, website.website_id)
        current = self._sites.get(key)
        if current is None:
            for other in self.list_sites(website.tenant_id, website.project_id):
                if other.directory.lower() == website.directory.lower():
                    raise ProjectWebsiteError("WEBSITE_DIRECTORY_NOT_EMPTY", {"directory": website.directory})
            if website.revision != 1:
                raise ProjectWebsiteError("WEBSITE_STALE_REVISION", {"revision": website.revision})
        else:
            if website.revision != current.revision + 1:
                raise ProjectWebsiteError("WEBSITE_STALE_REVISION", {"revision": website.revision})
            for other in self.list_sites(website.tenant_id, website.project_id):
                if other.website_id != website.website_id and other.directory.lower() == website.directory.lower():
                    raise ProjectWebsiteError("WEBSITE_DIRECTORY_NOT_EMPTY", {"directory": website.directory})
        self._sites[key] = website
        return website

    def delete_site(self, tenant_id: str, project_id: str, website_id: str) -> None:
        self._sites.pop((tenant_id, project_id, website_id), None)

    def list_schemes(self, tenant_id: str) -> tuple[WebsiteScheme, ...]:
        rows = [scheme for (tenant, _), scheme in self._schemes.items() if tenant == tenant_id]
        rows.sort(key=lambda scheme: (not scheme.is_default, scheme.name.lower()))
        return tuple(rows)

    def get_scheme(self, tenant_id: str, scheme_id: str) -> WebsiteScheme | None:
        return self._schemes.get((tenant_id, scheme_id))

    def find_scheme_by_name(self, tenant_id: str, name: str) -> WebsiteScheme | None:
        wanted = name.strip().casefold()
        for scheme in self.list_schemes(tenant_id):
            if scheme.name.strip().casefold() == wanted:
                return scheme
        return None

    def save_scheme(self, scheme: WebsiteScheme) -> WebsiteScheme:
        self._schemes[(scheme.tenant_id, scheme.scheme_id)] = scheme
        return scheme

    def delete_scheme(self, tenant_id: str, scheme_id: str) -> None:
        self._schemes.pop((tenant_id, scheme_id), None)


# --------------------------------------------------------------------------- HTML renderer


_FONT_STACKS: dict[str, str] = {
    "sans": "'Segoe UI', Tahoma, Arial, sans-serif",
    "serif": "Georgia, 'Times New Roman', serif",
    "monospace": "'Cascadia Mono', Consolas, 'Courier New', monospace",
}


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _scheme_element_rules(scheme: WebsiteScheme) -> str:
    """The per-element CSS the Web Site Display Properties dialog produced, one line per element.

    Appended after the page's own rules so a declaration of equal specificity wins, and marked with the
    element id so a served page names what it styled instead of leaving a reader - or a witness - to
    re-derive it from a selector. An element whose every field is untouched contributes nothing.
    """

    lines: list[str] = []
    for name, style in scheme.elements.items():
        if style.is_empty():
            continue
        declarations = style.css()
        if not declarations:
            continue
        selectors = ", ".join(ELEMENT_SELECTORS[name])
        lines.append(f"/* scheme-element {name} */ {selectors}{{{declarations}}}")
    return "".join(line + "\n" for line in lines)


def _activity_slug(activity_id: str, used: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", activity_id).strip("._-") or "activity"
    candidate = base
    counter = 2
    while candidate.lower() in used:
        candidate = f"{base}-{counter}"
        counter += 1
    used.add(candidate.lower())
    return candidate


def _page_shell(
    *,
    title: str,
    site_name: str,
    scheme: WebsiteScheme,
    body: str,
    description: str = "",
) -> str:
    font = _FONT_STACKS.get(scheme.font_family, _FONT_STACKS["sans"])
    accent = scheme.accent_color
    background = scheme.background_color
    splash = (
        f'<header class="splash"><h1>{_esc(site_name)}</h1>'
        f'<p class="splash-text">{_esc(scheme.splash_text)}</p>'
        + (f'<p class="description">{_esc(description)}</p>' if description else "")
        + "</header>"
        if description is not None
        else ""
    )
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)} — {_esc(site_name)}</title>\n"
        "<style>"
        f"body{{margin:0;background:{background};font-family:{font};color:#1b1f23;line-height:1.45}}"
        f"header.splash{{background:{accent};color:#fff;padding:20px 28px}}"
        "header.splash h1{margin:0 0 4px;font-size:1.6rem}"
        ".splash-text{margin:0;opacity:.92}"
        ".description{margin:8px 0 0;max-width:70ch}"
        "nav.panes{background:#f3f5f7;border-bottom:1px solid #d5dbe1;padding:10px 28px}"
        "nav.panes a{margin-right:16px;color:#1b4f72;text-decoration:none;font-weight:600}"
        "nav.panes a:hover{text-decoration:underline}"
        "main{padding:20px 28px;max-width:1100px}"
        "table{border-collapse:collapse;width:100%;margin-top:12px}"
        "th,td{border:1px solid #cfd6dc;padding:6px 8px;text-align:left;vertical-align:top}"
        "th{background:#eef1f4}"
        "td a{color:#1b4f72}"
        ".empty{color:#5b6770;font-style:italic}"
        "dl.detail{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px}"
        "dl.detail dt{font-weight:600}"
        ".wbs-list{list-style:none;padding-left:0}"
        ".wbs-list li{margin:4px 0}"
        + _scheme_element_rules(scheme)
        + "</style>\n</head>\n<body>\n"
        f"{splash}"
        '<nav class="panes" aria-label="Project Web Site">'
        '<a href="index.html">Home</a>'
        '<a href="wbs.html">WBS</a>'
        '<a href="activities.html">Activities</a>'
        '<a href="resources.html">Resources</a>'
        '<a href="roles.html">Roles</a>'
        '<a href="documents.html">Work Products and Documents</a>'
        '<a href="issues.html">Issues</a>'
        "</nav>\n"
        f"<main>\n{body}\n</main>\n</body>\n</html>\n"
    )


def _simple_table(headers: Sequence[str], rows: Iterable[Sequence[str]], empty: str) -> str:
    body_rows = ["<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in row) + "</tr>" for row in rows]
    if not body_rows:
        return f'<p class="empty">{_esc(empty)}</p>'
    head = "".join(f"<th>{_esc(header)}</th>" for header in headers)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def _wbs_tree(snapshot: WebsiteSnapshot) -> list[str]:
    by_parent: dict[str | None, list[WebsiteWbs]] = {}
    ids = {node.wbs_id for node in snapshot.wbs}
    for node in snapshot.wbs:
        parent = node.parent_wbs_id if node.parent_wbs_id in ids else None
        by_parent.setdefault(parent, []).append(node)
    for group in by_parent.values():
        group.sort(key=lambda node: (node.sequence_number, node.code, node.wbs_id))

    lines: list[str] = []

    def walk(parent: str | None, depth: int) -> None:
        for node in by_parent.get(parent, []):
            lines.append(
                f'<li data-wbs="{_esc(node.wbs_id)}" style="margin-left:{depth * 22}px">'
                f"<strong>{_esc(node.code)}</strong> {_esc(node.name)}"
                + (f' <span class="empty">({_esc(node.status)})</span>' if node.status else "")
                + "</li>"
            )
            walk(node.wbs_id, depth + 1)

    walk(None, 0)
    return lines


def _activity_detail_body(
    activity: WebsiteActivity,
    *,
    topics: Sequence[str],
    wbs_by_id: Mapping[str, WebsiteWbs],
) -> str:
    sections: list[str] = []
    if "general" in topics:
        sections.append(
            '<section data-topic="general"><h2>General Activity Information</h2><dl class="detail">'
            f"<dt>Activity ID</dt><dd>{_esc(activity.activity_id)}</dd>"
            f"<dt>Activity Name</dt><dd>{_esc(activity.name)}</dd>"
            f"<dt>Activity Type</dt><dd>{_esc(activity.activity_type)}</dd>"
            f"<dt>Duration</dt><dd>{_esc(activity.duration)}</dd>"
            f"<dt>Duration Type</dt><dd>{_esc(activity.duration_type)}</dd>"
            "</dl></section>"
        )
    if "status" in topics:
        sections.append(
            '<section data-topic="status"><h2>Status</h2><dl class="detail">'
            f"<dt>Activity Status</dt><dd>{_esc(activity.status)}</dd>"
            f"<dt>Percent Complete</dt><dd>{_esc(activity.percent_complete)}</dd>"
            f"<dt>Percent Complete Type</dt><dd>{_esc(activity.percent_complete_type)}</dd>"
            "</dl></section>"
        )
    if "dates" in topics:
        sections.append(
            '<section data-topic="dates"><h2>Activity Dates</h2><dl class="detail">'
            f"<dt>Start</dt><dd>{_esc(activity.start)}</dd>"
            f"<dt>Finish</dt><dd>{_esc(activity.finish)}</dd>"
            f"<dt>Expected Finish</dt><dd>{_esc(activity.expected_finish)}</dd>"
            f"<dt>Actual Start</dt><dd>{_esc(activity.actual_start)}</dd>"
            f"<dt>Actual Finish</dt><dd>{_esc(activity.actual_finish)}</dd>"
            f"<dt>Suspend Date</dt><dd>{_esc(activity.suspend_date)}</dd>"
            f"<dt>Resume Date</dt><dd>{_esc(activity.resume_date)}</dd>"
            "</dl></section>"
        )
    if "codes" in topics:
        wbs = wbs_by_id.get(activity.wbs_id or "")
        wbs_label = f"{wbs.code} {wbs.name}".strip() if wbs is not None else (activity.wbs_id or "")
        sections.append(
            '<section data-topic="codes"><h2>Codes and WBS</h2><dl class="detail">'
            f"<dt>WBS</dt><dd>{_esc(wbs_label)}</dd>"
            f"<dt>Cost Account</dt><dd>{_esc(activity.cost_account_id)}</dd>"
            "</dl></section>"
        )
    if "resources" in topics:
        sections.append(
            '<section data-topic="resources"><h2>Resources</h2><dl class="detail">'
            f"<dt>Primary Resource</dt><dd>{_esc(activity.primary_resource_id)}</dd>"
            "</dl></section>"
        )
    return "\n".join(sections)


def render_project_website(
    snapshot: WebsiteSnapshot,
    *,
    name: str,
    description: str,
    scheme: WebsiteScheme,
    topics: Sequence[str],
    published_at: str,
    published_by: str,
    layouts: Sequence[WebsiteLayout] = (),
    reports: Sequence[WebsiteReport] = (),
) -> dict[str, str]:
    """Render the complete static site; returns a mapping of relative path to HTML text."""

    files: dict[str, str] = {}
    chosen_topics = tuple(topics)

    index_body = (
        f"<h2>{_esc(snapshot.project_name or snapshot.project_id)}</h2>"
        f"<p>Published {_esc(published_at)} by {_esc(published_by)}.</p>"
        "<ul>"
        f'<li><a href="wbs.html">Work Breakdown Structure</a> — {len(snapshot.wbs)} element(s)</li>'
        f'<li><a href="activities.html">Activities</a> — {len(snapshot.activities)} activity(ies)</li>'
        f'<li><a href="resources.html">Resources</a> — {len(snapshot.resources)} resource(s)</li>'
        f'<li><a href="roles.html">Roles</a> — {len(snapshot.roles)} role(s)</li>'
        f'<li><a href="documents.html">Work Products and Documents</a> — {len(snapshot.documents)} record(s)</li>'
        f'<li><a href="issues.html">Issues</a> — {len(snapshot.issues)} record(s)</li>'
        + _graphics_nav_entry(layouts)
        + _reports_nav_entry(reports)
        + "</ul>"
    )
    files["index.html"] = _page_shell(
        title=name,
        site_name=name,
        scheme=scheme,
        body=index_body,
        description=description,
    )

    tree = _wbs_tree(snapshot)
    wbs_body = (
        "<h2>Work Breakdown Structure</h2>"
        + (f'<ul class="wbs-list">{"".join(tree)}</ul>' if tree else '<p class="empty">No WBS elements.</p>')
    )
    files["wbs.html"] = _page_shell(title="Work Breakdown Structure", site_name=name, scheme=scheme, body=wbs_body)

    wbs_by_id = {node.wbs_id: node for node in snapshot.wbs}
    used_slugs: set[str] = set()
    activity_links: list[tuple[WebsiteActivity, str]] = []
    for activity in snapshot.activities:
        slug = _activity_slug(activity.activity_id, used_slugs)
        activity_links.append((activity, f"activities/{slug}.html"))
        detail_body = (
            f'<h2>{_esc(activity.activity_id)} — {_esc(activity.name)}</h2>'
            + _activity_detail_body(activity, topics=chosen_topics, wbs_by_id=wbs_by_id)
        )
        files[f"activities/{slug}.html"] = _page_shell(
            title=f"{activity.activity_id} {activity.name}".strip(),
            site_name=name,
            scheme=scheme,
            body=detail_body,
        )

    activities_rows = [
        [
            f'<a href="{_esc(link)}">{_esc(activity.activity_id)}</a>',
            activity.name,
            activity.status,
            activity.start,
            activity.finish,
            activity.percent_complete,
        ]
        for activity, link in activity_links
    ]
    if activities_rows:
        head = "".join(
            f"<th>{_esc(text)}</th>"
            for text in ("Activity ID", "Activity Name", "Status", "Start", "Finish", "Percent Complete")
        )
        body_rows = [
            "<tr>" + "".join(f"<td>{cell if index == 0 else _esc(cell)}</td>" for index, cell in enumerate(row)) + "</tr>"
            for row in activities_rows
        ]
        activities_body = (
            "<h2>Activities</h2>"
            f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"
        )
    else:
        activities_body = '<h2>Activities</h2><p class="empty">No activities.</p>'
    files["activities.html"] = _page_shell(title="Activities", site_name=name, scheme=scheme, body=activities_body)

    files["resources.html"] = _page_shell(
        title="Resources",
        site_name=name,
        scheme=scheme,
        body="<h2>Resources</h2>"
        + _simple_table(
            ("Resource ID", "Resource Name", "Resource Type", "Unit of Measure"),
            ([row.resource_id, row.name, row.resource_type, row.unit_of_measure] for row in snapshot.resources),
            "No resources.",
        ),
    )
    files["roles.html"] = _page_shell(
        title="Roles",
        site_name=name,
        scheme=scheme,
        body="<h2>Roles</h2>"
        + _simple_table(
            ("Role ID", "Role Name", "Description"),
            ([row.role_id, row.name, row.description] for row in snapshot.roles),
            "No roles.",
        ),
    )
    files["documents.html"] = _page_shell(
        title="Work Products and Documents",
        site_name=name,
        scheme=scheme,
        body="<h2>Work Products and Documents</h2>"
        + _simple_table(
            ("Document ID", "Title", "Status", "Category"),
            ([row.document_id, row.title, row.status, row.category] for row in snapshot.documents),
            "No documents.",
        ),
    )
    files["issues.html"] = _page_shell(
        title="Issues",
        site_name=name,
        scheme=scheme,
        body="<h2>Issues</h2>"
        + _simple_table(
            ("Issue ID", "Title", "Status", "Priority"),
            ([row.issue_id, row.title, row.status, row.priority] for row in snapshot.issues),
            "No issues.",
        ),
    )
    # Help printed p.3 of 5, procedure steps 3-6 (:22860-22866): the assigned layouts ride the site as
    # graphical reports. One page per layout over the activities the snapshot carries, plus the group's
    # own index, so the site's navigation reaches each report the way the Topics pages do.
    if layouts:
        graphics_rows = "".join(
            f'<li><a href="{index}.html">{_esc(layout.name)}</a> — {_esc(layout.family)} layout, '
            f"{len(layout.columns)} column(s)</li>"
            for index, layout in enumerate(layouts, start=1)
        )
        files["graphics/index.html"] = _page_shell(
            title="Graphics",
            site_name=name,
            scheme=scheme,
            body=(
                "<h2>Graphics</h2>"
                f"<p>Layouts assigned to this Web site as graphical reports ({len(layouts)}).</p>"
                f"<ul>{graphics_rows}</ul>"
            ),
        )
        for index, layout in enumerate(layouts, start=1):
            head = "".join(f"<th>{_esc(header or field_id)}</th>" for field_id, header in layout.columns)
            rows = "".join(
                "<tr>"
                + "".join(f"<td>{_layout_cell(activity, field_id)}</td>" for field_id, _ in layout.columns)
                + "</tr>"
                for activity in snapshot.activities
            )
            carried = sum(1 for field_id, _ in layout.columns if field_id in LAYOUT_SNAPSHOT_FIELDS)
            files[f"graphics/{index}.html"] = _page_shell(
                title=layout.name,
                site_name=name,
                scheme=scheme,
                body=(
                    f"<h2>{_esc(layout.name)}</h2>"
                    f'<p><a href="../index.html">Home</a> · <a href="index.html">All graphics</a> — '
                    f"{_esc(layout.family)} layout over {len(snapshot.activities)} activity(ies); "
                    f"{carried} of {len(layout.columns)} column(s) read from the published snapshot.</p>"
                    f'<table><thead><tr>{head}</tr></thead><tbody>{rows or "<tr><td>No activities.</td></tr>"}</tbody></table>'
                ),
            )
    # Help printed p.3 of 5 step 10 (:22841) and the reports procedure (:22872, step 7 at :22892-22894):
    # "The reports are added to the project Web site's HTML folder" — one page per assigned report over
    # the latest run the project stored.
    if reports:
        reports_rows = "".join(
            f'<li><a href="{index}.html">{_esc(report.name)}</a> — '
            f"{_esc(SUBJECT_LABELS.get(report.subject, report.subject))} report, {len(report.columns)} column(s), "
            f"{report.stored_row_count} stored row(s)</li>"
            for index, report in enumerate(reports, start=1)
        )
        files["reports/index.html"] = _page_shell(
            title="Reports",
            site_name=name,
            scheme=scheme,
            body=(
                "<h2>Reports</h2>"
                f"<p>Reports assigned to this Web site ({len(reports)}).</p>"
                f"<ul>{reports_rows}</ul>"
            ),
        )
        for index, report in enumerate(reports, start=1):
            head = "".join(f"<th>{_esc(header or field_id)}</th>" for field_id, header in report.columns)
            printed = report.rows[:MAX_REPORT_ROWS_PUBLISHED]
            body_rows = "".join(
                "<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in row) + "</tr>" for row in printed
            )
            if not report.run_id:
                table = (
                    f"{_esc(report.name)} has never been run for this project, so there are no rows to "
                    "publish. Run it in Primavera V26 and publish the site again."
                )
            elif not body_rows:
                table = f"The latest run ({_esc(report.run_id)}) returned no rows."
            else:
                table = f'<table><thead><tr>{head}</tr></thead><tbody>{body_rows}</tbody></table>'
            note = (
                "never run"
                if not report.run_id
                else f"run {_esc(report.run_id)} on {_esc(report.generated_at)} by {_esc(report.generated_by)}"
            )
            truncation = (
                f" — showing the first {len(printed)} of {report.stored_row_count} rows"
                if len(report.rows) > len(printed)
                else ""
            )
            files[f"reports/{index}.html"] = _page_shell(
                title=report.name,
                site_name=name,
                scheme=scheme,
                body=(
                    f"<h2>{_esc(report.name)}</h2>"
                    f'<p><a href="../index.html">Home</a> · <a href="index.html">All reports</a> — '
                    f"{_esc(SUBJECT_LABELS.get(report.subject, report.subject))} report, {note}{truncation}.</p>"
                    f"{table}"
                ),
            )
    return files


# --------------------------------------------------------------------------- service


class ProjectWebsiteService:
    """The publisher's rules over one register and one snapshot source."""

    def __init__(
        self,
        register: ProjectWebsiteRegister,
        snapshot_source: WebsiteSnapshotSource,
        *,
        clock: Callable[[], datetime] | None = None,
        layout_source: WebsiteLayoutSource | None = None,
        report_source: WebsiteReportSource | None = None,
    ) -> None:
        self._register = register
        self._snapshot_source = snapshot_source
        self._clock = clock
        self._layout_source = layout_source
        self._report_source = report_source

    # -- graphics ---------------------------------------------------------
    def assignable_layouts(self, context: Any, auth_context: Any) -> WebsiteLayouts:
        """The layouts the Graphics tab may assign. A deployment without a layout store has none to
        offer, which the tab prints as an empty group rather than a failure."""

        if self._layout_source is None:
            return WebsiteLayouts()
        return self._layout_source(context, auth_context)

    def graphics_options(self, context: Any, auth_context: Any) -> dict[str, Any]:
        layouts = self.assignable_layouts(context, auth_context)
        return {
            "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
            "privilege": WEBSITE_PRIVILEGE,
            "families": list(GRAPHICS_FAMILIES),
            "activity": [
                {
                    "layout_id": layout.layout_id,
                    "name": layout.name,
                    "family": layout.family,
                    "columns": [{"field_id": field_id, "header": header} for field_id, header in layout.columns],
                }
                for layout in layouts.activity
            ],
            "tracking": [
                {
                    "layout_id": layout.layout_id,
                    "name": layout.name,
                    "family": layout.family,
                    "columns": [{"field_id": field_id, "header": header} for field_id, header in layout.columns],
                }
                for layout in layouts.tracking
            ],
        }

    def _graphics_layouts(
        self,
        context: Any,
        auth_context: Any,
        *,
        include: bool,
        activity_layouts: Sequence[str],
        tracking_layouts: Sequence[str],
    ) -> tuple[WebsiteLayout, ...]:
        """Resolve the assigned ids against the layouts this caller can see, in activity-then-tracking order.

        An id that is not on the list is refused rather than skipped: Help's dialog can only assign a
        layout it showed, so a stale id means the site would publish a report nobody selected.
        """

        if not include:
            if activity_layouts or tracking_layouts:
                raise ProjectWebsiteError(
                    "INVALID_WEBSITE_INCLUDE_GRAPHICS", {"reason": "layouts_without_include"}
                )
            return ()
        catalog = self.assignable_layouts(context, auth_context)
        chosen: list[WebsiteLayout] = []
        for family, wanted in (("activity", tuple(activity_layouts)), ("tracking", tuple(tracking_layouts))):
            pool = catalog.activity if family == "activity" else catalog.tracking
            known = {layout.layout_id: layout for layout in pool}
            for layout_id in wanted:
                layout = known.get(layout_id)
                if layout is None:
                    raise ProjectWebsiteError("WEBSITE_LAYOUT_NOT_FOUND", {"family": family, "layout_id": layout_id})
                chosen.append(layout)
        return tuple(chosen)

    # -- reports --------------------------------------------------------
    def assignable_reports(
        self, context: Any, auth_context: Any, *, wanted: Sequence[str] | None = None
    ) -> tuple[WebsiteReport, ...]:
        """The reports the Reports tab may assign; a deployment without a report store has none.

        ``wanted=None`` asks the source for the run state of every listed report, which is what the
        tab's own read needs to stamp its boxes truthfully; ``_selected_reports`` passes the assigned
        ids instead, so a republish reads only what it publishes.
        """

        if self._report_source is None:
            return ()
        return self._report_source(context, auth_context, None if wanted is None else tuple(wanted))

    def reports_options(self, context: Any, auth_context: Any) -> dict[str, Any]:
        # No ``wanted`` here on purpose: the tab stamps every offered report with whether the project has
        # a stored run for it, so the read that feeds the dialog must answer that too.
        catalog = self.assignable_reports(context, auth_context)
        subjects = [
            {"value": subject, "label": SUBJECT_LABELS[subject]}
            for subject in SUBJECT_LABELS
            if any(report.subject == subject for report in catalog)
        ]
        subjects.extend(
            {"value": report.subject, "label": report.subject}
            for report in catalog
            if report.subject not in SUBJECT_LABELS and not any(item["value"] == report.subject for item in subjects)
        )
        return {
            "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
            "privilege": WEBSITE_PRIVILEGE,
            "subjects": subjects,
            "reports": [
                {
                    "report_id": report.report_id,
                    "name": report.name,
                    "subject": report.subject,
                    "columns": [{"field_id": field_id, "header": header} for field_id, header in report.columns],
                    "run_id": report.run_id,
                    "generated_at": report.generated_at,
                    "stored_row_count": report.stored_row_count,
                }
                for report in catalog
            ],
        }

    def _selected_reports(
        self,
        context: Any,
        auth_context: Any,
        *,
        include: bool,
        report_ids: Sequence[str],
    ) -> tuple[WebsiteReport, ...]:
        """Resolve the assigned ids against the reports this caller may see, in the order given.

        An id outside the list is refused: Help's dialog can only assign a report it showed, so a
        stale id would publish a page nobody selected.
        """

        if not include:
            if report_ids:
                raise ProjectWebsiteError(
                    "INVALID_WEBSITE_INCLUDE_REPORTS", {"reason": "reports_without_include"}
                )
            return ()
        catalog = self.assignable_reports(context, auth_context, wanted=report_ids)
        known = {report.report_id: report for report in catalog}
        chosen: list[WebsiteReport] = []
        for report_id in report_ids:
            report = known.get(report_id)
            if report is None:
                raise ProjectWebsiteError("WEBSITE_REPORT_NOT_FOUND", {"report_id": report_id})
            chosen.append(report)
        return tuple(chosen)

    # -- schemes ----------------------------------------------------------
    def ensure_default_scheme(self, tenant_id: str) -> WebsiteScheme:
        current = self._register.get_scheme(tenant_id, DEFAULT_SCHEME_ID)
        if current is not None:
            return current
        return self._register.save_scheme(default_scheme(tenant_id, now=_now_iso(self._clock)))

    def schemes(self, tenant_id: str) -> tuple[WebsiteScheme, ...]:
        self.ensure_default_scheme(tenant_id)
        return self._register.list_schemes(tenant_id)

    def catalogue(self, tenant_id: str) -> dict[str, Any]:
        schemes = self.schemes(tenant_id)
        return {
            "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
            "privilege": WEBSITE_PRIVILEGE,
            "topics": [{"value": key, "label": label} for key, label in WEBSITE_TOPICS],
            "graphics_families": list(GRAPHICS_FAMILIES),
            "report_subjects": [
                {"value": subject, "label": label} for subject, label in SUBJECT_LABELS.items()
            ],
            "fonts": list(WEBSITE_SCHEME_FONTS),
            "scheme_tabs": [{"value": value, "label": label} for value, label in WEBSITE_SCHEME_TABS],
            "scheme_elements": [
                {
                    "value": name,
                    "tab": tab,
                    "label": label,
                    "fields": list(ELEMENT_FIELDS),
                    "selectors": list(ELEMENT_SELECTORS[name]),
                }
                for name, tab, label in WEBSITE_SCHEME_ELEMENTS
            ],
            "element_limits": {
                "size_min": MIN_ELEMENT_SIZE,
                "size_max": MAX_ELEMENT_SIZE,
                "x_min": MIN_ELEMENT_OFFSET,
                "x_max": MAX_ELEMENT_X,
                "y_min": MIN_ELEMENT_OFFSET,
                "y_max": MAX_ELEMENT_Y,
            },
            "schemes": [scheme.as_dict() for scheme in schemes],
            "limits": {
                "name_max": MAX_WEBSITE_NAME,
                "description_max": MAX_WEBSITE_DESCRIPTION,
                "scheme_name_max": MAX_SCHEME_NAME,
                "splash_text_max": MAX_SPLASH_TEXT,
                "directory_max": MAX_DIRECTORY,
            },
        }

    def save_scheme(self, tenant_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, Mapping):
            raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "not_object"})
        unknown = sorted(set(payload.keys()) - SCHEME_FIELDS)
        if unknown:
            raise ProjectWebsiteError("WEBSITE_FIELD_UNKNOWN", {"fields": unknown})
        name = _require_text(payload.get("name"), "INVALID_WEBSITE_SCHEME_NAME", limit=MAX_SCHEME_NAME)
        splash_text = _optional_text(payload.get("splash_text"), "INVALID_WEBSITE_SPLASH_TEXT", limit=MAX_SPLASH_TEXT)
        accent = validate_color(payload.get("accent_color", DEFAULT_ACCENT), "accent_color")
        background = validate_color(payload.get("background_color", DEFAULT_BACKGROUND), "background_color")
        font = validate_font(payload.get("font_family", DEFAULT_FONT))
        elements = normalize_scheme_elements(payload.get("elements"))
        self.ensure_default_scheme(tenant_id)
        existing = self._register.find_scheme_by_name(tenant_id, name)
        now = _now_iso(self._clock)
        if existing is not None:
            replaced = WebsiteScheme(
                tenant_id=tenant_id,
                scheme_id=existing.scheme_id,
                name=name,
                splash_text=splash_text or DEFAULT_SCHEME_SPLASH,
                accent_color=accent,
                background_color=background,
                font_family=font,
                elements=elements,
                is_default=existing.is_default,
                revision=existing.revision + 1,
                created_at=existing.created_at,
                updated_at=now,
            )
            saved = self._register.save_scheme(replaced)
            return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "created": False, "scheme": saved.as_dict()}
        base = _scheme_slug(name)
        scheme_id = base
        counter = 2
        while self._register.get_scheme(tenant_id, scheme_id) is not None:
            scheme_id = f"{base}-{counter}"
            counter += 1
        created = WebsiteScheme(
            tenant_id=tenant_id,
            scheme_id=scheme_id,
            name=name,
            splash_text=splash_text or DEFAULT_SCHEME_SPLASH,
            accent_color=accent,
            background_color=background,
            font_family=font,
            elements=elements,
            is_default=False,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        saved = self._register.save_scheme(created)
        return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "created": True, "scheme": saved.as_dict()}

    def delete_scheme(self, tenant_id: str, scheme_id: str) -> dict[str, Any]:
        self.ensure_default_scheme(tenant_id)
        scheme = self._register.get_scheme(tenant_id, scheme_id)
        if scheme is None:
            raise ProjectWebsiteError("WEBSITE_SCHEME_NOT_FOUND", {"scheme_id": scheme_id})
        if scheme.is_default:
            raise ProjectWebsiteError("WEBSITE_SCHEME_DEFAULT_REQUIRED", {"scheme_id": scheme_id})
        self._register.delete_scheme(tenant_id, scheme_id)
        return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "deleted": scheme_id}

    # -- published sites --------------------------------------------------
    def list_sites(self, tenant_id: str, project_id: str) -> dict[str, Any]:
        self.ensure_default_scheme(tenant_id)
        return {
            "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
            "privilege": WEBSITE_PRIVILEGE,
            "websites": [site.as_dict() for site in self._register.list_sites(tenant_id, project_id)],
        }

    def site(self, tenant_id: str, project_id: str, website_id: str) -> PublishedWebsite:
        site = self._register.get_site(tenant_id, project_id, website_id)
        if site is None:
            raise ProjectWebsiteError("WEBSITE_NOT_FOUND", {"website_id": website_id})
        return site

    def _scheme_or_default(self, tenant_id: str, scheme_id: str) -> WebsiteScheme:
        self.ensure_default_scheme(tenant_id)
        scheme = self._register.get_scheme(tenant_id, scheme_id) if scheme_id else None
        if scheme is None:
            raise ProjectWebsiteError("WEBSITE_SCHEME_NOT_FOUND", {"scheme_id": scheme_id})
        return scheme

    def publish(
        self,
        context: Any,
        auth_context: Any,
        payload: Mapping[str, Any],
        *,
        actor_id: str,
    ) -> dict[str, Any]:
        if not isinstance(payload, Mapping):
            raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "not_object"})
        unknown = sorted(set(payload.keys()) - PUBLISH_FIELDS)
        if unknown:
            raise ProjectWebsiteError("WEBSITE_FIELD_UNKNOWN", {"fields": unknown})
        name = _require_text(payload.get("name"), "INVALID_WEBSITE_NAME", limit=MAX_WEBSITE_NAME)
        description = _optional_text(payload.get("description"), "INVALID_WEBSITE_DESCRIPTION", limit=MAX_WEBSITE_DESCRIPTION)
        directory = validate_directory(payload.get("directory"))
        topics = normalize_topics(payload.get("topics"))
        auto_launch = _bool(payload.get("auto_launch_preview"), "INVALID_WEBSITE_AUTO_LAUNCH")
        overwrite = _bool(payload.get("overwrite"), "INVALID_WEBSITE_OVERWRITE")
        include_graphics = graphics_enabled(payload.get("include_graphics"))
        activity_layouts = normalize_layout_selection(payload.get("activity_layouts"), field="activity_layouts")
        tracking_layouts = normalize_layout_selection(payload.get("tracking_layouts"), field="tracking_layouts")
        include_reports = reports_enabled(payload.get("include_reports"))
        report_ids = normalize_layout_selection(payload.get("report_ids"), field="report_ids")
        scheme_id = payload.get("scheme_id") or DEFAULT_SCHEME_ID
        if not isinstance(scheme_id, str):
            raise ProjectWebsiteError("WEBSITE_FIELD_UNKNOWN", {"field": "scheme_id"})
        scheme = self._scheme_or_default(context.tenant_id, scheme_id.strip())

        existing = self._register.find_by_directory(context.tenant_id, context.project_id, directory)
        if existing is not None and not overwrite:
            raise ProjectWebsiteError(
                "WEBSITE_DIRECTORY_NOT_EMPTY",
                {"directory": directory, "website_id": existing.website_id},
            )

        snapshot = self._snapshot_source(context, auth_context)
        if snapshot.project_id != context.project_id:
            raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "snapshot_scope"})
        now = _now_iso(self._clock)
        layouts = self._graphics_layouts(
            context,
            auth_context,
            include=include_graphics,
            activity_layouts=activity_layouts,
            tracking_layouts=tracking_layouts,
        )
        selected_reports = self._selected_reports(
            context,
            auth_context,
            include=include_reports,
            report_ids=report_ids,
        )
        files = render_project_website(
            snapshot,
            name=name,
            description=description,
            scheme=scheme,
            topics=topics,
            published_at=now,
            published_by=actor_id,
            layouts=layouts,
            reports=selected_reports,
        )
        if existing is not None:
            website = PublishedWebsite(
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                website_id=existing.website_id,
                directory=directory,
                name=name,
                description=description,
                scheme_id=scheme.scheme_id,
                scheme_name=scheme.name,
                topics=topics,
                auto_launch_preview=auto_launch,
                include_graphics=include_graphics,
                activity_layouts=activity_layouts,
                tracking_layouts=tracking_layouts,
                include_reports=include_reports,
                report_ids=report_ids,
                revision=existing.revision + 1,
                page_count=len(files),
                files=files,
                published_by=actor_id,
                published_at=now,
                created_at=existing.created_at,
                updated_at=now,
            )
            saved = self._register.save_site(website)
            return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "replaced": True, "website": saved.as_dict()}
        website = PublishedWebsite(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            website_id="ws-" + uuid.uuid4().hex[:12],
            directory=directory,
            name=name,
            description=description,
            scheme_id=scheme.scheme_id,
            scheme_name=scheme.name,
            topics=topics,
            auto_launch_preview=auto_launch,
            include_graphics=include_graphics,
            activity_layouts=activity_layouts,
            tracking_layouts=tracking_layouts,
            include_reports=include_reports,
            report_ids=report_ids,
            revision=1,
            page_count=len(files),
            files=files,
            published_by=actor_id,
            published_at=now,
            created_at=now,
            updated_at=now,
        )
        saved = self._register.save_site(website)
        return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "replaced": False, "website": saved.as_dict()}

    def update(
        self,
        context: Any,
        auth_context: Any,
        website_id: str,
        payload: Mapping[str, Any],
        *,
        actor_id: str,
    ) -> dict[str, Any]:
        if not isinstance(payload, Mapping):
            raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "not_object"})
        if not payload:
            raise ProjectWebsiteError("WEBSITE_CHANGES_REQUIRED", {"website_id": website_id})
        unknown = sorted(set(payload.keys()) - UPDATE_FIELDS)
        if unknown:
            raise ProjectWebsiteError("WEBSITE_FIELD_UNKNOWN", {"fields": unknown})
        changes = {key: value for key, value in payload.items() if key != "revision"}
        if not changes:
            raise ProjectWebsiteError("WEBSITE_NO_CHANGES", {"website_id": website_id})
        revision = _revision(payload.get("revision"))
        existing = self.site(context.tenant_id, context.project_id, website_id)
        if revision != existing.revision:
            raise ProjectWebsiteError(
                "WEBSITE_STALE_REVISION",
                {"expected": revision, "stored": existing.revision},
            )
        name = (
            _require_text(changes["name"], "INVALID_WEBSITE_NAME", limit=MAX_WEBSITE_NAME)
            if "name" in changes
            else existing.name
        )
        description = (
            _optional_text(changes["description"], "INVALID_WEBSITE_DESCRIPTION", limit=MAX_WEBSITE_DESCRIPTION)
            if "description" in changes
            else existing.description
        )
        topics = normalize_topics(changes["topics"]) if "topics" in changes else existing.topics
        include_graphics = (
            graphics_enabled(changes["include_graphics"])
            if "include_graphics" in changes
            else existing.include_graphics
        )
        # Printed p. 85 of 187 makes the tick the thing that carries the layouts, so an update that turns
        # it off drops the assignment in the same write rather than refusing a combination the dialog can
        # produce with one click. A create keeps the refusal: there the caller asserts both at once.
        dropping = "include_graphics" in changes and not include_graphics
        activity_layouts = (
            ()
            if dropping
            else normalize_layout_selection(changes["activity_layouts"], field="activity_layouts")
            if "activity_layouts" in changes
            else existing.activity_layouts
        )
        tracking_layouts = (
            ()
            if dropping
            else normalize_layout_selection(changes["tracking_layouts"], field="tracking_layouts")
            if "tracking_layouts" in changes
            else existing.tracking_layouts
        )
        include_reports = (
            reports_enabled(changes["include_reports"])
            if "include_reports" in changes
            else existing.include_reports
        )
        dropping_reports = "include_reports" in changes and not include_reports
        report_ids = (
            ()
            if dropping_reports
            else normalize_layout_selection(changes["report_ids"], field="report_ids")
            if "report_ids" in changes
            else existing.report_ids
        )
        auto_launch = (
            _bool(changes["auto_launch_preview"], "INVALID_WEBSITE_AUTO_LAUNCH")
            if "auto_launch_preview" in changes
            else existing.auto_launch_preview
        )
        scheme_id = existing.scheme_id
        if "scheme_id" in changes:
            if not isinstance(changes["scheme_id"], str) or not changes["scheme_id"].strip():
                raise ProjectWebsiteError("WEBSITE_SCHEME_NOT_FOUND", {"scheme_id": changes["scheme_id"]})
            scheme_id = changes["scheme_id"].strip()
        scheme = self._scheme_or_default(context.tenant_id, scheme_id)

        snapshot = self._snapshot_source(context, auth_context)
        if snapshot.project_id != context.project_id:
            raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "snapshot_scope"})
        now = _now_iso(self._clock)
        layouts = self._graphics_layouts(
            context,
            auth_context,
            include=include_graphics,
            activity_layouts=activity_layouts,
            tracking_layouts=tracking_layouts,
        )
        selected_reports = self._selected_reports(
            context,
            auth_context,
            include=include_reports,
            report_ids=report_ids,
        )
        files = render_project_website(
            snapshot,
            name=name,
            description=description,
            scheme=scheme,
            topics=topics,
            published_at=now,
            published_by=actor_id,
            layouts=layouts,
            reports=selected_reports,
        )
        updated = PublishedWebsite(
            tenant_id=existing.tenant_id,
            project_id=existing.project_id,
            website_id=existing.website_id,
            directory=existing.directory,
            name=name,
            description=description,
            scheme_id=scheme.scheme_id,
            scheme_name=scheme.name,
            topics=topics,
            auto_launch_preview=auto_launch,
            include_graphics=include_graphics,
            activity_layouts=activity_layouts,
            tracking_layouts=tracking_layouts,
            include_reports=include_reports,
            report_ids=report_ids,
            revision=existing.revision + 1,
            page_count=len(files),
            files=files,
            published_by=actor_id,
            published_at=now,
            created_at=existing.created_at,
            updated_at=now,
        )
        saved = self._register.save_site(updated)
        return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "website": saved.as_dict()}

    def delete(
        self,
        context: Any,
        website_id: str,
        *,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        existing = self.site(context.tenant_id, context.project_id, website_id)
        if expected_revision is not None and expected_revision != existing.revision:
            raise ProjectWebsiteError(
                "WEBSITE_STALE_REVISION",
                {"expected": expected_revision, "stored": existing.revision},
            )
        self._register.delete_site(context.tenant_id, context.project_id, website_id)
        return {"contract_version": P6_PROJECT_WEBSITE_CONTRACT, "deleted": website_id}

    def read_file(self, tenant_id: str, project_id: str, website_id: str, path: str) -> tuple[str, str]:
        site = self.site(tenant_id, project_id, website_id)
        cleaned = (path or "").strip().lstrip("/")
        if not cleaned:
            cleaned = "index.html"
        if ".." in cleaned.split("/") or "\\" in cleaned:
            raise ProjectWebsiteError("WEBSITE_FILE_NOT_FOUND", {"path": path})
        content = site.files.get(cleaned)
        if content is None:
            raise ProjectWebsiteError("WEBSITE_FILE_NOT_FOUND", {"path": path})
        return cleaned, content


__all__ = [
    "DEFAULT_SCHEME_ID",
    "DEFAULT_SCHEME_NAME",
    "InMemoryProjectWebsiteRegister",
    "P6_PROJECT_WEBSITE_CONTRACT",
    "ProjectWebsiteError",
    "ProjectWebsiteRegister",
    "ProjectWebsiteService",
    "PublishedWebsite",
    "WEBSITE_PRIVILEGE",
    "WEBSITE_SCHEME_FONTS",
    "WEBSITE_TOPICS",
    "WebsiteActivity",
    "WebsiteDocument",
    "WebsiteIssue",
    "WebsiteResource",
    "WebsiteRole",
    "WebsiteScheme",
    "GRAPHICS_FAMILIES",
    "LAYOUT_SNAPSHOT_FIELDS",
    "WebsiteLayout",
    "WebsiteLayouts",
    "WebsiteLayoutSource",
    "WebsiteSnapshot",
    "WebsiteSnapshotSource",
    "WebsiteWbs",
    "default_scheme",
    "graphics_enabled",
    "reports_enabled",
    "normalize_layout_selection",
    "normalize_topics",
    "render_project_website",
    "validate_directory",
]
