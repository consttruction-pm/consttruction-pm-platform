"""CUBI-003 service tests: the Comparisons window over the real scenario stack.

The harness is the scenario line's own (:class:`test_scenario_service.Harness`): a real
SQLite project store, real WBS/activity/relationship repositories and a real reflection
created by :class:`~construction_pm.scenario_api.ScenarioService`. Nothing is mocked except
where a test needs something the engine would never produce (a cross-scope answer, a refusal
in another class).

Two claims matter here and both are about *not* changing line 2:

* the window returns the engine's difference set unchanged, so a comparison read here cannot
  disagree with the merge preview;
* the window cannot write anything beyond banking an immutable difference run, and cannot
  apply it -- applying is ``POST /api/projects/<source id>/scenario/merge``.

Authority: G57535-02 page index 738 (printed "Page 2 of 79", compare in the Activities
window) and page index 634 (printed "Page 113 of 187", the *Group Changes by* banding, the
four statuses and the *Value before/after merging* columns).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.comparisons_api import (
    COMPARISONS_CONTRACT,
    DEFAULT_HISTORY_LIMIT,
    HISTORY_LIMIT_MAX,
    ComparisonsError,
    ComparisonsService,
)
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.scenario_api import ScenarioError
from construction_pm.scenario_diff import (
    COMPARED_DOMAINS,
    DIFF_SERVICE_VERSION,
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
    NOT_COMPARED_DOMAINS,
    ScenarioDifferenceService,
)
from construction_pm.scenario_repository import (
    RUN_DIFFERENCE,
    RUN_MERGE,
    ScenarioRun,
)

from test_scenario_service import SOURCE, Harness, _seed_source


@pytest.fixture
def stack() -> Harness:
    harness = Harness()
    try:
        yield harness
    finally:
        harness.close()


def _engine(harness: Harness) -> ScenarioDifferenceService:
    """The engine exactly as :func:`_build_comparisons_routes` wires it."""

    return ScenarioDifferenceService(
        scenarios=harness.scenarios,
        lifecycle=harness.lifecycle,
        wbs=harness.repositories.wbs,
        activities=harness.repositories.activities,
        relationships=harness.repositories.relationships,
        clock=harness.clock,
        audit=harness.audit,
    )


def _prepared(harness: Harness) -> tuple[str, str, ComparisonsService, ScenarioDifferenceService]:
    """A signed-in author, a seeded source, one reflection, and the window over them."""

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    created = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    reflection_id = created["scenario"]["project_id"]
    engine = _engine(harness)
    return (
        session_id,
        reflection_id,
        ComparisonsService(differences=engine, runs=harness.scenarios, clock=harness.clock),
        engine,
    )


def _edit_reflection_activity(harness: Harness, reflection_id: str, **changes) -> str:
    """One real edit on the reflection side, through the canonical repository."""

    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    current = harness.activities.list(scope)[0]
    harness.activities.save(replace(current, **changes), expected_revision=current.record_revision)
    return current.activity_id


def _stored_runs(harness: Harness) -> list[str]:
    return [
        str(row[0])
        for row in harness.connection.execute(
            "SELECT run_id FROM scenario_run ORDER BY created_at, run_id"
        ).fetchall()
    ]


def _field(result: dict, activity_id: str, field_name: str) -> dict:
    """One cell of the *banded* grid, as the engine emits it for a (row, field)."""

    band = next(item for item in result["groups"] if item["band"] == activity_id)
    row = next(item for item in band["rows"] if item["activity_id"] == activity_id)
    return next(item for item in row["fields"] if item["field"] == field_name)


def _flat_field(result: dict, activity_id: str, field_name: str) -> dict:
    """The same cell in the *flat* list, which is the projection the engine persists typed.

    The two projections are not interchangeable after a store round-trip, so a reader that
    wants raw values must pick one knowingly; the Help display columns are the same either
    way, which is why the grid renders those.
    """

    row = next(
        item
        for item in result["differences"]
        if item.get("activity_id") == activity_id and item.get("domain") == "activities"
    )
    return next(item for item in row["fields"] if item["field"] == field_name)


def _grid(result: dict) -> dict[tuple[str, str], tuple[str, str]]:
    """Every banded cell reduced to its two Help columns.

    This is the projection a grid actually renders, and it is the only comparison that
    means the same thing before and after the run is banked: the live document keeps raw
    Python values, the stored one keeps the engine's typed form.
    """

    out: dict[tuple[str, str], tuple[str, str]] = {}
    for band in result["groups"]:
        for row in band["rows"]:
            for detail in row["fields"]:
                out[(str(row["activity_id"]), str(detail["field"]))] = (
                    str(detail["value_before_merging"]),
                    str(detail["value_after_merging"]),
                )
    return out


def _kwargs(session_id: str, reflection_id: str) -> dict[str, str]:
    return {
        "session_id": session_id,
        "project_id": reflection_id,
        "tenant_id": PREVIEW_TENANT_ID,
        "actor_user_id": "author-1",
    }


# ------------------------------------------------------------------ reading


def test_a_view_computes_the_difference_and_banks_nothing(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("4"))

    view = service.view(**_kwargs(session_id, reflection_id))

    assert view["contract_version"] == COMPARISONS_CONTRACT
    assert view["kind"] == "comparisons_view"
    assert view["persisted"] is False
    assert view["engine_contract_version"] == DIFF_SERVICE_VERSION
    # An unbanked run is identity only: the engine returns the id and hash this state
    # would be stored under, without a tenant/actor/revision envelope.
    assert set(view["run"]) == {"run_id", "result_hash"}
    assert _stored_runs(stack) == []


def test_the_window_changes_nothing_about_the_difference(stack: Harness) -> None:
    """No restating rules: the grid under ``result`` is the engine's own output.

    If this comparison ever fails, the window has started disagreeing with the merge
    preview that reads the same run, which is the failure this package must not create.
    """

    session_id, reflection_id, service, engine = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, name="Excavation, revised")

    mine = service.view(**_kwargs(session_id, reflection_id), group_by=GROUP_BY_SUBJECT_AREA)[
        "result"
    ]
    theirs = engine.compare(
        session_id, reflection_id, group_by=GROUP_BY_SUBJECT_AREA, persist=False
    )["result"]

    assert mine == theirs
    assert mine["summary"]["rows"] >= 1


def test_a_fresh_reflection_is_an_empty_difference_not_an_error(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)

    view = service.view(**_kwargs(session_id, reflection_id))

    assert view["result"]["summary"]["rows"] == 0
    assert list(view["result"]["groups"]) == []
    # Both sides are still named, because "nothing differs" must be attributable.
    sources = view["result"]["sources"]
    assert sources["reference"]["project_id"] == SOURCE
    assert sources["compared"]["project_id"] == reflection_id
    assert sources["compared"]["role"] == "reflection"


def test_the_grid_carries_the_help_columns(stack: Harness) -> None:
    """Page index 634: banding, status, field, value before merging, value after merging."""

    session_id, reflection_id, service, _ = _prepared(stack)
    activity_id = _edit_reflection_activity(
        stack, reflection_id, duration_value=Decimal("3"), name="Renamed dig"
    )

    result = service.view(**_kwargs(session_id, reflection_id))["result"]

    assert activity_id in {band["band"] for band in result["groups"]}
    band = next(item for item in result["groups"] if item["band"] == activity_id)
    assert band["band_label"] == activity_id
    assert band["merge_selectable"] is True
    row = next(item for item in band["rows"] if item["activity_id"] == activity_id)
    assert row["status"] in HELP_STATUS_LABEL
    assert row["help_status"] == HELP_STATUS_LABEL[row["status"]]
    field = next(item for item in row["fields"] if item["field"] == "duration_value")
    assert Decimal(field["value_after_merging"]) == Decimal("3")
    assert Decimal(field["value_before_merging"]) == Decimal("10")
    assert field["label"] == "Duration"
    assert field["shown"] is True


def test_the_two_bannings_do_not_share_a_shape(stack: Harness) -> None:
    """Help page index 634: *Group Changes by* Subject Area or Activity.

    Asserted against the engine so the window never assumes one shape for both: an activity
    band labels itself and is band-selectable, a subject-area band carries no ``band_label``
    and is *not* band-selectable, while the rows stay selectable either way. A UI that
    treated the two alike would show an empty header and a checkbox that does nothing.
    """

    session_id, reflection_id, service, _ = _prepared(stack)
    activity_id = _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("5"))

    by_activity = service.view(**_kwargs(session_id, reflection_id))["result"]
    by_subject = service.view(
        **_kwargs(session_id, reflection_id), group_by=GROUP_BY_SUBJECT_AREA
    )["result"]

    activity_band = by_activity["groups"][0]
    subject_band = by_subject["groups"][0]
    assert activity_band["band"] == activity_id
    assert activity_band["band_label"] == activity_id
    assert activity_band["merge_selectable"] is True
    assert subject_band["band"] == "Activities"
    assert "band_label" not in subject_band
    assert subject_band["merge_selectable"] is False
    assert [row["merge_selectable"] for row in activity_band["rows"]] == [True]
    assert [row["merge_selectable"] for row in subject_band["rows"]] == [True]
    # Same rows, same Help columns, only the grouping differs.
    assert _grid(by_activity) == _grid(by_subject)


def test_a_source_project_is_not_comparable_here(stack: Harness) -> None:
    session_id, _, service, _ = _prepared(stack)

    with pytest.raises(ComparisonsError) as refused:
        service.view(**_kwargs(session_id, SOURCE))

    assert refused.value.code == "COMPARISONS_NOT_A_REFLECTION"
    assert refused.value.status == 409


def test_an_unknown_group_by_is_the_engines_own_refusal(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)

    with pytest.raises(ComparisonsError) as refused:
        service.view(**_kwargs(session_id, reflection_id), group_by="subject")

    assert refused.value.code == "COMPARISONS_GROUP_BY"
    assert refused.value.status == 400
    # The engine's expected vocabulary travels in the detail instead of being repeated here.
    assert "expected" in (refused.value.detail or "")


@pytest.mark.parametrize(
    "session_id, tenant_id, project_id",
    [
        ("", PREVIEW_TENANT_ID, "R-1"),
        ("s-1", "", "R-1"),
        ("s-1", PREVIEW_TENANT_ID, ""),
    ],
)
def test_a_missing_scope_is_refused_before_the_engine_runs(
    stack: Harness, session_id: str, tenant_id: str, project_id: str
) -> None:
    _prepared(stack)
    service = ComparisonsService(differences=_Refuser(None), runs=stack.scenarios)

    with pytest.raises(ComparisonsError) as refused:
        service.view(
            session_id=session_id,
            project_id=project_id,
            tenant_id=tenant_id,
            actor_user_id="author-1",
        )

    assert refused.value.code == "COMPARISONS_SCOPE_REQUIRED"
    assert refused.value.status == 403


# ------------------------------------------------------------------ recording


def test_recording_banks_one_run_and_history_lists_it(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("7"))

    recorded = service.record(**_kwargs(session_id, reflection_id))

    assert recorded["persisted"] is True
    assert recorded["kind"] == "comparisons_recorded"
    run_id = recorded["run"]["run_id"]
    assert run_id in _stored_runs(stack)
    # The stored envelope carries the identity the merge step keys on.
    assert recorded["run"]["kind"] == RUN_DIFFERENCE
    assert recorded["run"]["base_project_id"] == SOURCE
    assert recorded["run"]["created_by"] == "author-1"

    history = service.history(tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id)
    assert history["count"] == 1
    assert [row["run_id"] for row in history["runs"]] == [run_id]
    assert history["runs"][0]["result_hash"] == recorded["run"]["result_hash"]
    # A picker lists identity, not payloads; ``result_hash`` is what proves the payload.
    assert "payload" not in history["runs"][0]


def test_recording_is_audited_once_by_the_engine_only(stack: Harness) -> None:
    """No second audit row for one action.

    The engine writes ``scenario.difference.compute`` with the run id and the summary
    counts; a window-level duplicate would make the trail read as two events.
    """

    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("6"))
    before = [str(event.get("action")) for event in stack.audit.events]

    service.record(**_kwargs(session_id, reflection_id))

    added = [str(event.get("action")) for event in stack.audit.events][len(before) :]
    assert added.count("scenario.difference.compute") == 1
    assert [action for action in added if action.startswith("comparisons.")] == []


def test_a_view_banks_no_row_and_writes_no_audit(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("9"))
    before = len(stack.audit.events)

    service.view(**_kwargs(session_id, reflection_id))

    assert _stored_runs(stack) == []
    assert len(stack.audit.events) == before


def test_two_records_at_the_same_instant_are_one_run(stack: Harness) -> None:
    """The engine derives ``run_id`` from the payload digest, so a replay cannot fork it."""

    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("12"))
    kwargs = _kwargs(session_id, reflection_id)

    first = service.record(**kwargs)
    second = service.record(**kwargs)

    assert first["run"]["run_id"] == second["run"]["run_id"]
    assert len(_stored_runs(stack)) == 1


def test_a_record_at_a_later_instant_is_a_new_observation(stack: Harness) -> None:
    """Documented engine behaviour, asserted so the window never claims otherwise.

    A difference run is an observation with a capture time; changing the time changes the
    digest, so history grows. Deduplicating on content would mean editing line 2's identity
    rule, which this package does not do.
    """

    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("13"))
    kwargs = _kwargs(session_id, reflection_id)

    service.record(**kwargs)
    stack.clock.moment = stack.clock.moment.replace(minute=10)
    later = service.record(**kwargs)

    runs = _stored_runs(stack)
    assert len(runs) == 2
    assert later["run"]["run_id"] == runs[-1]
    history = service.history(tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id)
    # Newest first, which is what a picker needs and the opposite of the store's order.
    assert [row["run_id"] for row in history["runs"]] == list(reversed(runs))
    assert history["total_recorded"] == 2


# ------------------------------------------------------------------ reopening


def test_latest_reopens_the_stored_run_instead_of_recomputing(stack: Harness) -> None:
    """CMP-01 §167: a saved run shows what was captured then, not what changed since."""

    session_id, reflection_id, service, _ = _prepared(stack)
    kwargs = _kwargs(session_id, reflection_id)
    activity_id = _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("14"))
    recorded = service.record(**kwargs)
    # The reflection moves again, after the run was banked.
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("99"))

    latest = service.latest(**kwargs)

    assert latest["kind"] == "comparisons_latest"
    assert latest["persisted"] is True
    assert latest["run"]["run_id"] == recorded["run"]["run_id"]
    assert latest["run"]["result_hash"] == recorded["run"]["result_hash"]
    # The reopened grid is the banked payload: the post-record edit is not in it.
    assert _grid(latest["result"]) == _grid(recorded["result"])
    assert _grid(latest["result"]) == {(activity_id, "duration_value"): ("10", "14")}
    # The two documents are not byte-equal, and this is the engine's own behaviour rather
    # than a window decision: ``compare()`` answers with :meth:`DifferenceResult.as_dict`
    # (raw Python values, tuple containers) while a reopened run returns the stored
    # ``payload()`` JSON. Only the flat ``differences`` projection is typed on the way in
    # (:meth:`payload` rewrites those fields and nothing under ``groups``), so the same
    # cell reads three ways across the boundary. A grid renders the Help columns, which are
    # identical everywhere; the raw values below are asserted so nobody assumes otherwise.
    assert _field(recorded["result"], activity_id, "duration_value")["after"] == Decimal("14")
    assert _flat_field(recorded["result"], activity_id, "duration_value")["after"] == Decimal(
        "14"
    )
    assert _flat_field(latest["result"], activity_id, "duration_value")["after"] == {
        "type": "decimal",
        "value": "14",
    }
    assert _field(latest["result"], activity_id, "duration_value")["after"] == "14"
    # A fresh view *does* see the later edit, which is the distinction the two routes make.
    fresh = service.view(**kwargs)
    assert _grid(fresh["result"]) == {(activity_id, "duration_value"): ("10", "99")}


def test_latest_without_a_recorded_run_is_a_refusal_not_an_empty_grid(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("15"))

    with pytest.raises(ComparisonsError) as refused:
        service.latest(**_kwargs(session_id, reflection_id))

    assert refused.value.code == "COMPARISONS_RUN_NOT_FOUND"
    assert refused.value.status == 404


def test_open_run_returns_the_payload_and_a_foreign_id_is_invisible(stack: Harness) -> None:
    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("16"))
    recorded = service.record(**_kwargs(session_id, reflection_id))
    run_id = recorded["run"]["run_id"]

    document = service.open_run(
        tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id, run_id=run_id
    )
    assert document["kind"] == "comparisons_run"
    assert _grid(document["result"]) == _grid(recorded["result"])
    assert document["run"]["run_id"] == run_id
    assert document["run"]["kind"] == RUN_DIFFERENCE

    # Another project asking for the same id gets the same answer as "no such run".
    with pytest.raises(ComparisonsError) as foreign:
        service.open_run(
            tenant_id=PREVIEW_TENANT_ID, project_id="P-OTHER", run_id=run_id
        )
    assert foreign.value.code == "COMPARISONS_RUN_NOT_FOUND"

    stack.scenarios.insert_run(
        ScenarioRun(
            run_id="diff-lookalike",
            tenant_id=PREVIEW_TENANT_ID,
            scenario_project_id=reflection_id,
            kind=RUN_MERGE,
            base_project_id=SOURCE,
            base_revision=0,
            target_revision=0,
            created_by="author-1",
            created_at=stack.clock(),
            payload={"contract_version": DIFF_SERVICE_VERSION},
        )
    )
    # A merge run is not a comparison, even though it shares the table and the prefix.
    with pytest.raises(ComparisonsError) as refused:
        service.open_run(
            tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id, run_id="diff-lookalike"
        )
    assert refused.value.code == "COMPARISONS_RUN_NOT_FOUND"
    assert refused.value.status == 404


def test_history_and_run_reads_take_the_callers_tenant(stack: Harness) -> None:
    """The store is keyed by tenant, so another tenant's id cannot list these rows."""

    session_id, reflection_id, service, _ = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("17"))
    service.record(**_kwargs(session_id, reflection_id))

    assert service.history(tenant_id="other-tenant", project_id=reflection_id)["count"] == 0


