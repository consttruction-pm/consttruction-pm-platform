"""Status Updates (PCT-001): the state machine Ch.11 prints, run against the real register.

``Tools > Approvals > Status Updates`` is a review queue, so the interesting behaviour is not
arithmetic but permission and sequence: which card may take which action, what each button leaves
behind, and what the activity looks like before and after. Every test below is anchored to a
printed sentence from G57535-02 Ch.11 ("Page 6 of 31" to "Page 8 of 31") or to Ch.14's dialog
inventory ("Page 169 of 187" and "Page 170 of 187"), and the storage is
:class:`construction_pm.status_update_persistence.InMemoryStatusUpdateRegister` rather than a
hand-rolled dictionary, so the same rows the unit suite asserts are the rows SQLite and Postgres
have to hold.

Two decisions Help leaves open are asserted here as the code records them: ``approved`` and
``rejected`` are terminal, and the writes are gated on 'Add/Edit Activities Except Relationships'.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import ActivityMaster, DurationUnit
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.backend_p0.models import BackendScope
from construction_pm.status_update import (
    STATUS_UPDATE_ACTIONS,
    STATUS_UPDATE_CONTRACT_VERSION,
    STATUS_UPDATE_FILTERS,
    StatusUpdateError,
    StatusUpdateService,
    catalogue,
)
from construction_pm.status_update_persistence import InMemoryStatusUpdateRegister

SCOPE = BackendScope("T1", "P1", 3)


def _clock():
    # One hour apart so any two stamps in a test are ordered without depending on the wall clock.
    base = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
    ticks = iter(base + timedelta(hours=step) for step in range(48))
    return lambda: next(ticks)


class Activities:
    """The activity master, as the service sees it: two reads and a stored revision."""

    def __init__(self, rows):
        self.rows = {row.activity_id: row for row in rows}

    def get(self, scope, activity_id):
        return self.rows.get(activity_id)

    def list(self, scope):
        return tuple(self.rows.values())


class Progress:
    """The platform's own progress write, recorded rather than performed."""

    def __init__(self, activities):
        self.activities = activities
        self.calls: list[tuple[str, int, float]] = []
        self.result: dict[str, object] | None = None

    def update(self, activity, *, expected_revision, auth_context):
        self.calls.append((activity.activity_id, expected_revision, activity.percent_complete))
        stored = self.activities.get(activity.scope, activity.activity_id)
        if stored.record_revision != expected_revision:
            raise AssertionError("the revision guard should have stopped this write")
        self.activities.rows[activity.activity_id] = replace(
            stored, percent_complete=activity.percent_complete, record_revision=stored.record_revision + 1
        )
        return {"record_revision": stored.record_revision + 1, "fields_tracked": 1}


class Gate:
    def __init__(self, denial=None):
        self.denial = denial
        self.seen: list[str] = []

    def allow(self, action, auth_context):
        self.seen.append(action)
        return self.denial


class Blocked:
    def __init__(self, readiness):
        self.readiness = readiness

    def review_readiness(self, scope):
        return self.readiness


def activity(aid, **kwargs):
    row = ActivityMaster(
        scope=SCOPE,
        activity_id=aid,
        duration_value=Decimal("10"),
        duration_unit=DurationUnit.WORKING_DAY,
        name=f"{aid} name",
        wbs_id="W-1",
        primary_resource_id="R-1",
        percent_complete=10.0,
        record_revision=7,
    )
    for name, value in kwargs.items():
        row = replace(row, **{name: value})
    return row


AUTH = AuthorizationContext(tenant_id="T1", project_id="P1", user_id="rev-1")
AUTH_OTHER = AuthorizationContext(tenant_id="T1", project_id="P1", user_id="rev-2")
AUTH_STRANGER = AuthorizationContext(tenant_id="T1", project_id="P1", user_id="nobody")


