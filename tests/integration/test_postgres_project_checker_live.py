"""Step 63's register, and all 22 checker rules, on a live PostgreSQL server.

``tests/test_project_checker_dialect.py`` pins the shape of the rewrite and
``tests/test_project_checker_postgres_store.py`` pins the store against a real engine behind a
bind-translating fake, but neither proves the claims the deployed ``check_compliance`` rests on. Only
Postgres does: that a rendered statement *plans* there (SQLite accepts a SELECT list Postgres rejects,
so a GROUP BY gap would surface only on the deployment), that the pyformat binds the checker passes as a
dict are the ones psycopg parses, and that a cited report written inside a request is server state on
the next connection rather than a row that vanishes with it. Before step 63 a deployed database had no
``project_checker_runs`` relation at all, so the register could not have existed even with the store
fixed; this file reproduces that absence and retires it.

Lives under ``tests/integration/test_postgres_*.py`` so the ``PostgreSQL Integration`` job selects it.
Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. All work happens in a schema created for
the run and dropped afterwards.
"""

from __future__ import annotations

import os
import sqlite3
import uuid

import pytest

from construction_pm.deployment.migrations import apply_migrations
from construction_pm.project_checker import CHECKS, CHECK_INDEX, run_check
from construction_pm.project_checker_sql import POSTGRES, SQLITE, list_tables, render_statement

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

_STEP_VERSION = 63
_TENANT = "tenant-live-63"
_PROJECT = "project-live-63"
_OTHER_PROJECT = "project-live-63-b"

#: The two rules the converged deployment cannot answer: ``p6_code_assignment``,
#: ``p6_code_definition`` and ``resources`` have no DDL in the ledger on either engine. They must be
#: filed as ``table_absent`` rather than crash, and if a later unit ships that schema this pin moves
#: with it -- a silent drop here is exactly what this file exists to catch.
_ABSENT_RULES = {"FK-05", "UK-04"}

#: The seeded violations, one per construct the rewrite exists for: ``string_agg`` over a
#: ``group_concat``, a bare ``||`` chain, and ``COUNT(*) || '…'``.
_SEEDED_RULES = ("BR-01", "BR-03", "UK-06")

# Only the columns these three rules read, so the SQLite side of the comparison is the same fact set
# rather than a second copy of the deployment.
_SQLITE_FIXTURE = """
CREATE TABLE p6_baseline (
  tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, baseline_id TEXT NOT NULL, name TEXT NOT NULL);
CREATE TABLE activity_master (
  tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, activity_id TEXT NOT NULL,
  actual_start TEXT, actual_finish TEXT);
CREATE TABLE project_lifecycle_projects (
  tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, name TEXT NOT NULL);
"""


def _seed(connection) -> None:  # noqa: ANN001
    """One project pair, three deliberate data problems, on the caller's engine."""

    for project in (_PROJECT, _OTHER_PROJECT):
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) VALUES (%s, %s, %s)"
            if _is_postgres(connection)
            else "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) VALUES (?, ?, ?)",
            (_TENANT, project, f"Live checker {project}"),
        )
    # BR-01: one baseline name used by two projects. UK-06: two baselines with the same name in one.
    for baseline_id, project in (("bl-a", _PROJECT), ("bl-b", _PROJECT), ("bl-c", _OTHER_PROJECT)):
        if _is_postgres(connection):
            connection.execute(
                "INSERT INTO p6_baseline (tenant_id, project_id, project_revision, baseline_id,"
                " name, baseline_type, source_revision, created_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (_TENANT, project, 7, baseline_id, "Design Baseline", "project", 7, "2026-12-01T09:00:00"),
            )
        else:
            connection.execute(
                "INSERT INTO p6_baseline (tenant_id, project_id, baseline_id, name)"
                " VALUES (?, ?, ?, ?)",
                (_TENANT, project, baseline_id, "Design Baseline"),
            )
    if _is_postgres(connection):
        connection.execute(
            "INSERT INTO activity_master (tenant_id, project_id, project_revision, activity_id,"
            " duration_value, duration_unit, record_revision, actual_start, actual_finish)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (_TENANT, _PROJECT, 7, "a-foundation", "10", "d", 1, "2026-01-10", "2026-01-05"),
        )
    else:
        connection.execute(
            "INSERT INTO activity_master (tenant_id, project_id, activity_id, actual_start, actual_finish)"
            " VALUES (?, ?, ?, ?, ?)",
            (_TENANT, _PROJECT, "a-foundation", "2026-01-10", "2026-01-05"),
        )
    if not _is_postgres(connection):
        # The psycopg handle is autocommit; the fixture one is not.
        connection.commit()


