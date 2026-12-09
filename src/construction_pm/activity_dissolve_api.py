"""
Atomic activity dissolve (Help v26 pages.txt:2077, 2920-2926, 4779-4783, 11283-11300).

Deletes the selected activity and rejoins its predecessors to its successors, preserving the
first half of each predecessor→dissolved relationship and the second half of each
dissolved→successor relationship. Refuses when the activity has no predecessor or no successor
(Help 11287-11288: "You cannot dissolve an activity unless it has a predecessor and successor").

This module is server-side only; the route mount is a follow-up that touches line-3 files
(project_lifecycle_routes.py, production_composition.py) and is documented in the journal.
"""

from __future__ import annotations

from dataclasses import dataclass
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
    """

    relationship_api: P6RelationshipAPI
    activity_operation_api: P6ActivityOperationAPI
    relationship_repository: RelationshipMasterRepository

    def dissolve(
        self,
        scope: Any,
        activity_id: str,
        *,
        auth_context: Any,
        idempotency_key: str,
        expected_revision: int,
    ) -> ActivityDissolveResult:
        """
        Dissolve the activity: rewire predecessors to successors, then delete it.

        Raises:
            ActivityNotFoundError: the activity does not exist.
            ActivityDissolveRequiresLinksError: no predecessor or no successor.
            RelationshipPersistenceError: revision conflict or duplicate relationship.
            ActivityOperationError: the delete fails (blocked dependencies, etc.).
        """
        # Check if the activity exists first
        activity = self.activity_operation_api.activity_repository.get(scope, activity_id)
        if activity is None:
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
                new_rel = RelationshipMaster(
                    scope=scope,
                    relationship_id=f"REL-DISSOLVE-{pred_rel.relationship_id}-{succ_rel.relationship_id}",
                    predecessor_id=pred_rel.predecessor_id,
                    successor_id=succ_rel.successor_id,
                    relationship_type=new_type,
                    lag_value=succ_rel.lag_value,
                    lag_unit=succ_rel.lag_unit,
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
