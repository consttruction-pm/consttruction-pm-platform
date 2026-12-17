"""Difference runs for a reflection: the Preview Changes to Project grid.

Two authorities shape this module.

* The product procedure. Help G57535-02 *Printing a reflection difference
  report* / *Preview changes to be merged* (printed p.20-21 of 61, “The Preview Changes to
  Project dialog box provides a print function that allows you to print a report that lists
  the differences between the reflection and the source project.”) and the *Preview Changes
  to Project dialog box* reference (printed p.113 of 187, “Subject Area: Shows all changes
  made to the project by table (activity, codes, documents, issues, etc).”)
  define the grid: **Group Changes By** Activity (default) or Subject Area, a
  **Merge** column of checkboxes that only appears in the Activity grouping,
  and rows carrying **Status**, **Field**, **Value before merging** (the source)
  and **Value after merging** (the reflection). Status has exactly four
  documented values — *Added*, *Updated*, *Not in Reflection* and *Duplicate
  Record* — and the FAQ adds that "Scheduling related date fields are not shown
  in the preview but may be updated upon merging changes" (p.25).
* The registered requirement. ``docs/architecture/PROJECT_COMPARISON_AND_
  VARIANCE_ANALYSIS.md`` (CMP-01, the CUBI-003 comparison need) demands
  immutable revision-bound snapshots (§2, §4), deterministic results (§27),
  explicit added/removed/changed/moved/renamed/ambiguous/incomparable
  classification (§5, §226), typed field values (§123) and a read-only
  operation that changes neither side (§217, §29).

Where the two overlap, Help wins for what the user sees: the row-level
``status`` is one of the four documented values, and the richer CMP-01
vocabulary is carried per field as ``classification`` instead of inventing new
grid statuses. Fields that CMP-01 requires but this release does not compare —
resources, costs, documents, risks, UDFs, calendars — are listed in
``coverage.not_compared`` with the reason, because §29 forbids silence about
unsupported data: an absent band must never read as "no changes".

Nothing here writes schedule data. The only write is the immutable
:class:`~construction_pm.scenario_repository.ScenarioRun` record of the result,
which is what lets a saved run be reopened without rerunning it.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping, Sequence

from .activity_master_repository import ActivityMaster, ActivityMasterRepository
from .application.project_lifecycle import ProjectLifecycleService, ProjectSummary
from .backend_p0.models import BackendScope
from .preview.storage import utc_now
from .relationship_master_repository import (
    RelationshipMaster,
    RelationshipMasterRepository,
)
from .scenario_api import ScenarioError, session_of
from .scenario_repository import (
    RUN_DIFFERENCE,
    ScenarioRepository,
    ScenarioRun,
    payload_digest,
)
from .wbs_master_repository import (
    WBSMaster,
    WBSMilestone,
    WBSParentKind,
    WBSMasterRepository,
)


DIFF_SERVICE_VERSION = "scenario-diff.v1"

# The four statuses the Help dialog can display in its Status column.
STATUS_ADDED = "added"
STATUS_UPDATED = "updated"
STATUS_NOT_IN_REFLECTION = "not_in_reflection"
STATUS_DUPLICATE_RECORD = "duplicate_record"

HELP_STATUS_LABEL = {
    STATUS_ADDED: "Added",
    STATUS_UPDATED: "Updated",
    STATUS_NOT_IN_REFLECTION: "Not in Reflection",
    STATUS_DUPLICATE_RECORD: "Duplicate Record",
}

# CMP-01 §5 classifications, carried per field so the grid keeps Help's four
# statuses while the comparison contract stays complete.
CLASS_CHANGED = "changed"
CLASS_MOVED = "moved"
CLASS_RENAMED = "renamed"
CLASS_ADDED = "added"
CLASS_REMOVED = "removed"
CLASS_AMBIGUOUS = "ambiguous"

DOMAIN_PROJECT = "project"
DOMAIN_WBS = "wbs"
DOMAIN_MILESTONES = "wbs_milestones"
DOMAIN_ACTIVITIES = "activities"
DOMAIN_RELATIONSHIPS = "relationships"

COMPARED_DOMAINS = (
    DOMAIN_PROJECT,
    DOMAIN_WBS,
    DOMAIN_MILESTONES,
    DOMAIN_ACTIVITIES,
    DOMAIN_RELATIONSHIPS,
)

# CMP-01 §6.5-§6.8 domains this release does not read. Listing them is the
# difference between an explicit "not compared" and a silent empty band.
NOT_COMPARED_DOMAINS: dict[str, str] = {
    "calendars": "calendar assignments are owned by the calendar surface",
    "constraints": "constraint rows are owned by the constraint surface",
    "resources": "resource assignments are owned by the resource surface",
    "costs": "costs and expenses are owned by the cost surface",
    "documents": "documents are owned by the documents surface",
    # The sheet's subject-area list counts issues as one of the project tables a reflection
    # groups changes by, and the manual-deletion sentence on the same page counts Project
    # Issues among the kinds a merge never removes. Neither read is done here, so the
    # exclusion is stated rather than left as a silent absence from this mapping.
    "issues": "project issues are owned by the issue register surface",
    "risks": (
        # G57535-02 printed p.23, not p.22: the Keep/Delete check boxes are p.22 (corpus
        # 15542, 15544) while the risk sentence sits above the `Page 23 of 61` footer (15610)
        # at corpus 15563-15566, so the answer has to name both halves it gives.
        "the risk register is not merged by a reflection, and the reflection's own risk "
        "record survives only while the reflection is kept (G57535-02 p.23)"
    ),
    "user_defined_fields": "UDF values are owned by the UDF surface",
}

GROUP_BY_ACTIVITY = "activity"
GROUP_BY_SUBJECT_AREA = "subject_area"

# Rows never shown as differences: they carry the scope of the row itself, or
# the optimistic-concurrency counter of the row that holds them.
_VOLUME_FIELDS = frozenset({"scope", "record_revision"})

# Help p.25: “Scheduling related date fields are not shown in the preview but may be
# updated upon merging changes.” — recorded, but not displayed.
# Actual dates are progress data an Activity Owner enters, so they stay visible;
# these are the values a reschedule produces.
_SCHEDULING_DATE_FIELDS = frozenset(
    {"planned_finish", "expected_finish", "remaining_duration", "remaining_start"}
)

FIELD_LABELS: dict[str, str] = {
    "name": "Name",
    "short_name": "Short Name",
    "code": "WBS Code",
    "sequence_number": "Sequence",
    "parent_wbs_id": "Parent WBS",
    "status": "Status",
    "percent_complete_technique": "Percent Complete Technique",
    "milestone_id": "Milestone ID",
    "weight": "Weight",
    "completed": "Completed",
    "duration_value": "Duration",
    "duration_unit": "Duration Unit",
    "duration_type": "Duration Type",
    "original_duration": "Original Duration",
    "percent_complete": "Physical % Complete",
    "percent_complete_type": "Percent Complete Type",
    "activity_type": "Activity Type",
    "status_code": "Status Code",
    "wbs_id": "WBS",
    "cost_account_id": "Cost Account",
    "leveling_priority": "Leveling Priority",
    "actual_start": "Actual Start",
    "actual_finish": "Actual Finish",
    "planned_finish": "Planned Finish",
    "expected_finish": "Expected Finish",
    "remaining_duration": "Remaining Duration",
    "remaining_start": "Remaining Start",
    "predecessor_id": "Predecessor ID",
    "successor_id": "Successor ID",
    "relationship_type": "Relationship Type",
    "lag_value": "Lag",
    "lag_unit": "Lag Unit",
    "description": "Description",
    "start_date": "Start Date",
    "date_system": "Date System",
    "primary_calendar_id": "Primary Calendar",
    "business_domain": "Business Domain",
    "obs_responsible_manager": "Responsible Manager",
    "website_url": "Website",
    "activity_id_prefix": "Activity ID Prefix",
    "activity_id_suffix": "Activity ID Suffix",
    "activity_id_increment": "Activity ID Increment",
    "increment_activity_id": "Increment Activity ID",
    "obs_id": "OBS",
}

# Project Summary columns that belong to the reflection's own identity, so a
# difference in them is the projects being different, not a change to merge.
_PROJECT_VOLUME_FIELDS = frozenset(
    {
        "project_id",
        "tenant_id",
        "revision",
        "settings_revision",
        "user_id",
        "checkout_state",
        "checked_out_by",
        "checked_out_at",
        "status",
        "name",
        "default_cost_account_id",
    }
)


@dataclass(frozen=True)
class FieldDifference:
    """One row of the Help grid: Status, Field, Value before, Value after."""

    name: str
    before: Any
    after: Any
    classification: str = CLASS_CHANGED
    shown: bool = True
    note: str = ""

    @property
    def label(self) -> str:
        return FIELD_LABELS.get(self.name, self.name.replace("_", " ").title())

    def as_dict(self) -> dict[str, Any]:
        return {
            "field": self.name,
            "label": self.label,
            "value_before_merging": _display(self.before),
            "value_after_merging": _display(self.after),
            "before": self.before,
            "after": self.after,
            "classification": self.classification,
            "shown": self.shown,
            "note": self.note,
        }


@dataclass(frozen=True)
class EntityDifference:
    """A changed entity (activity, WBS element, relationship, milestone, project)."""

    domain: str
    entity_id: str
    title: str
    status: str
    fields: tuple[FieldDifference, ...] = ()
    activity_id: str | None = None
    wbs_id: str | None = None
    wbs_code: str = ""
    subject_area: str = ""
    note: str = ""

    @property
    def help_status(self) -> str:
        return HELP_STATUS_LABEL[self.status]

    @property
    def merge_selectable(self) -> bool:
        """Whether the Merge column can carry this row.

        Help p.21 gives check boxes to activity rows (corpus 15492-15493) and p.22
        marks every changed one by default (15508-15509), while p.25 says a duplicate
        record is not resolved by merging, so a project-level row and a collision
        have nothing to mark even though they are still displayed.
        """

        return bool(self.activity_id) and self.status != STATUS_DUPLICATE_RECORD

    @property
    def classification(self) -> str:
        """CMP-01 §5 vocabulary for the row, beside Help's four statuses.

        The grid itself only ever shows Added/Updated/Not in Reflection/Duplicate
        Record, so the richer classification rides on the row instead of becoming a
        fifth status the product does not document.
        """

        if self.status == STATUS_ADDED:
            return CLASS_ADDED
        if self.status == STATUS_NOT_IN_REFLECTION:
            return CLASS_REMOVED
        if self.status == STATUS_DUPLICATE_RECORD:
            # Help p.25: a duplicate is not resolved automatically by a merge, so
            # which record the change belongs to is genuinely undetermined.
            return CLASS_AMBIGUOUS
        names = {item.classification for item in self.fields}
        if CLASS_MOVED in names:
            return CLASS_MOVED
        if CLASS_RENAMED in names:
            return CLASS_RENAMED
        return CLASS_CHANGED

    def as_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "subject_area": self.subject_area,
            "entity_id": self.entity_id,
            "title": self.title,
            "status": self.status,
            "help_status": self.help_status,
            "classification": self.classification,
            "activity_id": self.activity_id,
            "wbs_id": self.wbs_id,
            "wbs_code": self.wbs_code,
            "merge_selectable": self.merge_selectable,
            "note": self.note,
            "fields": tuple(item.as_dict() for item in self.fields),
        }


def _display(value: Any) -> str:
    """Grid text for a typed value. ``None`` renders empty, never "None"."""

    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _typed(value: Any) -> Any:
    """JSON-safe typed value: keeps Decimal/date identity for the API layer."""

    if isinstance(value, Decimal):
        return {"type": "decimal", "value": format(value, "f")}
    if isinstance(value, datetime):
        return {"type": "datetime", "value": value.isoformat()}
    if isinstance(value, date):
        return {"type": "date", "value": value.isoformat()}
    return value


def _compare_records(
    left: Any,
    right: Any,
    *,
    skip: Iterable[str] = (),
) -> tuple[FieldDifference, ...]:
    """Field-for-field difference of two same-typed records.

    Values stay typed (``Decimal``, ``date``, enums) instead of being stringified
    here, because CMP-01 §123 requires typed old/new values and leaves the
    formatting to the presentation layer.
    """

    skip_names = set(_VOLUME_FIELDS) | set(skip)
    differences: list[FieldDifference] = []
    for meta in fields(left):
        if meta.name in skip_names:
            continue
        before = getattr(left, meta.name)
        after = getattr(right, meta.name)
        if before == after:
            continue
        before = _unwrap_enum(before)
        after = _unwrap_enum(after)
        scheduling = meta.name in _SCHEDULING_DATE_FIELDS
        differences.append(
            FieldDifference(
                name=meta.name,
                before=before,
                after=after,
                classification=CLASS_CHANGED,
                shown=not scheduling,
                note=(
                    "scheduling related date field: not shown in the preview, "
                    "updated when changes are merged (G57535-02 p.25)"
                    if scheduling
                    else ""
                ),
            )
        )
    return tuple(differences)


def _unwrap_enum(value: Any) -> Any:
    if hasattr(value, "value"):
        return value.value
    return value


def _duplicates(rows: Sequence[Any], key: Callable[[Any], tuple[str, ...]]) -> dict[str, int]:
    """Count identity-key collisions, which Help reports as Duplicate Record."""

    counts: dict[str, int] = {}
    for row in rows:
        joined = "\x1f".join(key(row))
        counts[joined] = counts.get(joined, 0) + 1
    return {name: total for name, total in counts.items() if total > 1}


@dataclass
class DifferenceResult:
    """Everything the difference report and the merge step need, in one place."""

    tenant_id: str
    source: ProjectSummary
    source_scope: BackendScope
    reflection: ProjectSummary
    reflection_scope: BackendScope
    source_revision_at_creation: int
    differences: tuple[EntityDifference, ...] = ()
    incomparable: tuple[dict[str, str], ...] = ()
    captured_at: datetime = field(default_factory=utc_now)

    @property
    def changed_activity_ids(self) -> tuple[str, ...]:
        """Activities with at least one difference, sorted.

        The Help dialog marks every changed activity by default and lets the
        user clear rows; this is the set the merge step starts from.
        """

        return tuple(
            sorted(
                {
                    item.activity_id
                    for item in self.differences
                    if item.activity_id
                }
            )
        )

    @property
    def source_moved_after_reflection(self) -> bool:
        return self.source_scope.project_revision != self.source_revision_at_creation

    def summary(self) -> dict[str, Any]:
        by_status: dict[str, int] = {}
        by_domain: dict[str, int] = {}
        for item in self.differences:
            by_status[item.status] = by_status.get(item.status, 0) + 1
            by_domain[item.domain] = by_domain.get(item.domain, 0) + 1
        return {
            "rows": len(self.differences),
            "by_status": by_status,
            "by_domain": by_domain,
            "changed_activities": len(self.changed_activity_ids),
            "hidden_scheduling_fields": sum(
                1
                for item in self.differences
                for detail in item.fields
                if not detail.shown
            ),
            "incomparable": len(self.incomparable),
        }

    def grouped(self, group_by: str) -> tuple[dict[str, Any], ...]:
        """The grid, grouped the way the dialog groups it.

        Activity grouping bands by activity id and carries the Merge column; the
        Subject Area grouping bands by domain and shows the same rows without
        checkboxes, which is why both views must come from one difference set.
        """

        if group_by == GROUP_BY_ACTIVITY:
            bands: dict[str, list[EntityDifference]] = {}
            for item in self.differences:
                bands.setdefault(_activity_band(item), []).append(item)
            return tuple(
                {
                    "group_by": GROUP_BY_ACTIVITY,
                    "band": band,
                    # The band reads as an Activity ID, a WBS code, or the table
                    # name, which is how the dialog labels its banding.
                    "band_label": rows[0].activity_id or rows[0].wbs_code or band,
                    "merge_selectable": any(row.merge_selectable for row in rows),
                    "rows": tuple(row.as_dict() for row in rows),
                }
                for band, rows in sorted(bands.items())
            )
        bands = {}
        for item in self.differences:
            bands.setdefault(item.subject_area or item.domain, []).append(item)
        return tuple(
            {
                "group_by": GROUP_BY_SUBJECT_AREA,
                "band": band,
                "merge_selectable": False,
                "rows": tuple(row.as_dict() for row in rows),
            }
            for band, rows in sorted(bands.items())
        )

    def as_dict(self, group_by: str = GROUP_BY_ACTIVITY) -> dict[str, Any]:
        return {
            "contract_version": DIFF_SERVICE_VERSION,
            "kind": "scenario_difference",
            "sources": {
                "reference": self._side(self.source, self.source_scope, "source"),
                "compared": self._side(
                    self.reflection, self.reflection_scope, "reflection"
                ),
            },
            "provenance": {
                "source_revision_at_creation": self.source_revision_at_creation,
                "source_moved_after_reflection": self.source_moved_after_reflection,
                "captured_at": self.captured_at.isoformat(),
                "group_by_default": GROUP_BY_ACTIVITY,
                "identity_matching": (
                    "copied ids (activity id, wbs id, relationship id); an id "
                    "changed in the reflection is a removal plus an addition, "
                    "matching the documented merge outcome"
                ),
            },
            "coverage": {
                "compared_domains": COMPARED_DOMAINS,
                "not_compared": NOT_COMPARED_DOMAINS,
                "incomparable": self.incomparable,
            },
            "summary": self.summary(),
            "selection": {
                "mode": GROUP_BY_ACTIVITY,
                "default_all_marked": True,
                "marked_activity_ids": self.changed_activity_ids,
            },
            "differences": tuple(item.as_dict() for item in self.differences),
            "groups": self.grouped(group_by),
        }

    @staticmethod
    def _side(project: ProjectSummary, scope: BackendScope, role: str) -> dict[str, Any]:
        return {
            "role": role,
            "tenant_id": project.tenant_id,
            "project_id": project.project_id,
            "name": project.name,
            "revision": scope.project_revision,
            "settings_revision": project.settings_revision,
            "status": project.status,
            # CMP-01 §4: each side keeps its own snapshot identity.
            "source_kind": "live_revision",
        }

    def payload(self, group_by: str = GROUP_BY_ACTIVITY) -> dict[str, Any]:
        """The JSON stored in the immutable run (typed values preserved)."""

        result = self.as_dict(group_by)
        for row in result["differences"]:
            for detail in row["fields"]:
                detail["before"] = _typed(detail["before"])
                detail["after"] = _typed(detail["after"])
        return result


class ScenarioDifferenceService:
    """Reads both sides at their own revisions and produces the difference run."""

    def __init__(
        self,
        *,
        scenarios: ScenarioRepository,
        lifecycle: ProjectLifecycleService,
        wbs: WBSMasterRepository,
        activities: ActivityMasterRepository,
        relationships: RelationshipMasterRepository,
        clock: Callable[[], datetime] = utc_now,
        audit: Any | None = None,
    ) -> None:
        self._scenarios = scenarios
        self._lifecycle = lifecycle
        self._wbs = wbs
        self._activities = activities
        self._relationships = relationships
        self._clock = clock
        self._audit = audit

    # ------------------------------------------------------------------ public

    def compare(
        self,
        session_id: str,
        reflection_project_id: str,
        *,
        group_by: str = GROUP_BY_ACTIVITY,
        persist: bool = True,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Differences between the source project and one of its reflections.

        Both sides are read through the lifecycle service, so CMP-01 §213 ("a
        user must have read permission for both sources") is enforced rather than
        assumed: reading the reflection proves membership, and the source is read
        again at its current revision instead of trusting the stored link.
        """

        if group_by not in (GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA):
            raise ScenarioError("SCENARIO_GROUP_BY_UNKNOWN", group_by).with_detail(
                expected=(GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA)
            )
        moment = now if now is not None else self._clock()
        # Read first, then the link: the lifecycle read is what proves this
        # session may see the reflection at all, and reading the source again
        # (instead of trusting the stored revision) is what proves it may see
        # the source.
        reflection = self._readable(session_id, reflection_project_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        if record is None:
            raise ScenarioError("SCENARIO_NOT_A_REFLECTION", reflection.project_id)
        source = self._readable(session_id, record.source_project_id, now=moment)
        actor = session_of(self._lifecycle, session_id, now=moment).user_id
        if source.tenant_id != record.source_tenant_id:
            # CMP-01 §211: cross-tenant comparison is denied by default.
            raise ScenarioError("SCENARIO_CROSS_TENANT_LINK").with_detail(
                source_tenant_id=record.source_tenant_id,
                reflection_tenant_id=reflection.tenant_id,
            )

        result = self.collect(
            source=source,
            reflection=reflection,
            source_revision_at_creation=record.source_revision,
            captured_at=moment,
        )
        payload = result.payload(group_by)
        digest = payload_digest(payload)
        run_id = f"diff-{record.tenant_id}-{record.project_id}-{digest[:16]}"
        run = ScenarioRun(
            run_id=run_id,
            tenant_id=record.tenant_id,
            scenario_project_id=record.project_id,
            kind=RUN_DIFFERENCE,
            base_project_id=record.source_project_id,
            base_revision=source.revision,
            target_revision=reflection.revision,
            created_by=actor,
            created_at=moment,
            payload=payload,
            result_hash=digest,
        )
        if persist:
            try:
                self._scenarios.insert_run(run)
            except ScenarioError:
                raise
            except Exception as exc:
                raise ScenarioError(
                    "SCENARIO_RUN_WRITE_FAILED",
                    "the difference was computed but the run could not be stored",
                ).with_detail(run_id=run_id, reason=str(exc)) from exc
            self._record_audit(
                tenant_id=record.tenant_id,
                project_id=record.project_id,
                actor_user_id=run.created_by,
                action="scenario.difference.compute",
                detail={
                    "run_id": run_id,
                    "result_hash": digest,
                    "source_project_id": source.project_id,
                    "source_revision": source.revision,
                    "reflection_revision": reflection.revision,
                    **result.summary(),
                },
            )
        stored = run.as_dict() if persist else {"run_id": run_id, "result_hash": digest}
        return {
            "contract_version": DIFF_SERVICE_VERSION,
            "kind": "scenario_difference",
            "run": stored,
            "result": result.as_dict(group_by),
        }

    def collect(
        self,
        *,
        source: ProjectSummary,
        reflection: ProjectSummary,
        source_revision_at_creation: int,
        captured_at: datetime,
    ) -> DifferenceResult:
        """Build the difference rows for two already-authorized project reads.

        Split out from :meth:`compare` so an API caller can diff two revisions
        without a stored link, while :meth:`compare` remains the only path that
        persists a run.
        """

        source_scope = BackendScope(source.tenant_id, source.project_id, source.revision)
        reflection_scope = BackendScope(
            reflection.tenant_id, reflection.project_id, reflection.revision
        )
        rows: list[EntityDifference] = []
        incomparable: list[dict[str, str]] = []

        # Help p.113 gives two causes for a *Not in Reflection* row: “The field has either
        # been deleted from the reflection or the field has been added to the source project
        # after the reflection was created.” This build
        # cannot tell them apart: schedule writes on either side leave
        # ``project_revision`` where it was (pinned in tests/test_scenario_service.py),
        # so the link's revision only says where the copy started. Stating both
        # causes is the truthful form, and the guess the data cannot support is
        # left out rather than invented.
        missing_note = (
            "present in the source only: either the reflection deleted it, or the "
            f"source gained it after revision {source_revision_at_creation} was "
            "copied (G57535-02 p.113)"
        )
        if source.revision != source_revision_at_creation:
            missing_note += (
                f"; the source is now at revision {source.revision}, which is "
                "outside the revision the reflection was created from"
            )

        rows.extend(self._project_rows(source, reflection))
        wbs_rows, wbs_incomparable, wbs_codes, wbs_aliases = self._wbs_rows(
            source_scope, reflection_scope, missing_note
        )
        rows.extend(wbs_rows)
        incomparable.extend(wbs_incomparable)
        rows.extend(
            self._activity_rows(
                source_scope, reflection_scope, wbs_codes, wbs_aliases, missing_note
            )
        )
        relationship_rows, relationship_incomparable = self._relationship_rows(
            source_scope, reflection_scope, missing_note
        )
        rows.extend(relationship_rows)
        incomparable.extend(relationship_incomparable)

        rows.sort(key=lambda item: (item.subject_area, item.entity_id, item.status))
        return DifferenceResult(
            tenant_id=source.tenant_id,
            source=source,
            source_scope=source_scope,
            reflection=reflection,
            reflection_scope=reflection_scope,
            source_revision_at_creation=source_revision_at_creation,
            differences=tuple(rows),
            incomparable=tuple(incomparable),
            captured_at=captured_at,
        )

    def latest_difference(
        self, session_id: str, reflection_project_id: str, *, now: datetime | None = None
    ) -> dict[str, Any] | None:
        """Reopen the stored run instead of silently recomputing it.

        CMP-01 §167: selecting a saved run must show its immutable results and
        must not rerun against newer project revisions.
        """

        moment = now if now is not None else self._clock()
        reflection = self._readable(session_id, reflection_project_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        if record is None:
            raise ScenarioError("SCENARIO_NOT_A_REFLECTION", reflection.project_id)
        run = self._scenarios.latest_run(
            record.tenant_id, record.project_id, kind=RUN_DIFFERENCE
        )
        if run is None:
            return None
        return {
            "contract_version": DIFF_SERVICE_VERSION,
            "kind": "scenario_difference_replay",
            "run": run.as_dict(),
            "result": run.payload,
        }

    # -------------------------------------------------------------- internals

    def _readable(self, session_id: str, project_id: str, *, now: datetime) -> ProjectSummary:
        try:
            return self._lifecycle.get_project(session_id, project_id, now=now)
        except ScenarioError:
            raise
        except Exception as exc:
            raise ScenarioError(str(exc)) from exc

    def _project_rows(
        self, source: ProjectSummary, reflection: ProjectSummary
    ) -> tuple[EntityDifference, ...]:
        """Project Summary metadata, the §6.1 domain of the comparison."""

        # ``name`` is excluded on purpose: the reflection's name is derived from
        # the source at creation ("<source> - Reflection 1"), so it differs on
        # every project and would make a clean reflection look edited — and a
        # merge that honoured it would rename the source to "… - Reflection 1".
        # Every other Project Summary column is copied by the service, so a
        # difference here really is "changes have been made to a project"
        # (G57535-02 p.113 of 187, corpus 33852-33854; the CSH entry itself
        # begins on p.112 at 33836).
        differences = _compare_records(
            source,
            reflection,
            skip=_PROJECT_VOLUME_FIELDS | {"settings_revision", "name"},
        )
        if not differences:
            return ()
        return (
            EntityDifference(
                domain=DOMAIN_PROJECT,
                subject_area="Project",
                entity_id=source.project_id,
                title=f"{source.name} / {reflection.name}",
                status=STATUS_UPDATED,
                fields=differences,
            ),
        )

    def _wbs_rows(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        note: str,
    ) -> tuple[
        tuple[EntityDifference, ...], list[dict[str, str]], dict[str, str], dict[str, str]
    ]:
        """WBS elements and their weighted milestones.

        Both projects own a project-root element whose ids deliberately differ:
        the reflection's root was created with the project and the source's root
        was mapped onto it during the copy. Treating that pair as matched is what
        stops the grid from reporting the whole tree as added and removed, and the
        alias it creates is also handed to the activity bands so an activity that
        still sits under the root is not reported as moved.
        """

        source_nodes = self._wbs.list(source_scope)
        reflection_nodes = self._wbs.list(reflection_scope)
        source_root = _project_root(source_nodes)
        reflection_root = _project_root(reflection_nodes)
        incomparable: list[dict[str, str]] = []
        if source_root is None or reflection_root is None:
            incomparable.append(
                {
                    "domain": DOMAIN_WBS,
                    "reason": "a project root is missing, so the tree cannot be matched",
                }
            )
            return (), incomparable, {}, {}

        root_alias = {source_root.wbs_id: reflection_root.wbs_id}
        source_children = tuple(
            node for node in source_nodes if node.parent_kind is not WBSParentKind.PROJECT
        )
        reflection_children = tuple(
            node
            for node in reflection_nodes
            if node.parent_kind is not WBSParentKind.PROJECT
        )
        source_by_id = _unique_by(source_children, lambda node: node.wbs_id)
        reflection_by_id = _unique_by(reflection_children, lambda node: node.wbs_id)

        # id -> code, for the band labels. The reflection wins for a shared id so
        # a recoded element reads with the code the merge would produce, and both
        # roots resolve so an activity under a root is never labelled blank.
        codes = {source_root.wbs_id: source_root.code}
        codes.update({node.wbs_id: node.code for node in source_children})
        codes.update({node.wbs_id: node.code for node in reflection_children})
        codes[reflection_root.wbs_id] = reflection_root.code

        # id -> "code name", for the moved rows: a parent shown as an internal id
        # is unreadable in a printed difference report.
        titles = dict(codes)
        titles[source_root.wbs_id] = _node_title(source_root)
        titles[reflection_root.wbs_id] = _node_title(reflection_root)
        titles.update(
            {node.wbs_id: _node_title(node) for node in source_children}
        )
        titles.update({node.wbs_id: _node_title(node) for node in reflection_children})

        rows: list[EntityDifference] = []
        # The root pair first: its milestones are real WBS milestone rows even
        # though its own code and name are derived from each project.
        rows.extend(
            self._milestone_rows(
                source_root.wbs_id,
                reflection_root.wbs_id,
                reflection_root.wbs_id,
                source_scope,
                reflection_scope,
                note,
            )
        )
        for wbs_id in sorted(set(source_by_id) | set(reflection_by_id)):
            before = source_by_id.get(wbs_id)
            after = reflection_by_id.get(wbs_id)
            if before is not None and after is None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_WBS,
                        subject_area="WBS",
                        entity_id=wbs_id,
                        title=_node_title(before),
                        status=STATUS_NOT_IN_REFLECTION,
                        wbs_id=wbs_id,
                        wbs_code=before.code,
                        note=note,
                    )
                )
                continue
            if before is None and after is not None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_WBS,
                        subject_area="WBS",
                        entity_id=wbs_id,
                        title=_node_title(after),
                        status=STATUS_ADDED,
                        wbs_id=wbs_id,
                        wbs_code=after.code,
                    )
                )
                continue
            assert before is not None and after is not None
            # ``parent_wbs_id`` is excluded from the generic sweep and compared
            # through the root alias below, because it is the field that carries
            # the *moved* classification and must not fire for the copied root.
            differences = _compare_records(before, after, skip=("code", "name", "parent_wbs_id"))
            before_parent = root_alias.get(before.parent_wbs_id, before.parent_wbs_id)
            if before_parent != after.parent_wbs_id:
                differences += (
                    FieldDifference(
                        name="parent_wbs_id",
                        before=_display(titles.get(before.parent_wbs_id or "")),
                        after=_display(titles.get(after.parent_wbs_id or "")),
                        classification=CLASS_MOVED,
                    ),
                )
            differences += self._identity_rows(before, after, code="code", name_attr="name")
            if differences:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_WBS,
                        subject_area="WBS",
                        entity_id=wbs_id,
                        title=_node_title(after),
                        status=STATUS_UPDATED,
                        fields=differences,
                        wbs_id=wbs_id,
                        wbs_code=after.code,
                    )
                )
            rows.extend(
                self._milestone_rows(
                    wbs_id, wbs_id, wbs_id, source_scope, reflection_scope, note
                )
            )
        return tuple(rows), incomparable, codes, root_alias

    def _milestone_rows(
        self,
        source_wbs_id: str,
        reflection_wbs_id: str,
        label_wbs_id: str,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        note: str,
    ) -> tuple[EntityDifference, ...]:
        """Weighted milestones, edited as a list on the WBS element.

        The element ids come in as a pair because the two project roots are the
        same element under different ids; every other element is its own pair.
        """

        source_rows = self._wbs.list_milestones(source_scope, source_wbs_id)
        reflection_rows = self._wbs.list_milestones(reflection_scope, reflection_wbs_id)
        source_by_id = _unique_by(source_rows, lambda item: item.milestone_id)
        reflection_by_id = _unique_by(reflection_rows, lambda item: item.milestone_id)
        duplicate_ids = sorted(
            set(_duplicates(source_rows, lambda item: (item.milestone_id,)))
            | set(_duplicates(reflection_rows, lambda item: (item.milestone_id,)))
        )
        rows: list[EntityDifference] = []
        for milestone_id in sorted(set(source_by_id) | set(reflection_by_id)):
            before = source_by_id.get(milestone_id)
            after = reflection_by_id.get(milestone_id)
            title = _display((after or before).name)
            if before is not None and after is None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_MILESTONES,
                        subject_area="WBS Milestones",
                        entity_id=f"{label_wbs_id}/{milestone_id}",
                        title=title,
                        status=STATUS_NOT_IN_REFLECTION,
                        wbs_id=label_wbs_id,
                        note=note,
                    )
                )
                continue
            if before is None and after is not None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_MILESTONES,
                        subject_area="WBS Milestones",
                        entity_id=f"{label_wbs_id}/{milestone_id}",
                        title=title,
                        status=STATUS_ADDED,
                        wbs_id=label_wbs_id,
                    )
                )
                continue
            assert before is not None and after is not None
            differences = _compare_records(before, after, skip=("name", "wbs_id")) + self._identity_rows(
                before, after, code=None, name_attr="name"
            )
            if differences:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_MILESTONES,
                        subject_area="WBS Milestones",
                        entity_id=f"{label_wbs_id}/{milestone_id}",
                        title=title,
                        status=STATUS_UPDATED,
                        fields=differences,
                        wbs_id=label_wbs_id,
                    )
                )
        for milestone_id in duplicate_ids:
            rows.append(
                EntityDifference(
                    domain=DOMAIN_MILESTONES,
                    subject_area="WBS Milestones",
                    entity_id=f"{label_wbs_id}/{milestone_id}",
                    title=_display(milestone_id),
                    status=STATUS_DUPLICATE_RECORD,
                    wbs_id=label_wbs_id,
                    note=(
                        "duplicate milestone id: merging will not resolve it "
                        "automatically (G57535-02 p.25)"
                    ),
                )
            )
        return tuple(rows)

    def _activity_rows(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        wbs_codes: Mapping[str, str],
        wbs_aliases: Mapping[str, str],
        note: str,
    ) -> tuple[EntityDifference, ...]:
        """Activity bands, the default grouping of the Help dialog.

        ``wbs_aliases`` folds the source's project root onto the reflection's own
        root so an activity that stayed under the root is not reported as moved,
        and ``wbs_codes`` labels each band by the element's code rather than by an
        internal id.
        """

        source_rows = self._activities.list(source_scope)
        reflection_rows = self._activities.list(reflection_scope)
        source_by_id = _unique_by(source_rows, lambda item: item.activity_id)
        reflection_by_id = _unique_by(reflection_rows, lambda item: item.activity_id)
        duplicate_ids = sorted(
            set(_duplicates(source_rows, lambda item: (item.activity_id,)))
            | set(_duplicates(reflection_rows, lambda item: (item.activity_id,)))
        )

        rows: list[EntityDifference] = []
        for activity_id in sorted(set(source_by_id) | set(reflection_by_id)):
            before = source_by_id.get(activity_id)
            after = reflection_by_id.get(activity_id)
            if before is not None and after is None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_ACTIVITIES,
                        subject_area="Activities",
                        entity_id=activity_id,
                        title=_display(before.name),
                        status=STATUS_NOT_IN_REFLECTION,
                        activity_id=activity_id,
                        wbs_id=before.wbs_id,
                        wbs_code=_display(wbs_codes.get(before.wbs_id or "")),
                        note=note,
                    )
                )
                continue
            if before is None and after is not None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_ACTIVITIES,
                        subject_area="Activities",
                        entity_id=activity_id,
                        title=_display(after.name),
                        status=STATUS_ADDED,
                        activity_id=activity_id,
                        wbs_id=after.wbs_id,
                        wbs_code=_display(wbs_codes.get(after.wbs_id or "")),
                    )
                )
                continue
            assert before is not None and after is not None
            differences = _compare_records(before, after, skip=("name", "wbs_id"))
            before_slot = wbs_aliases.get(before.wbs_id or "", before.wbs_id)
            if before_slot != after.wbs_id:
                differences += (
                    FieldDifference(
                        name="wbs_id",
                        before=_display(wbs_codes.get(before.wbs_id or "")),
                        after=_display(wbs_codes.get(after.wbs_id or "")),
                        classification=CLASS_MOVED,
                    ),
                )
            differences += self._identity_rows(before, after, code=None, name_attr="name")
            if differences:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_ACTIVITIES,
                        subject_area="Activities",
                        entity_id=activity_id,
                        title=_display(after.name),
                        status=STATUS_UPDATED,
                        fields=differences,
                        activity_id=activity_id,
                        wbs_id=after.wbs_id,
                        wbs_code=_display(wbs_codes.get(after.wbs_id or "")),
                    )
                )
        for activity_id in duplicate_ids:
            rows.append(
                EntityDifference(
                    domain=DOMAIN_ACTIVITIES,
                    subject_area="Activities",
                    entity_id=activity_id,
                    title=_display(activity_id),
                    status=STATUS_DUPLICATE_RECORD,
                    activity_id=activity_id,
                    note=(
                        "duplicate activity id: resources will not be updated by a merge "
                        "— update the resources in the source project manually (G57535-02 p.25)"
                    ),
                )
            )
        return tuple(rows)

    def _relationship_rows(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        note: str,
    ) -> tuple[tuple[EntityDifference, ...], list[dict[str, str]]]:
        """Logic changes, including unresolved references (CMP-01 §6.4)."""

        source_rows = self._relationships.list(source_scope)
        reflection_rows = self._relationships.list(reflection_scope)
        source_by_id = _unique_by(source_rows, lambda item: item.relationship_id)
        reflection_by_id = _unique_by(reflection_rows, lambda item: item.relationship_id)
        source_activities = {
            item.activity_id for item in self._activities.list(source_scope)
        }
        reflection_activities = {
            item.activity_id for item in self._activities.list(reflection_scope)
        }
        duplicate_keys = sorted(
            set(
                _duplicates(
                    source_rows,
                    lambda item: (
                        item.predecessor_id,
                        item.successor_id,
                        _display(item.relationship_type),
                    ),
                )
            )
            | set(
                _duplicates(
                    reflection_rows,
                    lambda item: (
                        item.predecessor_id,
                        item.successor_id,
                        _display(item.relationship_type),
                    ),
                )
            )
        )

        rows: list[EntityDifference] = []
        incomparable: list[dict[str, str]] = []
        for relationship_id in sorted(set(source_by_id) | set(reflection_by_id)):
            before = source_by_id.get(relationship_id)
            after = reflection_by_id.get(relationship_id)
            side = after or before
            assert side is not None
            endpoints = {side.predecessor_id, side.successor_id}
            if before is not None and not endpoints <= source_activities:
                incomparable.append(
                    {
                        "domain": DOMAIN_RELATIONSHIPS,
                        "entity_id": relationship_id,
                        "reason": "a relationship endpoint is not an activity of the source",
                    }
                )
                continue
            if after is not None and not endpoints <= reflection_activities:
                incomparable.append(
                    {
                        "domain": DOMAIN_RELATIONSHIPS,
                        "entity_id": relationship_id,
                        "reason": "a relationship endpoint is not an activity of the reflection",
                    }
                )
                continue
            title = f"{side.predecessor_id} -> {side.successor_id}"
            if before is not None and after is None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_RELATIONSHIPS,
                        subject_area="Relationships",
                        entity_id=relationship_id,
                        title=title,
                        status=STATUS_NOT_IN_REFLECTION,
                        activity_id=side.predecessor_id,
                        note=note,
                    )
                )
                continue
            if before is None and after is not None:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_RELATIONSHIPS,
                        subject_area="Relationships",
                        entity_id=relationship_id,
                        title=title,
                        status=STATUS_ADDED,
                        activity_id=after.predecessor_id,
                    )
                )
                continue
            assert before is not None and after is not None
            differences = _compare_records(before, after)
            if differences:
                rows.append(
                    EntityDifference(
                        domain=DOMAIN_RELATIONSHIPS,
                        subject_area="Relationships",
                        entity_id=relationship_id,
                        title=title,
                        status=STATUS_UPDATED,
                        fields=differences,
                        activity_id=after.predecessor_id,
                    )
                )
        for joined in duplicate_keys:
            predecessor, successor, kind = joined.split("\x1f")
            rows.append(
                EntityDifference(
                    domain=DOMAIN_RELATIONSHIPS,
                    subject_area="Relationships",
                    entity_id=f"{predecessor}~{successor}~{kind}",
                    title=f"{predecessor} -> {successor}",
                    status=STATUS_DUPLICATE_RECORD,
                    activity_id=predecessor,
                    note=(
                        "duplicate relationship between the same activities: "
                        "resolve before merging"
                    ),
                )
            )
        return tuple(rows), incomparable

    def _identity_rows(
        self,
        before: Any,
        after: Any,
        *,
        code: str | None,
        name_attr: str,
    ) -> tuple[FieldDifference, ...]:
        """Rename/recoded differences (CMP-01 §89), shown as Help's *Updated*.

        Identity columns are excluded from the generic sweep so that a rename is
        reported once, with its classification, instead of as an anonymous
        string change.
        """

        rows: list[FieldDifference] = []
        if code is not None:
            before_code = getattr(before, code)
            after_code = getattr(after, code)
            if before_code != after_code:
                rows.append(
                    FieldDifference(
                        name=code,
                        before=before_code,
                        after=after_code,
                        classification=CLASS_RENAMED,
                    )
                )
        before_name = getattr(before, name_attr)
        after_name = getattr(after, name_attr)
        if before_name != after_name:
            rows.append(
                FieldDifference(
                    name=name_attr,
                    before=before_name,
                    after=after_name,
                    classification=CLASS_RENAMED,
                )
            )
        return tuple(rows)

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
                entity_kind="scenario_difference",
                entity_id=project_id,
                detail=dict(detail),
            )
        except Exception:
            # Audit is best effort; a failed recording must not hide a result the
            # caller already computed.
            return


