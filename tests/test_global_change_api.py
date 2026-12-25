"""Global Change preview/apply behaviour (``p6-global-change-api.v1``).

Help authority: P6 Professional v26 G57535-02, Ch.11 Tools, "Global Change",
printed p.14-22 of 31 (pdf p.437-445) — selection criteria, typed change
statements, arithmetic and date arithmetic, *Preview Global Change in a report*
before an explicit apply.

Contract authority: docs/workspace/architecture/p6-global-change-contract-request.md
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import ActivityMaster, SQLiteActivityMasterRepository
from construction_pm.backend_p0.models import BackendScope
from construction_pm.global_change_api import (
    CONTRACT_VERSION,
    GlobalChangeError,
    GlobalChangeService,
    validate_plan,
)
from construction_pm.global_change_persistence import (
    ActivityMasterProjectRevisionSource,
    SQLiteGlobalChangeStore,
)
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.time_duration import DurationUnit


TENANT = "T-1"
PROJECT = "P-1"
ACTOR = "planner-1"
REVISION = 7


class FixedClock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment

    def advance(self, delta: timedelta) -> None:
        self.moment = self.moment + delta


def make_activity(index: int, **overrides) -> ActivityMaster:
    payload = dict(
        scope=BackendScope(TENANT, PROJECT, REVISION),
        activity_id=f"A-{index:03d}",
        duration_value=Decimal("4"),
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=date(2026, 9, 21),
        record_revision=1,
        name=f"Activity {index}",
        activity_type=ActivityType.TASK_DEPENDENT,
        status=ActivityStatus.NOT_STARTED,
        percent_complete=0.0,
    )
    payload.update(overrides)
    return ActivityMaster(**payload)


def build_env(connection) -> object:
    activities = SQLiteActivityMasterRepository(connection)
    store = SQLiteGlobalChangeStore(connection)
    store.initialize()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, 0))
    for index in range(1, 21):
        activities.save(make_activity(index), expected_revision=0)
    service = GlobalChangeService(
        activities=activities,
        store=store,
        revisions=ActivityMasterProjectRevisionSource(connection),
        clock=clock,
    )
    return type("Env", (), {
        "connection": connection,
        "activities": activities,
        "store": store,
        "clock": clock,
        "service": service,
    })()


@pytest.fixture()
def env():
    return build_env(sqlite3.connect(":memory:"))


@pytest.fixture()
def file_env(tmp_path):
    """Two connections to one database, so durability is judged outside the writer."""
    database = str(tmp_path / "activity-master.sqlite")
    environment = build_env(sqlite3.connect(database))
    environment.secondary = sqlite3.connect(database)
    return environment


def plan(**overrides):
    payload = {
        "contract_version": CONTRACT_VERSION,
        "subject": "activities",
        "filter": {
            "match": "all",
            "conditions": [{"field": "activity_type", "operator": "equals", "value": "Task Dependent"}],
        },
        "action": {
            "kind": "assign",
            "assignments": [{"field": "duration_value", "operator": "add", "value": "2"}],
        },
        "expected_revision": REVISION,
        "preview_limit": 50,
    }
    payload.update(overrides)
    return payload


def codes(callable_, *args, **kwargs) -> str:
    try:
        callable_(*args, **kwargs)
    except GlobalChangeError as exc:
        return exc.code
    raise AssertionError("expected a GlobalChangeError")


# -- plan validation ------------------------------------------------------
def test_unsupported_contract_version_is_rejected():
    assert codes(validate_plan, plan(contract_version="p6-global-change-api.v0")) == (
        "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED"
    )


def test_unsupported_subject_is_rejected():
    assert codes(validate_plan, plan(subject="assignments")) == "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED"


def test_empty_filter_is_refused_rather_than_touching_every_row():
    assert codes(
        validate_plan, plan(filter={"match": "all", "conditions": []})
    ) == "GLOBAL_CHANGE_FILTER_REQUIRED"


def test_missing_assignments_are_refused():
    assert codes(validate_plan, plan(action={"kind": "assign", "assignments": []})) == (
        "GLOBAL_CHANGE_FIELDS_REQUIRED"
    )


def test_unknown_field_is_rejected_not_ignored():
    assert codes(
        validate_plan,
        plan(filter={"match": "all", "conditions": [{"field": "salary", "operator": "equals", "value": "1"}]}),
    ) == "GLOBAL_CHANGE_FIELD_UNSUPPORTED"


def test_operator_must_belong_to_the_field_type():
    assert codes(
        validate_plan,
        plan(filter={"match": "all", "conditions": [{"field": "name", "operator": "greater_than", "value": "x"}]}),
    ) == "GLOBAL_CHANGE_OPERATOR_UNSUPPORTED"


def test_read_only_fields_cannot_be_assignment_targets():
    assert codes(
        validate_plan,
        plan(action={"kind": "assign", "assignments": [{"field": "activity_id", "operator": "set", "value": "X"}]}),
    ) == "GLOBAL_CHANGE_ASSIGNMENT_FIELD_READ_ONLY"


def test_record_revision_is_filterable_but_never_assignable():
    assert codes(
        validate_plan,
        plan(action={"kind": "assign", "assignments": [{"field": "record_revision", "operator": "set", "value": "9"}]}),
    ) == "GLOBAL_CHANGE_ASSIGNMENT_FIELD_READ_ONLY"


@pytest.mark.parametrize(
    "value",
    ["1; DROP TABLE activity_master", "${duration_value + 1}", "eval('2')", "duration=>2", "__import__('os')"],
)
def test_expression_shaped_input_is_never_evaluated(value):
    assert codes(
        validate_plan,
        plan(action={"kind": "assign", "assignments": [{"field": "duration_value", "operator": "add", "value": value}]}),
    ) == "GLOBAL_CHANGE_EXPRESSION_UNSUPPORTED"


def test_enum_value_outside_the_domain_is_rejected():
    assert codes(
        validate_plan,
        plan(action={"kind": "assign", "assignments": [{"field": "status", "operator": "set", "value": "almost_done"}]}),
    ) == "GLOBAL_CHANGE_VALUE_INVALID"


def test_non_numeric_value_on_a_decimal_field_is_a_type_failure():
    assert codes(
        validate_plan,
        plan(action={"kind": "assign", "assignments": [{"field": "duration_value", "operator": "set", "value": "two"}]}),
    ) == "GLOBAL_CHANGE_VALUE_INVALID"


# -- typed evaluation -----------------------------------------------------
def test_decimal_assignment_is_exact_not_binary_float(env):
    env.activities.save(replace_duration(env, 1, "0.1"), expected_revision=1)
    result = env.service.preview(
        tenant_id=TENANT,
        project_id=PROJECT,
        actor_id=ACTOR,
        plan={
            "contract_version": CONTRACT_VERSION,
            "subject": "activities",
            "filter": {"match": "all", "conditions": [{"field": "activity_id", "operator": "equals", "value": "A-001"}]},
            "action": {"kind": "assign", "assignments": [{"field": "duration_value", "operator": "add", "value": "0.2"}]},
            "expected_revision": REVISION,
        },
    )
    assert result["rows"][0]["after"]["duration_value"] == "0.3"


def replace_duration(env, index: int, value: str) -> ActivityMaster:
    stored = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), f"A-{index:03d}")
    return ActivityMaster(
        scope=stored.scope,
        activity_id=stored.activity_id,
        duration_value=Decimal(value),
        duration_unit=stored.duration_unit,
        actual_start=stored.actual_start,
        record_revision=stored.record_revision,
        name=stored.name,
        activity_type=stored.activity_type,
        status=stored.status,
        percent_complete=stored.percent_complete,
    )


def test_date_arithmetic_moves_calendar_days(env):
    result = env.service.preview(
        tenant_id=TENANT,
        project_id=PROJECT,
        actor_id=ACTOR,
        plan={
            "contract_version": CONTRACT_VERSION,
            "subject": "activities",
            "filter": {"match": "all", "conditions": [{"field": "activity_id", "operator": "equals", "value": "A-002"}]},
            "action": {"kind": "assign", "assignments": [{"field": "actual_start", "operator": "add_days", "value": "5"}]},
            "expected_revision": REVISION,
        },
    )
    assert result["rows"][0]["before"]["actual_start"] == "2026-09-21"
    assert result["rows"][0]["after"]["actual_start"] == "2026-09-26"


def test_any_spans_the_whole_register_and_all_requires_every_condition(env):
    env.activities.save(
        make_activity(21, activity_type=ActivityType.RESOURCE_DEPENDENT),
        expected_revision=0,
    )
    conditions = [
        {"field": "activity_type", "operator": "equals", "value": "Task Dependent"},
        {"field": "activity_id", "operator": "equals", "value": "A-021"},
    ]
    action = {"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "x"}]}
    any_result = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=plan(filter={"match": "any", "conditions": conditions}, action=action),
    )
    # "any" is satisfied by the type on twenty rows and by the id on the twenty-first.
    assert any_result["matched_count"] == 21
    assert any_result["affected_count"] == 21
    # The same conditions joined with "all" are satisfiable by no row at all.
    assert codes(
        env.service.preview, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=plan(filter={"match": "all", "conditions": conditions}, action=action),
    ) == "GLOBAL_CHANGE_NO_MATCHES"


def test_zero_matches_fails_closed(env):
    assert codes(
        env.service.preview,
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan={"contract_version": CONTRACT_VERSION, "subject": "activities",
              "filter": {"match": "all", "conditions": [{"field": "activity_id", "operator": "equals", "value": "nope"}]},
              "action": {"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "x"}]},
              "expected_revision": REVISION},
    ) == "GLOBAL_CHANGE_NO_MATCHES"


def test_any_operator_matches_either_condition(env):
    result = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan={"contract_version": CONTRACT_VERSION, "subject": "activities",
              "filter": {"match": "any", "conditions": [
                  {"field": "activity_id", "operator": "equals", "value": "A-001"},
                  {"field": "activity_id", "operator": "equals", "value": "A-002"},
              ]},
              "action": {"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "renamed"}]},
              "expected_revision": REVISION},
    )
    assert result["matched_count"] == 2
    assert result["affected_count"] == 2


def test_preview_rows_are_capped_and_flagged_as_truncated(env):
    result = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan={"contract_version": CONTRACT_VERSION, "subject": "activities",
              "filter": {"match": "all", "conditions": [{"field": "activity_type", "operator": "equals", "value": "Task Dependent"}]},
              "action": {"kind": "assign", "assignments": [{"field": "duration_value", "operator": "add", "value": "1"}]},
              "expected_revision": REVISION, "preview_limit": 3},
    )
    assert len(result["rows"]) == 3
    assert result["truncated"] is True
    assert result["matched_count"] == 20  # counts always cover the whole match set


def test_preview_never_writes(env):
    before = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-003").duration_value
    env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    after = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-003").duration_value
    assert before == after == Decimal("4")


def test_stale_expected_revision_blocks_the_preview(env):
    assert codes(
        env.service.preview, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=plan(expected_revision=REVISION - 1),
    ) == "GLOBAL_CHANGE_REVISION_CONFLICT"


# -- apply ---------------------------------------------------------------
def test_apply_writes_every_matched_row_and_records_audit(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    run = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="k-1",
    )
    assert run["affected_count"] == 20
    assert run["status"] == "applied"
    assert run["run_id"].startswith("GCH-")
    stored = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-004")
    assert stored.duration_value == Decimal("6")
    assert stored.record_revision == 2
    entry = run["entries"][0]
    assert entry["before"]["duration_value"] == "4" and entry["after"]["duration_value"] == "6"
    assert entry["previous_record_revision"] == 1 and entry["new_record_revision"] == 2


def test_a_decimal_field_the_store_keeps_as_float_is_written_as_float(env):
    # Percent Complete is a decimal in the plan contract but a float in Activity Master,
    # whose validate() refuses a Decimal there. The value therefore has to reach save() in
    # the field's own domain: a Decimal previewed as a change and then rolled the batch back
    # as GLOBAL_CHANGE_APPLY_FAILED, which is what the deployed composition witness measured
    # in tests/test_global_change_definition_production_composition.py.
    preview = env.service.preview(
        tenant_id=TENANT,
        project_id=PROJECT,
        actor_id=ACTOR,
        plan=plan(
            filter={"match": "all", "conditions": [{"field": "activity_id", "operator": "equals", "value": "A-007"}]},
            action={"kind": "assign", "assignments": [{"field": "percent_complete", "operator": "set", "value": "12.5"}]},
        ),
    )
    assert preview["rows"][0]["before"]["percent_complete"] == "0.0"
    assert preview["rows"][0]["after"]["percent_complete"] == "12.5"
    run = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=preview["preview_token"]
    )
    assert run["affected_count"] == 1, run
    assert run["entries"][0]["after"]["percent_complete"] == "12.5"
    stored = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-007")
    assert isinstance(stored.percent_complete, float) and stored.percent_complete == 12.5
    assert stored.duration_value == Decimal("4"), "the statement changed one field, not the row"


def test_token_is_single_use(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    env.service.apply(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=preview["preview_token"])
    assert codes(
        env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"],
    ) == "GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED"


def test_expired_token_writes_nothing(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    env.clock.advance(timedelta(minutes=16))
    assert codes(
        env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"],
    ) == "GLOBAL_CHANGE_PREVIEW_EXPIRED"
    assert env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-005").duration_value == Decimal("4")


def test_concurrent_edit_of_one_row_invalidates_the_whole_preview(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    env.activities.save(replace_duration(env, 7, "99"), expected_revision=1)
    assert codes(
        env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"],
    ) == "GLOBAL_CHANGE_PREVIEW_STALE"
    # Nothing from the aborted apply landed anywhere in the register.
    untouched = [
        env.activities.get(BackendScope(TENANT, PROJECT, REVISION), f"A-{i:03d}").duration_value
        for i in range(1, 21)
        if i != 7
    ]
    assert all(value == Decimal("4") for value in untouched)


def test_idempotent_replay_returns_the_stored_run_without_new_writes(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    first = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="k-replay",
    )
    second = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="k-replay",
    )
    assert second["replayed"] is True
    assert second["run_id"] == first["run_id"]
    assert second["affected_count"] == first["affected_count"]
    # The retry is answered from the audit record; it must not re-apply the plan.
    replayed_row = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-004")
    assert replayed_row.duration_value == Decimal("6")
    assert replayed_row.record_revision == 2
    assert len(env.store.list_runs(TENANT, PROJECT)) == 1


def test_idempotency_key_reuse_with_different_content_is_refused(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="k-shared",
    )
    other = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=plan(action={"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "zzz"}]}),
    )
    assert codes(
        env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=other["preview_token"], idempotency_key="k-shared",
    ) == "GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE"


# -- CB-68: Help Ch.11, printed p.19, "Preview Global Change in a report". Step 4 shows the
# report, step 5 is "Select the rows to apply to your data.", step 7 commits them. The engine
# half of that is a selection the caller passes alongside the preview token. Two rules hold it
# to what the operator actually saw: a selected id must be a row the preview painted, and the
# absence of the key must stay the pre-CB-68 "everything" request so an old client is not
# silently narrowed.
def apply_selected(env, preview, *, selection, key=None, **kwargs):
    return env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key=key,
        selected_activity_ids=selection, **kwargs,
    )


def durations(env, *indexes):
    return {
        index: env.activities.get(BackendScope(TENANT, PROJECT, REVISION), f"A-{index:03d}")
        for index in indexes
    }


def test_a_row_selection_writes_only_the_ticked_rows(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    assert preview["affected_count"] == 20
    # Sent in the opposite order to the report's, so the run proves which order it followed.
    run = apply_selected(env, preview, selection=["A-011", "A-004"], key="k-subset")
    assert run["affected_count"] == 2
    assert [entry["activity_id"] for entry in run["entries"]] == ["A-004", "A-011"]
    assert run["matched_count"] == 20, "the run stopped reporting what the plan matched"
    written = durations(env, 4, 11)
    assert written[4].duration_value == Decimal("6") and written[11].duration_value == Decimal("6")
    assert written[4].record_revision == 2
    untouched = durations(env, 3, 5, 10, 12)
    assert all(row.duration_value == Decimal("4") and row.record_revision == 1 for row in untouched.values())


def test_an_absent_selection_still_commits_the_whole_preview(env):
    # The pre-CB-68 request shape has to keep meaning "every row", or deploying the selection
    # quietly changes what an older client's commit writes.
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    run = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=preview["preview_token"]
    )
    assert run["affected_count"] == 20
    assert all(row.duration_value == Decimal("6") for row in durations(env, 1, 20).values())


def test_an_empty_selection_is_refused_and_leaves_the_preview_spendable(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    assert codes(
        apply_selected, env, preview, selection=[]
    ) == "GLOBAL_CHANGE_SELECTION_EMPTY"
    assert env.store.list_runs(TENANT, PROJECT) == ()
    # Unticking everything is not a commit; ticking one row afterwards still is, on the same token.
    run = apply_selected(env, preview, selection=["A-009"])
    assert run["affected_count"] == 1
    assert durations(env, 9)[9].duration_value == Decimal("6")


def test_a_selection_the_report_never_painted_is_refused_naming_the_row(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    try:
        apply_selected(env, preview, selection=["A-004", "A-999"])
    except GlobalChangeError as exc:
        assert exc.code == "GLOBAL_CHANGE_SELECTION_UNKNOWN"
        assert exc.detail == "A-999"
    else:
        raise AssertionError("an unknown row was accepted into a commit")
    assert env.store.list_runs(TENANT, PROJECT) == ()
    assert all(row.duration_value == Decimal("4") for row in durations(env, 4, 15).values())


def test_a_row_beyond_the_painted_cap_cannot_be_selected(env):
    # preview_limit truncates the report, and the selection is over what the operator saw. An
    # id that matched but was cut from the page is refused rather than written unseen.
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan(preview_limit=5)
    )
    assert preview["truncated"] is True
    assert [row["activity_id"] for row in preview["rows"]] == ["A-001", "A-002", "A-003", "A-004", "A-005"]
    assert codes(apply_selected, env, preview, selection=["A-006"]) == "GLOBAL_CHANGE_SELECTION_UNKNOWN"
    assert apply_selected(env, preview, selection=["A-002"])["affected_count"] == 1


def test_a_matched_row_the_report_left_out_as_unchanged_is_not_selectable(env):
    # percent_complete is already 0.0 on every row, so the plan matches twenty and changes none;
    # the report paints no rows, and there is nothing to tick.
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=plan(
            action={"kind": "assign", "assignments": [{"field": "percent_complete", "operator": "set", "value": "0"}]}
        ),
    )
    assert preview["matched_count"] == 20 and preview["unchanged_count"] == 20
    assert preview["rows"] == []
    assert codes(apply_selected, env, preview, selection=["A-001"]) == "GLOBAL_CHANGE_SELECTION_UNKNOWN"


def test_a_reused_key_that_widens_the_selection_is_refused(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    apply_selected(env, preview, selection=["A-004"], key="k-narrow")
    assert codes(
        apply_selected, env, preview, selection=["A-004", "A-005"], key="k-narrow"
    ) == "GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE"
    # The refusal is the whole point: the retry may not write the second row.
    assert durations(env, 5)[5].duration_value == Decimal("4")
    assert len(env.store.list_runs(TENANT, PROJECT)) == 1


def test_a_retry_that_drops_the_selection_replays_the_stored_rows(env):
    # A client that retries with the key but without the selection is asking about the request
    # the key already answered. It gets that run back; it does not get the rest of the preview.
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    first = apply_selected(env, preview, selection=["A-004"], key="k-forgetful")
    again = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="k-forgetful",
    )
    assert again["replayed"] is True and again["run_id"] == first["run_id"]
    assert again["affected_count"] == 1
    assert durations(env, 5)[5].duration_value == Decimal("4")
    assert len(env.store.list_runs(TENANT, PROJECT)) == 1


@pytest.mark.parametrize("selection", ["A-004", {"activity_id": "A-004"}, ["A-004", ""], ["A-004", 7]])
def test_a_selection_must_be_a_list_of_names(env, selection):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    assert codes(
        apply_selected, env, preview, selection=selection
    ) == "GLOBAL_CHANGE_VALUE_INVALID"
    assert env.store.list_runs(TENANT, PROJECT) == ()


def test_apply_failure_rolls_the_batch_back(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    # Force a mid-batch failure: the WBS of one target row is made unresolvable
    # after the preview was computed but before the write reaches it.
    def explode(activity, expected_revision=None):
        if activity.activity_id == "A-010":
            raise RuntimeError("simulated storage failure")
        return original_save(activity, expected_revision=expected_revision)

    original_save = env.activities.save
    env.activities.save = explode
    try:
        assert codes(
            env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
            preview_token=preview["preview_token"],
        ) == "GLOBAL_CHANGE_APPLY_FAILED"
    finally:
        env.activities.save = original_save
    changed = [
        env.activities.get(BackendScope(TENANT, PROJECT, REVISION), f"A-{i:03d}").duration_value
        for i in range(1, 21)
    ]
    assert all(value == Decimal("4") for value in changed), "a partial bulk apply leaked past the rollback"
    assert env.store.list_runs(TENANT, PROJECT) == ()


def test_run_history_is_immutable_and_newest_first(env):
    first_preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    env.service.apply(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=first_preview["preview_token"])
    second_plan = plan(action={"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "renamed"}]})
    second_preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=second_plan)
    env.service.apply(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=second_preview["preview_token"])
    runs = env.service.list_runs(tenant_id=TENANT, project_id=PROJECT)
    assert [run["run_id"] for run in runs] == ["GCH-2", "GCH-1"]
    detail = env.service.read_run(tenant_id=TENANT, project_id=PROJECT, run_id="GCH-1")
    assert detail["affected_count"] == 20
    # The History route has to be able to show what was done, not only that
    # something was done: the immutable plan travels with the run.
    assert detail["plan"]["subject"] == "activities"
    assert detail["plan"]["filter"]["match"] == "all"
    assert detail["idempotency_key"] is None
    assert detail["entries"][0]["previous_record_revision"] == 1
    assert detail["entries"][0]["new_record_revision"] == 2
    assert env.service.read_run(tenant_id=TENANT, project_id=PROJECT, run_id="GCH-1") == detail
    assert codes(env.service.read_run, tenant_id=TENANT, project_id=PROJECT, run_id="GCH-99") == (
        "GLOBAL_CHANGE_RUN_NOT_FOUND"
    )


def test_project_level_change_token_is_recorded_once_per_apply(env):
    preview = env.service.preview(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan())
    run = env.service.apply(tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=preview["preview_token"])
    token = env.store.project_change_token(TENANT, PROJECT)
    assert token == (run["project_revision_after"], run["run_id"])


def test_rollback_leaves_the_database_unchanged_for_another_connection(file_env):
    """The all-or-nothing guarantee has to hold at the file, not in the writer's session."""
    preview = file_env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan()
    )

    def explode(activity, expected_revision=None):
        if activity.activity_id == "A-010":
            raise RuntimeError("simulated storage failure")
        return original_save(activity, expected_revision=expected_revision)

    original_save = file_env.activities.save
    file_env.activities.save = explode
    try:
        assert codes(
            file_env.service.apply, tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
            preview_token=preview["preview_token"],
        ) == "GLOBAL_CHANGE_APPLY_FAILED"
    finally:
        file_env.activities.save = original_save

    rows = file_env.secondary.execute(
        "SELECT activity_id, duration_value, record_revision FROM activity_master"
    ).fetchall()
    assert len(rows) == 20
    assert {str(row[1]) for row in rows} == {"4"}, "a partial bulk apply reached the file"
    assert {int(str(row[2])) for row in rows} == {1}
    assert file_env.secondary.execute("SELECT COUNT(*) FROM global_change_run").fetchone()[0] == 0
    assert file_env.secondary.execute("SELECT COUNT(*) FROM global_change_run_entry").fetchone()[0] == 0
    # The preview itself must be durable: a token is issued in one request and
    # redeemed in the next, so an uncommitted preview row would be unusable.
    previews = file_env.secondary.execute(
        "SELECT token, state FROM global_change_preview"
    ).fetchall()
    assert [str(row[0]) for row in previews] == [preview["preview_token"]]
    assert str(previews[0][1]) == "open"


