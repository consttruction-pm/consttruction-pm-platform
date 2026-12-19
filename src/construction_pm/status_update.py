"""Status Updates (PCT-001): the review behind Tools ▸ Approvals ▸ Status Updates.

Help G57535-02 Ch.11 "Approvals (P6 EPPM Only)" prints the workflow and Ch.14 prints the
window. Every rule below is quoted or paraphrased from one of those two places; where this
module has to decide something Help leaves open, the decision is called out as an inference
instead of being dressed up as a citation.

Chapter 11, printed "Page 6 of 31" to "Page 8 of 31":

* "With the optional P6 Team Member Web module installed, project managers can require that
  updates made to activities must be approved before they are applied. If they have the
  appropriate OBS privileges, reviewers can process those updates in P6 Professional when
  connected to a P6 EPPM database. Users assigned the Project Superuser or Admin Superuser
  profiles can also process status updates." — the submitted set is inert until a reviewer
  processes it, and the reviewer set is not the only audience: a superuser profile may act.
* "Status updates are be configured in P6 and can require one or multiple reviewers to
  approve each update before applying it. Reviewers can approve, reject, hold, remove hold
  from, or override a status update and can communicate with the submitting user by email or
  in a Discussion thread saved with the status update." — five actions, one approval rule
  (any / all), an email channel and a discussion thread stored *with the update*.
* "You cannot review status updates for projects that are checked out, projects that are
  opened exclusively by another user, or if you are working in offline mode." — three named
  refusals that apply before any of the five actions is considered.
* Approving or rejecting: "Choose Tools, Approvals, Status Updates." then Group By (Project,
  Resource, Review), select projects, "select whether to view Pending, Held, or Rejected
  status updates", review the changed fields ("click View More to see all the changes"),
  then "Select one or more status update cards, then click Approve to approve the updates or
  click Reject to reject the updates."
* Overriding: "In the New column, modify the values for the fields you need to change for
  each card you are overriding", optionally "mark the Notify Team Member by Email checkbox",
  "Click Override", and — the sentence that fixes the state machine — "After you have changed
  the data entered for the update, you can later approve the update." An override therefore
  rewrites the proposed values and leaves the update awaiting approval.
* Putting status updates on hold: "Select to view Pending status updates. Select the updates
  you want to place on hold, then click Hold." plus "You can remove a hold from status
  updates in the Held view by selecting them, then clicking Remove Hold."
* Participating in discussions: the Discussion dialog box is opened from a card, offers
  "all discussion entries, only those you sent, or only those received", sorts "newest
  entries or oldest entries at the top", and posts with "Click Post".
* "Viewing the update history of an activity" is printed in the chapter and in the table of
  contents (printed "Page 8 of 31") with the body "1. .....". Nothing is printed for it, so
  this module does not invent a procedure; the durable change history the platform already
  keeps is :mod:`construction_pm.activity_progress_history`, and the window links to it.

Chapter 14, "Status Updates dialog box (P6 EPPM only)", printed "Page 169 of 187" and the
Status Cards on the following page, names the controls this service has to answer: Search,
Group By (Projects, Resources, Review type), the Project List which "shows the number of
pending, held, and rejected updates for each project", the Pending / Held / Rejected filters,
Refresh, Approve ("Applies the data from the selected status updates to the associated
activities"), Reject, "Hold: … This button is only available in Pending view", "Remove Hold:
… only available in Held view", Override, Select All, Clear All, and a second Search for the
card list. The cards carry Activity ID and Name, Send Email, Discussions, Reviewers ("whether
the status update can be approved by any one of the assigned reviewers, or must be approved by
all assigned reviewers", the assigned list, who must act, who has already approved), More…
(Submitted/Held/Rejected Date, activity codes, UDFs), Project, WBS, Submitted User, Changed
Field Name, Old and New.

The two dialog boxes the buttons open are printed separately: "Override Status Updates dialog
box" (printed "Page 110 of 187") with Activity ID and Name, WBS, Submitted User, Changed Field
Name, Old, "New: Type the new value you want to assign to the field" and "Notify Team Member
by Email"; and "Reject Status Updates dialog box" (printed "Page 123 of 187") which adds
"Reason for Rejection: Enter the reason you are rejecting the update against the relevant
fields", "Comments" and the same notify checkbox.

Two inferences, stated plainly. First, the printed button rules only constrain Hold and
Remove Hold, so this module treats ``approved`` and ``rejected`` as terminal and allows the
other three actions from ``pending`` or ``held``; nothing in Help prints a way back out of a
rejection. Second, Help prints no privilege name for status-update approval anywhere — the
chapter says "appropriate OBS privileges" without a spelling — so the writes are gated on
'Add/Edit Activities Except Relationships', which is the privilege Ch.11 prints for the
activity write that Approve performs, and that choice is recorded rather than hidden.
"""

from __future__ import annotations

"""Domain rules and the review service for one project's status updates.

The register that stores them lives in
:mod:`construction_pm.status_update_persistence`; this module owns the vocabulary, the
state machine and the arithmetic of the counts the Project List prints.
"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .activity_progress_history import (
    PROGRESS_TRACKED_FIELDS,
    ProgressFieldChange,
    progress_field_value,
)
from .application.authorization import AuthorizationContext, AuthorizationError
from .backend_p0.models import BackendScope
from .security_profiles import (
    SUPERUSER_GLOBAL_PROFILE_ID,
    SUPERUSER_PROJECT_PROFILE_ID,
)
from .p6_field_registry import get_field

# --------------------------------------------------------------------------- vocabulary

STATUS_UPDATE_CONTRACT_VERSION = "p6-status-update.v1"

#: The dialog's filter row prints three views; an applied update leaves all three.
STATUS_UPDATE_STATES: tuple[str, ...] = ("pending", "held", "rejected", "approved")
STATUS_UPDATE_FILTERS: tuple[str, ...] = ("pending", "held", "rejected")

#: "On the Group By list, select whether to group the list by Project, Resource, or Review."
STATUS_UPDATE_GROUPS: tuple[str, ...] = ("project", "resource", "review")

#: Help's Reviewers card: "approved by any one of the assigned reviewers, or must be
#: approved by all assigned reviewers before it is accepted".
APPROVAL_RULES: tuple[str, ...] = ("any", "all")

#: The five actions Ch.11 prints, in the order the chapter lists them.
STATUS_UPDATE_ACTIONS: tuple[str, ...] = (
    "approve",
    "reject",
    "hold",
    "remove_hold",
    "override",
)

#: Actions allowed from each state. Hold/Remove Hold are printed button rules; the rest is
#: the inference recorded in the module docstring.
_ALLOWED_STATES: dict[str, tuple[str, ...]] = {
    "approve": ("pending", "held"),
    "reject": ("pending", "held"),
    "override": ("pending", "held"),
    "hold": ("pending",),
    "remove_hold": ("held",),
}

#: Discussion filters, from "optionally select whether to show all discussion entries, only
#: those you sent, or only those received".
DISCUSSION_FILTERS: tuple[str, ...] = ("all", "sent", "received")
DISCUSSION_SORTS: tuple[str, ...] = ("newest", "oldest")

#: Superuser profiles named by Ch.11's overview sentence. They may process an update without
#: appearing in the assigned reviewer list. Both spellings are held: the profile window stores the
#: display name ("Project Superuser", G57530-01 §8 p. 73) while the assignment rows the platform
#: resolves are keyed by the builtin profile ids, and a name that cannot be resolved must not turn
#: a superuser into an unassigned reviewer.
SUPERUSER_PROFILES: frozenset[str] = frozenset(
    {
        "project_superuser",
        "admin_superuser",
        "Project Superuser",
        "Admin Superuser",
        SUPERUSER_PROJECT_PROFILE_ID,
        SUPERUSER_GLOBAL_PROFILE_ID,
    }
)

#: The privilege this unit gates writes on, and the honest reason: Help prints no privilege
#: name for status-update approval, and Ch.11 prints this one for the activity write Approve
#: performs ("you must have the 'Add/Edit Activities Except Relationships' privilege",
#: printed "Page 29 of 31").
STATUS_UPDATE_PRIVILEGE = "project.add_edit_activities_except_relationships"


class StatusUpdateError(ValueError):
    """A status update, a review decision, or the request for one, that cannot be honoured."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": dict(self.detail)}


