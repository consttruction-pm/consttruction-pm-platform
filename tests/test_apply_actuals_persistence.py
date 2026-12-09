"""PRO-002: the Apply Actuals receipt register is immutable and self-verifying.

The two properties worth testing are the ones the dialog depends on: a period can be
applied once (that is what stops a second run counting the same actuals twice), and a
stored run still matches the hash it was written with (that is what makes the register
usable as evidence rather than as a claim).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.apply_actuals import (
    DATA_DATE_PER_PROJECT,
    RECALCULATE_BY_DURATION_TYPE,
    ActivityActualInputs,
    ApplyActualsPlan,
    build_run,
    canonical_json,
    content_sha256,
    target_for_activity,
)
from construction_pm.apply_actuals_persistence import (
    ApplyActualsPersistenceError,
    PostgresApplyActualsRunStore,
    SQLiteApplyActualsRunStore,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_activity_period_actual_repository import P6ActivityPeriodActual
from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
)
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("tenant-1", "project-1", 7)
OTHER = BackendScope("tenant-1", "project-2", 3)


def _plan(scope: BackendScope, *, period_ids: tuple[str, ...]) -> ApplyActualsPlan:
    row = ActivityMaster(
        scope=scope,
        activity_id="A100",
        name="activity A100",
        duration_value=Decimal("10"),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=ActivityDurationType.FIXED_UNITS,
        remaining_duration=10,
        status=ActivityStatus.NOT_STARTED,
        status_code=ActivityStatusCode.PLANNED,
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=tuple(
            P6ActivityPeriodActual(
                scope=scope,
                actual_id=f"act-{period_id}",
                activity_id="A100",
                period_id=period_id,
                actual_units=Decimal("40"),
                actual_cost=Decimal("200"),
            )
            for period_id in period_ids
        ),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )
    return ApplyActualsPlan(
        scope=scope,
        project_id=scope.project_id,
        project_name="Project One",
        current_data_date=date(2026, 1, 15),
        project_start=date(2026, 1, 1),
        new_data_date=date(2026, 1, 31),
        mode=RECALCULATE_BY_DURATION_TYPE,
        window_period_ids=period_ids,
        period_candidates=(date(2026, 1, 31),),
        targets=(
            target_for_activity(
                inputs=inputs,
                mode=RECALCULATE_BY_DURATION_TYPE,
                new_data_date=date(2026, 1, 31),
                project_start=date(2026, 1, 1),
            ),
        ),
        limitations=("PERCENT_COMPLETE_LEFT_AS_ENTERED",),
    )


def _receipt(
    *,
    run_id: str = "aa-1",
    scope: BackendScope = SCOPE,
    period_ids: tuple[str, ...] = ("2026-01-31",),
    requested_at: str = "2026-01-31T09:00:00+00:00",
    settings_revision: int = 4,
):
    plan = _plan(scope, period_ids=period_ids)
    return build_run(
        run_id=run_id,
        plan=plan,
        actor_user_id="user-1",
        requested_at=requested_at,
        data_date_mode=DATA_DATE_PER_PROJECT,
        applied_period_ids=period_ids,
        updated_activity_ids=tuple(target.activity_id for target in plan.targets),
        settings_revision=settings_revision,
    )


@pytest.fixture()
def store() -> SQLiteApplyActualsRunStore:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    instance = SQLiteApplyActualsRunStore(connection)
    instance.initialize()
    instance.initialize()  # idempotent: a restart must not fail
    yield instance
    connection.close()


def _codes(exc: pytest.ExceptionInfo[ApplyActualsPersistenceError]) -> str:
    return exc.value.code


def test_a_stored_run_comes_back_with_the_hash_it_was_written_with(store) -> None:
    receipt = _receipt()
    store.insert(receipt)

    stored = store.get(SCOPE, "aa-1")

    assert stored is not None
    assert stored["run_id"] == "aa-1"
    assert stored["content_sha256"] == receipt.content_sha256_value
    assert stored["new_data_date"] == "2026-01-31"
    assert stored["totals"]["activities_changed"] == 1


def test_replaying_the_same_receipt_is_accepted_once_and_never_duplicated(store) -> None:
    receipt = _receipt()
    store.insert(receipt)
    again = store.insert(receipt)

    assert again is receipt
    rows = store.connection.execute(
        "SELECT COUNT(*) FROM apply_actuals_runs"
    ).fetchone()[0]
    periods = store.connection.execute(
        "SELECT COUNT(*) FROM apply_actuals_periods"
    ).fetchone()[0]
    assert (rows, periods) == (1, 1)


def test_the_same_run_id_with_different_facts_is_a_conflict(store) -> None:
    store.insert(_receipt())

    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.insert(_receipt(requested_at="2026-01-31T10:00:00+00:00"))

    assert _codes(raised) == "APPLY_ACTUALS_RUN_ID_CONFLICT"


def test_a_period_can_only_be_applied_once(store) -> None:
    """The double-application guard: the window's periods are keyed, not counted."""

    store.insert(_receipt(run_id="aa-1", period_ids=("2026-01-31",)))

    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.insert(_receipt(run_id="aa-2", period_ids=("2026-01-31",)))

    assert _codes(raised) == "APPLY_ACTUALS_PERIOD_ALREADY_APPLIED"
    assert store.get(SCOPE, "aa-2") is None
    second = _receipt(run_id="aa-3", period_ids=("2026-02-28",))
    store.insert(second)
    assert store.applied_periods(SCOPE) == frozenset({"2026-01-31", "2026-02-28"})


