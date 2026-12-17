"""
Atomic fill down (Help v26 pages.txt:1847-1880, 3000, 4837).

Copies the value of a field from a source activity to one or more target activities
inside one transaction. Refuses when the source activity does not exist or the field
is not writable.

This module is server-side only; the route mount is a follow-up that touches line-3 files
(project_lifecycle_routes.py, production_composition.py) and is documented in the journal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .activity_master_repository import ActivityMaster, ActivityMasterRepository
from .p6_activity_master_api import P6ActivityMasterAPI
from .backend_p0.transactions import TransactionManager


# Fields that can be filled down (copied in bulk).
FILLABLE_FIELDS = frozenset({
    "name",
    "short_name",
    "wbs_id",
    "status_code",
    "activity_type",
    "duration_value",
    "duration_unit",
    "percent_complete",
    "percent_complete_type",
    "cost_account_id",
})


@dataclass(frozen=True)
class ActivityFillDownResult:
    """The outcome of a fill down: updated activity ids and the new revision."""

    source_activity_id: str
    target_activity_ids: tuple[str, ...]
    field_name: str
    project_revision: int


class ActivityFillDownError(Exception):
    """Base for fill-down-specific errors."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class ActivityFillDownFieldNotWritableError(ActivityFillDownError):
    """The field is not in the set of fillable fields."""

    def __init__(self, field_name: str) -> None:
        super().__init__(
            "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE",
            f"Field {field_name} is not writable via fill down",
        )


class ActivityFillDownSourceNotFoundError(ActivityFillDownError):
    """The source activity does not exist."""

    def __init__(self, activity_id: str) -> None:
        super().__init__("P6_ACTIVITY_NOT_FOUND", f"Source activity {activity_id} not found")


@dataclass(frozen=True)
class ActivityFillDownAPI:
    """
    Atomic fill down: copy a field value from source to targets, inside one transaction.

    The transaction is opened by the caller (or by the route handler); this service assumes
    the transaction is already active and relies on the repositories' optimistic locking
    (record_revision + project_revision checks) to detect conflicts.
    """

    activity_api: P6ActivityMasterAPI
    activity_repository: ActivityMasterRepository

    def fill_down(
        self,
        scope: Any,
        source_activity_id: str,
        target_activity_ids: list[str],
        field_name: str,
        *,
        auth_context: Any,
        idempotency_key: str,
        expected_revision: int,
    ) -> ActivityFillDownResult:
        """
        Fill down: copy field_name from source to all targets.

        Raises:
            ActivityFillDownFieldNotWritableError: the field is not fillable.
            ActivityFillDownSourceNotFoundError: the source activity does not exist.
            ActivityNotFoundError: a target activity does not exist.
            ActivityPersistenceError: revision conflict or validation failure.
        """
        if field_name not in FILLABLE_FIELDS:
            raise ActivityFillDownFieldNotWritableError(field_name)

        # Read the source activity.
        source = self.activity_repository.get(scope, source_activity_id)
        if source is None:
            raise ActivityFillDownSourceNotFoundError(source_activity_id)

        # Extract the field value from the source.
        field_value = getattr(source, field_name, None)

        # Update each target activity with the source's field value.
        updated_ids: list[str] = []
        for target_id in target_activity_ids:
            target = self.activity_repository.get(scope, target_id)
            if target is None:
                from .p6_activity_master_api import ActivityNotFoundError
                raise ActivityNotFoundError(target_id)

            # Create a new ActivityMaster with the updated field.
            updates = {field_name: field_value}
            updated_target = self._update_activity(target, updates)

            # Save the updated activity.
            self.activity_repository.save(updated_target, expected_revision=expected_revision)
            updated_ids.append(target_id)

        return ActivityFillDownResult(
            source_activity_id=source_activity_id,
            target_activity_ids=tuple(updated_ids),
            field_name=field_name,
            project_revision=scope.project_revision + 1,
        )

    @staticmethod
    def _update_activity(activity: ActivityMaster, updates: dict[str, Any]) -> ActivityMaster:
        """Create a new ActivityMaster with the given fields updated."""
        from dataclasses import replace
        return replace(activity, **updates)


__all__ = [
    "ActivityFillDownAPI",
    "ActivityFillDownResult",
    "ActivityFillDownError",
    "ActivityFillDownFieldNotWritableError",
    "ActivityFillDownSourceNotFoundError",
    "FILLABLE_FIELDS",
]
