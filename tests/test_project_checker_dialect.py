"""The 22 Project Checker rules stay written once, in SQLite, and are answered by Postgres too.

``src/construction_pm/project_checker.py`` authors its statements in SQLite's dialect because that is
the engine the dialog has always run against, and ``catalogue`` shows the client exactly that text.
The deployed runtime answers with psycopg, where three of those conveniences are errors rather than
differences: ``||`` refuses to coerce an integer to text, ``group_concat`` does not exist, and ``:name``
binds are not the pyformat style psycopg parses. ``src/construction_pm/project_checker_sql.py`` is the
one module that knows any of it, and this file pins both halves of the bargain -- that the SQLite
statement is untouched, and that the Postgres rendering is a statement Postgres can plan -- because a
rule added tomorrow must arrive already translated rather than reopening the gap.

The live half (that a rendered statement really plans, with the same rows as the SQLite one) is
``tests/integration/test_postgres_project_checker_live.py``; what is provable offline is the shape of
the rewrite, including the negative controls: that these assertions can actually fail.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime

import pytest

from construction_pm.project_checker import CHECKS, build_report
from construction_pm.project_checker_sql import (
    POSTGRES,
    SQLITE,
    _concat_positions,
    _literal_mask,
    _needs_text_cast,
    _operand_after,
    _operand_before,
    dialect_of,
    list_tables,
    render_statement,
)
from construction_pm.project_checker_persistence import (
    PostgresProjectCheckerRunStore,
    SQLiteProjectCheckerRunStore,
)

_BIND = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")
_PYFORMAT = re.compile(r"%\(([A-Za-z_][A-Za-z0-9_]*)\)s")


def _postgres(check_id: str) -> str:
    check = next(entry for entry in CHECKS if entry.check_id == check_id)
    return render_statement(check.sql, dialect=POSTGRES)


def _documented(check_id: str) -> str:
    return next(entry for entry in CHECKS if entry.check_id == check_id).sql


# --------------------------------------------------------------------------- #
# what each engine receives                                                    #
# --------------------------------------------------------------------------- #


def test_the_sqlite_engine_receives_the_documented_statement_verbatim() -> None:
    # Nothing in the rewrite may leak into the preview path: the text a reader sees in ``catalogue``
    # is the text SQLite runs, so a rendered-vs-documented difference here is a silent contract change.
    for check in CHECKS:
        assert render_statement(check.sql, dialect=SQLITE) == check.sql, check.check_id


def test_no_postgres_rendering_keeps_a_sqlite_only_construct() -> None:
    for check in CHECKS:
        rendered = render_statement(check.sql, dialect=POSTGRES)
        assert "group_concat" not in rendered.lower(), check.check_id
        assert "?" not in rendered, check.check_id
        assert not _BIND.search(rendered), check.check_id
        assert "sqlite_master" not in rendered, check.check_id


def test_the_rendering_is_idempotent() -> None:
    # A rule that arrives later must not depend on whether it was already translated once: rendering
    # the output again changes nothing, so no half-rewritten statement can reach the engine.
    for check in CHECKS:
        once = render_statement(check.sql, dialect=POSTGRES)
        assert render_statement(once, dialect=POSTGRES) == once, check.check_id


def test_the_bind_names_survive_the_rewrite() -> None:
    # The caller passes {"tenant": ..., "project": ...} for both engines. A renamed or dropped bind is
    # a runtime error on the deployed engine only, so it is pinned here against the documented text.
    for check in CHECKS:
        documented = set(_BIND.findall(check.sql))
        rendered = set(_PYFORMAT.findall(render_statement(check.sql, dialect=POSTGRES)))
        assert documented == rendered <= {"tenant", "project"}, check.check_id


# --------------------------------------------------------------------------- #
# concatenation                                                                #
# --------------------------------------------------------------------------- #


def test_every_concatenated_operand_reaches_postgres_as_text() -> None:
    def unchecked_operands(sql: str) -> list[str]:
        mask = _literal_mask(sql)
        offenders: list[str] = []
        for position in _concat_positions(sql, mask):
            for span in (
                _operand_before(sql, position, mask),
                _operand_after(sql, position + 2, mask),
            ):
                if span is not None and _needs_text_cast(sql[slice(*span)]):
                    offenders.append(sql[slice(*span)])
        return offenders

    chained = [check.check_id for check in CHECKS if "||" in check.sql]
    assert len(chained) == 21, chained  # negative control: the pin has 21 rules to fail
    for check in CHECKS:
        assert not unchecked_operands(render_statement(check.sql, dialect=POSTGRES)), check.check_id
    # And the same measurement over the documented text must be red, or this file proves nothing.
    assert sorted(unchecked_operands(_documented("UK-04"))) == ["COUNT(*)"]


def test_a_function_call_operand_is_cast_whole_not_from_its_last_word() -> None:
    assert _postgres("UK-04").startswith(
        "SELECT r.code AS subject, CAST(COUNT(*) AS TEXT) || ' resources with the same code'"
    )
    assert "COUNT(CAST(* AS TEXT)" not in _postgres("UK-04")


def test_a_string_literal_is_never_rewritten() -> None:
    rendered = render_statement(
        "SELECT 'a || b' AS s, c || ':' || d FROM t WHERE x = ':tenant'",
        dialect=POSTGRES,
    )
    assert rendered == (
        "SELECT 'a || b' AS s, CAST(c AS TEXT) || ':' || CAST(d AS TEXT) FROM t"
        " WHERE x = ':tenant'"
    )


def test_an_operand_already_cast_to_text_is_left_alone() -> None:
    rendered = render_statement("SELECT CAST(a AS TEXT) || b FROM t", dialect=POSTGRES)
    assert rendered == "SELECT CAST(a AS TEXT) || CAST(b AS TEXT) FROM t"


def test_a_parenthesised_subquery_operand_is_cast_whole() -> None:
    rendered = render_statement(
        "SELECT (SELECT COUNT(*) FROM other) || ' rows' AS detail FROM t", dialect=POSTGRES
    )
    assert rendered == "SELECT CAST((SELECT COUNT(*) FROM other) AS TEXT) || ' rows' AS detail FROM t"


def test_a_nested_call_inside_a_concatenation_keeps_its_own_arguments() -> None:
    rendered = render_statement("SELECT COALESCE(a, '-') || ' (' || b || ')' FROM t", dialect=POSTGRES)
    assert rendered == (
        "SELECT CAST(COALESCE(a, '-') AS TEXT) || ' (' || CAST(b AS TEXT) || ')' FROM t"
    )


# --------------------------------------------------------------------------- #
# aggregates                                                                   #
# --------------------------------------------------------------------------- #


def test_group_concat_becomes_string_agg_over_text() -> None:
    assert (
        "(SELECT string_agg(DISTINCT CAST(o.project_id AS TEXT), ',')" in _postgres("BR-01")
    ), _postgres("BR-01")
    assert "string_agg(CAST(aw.wbs_id AS TEXT), ',')" in _postgres("UK-05"), _postgres("UK-05")


def test_unbalanced_parentheses_are_an_error_rather_than_a_silent_rewrite() -> None:
    with pytest.raises(ValueError, match="unbalanced"):
        render_statement("SELECT group_concat(x FROM t", dialect=POSTGRES)


# --------------------------------------------------------------------------- #
# the catalog and the engine decision                                          #
# --------------------------------------------------------------------------- #


def test_dialect_of_trusts_only_a_real_sqlite_handle() -> None:
    # CB-15 is the reason: the deployed runtime hands over a request-scoped proxy, and a store that
    # guessed "SQLite" from a duck-typed ``execute`` would run a PRAGMA and take every route down.
    class _Proxy:
        def execute(self, sql, params=()):  # noqa: ANN001, ANN201
            raise AssertionError("the proxy must not be asked in this test")

    connection = sqlite3.connect(":memory:")
    try:
        assert dialect_of(connection) == SQLITE
    finally:
        connection.close()
    assert dialect_of(_Proxy()) == POSTGRES


def test_the_sqlite_catalog_lists_tables_and_views() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE activity_master (tenant_id TEXT)")
        connection.execute("CREATE VIEW project_registry AS SELECT 1")
        assert {"activity_master", "project_registry"} <= list_tables(connection)
    finally:
        connection.close()


def test_the_postgres_catalog_asks_its_own_catalog() -> None:
    asked: list[str] = []

    class _Connection:
        def execute(self, sql, params=()):  # noqa: ANN001, ANN001
            asked.append(sql)
            return _Rows([("activity_master",), ("project_lifecycle_projects",)])

    assert list_tables(_Connection()) == {"activity_master", "project_lifecycle_projects"}
    assert len(asked) == 1
    assert "information_schema.tables" in asked[0]
    assert "current_schema()" in asked[0]
    assert "sqlite_master" not in asked[0]


def test_a_sqlite_connection_can_be_asked_for_the_other_catalog() -> None:
    # ``dialect=`` is the seam the service uses to keep one engine decision per connection; it must
    # not be bypassed by the isinstance test when the caller has already decided.
    class _Rows:
        def __init__(self, rows):  # noqa: ANN001
            self._rows = rows

        def fetchall(self):
            return self._rows

    asked: list[str] = []

    class _Connection:
        def execute(self, sql, params=()):  # noqa: ANN001
            asked.append(sql)
            return _Rows([("p6_baseline",)])

    assert list_tables(_Connection(), dialect=POSTGRES) == {"p6_baseline"}
    assert "information_schema.tables" in asked[0]


def test_the_two_stores_come_from_one_schema_definition() -> None:
    # A report written on Postgres has to read back through the SQLite store and the other way round,
    # which only holds while both stores build the same relation. Migration step 63 emits this DDL, so
    # the text is part of the contract rather than an implementation detail of either class -- and the
    # two lines that differ are exactly what the step must not inherit from the SQLite store: the
    # constructor's PRAGMA and its commit.
    postgres = _record(PostgresProjectCheckerRunStore, initialize=True)
    sqlite = _record(SQLiteProjectCheckerRunStore, initialize=True)
    assert [line for line in sqlite if not _is_pragma_or_commit(line)] == postgres
    assert any("PRAGMA" in line for line in sqlite), sqlite
    assert "COMMIT" in sqlite, sqlite
    assert not any(_is_pragma_or_commit(line) for line in postgres), postgres


def _is_pragma_or_commit(statement: str) -> bool:
    return statement.strip().upper().startswith(("PRAGMA", "COMMIT"))


def _record(store_cls, *, initialize: bool = False) -> list[str]:  # noqa: ANN001
    statements: list[str] = []

    class _Connection:
        def execute(self, sql, params=()):  # noqa: ANN001
            statements.append(sql)
            return _Rows([])

        def commit(self) -> None:
            statements.append("COMMIT")

        def close(self) -> None:
            pass

    store = store_cls(_Connection())
    if initialize:
        store.initialize()
    return statements


class _Rows:
    def __init__(self, rows):  # noqa: ANN001
        self._rows = list(rows)

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


def test_the_scanned_activity_count_asks_in_the_deployed_engine_binds() -> None:
    """The 22 rules are rendered per engine; the one hand-built statement has to follow suit.

    ``?`` is invisible to psycopg, which counts its own ``%s`` markers and refuses a query it sees as
    carrying no placeholders, so the scanned-activity count -- written inline rather than as a
    ``Check.sql`` -- was the last SQLite-only statement in a deployed run. This is the defect
    ``tests/integration/test_postgres_project_checker_live.py`` measured on a real server on
    2026-12-18; pinned here so it cannot return without a server to notice.
    """

    asked: list[tuple[str, tuple]] = []

    class _Connection:
        def execute(self, sql, params=()):  # noqa: ANN001
            statement = " ".join(sql.split())
            asked.append((statement, tuple(params)))
            if "information_schema.tables" in statement:
                return _Rows([("activity_master",)])
            if "COUNT(*) FROM activity_master" in statement:
                return _Rows([("3",)])
            return _Rows([])

    document = build_report(
        _Connection(),
        tenant_id="t-live",
        project_ids=["p-1", "p-2"],
        # No foreign-key rule reads ``activity_master`` alone, so the only statement this run is asked
        # to answer about activities is the count -- the claim under test, not a rule's rendering.
        groups=["foreign_key"],
        generated_at=datetime(2026, 12, 18, 9, 0, 0),
        dialect=POSTGRES,
    )
    assert document["totals"]["activities_scanned"] == 3, document["totals"]
    assert [entry for entry in asked if "COUNT(*) FROM activity_master" in entry[0]] == [
        (
            "SELECT COUNT(*) FROM activity_master WHERE tenant_id = %s AND project_id IN (%s,%s)",
            ("t-live", "p-1", "p-2"),
        )
    ], asked
    for statement, _ in asked:
        assert "?" not in statement, statement
        assert not _BIND.search(statement), statement

    # And the preview engine is still counted the way SQLite parses it.
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(
            "CREATE TABLE activity_master (tenant_id TEXT, project_id TEXT, activity_id TEXT)"
        )
        connection.executemany(
            "INSERT INTO activity_master VALUES (?, ?, ?)",
            [
                ("t", "p-1", "a-1"),
                ("t", "p-1", "a-2"),
                ("t", "p-2", "a-3"),
                ("t", "p-3", "a-4"),
            ],
        )
        preview = build_report(
            connection,
            tenant_id="t",
            project_ids=["p-1", "p-2"],
            groups=["foreign_key"],
            generated_at=datetime(2026, 12, 18, 9, 0, 0),
            dialect=SQLITE,
        )
        assert preview["totals"]["activities_scanned"] == 3, preview["totals"]
    finally:
        connection.close()