@pytest.fixture()
def world():
    activities = Activities(
        [
            activity("A-1"),
            activity("A-2", wbs_id="W-2", primary_resource_id="R-2", remaining_duration=6),
        ]
    )
    register = InMemoryStatusUpdateRegister()
    progress = Progress(activities)
    gate = Gate()
    service = StatusUpdateService(
        register=register,
        activities=activities,
        progress=progress,
        gate=gate,
        clock=_clock(),
    )
    return type(
        "World", (), {"service": service, "activities": activities, "register": register,
                      "progress": progress, "gate": gate}
    )()


def submitted(world, aid="A-1", **kwargs):
    options = dict(
        activity_id=aid,
        expected_revision=7,
        proposed={"percent_complete": "55", "actual_start": "2026-12-05"},
        reviewer_ids=["rev-1", "rev-2"],
        required_reviewer_ids=["rev-1"],
        approval_rule="any",
        submitted_user="team-1",
    )
    options.update(kwargs)
    return world.service.submit(SCOPE, **options)


# -- the dialog's own vocabulary -------------------------------------------


def test_window_answers_the_controls_ch14_prints(world):
    """Search, Group By, the three filters, and the five buttons: the client renders this, not a
    copy written by hand."""

    window = world.service.window(SCOPE)
    assert window["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert window["filters"] == list(STATUS_UPDATE_FILTERS)
    assert window["actions"] == list(STATUS_UPDATE_ACTIONS)
    assert window["review_possible"] is True
    assert [row["label"] for row in window["fields"]][:3] == [
        "Actual Start",
        "Actual Finish",
        "Percent Complete",
    ]


def test_window_refuses_before_a_single_button_is_considered(world):
    """Ch.11's Note: "You cannot review status updates for projects that are checked out…"."""

    from construction_pm.status_update import ReviewReadiness

    world.service.readiness = Blocked(ReviewReadiness(checked_out_by="other"))
    window = world.service.window(SCOPE)
    assert window["review_possible"] is False
    assert window["refusal"]["code"] == "PROJECT_CHECKED_OUT"
    with pytest.raises(StatusUpdateError) as raised:
        world.service.hold(SCOPE, ["anything"], reviewer="rev-1")
    assert raised.value.code == "PROJECT_CHECKED_OUT"


def test_catalogue_labels_both_locales():
    payload = catalogue(locale="fa")
    assert payload["title"] == "بروزرسانی‌های وضعیت"
    assert {row["id"]: row["label"] for row in payload["filters"]}["held"] == "در نگه‌داشت"
    assert catalogue(locale="en")["states"][0]["label"] == "Pending"


# -- submitting --------------------------------------------------------------


def test_submit_computes_the_change_set_and_touches_nothing(world):
    """"updates made to activities must be approved before they are applied": the submitted card
    carries Help's Old/New pair and the activity keeps its stored percent."""

    result = submitted(world)
    update = result["update"]
    assert result["result"] == "submitted" and update["state"] == "pending"
    assert [(row["field"], row["old"], row["new"]) for row in update["changes"]] == [
        ("actual_start", None, "2026-12-05"),
        ("percent_complete", "10.0", "55"),
    ]
    assert world.activities.get(SCOPE, "A-1").percent_complete == 10
    assert world.progress.calls == []


def test_submit_reads_the_old_column_from_the_stored_record(world):
    """A caller cannot claim a before-value the activity never had."""

    result = world.service.submit(
        SCOPE,
        activity_id="A-2",
        expected_revision=7,
        changes=[{"field": "remaining_duration", "new": "4"}],
        reviewer_ids=["rev-1"],
    )
    row = result["update"]["changes"][0]
    assert row["old"] is not None and row["new"] == "4"


def test_submit_refuses_a_stale_record_and_an_empty_reviewer_list(world):
    with pytest.raises(StatusUpdateError) as stale:
        submitted(world, expected_revision=6)
    assert stale.value.code == "ACTIVITY_REVISION_STALE"
    assert stale.value.detail["stored_revision"] == 7
    with pytest.raises(StatusUpdateError) as nobody:
        submitted(world, reviewer_ids=[], required_reviewer_ids=[])
    assert nobody.value.code == "NO_REVIEWERS_ASSIGNED"
    with pytest.raises(StatusUpdateError) as missing:
        submitted(world, activity_id="A-9")
    assert missing.value.code == "ACTIVITY_NOT_FOUND"


# -- listing -----------------------------------------------------------------


def test_list_groups_and_counts_the_way_the_dialog_presents_them(world):
    submitted(world)
    submitted(world, activity_id="A-2", update_id="TDSU-A-2")
    listed = world.service.list_updates(SCOPE, state="pending")
    assert listed["counts"] == {"pending": 2, "held": 0, "rejected": 0}
    assert listed["total"] == 2
    by_resource = world.service.list_updates(SCOPE, group_by="resource", state="pending")
    assert sorted(group["key"] for group in by_resource["groups"]) == ["R-1", "R-2"]
    # Ch.14 groups by "whether a review is required", not by reviewer, so a pending card lands in
    # the one bucket Help names.
    by_review = world.service.list_updates(SCOPE, group_by="review", state="pending")
    assert [(group["key"], group["count"]) for group in by_review["groups"]] == [("review_required", 2)]
    assert by_review["groups"][0]["label"] == "Review Required"
    assert world.service.list_updates(SCOPE, state="pending", search="A-2")["total"] == 1
    with pytest.raises(StatusUpdateError) as bad:
        world.service.list_updates(SCOPE, state="approved")
    assert bad.value.code == "INVALID_STATE"


def test_a_card_reports_the_drift_the_activity_acquired_since(world):
    """Ch.14's cards carry the Old column; a card whose Old no longer matches is stale, and the
    window says so rather than showing a value that is no longer true."""

    submitted(world)
    card = world.service.list_updates(SCOPE, state="pending")["groups"][0]["cards"][0]
    assert card["outdated"] is False
    world.activities.rows["A-1"] = replace(world.activities.rows["A-1"], percent_complete=40)
    card = world.service.list_updates(SCOPE, state="pending")["groups"][0]["cards"][0]
    assert card["outdated"] is True and card["drifted_fields"] == ["percent_complete"]


def test_an_applied_card_is_measured_against_the_value_it_wrote(world):
    """Approve applies the card to the activity, so afterwards the card's own number IS the
    activity's. Holding an applied card to its Old column would flag every row in the Applied view
    as stale for ever, and a reviewer reading More… would be told the write they just approved had
    not taken. A later move away from the applied value is still worth reporting."""

    submitted(world, proposed={"percent_complete": "55"})
    world.service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH)
    assert world.service.details(SCOPE, "TDSU-A-1", auth_context=AUTH)["outdated"] is False
    world.activities.rows["A-1"] = replace(world.activities.rows["A-1"], percent_complete=70)
    opened = world.service.details(SCOPE, "TDSU-A-1", auth_context=AUTH)
    assert opened["outdated"] is True and opened["drifted_fields"] == ["percent_complete"]