@pytest.mark.parametrize("limit", [0, -1, HISTORY_LIMIT_MAX + 1])
def test_a_history_limit_outside_the_contract_is_refused_not_clamped(
    stack: Harness, limit: int
) -> None:
    _, reflection_id, service, _ = _prepared(stack)

    with pytest.raises(ComparisonsError) as refused:
        service.history(tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id, limit=limit)

    assert refused.value.code == "COMPARISONS_LIMIT"
    assert refused.value.status == 400


def test_the_default_history_limit_is_the_documented_one(stack: Harness) -> None:
    _, reflection_id, service, _ = _prepared(stack)

    assert service.history(tenant_id=PREVIEW_TENANT_ID, project_id=reflection_id)[
        "limit"
    ] == DEFAULT_HISTORY_LIMIT


# ------------------------------------------------------------------ refusals


def test_a_stored_run_can_be_neither_edited_nor_deleted(stack: Harness) -> None:
    _, reflection_id, service, _ = _prepared(stack)

    for action in ("PUT", "PATCH", "DELETE"):
        with pytest.raises(ComparisonsError) as refused:
            service.refuse_mutation(action=action, target=reflection_id)
        assert refused.value.code == "COMPARISONS_IMMUTABLE"
        assert refused.value.status == 409


def test_the_window_never_applies_a_difference(stack: Harness) -> None:
    """Applying is the merge dialog's job (page index 633, printed "Page 112 of 187")."""

    _, _, service, _ = _prepared(stack)

    with pytest.raises(ComparisonsError) as refused:
        service.refuse_apply()

    assert refused.value.code == "COMPARISONS_APPLY_ELSEWHERE"
    assert refused.value.status == 405
    assert "scenario/merge" in (refused.value.detail or "")


