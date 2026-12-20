"""Scenario Merge: applying the selected reflection changes to the source project.

Authority: Help G57535-02 (v26) — *Merging a Reflection with the Source project*
(printed p.21-22 of 61, corpus lines 15456-15572), the *Preview Changes to Project
dialog box* reference (printed p.112-114 of 187, corpus lines 33836-33902) and the
reflection FAQ (printed p.25 of 61, corpus lines 15666-15717). Where the Help is
silent the behaviour is provisional and is recorded in
``docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md`` (DEC-003..DEC-011), not
invented here.

What the documented dialog demands of this service:

* **Preview first** (p.21: "ready to either preview and/or merge selected changes").
  ``merge(..., dry_run=True)`` runs every gate, the comparison and the plan, and stops
  at the first write: it returns the dialog grid, the planned operations and the
  baseline the apply *would* name. Refusals are identical, because a preview that
  accepted an option the merge rejects would mislead (DEC-010).

* **Selection** (p.21-22, p.113). Check boxes exist "for activity rows" (p.21) and
  the default marks every changed activity (p.22 of 61, corpus 15508-15509 under the
  `Page 22 of 61` footer at 15554), while ``Select All``/``Clear All`` move the whole set. Selection is therefore a set of activity ids; a row that is not
  activity-banded (the Project band, a WBS element, a milestone) has nothing to mark
  and is reported under ``not_applied`` with the reason instead of being merged
  silently (DEC-005).
* **Refusals** (p.21 note, p.25 FAQ). The merge needs project-superuser access to
  *both* the reflection and the source, and it is disabled when the source is checked
  out — by anyone — or when either project is opened in Exclusive mode by another
  user. :mod:`construction_pm.project_checkout` models only the checkout lease, so the
  exclusive-open half cannot be observed here; that gap is disclosed rather than
  guessed around (DEC-006).
* **Atomicity.** A merge is one operation on many records, so every write runs inside
  one ``TransactionManager`` transaction and a failure rolls the source back and journals the
  attempt as ``failed`` — the Help's own failure answer is "a message that the merge process
  failed" plus a log (p.25, corpus 15694-15695), not a half-applied project (DEC-008).
* **Prior to merging** (p.22, corpus 15534-15536; p.113, corpus 33881). ``Create a copy of the
  source project as a baseline`` creates a baseline *in the source project* named after the
  project with ``- Bx`` appended, ``x`` incremented, through the real
  :class:`~construction_pm.p6_baseline_capture_api.P6BaselineCaptureAPI`. The ``.xer`` half is
  refused, not faked (DEC-004).
* **After merging** (pp.22-23, corpus 15540-15577; p.113-114, “Keep reflection (x): Mark this
  radio button to keep the reflection in the database after merging it with the source project.”).
  ``Keep reflection`` leaves the reflection as it is. ``Replace reflection`` refreshes the
  reflection in place from the source project's post-merge data — WBS, milestones, activities
  and relationships — while keeping the baselines the original reflection held, and reopens
  the source link (the decision is recorded as DEC-021 in the register). ``Delete reflection``
  removes the merged reflection project and every project-scoped row it owns through the
  project lifecycle boundary, in the same transaction (DEC-023). p.23 adds the
  advice the product has to give rather than keep in a payload: "We suggest opening and
  scheduling the source project after merging changes into it" (corpus 15576-15577,
  sheet footer `Page 23 of 61` at 15610), which is the first ``next_actions`` entry and
  reaches the operator through the register notice.
* **What a merge does not do** (p.113, p.22, p.23, p.25). Activities, WBS elements and the
  other listed elements are *not* deleted from the source when they are missing from
  the reflection — "you will have to manually delete them from the source project" —
  Risks are not merged, and a Duplicate Record is not resolved automatically. Those
  rows come back in ``manual_deletion_required`` / ``not_applied``.
* **Identity changes** (p.21 note: “Changes you make to the following fields in a reflection
  project will result in new entries being added to the source project when you merge a
  reflection into the source project”). A changed Activity ID yields a *new* record in the
  source rather than an update. That falls out of the difference contract for free:
  :mod:`scenario_diff` matches copied ids, so a renamed id is one Added row plus one
  Not in Reflection row, and the merge creates the id the reflection holds while the
  old source id stays — "two activities, A1000 and A1005, which are identical except
  for the Activity ID".

Writes of the merge go through the same application boundaries the product routes use
(:class:`~construction_pm.p6_activity_master_api.P6ActivityMasterAPI`,
:class:`~construction_pm.p6_relationship_api.P6RelationshipAPI`), each with the
record's own ``record_revision`` as the optimistic-lock guard, so coarse permissions,
checkout ownership and the relationship cycle check apply to a merge exactly as they
apply to a hand edit. The Replace-reflection refresh (DEC-021) rebuilds the reflection
inside the same transaction with the repository save/delete calls the Create Reflection
copy uses; no raw SQL is issued here.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field, fields, replace
from datetime import datetime
from typing import Any, Callable, Iterable, Mapping, Sequence

from .activity_master_repository import ActivityMaster, ActivityMasterRepository
from .application.authorization import (
    ACCOUNT_FREE_USER,
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .application.project_lifecycle import ProjectLifecycleService, ProjectSummary
from .backend_p0.models import BackendScope
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_baseline_capture_api import P6BaselineCaptureAPI
from .p6_relationship_api import P6RelationshipAPI
from .preview.storage import utc_now
from .project_checkout import ProjectCheckoutLease
from .relationship_master_repository import RelationshipMaster
from .scenario_api import ScenarioError, _hierarchical_order, session_of
from .scenario_diff import (
    DOMAIN_ACTIVITIES,
    DOMAIN_MILESTONES,
    DOMAIN_PROJECT,
    DOMAIN_RELATIONSHIPS,
    DOMAIN_WBS,
    GROUP_BY_ACTIVITY,
    STATUS_ADDED,
    STATUS_DUPLICATE_RECORD,
    STATUS_NOT_IN_REFLECTION,
    STATUS_UPDATED,
    ScenarioDifferenceService,
    _project_root,
)
from .scenario_repository import (
    RUN_DIFFERENCE,
    SCENARIO_MERGED,
    SCENARIO_OPEN,
    ScenarioMergeJournal,
    ScenarioRecord,
    ScenarioRepository,
    payload_digest,
)
from .scenario_xer_backup import build_xer_backup
from .wbs_master_repository import WBSParentKind, WBSMasterRepository


MERGE_SERVICE_VERSION = "scenario-merge.v1"

# The ids behind the post-merge instructions a merge answer carries. The interface
# localizes from these ids and never from the English sentence they pair with, because
# the sentence is what the journal stores and the operator may read another language
# (DEC-008's rule for codes, DEC-014's rule for one vocabulary per surface). Order and
# length are pinned against the sentences by tests/test_scenario_merge.py.
OPEN_AND_SCHEDULE_SOURCE_ACTION = "open_and_schedule_source"
DELETE_LISTED_RECORDS_ACTION = "delete_listed_records_manually"

# The ids behind the merge warnings, under the same rule as the instructions above: the
# sentence is what the journal stores, the id is what the dialog translates. A warning
# without an id is a warning the operator can only be handed in English (DEC-008, DEC-014).
RELATIONSHIP_REMOVAL_WARNING = "relationship_removal_needs_baseline"
MANUAL_DELETION_WARNING = "manual_deletion_required"
NO_PRIOR_BASELINE_WARNING = "no_prior_merge_baseline"
SCHEDULING_FIELDS_WARNING = "scheduling_fields_updated"

# The menu-state read (G57535-02 printed pp.24-25 of 61, corpus 15651-15687). Its own
# contract version keeps a register that understands one shape from a server that answers
# another.
MENU_STATE_CONTRACT_VERSION = "cubi-scenario-menu-state.v1"

# "Q. What happens if the merge fails? A. The system responds with a message that the
# merge process failed, creating the prmReflectionMerge.log file in the temporary
# directory, and notifying of log file's location" (G57535-02 printed p.25 of 61). The
# name is the Help's, verbatim, because an operator is told to look for that file.
MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"

# p.25's hide rules, from “Why don't I see the Merge Reflection into Source Project menu
# option when I right click on a reflection project?”. They are menu reasons, not HTTP
# refusals, so they never enter ``_STATUS_BY_CODE``.
MENU_MERGE_HIDDEN_NOT_REFLECTION = "MENU_MERGE_HIDDEN_NOT_REFLECTION"
MENU_MERGE_HIDDEN_SOURCE_WITHOUT_WHAT_IF = "MENU_MERGE_HIDDEN_SOURCE_WITHOUT_WHAT_IF"
MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE = "MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE"
MENU_CREATE_DENIED_ACCOUNT = "MENU_CREATE_DENIED_ACCOUNT"
MENU_CREATE_DENIED_PRIVILEGE = "MENU_CREATE_DENIED_PRIVILEGE"

# The "After merging" radio group (p.22, p.113-114).
AFTER_KEEP = "keep"
AFTER_DELETE = "delete"
AFTER_REPLACE = "replace"
AFTER_MERGING_VALUES = (AFTER_KEEP, AFTER_DELETE, AFTER_REPLACE)

SUPPORTED_MERGE_OPTIONS = (
    "baseline_copy",
    "baseline_name",
    "baseline_currency",
    "after_merging",
    "xer_backup",
)

# The capture boundary's own currency rule (``P6Baseline*`` models reject anything
# else), stated here so a bad option is refused as an option rather than as a
# baseline failure.
_CURRENCY_CODE = re.compile(r"[A-Z]{3}")

# A composition whose project repository has no delete path refuses Delete reflection
# up front instead of letting the merge reach the transaction and fail there (DEC-023).
PROJECT_DELETE_REASON = (
    "DEC-023: this composition's project repository has no delete_for_user, so the "
    "merged reflection cannot be removed from the register"
)

# The capture boundary's documented preconditions (``p6_baseline_capture``): each names a
# project state the caller can change, so the merge reports it as a refusal rather than
# pretending a write was attempted. Anything outside this set is an unexpected failure.
_CAPTURE_PRECONDITIONS = frozenset(
    {
        "BASELINE_CAPTURE_CURRENCY_REQUIRED",
        "BASELINE_CAPTURE_CURRENCY_AMBIGUOUS",
        "BASELINE_CAPTURE_CURRENCY_MISMATCH",
        "BASELINE_CAPTURE_STALE_REVISION",
        "BASELINE_CAPTURE_TARGET_EXISTS",
        "BASELINE_CAPTURE_SCHEDULE_EMPTY",
        "BASELINE_CAPTURE_SCHEDULE_SNAPSHOT_MISSING",
        "BASELINE_CAPTURE_NO_MEASURABLE_ACTIVITIES",
    }
)

# Dialog controls this release cannot honour. Each reason names the missing surface
# (and the register entry) instead of quietly doing nothing, which is what would make
# a user believe a rollback path exists when it does not.
UNSUPPORTED_MERGE_OPTIONS: dict[str, str] = {
    "delete_reflection": "the dialog's After merging radio carries this outcome as "
    "after_merging='delete'",
    "replace_reflection": "the dialog's After merging radio carries this outcome as "
    "after_merging='replace'",
}

# Help p.113 names the element kinds a merge never deletes from the source. They are
# reported for manual deletion instead. Relationships are deliberately absent from the
# Help's list, which is why their removal *is* applied (DEC-007).
NON_DELETABLE_DOMAINS = (DOMAIN_ACTIVITIES, DOMAIN_WBS, DOMAIN_MILESTONES, DOMAIN_PROJECT)

MANUAL_DELETION_REASON = (
    "merging will not necessarily remove items from the source project that were "
    "deleted from the reflection; Activities, Resource Assignments, WBS elements, "
    "Work Products and Documents, Project Expenses and Project Issues have to be "
    "deleted from the source by hand (G57535-02 p.113)"
)
BAND_WITHOUT_CHECKBOX_REASON = (
    "the Merge column marks activity rows only, so a project, WBS or milestone "
    "change is displayed but not merged (G57535-02 p.21, p.112)"
)
DUPLICATE_REASON = (
    "a Duplicate Record is not resolved automatically by a merge (G57535-02 p.25)"
)

# Fields a merge may copy. ``scope`` is the destination project's identity and
# ``record_revision``/the entity id are the optimistic lock and the identity; none of
# them is data the reflection "changed".
_ACTIVITY_FIELDS = frozenset(
    meta.name for meta in fields(ActivityMaster)
) - {"scope", "record_revision", "activity_id"}
_RELATIONSHIP_FIELDS = frozenset(
    meta.name for meta in fields(RelationshipMaster)
) - {"scope", "record_revision", "relationship_id"}

# Apply order: the records other rows reference first, then logic, then removals.
_OP_ORDER = {
    "activity.create": 0,
    "activity.update": 1,
    "relationship.update": 2,
    "relationship.create": 3,
    "relationship.delete": 4,
}


def _xer_backup_summary(backup: Mapping[str, Any] | None) -> dict[str, Any]:
    """The journal keeps the backup's identity, never its document body."""

    if not backup:
        return {}
    return {key: value for key, value in backup.items() if key != "content"}


