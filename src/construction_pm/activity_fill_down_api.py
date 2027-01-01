"""
Atomic fill down (Help v26 pages.txt:1847-1880, 3000, 4837).

Help's sentence is the contract: "To copy text from one row to successive rows within a column,
select the row containing the text you want to copy and the rows you want to copy the text to,
then choose Edit, Fill Down" (pages.txt:1849-1851). So one column, one source row, the rows the
caller listed, in one transaction, and the book states which row wins: "The text will always be
copied from the first row you select to the subsequent rows you select" (pages.txt:1875-1876). The
worked example names the rows: "Using the Fill Down function, you can quickly copy the activity name
Design external interfaces from activity A1350 to activities A1840, A1850, and A1860"
(pages.txt:1863-1864).

The HTTP boundary is ``src/construction_pm/http/fill_down_routes.py``. The client command is still
disabled (``workspace-toolbar-registry.ts:170``, ``workspace-view.ts:7176``) until the current-cell
model lands, which §4 of ``docs/workspace/architecture/p6-activity-dissolve-and-fill-down-contract-request.md``
books against line 3's ``workspace-view.ts``; nothing here pretends the menu item works.

What was repaired when K033's route was wired for real (ENG-KEY-K033, line 2):

  * one ``expected_revision`` used to be handed to every target's write, while the store compares
    that number against each row's own ``record_revision``
    (``activity_master_repository.py:573``). A fill over three rows therefore succeeded or
    collided by accident, depending on which row happened to carry the revision the client named.
    Each target now carries the revision the client read, the shape the dissolve delete already
    uses (``activity_dissolve_api.py:283``).
  * the write used to go through ``activity_repository.save()`` directly, which skips the door the
    Activity Details panel goes through: ``P6ActivityMasterAPI.update`` checks the scope,
    ``Permission.PROJECT_WRITE``, the project checkout and the id-length guide before it writes
    (``p6_activity_master_api.py:148-173``). Fill Down now uses that same door, so an account that
    cannot edit a row in Activity Details cannot edit it here either.
  * ``idempotency_key`` was accepted and never consulted - nothing stored it, so it was a replay
    guarantee with no mechanism behind it, and it is gone. The replay guard is the per-row
    revision: a second identical request carries revisions the first request superseded, and the
    store refuses it.
  * ``project_revision`` was reported as ``scope.project_revision + 1``, a number no reader can
    reproduce: the master stamps the written row with the scope revision it ran at and bumps only
    that row's ``record_revision`` (``activity_master_repository.py:571-575``). The dissolve family
    removed the same invention in #2920 (``activity_dissolve_api.py:292-298``). The result now
    reports the revision the write ran at.
"""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping, Protocol, Sequence

from .activity_master_repository import (
    ActivityMaster,
    ActivityMasterRepository,
)
from .application.authorization import AuthorizationContext
from .backend_p0.transactions import TransactionManager
from .p6_activity_master_api import P6ActivityMasterAPI


#: Columns Fill Down may copy. Help scopes the feature to "some table format display columns"
#: (pages.txt:1847) and never enumerates them, so this set is the product's stated boundary: a
#: column outside it is refused with a code rather than written and hoped for. Every member is a
#: plain scalar the activity update path already accepts.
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
class ActivityFillDownCell:
    """One row Fill Down wrote, with the revision the store gave it."""

    activity_id: str
    record_revision: int


@dataclass(frozen=True)
class ActivityFillDownResult:
    """The outcome of a fill down: the rows written, in the caller's order, and their revisions."""

    source_activity_id: str
    target_activity_ids: tuple[str, ...]
    field_name: str
    project_revision: int
    cells: tuple[ActivityFillDownCell, ...] = ()


class ActivityFillDownError(Exception):
    """Base for fill-down-specific errors."""

    def __init__(
        self, code: str, message: str, *, detail: Mapping[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})