def _text(name: str, value: Any, *, allow_blank: bool = False) -> str:
    if not isinstance(value, str) or (not allow_blank and not value.strip()):
        raise StatusUpdateError(f"INVALID_{name}")
    return value.strip()


def _stamp(name: str, value: Any) -> str:
    """Timestamp text: an empty optional stamp stays empty, a real one keeps ISO form."""

    if value is None or (isinstance(value, str) and not value.strip()):
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return _text(name, value)


# "Changed Field Name: The name of the fields that were changed during the status update."
# The names come from the platform's own P6 field catalogue, not from a hand-written table:
# Actual Start, Actual Finish, Percent Complete, Remaining Duration, Remaining Start,
# Expected Finish, Suspend Date, Resume Date, Activity Status and Status Code are all printed
# rows of docs/reference/help (activity_status → "Activity Status", printed row
# ``activity.activity_status`` of the field registry).
_PROGRESS_FIELD_ROWS: dict[str, str] = {
    "actual_start": "activity.actual_start",
    "actual_finish": "activity.actual_finish",
    "percent_complete": "activity.percent_complete",
    "remaining_duration": "activity.remaining_duration",
    "remaining_start": "activity.remaining_start",
    "expected_finish": "activity.expected_finish",
    "suspend_date": "activity.suspend_date",
    "resume_date": "activity.resume_date",
    "status": "activity.activity_status",
    "status_code": "activity.status_code",
}


def progress_field_label(field_name: str) -> str:
    """Help's own column spelling for one tracked progress field."""

    if field_name not in _PROGRESS_FIELD_ROWS:
        raise StatusUpdateError("UNKNOWN_PROGRESS_FIELD", {"field": field_name})
    try:
        return get_field(_PROGRESS_FIELD_ROWS[field_name]).display_name
    except Exception:  # noqa: BLE001 - a registry gap must not fail a review
        return field_name


# --------------------------------------------------------------------------- the change set


@dataclass(frozen=True)
class StatusFieldChange:
    """One proposed field value: the Old and New pair the card prints.

    ``override`` holds the value a reviewer typed into the New column of the Override Status
    Updates dialog box; ``rejection_reason`` holds the per-field "Reason for Rejection" the
    Reject dialog box asks for. Neither rewrites ``new``: the submitting user's proposal stays
    visible next to the reviewer's edit, which is what lets an overridden card still be
    approved later.
    """

    field: str
    old: str | None
    new: str | None
    override: str | None = None
    rejection_reason: str = ""

    def validate(self) -> None:
        if self.field not in PROGRESS_TRACKED_FIELDS:
            raise StatusUpdateError("UNKNOWN_PROGRESS_FIELD", {"field": self.field})
        if self.old == self.new and self.override is None:
            raise StatusUpdateError("EMPTY_PROGRESS_CHANGE", {"field": self.field})

    @property
    def label(self) -> str:
        return progress_field_label(self.field)

    @property
    def proposed(self) -> str | None:
        """The value that reaches the activity if this change is applied."""

        return self.new if self.override is None else self.override

    @property
    def overridden(self) -> bool:
        return self.override is not None

    def as_row(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "label": self.label,
            "old": self.old,
            "new": self.new,
            "override": self.override,
            "proposed": self.proposed,
            "rejection_reason": self.rejection_reason,
        }

    @classmethod
    def from_progress_change(cls, change: ProgressFieldChange) -> "StatusFieldChange":
        return cls(field=change.field, old=change.before, new=change.after)


def changes_from_payload(payload: Iterable[Mapping[str, Any]]) -> tuple[StatusFieldChange, ...]:
    out: list[StatusFieldChange] = []
    seen: set[str] = set()
    for item in payload:
        if not isinstance(item, Mapping):
            raise StatusUpdateError("INVALID_CHANGE")
        name = _text("FIELD", item.get("field"))
        if name in seen:
            raise StatusUpdateError("DUPLICATE_PROGRESS_FIELD", {"field": name})
        seen.add(name)
        change = StatusFieldChange(
            field=name,
            old=_none_text(item.get("old")),
            new=_none_text(item.get("new")),
            override=_none_text(item.get("override")),
            rejection_reason=str(item.get("rejection_reason") or ""),
        )
        change.validate()
        out.append(change)
    if not out:
        raise StatusUpdateError("EMPTY_PROGRESS_CHANGE")
    return tuple(out)


def _none_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (int, float)):
        return str(value)
    return _text("FIELD_VALUE", value)


# --------------------------------------------------------------------------- the record


@dataclass(frozen=True)
class StatusUpdate:
    """One submitted status update, as the register stores it.

    The submitted values, the reviewer set and the workflow timestamps are durable; the
    activity's current name, WBS, codes and UDFs are read from the master repositories when a
    card is composed, exactly as the window reads them, so a rename does not rewrite history.
    """

    scope: BackendScope
    update_id: str
    activity_id: str
    activity_name: str
    wbs_id: str
    resource_id: str
    submitted_user: str
    submitted_at: str
    state: str
    changes: tuple[StatusFieldChange, ...]
    reviewer_ids: tuple[str, ...] = ()
    required_reviewer_ids: tuple[str, ...] = ()
    approval_rule: str = "any"
    hold_reason: str = ""
    rejection_comments: str = ""
    notify_submitter: bool = False
    held_at: str = ""
    rejected_at: str = ""
    applied_at: str = ""
    overridden_at: str = ""
    applied_revision: int | None = None
    contract_version: str = STATUS_UPDATE_CONTRACT_VERSION

    def validate(self) -> None:
        self.scope.validate()
        for name in ("update_id", "activity_id", "submitted_user"):
            _text(name.upper(), getattr(self, name))
        if not isinstance(self.activity_name, str):
            raise StatusUpdateError("INVALID_ACTIVITY_NAME")
        _stamp("SUBMITTED_AT", self.submitted_at)
        if not self.submitted_at:
            raise StatusUpdateError("INVALID_SUBMITTED_AT")
        if self.state not in STATUS_UPDATE_STATES:
            raise StatusUpdateError("INVALID_STATE", {"state": self.state})
        if self.approval_rule not in APPROVAL_RULES:
            raise StatusUpdateError("INVALID_APPROVAL_RULE", {"rule": self.approval_rule})
        for name in ("held_at", "rejected_at", "applied_at", "overridden_at"):
            _stamp(name.upper(), getattr(self, name))
        if not self.changes:
            raise StatusUpdateError("EMPTY_PROGRESS_CHANGE")
        for change in self.changes:
            change.validate()
        if self.state == "held" and not self.held_at:
            raise StatusUpdateError("HELD_UPDATE_WITHOUT_HELD_DATE")
        if self.state == "rejected" and not self.rejected_at:
            raise StatusUpdateError("REJECTED_UPDATE_WITHOUT_REJECTED_DATE")
        if self.state == "approved" and not self.applied_at:
            raise StatusUpdateError("APPLIED_UPDATE_WITHOUT_APPLIED_DATE")

    @property
    def project_id(self) -> str:
        return self.scope.project_id

    @property
    def tenant_id(self) -> str:
        return self.scope.tenant_id

    @property
    def assigned_reviewers(self) -> tuple[str, ...]:
        return self.reviewer_ids or self.required_reviewer_ids

    @property
    def reviewers_required(self) -> tuple[str, ...]:
        return self.required_reviewer_ids or self.reviewer_ids

    @property
    def proposed_changes(self) -> tuple[StatusFieldChange, ...]:
        return tuple(change for change in self.changes if change.proposed is not None)

    def as_row(self) -> dict[str, Any]:
        return {
            "update_id": self.update_id,
            "project_id": self.project_id,
            "activity_id": self.activity_id,
            "activity_name": self.activity_name,
            "wbs_id": self.wbs_id,
            "resource_id": self.resource_id,
            "submitted_user": self.submitted_user,
            "submitted_at": self.submitted_at,
            "state": self.state,
            "approval_rule": self.approval_rule,
            "reviewer_ids": list(self.reviewer_ids),
            "required_reviewer_ids": list(self.required_reviewer_ids),
            "changes": [change.as_row() for change in self.changes],
            "held_at": self.held_at,
            "rejected_at": self.rejected_at,
            "applied_at": self.applied_at,
            "overridden_at": self.overridden_at,
            "applied_revision": self.applied_revision,
            "hold_reason": self.hold_reason,
            "rejection_comments": self.rejection_comments,
            "notify_submitter": self.notify_submitter,
            "contract_version": self.contract_version,
        }


