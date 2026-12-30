"""
Atomic activity dissolve (Help v26 pages.txt:2077, 2920-2926, 4779-4783, 11283-11300).

Deletes the selected activity and rejoins its predecessors to its successors, preserving the
first half of each predecessor→dissolved relationship and the second half of each
dissolved→successor relationship. Refuses when the activity has no predecessor or no successor
(Help 11287-11288: "You cannot dissolve an activity unless it has a predecessor and successor").

The route mount that reaches this service is ``src/construction_pm/http/dissolve_routes.py``
(``POST /api/projects/<id>/p6/activities/<activity>/dissolve``), composed over the same
relationship and activity-operation objects the deployment already runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from .p6_activity_operations import P6ActivityOperationAPI
from .p6_relationship_api import P6RelationshipAPI
from .relationship_master_repository import RelationshipMaster, RelationshipMasterRepository
from .scheduling.relationships import RelationshipType
from .backend_p0.transactions import TransactionManager


@dataclass(frozen=True)
class ActivityDissolveResult:
    """The outcome of a dissolve: created/removed relationship ids and the new revision."""

    activity_id: str
    created_relationships: tuple[str, ...]
    removed_relationships: tuple[str, ...]
    project_revision: int


class ActivityDissolveError(Exception):
    """Base for dissolve-specific errors."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class ActivityNotFoundError(ActivityDissolveError):
    """The activity does not exist in the project."""

    def __init__(self, activity_id: str) -> None:
        super().__init__("P6_ACTIVITY_NOT_FOUND", f"Activity {activity_id} not found")


class ActivityDissolveRequiresLinksError(ActivityDissolveError):
    """The activity has no predecessor or no successor (Help 11287-11288)."""

    def __init__(self, activity_id: str, reason: str) -> None:
        super().__init__(
            "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS",
            f"Cannot dissolve {activity_id}: {reason}",
        )


