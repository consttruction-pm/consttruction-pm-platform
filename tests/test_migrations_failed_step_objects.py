"""A failed migration step names the objects its own error reported, and says if they exist.

Row 64 put the step outcomes on the readiness body; this unit answers the question an operator asks
next. When PR #2439's re-run took production's ``idempotency_key`` column with it, the signature
``UndefinedColumn:42703`` said a step died over a missing object and said nothing about which one,
whether the relation above it survived, or which recorded step was supposed to have created it. The
three answers come from data the code already holds - psycopg's structured error fields, one bounded
catalog read, and the per-table manifests row 63 started stamping - and they arrive under the same
whitelist that keeps a DSN out of an unauthenticated body.

Run:  PYTHONPATH=src pytest -q tests/test_migrations_failed_step_objects.py
"""

from __future__ import annotations

import json
from typing import Any

from construction_pm.deployment.migrations import (
    FAILURE_OBJECT_CAP,
    MigrationStep,
    _failure_objects,
    apply_migrations,
)

_DSN_SENTENCE = (
    "while connecting to postgres://cubi:sekret@db.internal.supabase.co:5432/construction_pm"
)
_SECRETS = ("sekret", "supabase", "db.internal", "postgres://", "5432")


class _Diag:
    """A stand-in for psycopg's Diagnostic: only the fields a real server filled are set."""

    def __init__(self, **fields: str) -> None:
        for key, value in fields.items():
            setattr(self, key, value)


class _DriverError(RuntimeError):
    """Shaped like ``psycopg.errors.UndefinedColumn``: a message, a SQLSTATE and a ``diag``."""

    def __init__(self, message: str, *, sqlstate: str = "42703", diag: Any = None) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate
        if diag is not None:
            self.diag = diag


class _RaisingDiagError(RuntimeError):
    """A half-built error object whose ``diag`` property blows up when read."""

    @property
    def diag(self):  # type: ignore[no-redef]
        raise TypeError("no result behind this error")


class _Rows:
    rowcount = 1

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Database:
    """Answers the registry's reads, the two attribution reads, and remembers every statement.

    ``catalog`` is the live shape as ``{relation: [columns]}``; the attribution read is served from
    it, so a test can also prove the query was bound to the named relations rather than to the whole
    catalog. ``manifests`` is what the ledger holds for ``version -> structure_manifest``.
    ``fail_catalog`` makes that one read raise, as it does on an aborted transaction.
    """

    def __init__(
        self,
        *,
        ledger=(),
        columns=(),
        catalog=None,
        manifests=None,
        fail_catalog=False,
    ) -> None:
        self.rows: list[tuple] = list(ledger)
        self.columns = list(columns)
        self.bodies: dict[int, str] = {}
        self.catalog = dict(catalog or {})
        self.manifests = dict(manifests or {})
        self.fail_catalog = fail_catalog
        self.statements: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append((statement, tuple(params)))
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Rows(self.rows)
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            return _Rows(sorted(self.bodies.items()))
        if statement.startswith("SELECT version, structure_manifest FROM cubi_schema_migration"):
            return _Rows(sorted(self.manifests.items()))
        if statement.startswith("SELECT structure_manifest FROM cubi_schema_migration"):
            return _Rows()
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Rows(self.columns)
        if statement.startswith("SELECT table_name, column_name FROM information_schema.columns"):
            if self.fail_catalog:
                raise RuntimeError("current transaction is aborted")
            wanted = set(params[0]) if params else set()
            return _Rows(
                [
                    (relation, column)
                    for relation, columns in sorted(self.catalog.items())
                    if relation in wanted
                    for column in columns
                ]
            )
        if statement.startswith("INSERT INTO cubi_schema_migration"):
            version, name, checksum, revision, body_hash = params[:5]
            self.rows.append((version, name, checksum, None, revision))
            self.bodies[version] = body_hash
        elif statement.startswith("UPDATE cubi_schema_migration SET body_hash"):
            self.bodies[params[1]] = params[0]
        return _Rows()

    def objects_reads(self) -> list[tuple[str, tuple]]:
        return [entry for entry in self.statements if "table_name = ANY" in entry[0]]