class ActivityFillDownFieldNotWritableError(ActivityFillDownError):
    """The field is not in the set of fillable fields."""

    def __init__(self, field_name: str) -> None:
        super().__init__(
            "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE",
            f"Field {field_name} is not writable via fill down",
            detail={"field": field_name},
        )


class ActivityFillDownSourceNotFoundError(ActivityFillDownError):
    """The source activity does not exist."""

    def __init__(self, activity_id: str) -> None:
        super().__init__(
            "P6_ACTIVITY_NOT_FOUND",
            f"Source activity {activity_id} not found",
            detail={"activity_id": activity_id, "role": "source"},
        )


class ActivityFillDownTargetNotFoundError(ActivityFillDownError):
    """A row the caller listed as a target is not in this project's table.

    The family carries its own not-found rather than borrowing ``activity_dissolve_api``'s, so the
    fill's errors all descend from ``ActivityFillDownError`` and the route's single ``except`` clause
    answers them all - the shape dissolve uses for the same reason (``activity_dissolve_api.py:102``).
    """

    def __init__(self, activity_id: str) -> None:
        super().__init__(
            "P6_ACTIVITY_NOT_FOUND",
            f"Target activity {activity_id} not found",
            detail={"activity_id": activity_id, "role": "target"},
        )


class ActivityFillDownTargetsError(ActivityFillDownError):
    """The row list is not a fill down: empty, duplicated, or the source among its own targets."""


class ActivityFillDownRevisionError(ActivityFillDownError):
    """A target is no longer at the revision the client read, so nothing was written."""

    def __init__(self, activity_id: str, *, expected: Any, stored: int) -> None:
        super().__init__(
            "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT",
            f"Activity {activity_id} changed since it was read",
            detail={"activity_id": activity_id, "expected": expected, "stored": stored},
        )