@dataclass(frozen=True)
class ActivityDissolveAPI:
    """
    Atomic dissolve: rewire relationships, then delete the activity, inside one transaction.

    The transaction is opened by the caller (or by the route handler); this service assumes
    the transaction is already active and relies on the repositories' optimistic locking
    (record_revision + project_revision checks) to detect conflicts.

    ``activity_repository`` is optional so the service keeps composing where a deployment has
    only the relationship store, but when it is present the activity is confirmed to exist
    in *this* scope before a single relationship is created. Without that check an activity
    id from another project simply has no links here, and the caller would be told "no
    predecessor found" for a row that was never in this project.
    """

    relationship_api: P6RelationshipAPI
    activity_operation_api: P6ActivityOperationAPI
    relationship_repository: RelationshipMasterRepository
    activity_repository: Any | None = None

    def dissolve(
        self,
        scope: Any,
        activity_id: str,
        *,
        auth_context: Any,
        idempotency_key: str,
        expected_revision: int,
        retain_lag: bool = False,
    ) -> ActivityDissolveResult:
        """
        Dissolve the activity: rewire predecessors to successors, then delete it.

        ``retain_lag`` is Help's lag rule, printed "By default, any lag applied to relationships
        with the dissolved activity is removed" (pages.txt:11328-11331) and listed in the
        preferences as "Regain lag: When you dissolve an activity" (pages.txt:29500-29503):
        off, the rejoined links carry zero lag; on, each link carries the predecessor's lag
        added to the successor's. Off is the documented default, so a caller that says
        nothing gets the plain rejoin.

        Raises:
            ActivityNotFoundError: the activity does not exist.
            ActivityDissolveRequiresLinksError: no predecessor or no successor.
            RelationshipPersistenceError: revision conflict or duplicate relationship.
            ActivityOperationError: the delete fails (blocked dependencies, etc.).
        """
        if self.activity_repository is not None and not self._exists(scope, activity_id):
            raise ActivityNotFoundError(activity_id)

        # Read all relationships involving this activity from the repository directly.
        predecessors = self._predecessors(scope, activity_id)
        successors = self._successors(scope, activity_id)

        if not predecessors:
            raise ActivityDissolveRequiresLinksError(
                activity_id, "no predecessor found"
            )
        if not successors:
            raise ActivityDissolveRequiresLinksError(
                activity_id, "no successor found"
            )

        # Rewire: for each predecessor P and each successor S, create P→S with
        # first half from P→activity and second half from activity→S.
        created_ids: list[str] = []
        for pred_rel in predecessors:
            for succ_rel in successors:
                new_type = self._combine_relationship_type(
                    pred_rel.relationship_type, succ_rel.relationship_type
                )
                lag_value, lag_unit = self._combine_lag(
                    pred_rel, succ_rel, retain_lag=retain_lag
                )
                new_rel = RelationshipMaster(
                    scope=scope,
                    relationship_id=f"REL-DISSOLVE-{pred_rel.relationship_id}-{succ_rel.relationship_id}",
                    predecessor_id=pred_rel.predecessor_id,
                    successor_id=succ_rel.successor_id,
                    relationship_type=new_type,
                    lag_value=lag_value,
                    lag_unit=lag_unit,
                )
                result = self.relationship_api.create(
                    new_rel,
                    auth_context=auth_context,
                    expected_revision=0,  # New relationship, not an update.
                )
                created_ids.append(result["relationship"]["relationship_id"])

        # Collect the relationship ids to remove (all involving the dissolved activity).
        removed_ids = [rel.relationship_id for rel in predecessors + successors]

        # Delete the activity via the operation API with confirm_dependencies=True
        # (since we just rewired relationships, the cascading dependency check should pass).
        self.activity_operation_api.execute(
            scope,
            "delete",
            [activity_id],
            auth_context=auth_context,
            idempotency_key=idempotency_key,
            confirm_dependencies=True,
            expected_revisions={activity_id: expected_revision},
        )

        return ActivityDissolveResult(
            activity_id=activity_id,
            created_relationships=tuple(created_ids),
            removed_relationships=tuple(removed_ids),
            project_revision=scope.project_revision + 1,
        )

    def _predecessors(self, scope: Any, activity_id: str) -> list[RelationshipMaster]:
        """Relationships where the activity is the successor (predecessor→activity)."""
        return [
            rel
            for rel in self.relationship_repository.list(scope)
            if rel.successor_id == activity_id
        ]

    def _successors(self, scope: Any, activity_id: str) -> list[RelationshipMaster]:
        """Relationships where the activity is the predecessor (activity→successor)."""
        return [
            rel
            for rel in self.relationship_repository.list(scope)
            if rel.predecessor_id == activity_id
        ]

    def _exists(self, scope: Any, activity_id: str) -> bool:
        """Whether this scope owns a row with that activity id."""
        return self.activity_repository.get(scope, activity_id) is not None

    @staticmethod
    def _combine_lag(
        pred_rel: RelationshipMaster,
        succ_rel: RelationshipMaster,
        *,
        retain_lag: bool,
    ) -> tuple[Decimal, Any]:
        """The lag the rejoined link carries.

        Help pages.txt:11328-11331: the rejoin drops the lag, and "the lag from the
        predecessor relationship is added to the lag from the successor relationship" only
        when the Retain lag preference is set (pages.txt:29500-29503). The unit stays the
        predecessor's, which is the same rule ``apps/web/src/activity-dissolve.ts`` uses for
        the plan the shell shows before the write, so the preview and the stored row agree.
        """

        unit = pred_rel.lag_unit or succ_rel.lag_unit
        if not retain_lag:
            return Decimal("0"), unit
        return pred_rel.lag_value + succ_rel.lag_value, unit

    @staticmethod
    def _combine_relationship_type(
        pred_type: RelationshipType, succ_type: RelationshipType
    ) -> RelationshipType:
        """
        Combine the first half of pred_type with the second half of succ_type.

        RelationshipType values are two-letter codes: first letter = predecessor's side,
        second letter = successor's side. E.g., FS = Finish-to-Start.

        New type = pred_type[0] + succ_type[1].
        """
        combined_code = pred_type.value[0] + succ_type.value[1]
        return RelationshipType(combined_code)