def _is_postgres(connection) -> bool:  # noqa: ANN001
    return not isinstance(connection, sqlite3.Connection)


def test_the_deployment_converges_the_register() -> None:
    import psycopg

    schema = f"cubi_step63_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        for relation in ("project_checker_runs", "project_checker_run_projects"):
            assert (
                connection.execute("SELECT to_regclass(%s)::text", (relation,)).fetchone()[0]
                == relation
            )

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'project_checker_runs' ORDER BY ordinal_position"
            ).fetchall()
        ]
        # The run key leads, and the payload plus its digest travel together: the register verifies a
        # report against its own content on read-back rather than trusting the field it hands out.
        assert columns[:2] == ["tenant_id", "run_id"], columns
        assert "digest" in columns and "payload" in columns
        assert "contract_version" in columns
        child = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'project_checker_run_projects' ORDER BY ordinal_position"
            ).fetchall()
        ]
        assert child == ["tenant_id", "run_id", "project_id"], child

        # An idle boot must not touch a register that already holds reports.
        assert apply_migrations(connection).applied == ()
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()


def test_every_rule_statement_plans_on_the_deployed_engine() -> None:
    import psycopg

    schema = f"cubi_step63_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        assert not apply_migrations(connection).failed
        _seed(connection)

        tables = list_tables(connection)
        assert {"activity_master", "p6_baseline", "project_lifecycle_projects"} <= tables

        refused: list[tuple[str, str]] = []
        executed = 0
        for check in CHECKS:
            if not set(check.requires) <= tables:
                continue
            try:
                # The exact call ``run_check`` makes on the deployment, including a dict of pyformat
                # binds: psycopg parses ``%(name)s`` and rejects ``:name``, so this is the bind claim.
                connection.execute(
                    render_statement(check.sql, dialect=POSTGRES),
                    {"tenant": _TENANT, "project": _PROJECT},
                ).fetchall()
            except Exception as exc:  # noqa: BLE001 - the point is to name every rule that failed
                refused.append((check.check_id, f"{type(exc).__name__}: {exc}"))
                connection.rollback()
            else:
                executed += 1
        assert refused == [], refused
        assert executed == len(CHECKS) - len(_ABSENT_RULES), executed

        # And the absent relations are filed, not fatal: a deployed checker that answered
        # ``table_absent`` for exactly these two is the honest 20-of-22 claim.
        for check in CHECKS:
            result = run_check(
                connection,
                check,
                tenant_id=_TENANT,
                project_ids=[_PROJECT],
                dialect=POSTGRES,
            )
            expected = "table_absent" if check.check_id in _ABSENT_RULES else "ran"
            assert result.status == expected, (check.check_id, result.status)
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()


