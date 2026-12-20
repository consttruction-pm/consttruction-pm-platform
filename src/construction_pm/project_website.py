r"""Project Web Site Publisher (PUB-001) — Help v26 Ch.10, printed pp.1-5 of 5 (PDF 419-423).

Help describes a publisher that writes a project plan to a static HTML site:

* "you can publish project plans in HTML format using the Project Web Site Publisher"
  (G57535-02 Ch.10, printed "Page 1 of 5", `pages.txt:23151`);
* "You can use the default Web site template, or 'scheme,' to build your project Web site. You can
  customize the existing scheme or create your own, adding or changing graphics, fonts, and colors."
  (printed p.1 of 5, `pages.txt:23171`);
* the Publish procedure walks General (Web Site Name, Web Site Description, Publish Directory, Edit
  Scheme), Topics (activity detail sections; "If you clear all checkboxes, then the General activity
  information option is automatically selected", printed p.3 of 5), Graphics and Reports, then
  Publish with the warning "If the folder you selected contains older Web site files or other files,
  a message warns you that those files will be deleted. Choose Yes to continue or No to cancel."
  (printed p.3 of 5, `pages.txt:23263`);
* Save As replaces a scheme when the existing name is typed, or creates a separate scheme under a new
  name (printed p.4 of 5, `pages.txt:23327`), and Delete removes the scheme selected in the Scheme
  field (printed p.5 of 5, `pages.txt:23383`).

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
  are the scheme's splash text, accent/background colours and font family; Help's per-element
  drag-and-drop customizer (printed p.4 of 5) is not built and the window says so.
* **Navigation.** The published site carries the WBS, Activities (with a page per activity whose
  sections follow the Topics selection), Resources, Roles, Work Products and Documents, and Issues —
  the navigation Help lists on printed pp.1-2 of 5. Activity-code navigation, the Graphics tab
  (activity/tracking layout snapshots) and the Reports tab are not built in this unit; they are
  recorded as the row's remaining gaps rather than painted as dead controls.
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
_NOT_FOUND = frozenset({"WEBSITE_NOT_FOUND", "WEBSITE_FILE_NOT_FOUND", "WEBSITE_SCHEME_NOT_FOUND"})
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
        "auto_launch_preview",
        "overwrite",
    }
)
UPDATE_FIELDS = frozenset(
    {"name", "description", "scheme_id", "topics", "auto_launch_preview", "revision"}
)
SCHEME_FIELDS = frozenset(
    {"name", "splash_text", "accent_color", "background_color", "font_family"}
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
class WebsiteScheme:
    tenant_id: str
    scheme_id: str
    name: str
    splash_text: str = DEFAULT_SCHEME_SPLASH
    accent_color: str = DEFAULT_ACCENT
    background_color: str = DEFAULT_BACKGROUND
    font_family: str = DEFAULT_FONT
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
        "</style>\n</head>\n<body>\n"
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
        "</ul>"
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
    ) -> None:
        self._register = register
        self._snapshot_source = snapshot_source
        self._clock = clock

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
            "fonts": list(WEBSITE_SCHEME_FONTS),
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
        files = render_project_website(
            snapshot,
            name=name,
            description=description,
            scheme=scheme,
            topics=topics,
            published_at=now,
            published_by=actor_id,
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
        files = render_project_website(
            snapshot,
            name=name,
            description=description,
            scheme=scheme,
            topics=topics,
            published_at=now,
            published_by=actor_id,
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
    "WebsiteSnapshot",
    "WebsiteSnapshotSource",
    "WebsiteWbs",
    "default_scheme",
    "normalize_topics",
    "render_project_website",
    "validate_directory",
]