def test_a_receipt_that_does_not_match_its_own_digest_is_never_written(store) -> None:
    from dataclasses import replace

    receipt = replace(_receipt(), content_sha256_value="0" * 64)

    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.insert(receipt)

    assert _codes(raised) == "APPLY_ACTUALS_RUN_DIGEST_MISMATCH"
    assert store.connection.execute(
        "SELECT COUNT(*) FROM apply_actuals_runs"
    ).fetchone()[0] == 0


def test_an_edited_document_is_refused_on_read(store) -> None:
    """The hash covers the payload the reader gets back, not a side column."""

    receipt = _receipt()
    store.insert(receipt)
    document = store.get(SCOPE, "aa-1")
    document["totals"]["activities_changed"] = 99
    store.connection.execute(
        "UPDATE apply_actuals_runs SET payload = ? WHERE run_id = ?",
        (json.dumps(document), "aa-1"),
    )
    store.connection.commit()

    with pytest.raises(ApplyActualsPersistenceError) as single:
        store.get(SCOPE, "aa-1")
    with pytest.raises(ApplyActualsPersistenceError) as listed:
        store.list(SCOPE)

    assert _codes(single) == _codes(listed) == "APPLY_ACTUALS_RUN_TAMPERED"


def test_an_edited_digest_column_is_also_refused(store) -> None:
    receipt = _receipt()
    store.insert(receipt)
    store.connection.execute(
        "UPDATE apply_actuals_runs SET digest_input = ? WHERE run_id = ?",
        (canonical_json({**receipt.to_payload(), "run_id": "aa-other"}), "aa-1"),
    )
    store.connection.commit()

    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.get(SCOPE, "aa-1")

    assert _codes(raised) == "APPLY_ACTUALS_RUN_TAMPERED"


def test_a_payload_missing_a_hashed_field_is_unreadable(store) -> None:
    receipt = _receipt()
    store.insert(receipt)
    tampered = dict(receipt.to_payload())
    del tampered["totals"]
    store.connection.execute(
        "UPDATE apply_actuals_runs SET payload = ? WHERE run_id = ?",
        (json.dumps(tampered), "aa-1"),
    )
    store.connection.commit()

    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.get(SCOPE, "aa-1")

    assert _codes(raised) == "APPLY_ACTUALS_RUN_UNREADABLE"


def test_the_register_lists_newest_first_and_honours_the_limit(store) -> None:
    store.insert(_receipt(run_id="aa-1", requested_at="2026-01-31T09:00:00+00:00"))
    store.insert(
        _receipt(
            run_id="aa-2", period_ids=("2026-02-28",), requested_at="2026-02-28T09:00:00+00:00"
        )
    )

    rows = store.list_rows(SCOPE)
    one = store.list_rows(SCOPE, limit=1)

    assert [row["run_id"] for row in rows] == ["aa-2", "aa-1"]
    assert [row["run_id"] for row in one] == ["aa-2"]
    assert one[0]["settings_revision"] == 4
    assert one[0]["content_sha256"]
    with pytest.raises(ApplyActualsPersistenceError) as raised:
        store.list_rows(SCOPE, limit=0)
    assert _codes(raised) == "APPLY_ACTUALS_LIMIT_INVALID"


def test_the_register_reads_another_project_as_empty(store) -> None:
    store.insert(_receipt())

    assert store.get(OTHER, "aa-1") is None
    assert store.list(OTHER) == ()
    assert store.applied_periods(OTHER) == frozenset()


def test_an_empty_run_id_and_a_foreign_revision_are_refused(store) -> None:
    store.insert(_receipt())

    with pytest.raises(ApplyActualsPersistenceError) as blank:
        store.get(SCOPE, "  ")
    assert _codes(blank) == "APPLY_ACTUALS_RUN_ID_REQUIRED"

    with pytest.raises(ApplyActualsPersistenceError) as stale:
        store.get(SCOPE, "aa-1", project_revision=6)
    assert _codes(stale) == "APPLY_ACTUALS_REVISION_CONFLICT"


def test_the_register_offers_no_way_to_change_or_forget_a_run(store) -> None:
    """Immutable by construction: no update, no delete, no re-hash."""

    for name in ("update", "delete", "remove", "amend", "edit", "clear"):
        assert not hasattr(store, name), name
    columns = {
        row[1]
        for row in store.connection.execute("PRAGMA table_info(apply_actuals_runs)").fetchall()
    }
    assert {"content_sha256", "digest_input", "payload"} <= columns


def test_the_postgres_mirror_hashes_the_same_facts_the_sqlite_store_verifies() -> None:
    """One contract, two dialects: the fact subset is built by the shared helper."""

    receipt = _receipt()
    payload = receipt.to_payload()

    from construction_pm.apply_actuals_persistence import _digest_subset

    assert content_sha256(_digest_subset(payload)) == receipt.content_sha256_value
    assert hasattr(PostgresApplyActualsRunStore, "insert")
    assert hasattr(PostgresApplyActualsRunStore, "applied_periods")
