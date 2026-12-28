"""Storage for the Project Web Site Publisher (PUB-001).

Two relations: ``p6_project_website`` keeps one published site per project publish directory
(the rendered HTML files live on the row, so deleting the row deletes only that site's files), and
``p6_project_website_scheme`` keeps the tenant's site templates (Help's "scheme", G57535-02 Ch.10
printed p.1 of 5).

The DDL text uses only TEXT and INTEGER, valid in both SQLite and PostgreSQL, so the preview and
the deployed table cannot drift into two dialects. Like the Job Services register (TOOLS-004), the
SQLite twin creates its relations in its constructor while the Postgres twin defers DDL to
migration step 68, because boot on the deployed runtime must stay DDL-free.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Sequence

from .project_website import (
    ELEMENT_FIELDS,
    ELEMENT_TABS,
    P6_PROJECT_WEBSITE_CONTRACT,
    SchemeElementStyle,
    WEBSITE_SCHEME_ELEMENTS,
    ProjectWebsiteError,
    PublishedWebsite,
    WebsiteScheme,
)

PROJECT_WEBSITE_TABLES = ("p6_project_website", "p6_project_website_scheme")

SITE_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "website_id",
    "directory",
    "name",
    "description",
    "scheme_id",
    "scheme_name",
    "topics_json",
    "auto_launch_preview",
    "include_graphics",
    "activity_layouts_json",
    "tracking_layouts_json",
    "include_reports",
    "report_ids_json",
    "revision",
    "page_count",
    "files_json",
    "published_by",
    "published_at",
    "created_at",
    "updated_at",
    "contract_version",
)

SCHEME_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "scheme_id",
    "name",
    "splash_text",
    "accent_color",
    "background_color",
    "font_family",
    "elements_json",
    "is_default",
    "revision",
    "created_at",
    "updated_at",
    "contract_version",
)

_SITE_DDL = """CREATE TABLE IF NOT EXISTS p6_project_website (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    website_id TEXT NOT NULL,
    directory TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    scheme_id TEXT NOT NULL,
    scheme_name TEXT NOT NULL,
    topics_json TEXT NOT NULL DEFAULT '["general"]',
    auto_launch_preview INTEGER NOT NULL DEFAULT 0,
    include_graphics INTEGER NOT NULL DEFAULT 0,
    activity_layouts_json TEXT NOT NULL DEFAULT '[]',
    tracking_layouts_json TEXT NOT NULL DEFAULT '[]',
    include_reports INTEGER NOT NULL DEFAULT 0,
    report_ids_json TEXT NOT NULL DEFAULT '[]',
    revision INTEGER NOT NULL DEFAULT 1,
    page_count INTEGER NOT NULL DEFAULT 0,
    files_json TEXT NOT NULL DEFAULT '{}',
    published_by TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, website_id),
    UNIQUE (tenant_id, project_id, directory)
)"""

_SCHEME_DDL = """CREATE TABLE IF NOT EXISTS p6_project_website_scheme (
    tenant_id TEXT NOT NULL,
    scheme_id TEXT NOT NULL,
    name TEXT NOT NULL,
    splash_text TEXT NOT NULL DEFAULT '',
    accent_color TEXT NOT NULL DEFAULT '#1f5f8b',
    background_color TEXT NOT NULL DEFAULT '#ffffff',
    font_family TEXT NOT NULL DEFAULT 'sans',
    elements_json TEXT NOT NULL DEFAULT '{}',
    is_default INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT,
    updated_at TEXT,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, scheme_id)
)"""

_SITE_SELECT = "SELECT " + ", ".join(SITE_COLUMNS) + " FROM p6_project_website WHERE "
_SCHEME_SELECT = "SELECT " + ", ".join(SCHEME_COLUMNS) + " FROM p6_project_website_scheme WHERE "


def _insert_sql(table: str, columns: tuple[str, ...], placeholder: str, key: str) -> str:
    key_columns = {part.strip() for part in key.split(",")}
    mutable = [column for column in columns if column not in key_columns]
    set_clause = ", ".join(f"{column}=excluded.{column}" for column in mutable)
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
        f"({', '.join([placeholder] * len(columns))}) "
        f"ON CONFLICT({key}) DO UPDATE SET {set_clause}"
    )


def _site_values(site: PublishedWebsite) -> tuple[Any, ...]:
    return (
        site.tenant_id,
        site.project_id,
        site.website_id,
        site.directory,
        site.name,
        site.description,
        site.scheme_id,
        site.scheme_name,
        json.dumps(list(site.topics), ensure_ascii=False),
        1 if site.auto_launch_preview else 0,
        1 if site.include_graphics else 0,
        json.dumps(list(site.activity_layouts), ensure_ascii=False),
        json.dumps(list(site.tracking_layouts), ensure_ascii=False),
        1 if site.include_reports else 0,
        json.dumps(list(site.report_ids), ensure_ascii=False),
        site.revision,
        site.page_count,
        json.dumps(dict(site.files), ensure_ascii=False),
        site.published_by,
        site.published_at,
        site.created_at,
        site.updated_at,
        P6_PROJECT_WEBSITE_CONTRACT,
    )


def _site_from_row(row: Sequence[Any]) -> PublishedWebsite:
    data = dict(zip(SITE_COLUMNS, row))
    topics = json.loads(str(data["topics_json"] or "[]"))
    files = json.loads(str(data["files_json"] or "{}"))
    if not isinstance(files, dict):
        raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "files_shape"})
    # A row written before step 71 answers NULL for the three columns, which is the unticked tab: no
    # graphics, no assignment, and the same site it rendered the day it was published.
    graphics = str(data.get("include_graphics") or "0").strip().lower() in {"1", "true", "yes"}
    activity_layouts = json.loads(str(data.get("activity_layouts_json") or "[]"))
    tracking_layouts = json.loads(str(data.get("tracking_layouts_json") or "[]"))
    if not isinstance(activity_layouts, list) or not isinstance(tracking_layouts, list):
        raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "layouts_shape"})
    reports = str(data.get("include_reports") or "0").strip().lower() in {"1", "true", "yes"}
    report_ids = json.loads(str(data.get("report_ids_json") or "[]"))
    if not isinstance(report_ids, list):
        raise ProjectWebsiteError("WEBSITE_BODY_INVALID", {"reason": "reports_shape"})
    return PublishedWebsite(
        tenant_id=str(data["tenant_id"]),
        project_id=str(data["project_id"]),
        website_id=str(data["website_id"]),
        directory=str(data["directory"]),
        name=str(data["name"]),
        description=str(data["description"] or ""),
        scheme_id=str(data["scheme_id"]),
        scheme_name=str(data["scheme_name"]),
        topics=tuple(str(topic) for topic in topics),
        auto_launch_preview=str(data["auto_launch_preview"]).strip().lower() in {"1", "true", "yes"},
        include_graphics=graphics,
        activity_layouts=tuple(str(entry) for entry in activity_layouts),
        tracking_layouts=tuple(str(entry) for entry in tracking_layouts),
        include_reports=reports,
        report_ids=tuple(str(entry) for entry in report_ids),
        revision=int(data["revision"]),
        page_count=int(data["page_count"]),
        files={str(key): str(value) for key, value in files.items()},
        published_by=str(data["published_by"] or ""),
        published_at=str(data["published_at"]),
        created_at=None if data["created_at"] in (None, "") else str(data["created_at"]),
        updated_at=None if data["updated_at"] in (None, "") else str(data["updated_at"]),
    )


def _scheme_values(scheme: WebsiteScheme) -> tuple[Any, ...]:
    return (
        scheme.tenant_id,
        scheme.scheme_id,
        scheme.name,
        scheme.splash_text,
        scheme.accent_color,
        scheme.background_color,
        scheme.font_family,
        json.dumps(
            {name: style.as_dict() for name, style in scheme.elements.items()},
            ensure_ascii=False,
            sort_keys=True,
        ),
        1 if scheme.is_default else 0,
        scheme.revision,
        scheme.created_at,
        scheme.updated_at,
        P6_PROJECT_WEBSITE_CONTRACT,
    )


def _scheme_elements_from_row(value: Any) -> dict[str, SchemeElementStyle]:
    """The element map a stored row carries, empty for a row written before migration step 74.

    A row whose JSON has gone unreadable is not a licence to invent styles: the scheme renders as though
    nobody customized anything, which is what the row's own columns say.
    """

    if value in (None, ""):
        return {}
    try:
        raw = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    styles: dict[str, SchemeElementStyle] = {}
    for name, entry in raw.items():
        if name not in ELEMENT_TABS or not isinstance(entry, dict):
            continue
        fields = {key: entry.get(key) for key in ELEMENT_FIELDS}
        if any(item is not None for item in fields.values()):
            styles[name] = SchemeElementStyle(**fields)
    return {name: styles[name] for name, _, _ in WEBSITE_SCHEME_ELEMENTS if name in styles}


def _scheme_from_row(row: Sequence[Any]) -> WebsiteScheme:
    data = dict(zip(SCHEME_COLUMNS, row))
    return WebsiteScheme(
        tenant_id=str(data["tenant_id"]),
        scheme_id=str(data["scheme_id"]),
        name=str(data["name"]),
        splash_text=str(data["splash_text"] or ""),
        accent_color=str(data["accent_color"]),
        background_color=str(data["background_color"]),
        font_family=str(data["font_family"]),
        elements=_scheme_elements_from_row(data.get("elements_json")),
        is_default=str(data["is_default"]).strip().lower() in {"1", "true", "yes"},
        revision=int(data["revision"]),
        created_at=None if data["created_at"] in (None, "") else str(data["created_at"]),
        updated_at=None if data["updated_at"] in (None, "") else str(data["updated_at"]),
    )


class _RegisterBase:
    placeholder = "?"
    connection: Any

    def _commit(self) -> None:
        if isinstance(self.connection, sqlite3.Connection):
            self.connection.commit()

    def _fetchall(self, sql: str, params: tuple[Any, ...]) -> list[Any]:
        return list(self.connection.execute(sql, params).fetchall())

    def _fetchone(self, sql: str, params: tuple[Any, ...]) -> Any:
        return self.connection.execute(sql, params).fetchone()

    def list_sites(self, tenant_id: str, project_id: str) -> tuple[PublishedWebsite, ...]:
        p = self.placeholder
        rows = self._fetchall(
            _SITE_SELECT + f"tenant_id={p} AND project_id={p} ORDER BY directory, website_id",
            (tenant_id, project_id),
        )
        return tuple(_site_from_row(row) for row in rows)

    def get_site(self, tenant_id: str, project_id: str, website_id: str) -> PublishedWebsite | None:
        p = self.placeholder
        row = self._fetchone(
            _SITE_SELECT + f"tenant_id={p} AND project_id={p} AND website_id={p}",
            (tenant_id, project_id, website_id),
        )
        return None if row is None else _site_from_row(row)

    def find_by_directory(self, tenant_id: str, project_id: str, directory: str) -> PublishedWebsite | None:
        p = self.placeholder
        row = self._fetchone(
            _SITE_SELECT + f"tenant_id={p} AND project_id={p} AND lower(directory)=lower({p})",
            (tenant_id, project_id, directory),
        )
        return None if row is None else _site_from_row(row)

    def save_site(self, website: PublishedWebsite) -> PublishedWebsite:
        sql = _insert_sql(
            "p6_project_website", SITE_COLUMNS, self.placeholder, "tenant_id, website_id"
        )
        self.connection.execute(sql, _site_values(website))
        self._commit()
        return website

    def delete_site(self, tenant_id: str, project_id: str, website_id: str) -> None:
        p = self.placeholder
        self.connection.execute(
            f"DELETE FROM p6_project_website WHERE tenant_id={p} AND project_id={p} AND website_id={p}",
            (tenant_id, project_id, website_id),
        )
        self._commit()

    def list_schemes(self, tenant_id: str) -> tuple[WebsiteScheme, ...]:
        p = self.placeholder
        rows = self._fetchall(
            _SCHEME_SELECT + f"tenant_id={p} ORDER BY is_default DESC, lower(name)",
            (tenant_id,),
        )
        return tuple(_scheme_from_row(row) for row in rows)

    def get_scheme(self, tenant_id: str, scheme_id: str) -> WebsiteScheme | None:
        p = self.placeholder
        row = self._fetchone(
            _SCHEME_SELECT + f"tenant_id={p} AND scheme_id={p}", (tenant_id, scheme_id)
        )
        return None if row is None else _scheme_from_row(row)

    def find_scheme_by_name(self, tenant_id: str, name: str) -> WebsiteScheme | None:
        p = self.placeholder
        row = self._fetchone(
            _SCHEME_SELECT + f"tenant_id={p} AND lower(name)=lower({p})", (tenant_id, name.strip())
        )
        return None if row is None else _scheme_from_row(row)

    def save_scheme(self, scheme: WebsiteScheme) -> WebsiteScheme:
        sql = _insert_sql(
            "p6_project_website_scheme", SCHEME_COLUMNS, self.placeholder, "tenant_id, scheme_id"
        )
        self.connection.execute(sql, _scheme_values(scheme))
        self._commit()
        return scheme

    def delete_scheme(self, tenant_id: str, scheme_id: str) -> None:
        p = self.placeholder
        self.connection.execute(
            f"DELETE FROM p6_project_website_scheme WHERE tenant_id={p} AND scheme_id={p}",
            (tenant_id, scheme_id),
        )
        self._commit()


class SqliteProjectWebsiteRegister(_RegisterBase):
    """Both relations over one SQLite connection (preview runtime, tests, stdio connector)."""

    placeholder = "?"

    def __init__(self, connection: Any) -> None:
        self.connection = connection
        self.connection.execute(_SITE_DDL)
        self.connection.execute(_SCHEME_DDL)
        self._commit()


class PostgresProjectWebsiteRegister(_RegisterBase):
    """Both relations on a deployed Postgres database; migration step 68 calls :meth:`initialize`."""

    placeholder = "%s"
    _SCHEMA_LOCK = "cubi-project-website-schema-v1"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (self._SCHEMA_LOCK,)
        )
        self.connection.execute(_SITE_DDL)
        self.connection.execute(_SCHEME_DDL)


__all__ = [
    "PROJECT_WEBSITE_TABLES",
    "PostgresProjectWebsiteRegister",
    "SCHEME_COLUMNS",
    "SITE_COLUMNS",
    "SqliteProjectWebsiteRegister",
]