def test_applied_run_is_readable_from_another_connection(file_env):
    preview = file_env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, plan=plan()
    )
    run = file_env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR, preview_token=preview["preview_token"]
    )
    durations = {
        str(row[0]): str(row[1])
        for row in file_env.secondary.execute("SELECT activity_id, duration_value FROM activity_master")
    }
    assert durations["A-001"] == "6"
    audit = file_env.secondary.execute(
        "SELECT run_id, affected_count, status FROM global_change_run"
    ).fetchall()
    assert [(str(row[0]), int(str(row[1])), str(row[2])) for row in audit] == [
        (run["run_id"], 20, "applied")
    ]
    entries = file_env.secondary.execute(
        "SELECT COUNT(*) FROM global_change_run_entry"
    ).fetchone()[0]
    assert int(str(entries)) == 20
    assert str(file_env.secondary.execute(
        "SELECT state FROM global_change_preview"
    ).fetchone()[0]) == "applied"


# -- Edit > Replace (Help v26 pages.txt:3030-3032) ------------------------
def replace_plan(conditions, assignments):
    return {
        "contract_version": CONTRACT_VERSION,
        "subject": "activities",
        "filter": {"match": "all", "conditions": conditions},
        "action": {"kind": "assign", "assignments": assignments},
        "expected_revision": REVISION,
    }