def _steps(*raisers: tuple[int, BaseException]) -> tuple[MigrationStep, ...]:
    """A contiguous three-step registry whose numbered versions raise the given errors.

    Accepts one pair written out (``_steps(2, error)``) or several wrapped (``_steps((1, a), (3, b))``).
    """

    if len(raisers) == 2 and isinstance(raisers[0], int):
        raisers = (raisers,)  # type: ignore[assignment]
    named = dict(raisers)

    def build(version: int):
        error = named.get(version)

        def run(connection: Any) -> None:
            if error is not None:
                raise error

        return run

    return tuple(
        MigrationStep(version, f"step{version}", 1, build(version)) for version in (1, 2, 3)
    )


def _boot(steps, connection) -> dict[str, object]:
    return apply_migrations(connection, steps=steps, drift_policy="report").outcomes()


def _failed(summary: dict[str, object], index: int = 0) -> dict[str, object]:
    return summary["failed_steps"][index]


def _undefined_column() -> _DriverError:
    return _DriverError(
        'column "idempotency_key" of relation "cubi_task_queue" does not exist',
        diag=_Diag(column_name="idempotency_key", table_name="cubi_task_queue"),
    )


def test_a_column_the_driver_names_arrives_with_its_relation_and_its_verdict() -> None:
    steps = _steps((2, _undefined_column()))
    connection = _Database(catalog={"cubi_task_queue": ["id", "state"]})

    summary = _boot(steps, connection)

    assert _failed(summary)["objects"] == [
        {
            "kind": "column",
            "name": "idempotency_key",
            "relation": "cubi_task_queue",
            "present": False,
            "recorded_by": None,
        },
        # The relation is reported beside the column on purpose: ``present: false`` on a column says
        # nothing about whether its table survived, and that is the difference between a lost
        # widening and a lost component.
        {
            "kind": "relation",
            "name": "cubi_task_queue",
            "relation": "cubi_task_queue",
            "present": True,
            "recorded_by": None,
        },
    ]
    assert _failed(summary)["objects_status"] == "named"
    assert _failed(summary)["objects_more"] is False


def test_a_lost_column_and_a_lost_relation_do_not_read_the_same() -> None:
    column_steps = _steps((2, _undefined_column()))
    relation_steps = _steps(
        2, _DriverError('relation "field_operation" does not exist', sqlstate="42P01")
    )

    column = _failed(_boot(column_steps, _Database(catalog={"cubi_task_queue": ["id"]})))
    relation = _failed(_boot(relation_steps, _Database(catalog={})))

    assert (column["signature"], column["objects"][0]["kind"]) == ("_DriverError:42703", "column")
    assert (
        relation["signature"],
        relation["objects"][0]["kind"],
        relation["objects"][0]["relation"],
    ) == ("_DriverError:42P01", "relation", "field_operation")
    # The widening step's own table is served and its column is not - the distinction a witness
    # cannot make from the signature, and cannot make from table_count either.
    assert column["objects"][0]["present"] is False
    assert relation["objects"][0]["present"] is False


def test_the_statement_that_took_production_down_names_the_column_and_no_relation() -> None:
    # The verbatim 2026-12-14 outage statement: ``psycopg.errors.UndefinedColumn: column
    # "idempotency_key" does not exist``, SQLSTATE 42703, from the index build inside step 12's
    # ``_initialize_ai_actions`` (the register's #2439 row, @``bootstrap-failure-record-2439.json``).
    # For that statement shape Postgres sends the column and no relation, so the honest reading is a
    # name with a null verdict and no catalog query - not a guessed table.
    steps = _steps(2, _DriverError('column "idempotency_key" does not exist', sqlstate="42703"))
    connection = _Database(catalog={"ai_action_proposals": ["tenant_id", "project_id"]})

    entry = _failed(_boot(steps, connection))

    assert entry["signature"] == "_DriverError:42703"
    assert entry["objects"] == [
        {
            "kind": "column",
            "name": "idempotency_key",
            "relation": None,
            "present": None,
            "recorded_by": None,
        }
    ]
    assert entry["objects_status"] == "named"
    assert connection.objects_reads() == []


def test_the_structured_fields_win_and_the_message_contributes_nothing_else() -> None:
    steps = _steps(
        (
            2,
            _DriverError(
                'column "other_column" of relation "other_table" does not exist; '
                'DETAIL: while planning relation "shadow_table"',
                diag=_Diag(column_name="idempotency_key", table_name="cubi_task_queue"),
            ),
        )
    )

    summary = _boot(steps, _Database(catalog={}))
    body = json.dumps(summary, sort_keys=True)

    assert [entry["name"] for entry in _failed(summary)["objects"]] == [
        "idempotency_key",
        "cubi_task_queue",
    ]
    assert [entry["kind"] for entry in _failed(summary)["objects"]] == ["column", "relation"]
    for ignored in ("shadow_table", "other_table", "other_column", "DETAIL"):
        assert ignored not in body


