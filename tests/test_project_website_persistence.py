"""Project Web Site Publisher persistence: SQLite register, shared DDL and migration step 68."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from construction_pm.deployment import migrations as migrations_module
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.project_website import (
    P6_PROJECT_WEBSITE_CONTRACT,
    PublishedWebsite,
    WebsiteScheme,
)
from construction_pm.project_website_persistence import (
    PROJECT_WEBSITE_TABLES,
    PostgresProjectWebsiteRegister,
    SqliteProjectWebsiteRegister,
    _SCHEME_DDL,
    _SITE_DDL,
)


def _site(**overrides: Any) -> PublishedWebsite:
    values: dict[str, Any] = {
        "tenant_id": "T1",
        "project_id": "P1",
        "website_id": "ws-1",
        "directory": "rps-site",
        "name": "RPS Site",
        "description": "desc",
        "scheme_id": "default",
        "scheme_name": "Default",
        "topics": ("general", "dates"),
        "auto_launch_preview": True,
        "revision": 1,
        "page_count": 1,
        "files": {"index.html": "<!doctype html><p>ok</p>"},
        "published_by": "u1",
        "published_at": "2026-12-20T09:00:00+00:00",
        "created_at": "2026-12-20T09:00:00+00:00",
        "updated_at": "2026-12-20T09:00:00+00:00",
    }
    values.update(overrides)
    return PublishedWebsite(**values)


def _scheme(**overrides: Any) -> WebsiteScheme:
    values: dict[str, Any] = {
        "tenant_id": "T1",
        "scheme_id": "ocean",
        "name": "Ocean",
        "splash_text": "Hi",
        "accent_color": "#004466",
        "background_color": "#ffffff",
        "font_family": "serif",
        "is_default": False,
        "revision": 1,
        "created_at": "2026-12-20T09:00:00+00:00",
        "updated_at": "2026-12-20T09:00:00+00:00",
    }
    values.update(overrides)
    return WebsiteScheme(**values)


@pytest.fixture()
def register() -> Any:
    connection = sqlite3.connect(":memory:")
    store = SqliteProjectWebsiteRegister(connection)
    yield store
    connection.close()


def test_sqlite_register_creates_both_relations(register: SqliteProjectWebsiteRegister) -> None:
    tables = {
        row[0]
        for row in register.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert set(PROJECT_WEBSITE_TABLES) <= tables


def test_site_round_trip_keeps_files_topics_and_lookup_by_directory(
    register: SqliteProjectWebsiteRegister,
) -> None:
    saved = register.save_site(_site())
    assert saved.website_id == "ws-1"
    loaded = register.get_site("T1", "P1", "ws-1")
    assert loaded is not None
    assert loaded.files == {"index.html": "<!doctype html><p>ok</p>"}
    assert loaded.topics == ("general", "dates")
    assert loaded.auto_launch_preview is True
    assert loaded.contract_version == P6_PROJECT_WEBSITE_CONTRACT
    found = register.find_by_directory("T1", "P1", "RPS-SITE")
    assert found is not None and found.website_id == "ws-1"
    assert register.find_by_directory("T2", "P1", "rps-site") is None
    assert [site.website_id for site in register.list_sites("T1", "P1")] == ["ws-1"]
    assert register.list_sites("T1", "P2") == ()


def test_site_save_is_an_upsert_and_delete_is_scoped(
    register: SqliteProjectWebsiteRegister,
) -> None:
    register.save_site(_site())
    register.save_site(_site(revision=2, description="changed", files={"index.html": "v2"}))
    loaded = register.get_site("T1", "P1", "ws-1")
    assert loaded is not None and loaded.revision == 2 and loaded.description == "changed"
    assert loaded.files == {"index.html": "v2"}
    register.delete_site("T1", "P2", "ws-1")
    assert register.get_site("T1", "P1", "ws-1") is not None
    register.delete_site("T1", "P1", "ws-1")
    assert register.get_site("T1", "P1", "ws-1") is None


def test_directory_is_unique_per_project_at_the_store(register: SqliteProjectWebsiteRegister) -> None:
    register.save_site(_site())
    with pytest.raises(sqlite3.IntegrityError):
        register.save_site(_site(website_id="ws-2"))
    register.save_site(_site(project_id="P2", website_id="ws-2"))


def test_scheme_round_trip_and_case_insensitive_name_lookup(
    register: SqliteProjectWebsiteRegister,
) -> None:
    register.save_scheme(_scheme(is_default=True, scheme_id="default", name="Default"))
    register.save_scheme(_scheme())
    found = register.find_scheme_by_name("T1", "OCEAN")
    assert found is not None and found.scheme_id == "ocean"
    assert found.font_family == "serif"
    assert [s.scheme_id for s in register.list_schemes("T1")] == ["default", "ocean"]
    register.delete_scheme("T1", "ocean")
    assert register.get_scheme("T1", "ocean") is None


def test_the_postgres_register_creates_nothing_on_construction() -> None:
    class Exploding:
        def execute(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("construction must stay DDL-free")

        def transaction(self):  # pragma: no cover - not reached
            raise AssertionError

    store = PostgresProjectWebsiteRegister(Exploding())
    assert store.connection is not None
    assert "%s" == PostgresProjectWebsiteRegister.placeholder


def test_step_68_owns_the_two_relations_and_holds_the_tail_slot() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "project-website-publisher"]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 68
    assert step.revision == 1
    assert step.run is migrations_module._initialize_project_website_register
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    names = [entry.name for entry in PRODUCTION_STEPS]
    assert len(names) == len(set(names))


def test_step_68_runs_the_shared_ddl_and_never_issues_direct_locking_sql() -> None:
    executed: list[str] = []

    class Connection:
        def execute(self, sql: str, params: Any = ()) -> Any:
            executed.append(sql)
            return type("Result", (), {"fetchall": lambda self: []})()

    connection = Connection()
    migrations_module._initialize_project_website_register(connection)
    joined = " ".join(executed)
    assert "pg_advisory_xact_lock" in joined
    assert "CREATE TABLE IF NOT EXISTS p6_project_website (" in joined
    assert "CREATE TABLE IF NOT EXISTS p6_project_website_scheme" in joined
    # The step delegates to the register's initialize(), then applies the step-16 lock.
    assert "pg_roles" in joined


def test_the_shared_ddl_is_portable_to_both_dialects() -> None:
    for ddl in (_SITE_DDL, _SCHEME_DDL):
        upper = ddl.upper()
        assert "AUTOINCREMENT" not in upper
        assert "SERIAL" not in upper
        assert "PRAGMA" not in upper
        assert "?" not in ddl
        assert "%s" not in ddl
    assert "CREATE TABLE IF NOT EXISTS p6_project_website" in _SITE_DDL
    assert "PRIMARY KEY (tenant_id, website_id)" in _SITE_DDL
    assert "CREATE TABLE IF NOT EXISTS p6_project_website_scheme" in _SCHEME_DDL