class _Spoof:
    """Returns a payload about a project the caller did not ask about."""

    def __init__(self, engine: ScenarioDifferenceService) -> None:
        self._engine = engine

    def compare(self, *_args, **_kwargs):
        payload = self._engine.compare(*_args, **_kwargs)
        payload["result"]["sources"]["compared"]["tenant_id"] = "elsewhere"
        return payload


class _Refuser:
    """Raises what the engine raises, or nothing at all when the scope is blank."""

    def __init__(self, error: ScenarioError | None) -> None:
        self._error = error

    def compare(self, *_args, **_kwargs):
        if self._error is not None:
            raise self._error
        raise AssertionError("the engine must not be reached without a scope")


def test_an_answer_about_another_scope_is_refused(stack: Harness) -> None:
    """The engine authorizes through the session; the window still proves the scope.

    A payload that names a different tenant is refused rather than rendered, so a future
    engine change cannot quietly turn this window into a cross-project reader.
    """

    session_id, reflection_id, _, engine = _prepared(stack)
    _edit_reflection_activity(stack, reflection_id, duration_value=Decimal("18"))
    service = ComparisonsService(
        differences=_Spoof(engine), runs=stack.scenarios, clock=stack.clock
    )

    with pytest.raises(ComparisonsError) as refused:
        service.view(**_kwargs(session_id, reflection_id))

    assert refused.value.code == "COMPARISONS_CROSS_SCOPE"
    assert refused.value.status == 403


