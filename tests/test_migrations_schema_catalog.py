"""The catalog answer a hash cannot give: which relations moved, and which the two sides disagree about.

Row 65 named the objects a *drifting* step is unhappy about; row 66 named the objects a *failing* step died on.
Neither speaks for a boot that applied every step and still reports a fingerprint mismatch, which is the residual
this line has carried since 2026-12-14: ``recorded_hash`` ``0bf5edcddbf59896`` against ``current_hash``
``421eb7f3d904642b`` proves the schema grew somewhere and says nothing about where. :func:`read_schema_catalog`
answers that from what is already stored - the live per-table digests of :func:`schema_structure` joined against
the ``structure_manifest`` of every ledger row - so the whole unit is arithmetic over two reads the module already
knows how to make. No step, no DDL, no third query, and no new authority: the whole-schema hash stays the only
answer to *whether* there is drift.

The properties these cases hold, in the order they are worth proving:

* the answer costs exactly two statements and zero writes, so a door on it cannot change a schema;
* ``present`` is computed from the live catalog, which is what lets a relation the ledger remembers and the
  database no longer holds appear at all - an answer echoed from the manifest could not;
* a relation the live catalog holds and no manifest names is ``unmanifested``, not "absent";
* ``digest_moved`` compares against the newest map that named the relation and is ``None`` where nothing can be
  compared, so "survived" and "not there to compare" stay different facts;
* a read that fails is reported as ``catalog_readable: false`` rather than as an empty schema, the same
  distinction :func:`read_drift_settlements` makes for its register;
* names the plain-identifier gate refuses are counted in ``relations_withheld``, and every list is capped with
  its own overflow flag beside the uncapped count.

Run:  PYTHONPATH=src pytest -q tests/test_migrations_schema_catalog.py
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import (
    CATALOG_RELATION_CAP,
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _manifest_text,
    apply_migrations,
    read_schema_catalog,
    schema_structure,
)

_FINGERPRINT = "SELECT table_name, column_name, data_type, is_nullable"
_MANIFEST = "SELECT version, structure_manifest FROM cubi_schema_migration"


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _CatDb:
    """Answers the two reads a catalog may ask for and refuses every other statement.

    ``columns`` are ``information_schema.columns`` rows; ``manifests`` maps a ledger version to the per-table map
    recorded against it, in whatever form a stored value arrives in (a string, ``None``, or an unusable blob).
    ``raise_on`` chooses which read the database refuses, so the unreadable case is a database fact rather than a
    mocked exception class.
    """

    def __init__(self, columns=(), manifests=None, raise_on="") -> None:
        self.columns = list(columns)
        self.manifests = dict(manifests or {})
        self.raise_on = raise_on
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append(statement)
        if statement.startswith(_FINGERPRINT):
            if self.raise_on == "columns":
                raise RuntimeError('relation "information_schema.columns" does not exist')
            return _Result(self.columns)
        if statement.startswith(_MANIFEST):
            if self.raise_on == "manifest":
                raise RuntimeError("ledger read refused")
            return _Result(
                [(version, self.manifests[version]) for version in sorted(self.manifests)]
            )
        if statement.split()[0].upper() in {
            "INSERT",
            "UPDATE",
            "DELETE",
            "CREATE",
            "ALTER",
            "DROP",
            "TRUNCATE",
        }:
            raise AssertionError("the catalog read must never write: %s" % statement[:90])
        raise AssertionError("unexpected statement: %s" % statement[:90])


def _columns(*tables: tuple[str, tuple[str, ...]]):
    """Catalog rows: one ``text NOT NULL`` column per name, per table, in ordinal order."""

    return [(table, column, "text", "NO", "") for table, names in tables for column in names]


def _live_map(columns) -> dict[str, str]:
    """The live per-table digests, produced by the code under test rather than mirrored by hand."""

    return schema_structure(_CatDb(columns=columns))[2]


# The shape this row reasons about. ``cubi_project`` is untouched; ``cubi_activity`` was recorded with a different
# digest by the newest row that names it; ``cubi_timesheet`` exists in no live read at all; ``cubi_leave`` exists
# live and in no recorded map. Together they are the four answers a caller needs and a hash cannot give.
_LIVE = _columns(
    ("cubi_project", ("project_id", "name")),
    ("cubi_activity", ("activity_id",)),
    ("cubi_leave", ("leave_id",)),
)
_LIVE_DIGESTS = _live_map(_LIVE)
_MANIFESTS = {
    12: {
        "cubi_project": _LIVE_DIGESTS["cubi_project"],
        "cubi_activity": _LIVE_DIGESTS["cubi_activity"],
    },
    20: {
        "cubi_project": _LIVE_DIGESTS["cubi_project"],
        "cubi_activity": "0" * 16,
        "cubi_timesheet": "1" * 16,
    },
}


def _db(columns=_LIVE, manifests=None, raise_on="") -> _CatDb:
    stored = _MANIFESTS if manifests is None else manifests
    return _CatDb(
        columns=columns,
        manifests={v: (t if isinstance(t, str) else _manifest_text(t)) for v, t in stored.items()},
        raise_on=raise_on,
    )


def _entry(payload, name) -> dict:
    return next(e for e in payload["relations"] if e["name"] == name)


# --------------------------------------------------------------------------------------------- the cost
def test_the_answer_costs_two_reads_and_no_write():
    db = _db()
    payload = read_schema_catalog(db)
    assert payload["catalog_readable"] is True
    assert len(db.statements) == 2, db.statements
    assert db.statements[0].startswith(_FINGERPRINT)
    assert db.statements[1].startswith(_MANIFEST)


def test_the_whole_schema_hash_stays_the_drift_authority():
    db = _db()
    schema_hash, table_count, _ = schema_structure(_CatDb(columns=_LIVE))
    payload = read_schema_catalog(db)
    # The catalog reports the same hash the ledger stamps rather than a second opinion about drift.
    assert payload["schema_hash"] == schema_hash
    assert payload["table_count"] == table_count == 3


# ----------------------------------------------------------------------------------- presence is computed
def test_a_relation_the_ledger_remembers_and_the_schema_dropped_still_appears():
    payload = read_schema_catalog(_db())
    entry = _entry(payload, "cubi_timesheet")
    # Nothing in the live read names this table, so an answer echoed from the manifest could not have said it
    # is gone. This is the whole point of the row: the planted removal has to be visible.
    assert entry["present"] is False
    assert entry["digest_moved"] is None
    assert "cubi_timesheet" in payload["absent_now"]
    assert payload["absent_now_more"] is False


def test_a_relation_the_live_catalog_holds_and_no_manifest_names_is_unmanifested():
    payload = read_schema_catalog(_db())
    entry = _entry(payload, "cubi_leave")
    assert entry["present"] is True
    # "Never recorded" and "recorded as absent" are different facts; only the span can tell them apart.
    assert entry["first_version"] is None
    assert entry["last_version"] is None
    assert entry["digest_moved"] is None
    assert payload["unmanifested"] == ["cubi_leave"]
    assert payload["absent_now"] == ["cubi_timesheet"]


def test_a_live_read_holding_nothing_reports_every_recorded_relation_as_gone():
    payload = read_schema_catalog(_db(columns=()))
    # An empty live read with a recorded map must report every remembered relation as absent, not as present.
    assert payload["catalog_readable"] is True
    assert payload["relations_live"] == 0
    assert sorted(e["name"] for e in payload["relations"]) == [
        "cubi_activity",
        "cubi_project",
        "cubi_timesheet",
    ]
    assert all(e["present"] is False for e in payload["relations"])
    assert payload["absent_now"] == ["cubi_activity", "cubi_project", "cubi_timesheet"]


# --------------------------------------------------------------------------------------- the comparison
def test_a_digest_that_moved_is_named_against_the_newest_recorded_map():
    payload = read_schema_catalog(_db())
    assert _entry(payload, "cubi_activity")["digest_moved"] is True
    assert _entry(payload, "cubi_project")["digest_moved"] is False


def test_provenance_spans_every_ledger_row_that_named_the_relation():
    payload = read_schema_catalog(_db())
    project = _entry(payload, "cubi_project")
    assert project["first_version"] == 12
    assert project["last_version"] == 20
    assert payload["manifest_rows"] == 2
    assert payload["manifest_first"] == 12
    assert payload["manifest_last"] == 20


def test_the_counts_beside_the_lists_are_uncapped():
    payload = read_schema_catalog(_db())
    assert payload["relations_total"] == 4  # project, activity, leave, timesheet
    assert payload["relations_live"] == 3
    assert payload["relations_recorded"] == 3
    assert payload["relations_withheld"] == 0


def test_a_ledger_with_no_maps_at_all_reads_as_unmanifested_not_empty():
    payload = read_schema_catalog(_db(manifests={}))
    assert payload["catalog_readable"] is True
    assert payload["manifest_rows"] == 0
    assert payload["manifest_first"] is None
    assert payload["manifest_last"] is None
    assert sorted(payload["unmanifested"]) == ["cubi_activity", "cubi_leave", "cubi_project"]
    assert payload["absent_now"] == []
    assert all(e["digest_moved"] is None for e in payload["relations"])


def test_an_unreadable_recorded_value_is_treated_as_not_recorded():
    # A truncated blob from a half-applied manual edit is the same story as NULL: nothing recorded.
    payload = read_schema_catalog(_db(manifests={7: "{not json"}))
    assert payload["catalog_readable"] is True
    assert payload["manifest_rows"] == 0
    assert payload["unmanifested_more"] is False


# --------------------------------------------------------------------------------------- the unreadable
def test_a_refused_fingerprint_is_reported_rather_than_read_as_an_empty_schema():
    for refuse in ("columns", "manifest"):
        payload = read_schema_catalog(_db(raise_on=refuse))
        assert payload["catalog_readable"] is False, refuse
        # Emptiness is never inferred from silence: the lists are empty *and* say they are unreadable.
        assert payload["relations"] == []
        assert payload["unmanifested"] == []
        assert payload["absent_now"] == []
        assert payload["relations_total"] == 0
        assert payload["relations_withheld"] == 0
        assert payload["schema_hash"] is None
        assert payload["manifest_first"] is None


# ---------------------------------------------------------------------------------- the bounded answer
def test_a_wide_schema_is_capped_with_the_overflow_named():
    many = _columns(*[("cubi_table_%02d" % i, ("id",)) for i in range(CATALOG_RELATION_CAP + 6)])
    payload = read_schema_catalog(_db(columns=many, manifests={}))
    assert len(payload["relations"]) == CATALOG_RELATION_CAP
    assert payload["relations_more"] is True
    assert payload["relations_total"] == CATALOG_RELATION_CAP + 6
    assert len(payload["unmanifested"]) == CATALOG_RELATION_CAP
    assert payload["unmanifested_more"] is True
    assert payload["absent_now_more"] is False


def test_a_name_the_identifier_gate_refuses_is_counted_and_never_listed():
    odd = _columns(("cubi_project", ("project_id",)), ("Cubi Weird-Name", ("id",)))
    payload = read_schema_catalog(_db(columns=odd, manifests={}))
    assert payload["relations_withheld"] == 1
    assert [e["name"] for e in payload["relations"]] == ["cubi_project"]
    assert payload["unmanifested"] == ["cubi_project"]
    assert payload["relations_total"] == 1


def test_a_recorded_name_the_gate_refuses_is_also_withheld():
    odd_manifest = {9: {"Bad Name": "f" * 16}}
    payload = read_schema_catalog(_db(columns=(), manifests=odd_manifest))
    assert payload["catalog_readable"] is True
    assert payload["relations_withheld"] == 1
    assert payload["relations"] == []
    assert payload["relations_total"] == 0
    # The map was recorded, so the span still reports it: an unreadable name is not an unrecorded ledger.
    assert payload["manifest_rows"] == 1
    assert payload["manifest_first"] == payload["manifest_last"] == 9


def test_the_cap_is_a_request_not_a_ceiling_on_the_truth():
    many = _columns(*[("cubi_table_%02d" % i, ("id",)) for i in range(6)])
    tight = read_schema_catalog(_db(columns=many, manifests={}), cap=2)
    wide = read_schema_catalog(_db(columns=many, manifests={}), cap=6)
    assert len(tight["relations"]) == 2 and tight["relations_more"] is True
    assert len(wide["relations"]) == 6 and wide["relations_more"] is False
    # The counts beside the lists are the same answer either way: only the naming was bounded.
    assert tight["relations_total"] == wide["relations_total"] == 6
    assert tight["unmanifested"] == wide["unmanifested"][:2]


# --------------------------------------------------------------------------------------- the live half
# The CI job boots a real PostgreSQL and exports ``P6_TEST_POSTGRES_DSN``, so these legs run there and skip here.
# Everything above answers a fake written to agree with this module; only a real server proves that the ledger's
# stored ``structure_manifest`` decodes into the map this join expects, that a 65-step schema really is wider than
# the cap, and that the newest recorded map agrees with the live digests after a clean boot - the claim an operator
# acts on when the catalog says nothing moved.
if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


def _disposable_schema():
    import psycopg

    schema = "cubi_row70_%s" % uuid.uuid4().hex[:12]
    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    admin.execute('CREATE SCHEMA "%s"' % schema)
    connection = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options="-c search_path=%s" % schema,
    )
    return schema, admin, connection


@_live
def test_a_real_boot_answers_the_catalog_for_the_schema_it_just_made():
    schema, admin, connection = _disposable_schema()
    try:
        boot = apply_migrations(connection)
        assert not boot.failed, boot.failed
        payload = read_schema_catalog(connection)
        assert payload["catalog_readable"] is True
        assert payload["schema_hash"] == schema_structure(connection)[0]
        assert payload["manifest_last"] == PRODUCTION_STEPS[-1].version
        assert payload["manifest_rows"] == 1, "a boot stamps the map on the last step it applied"
        # A healthy boot is the case no hash can explain today: the newest recorded map and the live digests
        # agree relation by relation, and the catalog is what says so.
        assert [e for e in payload["relations"] if e["digest_moved"] is True] == []
        assert payload["absent_now"] == []
        assert payload["unmanifested"] == []
        assert payload["relations_live"] == payload["table_count"] == payload["relations_total"]
        # A 65-step schema is wider than the naming budget, and the answer admits it.
        assert payload["relations_total"] > CATALOG_RELATION_CAP
        assert len(payload["relations"]) == CATALOG_RELATION_CAP
        assert payload["relations_more"] is True
    finally:
        admin.execute('DROP SCHEMA "%s" CASCADE' % schema)


@_live
def test_a_real_unrecorded_table_and_a_widened_column_are_named_separately():
    schema, admin, connection = _disposable_schema()
    try:
        apply_migrations(connection)
        before = read_schema_catalog(connection, cap=400)
        # A boot stamps one ledger row - the last step it applied - with the whole-schema map, so the recorded
        # side of this comparison is that row rather than a history.
        assert before["manifest_rows"] == 1
        ledger_rows = connection.execute(
            "SELECT count(*) FROM %s" % LEDGER_TABLE
        ).fetchone()[0]
        # A table this schema really has, taken from the answer rather than from a name this file invented:
        # the point of the leg is that a widening is detected on a relation the boot owns.
        target = next(e["name"] for e in before["relations"] if e["digest_moved"] is False)

        connection.execute("CREATE TABLE cubi_row70_unrecorded (row70_id text)")
        connection.execute('ALTER TABLE "%s" ADD COLUMN row70_probe text' % target)
        payload = read_schema_catalog(connection, cap=400)

        # Two different facts from one read: a relation the ledger has never seen, and a relation whose shape
        # moved under the newest map that named it. A whole-schema hash reports both as the same digest.
        assert payload["unmanifested"] == ["cubi_row70_unrecorded"]
        assert payload["relations_live"] == before["relations_live"] + 1
        assert payload["absent_now"] == []
        moved = sorted(e["name"] for e in payload["relations"] if e["digest_moved"] is True)
        assert moved == [target], moved
        planted = next(e for e in payload["relations"] if e["name"] == "cubi_row70_unrecorded")
        assert planted["present"] is True and planted["first_version"] is None
        untouched = next(e for e in payload["relations"] if e["name"] != target)
        assert untouched["digest_moved"] is False
        # And the read took nothing with it: the ledger is the same length it was.
        assert connection.execute(
            "SELECT count(*) FROM %s" % LEDGER_TABLE
        ).fetchone()[0] == ledger_rows
    finally:
        admin.execute('DROP SCHEMA "%s" CASCADE' % schema)

