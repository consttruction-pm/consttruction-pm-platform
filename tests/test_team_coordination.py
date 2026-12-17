"""Tests for the coordination derivations behind ``coordinate_team_tasks``.

The canonical task register has its own suites (``test_enterprise_task*.py``); this file covers the
derivation layer only, and covers it as a claim-attribution problem rather than as arithmetic:

* every flag an answer carries is traceable to a published rule id, and every published rule id that
  a register can produce is reachable by some row;
* what the register does not say is reported as a named absence (an unread dependency, a blocked task
  with no open dependency, a full page) instead of being defaulted away;
* the two read-back digests (population and dependency context) are proved capable of disagreeing
  before they are trusted for agreeing;
* no function in the module can write: it takes no store, so the proof is that a brief reports
  ``writes: "none"`` and that its follow-ups are marked unexecuted with the contract each would need.

The window, horizon and stale thresholds are inputs the caller declares, so the refusals for
out-of-range values are part of the contract being tested, not noise around it.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.enterprise_task import (
    EnterpriseTask,
    EnterpriseTaskPriority,
    EnterpriseTaskReference,
    EnterpriseTaskReferenceType,
    EnterpriseTaskStatus,
)
from construction_pm.team_coordination import (
    BRIEF_CONTRACT_VERSION,
    BRIEF_MODES,
    FOLLOWUP_RULES,
    MAX_LISTED_IDS,
    MAX_PROPOSALS_LISTED,
    RULES_VERSION,
    STANDUP_WINDOW_DEFAULT_DAYS,
    TEAM_DERIVATION_RULES,
    CoordinationWindow,
    TeamCoordinationError,
    assess_tasks,
    build_brief,
    dependency_context_digest,
    parse_moment,
    population_digest,
    resolve_window,
    resolved_in_window,
)

T0 = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)


def _task(task_id: str, **changes) -> EnterpriseTask:
    values = dict(
        task_id=task_id,
        tenant_id="t1",
        title=f"task {task_id}",
        created_by_user_id="u-seed",
        created_at=T0 - timedelta(days=20),
        project_id="p1",
        status=EnterpriseTaskStatus.OPEN,
        updated_at=T0 - timedelta(hours=4),
    )
    values.update(changes)
    return EnterpriseTask(**values)


def _completed(task_id: str, **changes) -> EnterpriseTask:
    values = dict(
        status=EnterpriseTaskStatus.COMPLETED,
        completed_at=T0 - timedelta(days=1),
        completed_by_user_id="u-ana",
    )
    values.update(changes)
    return _task(task_id, **values)


def _population(rows, **kwargs):
    kwargs.setdefault("as_of", T0)
    return assess_tasks(rows, **kwargs)


def _flags(population) -> dict[str, set[str]]:
    return {row.task_id: set(row.flags) for row in population.rows}


def _codes(population) -> set[str]:
    return {gap.code for gap in population.gaps}


def _window(kind: str = "standup", days: int = 1) -> CoordinationWindow:
    return resolve_window(kind=kind, as_of=T0, window_days=days)


# ---------------------------------------------------------------- population


def test_open_work_comes_from_the_stored_status_and_nothing_else() -> None:
    population = _population(
        [
            _task("A", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-ana"),
            _task("B", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id="u-ana"),
            _completed("C", assigned_user_id="u-ana"),
            _task("D", status=EnterpriseTaskStatus.CANCELLED, assigned_user_id="u-ana"),
        ]
    )
    flags = _flags(population)
    assert {"open_work"} <= flags["A"]
    assert {"open_work"} <= flags["B"]
    assert "open_work" not in flags["C"]
    assert "open_work" not in flags["D"]
    assert population.statuses["cancelled"] == 1


def test_a_terminal_task_is_not_called_unowned_or_missing_a_due_date() -> None:
    population = _population([_task("X", status=EnterpriseTaskStatus.CANCELLED)])
    assert "unowned" not in _flags(population)["X"]
    assert not [
        gap for gap in population.gaps
        if gap.code == "TASK_DUE_DATE_UNDECLARED" and gap.task_id == "X"
    ]


def test_overdue_and_due_soon_use_the_stored_instant_not_the_touch_time() -> None:
    population = _population(
        [
            _task("LATE", assigned_user_id="u-ana", due_at=T0 - timedelta(minutes=1)),
            _task("SOON", assigned_user_id="u-ana", due_at=T0 + timedelta(days=1)),
            _task("LATER", assigned_user_id="u-ana", due_at=T0 + timedelta(days=30)),
        ]
    )
    flags = _flags(population)
    assert "overdue" in flags["LATE"] and "due_soon" not in flags["LATE"]
    assert "due_soon" in flags["SOON"] and "overdue" not in flags["SOON"]
    assert not {"overdue", "due_soon"} & flags["LATER"]


def test_the_due_soon_horizon_is_a_declared_input_and_its_bound_is_a_refusal() -> None:
    row = _task("SOON", assigned_user_id="u-ana", due_at=T0 + timedelta(days=20))
    assert "due_soon" in _flags(_population([row], due_soon_horizon_days=30))["SOON"]
    assert "due_soon" not in _flags(_population([row]))["SOON"]
    with pytest.raises(TeamCoordinationError) as refused:
        _population([row], due_soon_horizon_days=0)
    assert refused.value.code == "TEAM_DUE_SOON_HORIZON_INVALID"


def test_staleness_uses_the_declared_window_and_a_missing_touch_falls_back_to_creation() -> None:
    untouched = _task("OLD", created_at=T0 - timedelta(days=40), updated_at=None)
    population = _population([untouched], stale_after_days=7)
    row = population.rows[0]
    assert "stale_no_activity" in row.flags
    assert row.last_touched == T0 - timedelta(days=40)
    assert row.last_touched_source == "created_at_fallback"
    assert "stale_no_activity" not in _flags(
        _population([untouched], stale_after_days=45)
    )["OLD"]
    with pytest.raises(TeamCoordinationError) as refused:
        _population([untouched], stale_after_days=0)
    assert refused.value.code == "TEAM_STALE_WINDOW_INVALID"


def test_blocked_work_names_the_open_dependency_it_can_see() -> None:
    population = _population(
        [
            _task("BLOCKER", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-ana"),
            _task("HELD", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id="u-ana",
                  dependency_ids=("BLOCKER",)),
        ]
    )
    row = next(item for item in population.rows if item.task_id == "HELD")
    assert "blocked_by_open_dependency" in row.flags
    assert "blocked_without_visible_cause" not in row.flags
    assert row.open_dependency_ids == ("BLOCKER",)


def test_a_blocked_task_with_no_visible_cause_says_so_instead_of_guessing() -> None:
    population = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id="u-ana")]
    )
    row = population.rows[0]
    assert "blocked_without_visible_cause" in row.flags
    gap = next(g for g in population.gaps if g.code == "TASK_BLOCKED_WITHOUT_VISIBLE_CAUSE")
    assert gap.task_id == "HELD"
    assert gap.rule == "TEAM-B6"


def test_a_completion_that_still_names_open_work_is_reported_as_an_inconsistency() -> None:
    population = _population(
        [
            _task("OPEN", assigned_user_id="u-ana"),
            _completed("DONE", dependency_ids=("OPEN",)),
        ]
    )
    assert "completed_with_open_dependency" in _flags(population)["DONE"]


def test_unowned_means_neither_a_user_nor_a_team_holds_the_task() -> None:
    population = _population(
        [
            _task("FREE"),
            _task("USER-HELD", assigned_user_id="u-ana"),
            _task("TEAM-HELD", assigned_team_id="team-9"),
        ]
    )
    flags = _flags(population)
    assert "unowned" in flags["FREE"]
    assert "unowned" not in flags["USER-HELD"]
    assert "unowned" not in flags["TEAM-HELD"]


def test_a_team_assignment_is_reported_as_closed_rather_than_as_an_owner() -> None:
    population = _population([_task("TEAM-HELD", assigned_team_id="team-9")])
    gap = next(g for g in population.gaps if g.code == "TEAM_TASK_TEAM_ASSIGNMENT_CLOSED")
    assert (gap.task_id, gap.rule) == ("TEAM-HELD", "TEAM-B8")
    assert "team-9" not in population.distinct_assignees
    # The summary count follows the same rule as the flag: a task a team holds is not also
    # reported as unowned, so the two numbers in one answer can never double-count it.
    assert population.as_dict()["unassigned_tasks"] == 0
    assert "unowned" not in _flags(population)["TEAM-HELD"]


def test_a_dependency_the_page_cannot_answer_stays_unresolved() -> None:
    population = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("GONE",))]
    )
    row = population.rows[0]
    assert row.unresolved_dependency_ids == ("GONE",)
    gap = next(g for g in population.gaps if g.code == "TASK_DEPENDENCY_UNRESOLVED")
    assert (gap.task_id, gap.rule) == ("HELD", "TEAM-B5")
    # The visible-cause claim is withheld too: an unread dependency is not an open one.
    assert "blocked_by_open_dependency" not in row.flags
    assert "blocked_without_visible_cause" not in row.flags


def test_a_cause_is_only_called_invisible_when_the_whole_chain_was_read() -> None:
    """Companion to the check above: the new gate fires, it does not simply never fire.

    A blocked task whose dependencies were all read and none of them open is exactly the case
    TEAM-B6 describes, and a terminal dependency leaves the same visible answer.
    """
    unread = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("MYSTERY",))]
    ).rows[0]
    read_open = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("MYSTERY",))],
        external_statuses={"MYSTERY": "in_progress"},
    ).rows[0]
    read_closed = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("MYSTERY",))],
        external_statuses={"MYSTERY": "completed"},
    ).rows[0]
    assert "blocked_without_visible_cause" not in unread.flags
    assert "blocked_by_open_dependency" in read_open.flags
    assert "blocked_without_visible_cause" in read_closed.flags


# ---------------------------------------------------------------- roster


def test_the_roster_only_verdicts_accounts_it_was_given() -> None:
    rows = [
        _task("INSIDE", assigned_user_id="u-ana"),
        _task("OUTSIDE", assigned_user_id="u-stranger"),
    ]
    flags = _flags(_population(rows, roster_user_ids=frozenset({"u-ana"})))
    assert "assignee_outside_roster" not in flags["INSIDE"]
    assert "assignee_outside_roster" in flags["OUTSIDE"]
    # No roster read means no verdict at all, not a register full of strangers.
    assert all("assignee_outside_roster" not in f for f in _flags(_population(rows)).values())


def test_an_outsider_is_also_a_named_gap_with_the_rule_behind_it() -> None:
    population = _population(
        [_task("OUTSIDE", assigned_user_id="u-stranger")],
        roster_user_ids=frozenset({"u-ana"}),
    )
    gap = next(g for g in population.gaps if g.code == "TASK_ASSIGNEE_OUTSIDE_ROSTER")
    assert (gap.task_id, gap.rule) == ("OUTSIDE", "TEAM-B9")


# ---------------------------------------------------------------- dependency context


def test_a_direct_read_of_a_finished_blocker_changes_the_answer_not_the_status() -> None:
    rows = [
        _task("HELD-A", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("DONE",),
              updated_at=T0 - timedelta(hours=1)),
        _task("HELD-B", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("LIVE",),
              updated_at=T0 - timedelta(hours=1)),
    ]
    population = _population(
        rows, external_statuses={"DONE": "completed", "LIVE": "in_progress"}
    )
    flags = _flags(population)
    held_a = next(r for r in population.rows if r.task_id == "HELD-A")
    held_b = next(r for r in population.rows if r.task_id == "HELD-B")
    # A terminal dependency leaves no visible cause; naming it is the honest answer.
    assert "blocked_without_visible_cause" in flags["HELD-A"]
    assert held_a.context_dependency_ids == ("DONE",)
    assert not held_a.unresolved_dependency_ids
    assert "blocked_by_open_dependency" in flags["HELD-B"]
    assert held_b.open_dependency_ids == ("LIVE",)
    assert population.as_dict()["dependencies_resolved_by_direct_read"] == 2


def test_an_unread_dependency_is_never_counted_as_resolved_by_a_read() -> None:
    population = _population(
        [_task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("MYSTERY",))],
        external_statuses={"OTHER": "completed"},
    )
    row = population.rows[0]
    assert row.unresolved_dependency_ids == ("MYSTERY",)
    assert not row.context_dependency_ids
    assert population.as_dict()["dependencies_resolved_by_direct_read"] == 0


def test_the_context_digest_is_order_free_and_moves_on_content() -> None:
    assert dependency_context_digest({"A": "open", "B": "cancelled"}) == \
        dependency_context_digest({"B": "cancelled", "A": "open"})
    assert dependency_context_digest({"A": "open"}) != \
        dependency_context_digest({"A": "open", "B": "cancelled"})
    assert dependency_context_digest({"A": "open"}) != dependency_context_digest({"A": "completed"})
    assert dependency_context_digest({}) != dependency_context_digest({"A": "open"})


# ---------------------------------------------------------------- digests


def test_the_population_digest_is_stable_and_moves_on_a_revision_bump() -> None:
    rows = [_task("A", assigned_user_id="u-ana"), _completed("B", assigned_user_id="u-ana")]
    assert population_digest(rows) == population_digest(list(reversed(rows)))
    bumped = [rows[0], replace(rows[1], revision=rows[1].revision + 1)]
    assert population_digest(rows) != population_digest(bumped), \
        "an always-equal digest would make every read-back guard vacuous"


def test_the_digest_reports_the_population_the_answer_used() -> None:
    rows = [_task("A", assigned_user_id="u-ana")]
    assert _population(rows).digest == population_digest(rows)


# ---------------------------------------------------------------- truncation and absence


def test_a_full_page_keeps_its_rows_but_loses_its_census_claim() -> None:
    population = _population(
        [_task("A", assigned_user_id="u-ana"), _task("B", assigned_user_id="u-ana")],
        population_complete=False,
    )
    assert len(population.rows) == 2
    assert population.truncation is not None
    assert population.population_complete is False
    assert "TASK_POPULATION_MAY_BE_TRUNCATED" in _codes(population)
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    assert brief["rollups"]["reliable_census"] is False
    assert population.truncation.rule == "TEAM-B1"
    assert population.truncation.task_id is None


def test_an_empty_register_is_named_as_absence_not_as_a_clean_team() -> None:
    population = _population(())
    assert not population.rows
    assert "TEAM_TASK_REGISTER_EMPTY" in _codes(population)
    with pytest.raises(TeamCoordinationError) as refused:
        build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    assert refused.value.code == "TEAM_BRIEF_NOTHING_TO_REPORT"


def test_a_missing_due_date_is_declared_rather_than_treated_as_never_due() -> None:
    population = _population([_task("NODUE", assigned_user_id="u-ana")])
    gap = next(g for g in population.gaps if g.code == "TASK_DUE_DATE_UNDECLARED")
    assert (gap.task_id, gap.rule) == ("NODUE", "TEAM-B2")
    assert "overdue" not in _flags(population)["NODUE"]


# ---------------------------------------------------------------- window resolution


def test_each_mode_default_and_a_caller_declared_window_are_all_sourced() -> None:
    standup = resolve_window(kind="standup", as_of=T0)
    assert (standup.days, standup.source) == (STANDUP_WINDOW_DEFAULT_DAYS, "default-1d")
    assert standup.start == T0 - timedelta(days=1) and standup.end == T0
    assert resolve_window(kind="weekly_review", as_of=T0, window_days=None).source == "default-7d"
    declared = resolve_window(kind="weekly_review", as_of=T0, window_days=14)
    assert (declared.days, declared.source) == (14, "caller-declared")
    assert declared.as_dict()["contains_start_excludes_end"] is True


def test_a_window_is_half_open_so_the_boundary_instant_belongs_to_the_next_one() -> None:
    window = _window()
    assert window.covers(window.start)
    assert not window.covers(window.end)
    assert not window.covers(None)


def test_only_the_two_declared_modes_exist() -> None:
    assert set(BRIEF_MODES) == {"standup", "weekly_review"}
    for kind in ("sprint", "daily", "STANDUP", "", None):
        with pytest.raises(TeamCoordinationError) as refused:
            resolve_window(kind=kind, as_of=T0, window_days=1)
        assert refused.value.code == "TEAM_BRIEF_MODE_INVALID"


@pytest.mark.parametrize(
    ("kind", "days", "code"),
    [
        ("standup", 30, "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS"),
        ("standup", 0, "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS"),
        ("standup", -1, "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS"),
        ("weekly_review", 2, "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS"),
        ("standup", True, "TEAM_WINDOW_DAYS_INVALID"),
        ("standup", "1", "TEAM_WINDOW_DAYS_INVALID"),
        ("standup", 1.0, "TEAM_WINDOW_DAYS_INVALID"),
    ],
)
def test_a_window_length_is_an_integer_in_the_mode_s_own_range(kind, days, code) -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        resolve_window(kind=kind, as_of=T0, window_days=days)
    assert refused.value.code == code


def test_a_naive_comparison_instant_is_refused_rather_than_assumed_local() -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        resolve_window(kind="standup", as_of=datetime(2026, 12, 17))
    assert refused.value.code == "TEAM_AS_OF_INVALID"


# ---------------------------------------------------------------- instant parsing


@pytest.mark.parametrize(
    "raw",
    [
        "2026-12-17T09:00:00Z",
        "2026-12-17T09:00:00+00:00",
        "2026-12-17T12:30:00+03:30",
        "2026-12-17T09:00:00.500000+00:00",
    ],
)
def test_an_aware_instant_is_accepted_and_normalised_to_utc(raw: str) -> None:
    parsed = parse_moment(raw, field_name="as_of")
    assert parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "raw",
    [
        "16/12/2026",
        "yesterday",
        "2026-12-17",
        "2026-12-17T09:00:00",
        " 2026-12-17T09:00:00Z ",
        "",
        None,
        123,
        True,
        ["2026-12-17T09:00:00Z"],
    ],
)
def test_an_instant_shape_the_register_cannot_confirm_is_refused_by_name(raw) -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        parse_moment(raw, field_name="as_of")
    assert refused.value.code == "TEAM_AS_OF_INVALID"


# ---------------------------------------------------------------- input honesty


def test_a_record_that_is_not_an_enterprise_task_is_refused_not_projected() -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        _population([{"task_id": "x"}])
    assert refused.value.code == "TEAM_TASK_RECORD_INVALID"


def test_a_duplicated_row_is_refused_rather_than_double_counted() -> None:
    row = _task("A", assigned_user_id="u-ana")
    with pytest.raises(TeamCoordinationError) as refused:
        _population([row, row])
    assert refused.value.code == "TEAM_TASK_DUPLICATE_ROW"
    assert population_digest([row, row]) != population_digest([row])


def test_a_naive_stored_instant_is_refused_rather_than_assumed() -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        _population([_task("N", due_at=datetime(2026, 12, 20))])
    assert refused.value.code == "TEAM_TASK_DUE_AT_INVALID"


def test_a_reference_that_is_not_a_stored_reference_is_refused() -> None:
    with pytest.raises(TeamCoordinationError) as refused:
        _population([_task("R", related_refs=("risk:R-1",))])
    assert refused.value.code == "TEAM_TASK_REFERENCE_INVALID"


def test_a_stored_reference_is_carried_into_the_answer_verbatim() -> None:
    population = _population(
        [_task("R", related_refs=(EnterpriseTaskReference(
            reference_type=EnterpriseTaskReferenceType.RISK, reference_id="R-1"),))]
    )
    assert population.rows[0].related_refs[0]["reference_type"] == "risk"
    assert population.rows[0].related_refs[0]["reference_id"] == "R-1"


# ---------------------------------------------------------------- resolved in window


def test_resolution_is_judged_on_the_stored_completion_instant_not_the_touch() -> None:
    window = CoordinationWindow(
        kind="weekly_review", start=T0 - timedelta(days=7), end=T0, source="probe", days=7
    )
    inside = _completed("IN", updated_at=T0 - timedelta(days=30),
                        completed_at=T0 - timedelta(days=2))
    outside = _completed("OUT", completed_at=T0 + timedelta(days=9))
    naive = replace(_completed("NAIVE"), completed_at=None)
    population = _population([inside, outside, naive], window=window)
    resolved = [row.task_id for row in resolved_in_window(population, window)]
    assert resolved == ["IN"]
    by_id = {row.task_id: row for row in population.rows}
    # A completion dated after the comparison instant is not "resolved this week", and a completion
    # the register never dated is not a resolution claim either.
    assert by_id["OUT"].completed_at > window.end.isoformat()
    assert by_id["NAIVE"].completed_at is None
    assert "touched_in_window" not in by_id["IN"].flags


def test_a_window_earlier_than_the_data_yields_an_empty_resolved_section_not_an_error() -> None:
    window = CoordinationWindow(
        kind="standup", start=T0 - timedelta(days=1), end=T0, source="probe", days=1
    )
    population = _population([_completed("OLD", completed_at=T0 - timedelta(days=9))], window=window)
    assert resolved_in_window(population, window) == ()
    brief = build_brief(population, window=window, as_of=T0, roster_state="roster-read")
    assert brief["sections"]["resolved"] == []


# ---------------------------------------------------------------- brief


def test_the_brief_sections_are_the_derivation_and_the_window_is_echoed() -> None:
    rows = [
        _task("LATE", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-ana",
              due_at=T0 - timedelta(days=2)),
        _task("STALE", assigned_user_id="u-ana", updated_at=T0 - timedelta(days=30),
              created_at=T0 - timedelta(days=60)),
        _task("FREE"),
        _task("BLOCKED", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id="u-ana"),
        _completed("RESOLVED", assigned_user_id="u-ana", completed_at=T0 - timedelta(hours=6)),
    ]
    window = resolve_window(kind="standup", as_of=T0, window_days=3)
    population = _population(rows, window=window, roster_user_ids=frozenset({"u-ana"}))
    brief = build_brief(population, window=window, as_of=T0, roster_state="roster-read")
    assert brief["contract_version"] == BRIEF_CONTRACT_VERSION
    assert brief["rules_version"] == RULES_VERSION
    assert brief["mode"] == "standup"
    assert brief["window"]["source"] == "caller-declared"
    assert brief["writes"] == "none"
    assert brief["roster_state"] == "roster-read"
    sections = brief["sections"]
    assert sections["resolved"] == ["RESOLVED"]
    assert sections["overdue"] == ["LATE"]
    assert sections["blocked"] == ["BLOCKED"]
    assert sections["unowned"] == ["FREE"]
    assert sections["stale"] == ["STALE"]
    assert "today_candidates" in sections and "carried_forward" not in sections


def test_a_weekly_review_reports_carried_work_and_a_standup_does_not() -> None:
    rows = [
        _task("CARIED", assigned_user_id="u-ana", updated_at=T0 - timedelta(days=9),
              created_at=T0 - timedelta(days=40)),
        _task("FRESH", assigned_user_id="u-ana", updated_at=T0 - timedelta(hours=2)),
    ]
    window = resolve_window(kind="weekly_review", as_of=T0, window_days=7)
    population = _population(rows, window=window, roster_user_ids=frozenset({"u-ana"}))
    brief = build_brief(population, window=window, as_of=T0, roster_state="roster-read")
    assert brief["sections"]["carried_forward"] == ["CARIED"]
    assert "today_candidates" not in brief["sections"]


def test_the_rollups_count_the_register_rather_than_the_page_being_shown() -> None:
    rows = [
        _task("A", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-ana"),
        _task("B", assigned_user_id="u-ana"),
        _task("C", assigned_user_id="u-bob",
              priority=EnterpriseTaskPriority.URGENT),
        _completed("D", assigned_user_id="u-ana"),
    ]
    population = _population(rows, roster_user_ids=frozenset({"u-ana", "u-bob"}))
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    rollups = brief["rollups"]
    assert rollups["per_assignee_open_counts"] == {"u-ana": 2, "u-bob": 1}
    assert rollups["status_counts"]["completed"] == 1
    assert rollups["priority_counts"]["urgent"] == 1
    assert rollups["distinct_assigned_users"] == 2
    assert rollups["reliable_census"] is True


def test_a_truncated_page_reports_its_rollups_without_claiming_a_census() -> None:
    population = _population(
        [_task("A", assigned_user_id="u-ana")], population_complete=False
    )
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-not-composed")
    assert brief["rollups"]["reliable_census"] is False
    assert brief["roster_state"] == "roster-not-composed"
    assert "TASK_POPULATION_MAY_BE_TRUNCATED" in {g["code"] for g in brief["derived_gaps"]}


def test_follow_ups_are_proposals_and_each_names_the_contract_it_would_need() -> None:
    rows = [
        _task("FREE", updated_at=T0 - timedelta(days=30), created_at=T0 - timedelta(days=40)),
        _task("LATE", assigned_user_id="u-ana", due_at=T0 - timedelta(days=1)),
        _task("STALE", assigned_user_id="u-ana", updated_at=T0 - timedelta(days=30),
              created_at=T0 - timedelta(days=40)),
    ]
    population = _population(rows, roster_user_ids=frozenset({"u-ana"}))
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    proposals = brief["follow_up_proposals"]
    assert proposals, "the register above supports follow-ups, so an empty list is a bug"
    for proposal in proposals:
        assert proposal["execution"] == "not-executed"
        assert proposal["rule"] in FOLLOWUP_RULES
        assert proposal["requires"], proposal
        assert "task_id" in proposal and "intent" in proposal
    assert {"TEAM-P1", "TEAM-P2", "TEAM-P4"} <= {p["rule"] for p in proposals}
    assert brief["follow_ups_truncated"] is False


def test_proposals_are_listed_up_to_the_bound_and_the_truncation_is_declared() -> None:
    rows = [_task(f"F{i}", updated_at=T0 - timedelta(days=30), created_at=T0 - timedelta(days=40))
            for i in range(MAX_PROPOSALS_LISTED + 5)]
    population = _population(rows)
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    assert len(brief["follow_up_proposals"]) == MAX_PROPOSALS_LISTED
    assert brief["follow_ups_listed"] == MAX_PROPOSALS_LISTED
    assert brief["follow_ups_truncated"] is True


def test_a_section_enumerates_the_page_it_was_given_without_silently_cutting() -> None:
    """Sections are not truncated behind the reader's back; the page is the bound, and it is declared.

    The honesty instrument for "did the answer show everything" is the population-level
    ``TASK_POPULATION_MAY_BE_TRUNCATED`` gap the tool layer raises from its page probe, so a section
    that quietly dropped ids would make that signal meaningless.
    """

    rows = [
        _completed(f"S{i}", completed_at=T0 - timedelta(hours=2))
        for i in range(MAX_LISTED_IDS + 6)
    ]
    window = _window(days=3)
    population = _population(rows, window=window)
    section = build_brief(population, window=window, as_of=T0, roster_state="roster-read")[
        "sections"
    ]["resolved"]
    assert sorted(section) == sorted(row.task_id for row in population.rows)
    assert len(section) == len(rows)


def test_the_brief_survives_json_serialisation_because_datetimes_are_text() -> None:
    import json

    population = _population([_task("A", assigned_user_id="u-ana")], window=_window())
    brief = build_brief(population, window=_window(), as_of=T0, roster_state="roster-read")
    assert json.loads(json.dumps(brief))["mode"] == "standup"


# ---------------------------------------------------------------- rule attribution


def test_every_rule_cited_by_an_answer_is_a_published_rule() -> None:
    rows = [
        _task("A", status=EnterpriseTaskStatus.BLOCKED, due_at=T0 - timedelta(days=1)),
        _task("B", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-stranger",
              updated_at=T0 - timedelta(days=40), created_at=T0 - timedelta(days=60)),
        _completed("C", dependency_ids=("A",)),
    ]
    population = _population(rows, window=_window(), roster_user_ids=frozenset({"u-ana"}))
    cited = {gap.rule for gap in population.gaps if gap.rule}
    proposals = build_brief(
        population, window=_window(), as_of=T0, roster_state="roster-read"
    )["follow_up_proposals"]
    cited |= {p["rule"] for p in proposals}
    assert cited <= set(TEAM_DERIVATION_RULES) | set(FOLLOWUP_RULES), sorted(cited)


def test_every_derivation_rule_a_register_can_produce_is_reachable() -> None:
    """Negative control for the rule table: a published rule nobody can cite is decoration."""

    rows = [
        _task("OPEN", status=EnterpriseTaskStatus.IN_PROGRESS, assigned_user_id="u-ana",
              due_at=T0 - timedelta(days=1)),
        _task("SOON", assigned_user_id="u-ana", due_at=T0 + timedelta(days=1)),
        _task("STALE", assigned_user_id="u-ana", updated_at=T0 - timedelta(days=40),
              created_at=T0 - timedelta(days=60)),
        _task("HELD", status=EnterpriseTaskStatus.BLOCKED, dependency_ids=("OPEN",)),
        _task("CAUSELESS", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id="u-ana"),
        _task("FREE"),
        _task("OUTSIDER", assigned_user_id="u-stranger"),
        _completed("RESOLVED", completed_at=T0 - timedelta(hours=3)),
        _completed("WITHOPEN", dependency_ids=("OPEN",)),
    ]
    window = resolve_window(kind="standup", as_of=T0, window_days=3)
    population = _population(
        rows, window=window, roster_user_ids=frozenset({"u-ana"})
    )
    flags = {flag for row in population.rows for flag in row.flags}
    reached = {
        "TEAM-B1": "open_work" in flags,
        "TEAM-B2": "overdue" in flags,
        "TEAM-B3": "due_soon" in flags,
        "TEAM-B4": "stale_no_activity" in flags,
        "TEAM-B5": "blocked_by_open_dependency" in flags,
        "TEAM-B6": "blocked_without_visible_cause" in flags,
        "TEAM-B7": bool(resolved_in_window(population, window)),
        "TEAM-B8": "unowned" in flags,
        "TEAM-B9": "assignee_outside_roster" in flags,
        "TEAM-B10": "completed_with_open_dependency" in flags,
    }
    assert all(reached.values()), sorted(k for k, v in reached.items() if not v)
    assert set(reached) | {"TEAM-P1"} == set(TEAM_DERIVATION_RULES)
