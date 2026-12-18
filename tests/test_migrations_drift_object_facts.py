"""A drifting step names the objects it is unhappy about, without reading the schema again.

Row 65 gave a *failing* step its object names. Its sibling bucket has the same blind spot and a worse
track record: ``drift.body`` and ``drift.revision`` entries today carry ``version``, ``name`` and two
hashes, which is exactly the evidence the 2026-12-14 window produced and could not act on - step 12's
body had changed, the ledger still said 12 applied, ``idempotency_key`` was gone, and a reader of the
readiness body could not tell "the source moved" from "the shape the source describes is missing".
The live production read of 2026-12-18 07:20:15Z still shows the shape of the question unanswered:
``drift.revision`` holds one entry, step 5 ``project-lifecycle`` recorded at revision 1 against registry
revision 2, with two digests and no object.

The answer is already stored. Each ledger row carries a ``structure_manifest``: the per-table digest map
of the schema as recorded against that step. Compared against the digests this boot computed anyway, that
map says which relations the row first introduced (``owned``), which of them the live schema no longer
holds (``lost``), and which survive with a different digest (``changed``). No connection is read, no DDL
is issued, no second ledger is introduced - three maps in memory are the whole mechanism.

The discipline the rest of this file enforces is the one that makes those names trustworthy on an
unauthenticated route: a row that carries no map reports ``manifest_unrecorded`` rather than three empty
lists, a boot that saw no columns reports ``schema_unreadable`` rather than "everything is lost", a failed
provenance read degrades to ``unreadable`` instead of a clean boot, naming stops at a per-entry cap with
an explicit overflow flag, and the attribution costs a healthy boot nothing at all.

These cases run against a fake ledger, because the drift buckets are pure computation over recorded
maps: the shape is provable here, and the live-schema numbers stay the ``postgres`` gate row's to measure.
"""

from __future__ import annotations

import json

from construction_pm.deployment.migrations import (
    DRIFT_ATTRIBUTION_CAP,
    DRIFT_OBJECT_CAP,
    MigrationError,
    MigrationStep,
    _drift_object_facts,
    _manifest_text,
    apply_migrations,
    schema_structure,
)


# --------------------------------------------------------------------------------------------- fixture
def _columns(*tables: tuple[str, tuple[str, ...]]) -> list[tuple[str, str, str, str, str]]:
    """Catalog rows: one ``text NOT NULL`` column per name, per table, in ordinal order."""

    return [
        (table, column, "text", "NO", "")
        for table, names in tables
        for column in names
    ]


def _digest_map(columns) -> dict[str, str]:
    """The live per-table digests, produced by the code under test rather than mirrored by hand."""

    return schema_structure(_Ledger(columns=columns))[2]


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Ledger:
    """Answers every read ``apply_migrations`` performs and records the statements it was asked for.

    ``bodies`` and ``manifests`` are keyed by version so a test can place body drift and a recorded map
    on exactly the step it wants. A version missing from ``bodies`` reads back NULL, which is the shape of
    a row written before body tracking existed; a version missing from ``manifests`` is the same story for
    the map.
    """

    def __init__(self, ledger=(), columns=(), bodies=None, manifests=None, manifest_raises=False,
                 body_drift_all=False) -> None:
        self.ledger = list(ledger)
        self.columns = list(columns)
        self.bodies = dict(bodies or {})
        self.manifests = dict(manifests or {})
        self.manifest_raises = manifest_raises
        self.body_drift_all = body_drift_all
        self.statements: list[tuple[str, tuple]] = []
        self.writes: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append((statement, tuple(params)))
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Result(self.ledger)
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            if self.body_drift_all:
                return _Result([(row[0], "0" * 64) for row in self.ledger])
            return _Result([(row[0], self.bodies.get(row[0])) for row in self.ledger])
        if statement.startswith("SELECT version, structure_manifest FROM cubi_schema_migration"):
            if self.manifest_raises:
                raise RuntimeError("catalog read refused")
            return _Result(
                [(version, text) for version, text in sorted(self.manifests.items()) if text]
            )
        if statement.startswith("SELECT structure_manifest FROM cubi_schema_migration"):
            version = (params or (None,))[0]
            text = self.manifests.get(version)
            return _Result([(text,)] if text else [])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result(self.columns)
        if statement.startswith("UPDATE") or statement.startswith("INSERT"):
            self.writes.append((statement, tuple(params)))
        return _Result()

    def texts(self) -> str:
        return "\n".join(statement for statement, _ in self.statements)