def test_project_list_prints_the_three_counts(world):
    submitted(world)
    world.service.hold(SCOPE, ["TDSU-A-1"], reviewer="rev-1")
    rows = world.service.project_list(SCOPE, project_name="Foundation")
    assert rows == [
        {
            "project_id": "P1",
            "project_name": "Foundation",
            "searchable": "foundation p1",
            "pending": 0,
            "held": 1,
            "rejected": 0,
            "total": 1,
        }
    ]
    assert world.service.project_list(SCOPE, search="nothing") == []


# -- the five actions --------------------------------------------------------


def test_hold_then_remove_hold_follow_the_printed_button_rules(world):
    """"Hold: … only available in Pending view" and "Remove Hold: … only available in Held view"."""

    submitted(world)
    held = world.service.hold(SCOPE, ["TDSU-A-1"], reviewer="rev-1", reason="waiting on survey")
    assert held["applied"] == 1
    card = held["receipts"][0]
    assert card["state"] == "held" and card["held_at"] and card["hold_reason"] == "waiting on survey"
    back = world.service.remove_hold(SCOPE, ["TDSU-A-1"], reviewer="rev-1")
    assert back["receipts"][0]["state"] == "pending" and back["receipts"][0]["held_at"] == ""
    # And Remove Hold refuses from the Pending view, which is the other half of the printed rule.
    refused = world.service.remove_hold(SCOPE, ["TDSU-A-1"], reviewer="rev-1")
    assert refused["refused"] == 1
    assert refused["receipts"][0]["error"] == "STATE_NOT_ALLOWED"