def test_contains_is_a_text_filter_and_replaces_inside_the_value(env):
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=replace_plan(
            [{"field": "name", "operator": "contains", "value": "activ"}],
            [{"field": "name", "operator": "replace_text",
              "value": {"find": "Activity", "replace": "Task"}}],
        ),
    )
    assert preview["matched_count"] == 20 and preview["affected_count"] == 20
    run = env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="replace-1",
    )
    assert run["status"] == "applied" and run["affected_count"] == 20
    stored = env.activities.get(BackendScope(TENANT, PROJECT, REVISION), "A-004")
    assert stored.name == "Task 4"  # the case the search ignored, the write keeps


def test_not_contains_selects_the_rows_the_search_missed(env):
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=replace_plan(
            [{"field": "name", "operator": "not_contains", "value": " 1"}],
            [{"field": "name", "operator": "set", "value": "other"}],
        ),
    )
    # Only A-001..A-009 and A-00x carry no " 1"; A-010-A-019 and A-001 match the needle.
    assert preview["matched_count"] == 20 - len(
        [index for index in range(1, 21) if " 1" in f"Activity {index}"]
    )


def test_replace_text_only_writes_the_rows_that_hold_the_text(env):
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=replace_plan(
            [{"field": "name", "operator": "contains", "value": "activity 7"}],
            [{"field": "name", "operator": "replace_text",
              "value": {"find": "7", "replace": "nine"}}],
        ),
    )
    assert preview["matched_count"] == 1 and preview["affected_count"] == 1
    env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="replace-2",
    )
    scope = BackendScope(TENANT, PROJECT, REVISION)
    assert env.activities.get(scope, "A-007").name == "Activity nine"
    assert env.activities.get(scope, "A-008").name == "Activity 8"
    assert env.activities.get(scope, "A-008").record_revision == 1  # untouched rows stay put