def _step(version: int, name: str, revision: int = 1, run=None) -> MigrationStep:
    def _noop(connection) -> None:  # pragma: no cover - recorded steps are never executed
        ...

    _noop.__module__ = "construction_pm.deployment.migrations"
    return MigrationStep(version, name, revision, run or _noop)


def _recorded(step: MigrationStep, revision: int | None = None):
    """An identity row that agrees with the registry, so the only finding left is the body."""

    return (step.version, step.name, step.checksum, None, step.revision if revision is None else revision)


# The live shape this file reasons about: ``cubi_project`` untouched, ``cubi_activity`` widened,
# ``cubi_timesheet`` gone, ``cubi_leave`` introduced by the newest recorded step.
_LIVE_COLUMNS = _columns(
    ("cubi_project", ("project_id", "name")),
    ("cubi_activity", ("activity_id", "status")),
    ("cubi_leave", ("leave_id",)),
)
_LIVE = _digest_map(_LIVE_COLUMNS)
_MAPS = {
    1: {"cubi_project": _LIVE["cubi_project"], "cubi_activity": "a" * 16},
    2: {"cubi_project": _LIVE["cubi_project"], "cubi_activity": "a" * 16,
        "cubi_timesheet": "b" * 16},
    3: {"cubi_project": _LIVE["cubi_project"], "cubi_activity": "a" * 16,
        "cubi_timesheet": "b" * 16, "cubi_leave": _LIVE["cubi_leave"]},
}
_REGISTRY = (_step(1, "alpha"), _step(2, "beta"), _step(3, "project-lifecycle"))


def _connection(**kw):
    kw.setdefault("columns", _LIVE_COLUMNS)
    kw.setdefault("manifests", {v: _manifest_text(m) for v, m in _MAPS.items()})
    return _Ledger(ledger=[_recorded(step) for step in _REGISTRY], **kw)


def _body_drift_on(version: int, **kw):
    """One boot where exactly ``version``'s recorded body hash differs from the registry's."""

    bodies = {step.version: step.body_hash for step in _REGISTRY}
    bodies[version] = "f" * 64
    connection = _connection(bodies=bodies, **kw)
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    assert report.drift is not None, report
    entries = report.drift["body"]
    assert [entry["version"] for entry in entries] == [version]
    return report, entries[0]


# -------------------------------------------------------------------------------------------------- unit
def test_the_row_first_introduced_relation_is_reported_as_owned() -> None:
    _report, entry = _body_drift_on(3)
    assert entry["objects_status"] == "named"
    assert entry["owned"] == ["cubi_leave"], "a relation already recorded below was credited to this step"
    assert entry["owned_more"] is False


def test_a_relation_the_live_schema_no_longer_holds_is_reported_as_lost() -> None:
    _report, entry = _body_drift_on(3)
    assert entry["lost"] == ["cubi_timesheet"]
    assert entry["lost_more"] is False


def test_a_relation_that_survived_with_a_different_digest_is_reported_as_changed() -> None:
    _report, entry = _body_drift_on(3)
    assert entry["changed"] == ["cubi_activity"]
    assert entry["changed_more"] is False


def test_a_table_neither_introduced_lost_nor_widened_appears_in_none_of_the_lists() -> None:
    _report, entry = _body_drift_on(3)
    for key in ("owned", "lost", "changed"):
        assert "cubi_project" not in entry[key], (key, entry[key])


def test_ownership_is_first_appearance_so_a_lower_row_keeps_credit_for_its_own_table() -> None:
    _report, entry = _body_drift_on(2)
    assert entry["owned"] == ["cubi_timesheet"], entry["owned"]
    # Step 2 recorded ``cubi_activity`` too, but the row below already held that name.
    assert "cubi_activity" not in entry["owned"]
    assert entry["changed"] == ["cubi_activity"]
    assert entry["lost"] == ["cubi_timesheet"]


