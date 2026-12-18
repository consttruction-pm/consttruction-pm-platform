"""A structural finding names its objects instead of offering two hashes.

``apply_migrations`` compares the live schema fingerprint against the ``structure_hash`` stamped on
the newest ledger row, and when they disagree it reports ``drift.structural = ["structure"]`` with
``recorded_hash`` and ``current_hash``. That is the whole of the evidence: on the deployed database the
two values are ``421eb7f3d904642b`` and the cold-boot shape of the same registry produces
``0bf5edcddbf59896``, and nothing in the readiness body says which table or column is responsible, so
the standing gap in the deployment register cannot be closed from a read - only from a database
console, which the safety rule forbids.

These tests pin the fix: a per-table digest map is now recorded beside the hash, and a divergence
that has a recorded map is reported with the added, removed and changed table names. Detection is not
weakened - the hash stays the authority for whether there is drift, an unrecorded or malformed map
reports its own limitation rather than an empty diff, and a boot that finds nothing changed writes the
map once and then stops writing.
"""

from __future__ import annotations

import hashlib

from construction_pm.deployment.migrations import (
    MigrationStep,
    _manifest_rows,
    _manifest_text,
    apply_migrations,
    schema_structure,
)


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Database:
    """Answers the reads ``apply_migrations`` performs and remembers every write it is asked for."""

    def __init__(self, ledger=(), columns=(), manifest=None) -> None:
        self.ledger = list(ledger)
        self.columns = list(columns)
        self.manifest = manifest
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
            return _Result([(row[0], None) for row in self.ledger])
        if statement.startswith("SELECT structure_manifest FROM cubi_schema_migration"):
            return _Result([(self.manifest,)] if self.manifest is not None else [])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result(self.columns)
        if statement.startswith("UPDATE") or statement.startswith("INSERT"):
            self.writes.append((statement, tuple(params)))
        return _Result()

    def updates(self) -> list[tuple[str, tuple]]:
        return [entry for entry in self.writes if entry[0].startswith("UPDATE")]


def _columns(*tables: tuple[str, tuple[str, ...]]) -> list[tuple[str, str, str, str, str]]:
    """Catalog rows: one ``text NOT NULL`` column per name, per table, in ordinal order."""

    return [
        (table, column, "text", "NO", "")
        for table, names in tables
        for column in names
    ]


def _fingerprint(columns) -> tuple[str, dict[str, str]]:
    """The live shape's own digest and map, produced by the code under test rather than mirrored."""

    schema_hash, _, per_table = schema_structure(_Database(columns=columns))
    return schema_hash, per_table


def _registry(count: int = 1):
    def _noop(connection) -> None:  # pragma: no cover - never executed by these tests
        ...

    _noop.__module__ = "construction_pm.deployment.migrations"
    return tuple(MigrationStep(index + 1, f"structural-step-{index + 1}", 1, _noop) for index in range(count))


def _recorded(step: MigrationStep, structure_hash: str | None) -> tuple:
    return (step.version, step.name, step.checksum, structure_hash, step.revision)


_BASE = _columns(("cubi_project", ("project_id", "name")), ("cubi_activity", ("activity_id",)))


def test_a_divergence_with_a_recorded_map_names_the_added_and_changed_tables() -> None:
    step = _registry(1)[0]
    recorded_hash, recorded_map = _fingerprint(_BASE)
    # ``cubi_activity`` gains a column and a new table appears; ``cubi_project`` is untouched.
    live = _columns(
        ("cubi_project", ("project_id", "name")),
        ("cubi_activity", ("activity_id", "status")),
        ("cubi_timesheet", ("timesheet_id",)),
    )
    connection = _Database(ledger=[_recorded(step, recorded_hash)], columns=live,
                           manifest=_manifest_text(recorded_map))

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    assert report.drift is not None
    assert report.drift["structural"] == ["structure"]
    finding = report.drift["structural_diff"]
    assert finding["status"] == "named"
    assert finding["added"] == ["cubi_timesheet"]
    assert finding["changed"] == ["cubi_activity"]
    assert finding["removed"] == []
    assert report.ok is True