def test_replace_text_rewrites_every_occurrence_in_the_cell(env):
    # "Activity 11" holds the needle twice; a single-pass replace would leave "Activity I1".
    preview = env.service.preview(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        plan=replace_plan(
            [{"field": "name", "operator": "contains", "value": "activity 1"}],
            [{"field": "name", "operator": "replace_text", "value": {"find": "1", "replace": "I"}}],
        ),
    )
    assert preview["matched_count"] == 11
    env.service.apply(
        tenant_id=TENANT, project_id=PROJECT, actor_id=ACTOR,
        preview_token=preview["preview_token"], idempotency_key="replace-3",
    )
    scope = BackendScope(TENANT, PROJECT, REVISION)
    assert env.activities.get(scope, "A-011").name == "Activity II"
    assert env.activities.get(scope, "A-001").name == "Activity I"


def test_replace_text_operand_must_be_a_find_replace_pair():
    assert codes(
        validate_plan,
        replace_plan(
            [{"field": "name", "operator": "contains", "value": "act"}],
            [{"field": "name", "operator": "replace_text", "value": "Task"}],
        ),
    ) == "GLOBAL_CHANGE_VALUE_INVALID"


def test_a_blank_find_text_is_refused_on_both_halves():
    assert codes(
        validate_plan,
        replace_plan(
            [{"field": "name", "operator": "contains", "value": "   "}],
            [{"field": "name", "operator": "set", "value": "Task"}],
        ),
    ) == "GLOBAL_CHANGE_VALUE_INVALID"
    assert codes(
        validate_plan,
        replace_plan(
            [{"field": "name", "operator": "contains", "value": "act"}],
            [{"field": "name", "operator": "replace_text", "value": {"find": "", "replace": "Task"}}],
        ),
    ) == "GLOBAL_CHANGE_VALUE_INVALID"


def test_the_replace_operators_are_published_to_the_fields_catalogue():
    from construction_pm.global_change_api import (
        ASSIGNMENT_OPERATORS,
        FILTER_OPERATORS,
        KIND_TEXT,
    )

    assert {"contains", "not_contains"} <= FILTER_OPERATORS[KIND_TEXT]
    assert "replace_text" in ASSIGNMENT_OPERATORS[KIND_TEXT]