def test_a_deployed_run_answers_like_the_preview_engine_and_stays_readable() -> None:
    import psycopg

    from construction_pm.backend_p0.models import BackendScope
    from construction_pm.project_checker import CONTRACT_VERSION, digest_of
    from construction_pm.project_checker_api import ProjectCheckerService, RunRequest
    from construction_pm.project_checker_persistence import PostgresProjectCheckerRunStore

    schema = f"cubi_step63_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    sqlite_connection = sqlite3.connect(":memory:")
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        assert not apply_migrations(connection).failed
        _seed(connection)

        sqlite_connection.executescript(_SQLITE_FIXTURE)
        _seed(sqlite_connection)

        # Same data, both engines, same findings. The one exception is BR-01's detail: it is an
        # aggregate with no ORDER BY on either engine, so which project is named first is not defined
        # by either -- compare the set it lists, and the subject and count it was found for.
        for check_id in _SEEDED_RULES:
            check = CHECK_INDEX[check_id]
            deployed = run_check(
                connection,
                check,
                tenant_id=_TENANT,
                project_ids=[_PROJECT, _OTHER_PROJECT],
                dialect=POSTGRES,
            )
            preview = run_check(
                sqlite_connection,
                check,
                tenant_id=_TENANT,
                project_ids=[_PROJECT, _OTHER_PROJECT],
                dialect=SQLITE,
            )
            assert deployed.status == preview.status == "ran", check_id
            assert deployed.violation_count == preview.violation_count > 0, (
                check_id,
                deployed.findings,
                preview.findings,
            )
            assert [finding.subject for finding in deployed.findings] == [
                finding.subject for finding in preview.findings
            ], check_id
            assert [finding.activity_id for finding in deployed.findings] == [
                finding.activity_id for finding in preview.findings
            ], check_id
            for deployed_finding, preview_finding in zip(deployed.findings, preview.findings):
                if check_id == "BR-01":
                    assert set(deployed_finding.detail.split(",")) == set(
                        preview_finding.detail.split(",")
                    ), check_id
                else:
                    assert deployed_finding.detail == preview_finding.detail, (
                        check_id,
                        deployed_finding.detail,
                        preview_finding.detail,
                    )

        service = ProjectCheckerService(
            connection=connection,
            store=PostgresProjectCheckerRunStore(connection),
        )
        assert service.dialect == POSTGRES
        answer = service.run(
            BackendScope(_TENANT, _PROJECT, 7),
            RunRequest(project_ids=(_PROJECT, _OTHER_PROJECT)),
            actor_user_id="u-live",
        )
        assert answer["stored"] is True
        assert answer["totals"]["violations"] >= 3, answer["totals"]
        # The scanned-activity count is the run's one hand-built statement, and it was the one that
        # refused to plan: psycopg counts ``%s`` markers, so a ``?`` made it a zero-placeholder query.
        assert answer["totals"]["activities_scanned"] == 1, answer["totals"]
        assert answer["totals"]["checks_not_run"] == len(_ABSENT_RULES), answer["totals"]
        assert answer["totals"]["checks_run"] == len(CHECKS) - len(_ABSENT_RULES)
        assert answer["register"]["actor_user_id"] == "u-live"
        assert answer["register"]["projects"] == (_PROJECT, _OTHER_PROJECT)
        # The dialog's own two reads, on the deployed engine: ``available_projects`` walks the registry
        # statement (a ``%(tenant)s`` bind plus the catalog), and ``dialog_row`` cites the register row
        # the run just wrote rather than re-deriving a summary.
        assert {row["project_id"] for row in service.available_projects(BackendScope(_TENANT, _PROJECT, 7))} == {
            _PROJECT,
            _OTHER_PROJECT,
        }
        row = service.dialog_row(BackendScope(_TENANT, _PROJECT, 7))
        assert row["last_run"]["run_id"] == answer["run_id"]
        assert row["runs_recorded"] == 1
        assert row["contract"] == CONTRACT_VERSION

        # Another connection, opened after the request ended, reads the same report back: the register
        # row is server state, and it still adds up to the digest beside it.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            read_back = PostgresProjectCheckerRunStore(reader).get(_TENANT, answer["run_id"])
            assert read_back is not None
            assert digest_of(read_back) == read_back["digest"]
            assert read_back["totals"] == answer["totals"]
            assert read_back["projects"] == [_PROJECT, _OTHER_PROJECT]
            assert [section["group"] for section in read_back["sections"]] == [
                section["group"] for section in answer["sections"]
            ]
            listed = PostgresProjectCheckerRunStore(reader).list(_TENANT, project_id=_OTHER_PROJECT)
            assert [row["run_id"] for row in listed] == [answer["run_id"]]
            assert (
                PostgresProjectCheckerRunStore(reader).find(_TENANT, answer["digest"])["run_id"]
                == answer["run_id"]
            )
            # A second tenant's reader sees nothing of this one's findings.
            assert PostgresProjectCheckerRunStore(reader).list("tenant-live-63-other") == ()
        finally:
            reader.close()

        # A re-run of the same state reaches the same digest, and the register cites the stored run
        # rather than doubling the row.
        again = service.find_by_digest(BackendScope(_TENANT, _PROJECT, 7), answer["digest"])
        assert again is not None
        assert again["run_id"] == answer["run_id"]
        assert connection.execute(
            "SELECT count(*) FROM project_checker_runs"
        ).fetchone()[0] == 1

        # Step-16 locking is conditional on the Supabase client roles, which a fresh server lacks; the
        # unconditional claim -- that the step, not the store, applies it -- is pinned offline.
        client_roles = [
            row[0]
            for row in connection.execute(
                "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
            ).fetchall()
        ]
        if client_roles:
            secured = {
                row[0]
                for row in connection.execute(
                    "SELECT c.relname FROM pg_class c"
                    " JOIN pg_namespace n ON n.oid = c.relnamespace"
                    " JOIN pg_policy p ON p.polrelid = c.oid"
                    " WHERE n.nspname = current_schema()"
                    " AND p.polname = 'cubi_block_direct_api_clients'"
                ).fetchall()
            }
            assert {"project_checker_runs", "project_checker_run_projects"} <= secured, secured
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
        sqlite_connection.close()