@dataclass(frozen=True)
class MergeOperation:
    """One record write the merge will perform, already validated.

    ``payload`` is the full record to store (built from the destination row plus the
    merged fields), so the P6 boundary receives the same shape a hand edit sends.
    """

    kind: str
    domain: str
    entity_id: str
    activity_id: str
    fields: tuple[str, ...]
    payload: Any
    expected_revision: int | None
    # Every write targets the source project; a delete has no payload to carry it.
    scope: BackendScope

    def as_dict(self, *, before: int | None, after: int | None) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "domain": self.domain,
            "entity_id": self.entity_id,
            "activity_id": self.activity_id,
            "fields": list(self.fields),
            "record_revision_before": before,
            "record_revision_after": after,
        }


@dataclass
class MergePlan:
    """Everything one merge decision produced, applied or not."""

    mode: str = "default"
    marked: tuple[str, ...] = ()
    operations: list[MergeOperation] = field(default_factory=list)
    not_applied: list[dict[str, Any]] = field(default_factory=list)
    manual_deletions: list[dict[str, Any]] = field(default_factory=list)
    scheduling_fields: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "selection_mode": self.mode,
            "marked_activity_ids": list(self.marked),
            "operations": [item.kind for item in self.operations],
            "not_applied": list(self.not_applied),
            "manual_deletion_required": list(self.manual_deletions),
        }