def _activity_band(row: EntityDifference) -> str:
    """Which band a row sits in when the grid is grouped by Activity.

    A change to an activity, or to logic that hangs off it, bands under the
    activity id. A WBS element or its milestones band under the element, and the
    project's own metadata under the project, because Help p.113 of 187
    (corpus 33852-33854) says those changes "will also be displayed in their
    respective banding".
    """

    if row.activity_id:
        return row.activity_id
    if row.wbs_id:
        return row.wbs_id
    return f"[{row.domain}]"


def _project_root(nodes: Sequence[WBSMaster]) -> WBSMaster | None:
    return next(
        (node for node in nodes if node.parent_kind is WBSParentKind.PROJECT), None
    )


def _node_title(node: WBSMaster) -> str:
    return f"{node.code} {node.name}".strip()


def _unique_by(rows: Sequence[Any], key: Callable[[Any], str]) -> dict[str, Any]:
    """First row wins for an id, duplicates are reported separately.

    CMP-01 §77 forbids silently choosing between duplicate identities, so this
    keeps one deterministic row per id for the value comparison and the caller
    adds a Duplicate Record row for the collision.
    """

    result: dict[str, Any] = {}
    for row in rows:
        name = key(row)
        result.setdefault(name, row)
    return result


__all__ = [
    "COMPARED_DOMAINS",
    "DIFF_SERVICE_VERSION",
    "DOMAIN_ACTIVITIES",
    "DOMAIN_MILESTONES",
    "DOMAIN_PROJECT",
    "DOMAIN_RELATIONSHIPS",
    "DOMAIN_WBS",
    "GROUP_BY_ACTIVITY",
    "GROUP_BY_SUBJECT_AREA",
    "HELP_STATUS_LABEL",
    "NOT_COMPARED_DOMAINS",
    "STATUS_ADDED",
    "STATUS_DUPLICATE_RECORD",
    "STATUS_NOT_IN_REFLECTION",
    "STATUS_UPDATED",
    "DifferenceResult",
    "EntityDifference",
    "FieldDifference",
    "ScenarioDifferenceService",
]
