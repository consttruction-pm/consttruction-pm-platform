"""
Atomic activity dissolve (Help v26 pages.txt:2077, 2920-2926, 4779-4783, 11283-11333).

Deletes the selected activity and rejoins its predecessors to its successors, preserving the
first half of each predecessor→dissolved relationship and the second half of each
dissolved→successor relationship. Refuses when the activity has no predecessor or no successor
(Help 11287-11288: "You cannot dissolve an activity unless it has a predecessor and successor").

The lag rule is Help's own sentence at pages.txt:11328-11333, repeated on the User Preferences
Calculations tab at pages.txt:29499-29503:

    "By default, any lag applied to relationships with the dissolved activity is removed and the
    new relationships created have zero lag. However, you can select Retain lag on the
    Calculations tab of User Preferences if you would prefer to keep the lag applied to predecessor
    and successor relationships when you dissolve an activity. If you choose to retain lag, the lag
    from the predecessor relationship is added to the lag from the successor relationship and
    applied to the new relationship."

so ``retain_lag=False`` (the default) writes ``Decimal("0")`` and ``retain_lag=True`` writes the
sum. The sum is only representable when both sides carry the same unit: ``LagQuantity`` states that
"Unit conversion is intentionally not performed here because conversion requires the authoritative
calendar resolver" (scheduling/time_duration.py:52-54), so a mixed-unit pair is refused rather than
silently added across units.

The rewiring and the delete are one transaction. The two stores commit per call when no
transaction is open (relationship_master_repository.py:124-127, :163-164), so without a boundary
here a delete that the operation engine refuses — a blocking issue, expense or baseline row at
p6_activity_operations.py:1121-1125 — would leave the rejoined links committed while the dissolved
activity is still in the network. ``transaction_manager`` therefore wraps both halves, and the
operation API's own ``BEGIN`` becomes a savepoint inside it (backend_p0/transactions.py:30-38).
"""

from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping

from .p6_activity_operations import ActivityOperationError, P6ActivityOperationAPI
from .p6_relationship_api import P6RelationshipAPI
from .relationship_master_repository import (
    RelationshipMaster,
    RelationshipMasterRepository,
    RelationshipPersistenceError,
)
from .scheduling.relationships import RelationshipType
from .scheduling.time_duration import DurationUnit
from .backend_p0.transactions import TransactionManager


@dataclass(frozen=True)
class DissolveLink:
    """One relationship the dissolve created, reported as stored rather than as an id only.

    The acceptance rule is "the joined links", so the route hands back what the store took: the
    endpoints, the combined type, and the lag with its unit.
    """

    predecessor_id: str
    successor_id: str
    relationship_type: str
    lag_value: str
    lag_unit: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "predecessor_id": self.predecessor_id,
            "successor_id": self.successor_id,
            "relationship_type": self.relationship_type,
            "lag_value": self.lag_value,
            "lag_unit": self.lag_unit,
        }


@dataclass(frozen=True)
class ActivityDissolveResult:
    """The outcome of a dissolve: created/removed relationship ids and the revision it ran at."""

    activity_id: str
    created_relationships: tuple[str, ...]
    removed_relationships: tuple[str, ...]
    project_revision: int
    retain_lag: bool = False
    created_links: tuple[DissolveLink, ...] = ()


class ActivityDissolveError(Exception):
    """Base for dissolve-specific errors.

    ``code`` is always a stable, client-safe identifier and ``detail`` only ever carries numbers
    the operation engine itself reported (dependency counts), never exception text.
    """

    def __init__(self, code: str, message: str, *, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})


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


class ActivityDissolveLagUnitsError(ActivityDissolveError):
    """Retain lag was asked for across two units, which has no representable sum (Help 11331-11333)."""

    def __init__(self, predecessor_unit: str, successor_unit: str) -> None:
        super().__init__(
            "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH",
            "cannot add a lag measured in "
            f"{predecessor_unit} to one measured in {successor_unit}",
            detail={"predecessor_lag_unit": predecessor_unit, "successor_lag_unit": successor_unit},
        )