@dataclass(frozen=True)
class StatusReview:
    """One reviewer's action on one update, which is what the Reviewers card reads back."""

    scope: BackendScope
    update_id: str
    reviewer_id: str
    action: str
    acted_at: str
    detail: Mapping[str, Any] = field(default_factory=dict)

    @property
    def tenant_id(self) -> str:
        return self.scope.tenant_id

    @property
    def project_id(self) -> str:
        return self.scope.project_id

    def validate(self) -> None:
        self.scope.validate()
        for name in ("update_id", "reviewer_id", "action"):
            _text(name.upper(), getattr(self, name))
        _stamp("ACTED_AT", self.acted_at)
        if not self.acted_at:
            raise StatusUpdateError("INVALID_ACTED_AT")

    def as_row(self) -> dict[str, Any]:
        return {
            "update_id": self.update_id,
            "reviewer_id": self.reviewer_id,
            "action": self.action,
            "acted_at": self.acted_at,
            "detail": dict(self.detail),
        }


@dataclass(frozen=True)
class DiscussionEntry:
    """One post in the thread Ch.11 says is "saved with the status update"."""

    scope: BackendScope
    update_id: str
    entry_id: str
    author: str
    body: str
    posted_at: str

    @property
    def tenant_id(self) -> str:
        return self.scope.tenant_id

    @property
    def project_id(self) -> str:
        return self.scope.project_id

    def validate(self) -> None:
        self.scope.validate()
        for name in ("update_id", "entry_id", "author"):
            _text(name.upper(), getattr(self, name))
        if not isinstance(self.body, str) or not self.body.strip():
            raise StatusUpdateError("EMPTY_DISCUSSION_ENTRY")
        _stamp("POSTED_AT", self.posted_at)
        if not self.posted_at:
            raise StatusUpdateError("INVALID_POSTED_AT")

    def as_row(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "author": self.author,
            "body": self.body,
            "posted_at": self.posted_at,
        }


# --------------------------------------------------------------------------- pure views


def project_counts(updates: Sequence[StatusUpdate]) -> dict[str, int]:
    """The three numbers the Project List prints beside each project."""

    counts = {state: 0 for state in STATUS_UPDATE_FILTERS}
    for update in updates:
        if update.state in counts:
            counts[update.state] += 1
    return counts


def filter_updates(
    updates: Sequence[StatusUpdate],
    *,
    state: str | None = None,
    search: str = "",
    resource_id: str | None = None,
    project_id: str | None = None,
) -> list[StatusUpdate]:
    """The toolbar filters plus the two Search boxes, applied in one pass.

    Help prints one search over the project/resource list ("Type part or all of a project name
    or ID … or a resource name or ID") and one over the cards ("Type to filter the list of
    cards"), so the card search here matches activity id/name, submitted user and the changed
    field names, which are the columns a card actually prints.
    """

    needle = search.strip().lower()
    out: list[StatusUpdate] = []
    for update in updates:
        if state is not None and update.state != state:
            continue
        if resource_id and update.resource_id != resource_id:
            continue
        if project_id and update.project_id != project_id:
            continue
        if needle:
            haystack = " ".join(
                (
                    update.activity_id,
                    update.activity_name,
                    update.submitted_user,
                    update.wbs_id,
                    " ".join(change.label for change in update.changes),
                )
            ).lower()
            if needle not in haystack:
                continue
        out.append(update)
    return out


def group_updates(
    updates: Sequence[StatusUpdate], group_by: str
) -> list[tuple[str, list[StatusUpdate]]]:
    """Projects, Resources or Review — the Group By list's three answers."""

    if group_by not in STATUS_UPDATE_GROUPS:
        raise StatusUpdateError("INVALID_GROUP_BY", {"group_by": group_by})
    buckets: dict[str, list[StatusUpdate]] = {}
    for update in updates:
        if group_by == "project":
            key = update.project_id
        elif group_by == "resource":
            key = update.resource_id or update.submitted_user
        else:
            key = _review_key(update)
        buckets.setdefault(key, []).append(update)
    return sorted(buckets.items(), key=lambda item: item[0])


def _review_key(update: StatusUpdate) -> str:
    """Group By Review separates what still needs this reviewer from what merely waits."""

    if update.state == "pending":
        return "review_required"
    return update.state


def sort_updates(updates: Sequence[StatusUpdate], newest_first: bool = True) -> list[StatusUpdate]:
    ordered = sorted(updates, key=lambda item: (item.submitted_at, item.update_id))
    return list(reversed(ordered)) if newest_first else ordered


def sort_discussions(entries: Sequence[DiscussionEntry], order: str) -> list[DiscussionEntry]:
    if order not in DISCUSSION_SORTS:
        raise StatusUpdateError("INVALID_DISCUSSION_SORT", {"order": order})
    ordered = sorted(entries, key=lambda item: (item.posted_at, item.entry_id))
    return list(reversed(ordered)) if order == "newest" else ordered


# --------------------------------------------------------------------------- readiness


@dataclass(frozen=True)
class ReviewReadiness:
    """Whether this session may review at all, and the printed reason if it may not.

    Ch.11's Note names the three blocking situations; the fourth field is the platform's own
    session state, reported because the same Note's last clause ("if you are working in
    offline mode") is the one a desktop session can be in.
    """

    checked_out_by: str = ""
    opened_exclusively_by: str = ""
    offline: bool = False
    reason: str = ""

    def refusal(self) -> StatusUpdateError | None:
        if self.checked_out_by:
            return StatusUpdateError(
                "PROJECT_CHECKED_OUT", {"checked_out_by": self.checked_out_by}
            )
        if self.opened_exclusively_by:
            return StatusUpdateError(
                "PROJECT_OPENED_EXCLUSIVELY", {"opened_exclusively_by": self.opened_exclusively_by}
            )
        if self.offline:
            return StatusUpdateError("OFFLINE_MODE")
        return None


class ReadinessReader(Protocol):
    def review_readiness(self, scope: BackendScope) -> ReviewReadiness: ...


class OfflineReadiness:
    """The default reader: nothing in the preview runtime blocks a review."""

    def review_readiness(self, scope: BackendScope) -> ReviewReadiness:  # noqa: ARG002
        return ReviewReadiness()


@dataclass
class LeaseReviewReadiness:
    """Ch.11's Note, read from the platform's own project state.

    ``lease`` is a :class:`~construction_pm.project_checkout.ProjectCheckoutLease`, the object
    the composition root already hands the activity APIs. Two of the three printed conditions
    have to be stated as what this platform can observe:

    * "projects that are checked out" — the lease holder, reported unconditionally. Help's
      clause names no exception for the reviewer who holds the lease, so none is made here.
    * "projects that are opened exclusively by another user" — the platform models the
      exclusive open and the checkout lease as one mechanism
      (``postgres_project_lifecycle.py:630`` calls the same row "the exclusive checkout
      lease"), so ``DEC-006``'s disclosure applies here too: where no separate exclusive-open
      reader is wired, the lease holder answers both printed conditions and this field stays
      empty rather than duplicating the first refusal.
    * "if you are working in offline mode" — offline is the desktop client's state, not a
      server-side fact this codebase stores (see :mod:`construction_pm.identity_session`,
      where "offline" appears only as a comment). ``offline`` is therefore a callable the
      composition root supplies if it has such a signal; without one the server says nothing
      about a mode it cannot observe.
    """

    lease: Any | None = None
    exclusive: Any | None = None
    offline: Callable[[], bool] | None = None

    def review_readiness(self, scope: BackendScope) -> ReviewReadiness:
        holder = ""
        if self.lease is not None:
            try:
                holder = str(self.lease.checked_out_by(scope) or "").strip()
            except Exception:  # noqa: BLE001 - an unreadable lease is not a refusal to invent
                holder = ""
        exclusive_by = ""
        if self.exclusive is not None:
            try:
                exclusive_by = str(self.exclusive.checked_out_by(scope) or "").strip()
            except Exception:  # noqa: BLE001
                exclusive_by = ""
        return ReviewReadiness(
            checked_out_by=holder,
            opened_exclusively_by=exclusive_by,
            offline=bool(self.offline() if self.offline is not None else False),
        )