def test_a_table_that_disappeared_is_reported_as_removed() -> None:
    step = _registry(1)[0]
    recorded_hash, recorded_map = _fingerprint(_BASE)
    live = _columns(("cubi_project", ("project_id", "name")))
    connection = _Database(ledger=[_recorded(step, recorded_hash)], columns=live,
                           manifest=_manifest_text(recorded_map))

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    assert report.drift is not None and report.drift["structural"] == ["structure"]
    assert report.drift["structural_diff"]["removed"] == ["cubi_activity"]
    assert report.drift["structural_diff"]["added"] == []


def test_a_baseline_row_without_a_recorded_map_reports_its_own_limitation() -> None:
    step = _registry(1)[0]
    recorded_hash, _ = _fingerprint(_BASE)
    live = _columns(("cubi_project", ("project_id", "name", "extra")), ("cubi_activity", ("activity_id",)))
    connection = _Database(ledger=[_recorded(step, recorded_hash)], columns=live, manifest=None)

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    finding = report.drift["structural_diff"]
    # The divergence is still reported, still with both hashes, and NOT with an empty object list
    # that would read as "nothing moved".
    assert report.drift["structural"] == ["structure"]
    assert finding["status"] == "manifest_unrecorded"
    assert finding["added"] == finding["removed"] == finding["changed"] == []
    assert report.drift["recorded_hash"] == recorded_hash[:16]
    # And the unreadable baseline is not silently overwritten with today's shape while it diverges.
    assert [entry for entry in connection.updates() if "structure_manifest" in entry[0]] == []


def test_a_malformed_recorded_map_is_read_as_absent_not_as_an_exception() -> None:
    step = _registry(1)[0]
    recorded_hash, _ = _fingerprint(_BASE)
    live = _columns(("cubi_project", ("project_id",)), ("cubi_activity", ("activity_id", "status")))
    connection = _Database(ledger=[_recorded(step, recorded_hash)], columns=live, manifest="{not json")

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    assert report.drift is not None
    assert report.drift["structural_diff"]["status"] == "manifest_unrecorded"


def test_an_idle_boot_records_the_map_once_and_then_stops_writing_it() -> None:
    step = _registry(1)[0]
    recorded_hash, recorded_map = _fingerprint(_BASE)
    connection = _Database(ledger=[_recorded(step, recorded_hash)], columns=_BASE, manifest=None)

    first = apply_migrations(connection, steps=(step,), drift_policy="report")

    assert first.drift is None
    stamps = [entry for entry in connection.updates() if "structure_manifest=%s WHERE version=%s" in entry[0]
              and "structure_hash" not in entry[0]]
    assert len(stamps) == 1, connection.updates()
    assert stamps[0][1] == (_manifest_text(recorded_map), step.version)
    # Nothing was claimed to have migrated: the ledger gained no applied step.
    assert first.applied == ()

    connection.manifest = _manifest_text(recorded_map)
    second = apply_migrations(connection, steps=(step,), drift_policy="report")
    assert second.drift is None
    manifest_writes = [entry for entry in connection.updates() if "structure_manifest" in entry[0]]
    assert len(manifest_writes) == 1, "a converged database rewrote its manifest on every boot"


def test_a_step_that_applies_stamps_the_hash_and_the_map_in_one_statement() -> None:
    step = _registry(1)[0]
    connection = _Database(ledger=[], columns=_BASE)

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    assert [entry["version"] for entry in report.applied] == [1]
    stamps = [entry for entry in connection.updates() if "structure_hash=%s" in entry[0]]
    assert len(stamps) == 1, connection.updates()
    statement, params = stamps[0]
    assert "structure_manifest=%s" in statement, statement
    live_hash, live_map = _fingerprint(_BASE)
    assert params == (live_hash, _manifest_text(live_map), 1)
    assert report.drift is None