def test_override_retypes_the_new_column_and_leaves_the_card_awaiting_approval(world):
    """"After you have changed the data entered for the update, you can later approve the update." """

    submitted(world)
    result = world.service.override(
        SCOPE, ["TDSU-A-1"], reviewer="rev-1", values={"percent_complete": "60"}, notify=True
    )
    card = result["receipts"][0]
    assert card["state"] == "pending"
    assert card["overridden_at"]
    row = [row for row in card["changes"] if row["field"] == "percent_complete"][0]
    assert row["override"] == "60" and row["proposed"] == "60" and row["new"] == "55"
    assert card["notify_submitter"] is True
    assert world.progress.calls == []


def test_override_refuses_a_field_the_update_never_changed(world):
    submitted(world)
    result = world.service.override(
        SCOPE, ["TDSU-A-1"], reviewer="rev-1", values={"float_outstanding_increments": "3"}
    )
    assert result["receipts"][0]["error"] == "OVERRIDE_FIELD_NOT_IN_UPDATE"


def test_reject_records_the_reason_against_the_field_it_belongs_to(world):
    """The Reject dialog prints "Reason for Rejection: Enter the reason you are rejecting the
    update against the relevant fields" plus Comments and the notify box (page 123 of 187)."""

    submitted(world)
    result = world.service.reject(
        SCOPE,
        ["TDSU-A-1"],
        reviewer="rev-1",
        comments="not verified",
        reasons={"percent_complete": "field count wrong"},
        notify=True,
    )
    card = result["receipts"][0]
    assert card["state"] == "rejected" and card["rejected_at"] and card["rejection_comments"] == "not verified"
    assert card["changes"][1]["rejection_reason"] == "field count wrong"
    assert world.activities.get(SCOPE, "A-1").percent_complete == 10
    reviews = world.register.reviews("T1", "P1", "TDSU-A-1")
    assert [review.action for review in reviews] == ["reject"]


def test_approve_writes_through_the_progress_api_and_stops_at_the_second_click(world):
    """"Approve: Applies the data from the selected status updates to the associated activities."
    The write goes through the platform's progress API, so the history event and the revision
    check are the ones the Update Progress window already uses."""

    submitted(world)
    result = world.service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH)
    card = result["receipts"][0]
    assert card["state"] == "approved" and card["applied"] is True and card["applied_revision"] == 8
    assert world.progress.calls == [("A-1", 7, 55.0)]
    assert world.activities.get(SCOPE, "A-1").percent_complete == 55
    again = world.service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH)
    assert again["receipts"][0]["error"] == "STATE_NOT_ALLOWED"


def test_the_all_rule_waits_for_every_required_reviewer(world):
    """"must be approved by all assigned reviewers before it is accepted" (page 170 of 187)."""

    submitted(
        world,
        changes=[{"field": "remaining_duration", "new": "4"}],
        required_reviewer_ids=["rev-1", "rev-2"],
        approval_rule="all",
        update_id="TDSU-all",
    )
    first = world.service.approve(SCOPE, ["TDSU-all"], auth_context=AUTH)
    assert first["receipts"][0]["applied"] is False
    assert first["receipts"][0]["awaiting_reviewer_ids"] == ["rev-2"]
    assert first["receipts"][0]["state"] == "pending"
    second = world.service.approve(SCOPE, ["TDSU-all"], auth_context=AUTH_OTHER)
    assert second["receipts"][0]["state"] == "approved" and second["receipts"][0]["applied"] is True
    reviewers = world.service.reviewers(SCOPE, "TDSU-all")
    assert reviewers["rule_label"] == "All assigned reviewers must approve before it is accepted"
    assert reviewers["approved_by"] == ["rev-1", "rev-2"]
    assert reviewers["pending_reviewer_ids"] == []