# --------------------------------------------------------------------------- service ports


class StatusUpdateRegister(Protocol):
    """Storage the service needs; implemented three times in the persistence module."""

    def updates(self, tenant_id: str, project_id: str) -> list[StatusUpdate]: ...

    def get_update(self, tenant_id: str, project_id: str, update_id: str) -> StatusUpdate | None: ...

    def save_update(self, update: StatusUpdate) -> StatusUpdate: ...

    def reviews(self, tenant_id: str, project_id: str, update_id: str) -> list[StatusReview]: ...

    def save_review(self, review: StatusReview) -> StatusReview: ...

    def discussions(self, tenant_id: str, project_id: str, update_id: str) -> list[DiscussionEntry]: ...

    def save_discussion(self, entry: DiscussionEntry) -> DiscussionEntry: ...


class ProgressWriter(Protocol):
    """The write Approve performs: progress saved, history appended, one transaction."""

    def update(
        self, activity: ActivityMaster, *, expected_revision: int, auth_context: AuthorizationContext
    ) -> Mapping[str, Any]: ...


class ActivityReader(Protocol):
    def get(self, scope: BackendScope, activity_id: str) -> ActivityMaster | None: ...

    def list(self, scope: BackendScope) -> Sequence[ActivityMaster]: ...


class ReviewGate(Protocol):
    """Privilege answer for the review writes; the HTTP layer supplies the real one."""

    def allow(self, action: str, auth_context: AuthorizationContext) -> str | None: ...


class AllowAllReviewGate:
    def allow(self, action: str, auth_context: AuthorizationContext) -> str | None:  # noqa: ARG002
        return None


class ActivityCodeReader(Protocol):
    """The "Activity codes and their values" half of the More… dialog (printed "Page 170 of 187").

    Codes do not live on :class:`~construction_pm.activity_master_repository.ActivityMaster`;
    they are assignments in :mod:`construction_pm.p6_code_api`, so the window reads them through
    an adapter the composition root builds over ``P6CodeAssignmentAPI`` and ``P6CodeAPI``.
    """

    def activity_codes(
        self, scope: BackendScope, activity_id: str, *, auth_context: AuthorizationContext | None
    ) -> Sequence[Mapping[str, Any]]: ...


class ActivityUdfReader(Protocol):
    """The "UDFs and their values" half of the same dialog, over ``P6UserDefinedFieldValueAPI``."""

    def activity_udf_values(
        self, scope: BackendScope, activity_id: str, *, auth_context: AuthorizationContext | None
    ) -> Sequence[Mapping[str, Any]]: ...


# --------------------------------------------------------------------------- the service


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