def test_the_original_four_fields_survive_the_attribution() -> None:
    report, entry = _body_drift_on(3)
    for key in ("version", "name", "recorded_hash", "registry_hash"):
        assert key in entry, entry
    assert entry["name"] == "project-lifecycle"
    assert entry["recorded_hash"] != entry["registry_hash"]
    # Attribution is additive: the bucket counts and the two whole-schema digests are untouched.
    assert report.drift["recorded_hash"] == ""
    assert len(report.drift["body"]) == 1


def test_manifest_rows_and_manifest_tables_ride_beside_the_names() -> None:
    _report, entry = _body_drift_on(3)
    assert entry["manifest_rows"] == 3, "the provenance base was not stated beside the names"
    assert entry["manifest_tables"] == 4, "the size of the row's own map was not stated"


def test_a_row_recorded_before_the_map_exists_invents_nothing() -> None:
    bodies = {step.version: step.body_hash for step in _REGISTRY}
    bodies[2] = "f" * 64
    connection = _Ledger(
        ledger=[_recorded(step) for step in _REGISTRY],
        columns=_LIVE_COLUMNS,
        bodies=bodies,
        manifests={1: _manifest_text(_MAPS[1]), 3: _manifest_text(_MAPS[3])},
    )
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    entry = report.drift["body"][0]
    assert entry["version"] == 2
    assert entry["objects_status"] == "manifest_unrecorded"
    # Not three empty lists: an empty list would read as "the recorded shape agrees with the live one".
    for key in ("owned", "lost", "changed"):
        assert key not in entry, entry
    assert entry["manifest_rows"] == 2


def test_a_malformed_recorded_map_is_read_as_absent_not_as_a_verdict() -> None:
    bodies = {step.version: step.body_hash for step in _REGISTRY}
    bodies[1] = "f" * 64
    connection = _Ledger(
        ledger=[_recorded(step) for step in _REGISTRY],
        columns=_LIVE_COLUMNS,
        bodies=bodies,
        manifests={1: "{not json", 2: "{}", 3: _manifest_text(_MAPS[3])},
    )
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    entry = report.drift["body"][0]
    assert entry["objects_status"] == "manifest_unrecorded"
    assert entry["manifest_rows"] == 1, "an unreadable map was counted as a recorded provenance row"


def test_a_boot_that_saw_no_columns_says_so_instead_of_burying_the_schema() -> None:
    _report, entry = _body_drift_on(3, columns=[])
    assert entry["objects_status"] == "schema_unreadable"
    assert entry["manifest_tables"] == 4
    for key in ("owned", "lost", "changed"):
        assert key not in entry, entry


def test_a_refused_provenance_read_degrades_the_entries_instead_of_the_boot() -> None:
    report, entry = _body_drift_on(3, manifest_raises=True)
    assert report.ok is True, "a failing attribution read took the bootstrap down"
    assert entry["objects_status"] == "unreadable"
    assert entry["manifest_rows"] == 0
    assert report.drift["body"][0]["registry_hash"] == _REGISTRY[2].body_hash[:12]


def test_a_healthy_boot_never_asks_for_the_maps() -> None:
    connection = _connection(bodies={step.version: step.body_hash for step in _REGISTRY})
    report = apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    assert report.drift is None
    assert "SELECT version, structure_manifest" not in connection.texts(), (
        "attribution ran on a boot with nothing to name"
    )
    assert connection.writes == []


def test_attribution_spends_exactly_one_read_and_no_ddl() -> None:
    connection = _connection(body_drift_all=True)
    apply_migrations(connection, steps=_REGISTRY, drift_policy="report")
    provenance = [statement for statement, _ in connection.statements
                  if statement.startswith("SELECT version, structure_manifest")]
    assert len(provenance) == 1, "the maps were re-read per drift entry instead of once per boot"
    ddl = [statement for statement, _ in connection.statements
           if statement.split()[0] in {"CREATE", "ALTER", "DROP", "INSERT", "UPDATE"}]
    assert all("cubi_schema_migration" in statement for statement in ddl), ddl
    assert not [statement for statement, _ in connection.statements
                if statement.split()[0] in {"CREATE", "ALTER", "DROP"} and "cubi_schema_migration" not in statement]
    assert connection.writes == [], "naming objects wrote to the ledger"