def test_an_engine_refusal_keeps_its_meaning_at_this_boundary(stack: Harness) -> None:
    """A cross-tenant link is a denial, not a 400, whatever the transport looks like."""

    service = ComparisonsService(
        differences=_Refuser(
            ScenarioError("SCENARIO_CROSS_TENANT_LINK", "denied").with_detail(
                source_tenant_id="t-2"
            )
        ),
        runs=stack.scenarios,
    )

    with pytest.raises(ComparisonsError) as refused:
        service.view(session_id="s", project_id="p", tenant_id="t", actor_user_id="a")

    assert refused.value.code == "COMPARISONS_CROSS_TENANT"
    assert refused.value.status == 403
    assert "source_tenant_id" in (refused.value.detail or "")


def test_an_unknown_engine_refusal_is_not_silently_dropped(stack: Harness) -> None:
    service = ComparisonsService(
        differences=_Refuser(ScenarioError("SCENARIO_SUPERUSER_REQUIRED", "not the owner")),
        runs=stack.scenarios,
    )

    with pytest.raises(ComparisonsError) as refused:
        service.view(session_id="s", project_id="p", tenant_id="t", actor_user_id="a")

    assert refused.value.code == "COMPARISONS_ENGINE_REFUSAL"
    assert refused.value.status == 400
    assert "SCENARIO_SUPERUSER_REQUIRED" in (refused.value.detail or "")