class ActivityDissolveLinkRefusedError(ActivityDissolveError):
    """The rejoined link was refused by the relationship boundary it is written through."""


class ActivityDissolveRefusalError(ActivityDissolveError):
    """The delete half refused, carried out of the operation engine as a stable code."""


# The relationship store answers with its own identifiers. Two of them name the same thing the
# dissolve contract already reports; the rest are the store's network rules, which the dissolve
# contract names as its own refusals so a client never sees a storage code it cannot translate.
_RELATIONSHIP_CODES: dict[str, tuple[str, int]] = {
    "ACTIVITY_NOT_FOUND_OR_SCOPE_MISMATCH": ("P6_ACTIVITY_NOT_FOUND", 404),
    "DUPLICATE_RELATIONSHIP": ("P6_ACTIVITY_DISSOLVE_DUPLICATE_LINK", 409),
    "RELATIONSHIP_CYCLE": ("P6_ACTIVITY_DISSOLVE_CREATES_CYCLE", 409),
    "SELF_RELATIONSHIP": ("P6_ACTIVITY_DISSOLVE_SELF_LINK", 409),
    "REVISION_CONFLICT": ("P6_ACTIVITY_DISSOLVE_LINK_CONFLICT", 409),
}

# The operation engine raises ``CODE:payload`` where the payload is either a comma-separated id
# list or a JSON counter map (p6_activity_operations.py:970, :1124, :1129). Only the code and the
# counters are kept; the message text never reaches the transport.
_OPERATION_CODES: dict[str, tuple[str, int]] = {
    "P6_ACTIVITY_NOT_FOUND": ("P6_ACTIVITY_NOT_FOUND", 404),
    "REVISION_CONFLICT": ("P6_REVISION_CONFLICT", 409),
    "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES": ("P6_ACTIVITY_DISSOLVE_BLOCKED_DEPENDENCIES", 409),
    "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED": ("P6_ACTIVITY_DISSOLVE_CONFIRMATION_REQUIRED", 409),
    "IDEMPOTENCY_KEY_REQUIRED": ("P6_IDEMPOTENCY_KEY_REQUIRED", 400),
    "IDEMPOTENCY_KEY_IN_PROGRESS": ("P6_IDEMPOTENCY_KEY_IN_PROGRESS", 409),
    "P6_ACTIVITY_OPERATION_INVALID": ("P6_ACTIVITY_OPERATION_INVALID", 400),
}


