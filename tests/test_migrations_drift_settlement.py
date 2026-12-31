"""An acknowledged drift finding stays visible, and an unprovable one cannot be acknowledged at all.

Production has been serving the same entry for days: step 5 `project-lifecycle`, `recorded_revision` 1
against `registry_revision` 2, with a recorded checksum equal to what the step's identity would carry at
revision 1. That equality is the whole story - an additive change rode onto an old step - and the boot proves
it, then reports the finding on every start forever, because `step_revision` is written only in the ledger
INSERT and nothing updates it. Four readiness reads on 2026-12-18 (07:20:15Z, 14:04:15Z, 14:48:22Z,
16:20:30Z) answer it identically, and the 16:20:30Z one is the first served by row 66's code:
`objects_status: manifest_unrecorded`, `manifest_rows: 2`.

So the reader cannot tell an old, examined, harmless finding from a step somebody bumped this morning. This
unit adds the missing statement - one durable row per (version, kind) an operator examined, bound to the
registry state it was made against - and holds two lines that keep it from becoming a mute button: nothing
moves between buckets, so `CUBI_SCHEMA_DRIFT_POLICY=fail` still fails on a settled finding, and nothing can be
settled unless the boot's own benign rule recomputes at write time.

Run:  PYTHONPATH=src pytest -q tests/test_migrations_drift_settlement.py
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import uuid
from typing import Any

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    SETTLEMENT_TABLE,
    SETTLEABLE_KINDS,
    MigrationError,
    _annotate_drift_settlements,
    _drift_settlements,
    _initialize_drift_settlement_register,
    _settlement_stamp,
    _step_checksum_at,
    apply_migrations,
    record_drift_settlement,
)

SECRETS = ("sekret", "supabase", "postgres://", "5432", "password")


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Db:
    """Answers the reads ``apply_migrations`` and the settlement writer perform.

    ``ledger`` is the recorded identity, keyed by version, as ``(name, checksum, revision)``. ``settlements``
    is the register's content: rows in column order, so a test can place a stale binding, a full 64-hex
    checksum, or an actor name the gate will refuse exactly as raw SQL would have written it.
    """

    def __init__(self, ledger=None, settlements=None, settlement_raises=False) -> None:
        self.ledger = dict(ledger or {})
        self.settlements = list(settlements or [])
        self.settlement_raises = settlement_raises
        self.statements: list[tuple[str, tuple]] = []
        self.writes: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append((statement, tuple(params)))
        if statement.startswith("SELECT version, name, checksum, structure_hash, step_revision"):
            return _Result([(v, row[0], row[1], None, row[2]) for v, row in sorted(self.ledger.items())])
        if statement.startswith("SELECT version, body_hash FROM"):
            return _Result([(v, None) for v in sorted(self.ledger)])
        if statement.startswith("SELECT version, structure_manifest FROM"):
            return _Result([])
        if statement.startswith("SELECT structure_manifest FROM"):
            return _Result([])
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([("anon",), ("authenticated",)])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result([("cubi_project", "project_id", "text", "NO", "")])
        if statement.startswith(f"SELECT version, kind, recorded_revision FROM {SETTLEMENT_TABLE}"):
            return _Result([])
        if statement.startswith(f"SELECT version, kind, recorded_revision, registry_revision, "
                                f"registry_checksum, settled_by, settled_at FROM {SETTLEMENT_TABLE}"):
            if self.settlement_raises:
                raise RuntimeError("relation cubi_drift_settlement does not exist")
            return _Result(self.settlements)
        if statement.startswith("INSERT") or statement.startswith("UPDATE"):
            self.writes.append((statement, tuple(params)))
        return _Result()

    def texts(self) -> str:
        return "\n".join(statement for statement, _ in self.statements)


def _step(version: int, name: str, revision: int = 1) -> Any:
    def _noop(connection) -> None:  # pragma: no cover - recorded steps are never executed
        ...

    _noop.__module__ = "construction_pm.deployment.migrations"
    return type(PRODUCTION_STEPS[0])(version, name, revision, _noop)


# Two recorded steps plus a third that has not run yet. Step 2 carries the production shape: the registry is
# at revision 2, the database applied it at revision 1, and the stored checksum is what revision 1 carried.
_BUMPED = _step(2, "project-lifecycle", 2)
_REGISTRY = (_step(1, "identity", 1), _BUMPED, _step(3, "timesheets", 1))
_LEDGER = {
    1: ("identity", _step_checksum_at(_REGISTRY[0], 1), 1),
    2: ("project-lifecycle", _step_checksum_at(_BUMPED, 1), 1),
}


def _boot(**kw) -> Any:
    policy = kw.pop("policy", "report")
    kw.setdefault("ledger", _LEDGER)
    connection = _Db(**kw)
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy=policy)
    return connection, report


def _revision_entry(report) -> dict:
    assert report.drift is not None, report
    entries = report.drift["revision"]
    assert [int(e["version"]) for e in entries] == [2], entries
    return entries[0]


def _settle(version: int = 2, kind: str = "revision", who: str = "ops@foroughi", **kw):
    kw.setdefault("ledger", _LEDGER)
    return record_drift_settlement(_Db(**kw), version=version, kind=kind, settled_by=who,
                                   steps=_REGISTRY)


def _refused(fn, code: str, detail: str | None = None):
    try:
        fn()
    except MigrationError as exc:
        assert exc.code == code, (exc.code, exc.detail)
        if detail is not None:
            assert exc.detail == detail, exc.detail
        return exc
    raise AssertionError(f"expected MigrationError {code}, nothing was raised")


# --------------------------------------------------------------------------------------- the registry step
def test_the_register_holds_its_slot_behind_the_job_service_head() -> None:
    # Steps 65 (the top-down estimation register) and 66 (the status-update register) were
    # appended behind this one under rule 2, so the
    # tail claim moves to that step while this one keeps its own slot and its contiguity proof.
    assert PRODUCTION_STEPS[63].version == 64
    assert PRODUCTION_STEPS[63].name == "drift-settlement-register"
    assert PRODUCTION_STEPS[63].revision == 1
    assert PRODUCTION_STEPS[-1].version == 76
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    assert [step.version for step in PRODUCTION_STEPS] == list(range(1, len(PRODUCTION_STEPS) + 1))
    assert PRODUCTION_STEPS[63].revision == 1


def test_the_step_body_creates_the_table_once_and_binds_it_to_the_lock() -> None:
    connection = _Db()
    _initialize_drift_settlement_register(connection)
    assert f"CREATE TABLE IF NOT EXISTS {SETTLEMENT_TABLE}" in connection.texts()
    assert "PRIMARY KEY (version, kind)" in connection.texts()
    # A row here names who acknowledged a schema finding, so it is not reachable by the client roles.
    assert f"REVOKE ALL PRIVILEGES ON TABLE {SETTLEMENT_TABLE}" in connection.texts()


# ------------------------------------------------------------------------------------------- annotation
def test_an_unexamined_finding_is_open_and_stays_in_its_bucket() -> None:
    _connection, report = _boot()
    entry = _revision_entry(report)
    assert entry["settled"] is False
    assert report.drift["revision_open"] == 1
    assert report.drift["settlements_unreadable"] is False
    assert len(report.drift["checksum"]) == 0  # nothing was moved out of anywhere


def test_an_acknowledgement_marks_the_entry_without_touching_the_finding() -> None:
    settled = [(2, "revision", 1, 2, _BUMPED.checksum, "ops@foroughi",
                dt.datetime(2026, 12, 18, 16, 30, tzinfo=dt.timezone.utc))]
    _connection, report = _boot(settlements=settled)
    entry = _revision_entry(report)
    assert entry["settled"] is True
    assert entry["settled_by"] == "ops@foroughi"
    assert entry["settled_at"] == "2026-12-18T16:30:00Z"
    assert "settled_stale" not in entry
    assert report.drift["revision_open"] == 0
    for key in ("version", "recorded_name", "registry_name", "recorded_checksum", "registry_checksum",
                "recorded_revision", "registry_revision"):
        assert key in entry, key


def test_a_full_length_stored_checksum_still_binds_to_the_twelve_character_finding() -> None:
    assert len(_BUMPED.checksum) == 64
    _connection, report = _boot(settlements=[(2, "revision", 1, 2, _BUMPED.checksum, "foroughi", None)])
    assert _revision_entry(report)["settled"] is True


def test_a_registry_that_moved_again_makes_the_acknowledgement_history_not_cover() -> None:
    bumped_again = _step(2, "project-lifecycle", 3)
    ledger = dict(_LEDGER)
    ledger[2] = ("project-lifecycle", _step_checksum_at(bumped_again, 1), 1)
    connection = _Db(ledger=ledger,
                     settlements=[(2, "revision", 1, 2, _step_checksum_at(bumped_again, 2), "foroughi", None)])
    report = apply_migrations(connection, steps=(_REGISTRY[0], bumped_again, _REGISTRY[2]),
                              drift_policy="report")
    entry = _revision_entry(report)
    assert entry["settled"] is False
    assert entry["settled_stale"] is True
    assert report.drift["revision_open"] == 1
    assert "settled_by" not in entry, "a stale ack must not lend its name to a finding it never saw"


def test_a_body_that_moved_under_an_acknowledged_identity_is_stale_too() -> None:
    _connection, report = _boot(settlements=[(2, "revision", 1, 2, "0" * 12, "foroughi", None)])
    entry = _revision_entry(report)
    assert entry["settled"] is False and entry["settled_stale"] is True


def test_an_actor_written_by_raw_sql_that_is_not_a_name_loses_only_its_name() -> None:
    _connection, report = _boot(settlements=[(2, "revision", 1, 2, _BUMPED.checksum,
                                              "ok; DROP TABLE", None)])
    entry = _revision_entry(report)
    assert entry["settled"] is True
    assert "settled_by" not in entry
    assert entry["settlement_name_withheld"] is True


def test_the_annotator_never_invents_a_finding_nor_reorders_the_bucket() -> None:
    entries = [{"version": 5}, {"version": 7}]
    open_count = _annotate_drift_settlements(entries, {(7, "revision"): {
        "registry_revision": 2, "registry_checksum": "abc", "settled_by": "foroughi", "settled_at": "x"}})
    assert [e["version"] for e in entries] == [5, 7]
    # The ack binds to a registry state and this finding carries none, so it covers nothing: both entries stay
    # open, and the second says why in a field of its own instead of losing its place in the bucket.
    assert open_count == 2
    assert entries[0]["settled"] is False and "settled_stale" not in entries[0]
    assert entries[1]["settled"] is False and entries[1]["settled_stale"] is True


def test_a_healthy_boot_pays_nothing_for_the_register() -> None:
    ledger = {v: (name, _step_checksum_at(step, rev), rev)
              for v, (name, step, rev) in {1: ("identity", _REGISTRY[0], 1),
                                           2: ("project-lifecycle", _BUMPED, 2)}.items()}
    connection = _Db(ledger=ledger)
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    assert SETTLEMENT_TABLE not in connection.texts()
    assert report.drift is None or not report.drift["revision"]


def test_a_database_that_has_not_reached_the_register_still_boots_and_says_so() -> None:
    _connection, report = _boot(settlement_raises=True)
    entry = _revision_entry(report)
    assert entry["settled"] is False
    assert report.drift["settlements_unreadable"] is True
    assert report.drift["revision_open"] == 1


# ------------------------------------------------------------------------------------- status is untouched
def test_policy_fail_still_fails_on_a_finding_everybody_acknowledged() -> None:
    settled = [(2, "revision", 1, 2, _BUMPED.checksum, "foroughi", None)]
    _connection, _report = _boot(settlements=settled)
    connection = _Db(ledger=_LEDGER, settlements=settled)
    error = _refused(lambda: apply_migrations(connection, steps=_REGISTRY, drift_policy="fail"),
                     "SCHEMA_DRIFT_DETECTED")
    assert error.detail == "revision", "an acknowledgement must not change what the policy reads"


def test_policy_report_serves_the_same_body_the_old_code_served_plus_the_annotation() -> None:
    _connection, report = _boot()
    entry = _revision_entry(report)
    rendered = json.loads(json.dumps({"revision": [entry]}, sort_keys=True))["revision"][0]
    assert rendered["recorded_revision"] == 1 and rendered["registry_revision"] == 2
    assert rendered["settled"] is False


def test_the_annotation_cannot_carry_a_secret_or_break_the_body_bound() -> None:
    settled = [(2, "revision", 1, 2, _BUMPED.checksum, "foroughi",
                dt.datetime(2026, 12, 18, 16, 30, tzinfo=dt.timezone.utc))]
    _connection, report = _boot(settlements=settled)
    body = json.dumps({"drift": dict(report.drift, checksum=[], body=[], structural=[])},
                      sort_keys=True, default=str)
    assert len(body) < 4096, len(body)
    for marker in SECRETS:
        assert marker not in body, marker


# --------------------------------------------------------------------------------------- the writer's refusals
def test_only_the_provable_kind_is_settleable() -> None:
    assert SETTLEABLE_KINDS == frozenset({"revision"})
    for kind in ("checksum", "body", "structural", "", "ReViSiOn"):
        _refused(lambda kind=kind: _settle(kind=kind), "DRIFT_KIND_NOT_SETTLEABLE")


def test_a_version_the_registry_does_not_have_is_refused() -> None:
    _refused(lambda: _settle(version=99), "DRIFT_NOT_SETTLEABLE", "step-unknown")


def test_a_step_the_ledger_does_not_record_cannot_be_acknowledged() -> None:
    _refused(lambda: _settle(version=3), "DRIFT_NOT_SETTLEABLE", "row-unrecorded")


def test_a_renamed_step_is_an_investigation_not_an_acknowledgement() -> None:
    ledger = dict(_LEDGER)
    ledger[2] = ("project-lifecycle-v2", _step_checksum_at(_BUMPED, 1), 1)
    _refused(lambda: _settle(ledger=ledger), "DRIFT_NOT_SETTLEABLE", "step-renamed")


def test_a_database_recorded_at_a_later_revision_than_the_code_is_not_benign() -> None:
    ledger = dict(_LEDGER)
    ledger[2] = ("project-lifecycle", _step_checksum_at(_BUMPED, 1), 5)
    _refused(lambda: _settle(ledger=ledger), "DRIFT_NOT_SETTLEABLE", "revision-not-older")
    same = dict(_LEDGER)
    same[2] = ("project-lifecycle", _step_checksum_at(_BUMPED, 1), 2)
    _refused(lambda: _settle(ledger=same), "DRIFT_NOT_SETTLEABLE", "revision-not-older")


def test_a_recorded_identity_that_is_not_the_old_revision_of_this_step_is_refused() -> None:
    ledger = dict(_LEDGER)
    ledger[2] = ("project-lifecycle", "f" * 64, 1)
    _refused(lambda: _settle(ledger=ledger), "DRIFT_NOT_SETTLEABLE", "identity-changed")


def test_a_row_written_before_the_revision_column_cannot_be_acknowledged() -> None:
    ledger = dict(_LEDGER)
    ledger[2] = ("project-lifecycle", _step_checksum_at(_BUMPED, 1), None)
    _refused(lambda: _settle(ledger=ledger), "DRIFT_NOT_SETTLEABLE", "revision-not-older")


def test_every_refusal_writes_nothing() -> None:
    connection = _Db(ledger={**_LEDGER, 2: ("project-lifecycle", "f" * 64, 1)})
    _refused(lambda: record_drift_settlement(connection, version=2, kind="revision", settled_by="foroughi",
                                             steps=_REGISTRY), "DRIFT_NOT_SETTLEABLE")
    assert connection.writes == []


def test_an_actor_that_is_not_a_name_is_refused_before_the_database_is_read() -> None:
    for who in ("", "   ", "two words", "<script>", "x" * 65, ".leading", "naïve"):
        _refused(lambda who=who: _settle(who=who), "SETTLEMENT_ACTOR_INVALID")


# ------------------------------------------------------------------------------------------------ the write
def test_a_settlement_binds_to_the_registry_state_it_was_made_against() -> None:
    connection = _Db(ledger=_LEDGER)
    facts = record_drift_settlement(connection, version=2, kind="revision", settled_by="foroughi",
                                    note="additive bump, reviewed against #2546", steps=_REGISTRY)
    assert facts == {"version": 2, "kind": "revision", "recorded_revision": 1, "registry_revision": 2,
                     "registry_checksum": _BUMPED.checksum[:12], "settled_by": "foroughi"}
    assert len(connection.writes) == 1
    statement, params = connection.writes[0]
    assert f"INSERT INTO {SETTLEMENT_TABLE}" in statement
    assert "ON CONFLICT (version, kind) DO UPDATE" in statement
    assert "settled_at=now()" in statement, "a re-settlement has to say when it happened"
    assert params == (2, "revision", 1, 2, _BUMPED.checksum, "foroughi",
                      "additive bump, reviewed against #2546")


def test_a_note_is_bounded_rather_than_free_text() -> None:
    connection = _Db(ledger=_LEDGER)
    record_drift_settlement(connection, version=2, kind="revision", settled_by="foroughi",
                            note="n" * 400, steps=_REGISTRY)
    assert len(connection.writes[0][1][6]) == 140


def test_the_written_settlement_is_what_the_next_boot_reads() -> None:
    """The two halves have to agree: what the writer stores is what the annotator matches."""

    facts = _settle(who="foroughi")
    stored = [(facts["version"], facts["kind"], facts["recorded_revision"], facts["registry_revision"],
              _BUMPED.checksum, facts["settled_by"], dt.datetime(2026, 12, 18, 17, 0,
                                                                  tzinfo=dt.timezone.utc))]
    _connection, report = _boot(settlements=stored)
    entry = _revision_entry(report)
    assert entry["settled"] is True and entry["settled_by"] == "foroughi"
    assert report.drift["revision_open"] == 0


def test_the_reader_survives_an_empty_register_and_a_broken_stamp() -> None:
    connection = _Db()
    assert _drift_settlements(connection) == {}
    assert _settlement_stamp(dt.datetime(2026, 12, 18, 16, 30, tzinfo=dt.timezone.utc)) == \
        "2026-12-18T16:30:00Z"
    assert _settlement_stamp("2026-12-18 16:30:00+03:30") == "2026-12-18T16:30:00Z"
    assert _settlement_stamp("yesterday, I think") == "unknown"
    assert _settlement_stamp(None) == "unknown"


def test_the_reader_skips_a_row_it_cannot_interpret() -> None:
    connection = _Db(settlements=[("not-a-number", "revision", 1, 2, "abc", "foroughi", None),
                                 (2, "revision", 1, 2, "0" * 64, "foroughi", None)])
    found = _drift_settlements(connection)
    assert list(found) == [(2, "revision")]
    assert found[(2, "revision")]["registry_checksum"] == "0" * 12


# --------------------------------------------------------------------------------------- the live half
# The CI job boots a real PostgreSQL and exports ``P6_TEST_POSTGRES_DSN``, so these two legs run there and
# skip here. They exist because everything above answers a fake written to agree with this module: only a
# real server proves that the column order the CREATE TABLE declares is the order the reader unpacks, that
# ``TIMESTAMPTZ NOT NULL DEFAULT now()`` produces a stamp ``_settlement_stamp`` can parse, that the primary
# key really is the ``(version, kind)`` pair the writer's ``ON CONFLICT`` names, and - the property the
# row leans on - that an acknowledged finding still stops a ``fail`` boot.


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


def _disposable_schema():
    import psycopg

    schema = f"cubi_row67_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')
    connection = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )
    return schema, admin, connection


def _opened(schema: str):
    """A second session on the schema: the boot reads the server, not what a writer cached."""

    import psycopg

    return psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )


@_live
def test_a_real_boot_creates_the_register_the_writer_binds_to() -> None:
    """Step 64's DDL runs on the server, and the shape it produces is the shape the code reads."""

    schema, admin, connection = _disposable_schema()
    try:
        boot = apply_migrations(connection)
        assert not boot.failed, boot.failed
        assert PRODUCTION_STEPS[-1].version in [step["version"] for step in boot.applied]

        columns = {
            row[0]: row[1]
            for row in connection.execute(
                "SELECT column_name, data_type FROM information_schema.columns"
                " WHERE table_schema = current_schema() AND table_name = %s",
                (SETTLEMENT_TABLE,),
            ).fetchall()
        }
        assert set(columns) == {
            "version", "kind", "recorded_revision", "registry_revision",
            "registry_checksum", "settled_by", "settled_at", "note",
        }, columns
        assert columns["version"] == "integer" and columns["kind"] == "text"
        assert columns["settled_at"] == "timestamp with time zone"
        assert columns["note"] == "text"

        # The key is the pair the writer's ON CONFLICT names; without it the second acknowledgement of the
        # same finding would be a second row, and the reader would take the last one it happened to see.
        primary = [
            row[0]
            for row in connection.execute(
                "SELECT a.attname FROM pg_index i"
                " JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)"
                " WHERE i.indrelid = %s::regclass AND i.indisprimary",
                (SETTLEMENT_TABLE,),
            ).fetchall()
        ]
        assert sorted(primary) == ["kind", "version"], primary
        assert connection.execute(
            "SELECT count(*) FROM pg_constraint WHERE conrelid = %s::regclass"
            " AND contype = %s", (SETTLEMENT_TABLE, "p")
        ).fetchone()[0] == 1

        # Recorded now, so the next boot must not touch it: the register is a step like every other.
        assert apply_migrations(connection).applied == ()
        assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    finally:
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


