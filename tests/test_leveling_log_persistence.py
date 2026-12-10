"""The leveling-log register (SCH-005): one immutable row per leveling run.

The register exists to make a leveling run reproducible later, so the properties
worth testing are the ones the log's claim depends on:

* a resubmitted run is a replay, not a second record (the read model re-evaluates a
  snapshot per query, so the same calculation legitimately arrives many times);
* two different documents for one run is a conflict worth raising, not a row worth
  adding -- that is two code paths disagreeing about what the run produced;
* there is no way to rewrite or remove a row, because a log is evidence about a run;
* tenant and project scope is carried by the row, so a scoped read cannot cross it.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.leveling_log import (
    LevelingLogError,
    RunIdentity,
    leveling_log_from_run,
)
from construction_pm.leveling_log_persistence import (
    DEFAULT_LIST_LIMIT,
    LIST_LIMIT_MAX,
    SQLiteLevelingLogStore,
)
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    OverAllocation,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)

SNAPSHOT_HASH = "a" * 64
TENANT = "T-1"
PROJECT = "P-1"
BASE_TIME = datetime(2026, 12, 7, 9, 30, 0, tzinfo=timezone.utc)


def _leveling_input() -> SchedulerLevelingInput:
    rows = (
        LevelingActivity(
            activity_id="A",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=4,
            resource_demands=(
                ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),
            ),
        ),
        LevelingActivity(
            activity_id="B",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=0,
            resource_demands=(
                ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),
            ),
        ),
    )
    return SchedulerLevelingInput(
        forward_activities=rows,
        backward_activities=tuple(
            BackwardLevelingActivity(
                activity_id=row.activity_id,
                early_start=row.start,
                early_finish=row.finish,
                late_start=row.start,
                late_finish=row.finish,
                resource_demands=row.resource_demands,
                total_float=row.total_float,
            )
            for row in rows
        ),
        capacities=(
            ResourceCapacity("R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64),
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
    )


def _conflict(excess: str = "8") -> OverAllocation:
    value = Decimal(excess)
    return OverAllocation(
        "R-1",
        date(2026, 10, 19),
        Decimal("8") + value,
        Decimal("8"),
        Decimal("8"),
        value,
    )


def lid(hex_digit: str) -> str:
    """A log id is 16 hex characters, exactly as the service derives one."""

    return "ll-" + hex_digit * 16


def _log(run_hex: str, *, tenant_id: str = TENANT, project_id: str = PROJECT, **overrides):
    kwargs = {
        "log_id": lid(run_hex),
        "run": RunIdentity(
            snapshot_id=f"S-{run_hex}",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity=f"calc-{run_hex}",
            calculation_run_identity=run_hex * 16,
            project_revision=7,
            mode="DATE_BASED",
        ),
        "leveling_input": _leveling_input(),
        "conflicts_before": (_conflict(),),
    }
    kwargs.update(overrides)
    return leveling_log_from_run(**kwargs)


@pytest.fixture
def store():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    subject = SQLiteLevelingLogStore(connection)
    subject.initialize()
    yield subject
    connection.close()


def _insert(store, log, *, tenant_id=TENANT, project_id=PROJECT, actor="U-1", at=BASE_TIME):
    return store.insert(log, tenant_id=tenant_id, project_id=project_id, actor_user_id=actor, now=at)


# ------------------------------------------------------------- the schema


def test_initialising_the_register_twice_is_what_a_restart_does(store):
    connection = store.connection
    store.initialize()
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'leveling_logs'"
        )
    }
    assert tables == {"leveling_logs"}
    assert store.list_logs(tenant_id=TENANT, project_id=PROJECT) == ()
    indexes = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'leveling_logs'"
        )
    }
    # The run-identity index is the one that makes a replay impossible to duplicate.
    assert {"ix_leveling_logs_run", "ix_leveling_logs_recent", "ix_leveling_logs_verdict"} <= indexes


def test_a_recorded_row_carries_the_scope_and_the_digest_of_what_it_asserts(store):
    log = _log("1")
    stored, created = _insert(store, log)
    assert created is True
    assert stored.canonical() == log.canonical()
    row = store.connection.execute(
        "SELECT * FROM leveling_logs WHERE tenant_id = ? AND project_id = ?",
        (TENANT, PROJECT),
    ).fetchone()
    assert row["log_id"] == log.log_id
    assert row["snapshot_id"] == "S-1"
    assert row["project_revision"] == 7
    assert row["mode"] == "DATE_BASED"
    assert row["verdict"] == "feasible"
    assert row["conflict_count"] == 1
    assert row["moved_activity_count"] == 0
    assert row["logged_by"] == "U-1"
    assert row["logged_at"] == BASE_TIME.isoformat()
    assert row["canonical_sha256"] == hashlib.sha256(log.canonical().encode("utf-8")).hexdigest()
    assert json.loads(row["document_json"])["log_id"] == log.log_id
    # Scope lives in columns, never inside the document that is supposed to be portable.
    assert "tenant_id" not in json.loads(row["document_json"])


# ---------------------------------------------------------------- replay


def test_resubmitting_the_same_run_is_a_replay_not_a_second_record(store):
    log = _log("2")
    first, created = _insert(store, log)
    assert (first.log_id, created) == (log.log_id, True)

    again, recreated = _insert(
        store, log, actor="U-OTHER", at=BASE_TIME + timedelta(minutes=30)
    )
    assert recreated is False
    assert again.canonical() == log.canonical()
    # The stored row keeps the authorship and time of the run that got there first:
    # a replay must not rewrite history to look like it happened later.
    assert store.get(tenant_id=TENANT, project_id=PROJECT, log_id=log.log_id)[1] == (
        BASE_TIME.isoformat()
    )
    assert store.connection.execute(
        "SELECT COUNT(*) FROM leveling_logs"
    ).fetchone()[0] == 1


def test_two_different_documents_for_one_run_is_a_conflict_worth_raising(store):
    log = _log("3")
    _insert(store, log)
    drifted = _log("3", conflicts_before=(_conflict("12"),))
    assert drifted.content_hash() != log.content_hash()
    with pytest.raises(LevelingLogError) as refused:
        _insert(store, drifted)
    assert refused.value.code == "LEVELING_LOG_RUN_CONFLICT"
    assert refused.value.status == 409
    assert refused.value.detail == log.run.calculation_run_identity
    # The refusal leaves the register exactly as it was.
    assert store.find_by_run(
        tenant_id=TENANT, project_id=PROJECT, calculation_run_identity=log.run.calculation_run_identity
    )[0].canonical() == log.canonical()


def test_a_reused_log_id_on_a_different_run_is_refused(store):
    first = _log("4")
    _insert(store, first)
    other = _log("5", log_id=first.log_id)
    with pytest.raises(LevelingLogError) as refused:
        _insert(store, other)
    assert refused.value.code == "LEVELING_LOG_ID_TAKEN"
    assert refused.value.status == 409
    assert store.connection.execute("SELECT COUNT(*) FROM leveling_logs").fetchone()[0] == 1


# ---------------------------------------------------------------- reads


def test_an_unknown_log_is_a_404_not_an_empty_document(store):
    with pytest.raises(LevelingLogError) as refused:
        store.get(tenant_id=TENANT, project_id=PROJECT, log_id=lid("f"))
    assert refused.value.code == "LEVELING_LOG_NOT_FOUND"
    assert refused.value.status == 404
    assert (
        store.find_by_run(
            tenant_id=TENANT, project_id=PROJECT, calculation_run_identity=lid("f")[3:]
        )
        is None
    )


def test_the_register_is_a_history_read_newest_first(store):
    for index in range(4):
        _insert(
            store,
            _log(hex(index + 1)[2:]),
            at=BASE_TIME + timedelta(minutes=index),
        )
    listed = store.list_logs(tenant_id=TENANT, project_id=PROJECT)
    assert [log.log_id for log, _ in listed] == [lid("4"), lid("3"), lid("2"), lid("1")]
    assert [stamp for _, stamp in listed] == sorted(
        (stamp for _, stamp in listed), reverse=True
    )
    assert len(listed) == 4
    # An explicit page size is honoured, and the default is a page not a dump.
    assert len(store.list_logs(tenant_id=TENANT, project_id=PROJECT, limit=2)) == 2
    assert DEFAULT_LIST_LIMIT == 50 and LIST_LIMIT_MAX == 200


def test_two_runs_in_the_same_instant_still_page_deterministically(store):
    for hex_digit in ("a", "b"):
        _insert(store, _log(hex_digit))
    first = [log.log_id for log, _ in store.list_logs(tenant_id=TENANT, project_id=PROJECT)]
    again = [log.log_id for log, _ in store.list_logs(tenant_id=TENANT, project_id=PROJECT)]
    assert first == again == [lid("b"), lid("a")]


def test_the_verdict_filter_answers_the_question_the_window_asks(store):
    _insert(store, _log("1"))
    _insert(store, _log("6", forward_shifts=(), residual_over_allocations=(_conflict(),)))
    over = store.list_logs(tenant_id=TENANT, project_id=PROJECT, verdict="over-allocated")
    assert [log.feasibility.verdict for log, _ in over] == ["over-allocated"]
    assert over[0][0].log_id == lid("6")
    assert over[0][0].feasibility.deferred_activity_count == 1
    # The note survives the round trip through the stored document.
    assert [
        (item.activity_id, item.resource_id, item.reason, item.still_over_allocated)
        for item in over[0][0].deferred
    ] == [("A", "R-1", "no-accepted-shift", True)]
    assert over[0][0].feasibility.moved_activity_count == 0
    assert [
        log.log_id for log, _ in store.list_logs(tenant_id=TENANT, project_id=PROJECT, verdict="feasible")
    ] == [lid("1")]
    assert store.list_logs(tenant_id=TENANT, project_id=PROJECT, verdict="nothing") == ()


@pytest.mark.parametrize("limit", [0, -1, True, LIST_LIMIT_MAX + 1, "50", None])
def test_a_page_size_that_cannot_be_a_page_is_refused_before_the_query(store, limit):
    with pytest.raises(LevelingLogError) as refused:
        store.list_logs(tenant_id=TENANT, project_id=PROJECT, limit=limit)
    assert refused.value.code == "LEVELING_LOG_LIMIT"
    assert refused.value.status == 400


# ----------------------------------------------------------------- scope


@pytest.mark.parametrize(
    "call",
    [
        lambda store: store.get(tenant_id="", project_id=PROJECT, log_id="ll-" + "1" * 16),
        lambda store: store.find_by_run(tenant_id=TENANT, project_id="", calculation_run_identity="1"),
        lambda store: store.list_logs(tenant_id="", project_id=PROJECT),
        lambda store: store.insert(
            _log("7"), tenant_id="", project_id=PROJECT, actor_user_id="U-1", now=BASE_TIME
        ),
    ],
)
def test_no_read_or_write_happens_without_a_tenant_and_project(store, call):
    with pytest.raises(LevelingLogError) as refused:
        call(store)
    assert refused.value.code == "LEVELING_LOG_SCOPE_REQUIRED"
    assert refused.value.status == 403


def test_two_tenants_running_the_same_calculation_keep_their_own_logs(store):
    log = _log("8")
    _insert(store, log, tenant_id="T-ONE")
    # Same identity, same content: another tenant's register is a separate history,
    # so this is an insert there rather than a replay of the first row.
    _, created = _insert(store, log, tenant_id="T-TWO")
    assert created is True
    assert [entry.log_id for entry, _ in store.list_logs(tenant_id="T-ONE", project_id=PROJECT)] == [
        log.log_id
    ]
    assert store.get(tenant_id="T-ONE", project_id=PROJECT, log_id=log.log_id)[0].log_id == log.log_id
    with pytest.raises(LevelingLogError) as refused:
        store.get(tenant_id="T-THREE", project_id=PROJECT, log_id=log.log_id)
    assert refused.value.code == "LEVELING_LOG_NOT_FOUND"
    # The same holds across projects inside one tenant.
    _insert(store, log, tenant_id="T-ONE", project_id="P-OTHER")
    assert [entry.log_id for entry, _ in store.list_logs(tenant_id="T-ONE", project_id="P-OTHER")] == [
        log.log_id
    ]
    assert [entry.log_id for entry, _ in store.list_logs(tenant_id="T-ONE", project_id=PROJECT)] == [
        log.log_id
    ]


# ------------------------------------------------------------ immutability


def test_the_register_offers_no_way_to_rewrite_or_erase_a_run(store):
    _insert(store, _log("9"))
    for forbidden in ("update", "upsert", "delete", "remove", "truncate", "save"):
        assert not hasattr(store, forbidden), forbidden
        assert not hasattr(SQLiteLevelingLogStore, forbidden), forbidden
    columns = {
        row[1]
        for row in store.connection.execute("PRAGMA table_info(leveling_logs)")
    }
    assert {"document_json", "canonical_sha256", "logged_by", "logged_at"} <= columns
    assert not {"updated_at", "updated_by", "deleted_at"} & columns


def test_a_log_write_can_join_the_schedule_write_it_belongs_to(store):
    connection = store.connection
    connection.execute("BEGIN IMMEDIATE")
    assert connection.in_transaction is True
    _insert(store, _log("b"))
    assert connection.in_transaction is True
    connection.rollback()
    # The store did not commit behind the caller, so the whole unit is gone together.
    assert store.list_logs(tenant_id=TENANT, project_id=PROJECT) == ()


def test_a_failed_write_leaves_no_row_behind(store):
    _insert(store, _log("c"))
    with pytest.raises(LevelingLogError):
        _insert(store, _log("c", conflicts_before=(_conflict("20"),)))
    assert [log.log_id for log, _ in store.list_logs(tenant_id=TENANT, project_id=PROJECT)] == [
        lid("c")
    ]


def test_a_row_stored_before_the_assignment_note_existed_still_reads(store):
    """The contract stays v1 because the note is additive, and old rows must survive it.

    The register has no migration and bumping ``LEVELING_LOG_CONTRACT`` would make
    every already-stored log unreadable (``log_from_payload`` refuses a foreign
    ``schema_version``), so the pre-assignment-note document is what this deployment
    still holds. Here it is rebuilt exactly as the previous code wrote it -- three
    keys absent, digest computed over that form -- and read back through the store's
    own path. The stored digest is what the row asserted when it was written; a later
    code version re-deriving a different string is not evidence that the run changed.
    """

    fresh = _log("d")
    _insert(store, fresh)
    old_document = json.loads(json.dumps(fresh.as_document()))
    for row in old_document["deferred"]:
        for key in ("assignment_id", "is_driving", "diagnostic_code"):
            row.pop(key, None)
    assert old_document["deferred"], "the run has to leave a note for this to mean anything"
    assert all(
        set(row) == {
            "activity_id",
            "resource_id",
            "period",
            "reason",
            "excess",
            "total_float",
            "still_over_allocated",
        }
        for row in old_document["deferred"]
    )
    old_json = json.dumps(old_document, sort_keys=True, separators=(",", ":"))
    assert old_json != fresh.canonical()  # the encoding really did change
    old_digest = hashlib.sha256(old_json.encode("utf-8")).hexdigest()
    encoded_document = json.dumps(
        old_document, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    store.connection.execute(
        "UPDATE leveling_logs SET document_json = ?, canonical_sha256 = ?"
        " WHERE tenant_id = ? AND project_id = ? AND log_id = ?",
        (
            encoded_document,
            old_digest,
            TENANT,
            PROJECT,
            lid("d"),
        ),
    )
    store.connection.commit()

    # A read of the old row works, and the assignment identity is simply absent.
    log, _ = store.get(tenant_id=TENANT, project_id=PROJECT, log_id=lid("d"))
    assert log.log_id == lid("d")
    assert log.deferred
    assert [(row.assignment_id, row.is_driving, row.diagnostic_code) for row in log.deferred] == [
        (None, None, None)
    ] * len(log.deferred)
    assert log.feasibility.verdict == fresh.feasibility.verdict
    assert [row.reason for row in log.deferred] == [row.reason for row in fresh.deferred]

    # The listed row -- what the window shows -- is unchanged by the absence.
    listed = store.list_logs(tenant_id=TENANT, project_id=PROJECT)
    assert [entry.as_entry()["deferred_activity_count"] for entry, _ in listed] == [
        fresh.feasibility.deferred_activity_count
    ]