@dataclass(frozen=True)
class ActivityDissolveAPI:
    """
    Atomic dissolve: rewire relationships, then delete the activity, inside one transaction.

    ``transaction_manager`` is the same boundary the operation API runs its delete on, taken from
    the composition that built both. Without it the two halves commit separately, which is the
    partial-write risk the module docstring describes; a composition that cannot supply one
    (a store on its own connection) does not mount the family at all.
    """

    relationship_api: P6RelationshipAPI
    activity_operation_api: P6ActivityOperationAPI
    relationship_repository: RelationshipMasterRepository
    transaction_manager: TransactionManager | None = None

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

        Raises:
            ActivityNotFoundError: the activity does not exist.
            ActivityDissolveRequiresLinksError: no predecessor or no successor.
            ActivityDissolveLagUnitsError: Retain lag over a mixed-unit lag pair.
            ActivityDissolveLinkRefusedError: the rejoined link was refused (duplicate, cycle,
                a self link, or a row this scope no longer matches).
            ActivityDissolveRefusalError: the delete half refused (blocking rows, a stale
                revision, an idempotency key already in flight).
            AuthorizationError: the account may not write the project.
            ProjectCheckoutConflict: another user holds the project checkout.
        """
        if isinstance(retain_lag, bool) is False:
            raise ActivityDissolveError(
                "P6_ACTIVITY_DISSOLVE_RETAIN_LAG_INVALID",
                "retain_lag must be a boolean",
            )
        self._require_activity(scope, activity_id)

        with self._transaction():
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
            created_links: list[DissolveLink] = []
            for pred_rel in predecessors:
                for succ_rel in successors:
                    new_type = self._combine_relationship_type(
                        pred_rel.relationship_type, succ_rel.relationship_type
                    )
                    lag_value, lag_unit = self._rejoined_lag(
                        pred_rel, succ_rel, retain_lag=retain_lag
                    )
                    new_rel = RelationshipMaster(
                        scope=scope,
                        relationship_id=(
                            f"REL-DISSOLVE-{pred_rel.relationship_id}-{succ_rel.relationship_id}"
                        ),
                        predecessor_id=pred_rel.predecessor_id,
                        successor_id=succ_rel.successor_id,
                        relationship_type=new_type,
                        lag_value=lag_value,
                        lag_unit=lag_unit,
                    )
                    try:
                        result = self.relationship_api.create(
                            new_rel,
                            auth_context=auth_context,
                            expected_revision=0,  # New relationship, not an update.
                        )
                    except RelationshipPersistenceError as exc:
                        raise self._refused_link(exc) from exc
                    relationship = result["relationship"]
                    created_ids.append(str(relationship["relationship_id"]))
                    created_links.append(
                        DissolveLink(
                            predecessor_id=str(relationship["predecessor_id"]),
                            successor_id=str(relationship["successor_id"]),
                            relationship_type=str(relationship["relationship_type"]),
                            lag_value=str(relationship["lag_value"]),
                            lag_unit=str(relationship["lag_unit"]),
                        )
                    )

            # Collect the relationship ids to remove (all involving the dissolved activity).
            # The operation store cascades exactly these two columns of relationship_master
            # (p6_activity_operations.py:65-67), so the list is what the delete really takes.
            removed_ids = [rel.relationship_id for rel in predecessors + successors]

            # Delete the activity via the operation API with confirm_dependencies=True
            # (since we just rewired relationships, the cascading dependency check should pass).
            try:
                self.activity_operation_api.execute(
                    scope,
                    "delete",
                    [activity_id],
                    auth_context=auth_context,
                    idempotency_key=idempotency_key,
                    confirm_dependencies=True,
                    expected_revisions={activity_id: expected_revision},
                )
            except ActivityOperationError as exc:
                raise self._refused_delete(exc) from exc

        return ActivityDissolveResult(
            activity_id=activity_id,
            created_relationships=tuple(created_ids),
            removed_relationships=tuple(removed_ids),
            # Neither store advances a project revision: the activity master bumps the deleted
            # row's record revision (activity_master_repository.py:575) and the relationship store
            # stamps new rows with the scope revision they were written at
            # (relationship_master_repository.py:145-150). An invented +1 here would be a number no
            # reader can reproduce, and the next dissolve would fail the store's own
            # project_revision compare at :168-169. So the envelope reports what the write ran at.
            project_revision=scope.project_revision,
            retain_lag=bool(retain_lag),
            created_links=tuple(created_links),
        )

    def _require_activity(self, scope: Any, activity_id: str) -> None:
        """Refuse an unknown id as not-found before the missing links are reported as a rule.

        Read through the same repository the delete consults (p6_activity_operations.py:964), so
        the row this method vouches for and the row that is removed cannot disagree.
        """

        repository = getattr(self.activity_operation_api, "activity_repository", None)
        if repository is None:
            return
        if repository.get(scope, activity_id) is None:
            raise ActivityNotFoundError(activity_id)

    def _rejoined_lag(
        self,
        pred_rel: RelationshipMaster,
        succ_rel: RelationshipMaster,
        *,
        retain_lag: bool,
    ) -> tuple[Decimal, DurationUnit]:
        """Help pages.txt:11328-11333: zero by default, the sum of the two sides when retained."""

        if not retain_lag:
            return Decimal("0"), pred_rel.lag_unit
        if pred_rel.lag_unit is not succ_rel.lag_unit:
            raise ActivityDissolveLagUnitsError(
                pred_rel.lag_unit.value, succ_rel.lag_unit.value
            )
        return pred_rel.lag_value + succ_rel.lag_value, pred_rel.lag_unit

    def _transaction(self) -> Any:
        if self.transaction_manager is None:
            return nullcontext()
        return self.transaction_manager.transaction()

    @staticmethod
    def _refused_link(exc: RelationshipPersistenceError) -> ActivityDissolveError:
        """The store's own network rule, named as a dissolve refusal rather than as storage text."""

        text = str(exc).strip()
        head = text.split(":", 1)[0]
        code, _status = _RELATIONSHIP_CODES.get(
            head, ("P6_ACTIVITY_DISSOLVE_LINK_REFUSED", 409)
        )
        if code == "P6_ACTIVITY_NOT_FOUND":
            return ActivityNotFoundError(text.split(":", 1)[1].strip() if ":" in text else "")
        return ActivityDissolveLinkRefusedError(code, head)

    @staticmethod
    def _refused_delete(exc: ActivityOperationError) -> ActivityDissolveError:
        """The delete half's code, with its counter payload kept and its prose dropped."""

        text = str(exc).strip()
        head, _, payload = text.partition(":")
        code, _status = _OPERATION_CODES.get(head, ("P6_ACTIVITY_DISSOLVE_DELETE_REFUSED", 409))
        detail: dict[str, Any] = {}
        if payload.startswith("{"):
            try:
                parsed = json.loads(payload)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                # Only the counters the engine reported; the table names behind them stay server-side.
                detail = {
                    str(key): int(value)
                    for key, value in parsed.items()
                    if isinstance(value, int) or (isinstance(value, str) and value.isdigit())
                }
        if code == "P6_ACTIVITY_NOT_FOUND":
            return ActivityNotFoundError(payload.strip())
        return ActivityDissolveRefusalError(code, head, detail=detail)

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