@dataclass
class StatusUpdateService:
    """Submits, lists and processes status updates for one project scope.

    Reads answer the dialog's own controls; the five writes enforce Ch.11's Note, the printed
    button rules, the any/all approval rule and the privilege this unit gates on.
    """

    register: StatusUpdateRegister
    activities: ActivityReader
    progress: ProgressWriter | None = None
    gate: ReviewGate = field(default_factory=AllowAllReviewGate)
    readiness: ReadinessReader = field(default_factory=OfflineReadiness)
    # Ch.14's More… columns; both are None in a runtime that has no code or UDF register wired.
    codes: ActivityCodeReader | None = None
    udf: ActivityUdfReader | None = None
    clock: Callable[[], datetime] = _utcnow
    # Help's Project column and the More… dialog print the project's name, and the Project List does
    # too. One callable answers all three, so a card cannot read "Tower Phase 1" in the toolbar and
    # "P1" in its own details; a runtime with no name source falls back to the id it does have.
    project_name: Callable[[BackendScope], str] = lambda scope: scope.project_id  # noqa: E731
    # ``identity`` answers "who is this session to the discussion filter, and which profiles
    # does it hold" — the two questions Ch.11's overview and discussion steps ask.
    profiles: Callable[[AuthorizationContext], Sequence[str]] = lambda ctx: ()  # noqa: E731

    # -- reading -----------------------------------------------------------

    def window(self, scope: BackendScope) -> dict[str, Any]:
        """The dialog's own vocabulary, so the client renders Help's controls rather than a
        hand-copied list, and reports whether review is currently possible at all."""

        blocked = self.readiness.review_readiness(scope).refusal()
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "privilege": STATUS_UPDATE_PRIVILEGE,
            "states": list(STATUS_UPDATE_STATES),
            "filters": list(STATUS_UPDATE_FILTERS),
            "groups": list(STATUS_UPDATE_GROUPS),
            "actions": list(STATUS_UPDATE_ACTIONS),
            "approval_rules": list(APPROVAL_RULES),
            "discussion_filters": list(DISCUSSION_FILTERS),
            "discussion_sorts": list(DISCUSSION_SORTS),
            "fields": [
                {"field": name, "label": progress_field_label(name)}
                for name in PROGRESS_TRACKED_FIELDS
            ],
            "review_possible": blocked is None,
            "refusal": None if blocked is None else blocked.as_dict(),
            "button_rules": {
                "hold": "available in Pending view",
                "remove_hold": "available in Held view",
            },
        }

    def list_updates(
        self,
        scope: BackendScope,
        *,
        state: str | None = None,
        group_by: str = "project",
        search: str = "",
        resource_id: str | None = None,
        newest_first: bool = True,
    ) -> dict[str, Any]:
        """The card list, grouped and counted exactly the way the dialog presents it."""

        if state is not None and state not in STATUS_UPDATE_FILTERS:
            raise StatusUpdateError("INVALID_STATE", {"state": state})
        stored = self._scoped(scope)
        all_pending = filter_updates(stored)
        picked = filter_updates(
            all_pending, state=state, search=search, resource_id=resource_id
        )
        groups = [
            {
                "key": key,
                "label": self._group_label(key, group_by),
                "count": len(items),
                "cards": [self.card(update) for update in sort_updates(items, newest_first)],
            }
            for key, items in group_updates(picked, group_by)
        ]
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "state": state,
            "group_by": group_by,
            "counts": project_counts(all_pending),
            "total": len(picked),
            "groups": groups,
        }

    def project_list(
        self, scope: BackendScope, *, search: str = "", project_name: str = ""
    ) -> list[dict[str, Any]]:
        """The Project List: one row per project with the three counts Ch.14 prints beside it.

        The preview namespace is project-scoped, so this answers one row; a caller that knows the
        project's display name passes it, and the row falls back to the id Help also prints.
        """

        stored = self._scoped(scope)
        counts = project_counts(stored)
        name = project_name.strip() or self._project_name(scope)
        row = {
            "project_id": scope.project_id,
            "project_name": name,
            "searchable": f"{name} {scope.project_id}".lower(),
            **counts,
            "total": sum(counts.values()),
        }
        needle = search.strip().lower()
        if needle and needle not in row["searchable"]:
            return []
        return [row]

    def card(self, update: StatusUpdate) -> dict[str, Any]:
        """One Status Card: Help's columns, with the live activity read back from the master."""

        current = self.activities.get(update.scope, update.activity_id)
        # A card is outdated when the activity moved away from the value the card was written
        # against. Which value that is depends on whether the card has already been applied: before
        # Approve the card states an Old column the reviewer is being asked to overwrite, so drift is
        # "the activity is no longer what the card said it was"; after Approve the card's own
        # proposed values ARE the activity, and holding the card to its Old column would print every
        # applied card as stale forever -- the one answer Ch.11's Applied view must never give.
        applied = bool(update.applied_at)
        drift = [
            change.field
            for change in update.changes
            if current is not None
            and not _value_matches(current, change.field, change.new if applied else change.old)
        ]
        reviews = self.register.reviews(update.tenant_id, update.project_id, update.update_id)
        approved_by = sorted(
            review.reviewer_id for review in reviews if review.action == "approve"
        )
        return {
            **update.as_row(),
            "activity_exists": current is not None,
            "activity_status": None if current is None else current.status.value,
            "wbs_id": update.wbs_id or (current.wbs_id if current else "") or "",
            "outdated": bool(drift),
            "drifted_fields": drift,
            "approved_by": approved_by,
            "pending_reviewers": [
                reviewer
                for reviewer in update.reviewers_required
                if reviewer not in approved_by
            ],
        }

    def reviewers(self, scope: BackendScope, update_id: str) -> dict[str, Any]:
        """The Reviewers card: the rule, the assigned list, who must act, who already did."""

        update = self._require(scope, update_id)
        row = self.card(update)
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "update_id": update.update_id,
            "approval_rule": update.approval_rule,
            "rule_label": (
                "Any one assigned reviewer can approve"
                if update.approval_rule == "any"
                else "All assigned reviewers must approve before it is accepted"
            ),
            "assigned_reviewer_ids": list(update.assigned_reviewers),
            "required_reviewer_ids": list(update.reviewers_required),
            "approved_by": row["approved_by"],
            "pending_reviewer_ids": row["pending_reviewers"],
            "reviews": [review.as_row() for review in
                        self.register.reviews(update.tenant_id, update.project_id, update.update_id)],
        }

    def details(
        self, scope: BackendScope, update_id: str, *, auth_context: AuthorizationContext | None = None
    ) -> dict[str, Any]:
        """More…: the three dates, the activity codes and the UDFs for the update."""

        update = self._require(scope, update_id)
        current = self.activities.get(update.scope, update.activity_id)
        # Ch.14's More… names "Activity codes and their values, and UDFs and their values"
        # (printed "Page 170 of 187"). Both registers are real in this platform but neither lives
        # on the activity master, so the composition root wires readers over
        # ``P6CodeAssignmentAPI``/``P6CodeAPI`` and ``P6UserDefinedFieldValueAPI``; where it does
        # not, the answer says which source it fell back to instead of pretending to be empty.
        code_rows, codes_from = self._reader_rows(
            self.codes, "activity_codes", update.scope, update.activity_id, auth_context,
            "code-assignments", lambda: _code_rows(current), "activity-master",
        )
        udf_rows, udfs_from = self._reader_rows(
            self.udf, "activity_udf_values", update.scope, update.activity_id, auth_context,
            "udf-values", lambda: _udf_rows(current), "activity-master",
        )
        drift = self.card(update)["drifted_fields"]
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "update_id": update.update_id,
            "submitted_date": update.submitted_at,
            "held_date": update.held_at,
            "rejected_date": update.rejected_at,
            "applied_date": update.applied_at,
            "overridden_date": update.overridden_at,
            "held_date_available": bool(update.held_at),
            "rejected_date_available": bool(update.rejected_at),
            "activity_id": update.activity_id,
            "activity_name": update.activity_name,
            "project": self._project_name(update.scope),
            "wbs": update.wbs_id or (current.wbs_id if current and current.wbs_id else "") or "",
            "submitted_user": update.submitted_user,
            "activity_codes": code_rows,
            "codes_from": codes_from,
            "udf_values": udf_rows,
            "udfs_from": udfs_from,
            # Help marks the stale card; naming the fields that moved is what lets the dialog say
            # so instead of leaving the reviewer to guess which number the activity left behind.
            "outdated": bool(drift),
            "drifted_fields": drift,
        }

    def _reader_rows(
        self,
        reader: Any,
        method: str,
        scope: BackendScope,
        activity_id: str,
        auth_context: AuthorizationContext | None,
        wired_label: str,
        fallback: Callable[[], list[dict[str, Any]]],
        fallback_label: str,
    ) -> tuple[list[dict[str, Any]], str]:
        """One dialog column from the register that owns it, or from the master, and which it was."""

        if reader is None:
            return fallback(), fallback_label
        try:
            rows = list(
                getattr(reader, method)(scope, activity_id, auth_context=auth_context)
            )
        except Exception:  # noqa: BLE001 - a register this session cannot read is not a failed read
            return [], wired_label + ":unavailable"
        return [dict(row) for row in rows if isinstance(row, Mapping)], wired_label

    def discussions(
        self,
        scope: BackendScope,
        update_id: str,
        *,
        viewer: str = "",
        show: str = "all",
        order: str = "oldest",
    ) -> dict[str, Any]:
        """The Discussion dialog box's list, with its two option rows honoured."""

        if show not in DISCUSSION_FILTERS:
            raise StatusUpdateError("INVALID_DISCUSSION_FILTER", {"show": show})
        update = self._require(scope, update_id)
        entries = self.register.discussions(update.tenant_id, update.project_id, update.update_id)
        if show == "sent":
            entries = [entry for entry in entries if entry.author == viewer]
        elif show == "received":
            entries = [entry for entry in entries if entry.author != viewer]
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "update_id": update.update_id,
            "show": show,
            "order": order,
            "viewer": viewer,
            "entries": [entry.as_row() for entry in sort_discussions(entries, order)],
        }

    # -- submitting --------------------------------------------------------

    def _next_update_id(self, scope: BackendScope, activity_id: str) -> str:
        """Name an unaddressed submission "TDSU-<activity>", numbered only on a repeat.

        A status update has no printed natural key, and the client needs a stable id to re-open a
        card it just submitted, so the id is derived from the activity rather than from a counter
        that changes with every unrelated submission in the project.
        """

        taken = {update.update_id for update in self._scoped(scope)}
        base = f"TDSU-{activity_id}"
        if base not in taken:
            return base
        suffix = 2
        while f"{base}-{suffix}" in taken:
            suffix += 1
        return f"{base}-{suffix}"

    def submit(
        self,
        scope: BackendScope,
        *,
        activity_id: str,
        expected_revision: int,
        changes: Sequence[Mapping[str, Any]] | None = None,
        proposed: Mapping[str, Any] | None = None,
        update_id: str = "",
        reviewer_ids: Sequence[str] = (),
        required_reviewer_ids: Sequence[str] = (),
        approval_rule: str = "any",
        submitted_user: str = "",
    ) -> dict[str, Any]:
        """Record the update a team member submits, without touching the activity.

        Ch.11 prints this half of the story only as a precondition ("project managers can
        require that updates made to activities must be approved before they are applied"),
        because the submission itself belongs to P6 Team Member Web. CUBI's preview has no
        Team Member module, so this call is the submission surface: it takes the same
        expected-revision check a progress write would take, computes the change set from the
        activity's stored values through ``diff_progress_fields`` when the caller sends the
        proposed record, and leaves the activity untouched until a reviewer approves.
        """

        activity = self.activities.get(scope, _text("ACTIVITY_ID", activity_id))
        if activity is None:
            raise StatusUpdateError("ACTIVITY_NOT_FOUND", {"activity_id": activity_id})
        if activity.record_revision != int(expected_revision):
            raise StatusUpdateError(
                "ACTIVITY_REVISION_STALE",
                {"activity_id": activity.activity_id, "stored_revision": activity.record_revision},
            )
        if changes is not None:
            # An explicit change set: the Old column is still read from the stored record, so a
            # caller cannot claim a before-value the activity never had.
            change_rows = [dict(row) for row in changes]
            for row in change_rows:
                if isinstance(row, dict) and "old" not in row:
                    name = str(row.get("field") or "")
                    if name in PROGRESS_TRACKED_FIELDS:
                        row["old"] = progress_field_value(activity, name)
        elif proposed is not None:
            change_rows = _rows_from_proposal(activity, proposed)
        else:
            raise StatusUpdateError("NO_CHANGES_SUBMITTED")
        parsed = changes_from_payload(change_rows)
        rule = (approval_rule or "any").strip().lower()
        if rule not in APPROVAL_RULES:
            raise StatusUpdateError("INVALID_APPROVAL_RULE", {"rule": approval_rule})
        assigned = _clean_ids(reviewer_ids)
        required = _clean_ids(required_reviewer_ids) or assigned
        if not assigned and not required:
            raise StatusUpdateError("NO_REVIEWERS_ASSIGNED")
        ident = (update_id or "").strip() or self._next_update_id(scope, activity.activity_id)
        stamp = self.clock().isoformat()
        update = StatusUpdate(
            scope=scope,
            update_id=ident,
            activity_id=activity.activity_id,
            activity_name=activity.name,
            wbs_id=activity.wbs_id or "",
            resource_id=activity.primary_resource_id or "",
            submitted_user=submitted_user or activity.primary_resource_id or "",
            submitted_at=stamp,
            state="pending",
            changes=parsed,
            reviewer_ids=assigned,
            required_reviewer_ids=required,
            approval_rule=rule,
        )
        update.validate()
        saved = self.register.save_update(update)
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "result": "submitted",
            "update": saved.as_row(),
        }

    # -- the five actions --------------------------------------------------

    def approve(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
    ) -> dict[str, Any]:
        """Approve: "Applies the data from the selected status updates to the associated
        activities." The write goes through the progress API so the history event and the
        revision check are the platform's own."""

        return self._batch(scope, update_ids, "approve", auth_context=auth_context, reviewer=reviewer)

    def reject(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
        comments: str = "",
        reasons: Mapping[str, str] | None = None,
        notify: bool = False,
    ) -> dict[str, Any]:
        """Reject, with the Reject dialog box's per-field reasons, comments and notify box."""

        return self._batch(
            scope,
            update_ids,
            "reject",
            auth_context=auth_context,
            reviewer=reviewer,
            comments=comments,
            reasons=dict(reasons or {}),
            notify=notify,
        )

    def hold(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
        reason: str = "",
    ) -> dict[str, Any]:
        return self._batch(
            scope, update_ids, "hold", auth_context=auth_context, reviewer=reviewer, reason=reason
        )

    def remove_hold(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
    ) -> dict[str, Any]:
        return self._batch(
            scope, update_ids, "remove_hold", auth_context=auth_context, reviewer=reviewer
        )

    def override(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
        values: Mapping[str, Mapping[str, Any]] | None = None,
        notify: bool = False,
    ) -> dict[str, Any]:
        """Override: retype the New column, keep the update awaiting approval."""

        return self._batch(
            scope,
            update_ids,
            "override",
            auth_context=auth_context,
            reviewer=reviewer,
            values=values or {},
            notify=notify,
        )

    def post_discussion(
        self,
        scope: BackendScope,
        update_id: str,
        *,
        author: str = "",
        body: str,
        entry_id: str = "",
    ) -> dict[str, Any]:
        """Discussion dialog box: "Type your comments … then click Post"."""

        update = self._require(scope, update_id)
        author = author.strip()
        if not author:
            raise StatusUpdateError("AUTHENTICATION_REQUIRED")
        entry = DiscussionEntry(
            scope=update.scope,
            update_id=update.update_id,
            entry_id=(entry_id or "").strip() or f"D-{len(self.register.discussions(update.tenant_id, update.project_id, update.update_id)) + 1}",
            author=author,
            body=body,
            posted_at=self.clock().isoformat(),
        )
        entry.validate()
        saved = self.register.save_discussion(entry)
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "result": "posted",
            "entry": saved.as_row(),
        }

    def send_email(
        self,
        scope: BackendScope,
        update_id: str,
        *,
        sender: str = "",
        note: str = "",
        recipients: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Send Email on the card.

        The button is printed; what the platform does with it is not. This records the request
        against the update — reviewer, recipient list, note, time — and says so in the receipt.
        No transport is claimed, because no transport exists in this codebase.
        """

        update = self._require(scope, update_id)
        reviewer = sender.strip()
        review = StatusReview(
            scope=update.scope,
            update_id=update.update_id,
            reviewer_id=reviewer or update.submitted_user,
            action="email",
            acted_at=self.clock().isoformat(),
            detail={
                "recipients": list(recipients) or [update.submitted_user],
                "note": note,
                "delivered": False,
            },
        )
        review.validate()
        self.register.save_review(review)
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "result": "recorded",
            "delivered": False,
            "recipients": list(review.detail["recipients"]),
            "update_id": update.update_id,
        }

    # -- internals ---------------------------------------------------------

    def _batch(
        self,
        scope: BackendScope,
        update_ids: Sequence[str],
        action: str,
        *,
        auth_context: AuthorizationContext | None = None,
        reviewer: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        if action not in STATUS_UPDATE_ACTIONS:
            raise StatusUpdateError("UNKNOWN_ACTION", {"action": action})
        blocked = self.readiness.review_readiness(scope).refusal()
        if blocked is not None:
            raise blocked
        denial = self.gate.allow(action, auth_context) if auth_context is not None else None
        if denial:
            raise StatusUpdateError(denial, {"action": action, "privilege": STATUS_UPDATE_PRIVILEGE})
        requested = _clean_ids(update_ids)
        if not requested:
            raise StatusUpdateError("NO_CARDS_SELECTED")
        actor = reviewer.strip() or _actor(auth_context)
        if not actor:
            raise StatusUpdateError("AUTHENTICATION_REQUIRED")
        receipts: list[dict[str, Any]] = []
        refused = 0
        for ident in requested:
            try:
                receipts.append(
                    self._apply_one(
                        scope, ident, actor, action, auth_context=auth_context, **kwargs
                    )
                )
            except StatusUpdateError as exc:
                # Ch.11's procedure selects "one or more status update cards", so one card's
                # refusal cannot be the batch's answer: the cards before it were already
                # processed and the cards after it still have to be. A refusal that belongs to
                # the card — its state, its reviewer list, its activity's revision — becomes
                # that receipt's own error, and the counts say how many of each there are.
                refused += 1
                receipts.append(
                    {
                        "update_id": ident,
                        "result": "refused",
                        "action": action,
                        "error": exc.code,
                        "detail": dict(exc.detail),
                    }
                )
        return {
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
            "result": action,
            "action": action,
            "selected": len(requested),
            "applied": len(receipts) - refused,
            "refused": refused,
            "receipts": receipts,
        }

    def _apply_one(
        self,
        scope: BackendScope,
        update_id: str,
        reviewer: str,
        action: str,
        *,
        auth_context: AuthorizationContext | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        update = self._require(scope, update_id)
        if action not in _allowed_actions_for(update.state):
            raise StatusUpdateError(
                "STATE_NOT_ALLOWED",
                {"action": action, "state": update.state, "update_id": update_id},
            )
        if action in ("approve", "reject") and not self._may_act_as(update, reviewer, auth_context):
            raise StatusUpdateError("NOT_A_ASSIGNED_REVIEWER", {"update_id": update_id, "reviewer_id": reviewer})
        stamp = self.clock().isoformat()
        if action == "hold":
            update = replace(update, state="held", held_at=stamp, hold_reason=str(kwargs.get("reason") or ""))
            self._store(update)
            self._review(update, reviewer, action, stamp)
            return update.as_row()
        if action == "remove_hold":
            update = replace(update, state="pending", held_at="")
            self._store(update)
            self._review(update, reviewer, action, stamp)
            return update.as_row()
        if action == "override":
            values = kwargs.get("values") or {}
            per_update = values.get(update.update_id, values) if isinstance(values, Mapping) else {}
            update = replace(
                update,
                changes=_with_overrides(update.changes, per_update),
                overridden_at=stamp,
                notify_submitter=bool(kwargs.get("notify")),
            )
            self._store(update)
            self._review(
                update,
                reviewer,
                action,
                stamp,
                detail={"values": {change.field: change.proposed for change in update.changes if change.overridden}, "notify": bool(kwargs.get("notify"))},
            )
            return update.as_row()
        if action == "reject":
            reasons = kwargs.get("reasons") or {}
            update = replace(
                update,
                state="rejected",
                rejected_at=stamp,
                held_at="",
                rejection_comments=str(kwargs.get("comments") or ""),
                notify_submitter=bool(kwargs.get("notify")),
                changes=_with_reasons(update.changes, reasons),
            )
            self._store(update)
            self._review(
                update,
                reviewer,
                action,
                stamp,
                detail={"comments": update.rejection_comments, "notify": update.notify_submitter},
            )
            return update.as_row()
        # approve
        reviews = self.register.reviews(update.tenant_id, update.project_id, update.update_id)
        already = {review.reviewer_id for review in reviews if review.action == "approve"}
        if reviewer in already:
            raise StatusUpdateError("ALREADY_APPROVED_BY_REVIEWER", {"update_id": update_id, "reviewer_id": reviewer})
        outstanding = [
            item for item in update.reviewers_required if item not in already | {reviewer}
        ]
        if update.approval_rule == "all" and outstanding:
            # Not applied yet, and not held: it waits for the rest of the required reviewers. This
            # reviewer's decision is durable now, because nothing is left to fail.
            self._review(update, reviewer, "approve", stamp)
            return {
                **update.as_row(),
                "awaiting_reviewer_ids": outstanding,
                "applied": False,
            }
        # The review row is written only once the activity write succeeded. Recording an approval
        # that never reached the activity would leave a card reading "approved by rev-1" over
        # unchanged data, and the retry after the failure cleared would be refused as a duplicate
        # approval -- a card that can never be approved.
        applied = self._apply_changes(update, auth_context, reviewer, stamp)
        self._review(update, reviewer, "approve", stamp)
        return applied

    def _apply_changes(
        self, update: StatusUpdate, auth_context: AuthorizationContext, reviewer: str, stamp: str
    ) -> dict[str, Any]:
        activity = self.activities.get(update.scope, update.activity_id)
        if activity is None:
            raise StatusUpdateError("ACTIVITY_NOT_FOUND", {"activity_id": update.activity_id})
        proposed = _proposed_activity(activity, update.changes)
        if auth_context is None:
            raise StatusUpdateError("AUTHENTICATION_REQUIRED", {"update_id": update.update_id})
        if self.progress is None:
            raise StatusUpdateError("PROGRESS_WRITE_UNAVAILABLE", {"update_id": update.update_id})
        try:
            result = self.progress.update(
                proposed, expected_revision=activity.record_revision, auth_context=auth_context
            )
        except ActivityPersistenceError as exc:
            # The activity moved under the card (or the store refused the row for its own
            # reason). That is this card's refusal, not the batch's, and it is not the reviewer's
            # mistake: they can re-read the card and decide again against the new Old column.
            raise StatusUpdateError(
                "ACTIVITY_WRITE_REFUSED",
                {"update_id": update.update_id, "cause": str(exc)},
            ) from exc
        except AuthorizationError as exc:
            # The write boundary re-asks the permission this window already answered. When it
            # says no, the card is refused with a 403 rather than raising out of the request.
            raise StatusUpdateError(
                "PROGRESS_WRITE_FORBIDDEN",
                {"update_id": update.update_id, "reason": str(exc)},
            ) from exc
        revision = int(result.get("record_revision", activity.record_revision) or activity.record_revision)
        stored = replace(
            update,
            state="approved",
            applied_at=stamp,
            held_at="",
            applied_revision=revision,
        )
        self._store(stored)
        return {
            **stored.as_row(),
            "applied": True,
            "write": dict(result),
            "awaiting_reviewer_ids": [],
        }

    def _may_act_as(
        self, update: StatusUpdate, reviewer: str, auth_context: AuthorizationContext | None
    ) -> bool:
        if reviewer in update.assigned_reviewers:
            return True
        # "Users assigned the Project Superuser or Admin Superuser profiles can also process
        # status updates." A superuser acts without being on the card's list.
        profiles = {str(item).strip().lower() for item in self._safe_profiles(auth_context)}
        return bool(profiles & {name.lower() for name in SUPERUSER_PROFILES})

    def _safe_profiles(self, auth_context: AuthorizationContext | None) -> Sequence[str]:
        if auth_context is None:
            return []
        try:
            return list(self.profiles(auth_context) or ())
        except Exception:  # noqa: BLE001 - an unreadable profile set is not a review blocker
            return ()

    def _store(self, update: StatusUpdate) -> StatusUpdate:
        update.validate()
        return self.register.save_update(update)

    def _review(
        self,
        update: StatusUpdate,
        reviewer: str,
        action: str,
        stamp: str,
        detail: Mapping[str, Any] | None = None,
    ) -> None:
        self.register.save_review(
            StatusReview(
                scope=update.scope,
                update_id=update.update_id,
                reviewer_id=reviewer,
                action=action,
                acted_at=stamp,
                detail=dict(detail or {}),
            )
        )

    def _scoped(self, scope: BackendScope) -> list[StatusUpdate]:
        # A durable row carries tenant and project identity but no project revision: the update
        # belongs to the project, not to whichever revision was current when it was submitted.
        # The activity-master reads a card performs (its live values, its drift, the approve
        # write) are guarded by the *session's* revision, so the row is re-pinned to the caller's
        # scope here. Without this every stored card would be read back under revision 0 and the
        # master repository would answer REVISION_CONFLICT on the deployed registers.
        return [replace(update, scope=scope) for update in self._raw_updates(scope)]

    def _raw_updates(self, scope: BackendScope) -> list[StatusUpdate]:
        return self.register.updates(scope.tenant_id, scope.project_id)

    def _require(self, scope: BackendScope, update_id: str) -> StatusUpdate:
        ident = _text("UPDATE_ID", update_id)
        found = self.register.get_update(scope.tenant_id, scope.project_id, ident)
        if found is None:
            raise StatusUpdateError("UNKNOWN_UPDATE", {"update_id": ident})
        return replace(found, scope=scope)

    def _group_label(self, key: str, group_by: str) -> str:
        if group_by == "resource":
            return key
        if group_by == "review":
            return key.replace("_", " ").title()
        return key

    def _project_name(self, scope: BackendScope) -> str:
        return str(self.project_name(scope) or scope.project_id)


def _rows_from_proposal(activity: ActivityMaster, proposed: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Turn a {field: value} proposal into the Old/New rows the card prints.

    This is the surface CUBI gives the submission side: the team member types new progress
    values, and the change set the reviewer sees is the difference between those values and the
    activity as stored, field by field, in Help's own column spellings.
    """

    if not isinstance(proposed, Mapping):
        raise StatusUpdateError("INVALID_PROPOSED_VALUES")
    for name in proposed:
        if str(name) not in PROGRESS_TRACKED_FIELDS:
            raise StatusUpdateError("UNKNOWN_PROGRESS_FIELD", {"field": str(name)})
    # Rows come out in the platform's tracked-field order, the same order
    # diff_progress_fields uses, so a card prints identically however the client ordered its
    # proposal and two submissions of the same values cannot differ only by ordering.
    return [
        {
            "field": field_name,
            "old": progress_field_value(activity, field_name),
            "new": _none_text(proposed[field_name]),
        }
        for field_name in PROGRESS_TRACKED_FIELDS
        if field_name in proposed
    ]


def _allowed_actions_for(state: str) -> tuple[str, ...]:
    return tuple(action for action, states in _ALLOWED_STATES.items() if state in states)


def _clean_ids(values: Iterable[Any]) -> list[str]:
    out: list[str] = []
    for value in values or ():
        text = str(value or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def _actor(auth_context: AuthorizationContext) -> str:
    for name in ("user_id", "actor_id", "username", "subject", "principal"):
        value = getattr(auth_context, name, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _with_overrides(
    changes: tuple[StatusFieldChange, ...], values: Mapping[str, Any]
) -> tuple[StatusFieldChange, ...]:
    if not isinstance(values, Mapping):
        raise StatusUpdateError("INVALID_OVERRIDE_VALUES")
    known = {change.field for change in changes}
    unknown = [name for name in values if str(name) not in known]
    if unknown:
        raise StatusUpdateError("OVERRIDE_FIELD_NOT_IN_UPDATE", {"fields": sorted(map(str, unknown))})
    out: list[StatusFieldChange] = []
    for change in changes:
        if change.field in values:
            change = replace(change, override=_none_text(values[change.field]))
            if change.override is None and change.new is None:
                raise StatusUpdateError("EMPTY_PROGRESS_CHANGE", {"field": change.field})
        out.append(change)
    return tuple(out)


def _with_reasons(
    changes: tuple[StatusFieldChange, ...], reasons: Mapping[str, str]
) -> tuple[StatusFieldChange, ...]:
    out: list[StatusFieldChange] = []
    for change in changes:
        reason = str(reasons.get(change.field, "") or "").strip()
        out.append(replace(change, rejection_reason=reason) if reason else change)
    return tuple(out)


_DATE_FIELDS = frozenset(
    {"actual_start", "actual_finish", "remaining_start", "expected_finish", "suspend_date", "resume_date"}
)


def _proposed_activity(activity: ActivityMaster, changes: Sequence[StatusFieldChange]) -> ActivityMaster:
    """Apply a change set to a copy of the stored activity.

    The tracked fields are the ten :data:`PROGRESS_TRACKED_FIELDS`; a proposed value is parsed
    back into the type the master record stores, and an unparseable value is refused rather
    than silently dropped.
    """

    updates: dict[str, Any] = {}
    for change in changes:
        value = change.proposed
        if value is None:
            continue
        updates[change.field] = _coerce(change.field, value)
    if not updates:
        return activity
    return replace(activity, **updates)


def _value_matches(activity: ActivityMaster, field_name: str, value: str | None) -> bool:
    """Whether the stored record still holds the card's text for one tracked field.

    The card's columns are display text and the master record is typed, so the "55" a team
    member submits and the 55.0 the write path stored are the same number. Comparing them as
    strings reported drift on a card that had just been applied. The card's text therefore
    goes through the same parse the write uses (:func:`_coerce`) and is re-rendered through
    :func:`progress_field_value`, which is the exact spelling the Old column already carries.
    Text that will not parse cannot equal a stored value, so it counts as a difference.
    """

    stored = progress_field_value(activity, field_name)
    if value == stored:
        return True
    if value is None:
        return stored is None
    try:
        candidate = _coerce(field_name, value)
    except StatusUpdateError:
        return False
    return progress_field_value(replace(activity, **{field_name: candidate}), field_name) == stored


def _coerce(field_name: str, value: str) -> Any:
    if field_name in _DATE_FIELDS:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise StatusUpdateError("INVALID_FIELD_VALUE", {"field": field_name, "value": value}) from exc
    if field_name == "percent_complete":
        try:
            return float(value)
        except ValueError as exc:
            raise StatusUpdateError("INVALID_FIELD_VALUE", {"field": field_name, "value": value}) from exc
    if field_name == "remaining_duration":
        try:
            return int(float(value))
        except ValueError as exc:
            raise StatusUpdateError("INVALID_FIELD_VALUE", {"field": field_name, "value": value}) from exc
    if field_name == "status":
        from .activity_master_repository import ActivityStatus

        try:
            return ActivityStatus(value)
        except ValueError as exc:
            raise StatusUpdateError("INVALID_FIELD_VALUE", {"field": field_name, "value": value}) from exc
    if field_name == "status_code":
        from .activity_master_repository import ActivityStatusCode

        try:
            return ActivityStatusCode(value)
        except ValueError as exc:
            raise StatusUpdateError("INVALID_FIELD_VALUE", {"field": field_name, "value": value}) from exc
    return value


def _code_rows(activity: ActivityMaster | None) -> list[dict[str, Any]]:
    """Activity codes, read from the master record if the platform carries them."""

    if activity is None:
        return []
    raw = getattr(activity, "activity_codes", None) or getattr(activity, "codes", None)
    if isinstance(raw, Mapping):
        return [{"code_type": key, "value": str(value)} for key, value in sorted(raw.items())]
    if isinstance(raw, (list, tuple)):
        rows: list[dict[str, Any]] = []
        for item in raw:
            if isinstance(item, Mapping):
                rows.append({"code_type": str(item.get("code_type", "")), "value": str(item.get("value", ""))})
            else:
                rows.append({"code_type": str(item), "value": ""})
        return rows
    return []


def _udf_rows(activity: ActivityMaster | None) -> list[dict[str, Any]]:
    if activity is None:
        return []
    raw = getattr(activity, "udf_values", None)
    if not isinstance(raw, Mapping):
        return []
    return [{"field": key, "value": str(value)} for key, value in sorted(raw.items())]


#: The five buttons Ch.14's "Status Updates dialog box" prints, in both shell languages. Help's RTL
#: pages name the same controls, so a Persian window must not read English captions among Persian
#: ones; the ``id`` is what the client posts and never moves.
_ACTION_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "approve": "Approve",
        "reject": "Reject",
        "hold": "Hold",
        "remove_hold": "Remove Hold",
        "override": "Override",
    },
    "fa": {
        "approve": "تأیید",
        "reject": "رد",
        "hold": "نگه‌داشت",
        "remove_hold": "برداشتن نگه‌داشت",
        "override": "بازنویسی",
    },
}


def catalogue(locale: str = "en") -> dict[str, Any]:
    """The dialog's static text, so the client and the witness read one vocabulary."""

    fa = {
        "pending": "در انتظار",
        "held": "در نگه‌داشت",
        "rejected": "رد شده",
        "approved": "تأیید شده",
        "project": "پروژه",
        "resource": "منبع",
        "review": "بررسی",
    }

    def label(token: str) -> str:
        return fa.get(token, token.replace("_", " ").title()) if locale.startswith("fa") else (
            token.replace("_", " ").title() if token != "review" else "Review"
        )

    return {
        "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
        # The client asks in its own language and must be able to tell what it got back, because
        # Help's dialog is one of the surfaces the RTL/LTR work reads.
        "locale": locale,
        "title": "Status Updates" if not locale.startswith("fa") else "بروزرسانی‌های وضعیت",
        "states": [{"id": state, "label": label(state)} for state in STATUS_UPDATE_STATES],
        "filters": [{"id": state, "label": label(state)} for state in STATUS_UPDATE_FILTERS],
        "groups": [
            {"id": "project", "label": "Projects" if not locale.startswith("fa") else "پروژه‌ها"},
            {"id": "resource", "label": "Resources" if not locale.startswith("fa") else "منابع"},
            {"id": "review", "label": "Review" if not locale.startswith("fa") else "بررسی"},
        ],
        "actions": [
            {
                "id": action,
                "label": _ACTION_LABELS["fa" if locale.startswith("fa") else "en"][action],
            }
            for action in STATUS_UPDATE_ACTIONS
        ],
        "fields": [
            {"field": name, "label": progress_field_label(name)} for name in PROGRESS_TRACKED_FIELDS
        ],
    }


__all__ = [
    "APPROVAL_RULES",
    "DISCUSSION_FILTERS",
    "DISCUSSION_SORTS",
    "STATUS_UPDATE_ACTIONS",
    "STATUS_UPDATE_CONTRACT_VERSION",
    "STATUS_UPDATE_FILTERS",
    "STATUS_UPDATE_GROUPS",
    "STATUS_UPDATE_PRIVILEGE",
    "STATUS_UPDATE_STATES",
    "AllowAllReviewGate",
    "DiscussionEntry",
    "OfflineReadiness",
    "ReviewReadiness",
    "StatusFieldChange",
    "StatusReview",
    "StatusUpdate",
    "StatusUpdateError",
    "StatusUpdateService",
    "catalogue",
    "changes_from_payload",
    "filter_updates",
    "group_updates",
    "progress_field_label",
    "project_counts",
]