class ScenarioMergeService:
    """Merge selected reflection changes into the source project, atomically.

    The service owns no data: the difference comes from
    :class:`~construction_pm.scenario_diff.ScenarioDifferenceService` (its contract is
    unchanged — merge is a consumer), the writes go through the P6 application
    boundaries, and the outcome lands in the append-only ``scenario_merge`` journal.
    """

    def __init__(
        self,
        *,
        lifecycle: ProjectLifecycleService,
        scenarios: ScenarioRepository,
        differences: ScenarioDifferenceService,
        activities: ActivityMasterRepository,
        relationships: Any,
        wbs: WBSMasterRepository,
        baselines: Any,
        transactions: Any,
        policy: AuthorizationPolicy,
        checkout_lease: ProjectCheckoutLease | None = None,
        baseline_capture: P6BaselineCaptureAPI | None = None,
        activity_api: P6ActivityMasterAPI | None = None,
        relationship_api: P6RelationshipAPI | None = None,
        clock: Callable[[], datetime] = utc_now,
        audit: Any | None = None,
        merge_log_dir: str = "",
    ) -> None:
        self._lifecycle = lifecycle
        self._scenarios = scenarios
        self._differences = differences
        self._activities = activities
        self._relationships = relationships
        self._wbs = wbs
        self._baselines = baselines
        # Required: a merge without one transaction boundary could leave the source
        # half-changed, which the Help never offers as an outcome.
        self._transactions = transactions
        self._policy = policy
        self._lease = checkout_lease
        self._baseline_capture = baseline_capture
        # The real P6 boundaries, constructed over the same repositories when the
        # composition does not hand them in.
        self._activity_api = activity_api or P6ActivityMasterAPI(
            repository=activities, authorization_policy=policy, checkout_lease=checkout_lease
        )
        self._relationship_api = relationship_api or P6RelationshipAPI(
            repository=relationships,
            authorization_policy=policy,
            activity_repository=activities,
            checkout_lease=checkout_lease,
        )
        self._clock = clock
        self._audit = audit
        # Empty means "the operating system's temporary directory, read when the
        # failure happens" — which is what p.25 describes. A deployment that keeps its
        # temp area elsewhere passes the directory here; the file name never changes.
        self._merge_log_dir = merge_log_dir

    # ------------------------------------------------------------------- public

    def merge(
        self,
        session_id: str,
        reflection_project_id: str,
        *,
        selection: Mapping[str, Any] | Sequence[str] | None = None,
        options: Mapping[str, Any] | None = None,
        run_id: str | None = None,
        now: datetime | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Apply the marked reflection changes to the source project.

        ``selection`` is the state of the Merge column: ``None`` takes the documented
        default (every changed activity marked), ``{"mode": "all"|"none"}`` is
        Select All/Clear All, and ``{"activity_ids": [...]}`` (or a plain list) marks
        exactly those activities. ``options`` carries the dialog's *Prior to merging*
        and *After merging* groups.

        ``dry_run`` is the dialog's Preview step: the same gates, the same grid and the
        same plan are produced, and nothing is written (Help p.21 splits the step into
        "preview and/or merge selected changes", and CMP-01 §217 keeps a comparison
        read-only). The returned ``run_id`` is the one the apply call has to send back,
        so a preview is what makes the stale-run guard reachable from the UI.
        """

        moment = self._now(now)
        options = dict(options or {})
        self._reject_unsupported_options(options)
        after_merging = self._after_merging(options)
        if after_merging == AFTER_DELETE:
            supports = getattr(self._lifecycle, "supports_project_delete", None)
            if not callable(supports) or not supports():
                raise ScenarioError(
                    "SCENARIO_OPTION_UNSUPPORTED",
                    "delete after merging needs a project delete this composition does "
                    "not have",
                ).with_detail(
                    option="after_merging",
                    outcome=AFTER_DELETE,
                    reason=PROJECT_DELETE_REASON,
                )

        reflection = self._readable(session_id, reflection_project_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        if record is None:
            # p.25 at 15673-15680: the merge menu is hidden unless the project carries
            # a source link and a what-if status. The link is the observable half of that test.
            raise ScenarioError("SCENARIO_NOT_A_REFLECTION", reflection.project_id)
        if record.status != SCENARIO_OPEN:
            # A second merge is refused rather than silently re-run: the caller has to
            # look at the journal to see what was already applied (DEC-008).
            raise self._already_merged(record)
        source = self._readable(session_id, record.source_project_id, now=moment)
        if source.tenant_id != record.source_tenant_id:
            raise ScenarioError("SCENARIO_CROSS_TENANT_LINK").with_detail(
                source_tenant_id=record.source_tenant_id,
                reflection_tenant_id=reflection.tenant_id,
            )

        session = session_of(self._lifecycle, session_id, now=moment)
        actor = session.user_id
        source_scope = BackendScope(source.tenant_id, source.project_id, source.revision)
        reflection_scope = BackendScope(
            reflection.tenant_id, reflection.project_id, reflection.revision
        )
        source_auth = self._auth_context(source_scope, session.user_id, session.roles)
        reflection_auth = self._auth_context(reflection_scope, session.user_id, session.roles)

        # "You will also need superuser access to the source project" (p.21) — and the
        # FAQ disables the menu when "You do not have super user privileges to both the
        # source project and the reflection" (p.25). The unified Engineering model
        # expresses a project superuser as the project-admin grant, and the platform
        # owner already holds it in every project (DEC-006).
        self._require_superuser_on_both(
            source_auth=source_auth, reflection_auth=reflection_auth, actor=actor,
            source=source, reflection=reflection, tenant_id=record.tenant_id,
        )
        # The source may not be checked out at all (p.21 at 15469-15470 "nor can it be
        # checked out", p.25 at 15684 "The source project has been checked out"), which
        # is stricter than the write-ownership rule the P6 boundaries apply.
        self._require_free_of_checkout(
            actor=actor, source_scope=source_scope, reflection_scope=reflection_scope,
            record=record, tenant_id=record.tenant_id,
        )

        # Recompute at the current revisions: the merge applies what the data says now,
        # and a caller that marked an earlier grid gets the stale-run refusal below.
        difference = self._differences.compare(
            session_id,
            reflection_project_id,
            group_by=GROUP_BY_ACTIVITY,
            persist=True,
            now=moment,
        )
        rows = list(difference["result"]["differences"])
        if not rows:
            # p.21: "If there are any changes to merge, the system responds by
            # displaying the Preview Changes to Project dialog box."
            raise ScenarioError(
                "SCENARIO_NOTHING_TO_MERGE",
                "the reflection holds no change against the source project",
            ).with_detail(
                run_id=difference["run"]["run_id"],
                source_revision=source.revision,
                reflection_revision=reflection.revision,
            )
        marked_run_id, applied_run_id = self._guard_stale_run(
            requested_run_id=run_id,
            stored_run=self._scenarios.get_run(record.tenant_id, run_id) if run_id else None,
            fresh=difference,
            record=record,
        )

        plan = self._plan(
            rows=rows,
            selection=selection,
            source_scope=source_scope,
            reflection_scope=reflection_scope,
        )
        self._validate_plan(plan, source_scope=source_scope)

        if dry_run:
            # The Preview step has to predict the apply, refusals included, so it runs
            # every gate above and stops at the first write. The baseline block says
            # what *would* be created instead of creating it (DEC-010).
            baseline = self._preview_baseline(
                options=options, source=source, source_scope=source_scope,
                reflection=reflection,
            )
            xer_backup = self._preview_xer_backup(
                options=options, source=source, source_scope=source_scope, moment=moment
            )
            warning_pairs = self._warning_pairs(plan, baseline=baseline, dry_run=True)
            return self._response(
                record=record, source=source, reflection=reflection, plan=plan,
                operations=[], baseline=baseline, after_merging=after_merging,
                warnings=[text for _key, text in warning_pairs],
                warning_keys=[key for key, _text in warning_pairs],
                difference=difference, applied_run_id=applied_run_id,
                marked_run_id=marked_run_id, rows=rows, dry_run=True,
                xer_backup=xer_backup,
            )

        xer_backup = self._capture_xer_backup(
            options=options, source=source, source_scope=source_scope, moment=moment
        )
        baseline = self._capture_baseline(
            options=options, source=source, source_scope=source_scope,
            source_auth=source_auth, reflection=reflection,
        )

        warning_pairs = self._warning_pairs(plan, baseline=baseline)
        warnings = [text for _key, text in warning_pairs]
        records, refresh, deletion, final_record = self._apply(
            plan,
            session_id=session_id,
            source_auth=source_auth,
            record=record,
            source=source,
            reflection=reflection,
            applied_run_id=applied_run_id,
            marked_run_id=marked_run_id,
            difference=difference,
            baseline=baseline,
            after_merging=after_merging,
            warnings=warnings,
            warning_keys=[key for key, _text in warning_pairs],
            moment=moment,
            xer_backup=xer_backup,
        )
        return self._response(
            record=record, source=source, reflection=reflection, plan=plan,
            operations=records, baseline=baseline, after_merging=after_merging,
            warnings=warnings, difference=difference, applied_run_id=applied_run_id,
            marked_run_id=marked_run_id, rows=rows,
            warning_keys=[key for key, _text in warning_pairs],
            refresh=refresh,
            xer_backup=xer_backup,
            deletion=deletion,
            final_record=final_record,
        )

    def merge_history(
        self, session_id: str, reflection_project_id: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Every merge attempt recorded for one reflection, oldest first.

        Reading the journal replaces the log the sheet gives for a failed merge:
        "notifying of log file's location" (p.25, corpus 15694-15695), per attempt.
        """

        moment = self._now(now)
        reflection = self._readable(session_id, reflection_project_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        if record is None:
            raise ScenarioError("SCENARIO_NOT_A_REFLECTION", reflection.project_id)
        journals = self._scenarios.list_merges(record.tenant_id, record.project_id)
        return {
            "contract_version": MERGE_SERVICE_VERSION,
            "kind": "scenario_merge_history",
            "scenario": record.as_dict(),
            "merges": tuple(self._journal_dict(item) for item in journals),
        }

    # ------------------------------------------------------------------- menu state

    def menu_state(
        self, session_id: str, project_id: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Answer the Projects register's right-click for one row
        (G57535-02 pp.24-25, corpus 15651-15687).

        p.25 lists five reasons the *Merge Reflection into Source Project* entry is hidden
        (“Why don't I see the Merge Reflection into Source Project menu option when I right
        click on a reflection project?”) and three it is disabled (“Why is the Merge
        Reflection into Source Project disabled?”). The hidden half is state the row already
        carries; the disabled half is authority the client must never derive for itself,
        so each blocker below is the *same* predicate the merge applies to this session
        (:meth:`_superuser_missing`, :meth:`_checkout_holders`, the link's own status)
        reported instead of raised. Nothing here audits or writes: a menu read that
        journalled a refusal every time it opened would be its own defect.
        """

        moment = self._now(now)
        reflection = self._readable(session_id, project_id, now=moment)
        session = session_of(self._lifecycle, session_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        has_link = record is not None and bool(record.source_project_id)
        what_if = reflection.status == "what_if"

        # Three of p.25's five hide reasons are this row's own state. The other two name
        # a group band node and a multi-selection, which the register cannot express
        # (DEC-011), and are reported under ``divergences`` rather than invented here.
        hidden_reason = ""
        if not has_link:
            hidden_reason = (
                MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE
                if what_if
                else MENU_MERGE_HIDDEN_NOT_REFLECTION
            )
        elif not what_if:
            hidden_reason = MENU_MERGE_HIDDEN_SOURCE_WITHOUT_WHAT_IF

        blockers: list[dict[str, Any]] = []
        source_state: dict[str, Any] = {}
        if record is not None and not hidden_reason:
            if record.status != SCENARIO_OPEN:
                # A reflection that was already merged cannot be merged again (DEC-008),
                # so the entry is disabled with the journal's own reason.
                blockers.append(
                    {
                        "code": "SCENARIO_ALREADY_MERGED",
                        "on": ["reflection"],
                        "detail": {
                            "status": record.status,
                            "merged_by": record.merged_by or "",
                            "merged_at": None
                            if record.merged_at is None
                            else record.merged_at.isoformat(),
                        },
                    }
                )
            source: ProjectSummary | None = None
            try:
                source = self._readable(session_id, record.source_project_id, now=moment)
            except ScenarioError as exc:
                # p.24 at 15648-15649 says deleting the source removes the link, so a link
                # no longer answers is a real row state and is named, not swallowed.
                blockers.append(
                    {"code": exc.code or "PROJECT_NOT_FOUND", "on": ["source"], "detail": {}}
                )
            if source is not None:
                source_state = {
                    "project_id": source.project_id,
                    "name": source.name,
                    "revision": source.revision,
                    "status": source.status,
                    "checkout_state": source.checkout_state,
                    "checked_out_by": source.checked_out_by,
                }
                if source.tenant_id != record.source_tenant_id:
                    blockers.append(
                        {
                            "code": "SCENARIO_CROSS_TENANT_LINK",
                            "on": ["source"],
                            "detail": {"source_tenant_id": record.source_tenant_id},
                        }
                    )
                source_scope = BackendScope(source.tenant_id, source.project_id, source.revision)
                reflection_scope = BackendScope(
                    reflection.tenant_id, reflection.project_id, reflection.revision
                )
                missing = self._superuser_missing(
                    source_auth=self._auth_context(source_scope, session.user_id, session.roles),
                    reflection_auth=self._auth_context(
                        reflection_scope, session.user_id, session.roles
                    ),
                )
                if missing:
                    blockers.append(
                        {
                            "code": "SCENARIO_SUPERUSER_REQUIRED",
                            "on": list(missing),
                            "detail": {"missing_on": list(missing)},
                        }
                    )
                holders = self._checkout_holders(
                    actor=session.user_id,
                    source_scope=source_scope,
                    reflection_scope=reflection_scope,
                )
                if holders:
                    blockers.append(
                        {
                            "code": "SCENARIO_SOURCE_CHECKED_OUT",
                            "on": sorted(holders),
                            "detail": {"holders": dict(holders)},
                        }
                    )

        # "The Create Reflection menu option is disabled when you do not have access to
        # create projects within the EPS node" (p.24 at 15657-15658). CUBI's create
        # authority is the account rule the lifecycle applies to a reflection create
        # (``ProjectLifecycleService.create_project``), so the menu reads that predicate;
        # the node-scoped half is listed under ``divergences``.
        creation = AuthorizationContext(
            tenant_id=reflection.tenant_id,
            project_id=reflection.project_id,
            user_id=session.user_id,
            roles=session.roles,
            account_type=getattr(session, "account_type", ""),
        )
        may_create = bool(self._policy.can_create_project(creation))

        return {
            "contract_version": MENU_STATE_CONTRACT_VERSION,
            "kind": "scenario_menu_state",
            "tenant_id": reflection.tenant_id,
            "project_id": reflection.project_id,
            "what_if_status": what_if,
            "has_source_link": has_link,
            "source_project_id": "" if record is None else record.source_project_id,
            "link_status": "" if record is None else record.status,
            "create_reflection": {
                "visible": True,
                "enabled": may_create,
                "reason_code": ""
                if may_create
                else (
                    MENU_CREATE_DENIED_ACCOUNT
                    if creation.effective_account_type == ACCOUNT_FREE_USER
                    else MENU_CREATE_DENIED_PRIVILEGE
                ),
            },
            "merge_reflection": {
                "visible": not hidden_reason,
                "enabled": not hidden_reason and not blockers,
                "hidden_reason": hidden_reason,
                "blockers": blockers,
                "source": source_state,
            },
            # Stated in the payload so a screen and the acceptance record quote the same
            # words about what this product cannot observe.
            "divergences": [
                {
                    "code": "MENU_HIDE_GROUP_BAND_NODE",
                    "clause": "G57535-02 pp.24-25: hidden when a group band node is selected",  # corpus 15653-15674
                    "note": "DEC-011: the Projects register has no group band node to select.",
                },
                {
                    "code": "MENU_HIDE_MULTI_PROJECT_SELECTION",
                    "clause": "G57535-02 pp.24-25: hidden when more than one project is selected",  # corpus 15654-15675
                    "note": "DEC-011: the register selects one row (data-project-selected), so the case never arises.",
                },
                {
                    "code": "MENU_CREATE_EPS_NODE_SCOPE",
                    "clause": "G57535-02 p.24: disabled without access to create projects within the EPS node",
                    "note": "DEC-011: CUBI's create authority is an account rule, not an OBS-node grant, so the answer is tenant-wide.",
                },
                {
                    "code": "MENU_DISABLE_EXCLUSIVE_OPEN",
                    "clause": "G57535-02 p.25: disabled when the source and/or reflection is opened in Exclusive mode by another user",
                    "note": "DEC-006: the platform models the checkout lease only; an exclusive open by another session is not observable here, and the lease holder is reported in its place.",
                },
            ],
        }

    # -------------------------------------------------------------- authorisation

    def _auth_context(
        self, scope: BackendScope, user_id: str, roles: frozenset[str]
    ) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            user_id=user_id,
            roles=roles,
        )

    def _superuser_missing(
        self,
        *,
        source_auth: AuthorizationContext,
        reflection_auth: AuthorizationContext,
    ) -> tuple[str, ...] | None:
        """The projects this session is not a superuser of, or None when both are held.

        One predicate serves both callers: :meth:`_require_superuser_on_both` raises on
        it, and :meth:`menu_state` reports it. A menu computed from a second copy of the
        rule could disagree with the merge it previews, which DEC-014 forbids.
        """

        missing = [
            role_name
            for role_name, context in (("source", source_auth), ("reflection", reflection_auth))
            if not self._policy.is_allowed(context, Permission.PROJECT_ADMIN)
        ]
        return tuple(missing) or None

    def _require_superuser_on_both(
        self,
        *,
        source_auth: AuthorizationContext,
        reflection_auth: AuthorizationContext,
        actor: str,
        source: ProjectSummary,
        reflection: ProjectSummary,
        tenant_id: str,
    ) -> None:
        missing = self._superuser_missing(
            source_auth=source_auth, reflection_auth=reflection_auth
        )
        if missing is None:
            return
        self._record_audit(
            tenant_id=tenant_id,
            project_id=reflection.project_id,
            actor_user_id=actor,
            action="scenario.merge.refused",
            detail={
                "reason": "SCENARIO_SUPERUSER_REQUIRED",
                "source_project_id": source.project_id,
                "missing_on": tuple(missing),
            },
        )
        raise ScenarioError(
            "SCENARIO_SUPERUSER_REQUIRED",
            "project superuser access is required for both the reflection and the "
            "source project (G57535-02 p.21, p.25)",
        ).with_detail(missing_on=tuple(missing), source_project_id=source.project_id)

    def _checkout_holders(
        self,
        *,
        actor: str,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
    ) -> dict[str, str]:
        """Who holds a checkout that blocks a merge, keyed by ``source``/``reflection``.

        Empty means the pair is free to merge. :meth:`_require_free_of_checkout` raises
        on it and :meth:`menu_state` reports it, so the register's greyed-out item and
        the dialog's refusal always come from the same read.
        """

        holders: dict[str, str] = {}
        if self._lease is None:
            return holders
        source_holder = self._lease.checked_out_by(source_scope)
        if source_holder is not None:
            # Any holder blocks a merge, including the actor's own session (p.25).
            holders["source"] = source_holder
        reflection_holder = self._lease.checked_out_by(reflection_scope)
        if reflection_holder is not None and reflection_holder != actor:
            # The Help's reflection condition is "opened in Exclusive mode by
            # another user"; the lease is the closest observable state here.
            holders["reflection"] = reflection_holder
        return holders

    def _require_free_of_checkout(
        self,
        *,
        actor: str,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        record: ScenarioRecord,
        tenant_id: str,
    ) -> None:
        holders = self._checkout_holders(
            actor=actor, source_scope=source_scope, reflection_scope=reflection_scope
        )
        if not holders:
            return
        self._record_audit(
            tenant_id=tenant_id,
            project_id=record.project_id,
            actor_user_id=actor,
            action="scenario.merge.refused",
            detail={"reason": "SCENARIO_SOURCE_CHECKED_OUT", "holders": dict(holders)},
        )
        raise ScenarioError(
            "SCENARIO_SOURCE_CHECKED_OUT",
            "the source project must not be checked out, and neither project may be "
            "opened in Exclusive mode by another user, to merge (G57535-02 p.21, p.25)",
        ).with_detail(holders=dict(holders))

    # ------------------------------------------------------------------ selection

    def _plan(
        self,
        *,
        rows: list[dict[str, Any]],
        selection: Mapping[str, Any] | Sequence[str] | None,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
    ) -> MergePlan:
        """Turn the Merge column into record writes, refusing to guess the rest."""

        marked, mode, ignored = self._resolve_selection(selection, rows)
        plan = MergePlan(mode=mode, marked=marked, not_applied=list(ignored))
        alias = self._root_alias(source_scope, reflection_scope)
        source_activities = {
            item.activity_id: item for item in self._activities.list(source_scope)
        }
        reflection_activities = {
            item.activity_id: item for item in self._activities.list(reflection_scope)
        }
        source_relationships = {
            item.relationship_id: item for item in self._relationships.list(source_scope)
        }
        reflection_relationships = {
            item.relationship_id: item for item in self._relationships.list(reflection_scope)
        }

        for row in sorted(rows, key=lambda item: (item["domain"], item["entity_id"])):
            status = row["status"]
            activity_id = row.get("activity_id") or ""
            if status == STATUS_DUPLICATE_RECORD:
                plan.not_applied.append(self._skip(row, DUPLICATE_REASON))
                continue
            if not row["merge_selectable"]:
                plan.not_applied.append(self._skip(row, BAND_WITHOUT_CHECKBOX_REASON))
                continue
            if activity_id not in marked:
                # An unmarked band is the user's decision, not an omission.
                plan.not_applied.append(
                    self._skip(row, "the activity check box is cleared for this band")
                )
                continue
            if status == STATUS_NOT_IN_REFLECTION:
                if row["domain"] in NON_DELETABLE_DOMAINS:
                    plan.manual_deletions.append(self._skip(row, MANUAL_DELETION_REASON))
                    continue
                relationship = source_relationships.get(row["entity_id"])
                if relationship is None:
                    plan.not_applied.append(
                        self._skip(row, "the source relationship is no longer present")
                    )
                    continue
                plan.operations.append(
                    MergeOperation(
                        kind="relationship.delete",
                        domain=row["domain"],
                        entity_id=row["entity_id"],
                        activity_id=activity_id,
                        # Nothing is copied: the record leaves the source project.
                        fields=(),
                        payload=None,
                        expected_revision=relationship.record_revision,
                        scope=source_scope,
                    )
                )
                continue
            if row["domain"] == DOMAIN_ACTIVITIES:
                self._plan_activity(
                    plan,
                    row=row,
                    status=status,
                    source_scope=source_scope,
                    alias=alias,
                    source_activities=source_activities,
                    reflection_activities=reflection_activities,
                )
            elif row["domain"] == DOMAIN_RELATIONSHIPS:
                self._plan_relationship(
                    plan,
                    row=row,
                    status=status,
                    source_scope=source_scope,
                    source_relationships=source_relationships,
                    reflection_relationships=reflection_relationships,
                )
            else:
                plan.not_applied.append(
                    self._skip(row, f"{row['domain']} changes are not merged by id")
                )

        plan.operations.sort(
            key=lambda op: (_OP_ORDER.get(op.kind, 9), op.domain, op.entity_id)
        )
        return plan

    def _plan_activity(
        self,
        plan: MergePlan,
        *,
        row: dict[str, Any],
        status: str,
        source_scope: BackendScope,
        alias: Mapping[str, str],
        source_activities: Mapping[str, ActivityMaster],
        reflection_activities: Mapping[str, ActivityMaster],
    ) -> None:
        activity_id = row["entity_id"]
        reflection = reflection_activities.get(activity_id)
        if reflection is None:
            plan.not_applied.append(
                self._skip(row, "the activity is no longer present in the reflection")
            )
            return
        if status == STATUS_ADDED:
            plan.operations.append(
                MergeOperation(
                    kind="activity.create",
                    domain=DOMAIN_ACTIVITIES,
                    entity_id=activity_id,
                    activity_id=activity_id,
                    fields=tuple(sorted(_ACTIVITY_FIELDS)),
                    payload=replace(
                        reflection,
                        scope=source_scope,
                        wbs_id=self._alias_wbs(reflection.wbs_id, alias),
                        record_revision=0,
                    ),
                    expected_revision=None,
                    scope=source_scope,
                )
            )
            return
        source = source_activities.get(activity_id)
        if source is None:
            plan.not_applied.append(
                self._skip(row, "the activity is no longer present in the source project")
            )
            return
        names = self._mergeable_fields(row, _ACTIVITY_FIELDS)
        if not names:
            plan.not_applied.append(
                self._skip(row, "no mergeable field difference remains for this activity")
            )
            return
        values: dict[str, Any] = {name: getattr(reflection, name) for name in names}
        if "wbs_id" in values:
            # ``scenario_diff`` reports a move with the WBS *code* as its display
            # value; the stored row needs the element id, taken from the reflection
            # record and folded back through the root alias.
            values["wbs_id"] = self._alias_wbs(reflection.wbs_id, alias)
        plan.operations.append(
            MergeOperation(
                kind="activity.update",
                domain=DOMAIN_ACTIVITIES,
                entity_id=activity_id,
                activity_id=activity_id,
                fields=names,
                payload=replace(source, scope=source_scope, **values),
                expected_revision=source.record_revision,
                scope=source_scope,
            )
        )
        hidden = [
            detail["field"]
            for detail in row["fields"]
            if not detail.get("shown", True) and detail["field"] in names
        ]
        if hidden:
            # p.25 at 15698-15699: "Scheduling related date fields are not shown in the
            # preview but may be updated upon merging changes." They are applied because
            # the value they hold in the reflection is the value the user edited, and the
            # journal lists them so the grid's silence is not the merge's silence.
            plan.scheduling_fields.extend(f"{activity_id}.{name}" for name in hidden)

    def _plan_relationship(
        self,
        plan: MergePlan,
        *,
        row: dict[str, Any],
        status: str,
        source_scope: BackendScope,
        source_relationships: Mapping[str, RelationshipMaster],
        reflection_relationships: Mapping[str, RelationshipMaster],
    ) -> None:
        relationship_id = row["entity_id"]
        reflection = reflection_relationships.get(relationship_id)
        if reflection is None:
            plan.not_applied.append(
                self._skip(row, "the relationship is no longer present in the reflection")
            )
            return
        if status == STATUS_ADDED:
            plan.operations.append(
                MergeOperation(
                    kind="relationship.create",
                    domain=DOMAIN_RELATIONSHIPS,
                    entity_id=relationship_id,
                    activity_id=row.get("activity_id") or "",
                    fields=tuple(sorted(_RELATIONSHIP_FIELDS)),
                    payload=replace(reflection, scope=source_scope, record_revision=0),
                    expected_revision=None,
                    scope=source_scope,
                )
            )
            return
        source = source_relationships.get(relationship_id)
        if source is None:
            plan.not_applied.append(
                self._skip(row, "the relationship is no longer present in the source project")
            )
            return
        names = self._mergeable_fields(row, _RELATIONSHIP_FIELDS)
        if not names:
            plan.not_applied.append(
                self._skip(row, "no mergeable field difference remains for this relationship")
            )
            return
        plan.operations.append(
            MergeOperation(
                kind="relationship.update",
                domain=DOMAIN_RELATIONSHIPS,
                entity_id=relationship_id,
                activity_id=row.get("activity_id") or "",
                fields=names,
                payload=replace(
                    source,
                    scope=source_scope,
                    **{name: getattr(reflection, name) for name in names},
                ),
                expected_revision=source.record_revision,
                scope=source_scope,
            )
        )

    def _resolve_selection(
        self,
        selection: Mapping[str, Any] | Sequence[str] | None,
        rows: list[dict[str, Any]],
    ) -> tuple[tuple[str, ...], str, list[dict[str, Any]]]:
        """The Merge column as the dialog leaves it.

        The valid universe is the activity-banded, merge-selectable rows: a cleared
        band is honoured, an unknown id is refused, and nothing is applied to a band the
        grid cannot mark.
        """

        mergeable = tuple(
            sorted(
                {
                    row["activity_id"]
                    for row in rows
                    if row["merge_selectable"] and row.get("activity_id")
                }
            )
        )
        if selection is None:
            # p.22 of 61: "By default, if there are any activities with changes, all
            # activity check boxes will be marked" (corpus 15508-15509, sheet footer
            # `Page 22 of 61` at 15554).
            if not mergeable:
                raise ScenarioError("SCENARIO_SELECTION_EMPTY").with_detail(
                    reason="no change in this difference set is merge-selectable",
                    rows=len(rows),
                )
            return mergeable, "default", []
        if isinstance(selection, Mapping):
            unknown = sorted(set(selection) - {"mode", "activity_ids", "activities"})
            if unknown:
                raise ScenarioError("SCENARIO_SELECTION_UNKNOWN_FIELD").with_detail(
                    field=tuple(unknown)
                )
            mode = selection.get("mode")
            ids = selection.get("activity_ids", selection.get("activities"))
            if mode is not None and ids is not None:
                raise ScenarioError("SCENARIO_SELECTION_AMBIGUOUS").with_detail(
                    reason="mode and activity_ids cannot both be given"
                )
            if mode is not None:
                if mode not in ("all", "none"):
                    raise ScenarioError("SCENARIO_SELECTION_MODE_UNKNOWN").with_detail(
                        mode=mode, expected=("all", "none")
                    )
                if mode == "none":
                    # Clear All followed by Merge Changes has nothing to apply; the
                    # dialog's answer to that is Cancel, which leaves the source alone.
                    raise ScenarioError("SCENARIO_SELECTION_EMPTY").with_detail(
                        mode="none", mergeable=mergeable
                    )
                if not mergeable:
                    raise ScenarioError("SCENARIO_SELECTION_EMPTY").with_detail(
                        mode="all", reason="no merge-selectable row was found"
                    )
                return mergeable, "all", []
            requested = self._id_tuple(ids)
        else:
            requested = self._id_tuple(selection)
        if not requested:
            raise ScenarioError("SCENARIO_SELECTION_EMPTY").with_detail(
                mergeable=mergeable
            )
        invalid = [item for item in requested if item not in mergeable]
        if invalid:
            raise ScenarioError(
                "SCENARIO_SELECTION_UNKNOWN_ACTIVITY",
                "an activity id cannot be marked in the Merge column",
            ).with_detail(requested=tuple(invalid), mergeable=mergeable)
        return tuple(sorted(set(requested))), "explicit", []

    @staticmethod
    def _id_tuple(value: Any) -> tuple[str, ...]:
        if value is None or isinstance(value, str):
            raise ScenarioError("SCENARIO_SELECTION_INVALID").with_detail(
                received=type(value).__name__
            )
        if not isinstance(value, (list, tuple, set, frozenset)):
            raise ScenarioError("SCENARIO_SELECTION_INVALID").with_detail(
                received=type(value).__name__
            )
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ScenarioError("SCENARIO_SELECTION_INVALID").with_detail(
                    received=repr(item)
                )
        return tuple(str(item).strip() for item in value)

    @staticmethod
    def _mergeable_fields(
        row: dict[str, Any], allowed: frozenset[str]
    ) -> tuple[str, ...]:
        names = {
            detail["field"]
            for detail in row["fields"]
            if detail["field"] in allowed
        }
        return tuple(sorted(names))

    @staticmethod
    def _skip(row: dict[str, Any], reason: str) -> dict[str, Any]:
        return {
            "domain": row["domain"],
            "entity_id": row["entity_id"],
            "activity_id": row.get("activity_id") or "",
            "status": row["status"],
            "help_status": row.get("help_status", ""),
            "title": row.get("title", ""),
            "reason": reason,
        }

    # ---------------------------------------------------------------- validation

    def _validate_plan(self, plan: MergePlan, *, source_scope: BackendScope) -> None:
        """Refuse a plan the source cannot hold, before a single row is written.

        A merge writes activities and logic together, so a reflection-only WBS element
        or an unmarked endpoint would otherwise fail half-way through the transaction
        with a repository error that says nothing about the checkbox the user missed.
        """

        if not plan.operations:
            raise ScenarioError(
                "SCENARIO_NOTHING_TO_APPLY",
                "the marked bands carry no change this merge can apply",
            ).with_detail(
                marked=list(plan.marked),
                not_applied=list(plan.not_applied),
                manual_deletion_required=list(plan.manual_deletions),
            )
        wbs_ids = {node.wbs_id for node in self._wbs.list(source_scope)}
        activity_ids = {item.activity_id for item in self._activities.list(source_scope)}
        for op in plan.operations:
            if op.kind in ("activity.create", "activity.update"):
                wbs_id = op.payload.wbs_id
                if wbs_id is not None and wbs_id not in wbs_ids:
                    raise ScenarioError(
                        "SCENARIO_MERGE_WBS_REFERENCE_MISSING",
                        "the reflection activity sits on a WBS element the source "
                        "project does not have, and WBS changes carry no Merge check box",
                    ).with_detail(
                        activity_id=op.entity_id,
                        wbs_id=wbs_id,
                        reason=BAND_WITHOUT_CHECKBOX_REASON,
                    )
                activity_ids.add(op.entity_id)
            else:
                endpoints = sorted(
                    {op.payload.predecessor_id, op.payload.successor_id}
                    if op.payload is not None
                    else set()
                )
                if not endpoints:
                    continue
                missing = [item for item in endpoints if item not in activity_ids]
                if missing:
                    raise ScenarioError(
                        "SCENARIO_MERGE_ENDPOINT_MISSING",
                        "a merged relationship would point at an activity the source "
                        "project does not have",
                    ).with_detail(
                        relationship_id=op.entity_id,
                        missing_activity_ids=tuple(missing),
                        reason="mark the band of the added activity, or clear this "
                        "relationship's activity band",
                    )

    # ------------------------------------------------------------------- baseline

    def _baseline_request(
        self, options: Mapping[str, Any]
    ) -> tuple[bool, str | None, str | None]:
        """The dialog's *Prior to merging* box, validated the same way in both passes.

        Returns ``(requested, name_override, currency_override)``. Help p.22 gives the box
        and the derived name — “Mark the Create a copy of the source project as a baseline if
        you would like to create a baseline in the source project with the name of the project
        with - Bx appended to it” — but no currency field, while the platform's capture boundary
        takes its currency from the project's own cost rows; the override exists so the
        caller can state what that boundary's own Baselines page lets it state (DEC-012),
        never so a merge could guess a currency the project does not hold.
        """

        requested = bool(options.get("baseline_copy"))
        if not requested:
            return False, None, None
        name = options.get("baseline_name")
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                option="baseline_name", received=repr(name)
            )
        currency = options.get("baseline_currency")
        if currency is not None:
            if not isinstance(currency, str) or not _CURRENCY_CODE.fullmatch(currency):
                raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                    option="baseline_currency",
                    received=repr(currency),
                    expected="a three-letter uppercase currency code",
                )
        return True, ((name or "").strip() or None), currency

    def _xer_backup_requested(self, options: Mapping[str, Any]) -> bool:
        """The dialog's *Prior to merging* .xer backup check box (DEC-022)."""

        value = options.get("xer_backup", False)
        if value is None:
            return False
        if not isinstance(value, bool):
            raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                option="xer_backup", received=repr(value)
            )
        return value

    def _xer_backup_missing(self) -> dict[str, Any]:
        return {
            "requested": False,
            "created": False,
            "would_create": False,
            "reason": "the Prior to merging .xer backup check box was not marked",
        }

    def _preview_xer_backup(
        self,
        *,
        options: Mapping[str, Any],
        source: ProjectSummary,
        source_scope: BackendScope,
        moment: datetime,
    ) -> dict[str, Any]:
        """Name and count the backup an apply would build, without encoding it."""

        if not self._xer_backup_requested(options):
            return self._xer_backup_missing()
        try:
            return build_xer_backup(
                source=source,
                scope=source_scope,
                wbs=self._wbs,
                activities=self._activities,
                relationships=self._relationships,
                moment=moment,
                include_content=False,
            )
        except Exception as exc:
            raise ScenarioError(
                "SCENARIO_XER_BACKUP_FAILED",
                "the prior-to-merge XER backup could not be built, so the merge was "
                "not attempted",
            ).with_detail(reason=str(exc)) from exc

    def _capture_xer_backup(
        self,
        *,
        options: Mapping[str, Any],
        source: ProjectSummary,
        source_scope: BackendScope,
        moment: datetime,
    ) -> dict[str, Any]:
        """Build the source's .xer backup before any source row is written."""

        if not self._xer_backup_requested(options):
            return self._xer_backup_missing()
        try:
            return build_xer_backup(
                source=source,
                scope=source_scope,
                wbs=self._wbs,
                activities=self._activities,
                relationships=self._relationships,
                moment=moment,
                include_content=True,
            )
        except Exception as exc:
            raise ScenarioError(
                "SCENARIO_XER_BACKUP_FAILED",
                "the prior-to-merge XER backup could not be built, so the merge was "
                "not attempted",
            ).with_detail(reason=str(exc)) from exc

    def _preview_baseline(
        self,
        *,
        options: Mapping[str, Any],
        source: ProjectSummary,
        source_scope: BackendScope,
        reflection: ProjectSummary,
    ) -> dict[str, Any]:
        """Name the baseline an apply *would* capture, without capturing it.

        The preview refuses exactly what the apply refuses — an unwired capture surface
        or an invalid name — because a preview that quietly accepted an option the merge
        would reject is worse than no preview (DEC-010).
        """

        requested, override, currency = self._baseline_request(options)
        if not requested:
            return {
                "requested": False,
                "created": False,
                "would_create": False,
                "reason": "the Prior to merging baseline check box was not marked "
                "(G57535-02 p.22); the merge cannot be rolled back through this service",
            }
        if self._baseline_capture is None or self._baselines is None:
            raise ScenarioError(
                "SCENARIO_BASELINE_SURFACE_UNAVAILABLE",
                "the baseline copy was requested but this composition has no baseline "
                "capture surface",
            ).with_detail(option="baseline_copy")
        baseline_id, baseline_name = self._next_baseline(
            source_scope, source, override=override
        )
        return {
            "requested": True,
            "created": False,
            "would_create": True,
            "baseline_id": baseline_id,
            "name": baseline_name,
            "currency": currency,
            "reason": f"preview only: applying the merge captures this baseline in "
            f"{source.project_id} prior to merging reflection {reflection.project_id} "
            "(G57535-02 p.22)",
        }

    def _capture_baseline(
        self,
        *,
        options: Mapping[str, Any],
        source: ProjectSummary,
        source_scope: BackendScope,
        source_auth: AuthorizationContext,
        reflection: ProjectSummary,
    ) -> dict[str, Any]:
        """The dialog's "Create a copy of source project (x) as a baseline".

        Help words it as a baseline *in the source project* named after the project
        with ``- Bx`` appended, x incremented (p.22), so the name is derived from the
        source's own baselines and the capture goes through the same P6 boundary the
        Baselines page uses. When the caller asks for it and the surface is not wired,
        the merge is refused: proceeding would take an irreversible step while claiming
        a rollback existed.
        """

        requested, override, currency = self._baseline_request(options)
        if not requested:
            return {
                "requested": False,
                "created": False,
                "reason": "the Prior to merging baseline check box was not marked "
                "(G57535-02 p.22); the merge cannot be rolled back through this service",
            }
        if self._baseline_capture is None or self._baselines is None:
            raise ScenarioError(
                "SCENARIO_BASELINE_SURFACE_UNAVAILABLE",
                "the baseline copy was requested but this composition has no baseline "
                "capture surface",
            ).with_detail(option="baseline_copy")
        baseline_id, baseline_name = self._next_baseline(
            source_scope, source, override=override
        )
        try:
            result = self._baseline_capture.capture(
                source_scope,
                baseline_id=baseline_id,
                name=baseline_name,
                expected_revision=source_scope.project_revision,
                auth_context=source_auth,
                baseline_type="USER_SELECTED",
                currency=currency,
                notes=(
                    f"Prior to merging reflection {reflection.project_id} into "
                    f"{source.project_id} (G57535-02 p.22)"
                ),
            )
        except ScenarioError:
            raise
        except Exception as exc:
            # A refusal the capture boundary documents (no cost currency to detect, a
            # mixed set, a stale revision) is a precondition the caller can act on, not a
            # server fault; only an unexpected error is reported as a failed write.
            code = str(exc).split(":", 1)[0].strip()
            known = code in _CAPTURE_PRECONDITIONS
            raise ScenarioError(
                "SCENARIO_BASELINE_COPY_REFUSED" if known
                else "SCENARIO_BASELINE_COPY_FAILED",
                "the prior-to-merge baseline could not be captured, so the merge was "
                "not attempted",
            ).with_detail(
                baseline_name=baseline_name,
                reason=str(exc),
                **({"capture_code": code} if known else {}),
            ) from exc
        counts = result.get("counts") or {}
        return {
            "requested": True,
            "created": True,
            "baseline_id": baseline_id,
            "name": baseline_name,
            "currency": str(result.get("currency") or currency or ""),
            "activities": counts.get("activities", 0),
            "replayed": bool(result.get("replayed")),
            "excluded_activity_ids": list(result.get("excluded_activity_ids") or ()),
        }

    def _next_baseline(
        self,
        scope: BackendScope,
        source: ProjectSummary,
        *,
        override: str | None,
    ) -> tuple[str, str]:
        """``<project name> - Bx``, x incremented over what the source already holds."""

        existing = list(self._baselines.list(scope))
        highest = 0
        for baseline in existing:
            name = str(baseline.name or "")
            if not name.startswith(f"{source.name} - B"):
                continue
            suffix = name[len(source.name) + 4 :]
            if suffix.isdigit():
                highest = max(highest, int(suffix))
        index = highest + 1
        name = override or f"{source.name} - B{index}"
        used = {str(baseline.baseline_id) for baseline in existing}
        candidate = f"B{index}"
        offset = 0
        while candidate in used:
            offset += 1
            candidate = f"B{index}.{offset}"
        return candidate, name

    # --------------------------------------------------------------------- writes

    def _apply(
        self,
        plan: MergePlan,
        *,
        session_id: str,
        source_auth: AuthorizationContext,
        record: ScenarioRecord,
        source: ProjectSummary,
        reflection: ProjectSummary,
        applied_run_id: str,
        marked_run_id: str,
        difference: dict[str, Any],
        baseline: dict[str, Any],
        after_merging: str,
        warnings: list[str],
        moment: datetime,
        warning_keys: Sequence[str] = (),
        xer_backup: Mapping[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], ScenarioRecord | None]:
        """One transaction for every write, including the link status.

        When the dialog asked for ``Replace reflection`` (DEC-021) the reflection is
        refreshed from the source *inside this transaction* after the source writes:
        a refresh that fails rolls the whole merge back, so the source is never left
        changed with the reflection still holding its pre-merge copy. When it asked for
        ``Delete reflection`` (DEC-023) the merged reflection project is removed through
        the project lifecycle boundary inside the same transaction, so a failed delete
        also rolls the source writes back.
        """

        if self._transactions is None:
            raise ScenarioError(
                "SCENARIO_MERGE_TRANSACTION_UNAVAILABLE",
                "this composition cannot open one transaction over the source project",
            )
        results: list[dict[str, Any]] = []
        refresh: dict[str, Any] = {}
        deletion: dict[str, Any] = {}
        final_record: ScenarioRecord | None = None
        source_scope = BackendScope(source.tenant_id, source.project_id, source.revision)
        reflection_scope = BackendScope(
            reflection.tenant_id, reflection.project_id, reflection.revision
        )
        try:
            with self._transactions.transaction():
                for op in plan.operations:
                    results.append(self._write(op, source_auth=source_auth))
                # Guarded by the status the link had when this merge started, so two
                # concurrent merges cannot both claim the reflection.
                merged_record = self._scenarios.mark_merged(
                    tenant_id=record.tenant_id,
                    project_id=record.project_id,
                    actor_user_id=source_auth.user_id,
                    merged_at=moment,
                    expected_status=SCENARIO_OPEN,
                )
                if after_merging == AFTER_DELETE:
                    # DEC-023: remove the merged reflection from the register and its
                    # project stores inside this transaction; a failure rolls back the
                    # source writes too. The applied journal row is written afterwards.
                    deletion = dict(
                        self._lifecycle.delete_project(
                            session_id, record.project_id, now=moment
                        )
                    )
                    final_record = merged_record
                elif after_merging == AFTER_REPLACE:
                    # DEC-021: refresh the reflection from the source's post-merge data,
                    # keeping the baselines the reflection already holds, then reopen the
                    # link.
                    refresh = self._refresh_reflection(
                        source_scope=source_scope,
                        reflection_scope=reflection_scope,
                    )
                    self._scenarios.reopen(
                        tenant_id=record.tenant_id,
                        project_id=record.project_id,
                        expected_status=SCENARIO_MERGED,
                    )
        except ScenarioError as exc:
            detail = self._failure_detail(
                plan, exc.code, exc.detail, baseline=baseline, after_merging=after_merging,
                applied_run_id=applied_run_id, marked_run_id=marked_run_id,
                difference=difference,
            )
            log = self._record_failure(
                record=record, source=source, reflection=reflection,
                actor=source_auth.user_id, run_id=marked_run_id, detail=detail,
                moment=moment,
            )
            # p.25 notifies of the log file's location, so the refusal the caller
            # receives names the file instead of leaving the operator to find it.
            exc.with_detail(failure_log=log)
            raise
        except Exception as exc:
            detail = self._failure_detail(
                plan, self._translate(exc), {"reason": str(exc)}, baseline=baseline,
                after_merging=after_merging, applied_run_id=applied_run_id,
                marked_run_id=marked_run_id, difference=difference,
            )
            log = self._record_failure(
                record=record, source=source, reflection=reflection,
                actor=source_auth.user_id, run_id=marked_run_id, detail=detail,
                moment=moment,
            )
            raise ScenarioError(
                "SCENARIO_MERGE_APPLY_FAILED",
                "the merge failed and no change was kept in the source project",
            ).with_detail(**detail, failure_log=log) from exc
        self._record_audit(
            tenant_id=record.tenant_id,
            project_id=record.project_id,
            actor_user_id=source_auth.user_id,
            action="scenario.merge.apply",
            detail={
                "source_project_id": source.project_id,
                "run_id": applied_run_id,
                "marked_activity_ids": list(plan.marked),
                "operations": len(results),
                "manual_deletions": len(plan.manual_deletions),
                "baseline_created": bool(baseline.get("created")),
                "after_merging": after_merging,
                "reflection_refreshed": bool(refresh),
                "reflection_deleted": bool(deletion.get("deleted")),
                "xer_backup_created": bool((xer_backup or {}).get("created")),
            },
        )
        merge_id = self._merge_id(record, marked_run_id, results, outcome="applied")
        journal = ScenarioMergeJournal(
            merge_id=merge_id,
            tenant_id=record.tenant_id,
            scenario_project_id=record.project_id,
            source_project_id=source.project_id,
            source_revision_before=source.revision,
            source_revision_after=self._source_revision_after(
                session_id, source, moment=moment
            ),
            reflection_revision=reflection.revision,
            actor_user_id=source_auth.user_id,
            recorded_at=moment,
            outcome="applied",
            run_id=marked_run_id,
            detail=_jsonable(
                self._applied_detail(
                    plan, results, baseline=baseline, after_merging=after_merging,
                    applied_run_id=applied_run_id, marked_run_id=marked_run_id,
                    difference=difference, warnings=warnings,
                    warning_keys=warning_keys, refresh=refresh,
                    xer_backup=_xer_backup_summary(xer_backup),
                    deletion=deletion,
                )
            ),
        )
        try:
            self._scenarios.insert_merge(journal)
        except ScenarioError:
            raise
        except Exception as exc:
            # The writes are committed; hiding that behind a refusal would be worse
            # than reporting that the journal could not be written.
            raise ScenarioError(
                "SCENARIO_MERGE_JOURNAL_WRITE_FAILED",
                "the merge was applied but its journal entry could not be stored",
            ).with_detail(merge_id=merge_id, reason=str(exc)) from exc
        for item in results:
            item["merge_id"] = merge_id
        return results, refresh, deletion, final_record

    def _write(self, op: MergeOperation, *, source_auth: AuthorizationContext) -> dict[str, Any]:
        """Apply one operation through the boundary that owns that table."""

        if op.kind == "activity.create":
            stored = self._activity_api.create(op.payload, auth_context=source_auth)
        elif op.kind == "activity.update":
            stored = self._activity_api.update(
                op.payload, expected_revision=op.expected_revision, auth_context=source_auth
            )
        elif op.kind == "relationship.create":
            stored = self._relationship_api.create(op.payload, auth_context=source_auth)
        elif op.kind == "relationship.update":
            stored = self._relationship_api.update(
                op.payload, expected_revision=op.expected_revision, auth_context=source_auth
            )
        elif op.kind == "relationship.delete":
            stored = self._relationship_api.delete(
                op.scope,
                op.entity_id,
                expected_revision=op.expected_revision or 0,
                auth_context=source_auth,
            )
        else:  # pragma: no cover - a plan bug, refused rather than half-applied
            raise ScenarioError("SCENARIO_MERGE_OPERATION_UNKNOWN").with_detail(kind=op.kind)
        activity = stored.get("activity") or stored.get("relationship") or {}
        before = op.expected_revision if op.expected_revision is not None else 0
        after = activity.get("record_revision")
        if after is None:
            after = before + 1 if op.kind != "relationship.delete" else None
        return {
            "kind": op.kind,
            "domain": op.domain,
            "entity_id": op.entity_id,
            "activity_id": op.activity_id,
            "fields": list(op.fields),
            "record_revision_before": before,
            "record_revision_after": after,
        }

    def _refresh_reflection(
        self,
        *,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
    ) -> dict[str, Any]:
        """Rebuild the reflection's schedule from the source after the merge (DEC-021).

        Help's ``Replace reflection`` outcome leaves an updated reflection based on the
        source project's current data after the merge, while the new reflection keeps the
        baselines the original reflection held. Refreshing the same reflection project in
        place keeps those baselines and the reflection's identity intact, and rebuilds
        what a fresh reflection copy would hold: its WBS elements, milestones, activities
        and logic links come from the source's state after the merge, while the baselines
        the reflection already holds are left untouched. Only the domains the reflection
        copy owns are refreshed; the copy never carries resource, cost, document or issue
        rows, so nothing there is invented.

        The caller runs this inside the merge's single transaction: a failure rolls the
        source writes back with it, and :meth:`ScenarioRepository.reopen` puts the link
        back to open only after every row landed.
        """

        relationships_removed = 0
        for relationship in self._relationships.list(reflection_scope):
            self._relationships.delete(
                reflection_scope,
                relationship.relationship_id,
                expected_revision=relationship.record_revision,
            )
            relationships_removed += 1
        activities_removed = 0
        for activity in self._activities.list(reflection_scope):
            self._activities.delete(
                reflection_scope,
                activity.activity_id,
                expected_revision=activity.record_revision,
            )
            activities_removed += 1

        reflection_nodes = self._wbs.list(reflection_scope)
        reflection_root = _project_root(reflection_nodes)
        if reflection_root is None:
            raise ScenarioError(
                "SCENARIO_REFLECTION_ROOT_MISSING",
                "the reflection project has no WBS root to refresh",
            )
        by_id = {node.wbs_id: node for node in reflection_nodes}

        def _depth(node: Any) -> int:
            depth = 0
            seen: set[str] = set()
            current = node
            while current.parent_kind is WBSParentKind.WBS and current.parent_wbs_id:
                if current.wbs_id in seen:
                    break
                seen.add(current.wbs_id)
                parent = by_id.get(current.parent_wbs_id)
                if parent is None:
                    break
                depth += 1
                current = parent
            return depth

        removable = [
            node for node in reflection_nodes if node.wbs_id != reflection_root.wbs_id
        ]
        removable.sort(key=lambda node: (-_depth(node), node.wbs_id))
        wbs_removed = 0
        for node in removable:
            self._wbs.delete(
                reflection_scope,
                node.wbs_id,
                expected_revision=node.record_revision,
            )
            wbs_removed += 1

        source_nodes = _hierarchical_order(self._wbs.list(source_scope))
        source_root = _project_root(source_nodes)
        wbs_map: dict[str, str] = {}
        if source_root is not None:
            wbs_map[source_root.wbs_id] = reflection_root.wbs_id
        wbs_copied = 0
        milestones_copied = 0
        for node in source_nodes:
            if node.parent_kind is WBSParentKind.PROJECT:
                continue
            parent_id = wbs_map.get(node.parent_wbs_id or "", node.parent_wbs_id or "")
            if not parent_id:
                raise ScenarioError(
                    "SCENARIO_WBS_HIERARCHY_UNRESOLVED",
                    f"{node.wbs_id} has no parent and is not the project root",
                )
            wbs_map[node.wbs_id] = node.wbs_id
            self._wbs.save(
                replace(
                    node,
                    scope=reflection_scope,
                    parent_kind=WBSParentKind.WBS,
                    parent_wbs_id=parent_id,
                    record_revision=0,
                ),
                expected_revision=0,
            )
            wbs_copied += 1
            milestone_rows = tuple(
                replace(milestone, scope=reflection_scope, record_revision=0)
                for milestone in self._wbs.list_milestones(source_scope, node.wbs_id)
            )
            if milestone_rows:
                self._wbs.replace_milestones(
                    reflection_scope, node.wbs_id, milestone_rows, expected_revision=1
                )
                milestones_copied += len(milestone_rows)

        activities_copied = 0
        for activity in self._activities.list(source_scope):
            wbs_id = activity.wbs_id
            self._activities.save(
                replace(
                    activity,
                    scope=reflection_scope,
                    wbs_id=wbs_map.get(wbs_id or "", wbs_id) if wbs_id else None,
                    record_revision=0,
                ),
                expected_revision=0,
            )
            activities_copied += 1

        relationships_copied = 0
        for relationship in self._relationships.list(source_scope):
            self._relationships.save(
                replace(relationship, scope=reflection_scope, record_revision=0),
                expected_revision=0,
            )
            relationships_copied += 1

        baselines_preserved = len(self._baselines.list(reflection_scope))
        return {
            "performed": True,
            "reflection_project_id": reflection_scope.project_id,
            "relationships_removed": relationships_removed,
            "activities_removed": activities_removed,
            "wbs_elements_removed": wbs_removed,
            "wbs_elements_copied": wbs_copied,
            "milestones_copied": milestones_copied,
            "activities_copied": activities_copied,
            "relationships_copied": relationships_copied,
            "baselines_preserved": baselines_preserved,
        }

    def _source_revision_after(
        self, session_id: str, source: ProjectSummary, *, moment: datetime
    ) -> int | None:
        """Re-read the source's revision after the commit, instead of asserting it.

        Schedule writes do not move ``project_revision`` in this repository (DEC-001),
        so the honest journal value is whatever the store says afterwards — usually the
        same number, and recording the read is what turns that into evidence.
        """

        try:
            summary = self._lifecycle.get_project(session_id, source.project_id, now=moment)
        except Exception:
            return None
        return summary.revision

    # -------------------------------------------------------------------- journal

    def _applied_detail(
        self,
        plan: MergePlan,
        results: list[dict[str, Any]],
        *,
        baseline: dict[str, Any],
        after_merging: str,
        applied_run_id: str,
        marked_run_id: str,
        difference: dict[str, Any],
        warnings: list[str],
        warning_keys: Sequence[str] = (),
        refresh: Mapping[str, Any] | None = None,
        xer_backup: Mapping[str, Any] | None = None,
        deletion: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Keep, Delete and Replace are the After merging outcomes (DEC-021, DEC-023;
        # G57535-02 p.22).
        return {
            "contract_version": MERGE_SERVICE_VERSION,
            "run_id": marked_run_id,
            "applied_run_id": applied_run_id,
            "difference_hash": difference["run"]["result_hash"],
            "selection": plan.as_dict(),
            "counts": {
                "operations": len(results),
                "activities_created": sum(1 for item in results if item["kind"] == "activity.create"),
                "activities_updated": sum(1 for item in results if item["kind"] == "activity.update"),
                "relationships_created": sum(
                    1 for item in results if item["kind"] == "relationship.create"
                ),
                "relationships_updated": sum(
                    1 for item in results if item["kind"] == "relationship.update"
                ),
                "relationships_deleted": sum(
                    1 for item in results if item["kind"] == "relationship.delete"
                ),
                "not_applied": len(plan.not_applied),
                "manual_deletion_required": len(plan.manual_deletions),
            },
            "records": results,
            "scheduling_fields_applied": list(plan.scheduling_fields),
            "not_applied": list(plan.not_applied),
            "manual_deletion_required": list(plan.manual_deletions),
            "baseline": dict(baseline),
            "xer_backup": dict(xer_backup or {}),
            "after_merging": {
                "requested": after_merging,
                "applied": after_merging,
                **({"reflection_refresh": dict(refresh)} if refresh else {}),
                **({"reflection_deletion": dict(deletion)} if deletion else {}),
            },
            "coverage": dict(difference["result"].get("coverage") or {}),
            "warnings": list(warnings),
            "warning_keys": list(warning_keys),
            "next_actions": self._next_actions(plan),
            "next_action_keys": self._next_action_keys(plan),
            "atomic": True,
        }

    def _failure_detail(
        self,
        plan: MergePlan,
        code: str,
        detail: Mapping[str, Any],
        *,
        baseline: dict[str, Any],
        after_merging: str,
        applied_run_id: str,
        marked_run_id: str,
        difference: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "contract_version": MERGE_SERVICE_VERSION,
            "run_id": marked_run_id,
            "applied_run_id": applied_run_id,
            "difference_hash": difference["run"]["result_hash"],
            "selection": plan.as_dict(),
            "planned_operations": [item.kind for item in plan.operations],
            "baseline": dict(baseline),
            "after_merging": {"requested": after_merging, "applied": "none"},
            "failure": {"code": code, "detail": _jsonable(dict(detail))},
            "source_changed": False,
            "atomic": True,
        }

    def _record_failure(
        self,
        *,
        record: ScenarioRecord,
        source: ProjectSummary,
        reflection: ProjectSummary,
        actor: str,
        run_id: str,
        detail: Mapping[str, Any],
        moment: datetime,
    ) -> dict[str, Any]:
        """Journal a rolled-back attempt, write p.25's log, then let the caller see it.

        Written outside the failed transaction so it survives the rollback; the source
        itself keeps no partial change.
        """

        merge_id = self._merge_id(record, run_id, list(detail["planned_operations"]), outcome="failed")
        try:
            self._scenarios.insert_merge(
                ScenarioMergeJournal(
                    merge_id=merge_id,
                    tenant_id=record.tenant_id,
                    scenario_project_id=record.project_id,
                    source_project_id=source.project_id,
                    source_revision_before=source.revision,
                    source_revision_after=source.revision,
                    reflection_revision=reflection.revision,
                    actor_user_id=actor,
                    recorded_at=moment,
                    outcome="failed",
                    run_id=run_id,
                    detail=detail,
                )
            )
            detail_journal_id = merge_id
        except Exception:
            # A journal that cannot be written must not replace the failure the user
            # needs to see; the audit event below still records it.
            detail_journal_id = ""
        self._record_audit(
            tenant_id=record.tenant_id,
            project_id=record.project_id,
            actor_user_id=actor,
            action="scenario.merge.failed",
            detail={
                "merge_id": detail_journal_id,
                "source_project_id": source.project_id,
                "run_id": run_id,
                "reason": detail.get("failure", {}),
            },
        )
        # The journal answers "what was attempted"; p.25 promises the operator a file
        # they can open. Both are written, and neither one is allowed to hide the
        # failure: a log that cannot be written is reported inside its own descriptor.
        return self._write_failure_log(
            record=record,
            source=source,
            reflection=reflection,
            actor=actor,
            run_id=run_id,
            merge_id=detail_journal_id or merge_id,
            detail=detail,
            moment=moment,
        )

    def _write_failure_log(
        self,
        *,
        record: ScenarioRecord,
        source: ProjectSummary,
        reflection: ProjectSummary,
        actor: str,
        run_id: str,
        merge_id: str,
        detail: Mapping[str, Any],
        moment: datetime,
    ) -> dict[str, Any]:
        """Append the failed attempt to ``prmReflectionMerge.log`` (G57535-02 p.25).

        The Help names one file in the temporary directory rather than one file per
        attempt, so sections append and the newest failure is the last one. The
        descriptor is returned to the caller because p.25 also requires *notifying of
        the log file's location* — the dialog cannot say where it is unless the service
        hands the path back.
        """

        directory = self._merge_log_dir or tempfile.gettempdir()
        # The separator set is hoisted out of the f-string: a backslash inside a
        # replacement field is a SyntaxError before 3.12, which is the 3.11 CI leg.
        base = directory.rstrip("/\\")
        path = f"{base}/{MERGE_FAILURE_LOG_NAME}"
        failure = dict(detail.get("failure") or {})
        selection = dict(detail.get("selection") or {})
        operations = [str(item) for item in detail.get("planned_operations") or ()]
        section = "\n".join(
            (
                "=" * 78,
                f"prmReflectionMerge.log - reflection merge failure (G57535-02 p.25)",
                f"written_at: {moment.isoformat()}",
                f"tenant_id: {record.tenant_id}",
                f"reflection_project_id: {reflection.project_id}",
                f"source_project_id: {source.project_id}",
                f"actor_user_id: {actor}",
                f"merge_id: {merge_id}",
                f"run_id: {run_id}",
                f"difference_hash: {detail.get('difference_hash', '')}",
                f"failure_code: {failure.get('code', '')}",
                f"failure_detail: {_jsonable(dict(failure.get('detail') or {}))}",
                f"source_changed: {detail.get('source_changed', False)} "
                "(the transaction rolled back, so no change was kept)",
                f"planned_operations: {len(operations)} -> {', '.join(operations)}",
                f"selection: {selection.get('selection_mode', '')} "
                f"marked={len(list(selection.get('marked_activity_ids') or ()))} "
                f"not_applied={len(list(selection.get('not_applied') or ()))}",
                f"baseline: requested={dict(detail.get('baseline') or {}).get('requested', False)} "
                f"created={dict(detail.get('baseline') or {}).get('created', False)} "
                f"reason={dict(detail.get('baseline') or {}).get('reason', '')}",
                f"after_merging: {dict(detail.get('after_merging') or {})}",
                "",
            )
        )
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(section)
        except OSError as exc:
            # An unwritable temp area is reported, never invented: the failure the user
            # must see is the merge, and the dialog still names the attempted path.
            return {
                "name": MERGE_FAILURE_LOG_NAME,
                "path": path,
                "written": False,
                "reason": f"{type(exc).__name__}: {exc.strerror or exc}",
            }
        return {"name": MERGE_FAILURE_LOG_NAME, "path": path, "written": True, "reason": ""}

    @staticmethod
    def _merge_id(
        record: ScenarioRecord, run_id: str, evidence: Iterable[Any], *, outcome: str
    ) -> str:
        digest = payload_digest(
            {
                "scenario": record.project_id,
                "run_id": run_id,
                "evidence": [str(item) for item in evidence],
                "outcome": outcome,
            }
        )
        return f"merge-{record.tenant_id}-{record.project_id}-{digest[:16]}"

    # -------------------------------------------------------------------- helpers

    def _root_alias(self, source_scope: BackendScope, reflection_scope: BackendScope) -> dict[str, str]:
        """Fold the reflection's project-root element onto the source's.

        The copy gives the root its own id (p.19), so the same activity slot has two
        ids. ``scenario_diff`` hides that from the grid with the same rule; the merge
        must undo it before storing a ``wbs_id``, or it would write an id the source
        does not own.
        """

        source_root = _project_root(self._wbs.list(source_scope))
        reflection_root = _project_root(self._wbs.list(reflection_scope))
        if source_root is None or reflection_root is None:
            return {}
        if source_root.wbs_id == reflection_root.wbs_id:
            return {}
        return {reflection_root.wbs_id: source_root.wbs_id}

    @staticmethod
    def _alias_wbs(wbs_id: str | None, alias: Mapping[str, str]) -> str | None:
        if wbs_id is None:
            return None
        return alias.get(wbs_id, wbs_id)

    def _guard_stale_run(
        self,
        *,
        requested_run_id: str | None,
        stored_run: Any,
        fresh: dict[str, Any],
        record: ScenarioRecord,
    ) -> tuple[str, str]:
        """Refuse to apply a grid the source and reflection no longer agree to.

        CMP-01 §167 forbids silently re-running a saved run; here the saved run is what
        the user marked, so it stays the journal's reference while the freshly computed
        run — which must render the same grid — is recorded as what was applied.
        """

        fresh_run = fresh["run"]
        applied = str(fresh_run["run_id"])
        if requested_run_id is None:
            return applied, applied
        if stored_run is None:
            raise ScenarioError("SCENARIO_RUN_NOT_FOUND", requested_run_id).with_detail(
                tenant_id=record.tenant_id, scenario_project_id=record.project_id
            )
        if stored_run.kind != RUN_DIFFERENCE:
            raise ScenarioError("SCENARIO_RUN_KIND_INVALID", requested_run_id).with_detail(
                kind=stored_run.kind
            )
        current = {
            "base": fresh["result"]["sources"]["reference"]["revision"],
            "target": fresh["result"]["sources"]["compared"]["revision"],
        }
        stale: list[str] = []
        if stored_run.base_revision != current["base"]:
            stale.append(
                f"source revision {stored_run.base_revision} is now {current['base']}"
            )
        if stored_run.target_revision != current["target"]:
            stale.append(
                f"reflection revision {stored_run.target_revision} is now "
                f"{current['target']}"
            )
        stored_rows = (stored_run.payload or {}).get("differences") or []
        if _grid_fingerprint(stored_rows) != _grid_fingerprint(
            fresh["result"]["differences"]
        ):
            stale.append("the difference grid itself is no longer the stored one")
        if stale:
            raise ScenarioError(
                "SCENARIO_RUN_STALE",
                "the stored difference run no longer describes the two projects",
            ).with_detail(
                run_id=requested_run_id,
                reasons=tuple(stale),
                recomputed_run_id=applied,
            )
        return str(requested_run_id), applied

    def _reject_unsupported_options(self, options: Mapping[str, Any]) -> None:
        for key, value in options.items():
            if not value:
                continue
            if key in UNSUPPORTED_MERGE_OPTIONS:
                raise ScenarioError(
                    "SCENARIO_OPTION_UNSUPPORTED",
                    f"{key} cannot be honoured by this merge",
                ).with_detail(option=key, reason=UNSUPPORTED_MERGE_OPTIONS[key])
            if key in SUPPORTED_MERGE_OPTIONS:
                continue
            raise ScenarioError("SCENARIO_OPTION_UNKNOWN").with_detail(option=key)

    @staticmethod
    def _after_merging(options: Mapping[str, Any]) -> str:
        value = options.get("after_merging", AFTER_KEEP)
        if not isinstance(value, str) or value not in AFTER_MERGING_VALUES:
            raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                option="after_merging", received=repr(value), expected=AFTER_MERGING_VALUES
            )
        return value

    def _already_merged(self, record: ScenarioRecord) -> ScenarioError:
        return ScenarioError(
            "SCENARIO_ALREADY_MERGED",
            "this reflection has already been merged into its source project",
        ).with_detail(
            status=record.status,
            merged_at=None if record.merged_at is None else record.merged_at.isoformat(),
            merged_by=record.merged_by,
        )

    def _translate(self, exc: Exception) -> str:
        """Name the boundary that refused, so the journal is not just a stack string."""

        from .activity_master_repository import ActivityPersistenceError
        from .relationship_master_repository import RelationshipPersistenceError

        if isinstance(exc, ActivityPersistenceError):
            return "SCENARIO_MERGE_ACTIVITY_WRITE_REJECTED"
        if isinstance(exc, RelationshipPersistenceError):
            return "SCENARIO_MERGE_RELATIONSHIP_WRITE_REJECTED"
        if exc.__class__.__name__ == "ProjectCheckoutConflict":
            return "SCENARIO_SOURCE_CHECKED_OUT"
        if exc.__class__.__name__ == "AuthorizationError":
            return "SCENARIO_MERGE_WRITE_DENIED"
        return "SCENARIO_MERGE_APPLY_FAILED"

    def _warning_pairs(
        self,
        plan: MergePlan,
        *,
        baseline: Mapping[str, Any],
        dry_run: bool = False,
    ) -> list[tuple[str, str]]:
        """(id, sentence) for every note this merge owes, in the order it says them.

        One list for both halves on purpose: keys derived from a second pass over the
        conditions could fall out of step with the sentences they label, and the pairing
        is the only thing the dialog's fallback relies on.
        """
        notes: list[tuple[str, str]] = []
        # A preview that names the baseline it would capture already carries the
        # rollback the warning asks for; only an unmarked box is a real gap.
        covered = bool(baseline.get("created") or baseline.get("would_create"))
        removed = "would be" if dry_run else "were"
        deleted = [op for op in plan.operations if op.kind == "relationship.delete"]
        if deleted and not covered:
            # DEC-001: the engine cannot tell "deleted from the reflection" from "added
            # to the source afterwards", and a relationship removal is not on Help p.113's
            # protected list, so the removal is applied — the baseline is what makes it
            # reversible, and saying so is the least this service can do.
            notes.append((
                RELATIONSHIP_REMOVAL_WARNING,
                f"{len(deleted)} source relationship(s) {removed} removed by this merge. "
                "The engine cannot distinguish a reflection deletion from a source "
                "addition made after the reflection was created (DEC-001); mark the Prior "
                "to merging baseline to make the removal reversible.",
            ))
        if plan.manual_deletions:
            notes.append((
                MANUAL_DELETION_WARNING,
                "Records listed under manual_deletion_required still exist in the source "
                "project: a merge does not delete them (G57535-02 p.113).",
            ))
        if not covered:
            notes.append((
                NO_PRIOR_BASELINE_WARNING,
                "No prior-to-merge baseline is marked, so this merge would have no "
                "rollback copy in the source project (G57535-02 p.22)."
                if dry_run
                else "No prior-to-merge baseline was created, so this merge has no "
                "rollback copy in the source project (G57535-02 p.22).",
            ))
        if plan.scheduling_fields:
            notes.append((
                SCHEDULING_FIELDS_WARNING,
                "Scheduling related date fields are not shown in the preview but "
                + ("would be" if dry_run else "were")
                + " updated by the merge (G57535-02 p.25): "
                + ", ".join(plan.scheduling_fields),
            ))
        return notes

    def _warnings(
        self,
        plan: MergePlan,
        *,
        baseline: Mapping[str, Any],
        dry_run: bool = False,
    ) -> list[str]:
        """The sentences alone — what the journal stores and what an old client prints.

        Kept as the public shape of the answer so a reader of the run record sees the same
        English text the operator's own language would carry (DEC-008).
        """
        return [text for _key, text in self._warning_pairs(plan, baseline=baseline, dry_run=dry_run)]

    @staticmethod
    def _next_actions(plan: MergePlan) -> list[str]:
        """What the operator is told to do once the merge is applied.

        p.23 of 61, the first Note under "Merge the changes": "We suggest opening and
        scheduling the source project after merging changes into it" (corpus
        15576-15577, sheet footer `Page 23 of 61` at 15610). The citation read p.22
        until SC-18 measured it: p.22's body is the After-merging check boxes
        (15540-15547, footer at 15554) and never mentions scheduling.
        """
        actions = [
            "Open and schedule the source project after merging changes "
            "(G57535-02 p.23)."
        ]
        if plan.manual_deletions:
            actions.append(
                "Delete the listed records from the source project manually; a merge "
                "leaves them in place (G57535-02 p.113)."
            )
        return actions

    @staticmethod
    def _next_action_keys(plan: MergePlan) -> list[str]:
        """The ids of :meth:`_next_actions`, same order, same length.

        The sentences are English because they are journalled; the ids are what lets
        the interface answer in the reader's language (DEC-008).
        """
        keys = [OPEN_AND_SCHEDULE_SOURCE_ACTION]
        if plan.manual_deletions:
            keys.append(DELETE_LISTED_RECORDS_ACTION)
        return keys

    def _response(
        self,
        *,
        record: ScenarioRecord,
        source: ProjectSummary,
        reflection: ProjectSummary,
        plan: MergePlan,
        operations: list[dict[str, Any]],
        baseline: dict[str, Any],
        after_merging: str,
        warnings: list[str],
        difference: dict[str, Any],
        applied_run_id: str,
        marked_run_id: str,
        rows: Sequence[Mapping[str, Any]] = (),
        dry_run: bool = False,
        warning_keys: Sequence[str] = (),
        refresh: Mapping[str, Any] | None = None,
        xer_backup: Mapping[str, Any] | None = None,
        deletion: Mapping[str, Any] | None = None,
        final_record: ScenarioRecord | None = None,
    ) -> dict[str, Any]:
        stored = self._scenarios.get(record.tenant_id, record.project_id)
        merge_id = operations[0]["merge_id"] if operations else ""
        return {
            "contract_version": MERGE_SERVICE_VERSION,
            "kind": "scenario_merge",
            "merge_id": merge_id,
            "outcome": "preview" if dry_run else "applied",
            "dry_run": dry_run,
            "applied": not dry_run,
            "run_id": marked_run_id,
            "applied_run_id": applied_run_id,
            "scenario": (stored or final_record or record).as_dict(),
            "source": {
                "project_id": source.project_id,
                "revision": source.revision,
                "status": source.status,
            },
            "reflection": {
                "project_id": reflection.project_id,
                "revision": reflection.revision,
                "status": reflection.status,
            },
            "grid": self._grid(rows, plan),
            "selection": plan.as_dict(),
            "counts": {
                "operations": len(operations),
                # The plan's own operations, so a preview reports the same numbers the
                # apply writes (one record per planned operation, or nothing at all).
                "activities_created": sum(1 for op in plan.operations if op.kind == "activity.create"),
                "activities_updated": sum(1 for op in plan.operations if op.kind == "activity.update"),
                "relationships_created": sum(
                    1 for op in plan.operations if op.kind == "relationship.create"
                ),
                "relationships_updated": sum(
                    1 for op in plan.operations if op.kind == "relationship.update"
                ),
                "relationships_deleted": sum(
                    1 for op in plan.operations if op.kind == "relationship.delete"
                ),
                "not_applied": len(plan.not_applied),
                "manual_deletion_required": len(plan.manual_deletions),
            },
            "records": operations,
            "planned_operations": [
                op.as_dict(before=None, after=None) for op in plan.operations
            ],
            "scheduling_fields_applied": list(plan.scheduling_fields),
            "not_applied": list(plan.not_applied),
            "manual_deletion_required": list(plan.manual_deletions),
            "baseline": baseline,
            "xer_backup": dict(
                xer_backup
                or {
                    "requested": False,
                    "created": False,
                    "would_create": False,
                }
            ),
            "after_merging": {
                "requested": after_merging,
                "applied": "none" if dry_run else after_merging,
                **({"reflection_refresh": dict(refresh)} if refresh else {}),
                **({"reflection_deletion": dict(deletion)} if deletion else {}),
            },
            "coverage": dict(difference["result"].get("coverage") or {}),
            "warnings": warnings,
            "warning_keys": list(warning_keys),
            "next_actions": self._next_actions(plan),
            "next_action_keys": self._next_action_keys(plan),
            # "atomic" describes the apply this response reports: a preview states what
            # one transaction would do, an applied response states what it did.
            "atomic": True,
            "writes": 0 if dry_run else len(operations),
        }

    @staticmethod
    def _grid(
        rows: Sequence[Mapping[str, Any]], plan: MergePlan
    ) -> list[dict[str, Any]]:
        """The dialog's own lines: Status / Field / before / after / Merge.

        One line per changed field, tagged with the band it belongs to and whether this
        plan applies it, so the grid never shows a tick that has no write behind it
        (G57535-02 printed p.112-113; CMP-01 §29 asks the same disclosure in the report).

        Three of the four statuses p.113 of 187 names describe a whole record rather than a
        field -- *Added* (“Added: Indicates the field and its corresponding value is present in
        the reflection, but not in the source project”), *Not in Reflection*, *Duplicate
        Record* -- and ``scenario_diff``
        gives those rows no field details at all, so the field loop alone could never show
        them: the dialog would only ever speak Updated fields while the plan created, deleted
        and refused records the user could not see. Such a row gets one line for the record
        itself, with the status, the checkbox the plan can honour and the refusal sentence
        beside it. A row that *does* carry details and hides them all -- the scheduling
        dates of p.25 at 15698-15699, DEC-009 -- stays out of the grid, which is what that ruling asks for.
        """

        reasons: dict[tuple[str, str], str] = {}
        for item in list(plan.not_applied) + list(plan.manual_deletions):
            reasons[(str(item["domain"]), str(item["entity_id"]))] = str(item["reason"])
        applied: dict[tuple[str, str], str] = {
            (op.domain, op.entity_id): op.kind for op in plan.operations
        }
        marked = set(plan.marked)
        grid: list[dict[str, Any]] = []
        for row in rows:
            key = (str(row["domain"]), str(row["entity_id"]))
            activity_id = str(row.get("activity_id") or "")
            selectable = bool(row["merge_selectable"])
            will_apply = key in applied
            reason = reasons.get(key)
            # An empty ``fields`` tuple means the row *is* the change (added, removed,
            # duplicated); it gets one line of its own. Hidden details are filtered below.
            details = row["fields"] or [_record_detail(row)]
            for detail in details:
                if not detail.get("shown", True):
                    # p.25: "Scheduling related date fields are not shown in the preview
                    # but may be updated upon merging changes" — the grid stays silent and
                    # the apply lists them in ``scheduling_fields_applied`` (DEC-009).
                    continue
                grid.append(
                    {
                        "domain": row["domain"],
                        "subject_area": row.get("subject_area", ""),
                        "band": row.get("title", ""),
                        "activity_id": activity_id,
                        "entity_id": row["entity_id"],
                        "status": row.get("help_status") or row["status"],
                        "classification": row.get("classification", ""),
                        "field": detail["field"],
                        "label": detail.get("label", detail["field"]),
                        "value_before_merging": detail["value_before_merging"],
                        "value_after_merging": detail["value_after_merging"],
                        "merge_selectable": selectable,
                        "marked": selectable and activity_id in marked,
                        "will_apply": will_apply,
                        "operation": applied.get(key, ""),
                        "not_applied_reason": reason or "",
                    }
                )
        return grid

    def _journal_dict(self, journal: ScenarioMergeJournal) -> dict[str, Any]:
        return {
            "merge_id": journal.merge_id,
            "tenant_id": journal.tenant_id,
            "scenario_project_id": journal.scenario_project_id,
            "source_project_id": journal.source_project_id,
            "source_revision_before": journal.source_revision_before,
            "source_revision_after": journal.source_revision_after,
            "reflection_revision": journal.reflection_revision,
            "actor_user_id": journal.actor_user_id,
            "recorded_at": journal.recorded_at.isoformat(),
            "outcome": journal.outcome,
            "run_id": journal.run_id,
            "detail": dict(journal.detail),
        }

    def _now(self, now: datetime | None) -> datetime:
        moment = self._clock() if now is None else now
        if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
            raise ScenarioError("SCENARIO_CLOCK_MUST_BE_TIMEZONE_AWARE")
        return moment

    def _readable(self, session_id: str, project_id: str, *, now: datetime) -> ProjectSummary:
        try:
            return self._lifecycle.get_project(session_id, project_id, now=now)
        except ScenarioError:
            raise
        except Exception as exc:
            raise ScenarioError(str(exc)) from exc

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        action: str,
        detail: Mapping[str, Any],
    ) -> None:
        if self._audit is None:
            return
        try:
            self._audit.record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind="scenario_merge",
                entity_id=project_id,
                detail=dict(detail),
            )
        except Exception:
            return


RECORD_FIELD = "record"


def _record_detail(row: Mapping[str, Any]) -> dict[str, Any]:
    """The grid's line for a difference row that describes a whole record.

    ``scenario_diff`` gives an Added, Not-in-Reflection or Duplicate Record row no field
    differences -- the record itself is the change -- so the before/after columns carry the
    record's own title on the side it exists: after merging for an addition, before merging
    for a record the reflection no longer has, and on both sides for a duplicate, which is
    precisely the state Help p.25 at 15689-15691 says a merge leaves to the user. The Merge
    column comes from the row's own ``merge_selectable``, so a duplicate stays unmarkable (DEC-005).
    """

    title = str(row.get("title") or row.get("entity_id") or "")
    status = str(row.get("status") or "")
    if status == STATUS_ADDED:
        before, after = "", title
    elif status == STATUS_NOT_IN_REFLECTION:
        before, after = title, ""
    else:
        before, after = title, title
    return {
        "field": RECORD_FIELD,
        "label": RECORD_FIELD,
        "value_before_merging": before,
        "value_after_merging": after,
        "shown": True,
    }


def _grid_fingerprint(rows: Sequence[Mapping[str, Any]]) -> tuple[tuple[Any, ...], ...]:
    """The grid as the user saw it: statuses and displayed values, nothing else.

    ``scenario_diff`` stamps ``captured_at`` into every payload, so two runs of the
    same data never share a digest. Comparing the rendered grid is what actually
    answers "is this the difference set that was marked".
    """

    return tuple(
        sorted(
            (
                str(row.get("domain", "")),
                str(row.get("entity_id", "")),
                str(row.get("status", "")),
                tuple(
                    sorted(
                        (
                            str(detail.get("field", "")),
                            str(detail.get("value_before_merging", "")),
                            str(detail.get("value_after_merging", "")),
                            bool(detail.get("shown", True)),
                        )
                        for detail in (row.get("fields") or ())
                    )
                ),
            )
            for row in rows
        )
    )


def _jsonable(value: Any) -> Any:
    """Keep a journal detail storable by ``canonical_json`` without losing text."""

    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


__all__ = [
    "AFTER_DELETE",
    "AFTER_KEEP",
    "AFTER_MERGING_VALUES",
    "AFTER_REPLACE",
    "MANUAL_DELETION_REASON",
    "MERGE_SERVICE_VERSION",
    "NON_DELETABLE_DOMAINS",
    "MergeOperation",
    "MergePlan",
    "ScenarioMergeService",
]