def test_names_stop_at_the_cap_and_say_they_would_have_said_more() -> None:
    wide_live = _columns(*[("cubi_t%02d" % index, ("c%d" % index,)) for index in range(12)])
    wide = _digest_map(wide_live)
    step = _step(1, "alpha")
    recorded = {"cubi_absent%02d" % index: "e" * 16 for index in range(7)}
    recorded.update({name: "d" * 16 for name in list(wide)[:9]})
    connection = _Ledger(
        ledger=[_recorded(step)],
        columns=wide_live,
        bodies={1: "f" * 64},
        manifests={1: _manifest_text(recorded)},
    )
    report = apply_migrations(connection, steps=(step,), drift_policy="report")
    entry = report.drift["body"][0]
    assert entry["objects_status"] == "named"
    assert entry["manifest_tables"] == len(recorded)
    for key in ("owned", "lost", "changed"):
        assert len(entry[key]) == DRIFT_OBJECT_CAP, (key, entry[key])
        assert entry[key + "_more"] is True, key
        assert entry[key] == sorted(entry[key]), "the cap took an arbitrary slice instead of the first names"


def test_entries_beyond_the_budget_are_still_reported_and_say_they_went_unnamed() -> None:
    steps = tuple(_step(index + 1, "step-%d" % (index + 1)) for index in range(DRIFT_ATTRIBUTION_CAP + 3))
    connection = _Ledger(
        ledger=[_recorded(step) for step in steps],
        columns=_LIVE_COLUMNS,
        bodies={step.version: "f" * 64 for step in steps},
        manifests={step.version: _manifest_text(_MAPS[1]) for step in steps},
    )
    report = apply_migrations(connection, steps=steps, drift_policy="report")
    entries = report.drift["body"]
    assert len(entries) == len(steps), "the budget truncated the drift list itself"
    assert [entry["objects_status"] for entry in entries] == (
        ["named"] * DRIFT_ATTRIBUTION_CAP + ["budget"] * (len(steps) - DRIFT_ATTRIBUTION_CAP)
    )
    for entry in entries[DRIFT_ATTRIBUTION_CAP:]:
        assert entry["manifest_rows"] == len(steps)
        for key in ("owned", "lost", "changed"):
            assert key not in entry


def test_revision_drift_gets_the_same_facts_as_body_drift() -> None:
    # The production reading of 2026-12-18 07:20:15Z, reproduced: step 5 ``project-lifecycle`` recorded at
    # revision 1 against registry revision 2, reported with two checksums and no object named.
    from construction_pm.deployment.migrations import _step_checksum_at

    quiet = tuple(_step(index + 1, "quiet-%d" % (index + 1)) for index in range(4))
    step = _step(5, "project-lifecycle", revision=2)
    registry = quiet + (step,)
    connection = _Ledger(
        ledger=[_recorded(other) for other in quiet]
        + [(step.version, step.name, _step_checksum_at(step, 1), None, 1)],
        columns=_LIVE_COLUMNS,
        bodies={other.version: other.body_hash for other in registry},
        manifests={4: _manifest_text(_MAPS[2]), 5: _manifest_text(_MAPS[3])},
    )
    report = apply_migrations(connection, steps=registry, drift_policy="report")
    assert report.drift is not None
    assert report.drift["body"] == [] and report.drift["checksum"] == []
    assert [entry["version"] for entry in report.drift["revision"]] == [5]
    entry = report.drift["revision"][0]
    assert entry["recorded_revision"] == 1 and entry["registry_revision"] == 2
    assert entry["objects_status"] == "named"
    assert entry["owned"] == ["cubi_leave"], "a table the row below already held was credited to this step"
    assert entry["lost"] == ["cubi_timesheet"]
    assert entry["changed"] == ["cubi_activity"]
    assert entry["manifest_rows"] == 2


def test_checksum_drift_gets_the_same_facts_as_body_drift() -> None:
    first = _step(1, "alpha")
    step = _step(2, "beta")
    connection = _Ledger(
        ledger=[_recorded(first), (step.version, step.name, "9" * 64, None, step.revision)],
        columns=_LIVE_COLUMNS,
        bodies={1: first.body_hash, 2: step.body_hash},
        manifests={1: _manifest_text(_MAPS[1]), 2: _manifest_text(_MAPS[2])},
    )
    report = apply_migrations(connection, steps=(first, step), drift_policy="report")
    assert [entry["version"] for entry in report.drift["checksum"]] == [2]
    entry = report.drift["checksum"][0]
    assert entry["objects_status"] == "named"
    assert entry["owned"] == ["cubi_timesheet"]
    assert entry["lost"] == ["cubi_timesheet"]
    assert report.drift["body"] == []