def test_a_relation_phrase_in_the_message_names_the_object_when_fields_are_empty() -> None:
    # Older servers report 42P01 with no diagnostic fields at all, and Postgres uses the word
    # "relation" for a table, a view and an index alike.
    steps = _steps(2, _DriverError('relation "field_operation" does not exist', sqlstate="42P01"))

    summary = _boot(steps, _Database(catalog={}))

    assert _failed(summary)["objects"] == [
        {
            "kind": "relation",
            "name": "field_operation",
            "relation": "field_operation",
            "present": False,
            "recorded_by": None,
        }
    ]


def test_the_query_binds_only_the_relations_the_error_mentioned() -> None:
    steps = _steps(
        2,
        _DriverError(
            'column "amount" of relation "p6_financial_period" does not exist',
            diag=_Diag(column_name="amount", table_name="p6_financial_period"),
        ),
    )
    connection = _Database(
        catalog={
            "p6_financial_period": ["id"],
            "identity_users": ["id"],
            "project": ["id"],
        }
    )

    _boot(steps, connection)

    reads = connection.objects_reads()
    assert len(reads) == 1
    assert reads[0][1] == (["p6_financial_period"],)
    assert "?" not in reads[0][0]
    assert "DROP" not in reads[0][0].upper()


def test_an_ordinary_python_error_asks_the_database_nothing() -> None:
    steps = _steps(2, ValueError("the register refused the row"))
    connection = _Database(catalog={"project": ["id"]})

    summary = _boot(steps, connection)

    assert _failed(summary)["objects_status"] == "unqualified"
    assert _failed(summary)["objects"] == []
    assert connection.objects_reads() == []
    assert not [
        statement
        for statement, _ in connection.statements
        if statement.startswith("SELECT version, structure_manifest")
    ]


def test_a_diag_property_that_raises_falls_back_to_the_named_phrases() -> None:
    steps = _steps(2, _RaisingDiagError('relation "project" does not exist'))
    connection = _Database(catalog={"project": ["id"]})

    summary = _boot(steps, connection)

    assert _failed(summary)["objects_status"] == "named"
    assert [entry["name"] for entry in _failed(summary)["objects"]] == ["project"]
    assert _failed(summary)["objects"][0]["present"] is True
    assert connection.objects_reads(), "the fallback still measures the live shape"


def test_a_credential_in_the_sentence_is_not_an_object() -> None:
    steps = _steps(2, _DriverError('relation "cubi_task_queue" does not exist ' + _DSN_SENTENCE))

    body = json.dumps(_boot(steps, _Database(catalog={})), sort_keys=True)

    assert "cubi_task_queue" in body
    for secret in _SECRETS:
        assert secret not in body


def test_a_name_that_is_not_a_plain_identifier_is_dropped() -> None:
    steps = _steps(
        2,
        _DriverError(
            'relation "Weird Table; DROP" does not exist',
            diag=_Diag(table_name='"Weird Table; DROP"'),
        ),
    )
    connection = _Database(catalog={})

    summary = _boot(steps, connection)

    assert _failed(summary)["objects"] == []
    assert _failed(summary)["objects_status"] == "unqualified"
    assert connection.objects_reads() == []


def test_recorded_by_names_the_lowest_step_whose_manifest_held_the_relation() -> None:
    widened = json.dumps({"cubi_task_queue": "aaaaaaaaaaaaaaaa"})
    steps = _steps((3, _undefined_column()))
    connection = _Database(
        catalog={"cubi_task_queue": ["id"]},
        manifests={11: json.dumps({"project": "bbbbbbbbbbbbbbbb"}), 12: widened, 13: widened},
    )

    summary = _boot(steps, connection)

    assert [entry["recorded_by"] for entry in _failed(summary)["objects"]] == [12, 12]
    assert _failed(summary)["manifest_rows"] == 3


def test_an_unrecorded_provenance_reads_differently_from_an_uncreated_relation() -> None:
    steps = _steps(2, _DriverError('relation "brand_new_table" does not exist', sqlstate="42P01"))

    empty = _failed(_boot(steps, _Database()))
    recorded = _failed(
        _boot(steps, _Database(manifests={9: json.dumps({"project": "cccccccccccccccc"})}))
    )

    assert empty["manifest_rows"] == 0
    assert recorded["manifest_rows"] == 1
    assert empty["objects"][0]["recorded_by"] is None
    assert recorded["objects"][0]["recorded_by"] is None