def test_only_an_assigned_reviewer_or_a_superuser_may_act(world):
    """Ch.11: "Reviewers can approve, reject, hold, remove hold from, or override a status
    update", and "Users assigned the Project Superuser or Admin Superuser profiles can also
    process status updates." """

    submitted(world)
    stranger = world.service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH_STRANGER)
    assert stranger["receipts"][0]["error"] == "NOT_A_ASSIGNED_REVIEWER"
    assert world.progress.calls == []

    superworld = StatusUpdateService(
        register=world.register,
        activities=world.activities,
        progress=world.progress,
        gate=Gate(),
        clock=_clock(),
        profiles=lambda ctx: ("Project Superuser",),
    )
    submitted(world, activity_id="A-2", update_id="TDSU-A-2")
    by_superuser = superworld.approve(SCOPE, ["TDSU-A-2"], auth_context=AUTH_STRANGER)
    assert by_superuser["receipts"][0]["state"] == "approved"


def test_a_batch_reports_each_card_on_its_own_terms(world):
    """"Select one or more status update cards, then click Approve" — so one card's refusal cannot
    be the answer for the whole selection."""

    submitted(world)
    submitted(world, activity_id="A-2", update_id="TDSU-A-2")
    world.service.reject(SCOPE, ["TDSU-A-2"], reviewer="rev-1")
    batch = world.service.approve(SCOPE, ["TDSU-A-1", "TDSU-A-2"], auth_context=AUTH)
    assert batch["selected"] == 2 and batch["applied"] == 1 and batch["refused"] == 1
    assert batch["receipts"][1]["error"] == "STATE_NOT_ALLOWED"
    assert batch["receipts"][0]["state"] == "approved"


def test_the_privilege_gate_decides_before_any_card_is_touched(world):
    """The recorded inference: Ch.11 says "appropriate OBS privileges" without naming one, so the
    activity write's own box decides."""

    submitted(world)
    service = StatusUpdateService(
        register=world.register,
        activities=world.activities,
        progress=world.progress,
        gate=Gate("PRIVILEGE_DENIED"),
        clock=_clock(),
    )
    with pytest.raises(StatusUpdateError) as raised:
        service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH)
    assert raised.value.code == "PRIVILEGE_DENIED"
    assert raised.value.detail["privilege"] == "project.add_edit_activities_except_relationships"
    assert world.progress.calls == []


def test_an_approve_with_nowhere_to_write_is_refused(world):
    submitted(world)
    world.service.progress = None
    result = world.service.approve(SCOPE, ["TDSU-A-1"], auth_context=AUTH)
    assert result["receipts"][0]["error"] == "PROGRESS_WRITE_UNAVAILABLE"


def test_no_cards_selected_is_not_a_silently_empty_batch(world):
    submitted(world)
    with pytest.raises(StatusUpdateError) as raised:
        world.service.approve(SCOPE, [], auth_context=AUTH)
    assert raised.value.code == "NO_CARDS_SELECTED"


# -- discussion and email ----------------------------------------------------