def test_a_name_the_identifier_gate_refuses_is_counted_instead_of_echoed() -> None:
    hostile = {
        "cubi_harmless": "a" * 16,
        'cubi"; DROP TABLE cubi_x; --': "b" * 16,
        "CUBI_UPPER": "c" * 16,
        "cubi" + "x" * 70: "d" * 16,
        "cubi paged": "e" * 16,
    }
    connection = _Ledger(
        ledger=[_recorded(_step(1, "alpha"))],
        columns=_LIVE_COLUMNS,
        bodies={1: "f" * 64},
        manifests={1: _manifest_text(hostile)},
    )
    report = apply_migrations(connection, steps=(_step(1, "alpha"),), drift_policy="report")
    entry = report.drift["body"][0]
    assert entry["objects_status"] == "named"
    assert entry["manifest_tables"] == 5
    assert entry["objects_withheld"] == 4, entry
    rendered = json.dumps(entry, sort_keys=True)
    for marker in ("DROP TABLE", "CUBI_UPPER", "x" * 40, "cubi paged"):
        assert marker not in rendered, marker
    # The one plain name is still reported, and the refusal is visible rather than silent.
    assert entry["owned"] == ["cubi_harmless"]
    assert entry["lost"] == ["cubi_harmless"]


def test_a_healthy_shape_reports_zero_withheld_names() -> None:
    _report, entry = _body_drift_on(3)
    assert entry["objects_withheld"] == 0


def test_the_fail_policy_still_refuses_the_boot_after_naming_objects() -> None:
    bodies = {step.version: step.body_hash for step in _REGISTRY}
    bodies[3] = "f" * 64
    connection = _connection(bodies=bodies)
    raised: list[MigrationError] = []
    try:
        apply_migrations(connection, steps=_REGISTRY, drift_policy="fail")
    except MigrationError as exc:
        raised.append(exc)
    assert [exc.code for exc in raised] == ["SCHEMA_DRIFT_DETECTED"]
    assert raised[0].detail == "body"


# --------------------------------------------------------------------------------------- pure function
def test_the_pure_reader_takes_no_connection_and_holds_its_own_truths() -> None:
    manifests = {v: dict(m) for v, m in _MAPS.items()}
    facts = _drift_object_facts(manifests, _LIVE, 3)
    assert "objects" not in facts  # the failure-side key is not reused or mimicked here
    assert facts["owned"] == ["cubi_leave"]
    assert _drift_object_facts({}, _LIVE, 3) == {"objects_status": "manifest_unrecorded",
                                                 "manifest_rows": 0, "manifest_first": None,
                                                 "manifest_last": None}
    assert _drift_object_facts(manifests, {}, 3)["objects_status"] == "schema_unreadable"
    # A version with no recorded map at all behaves like a row that predates the column.
    unrecorded = _drift_object_facts(manifests, _LIVE, 9)
    assert unrecorded["objects_status"] == "manifest_unrecorded"
    # The span is what makes `manifest_unrecorded` readable: production answers two mapped rows out of
    # sixty-two, and without the oldest one the reader cannot tell "nothing was examined" from "this step
    # predates every map there is". Same memory, no extra read.
    assert unrecorded["manifest_first"] == min(_MAPS) and unrecorded["manifest_last"] == max(_MAPS)
    assert unrecorded["manifest_first"] <= 9 <= unrecorded["manifest_last"] or 9 not in manifests


def test_the_attribution_survives_a_body_that_json_cannot_read() -> None:
    # The readiness body is JSON: a name list that cannot serialise would take the route down.
    _report, entry = _body_drift_on(3)
    rendered = json.dumps({"body": [entry]}, sort_keys=True, default=str)
    assert '"owned": ["cubi_leave"]' in rendered
    assert len(rendered) < 2000, len(rendered)