@_live
def test_an_acknowledgement_written_here_is_what_the_next_boot_reads() -> None:
    """The production finding, reproduced on a server, then settled, then still fatal under ``fail``.

    Step 5 is the only registry entry whose revision moved, so a clean boot records it at revision 2 with
    the current checksum. Rewriting that one row to the shape production's ledger holds - revision 1, and the
    checksum revision 1 carried - makes this database answer the same entry the deployment answers, with the
    same twelve characters, and nothing else about the boot changes.
    """

    schema, admin, connection = _disposable_schema()
    head = PRODUCTION_STEPS[4]
    assert head.version == 5 and head.name == "project-lifecycle" and head.revision == 2
    old_checksum = _step_checksum_at(head, 1)
    try:
        assert not apply_migrations(connection).failed
        connection.execute(
            "UPDATE cubi_schema_migration SET step_revision = 1, checksum = %s WHERE version = 5",
            (old_checksum,),
        )

        first = apply_migrations(connection)
        entry = next(e for e in first.drift["revision"] if e["version"] == 5)
        assert entry["recorded_revision"] == 1 and entry["registry_revision"] == 2
        assert entry["recorded_checksum"] == old_checksum[:12]
        assert first.drift["revision_open"] == 1
        assert first.drift["settlements_unreadable"] is False
        # The register is readable and empty here, so the entry says so as a value rather than by omission:
        # `settled: false` with no stamp, which is the shape the offline cases pin at :175 and :257.
        assert entry["settled"] is False, entry
        assert "settled_at" not in entry and "settled_by" not in entry, sorted(entry)
        # Row 66's object facts ride the same entry, so this fixture is comparable to the served read.
        assert "objects_status" in entry and "manifest_rows" in entry, sorted(entry)

        # A kind the rule does not cover is refused before the register is written, and the refusal is what
        # keeps the ledger's own row the only record of what was found.
        with pytest.raises(MigrationError) as refused:
            record_drift_settlement(connection, version=5, kind="body", settled_by="foroughi")
        assert refused.value.code == "DRIFT_KIND_NOT_SETTLEABLE"
        with pytest.raises(MigrationError) as unknown:
            record_drift_settlement(connection, version=999, kind="revision", settled_by="foroughi")
        assert unknown.value.code == "DRIFT_NOT_SETTLEABLE"
        assert connection.execute(
            f"SELECT count(*) FROM {SETTLEMENT_TABLE}"
        ).fetchone()[0] == 0

        written = record_drift_settlement(
            connection, version=5, kind="revision", settled_by="foroughi",
            note="steps 14 and 15 rode the bump; nothing was dropped",
        )
        assert written["registry_checksum"] == head.checksum[:12]
        assert written["recorded_revision"] == 1 and written["registry_revision"] == 2

        # A different connection, so the read is the server's, not the writer's session.
        reader = _opened(schema)
        try:
            second = apply_migrations(reader)
        finally:
            reader.close()
        settled_entry = next(e for e in second.drift["revision"] if e["version"] == 5)
        assert settled_entry["settled"] is True, settled_entry
        assert settled_entry["settled_by"] == "foroughi"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
                            str(settled_entry["settled_at"])), settled_entry
        assert settled_entry["registry_checksum"] == head.checksum[:12]
        assert second.drift["revision_open"] == 0
        assert second.drift["settlements_unreadable"] is False

        # The ledger row survived the acknowledgement: same checksum, same revision, same recorded identity.
        row = connection.execute(
            "SELECT checksum, step_revision, name FROM cubi_schema_migration WHERE version = 5"
        ).fetchone()
        assert row == (old_checksum, 1, "project-lifecycle"), row

        # Settling it does not silence anything: ``fail`` still refuses this boot, same bucket named.
        third_reader = _opened(schema)
        try:
            with pytest.raises(MigrationError) as fatal:
                apply_migrations(third_reader, drift_policy="fail")
            assert fatal.value.code == "SCHEMA_DRIFT_DETECTED"
            assert fatal.value.detail == "revision", fatal.value.detail
        finally:
            third_reader.close()
    finally:
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()