def test_the_hash_remains_the_authority_when_the_map_would_disagree() -> None:
    step = _registry(1)[0]
    base_hash, _ = _fingerprint(_BASE)
    connection = _Database(
        ledger=[_recorded(step, base_hash)],
        columns=_BASE,
        manifest=_manifest_text({"cubi_project": "deadbeefdeadbeef", "cubi_activity": "0123456789abcdef"}),
    )

    report = apply_migrations(connection, steps=(step,), drift_policy="report")

    # A map that disagrees with a hash that agrees is a stale annotation, not drift: the finding is
    # not manufactured from the map, and the boot stays silent about it.
    assert report.drift is None
    assert [entry for entry in connection.updates() if "structure_manifest" in entry[0]] == []


def test_a_manifest_round_trips_sorted_and_decodes_back_to_the_same_map() -> None:
    digests = {"zeta": "aaaa", "alpha": "bbbb", "mid": "cccc"}
    text = _manifest_text(digests)
    assert text == _manifest_text(dict(reversed(list(digests.items()))))
    assert text.startswith('{"alpha"')
    assert _manifest_rows(text) == digests
    assert _manifest_rows("") is None and _manifest_rows(None) is None
    assert _manifest_rows("[]") is None and _manifest_rows("{}") is None


def test_a_digest_map_changes_only_when_a_tables_columns_change() -> None:
    first = _columns(("t", ("a", "b")), ("u", ("c",)))
    reordered = _columns(("u", ("c",)), ("t", ("a", "b")))
    same = _columns(("t", ("a", "b")), ("u", ("c",)))
    wider = _columns(("t", ("a", "b", "extra")), ("u", ("c",)))

    base_hash, base_map = _fingerprint(first)[0], _fingerprint(first)[1]
    assert _fingerprint(reordered)[1] == base_map, "per-table digests depend on table order"
    assert _fingerprint(same)[0] == base_hash, "the whole-schema hash moved for an identical shape"
    assert _fingerprint(wider)[1]["t"] != base_map["t"], "adding a column left the table digest alone"
    assert _fingerprint(wider)[1]["u"] == base_map["u"], "an untouched table was reported as changed"
    assert _fingerprint(wider)[0] != base_hash


def test_a_ledger_that_predates_the_column_is_widened_idempotently() -> None:
    step = _registry(1)[0]
    connection = _Database(ledger=[], columns=_BASE)

    apply_migrations(connection, steps=(step,), drift_policy="report")

    widens = [entry[0] for entry in connection.statements
              if entry[0].startswith("ALTER TABLE cubi_schema_migration ADD COLUMN IF NOT EXISTS")]
    assert any("structure_manifest TEXT" in statement for statement in widens), widens
    # Four nullable widenings, no DROP, and the fresh CREATE carries the column too.
    assert len(widens) == 4, widens
    create = [entry[0] for entry in connection.statements if entry[0].startswith("CREATE TABLE IF NOT EXISTS cubi_schema_migration")]
    assert len(create) == 1 and "structure_manifest TEXT" in create[0]
    assert not [statement for statement, _ in connection.statements if "DROP" in statement.upper()]


def _hash_of(columns) -> str:
    digest = hashlib.sha256()
    for table, column, data_type, nullable, default in columns:
        digest.update(f"{table}.{column}:{data_type}:{nullable}:{default}\n".encode("utf-8"))
    return digest.hexdigest()


def test_the_recorded_hash_format_is_the_one_the_reader_compares() -> None:
    # Guards the fixture itself: ``_fingerprint`` is the product's own computation, so if the line
    # format ever changes the planted hash below must change with it rather than silently drift.
    assert _fingerprint(_BASE)[0] == _hash_of(_BASE)