def test_the_thread_is_saved_with_the_update_and_filters_both_ways(world):
    """"can communicate with the submitting user by email or in a Discussion thread saved with the
    status update", and the dialog offers "all …, only those you sent, or only those received"."""

    submitted(world)
    world.service.post_discussion(SCOPE, "TDSU-A-1", author="rev-1", body="please confirm the date")
    world.service.post_discussion(SCOPE, "TDSU-A-1", author="team-1", body="confirmed, 55 percent")
    everything = world.service.discussions(SCOPE, "TDSU-A-1", viewer="rev-1", show="all")
    assert [entry["author"] for entry in everything["entries"]] == ["rev-1", "team-1"]
    assert [
        entry["author"] for entry in world.service.discussions(
            SCOPE, "TDSU-A-1", viewer="rev-1", show="sent"
        )["entries"]
    ] == ["rev-1"]
    received = world.service.discussions(SCOPE, "TDSU-A-1", viewer="rev-1", show="received")
    assert [entry["author"] for entry in received["entries"]] == ["team-1"]
    oldest = world.service.discussions(SCOPE, "TDSU-A-1", viewer="rev-1", order="oldest")
    assert oldest["entries"][0]["author"] == "rev-1"
    with pytest.raises(StatusUpdateError) as empty:
        world.service.post_discussion(SCOPE, "TDSU-A-1", author="rev-1", body="   ")
    assert empty.value.code == "EMPTY_DISCUSSION_ENTRY"
    with pytest.raises(StatusUpdateError) as bad_filter:
        world.service.discussions(SCOPE, "TDSU-A-1", show="mine")
    assert bad_filter.value.code == "INVALID_DISCUSSION_FILTER"


def test_send_email_records_the_request_without_claiming_a_delivery(world):
    """The button is printed ("Send Email: Click to send an email about the status update"); no
    transport exists in this codebase, so the receipt says what actually happened."""

    submitted(world)
    result = world.service.send_email(SCOPE, "TDSU-A-1", sender="rev-1", note="fyi")
    assert result["result"] == "recorded" and result["delivered"] is False
    assert result["recipients"] == ["team-1"]
    review = world.register.reviews("T1", "P1", "TDSU-A-1")[-1]
    assert review.action == "email" and review.detail["note"] == "fyi"


# -- More… -------------------------------------------------------------------


def test_details_answers_the_more_dialog_with_three_dates_and_two_registers(world):
    """Submitted/Held/Rejected Date, activity codes and UDFs (page 170 of 187). The Held Date is
    "available only if the status update has been put on hold"."""

    submitted(world)
    blank = world.service.details(SCOPE, "TDSU-A-1")
    assert blank["held_date_available"] is False and blank["rejected_date_available"] is False
    world.service.hold(SCOPE, ["TDSU-A-1"], reviewer="rev-1")
    held = world.service.details(SCOPE, "TDSU-A-1")
    assert held["held_date_available"] is True and held["held_date"]
    assert held["codes_from"] == "activity-master" and held["udfs_from"] == "activity-master"
    assert held["activity_codes"] == [] and held["udf_values"] == []


class Codes:
    def activity_codes(self, scope, activity_id, *, auth_context):
        return [{"code_type": "Discipline", "value": "Structural"}, {"code_type": "Risk", "value": "High"}]

    def activity_udf_values(self, scope, activity_id, *, auth_context):
        return [{"field": "Concrete Grade", "value": "C40"}]


class BrokenReader:
    def activity_codes(self, scope, activity_id, *, auth_context):
        raise AssertionError("the code register is unavailable to this session")


def test_details_reads_codes_and_udfs_from_the_registers_that_own_them(world):
    """The activity master carries no code assignments, so the window has to reach the registers
    that do; when it cannot, the answer says which register was unreachable."""

    submitted(world)
    world.service.codes = Codes()
    world.service.udf = Codes()
    details = world.service.details(SCOPE, "TDSU-A-1", auth_context=AUTH)
    assert details["activity_codes"] == [
        {"code_type": "Discipline", "value": "Structural"},
        {"code_type": "Risk", "value": "High"},
    ]
    assert details["codes_from"] == "code-assignments"
    assert details["udfs_from"] == "udf-values"
    world.service.codes = BrokenReader()
    details = world.service.details(SCOPE, "TDSU-A-1", auth_context=AUTH)
    assert details["activity_codes"] == [] and details["codes_from"] == "code-assignments:unavailable"