def test_a_constraint_or_a_type_gets_a_name_and_no_invented_verdict() -> None:
    steps = _steps(
        2,
        _DriverError(
            'constraint "ck_period_open" violates a rule',
            sqlstate="42830",
            diag=_Diag(
                constraint_name="ck_period_open",
                table_name="p6_financial_period",
                datatype_name="timestamptz",
            ),
        ),
    )
    connection = _Database(catalog={"p6_financial_period": ["id"]})

    objects = _failed(_boot(steps, connection))["objects"]

    assert [entry["kind"] for entry in objects] == ["relation", "constraint", "type"]
    assert [entry["present"] for entry in objects] == [True, None, None]


def test_more_objects_than_the_cap_are_reported_as_capped_and_still_counted() -> None:
    names = ["t_alpha", "t_beta", "t_gamma", "t_delta", "t_epsilon", "t_zeta", "t_eta", "t_theta"]
    steps = _steps(2, _DriverError(" ".join(f'relation "{name}" absent' for name in names)))
    connection = _Database(catalog={})

    entry = _failed(_boot(steps, connection))

    assert [obj["name"] for obj in entry["objects"]] == names[:FAILURE_OBJECT_CAP]
    assert entry["objects_more"] is True


def test_a_catalog_read_that_fails_degrades_the_verdict_and_not_the_boot() -> None:
    steps = _steps(2, _DriverError('relation "project" does not exist', sqlstate="42P01"))
    connection = _Database(catalog={}, fail_catalog=True)

    summary = _boot(steps, connection)

    assert _failed(summary)["objects_status"] == "unreadable"
    assert _failed(summary)["objects"][0]["present"] is None
    assert summary["applied_versions"] == [1, 3]
    assert summary["failed"] == 1


def test_two_failing_steps_each_report_their_own_objects() -> None:
    steps = _steps(
        (1, _DriverError('relation "alpha_table" does not exist', sqlstate="42P01")),
        (3, _undefined_column()),
    )
    connection = _Database(catalog={"cubi_task_queue": ["id"]})

    summary = _boot(steps, connection)

    assert summary["failed"] == 2
    assert [entry["version"] for entry in summary["failed_steps"]] == [1, 3]
    assert summary["failed_steps"][0]["objects"][0]["kind"] == "relation"
    assert summary["failed_steps"][1]["objects"][0]["kind"] == "column"
    assert summary["failed_steps"][1]["objects"][0]["present"] is False


def test_a_healthy_boot_asks_the_catalog_nothing_about_objects() -> None:
    steps = _steps()
    connection = _Database(catalog={"project": ["id"]})

    summary = _boot(steps, connection)

    assert summary["failed"] == 0
    assert connection.objects_reads() == []
    assert summary["head_reached"] is True


def test_the_extraction_helper_never_returns_the_message_it_read() -> None:
    entries, more = _failure_objects(
        _DriverError('column "state" of relation "project" is ambiguous ' + _DSN_SENTENCE)
    )

    assert more is False
    assert [(entry["kind"], entry["name"], entry["relation"]) for entry in entries] == [
        ("column", "state", "project"),
        ("relation", "project", "project"),
    ]
    assert "sekret" not in json.dumps(entries, sort_keys=True)


def test_the_facts_stay_bounded_when_a_step_names_every_table_it_knows() -> None:
    wide = _DriverError(
        "relation " + " relation ".join(f'"t{i}"' for i in range(40)), sqlstate="42P01"
    )

    entries, more = _failure_objects(wide)

    assert len(entries) == FAILURE_OBJECT_CAP
    assert more is True


def test_the_readiness_shape_of_a_failure_is_still_json_and_still_small() -> None:
    steps = _steps(
        2,
        _DriverError(
            'column "idempotency_key" of relation "cubi_task_queue" does not exist '
            + _DSN_SENTENCE,
            diag=_Diag(column_name="idempotency_key", table_name="cubi_task_queue"),
        ),
    )
    connection = _Database(catalog={"cubi_task_queue": ["id"]})

    body = json.dumps({"schema": {"migration": _boot(steps, connection)}}, sort_keys=True)
    decoded = json.loads(body)["schema"]["migration"]

    assert len(body) < 1500
    assert decoded["failed_steps"][0]["objects"][0]["present"] is False
    for secret in _SECRETS:
        assert secret not in body