class _ActivityWriteDoor(Protocol):
    """The part of the master API this engine writes through, stated so a double can satisfy it."""

    def update(
        self,
        activity: ActivityMaster,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class ActivityFillDownAPI:
    """
    Atomic fill down: copy one column's value from the source row to the rows the caller listed.

    The caller owns the ordering - "successive rows in a column" is an ordered selection, not a
    predicate (contract request §4) - and each row owns its revision. Every write goes through the
    activity update path, and the whole fill runs inside one transaction when a transaction manager
    was composed in, so a refusal on the third row cannot leave the first two filled.
    """

    activity_api: P6ActivityMasterAPI
    activity_repository: ActivityMasterRepository
    transaction_manager: TransactionManager | None = None

    def fill_down(
        self,
        scope: Any,
        source_activity_id: str,
        field_name: str,
        expected_revisions: Mapping[str, int],
        *,
        auth_context: AuthorizationContext,
    ) -> ActivityFillDownResult:
        """
        Fill down: copy ``field_name`` from the source to every listed target.

        ``expected_revisions`` maps each target id to the ``record_revision`` it was read at; its
        iteration order is the fill's order and the receipt's order.

        Raises:
            ActivityFillDownFieldNotWritableError: the field is not fillable.
            ActivityFillDownTargetsError: no targets, a repeated target, or the source as its own target.
            ActivityFillDownSourceNotFoundError: the source activity does not exist.
            ActivityFillDownTargetNotFoundError: a listed target activity does not exist.
            ActivityFillDownRevisionError: a target moved since it was read.
            ActivityPersistenceError: the store refused a write the pre-check did not see.
            AuthorizationError: the account may not write the project.
            ProjectCheckoutConflict: another account holds the project checkout.
        """

        if field_name not in FILLABLE_FIELDS:
            raise ActivityFillDownFieldNotWritableError(field_name)
        targets = list(expected_revisions)
        if not targets:
            # Help copies "from the first row you select to the subsequent rows" - with no
            # subsequent rows there is nothing to do, and answering 200 over an empty set would let
            # a client report a fill the store never ran.
            raise ActivityFillDownTargetsError(
                "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED",
                {"source_activity_id": source_activity_id},
            )
        if source_activity_id in expected_revisions:
            raise ActivityFillDownTargetsError(
                "P6_ACTIVITY_FILL_DOWN_SOURCE_IS_TARGET",
                {"activity_id": source_activity_id},
            )

        with self._transaction():
            source = self.activity_repository.get(scope, source_activity_id)
            if source is None:
                raise ActivityFillDownSourceNotFoundError(source_activity_id)
            field_value = getattr(source, field_name, None)

            # Read and check every row before the first write: a stale revision found halfway
            # through would roll back under a transaction manager and half-fill without one, so the
            # order is decided here instead of being delegated to the store.
            pending: list[tuple[str, ActivityMaster, int]] = []
            for target_id in targets:
                target = self.activity_repository.get(scope, target_id)
                if target is None:
                    raise ActivityFillDownTargetNotFoundError(target_id)
                stated = expected_revisions[target_id]
                if (
                    isinstance(stated, bool)
                    or not isinstance(stated, int)
                    or stated != target.record_revision
                ):
                    raise ActivityFillDownRevisionError(
                        target_id, expected=stated, stored=target.record_revision
                    )
                pending.append(
                    (target_id, replace(target, **{field_name: field_value}), stated)
                )

            cells = tuple(
                ActivityFillDownCell(
                    activity_id=target_id,
                    record_revision=self._written_revision(
                        self._write(row, expected_revision=revision, auth_context=auth_context)
                    ),
                )
                for target_id, row, revision in pending
            )

        return ActivityFillDownResult(
            source_activity_id=source_activity_id,
            target_activity_ids=tuple(targets),
            field_name=field_name,
            # Neither store advances the project revision: the written row keeps the scope revision
            # it was stamped with and only its record_revision moves. See the module docstring.
            project_revision=scope.project_revision,
            cells=cells,
        )

    def _write(
        self,
        activity: ActivityMaster,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> Mapping[str, Any]:
        """One row, through the activity update door - never straight at the repository."""

        door: _ActivityWriteDoor = self.activity_api
        return door.update(
            activity, expected_revision=expected_revision, auth_context=auth_context
        )

    @staticmethod
    def _written_revision(dto: Mapping[str, Any]) -> int:
        return int(dto["activity"]["record_revision"])

    def _transaction(self) -> Any:
        if self.transaction_manager is None:
            return nullcontext()
        return self.transaction_manager.transaction()


def fill_down_targets(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """``[{activity_id, expected_revision}, …]`` → the ordered mapping ``fill_down`` takes.

    Kept beside the engine because the route and any future caller must agree on the same two
    rules: the client's order is the fill's order, and a row listed twice is a refusal rather than
    a row written twice.
    """

    out: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ActivityFillDownTargetsError(
                "P6_ACTIVITY_FILL_DOWN_TARGETS_INVALID", {"row": repr(row)[:80]}
            )
        activity_id = str(row.get("activity_id") or "")
        if not activity_id:
            raise ActivityFillDownTargetsError(
                "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED", {"row": repr(row)[:80]}
            )
        if activity_id in out:
            raise ActivityFillDownTargetsError(
                "P6_ACTIVITY_FILL_DOWN_DUPLICATE_TARGET", {"activity_id": activity_id}
            )
        out[activity_id] = row.get("expected_revision")
    return out


def fillable_fields() -> Iterable[str]:
    """Sorted view of the documented column set, for the route's refusal detail and its tests."""

    return tuple(sorted(FILLABLE_FIELDS))


__all__ = [
    "ActivityFillDownAPI",
    "ActivityFillDownCell",
    "ActivityFillDownResult",
    "ActivityFillDownError",
    "ActivityFillDownFieldNotWritableError",
    "ActivityFillDownSourceNotFoundError",
    "ActivityFillDownTargetNotFoundError",
    "ActivityFillDownTargetsError",
    "ActivityFillDownRevisionError",
    "FILLABLE_FIELDS",
    "fill_down_targets",
    "fillable_fields",
]