# The transport map for every code this module can raise, so the route answers a refusal with the
# status the contract request names rather than a blanket 422.
DISSOLVE_ERROR_STATUS: dict[str, int] = {
    "P6_ACTIVITY_NOT_FOUND": 404,
    "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS": 409,
    "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH": 422,
    "P6_ACTIVITY_DISSOLVE_DUPLICATE_LINK": 409,
    "P6_ACTIVITY_DISSOLVE_CREATES_CYCLE": 409,
    "P6_ACTIVITY_DISSOLVE_SELF_LINK": 409,
    "P6_ACTIVITY_DISSOLVE_LINK_CONFLICT": 409,
    "P6_ACTIVITY_DISSOLVE_LINK_REFUSED": 409,
    "P6_ACTIVITY_DISSOLVE_BLOCKED_DEPENDENCIES": 409,
    "P6_ACTIVITY_DISSOLVE_CONFIRMATION_REQUIRED": 409,
    "P6_ACTIVITY_DISSOLVE_DELETE_REFUSED": 409,
    "P6_ACTIVITY_DISSOLVE_RETAIN_LAG_INVALID": 400,
    "P6_REVISION_CONFLICT": 409,
    "P6_IDEMPOTENCY_KEY_REQUIRED": 400,
    "P6_IDEMPOTENCY_KEY_IN_PROGRESS": 409,
    "P6_ACTIVITY_OPERATION_INVALID": 400,
}


__all__ = [
    "ActivityDissolveAPI",
    "ActivityDissolveError",
    "ActivityDissolveLinkRefusedError",
    "ActivityDissolveRefusalError",
    "ActivityDissolveLagUnitsError",
    "ActivityDissolveRequiresLinksError",
    "ActivityDissolveResult",
    "ActivityNotFoundError",
    "DISSOLVE_ERROR_STATUS",
    "DissolveLink",
]