def test_a_store_rejection_is_not_reported_as_an_engine_bug(stack: Harness) -> None:
    """``ScenarioPersistenceError`` carries its code in the message, not an attribute."""

    _, _, service, _ = _prepared(stack)

    with pytest.raises(ComparisonsError) as refused:
        service.history(tenant_id=PREVIEW_TENANT_ID, project_id="   ")

    assert refused.value.code == "COMPARISONS_IDENTIFIER"
    assert refused.value.status == 400


# ------------------------------------------------------------------ catalogue


def test_the_catalogue_quotes_the_engine_and_the_help_it_was_built_from(stack: Harness) -> None:
    _, _, service, _ = _prepared(stack)

    catalogue = service.catalogue()

    assert catalogue["contract_version"] == COMPARISONS_CONTRACT
    assert catalogue["engine_contract_version"] == DIFF_SERVICE_VERSION
    assert catalogue["group_by_modes"] == [GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA]
    assert catalogue["group_by_default"] == GROUP_BY_ACTIVITY
    assert [item["value"] for item in catalogue["statuses"]] == list(HELP_STATUS_LABEL)
    assert catalogue["compared_domains"] == list(COMPARED_DOMAINS)
    assert catalogue["not_compared_domains"] == NOT_COMPARED_DOMAINS
    assert catalogue["record_writable"] is True
    assert catalogue["run_mutable"] is False
    assert catalogue["apply_available_here"] is False
    assert catalogue["help_basis"]["difference_grid"]["page_index"] == 634
    assert catalogue["help_basis"]["difference_grid"]["printed"] == "Page 113 of 187"
    assert catalogue["help_basis"]["compare_column"]["printed"] == "Page 2 of 79"
