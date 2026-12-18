"""Tools > Top Down Estimation (TOOLS-006): the window's reads, plan and apply.

Pure arithmetic lives in :mod:`construction_pm.top_down_estimation`; this module is the one
place that arithmetic meets live project data, a transaction and a clock. Help G57535-02
Ch.11 states the rules it has to honour, and each one is quoted where it is enforced:

* "After you develop a top-down estimate, save the estimate for later reference or use, or
  apply the estimate to the project. If you apply an estimate, remaining labor/nonlabor
  units are updated for activities that are not started or are in progress and activity
  resource assignments within the estimation scope. Completed activities, that is
  activities with remaining units equal to zero, are not affected by top-down estimation.
  Top-down estimations do not affect project expenses." (printed "Page 27 of 31") — the
  scope filter, the exclusion list, and the check that no cost column moved.
* "You must select material resources individually because their units of measure may
  differ." (printed "Page 27 of 31") — the engine refuses a material estimate with no
  resource, so no plan is ever built for one.
* "In the WBS field, click the Browse button to select the WBS element whose activities you
  want to estimate." with "To estimate the entire project, select the root WBS element."
  (printed "Page 176 of 187") — the selected element contributes its whole subtree.
* "To apply top-down estimations to a project, you must have the \"Add/Edit Activities
  Except Relationships\" privilege, which is set in the Security Profiles dialog box."
  (printed "Page 29 of 31") — the HTTP boundary in
  :mod:`construction_pm.http.top_down_estimation_routes` gates this namespace on that box.

What Help leaves open, stated rather than hidden:

* An assignment row's Remaining Units is the figure the reference product's grid displays,
  and CUBI's assignment record can hold it as ``None`` for a row imported with budgeted
  units only. Where it is absent, :func:`_remaining_units` reads remaining units as
  *budgeted units minus actual units* — the same number P6 shows for that record — and says
  so in ``remaining_units_source``.
* Applying a *saved* estimate re-plans against the project's live weights and live activity
  statuses instead of replaying the stored plan, because Help describes the apply as reading
  the weights the project carries now: "P6 Professional distributes the total units to the
  selected activities, using the estimated weights assigned to the project's WBS elements and
  activities" (printed "Page 29 of 31"). The plan that was written is recorded on the receipt
  beside the stored one, so a reader can see both.
* Ch.11's Apply procedure types no estimate name — Save As does — yet "P6 Professional also
  maintains a history of saved top-down estimations" (printed "Page 29 of 31"), so an Apply
  that was never saved is recorded under a name spelled out from the dialog's own fields
  (:func:`_default_name`).
"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Iterator, Mapping, Sequence

from .activity_master_repository import ActivityMasterRepository
from .backend_p0.models import BackendScope
from .p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentRepository,
)
from .p6_resource_master_repository import P6ResourceRepository
from .register_transaction import transaction_scope
from .scheduling.activity import ActivityStatus
from .top_down_estimation import (
    METHOD_FUNCTION_POINT,
    METHOD_PRIOR_EXPERIENCE,
    P6_TOP_DOWN_ESTIMATION_CONTRACT,
    RESOURCE_CLASSES,
    SYSTEM_CHARACTERISTICS,
    ZERO,
    DataAndTransactions,
    EstimationTarget,
    FunctionPointEstimation,
    SystemCharacteristics,
    TopDownEstimate,
    TopDownEstimationError,
    catalogue,
    distribute,
    estimate_from_payload,
    quantize_units,
)
from .top_down_estimation_persistence import (
    WEIGHT_SCOPES,
    WEIGHT_SCOPE_ACTIVITY,
    WEIGHT_SCOPE_WBS,
    EstimateRecord,
    EstimationWeight,
    TopDownEstimationPersistenceError,
    TopDownEstimationRegister,
    _Scope,
)
from .wbs_master_repository import WBSMasterRepository

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200

# What the Function Point Estimation dialog's two Calculate buttons send: one half calculated from
# the table or the fourteen characteristics, the other half carried in from the field. A fourth
# name is refused (``TOP_DOWN_FIELD_UNKNOWN``) rather than ignored, because Ch.11 steps 6-7 make the
# two sources distinct — silently dropping one would compute UFP or TDI from something else.
FUNCTION_POINT_BODY_FIELDS = frozenset(
    {"counts", "ufp", "characteristics", "tdi", "average_productivity"}
)

# The two method names as Ch.14's dialog reference spells them (printed "Page 176 of 187":
# "Prior Experience: Choose this option …" / "Function Point: Choose this option …"), used
# when an Apply needs a history row named and the caller never typed one.
METHOD_LABEL_PRIOR_EXPERIENCE = "Prior Experience"
METHOD_LABEL_FUNCTION_POINT = "Function Point"

HELP_SCOPE_SENTENCE = (
    "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not "
    "started or are in progress and activity resource assignments within the estimation "
    "scope. Completed activities, that is activities with remaining units equal to zero, "
    "are not affected by top-down estimation.\" (printed \"Page 27 of 31\")"
)
HELP_EXPENSE_SENTENCE = (
    "Ch.11: \"Top-down estimations do not affect project expenses.\" "
    "(printed \"Page 27 of 31\")"
)
HELP_WEIGHT_SENTENCE = (
    "Ch.11: \"you must first assign estimation weights to WBS elements and activities\" "
    "(printed \"Page 27 of 31\")"
)
HELP_PRIVILEGE_SENTENCE = (
    'Ch.11: "To apply top-down estimations to a project, you must have the "Add/Edit '
    'Activities Except Relationships" privilege, which is set in the Security Profiles '
    'dialog box." (printed "Page 29 of 31")'
)

# The activity states Help lets receive units. Anything else is reported as an exclusion,
# with the sentence above attached to it.
ELIGIBLE_STATUSES: frozenset[str] = frozenset(
    {ActivityStatus.NOT_STARTED.value, ActivityStatus.IN_PROGRESS.value}
)


class TopDownEstimationServiceError(ValueError):
    """A refusal this layer states, carrying the rows or ids that caused it."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, **self.detail}


def _status(value: Any) -> str:
    """``ActivityMaster.status`` as the corpus spells it, enum or plain text alike."""

    return str(getattr(value, "value", value) or "")


def _weight_map(rows: Sequence[EstimationWeight]) -> dict[str, dict[str, Decimal]]:
    out: dict[str, dict[str, Decimal]] = {WEIGHT_SCOPE_WBS: {}, WEIGHT_SCOPE_ACTIVITY: {}}
    for row in rows:
        bucket = out.get(row.scope_kind)
        if bucket is not None:
            bucket[row.scope_id] = row.weight
    return out


def _remaining_units(assignment: P6ResourceAssignment) -> tuple[Decimal, str]:
    """The number Help's scope rule is decided on, and where it came from.

    ``stored`` is the assignment's own Remaining Units column. ``budget_minus_actual`` is
    the documented inference for a row that carries budgeted units but no remaining figure.
    ``zero`` is a row that carries neither, which can only ever take a zero share.
    """

    stored = assignment.remaining_units
    if stored is not None:
        return (max(Decimal(stored), ZERO), "stored")
    budget = assignment.units
    if budget is None:
        return (ZERO, "zero")
    actual = assignment.actual_units or ZERO
    return (max(Decimal(budget) - Decimal(actual), ZERO), "budget_minus_actual")


def _text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _required_name(name: Any) -> str:
    text = _text(name).strip()
    if not text:
        raise TopDownEstimationServiceError("ESTIMATE_NAME_REQUIRED")
    if len(text) > 120:
        raise TopDownEstimationServiceError("ESTIMATE_NAME_TOO_LONG", {"length": len(text)})
    return text


def _default_name(estimate: TopDownEstimate, created_at: str) -> str:
    """A history name for an Apply that was never saved under one, from the dialog's fields."""

    method = (
        METHOD_LABEL_FUNCTION_POINT
        if estimate.method == METHOD_FUNCTION_POINT
        else METHOD_LABEL_PRIOR_EXPERIENCE
    )
    resource = estimate.resource_id or estimate.resource_class
    return f"Top-down {method} for {estimate.wbs_id} ({resource}) at {created_at}"[:120]


@contextmanager
def _refusals() -> Iterator[None]:
    """One error family for the HTTP boundary: engine, register and service refusals alike."""

    try:
        yield
    except (TopDownEstimationError, TopDownEstimationPersistenceError) as exc:
        raise TopDownEstimationServiceError(
            exc.code, getattr(exc, "detail", {}) or {}
        ) from exc


class _NoTransaction:
    """The wrapper for a connection this service does not own, or a store with nothing to commit."""

    def __enter__(self) -> None:
        return None

    def __exit__(self, *_: object) -> bool:
        return False


@dataclass(frozen=True)
class TopDownEstimationService:
    """The Tools window: what it shows, what Save As stores, what Apply writes.

    ``connection`` is the same connection the master repositories use, so an Apply lands in
    one transaction; it is optional because an in-memory register has nothing to commit, and
    a PostgreSQL request-scoped proxy is already inside its transaction.
    ``estimation_id_factory`` lets a caller fix the history id; the default derives it from
    the scope, the clock and the name so two saves cannot collide.
    """

    activities: ActivityMasterRepository
    wbs: WBSMasterRepository
    assignments: P6ResourceAssignmentRepository
    resources: P6ResourceRepository | None
    register: TopDownEstimationRegister
    connection: Any | None = None
    clock: Callable[[], datetime] | None = None
    estimation_id_factory: Callable[[BackendScope, str], str] | None = None

    # -- the dialog's reads --------------------------------------------------

    def catalogue(self) -> dict[str, Any]:
        """The vocabularies the window is built from, with the basis for any omitted numbers."""

        return catalogue()

    def row(
        self,
        scope: BackendScope,
        *,
        wbs_id: str | None = None,
        resource_id: str | None = None,
    ) -> dict[str, Any]:
        """The Top Down Estimation dialog box's own fields (Ch.14, printed "Page 176 of 187").

        "WBS … Total Activities … Resource … Current Units" are what the reference product
        shows before an estimate is typed, so this read answers those four, the WBS browse
        options, and the estimation weights the scope rule depends on.
        """

        with _refusals():
            elements = self._elements(scope)
            selected = self._resolve_wbs(elements, wbs_id)
            subtree = self._subtree(elements, selected.wbs_id)
            activities = [
                activity
                for activity in self.activities.list(scope)
                if activity.wbs_id in subtree
            ]
            resources = self._resource_index(scope)
            chosen: Any | None = None
            if resource_id is not None and resource_id != "":
                chosen = resources.get(resource_id)
                if chosen is None:
                    raise TopDownEstimationServiceError(
                        "TOP_DOWN_RESOURCE_NOT_FOUND", {"resource_id": resource_id}
                    )
            by_activity: dict[str, list[P6ResourceAssignment]] = {}
            for assignment in self.assignments.list(scope):
                by_activity.setdefault(assignment.activity_id, []).append(assignment)
            weights = _weight_map(self.register.weights(scope.tenant_id, scope.project_id))
            units_by_class: dict[str, Decimal] = {key: ZERO for key in RESOURCE_CLASSES}
            eligible_activities = 0
            for activity in activities:
                if _status(activity.status) not in ELIGIBLE_STATUSES:
                    continue
                rows = by_activity.get(activity.activity_id, ())
                remaining_by_assignment = [
                    _remaining_units(row)[0]
                    for row in rows
                    if chosen is None or row.resource_id == chosen.resource_id
                ]
                if not remaining_by_assignment:
                    continue
                if sum(remaining_by_assignment, start=ZERO) <= ZERO:
                    continue
                eligible_activities += 1
                for row in rows:
                    if chosen is not None and row.resource_id != chosen.resource_id:
                        continue
                    resource = resources.get(row.resource_id)
                    if resource is None:
                        continue
                    bucket = units_by_class.get(resource.resource_type)
                    if bucket is None:
                        continue
                    units_by_class[resource.resource_type] = bucket + _remaining_units(row)[0]
            shown = (
                sum(
                    (units_by_class[key] for key in RESOURCE_CLASSES if key != "material"),
                    start=ZERO,
                )
                if chosen is None
                else units_by_class.get(chosen.resource_type, ZERO)
            )
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "wbs_options": [
                    {
                        "wbs_id": element.wbs_id,
                        "code": element.code,
                        "name": element.name,
                        "sequence_number": element.sequence_number,
                        "parent_wbs_id": element.parent_wbs_id,
                        "is_root": element.parent_wbs_id is None,
                        "activities": sum(
                            1 for activity in activities if activity.wbs_id == element.wbs_id
                        ),
                        "weight": (
                            None
                            if element.wbs_id not in weights[WEIGHT_SCOPE_WBS]
                            else str(weights[WEIGHT_SCOPE_WBS][element.wbs_id])
                        ),
                    }
                    for element in elements
                ],
                "selected_wbs": {
                    "wbs_id": selected.wbs_id,
                    "code": selected.code,
                    "name": selected.name,
                    "elements_in_scope": len(subtree),
                    "total_activities": len(activities),
                },
                "resource": (
                    None
                    if chosen is None
                    else {
                        "resource_id": chosen.resource_id,
                        "name": chosen.name,
                        "resource_type": chosen.resource_type,
                        "unit_of_measure": chosen.unit_of_measure,
                    }
                ),
                "resource_options": [
                    {
                        "resource_id": resource.resource_id,
                        "name": resource.name,
                        "resource_type": resource.resource_type,
                        "unit_of_measure": resource.unit_of_measure,
                    }
                    for resource in sorted(resources.values(), key=lambda row: row.resource_id)
                ],
                "current_units": str(quantize_units(shown)),
                "units_by_class": {
                    key: str(quantize_units(value)) for key, value in units_by_class.items()
                },
                "eligible_activities": eligible_activities,
                "weights_recorded": {
                    WEIGHT_SCOPE_WBS: len(weights[WEIGHT_SCOPE_WBS]),
                    WEIGHT_SCOPE_ACTIVITY: len(weights[WEIGHT_SCOPE_ACTIVITY]),
                },
                "resource_classes": list(RESOURCE_CLASSES),
                "methods": [METHOD_PRIOR_EXPERIENCE, METHOD_FUNCTION_POINT],
                "privilege": {
                    "key": "project.add_edit_activities_except_relationships",
                    "help": HELP_PRIVILEGE_SENTENCE,
                },
            }

    def weights(self, scope: BackendScope) -> dict[str, Any]:
        """Every recorded estimation weight, named against the live WBS and activities."""

        with _refusals():
            names = {element.wbs_id: element.name for element in self.wbs.list(scope)}
            names.update(
                {activity.activity_id: activity.name for activity in self.activities.list(scope)}
            )
            rows = []
            for weight in self.register.weights(scope.tenant_id, scope.project_id):
                row = weight.as_row()
                row["name"] = names.get(weight.scope_id, "")
                rows.append(row)
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "scope_kinds": list(WEIGHT_SCOPES),
                "help": HELP_WEIGHT_SENTENCE,
                "weights": rows,
            }

    def history(
        self,
        scope: BackendScope,
        *,
        wbs_id: str | None = None,
        method: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        """The Estimation History dialog box's list (Ch.14, printed "Page 73 of 187")."""

        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise TopDownEstimationServiceError("TOP_DOWN_LIMIT_INVALID", {"limit": limit})
        bounded = min(limit, MAX_LIST_LIMIT)
        with _refusals():
            records = self.register.records(
                scope.tenant_id, scope.project_id, wbs_id=wbs_id, method=method, limit=bounded
            )
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "limit": bounded,
                "max_limit": MAX_LIST_LIMIT,
                "estimates": [record.as_row() for record in records],
            }

    def open_record(self, scope: BackendScope, estimation_id: str) -> dict[str, Any]:
        """One saved estimate: General, Detail and Assumptions & Notes together."""

        with _refusals():
            record = self.register.record(scope.tenant_id, scope.project_id, estimation_id)
            if record is None:
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_ESTIMATE_NOT_FOUND", {"estimation_id": estimation_id}
                )
            return record.as_receipt()

    # -- the weight register -------------------------------------------------

    def put_weights(
        self, scope: BackendScope, rows: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        """Store the estimation weights the distribution depends on.

        Each row is ``{"scope_kind": "wbs"|"activity", "scope_id": ..., "weight": ...}``. An
        id that is not in this project's WBS or Activity Master is refused by name: a weight
        is an input to a distribution, so a stray id would silently change how somebody
        else's estimate splits.
        """

        if isinstance(rows, (str, bytes)) or not isinstance(rows, Sequence) or not rows:
            raise TopDownEstimationServiceError("TOP_DOWN_WEIGHTS_EMPTY")
        with _refusals():
            wbs_ids = {element.wbs_id for element in self.wbs.list(scope)}
            activity_ids = {
                activity.activity_id for activity in self.activities.list(scope)
            }
            unknown: list[dict[str, Any]] = []
            weights: list[EstimationWeight] = []
            for entry in rows:
                if not isinstance(entry, Mapping):
                    raise TopDownEstimationServiceError("TOP_DOWN_WEIGHT_ROW_INVALID")
                kind = str(entry.get("scope_kind") or "")
                scope_id = str(entry.get("scope_id") or "").strip()
                if kind not in WEIGHT_SCOPES or not scope_id:
                    raise TopDownEstimationServiceError(
                        "TOP_DOWN_WEIGHT_ROW_INVALID",
                        {"scope_kind": kind, "scope_id": scope_id},
                    )
                if (kind == WEIGHT_SCOPE_WBS and scope_id not in wbs_ids) or (
                    kind == WEIGHT_SCOPE_ACTIVITY and scope_id not in activity_ids
                ):
                    unknown.append({"scope_kind": kind, "scope_id": scope_id})
                    continue
                weights.append(
                    EstimationWeight(
                        tenant_id=scope.tenant_id,
                        project_id=scope.project_id,
                        scope_kind=kind,
                        scope_id=scope_id,
                        weight=entry.get("weight"),  # type: ignore[arg-type]
                    )
                )
            if unknown:
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_WEIGHT_TARGET_UNKNOWN",
                    {"targets": unknown, "help": HELP_WEIGHT_SENTENCE},
                )
            with self._transaction():
                stored = self.register.put_weights(weights)
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "updated": len(stored),
                "weights": [weight.as_row() for weight in stored],
            }

    def delete_weight(
        self, scope: BackendScope, *, scope_kind: str, scope_id: str
    ) -> dict[str, Any]:
        """Forget one weight, after which a multi-member level refuses its distribution."""

        if scope_kind not in WEIGHT_SCOPES:
            raise TopDownEstimationServiceError(
                "TOP_DOWN_WEIGHT_SCOPE_KIND_INVALID", {"scope_kind": scope_kind}
            )
        with _refusals():
            with self._transaction():
                removed = self.register.delete_weight(
                    scope.tenant_id, scope.project_id, scope_kind, scope_id
                )
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "deleted": removed,
                "scope_kind": scope_kind,
                "scope_id": scope_id,
            }

    # -- the function-point buttons ------------------------------------------

    def function_points(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """What the Function Point Estimation dialog's Calculate buttons produce.

        UFP arrives either from the field or from the Data and Transactions table; TDI
        either from the field or from the fourteen system characteristics. Nothing is
        stored: Ch.11 step 7 only says the value "is listed in the Unadjusted Function Point
        Count (UFP) field" (printed "Page 28 of 31"), and Close leaves the arithmetic in the
        estimate the caller then saves or applies.
        """

        if not isinstance(payload, Mapping):
            raise TopDownEstimationServiceError("TOP_DOWN_BODY_INVALID")
        # The same discipline as the estimate body: a field this dialog does not read is refused
        # out loud, because silently ignoring it would calculate the number from other inputs than
        # the ones the user typed.
        unknown = sorted(
            key for key in payload
            if not isinstance(key, str) or key not in FUNCTION_POINT_BODY_FIELDS
        )
        if unknown:
            raise TopDownEstimationServiceError(
                "TOP_DOWN_FIELD_UNKNOWN",
                {"fields": unknown, "accepted": sorted(FUNCTION_POINT_BODY_FIELDS)},
            )
        with _refusals():
            counts = payload.get("counts")
            table: DataAndTransactions | None = None
            if counts is not None:
                table = DataAndTransactions(counts=counts)  # type: ignore[arg-type]
                ufp = table.unadjusted_function_points()
                ufp_source = "calculated"
            elif payload.get("ufp") is not None:
                ufp = payload.get("ufp")
                ufp_source = "entered"
            else:
                raise TopDownEstimationServiceError("TOP_DOWN_UFP_MISSING")
            characteristics = payload.get("characteristics")
            scored: SystemCharacteristics | None = None
            if characteristics is not None:
                scored = SystemCharacteristics(values=characteristics)  # type: ignore[arg-type]
                tdi = scored.total_degree_of_influence()
                tdi_source = "calculated"
            elif payload.get("tdi") is not None:
                tdi = payload.get("tdi")
                tdi_source = "entered"
            else:
                raise TopDownEstimationServiceError("TOP_DOWN_TDI_MISSING")
            points = FunctionPointEstimation(
                ufp=ufp,  # type: ignore[arg-type]
                tdi=tdi,  # type: ignore[arg-type]
                average_productivity=payload.get("average_productivity"),  # type: ignore[arg-type]
            )
            row = points.as_row()
            row["ufp_source"] = ufp_source
            row["tdi_source"] = tdi_source
            row["characteristics_counted"] = len(SYSTEM_CHARACTERISTICS)
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "function_points": row,
                "data_and_transactions": [] if table is None else list(table.rows()),
                "system_characteristics": [] if scored is None else list(scored.rows()),
            }

    # -- the three buttons that act on an estimate -----------------------------

    def plan(self, scope: BackendScope, payload: Mapping[str, Any]) -> dict[str, Any]:
        """The distribution this estimate would write; stores nothing, changes nothing."""

        with _refusals():
            estimate = estimate_from_payload(payload)
            allocation = self._allocate(scope, estimate)
            return {
                "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
                "estimate": self._estimate_row(estimate),
                "plan": allocation.as_payload(),
            }

    def save(
        self,
        scope: BackendScope,
        payload: Mapping[str, Any],
        *,
        name: Any,
        assumptions: Any = "",
        notes: Any = "",
    ) -> dict[str, Any]:
        """Ch.11 step 13: "Click Save As to save the estimate without applying it."

        "Without applying it" is the whole contract of this method — the plan is computed so
        the history record can show what the estimate meant at the time, and no assignment
        row is touched.
        """

        with _refusals():
            estimate = estimate_from_payload(payload)
            allocation = self._allocate(scope, estimate)
            record = self._record(
                scope, estimate, allocation, name=name, assumptions=assumptions, notes=notes
            )
            with self._transaction():
                stored = self.register.save_record(record)
            return stored.as_receipt()

    def apply(
        self,
        scope: BackendScope,
        payload: Mapping[str, Any],
        *,
        name: Any = None,
        assumptions: Any = "",
        notes: Any = "",
        confirm: Any = False,
    ) -> dict[str, Any]:
        """Ch.11 step 14: Apply, then "Click Yes when prompted to confirm".

        ``confirm`` is that click: an Apply body without it is refused before any row is
        read for writing. The estimate is also put on the history register, because the
        reference product keeps a history of what was applied.
        """

        _require_confirmation(confirm)
        with _refusals():
            estimate = estimate_from_payload(payload)
            allocation = self._allocate(scope, estimate)
            now = self._now_text()
            label = name if _text(name).strip() else _default_name(estimate, now)
            record = self._record(
                scope,
                estimate,
                allocation,
                name=label,
                assumptions=assumptions,
                notes=notes,
                created_at=now,
            )
            with self._transaction():
                self.register.save_record(record)
                rows = self._write(scope, allocation)
                stored = self.register.mark_applied(
                    scope.tenant_id,
                    scope.project_id,
                    record.estimation_id,
                    applied_at=self._now_text(),
                )
            if stored is None:  # pragma: no cover - the save above is in the same block
                raise TopDownEstimationServiceError("TOP_DOWN_ESTIMATE_NOT_FOUND")
            return self._receipt(
                stored, allocation, rows, estimation_id=stored.estimation_id
            )

    def apply_saved(
        self, scope: BackendScope, estimation_id: str, *, confirm: Any = False
    ) -> dict[str, Any]:
        """Ch.11's second procedure: History, select the estimate, click Apply.

        The estimate's own numbers are replayed; the weights, activity statuses and
        remaining units are read live, so a project that changed since the save distributes
        differently and the receipt says so beside the plan that was stored.
        """

        _require_confirmation(confirm)
        with _refusals():
            record = self.register.record(scope.tenant_id, scope.project_id, estimation_id)
            if record is None:
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_ESTIMATE_NOT_FOUND", {"estimation_id": estimation_id}
                )
            allocation = self._allocate(scope, record.estimate)
            with self._transaction():
                rows = self._write(scope, allocation)
                stored = self.register.mark_applied(
                    scope.tenant_id,
                    scope.project_id,
                    estimation_id,
                    applied_at=self._now_text(),
                )
            if stored is None:  # pragma: no cover - the record was read moments ago
                raise TopDownEstimationServiceError("TOP_DOWN_ESTIMATE_NOT_FOUND")
            receipt = self._receipt(stored, allocation, rows, estimation_id=estimation_id)
            receipt["from_history"] = True
            receipt["stored_plan"] = dict(record.plan or {})
            return receipt

    # -- internals -------------------------------------------------------------

    def _record(
        self,
        scope: BackendScope,
        estimate: TopDownEstimate,
        allocation: Any,
        *,
        name: Any,
        assumptions: Any,
        notes: Any,
        created_at: str | None = None,
    ) -> EstimateRecord:
        created_at = created_at or self._now_text()
        label = _required_name(name)
        record = EstimateRecord(
            estimation_id=self._new_estimation_id(scope, label, created_at),
            scope=_Scope(tenant_id=scope.tenant_id, project_id=scope.project_id),
            name=label,
            estimate=estimate,
            adjusted_units=estimate.adjusted_units,
            total_activities=allocation.activity_count,
            created_at=created_at,
            assumptions=_text(assumptions),
            notes=_text(notes),
            plan=allocation.as_payload(),
        )
        record.validate()
        return record

    def _receipt(
        self,
        record: EstimateRecord,
        allocation: Any,
        rows: Sequence[dict[str, Any]],
        *,
        estimation_id: str,
    ) -> dict[str, Any]:
        return {
            "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
            "applied": True,
            "estimation_id": estimation_id,
            "name": record.name,
            "estimate": self._estimate_row(record.estimate),
            "activities_updated": allocation.activity_count,
            "assignments_updated": len(rows),
            "total_units": str(allocation.total_units),
            "rows": list(rows),
            "excluded": list(allocation.excluded),
            "activity_totals": list(allocation.activity_totals),
            "applied_at": record.applied_at,
            "apply_count": record.apply_count,
            "cost_written": False,
            "cost_help": HELP_EXPENSE_SENTENCE,
            # Stated on every receipt, not only on History ▸ Apply, so a client can tell which
            # procedure wrote without inferring it from a field that happens to be absent.
            "from_history": False,
        }

    def _elements(self, scope: BackendScope) -> tuple[Any, ...]:
        return tuple(
            sorted(self.wbs.list(scope), key=lambda row: (row.sequence_number, row.code))
        )

    def _resolve_wbs(self, elements: Sequence[Any], wbs_id: str | None) -> Any:
        if wbs_id:
            for element in elements:
                if element.wbs_id == wbs_id:
                    return element
            raise TopDownEstimationServiceError(
                "TOP_DOWN_WBS_NOT_FOUND", {"wbs_id": wbs_id, "help": HELP_WEIGHT_SENTENCE}
            )
        # No WBS chosen: the root is what Help's "To estimate the entire project, select the
        # root WBS element" describes, and it is the only element that always exists.
        for element in elements:
            if element.parent_wbs_id is None:
                return element
        if elements:
            return elements[0]
        raise TopDownEstimationServiceError("TOP_DOWN_WBS_NOT_FOUND", {"wbs_id": ""})

    def _subtree(self, elements: Sequence[Any], root_id: str) -> set[str]:
        """The chosen element plus every descendant beneath it."""

        children: dict[str, list[str]] = {}
        for element in elements:
            if element.parent_wbs_id:
                children.setdefault(element.parent_wbs_id, []).append(element.wbs_id)
        found: set[str] = {root_id}
        frontier = [root_id]
        while frontier:
            parent = frontier.pop()
            for child in children.get(parent, ()):
                if child in found:
                    continue
                found.add(child)
                frontier.append(child)
        return found

    def _resource_index(self, scope: BackendScope) -> dict[str, Any]:
        if self.resources is None:
            return {}
        return {
            resource.resource_id: resource
            for resource in self.resources.list(
                scope.tenant_id, scope.project_id, scope.project_revision
            )
        }

    def _qualifies(
        self,
        assignment: P6ResourceAssignment,
        resources: Mapping[str, Any],
        estimate: TopDownEstimate,
    ) -> bool:
        """Is this assignment inside the estimate's scope: the chosen resource, and its class?"""

        if estimate.resource_id and assignment.resource_id != estimate.resource_id:
            return False
        resource = resources.get(assignment.resource_id)
        if resource is None:
            # A resource the master does not know belongs to no class, so it takes nothing.
            return False
        return resource.resource_type == estimate.resource_class

    def _targets(
        self, scope: BackendScope, estimate: TopDownEstimate
    ) -> tuple[list[EstimationTarget], list[dict[str, Any]]]:
        """The assignments in scope, plus every activity left out and the sentence that says why."""

        elements = self._elements(scope)
        subtree = self._subtree(elements, estimate.wbs_id)
        activities = [
            activity for activity in self.activities.list(scope) if activity.wbs_id in subtree
        ]
        resources = self._resource_index(scope)
        if estimate.resource_id and estimate.resource_id not in resources:
            raise TopDownEstimationServiceError(
                "TOP_DOWN_RESOURCE_NOT_FOUND",
                {"resource_id": estimate.resource_id, "wbs_id": estimate.wbs_id},
            )
        weights = _weight_map(self.register.weights(scope.tenant_id, scope.project_id))
        by_activity: dict[str, list[P6ResourceAssignment]] = {}
        for assignment in self.assignments.list(scope):
            by_activity.setdefault(assignment.activity_id, []).append(assignment)
        targets: list[EstimationTarget] = []
        excluded: list[dict[str, Any]] = []
        for activity in sorted(
            activities, key=lambda row: (str(row.wbs_id or ""), row.activity_id)
        ):
            status = _status(activity.status)
            if status not in ELIGIBLE_STATUSES:
                excluded.append(
                    {
                        "activity_id": activity.activity_id,
                        "wbs_id": activity.wbs_id,
                        "status": status,
                        "reason": (
                            "completed"
                            if status == ActivityStatus.COMPLETED.value
                            else "status_not_in_scope"
                        ),
                        "help": HELP_SCOPE_SENTENCE,
                    }
                )
                continue
            rows = by_activity.get(activity.activity_id, ())
            qualifying = sorted(
                (
                    row
                    for row in rows
                    if self._qualifies(row, resources, estimate)
                ),
                key=lambda row: row.assignment_id,
            )
            if not qualifying:
                excluded.append(
                    {
                        "activity_id": activity.activity_id,
                        "wbs_id": activity.wbs_id,
                        "status": status,
                        "reason": (
                            "no_assignments_in_class" if rows else "no_assignments"
                        ),
                        "resource_class": estimate.resource_class,
                        "help": HELP_SCOPE_SENTENCE,
                    }
                )
                continue
            remaining = sum(
                (_remaining_units(row)[0] for row in qualifying), start=ZERO
            )
            if remaining <= ZERO:
                excluded.append(
                    {
                        "activity_id": activity.activity_id,
                        "wbs_id": activity.wbs_id,
                        "status": status,
                        "reason": "zero_remaining_units",
                        "remaining_units": str(remaining),
                        "help": HELP_SCOPE_SENTENCE,
                    }
                )
                continue
            for row in qualifying:
                value, source = _remaining_units(row)
                resource = resources.get(row.resource_id)
                wbs_id = str(activity.wbs_id or "")
                targets.append(
                    EstimationTarget(
                        activity_id=activity.activity_id,
                        wbs_id=wbs_id,
                        assignment_id=row.assignment_id,
                        resource_id=row.resource_id,
                        resource_class=estimate.resource_class,
                        status=status,
                        unit=row.unit or (None if resource is None else resource.unit_of_measure),
                        remaining_units=value,
                        remaining_units_source=source,
                        activity_weight=weights[WEIGHT_SCOPE_ACTIVITY].get(
                            activity.activity_id
                        ),
                        wbs_weight=weights[WEIGHT_SCOPE_WBS].get(wbs_id),
                        planned_cost=row.planned_cost,
                        remaining_cost=row.remaining_cost,
                    )
                )
        return targets, excluded

    def _allocate(self, scope: BackendScope, estimate: TopDownEstimate) -> Any:
        targets, excluded = self._targets(scope, estimate)
        if not targets:
            raise TopDownEstimationServiceError(
                "TOP_DOWN_NO_ELIGIBLE_ACTIVITIES",
                {
                    "wbs_id": estimate.wbs_id,
                    "resource_class": estimate.resource_class,
                    "excluded": excluded,
                    "help": HELP_SCOPE_SENTENCE,
                },
            )
        return distribute(estimate, targets, excluded)

    def _write(
        self, scope: BackendScope, allocation: Any
    ) -> list[dict[str, Any]]:
        """Move Remaining Units onto each planned assignment, proving nothing else moved.

        ``record_progress_units`` is the only seam used here, and it is the seam that
        touches exactly those two progress columns. The read-back check is what lets the
        receipt say ``cost_written: false`` as an observed fact rather than an intention:
        Help's own sentence is that "Top-down estimations do not affect project expenses".
        """

        rows: list[dict[str, Any]] = []
        planned = list(
            zip(allocation.rows, allocation.allocations, allocation.split_basis)
        )
        for target, amount, basis in planned:
            current = self.assignments.get(scope, target.assignment_id)
            if current is None:
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_ASSIGNMENT_NOT_FOUND",
                    {
                        "assignment_id": target.assignment_id,
                        "activity_id": target.activity_id,
                    },
                )
            after = self.assignments.record_progress_units(
                scope, target.assignment_id, remaining_units=Decimal(amount)
            )
            moved = [
                column
                for column in ("units", "actual_units", "planned_cost", "actual_cost", "remaining_cost")
                if getattr(current, column) != getattr(after, column)
            ]
            if moved:
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_COST_COLUMN_MOVED",
                    {
                        "assignment_id": target.assignment_id,
                        "columns": moved,
                        "help": HELP_EXPENSE_SENTENCE,
                    },
                )
            if Decimal(after.remaining_units or ZERO) != quantize_units(amount):
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_APPLY_WRITE_FAILED", {"assignment_id": target.assignment_id}
                )
            row = target.as_row(quantize_units(amount), basis)
            row["remaining_units_stored"] = str(after.remaining_units)
            row["cost_columns_unchanged"] = True
            rows.append(row)
        return rows

    def _estimate_row(self, estimate: TopDownEstimate) -> dict[str, Any]:
        return {
            "resource_class": estimate.resource_class,
            "method": estimate.method,
            "wbs_id": estimate.wbs_id,
            "resource_id": estimate.resource_id,
            "units": str(estimate.declared_units),
            "adjustment_percent": (
                None
                if estimate.adjustment_percent is None
                else str(estimate.adjustment_percent)
            ),
            "adjusted_units": str(estimate.adjusted_units),
            "apply_adjustment": estimate.adjustment_percent is not None,
            "function_points": (
                None
                if estimate.function_points is None
                else estimate.function_points.as_row()
            ),
        }

    def _new_estimation_id(self, scope: BackendScope, name: str, created_at: str) -> str:
        if self.estimation_id_factory is not None:
            return self.estimation_id_factory(scope, created_at)
        seed = (
            f"{scope.tenant_id}|{scope.project_id}|{scope.project_revision}|"
            f"{created_at}|{name}"
        )
        return "td-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]

    def _now_text(self) -> str:
        now = self.clock() if self.clock is not None else datetime.now(timezone.utc)
        if not isinstance(now, datetime):
            return str(now)
        return now.isoformat()

    def _transaction(self) -> Any:
        connection = self.connection
        if connection is None or not hasattr(connection, "execute"):
            # An in-memory register has nothing to commit; its own dict is the store.
            return _NoTransaction()
        # The shared register rule: BEGIN IMMEDIATE and commit on SQLite, a savepoint inside the
        # request transaction on PostgreSQL, nothing for a connection this helper does not speak.
        # An Apply is all-or-nothing, and a half-applied estimate is a project whose units nobody
        # can account for.
        return transaction_scope(connection)


def _require_confirmation(confirm: Any) -> None:
    """Help's "Click Yes when prompted to confirm", as the body field the dialog sends."""

    if confirm is True or confirm == 1:
        return
    if isinstance(confirm, str) and confirm.strip().lower() in {"yes", "y", "true", "1"}:
        return
    raise TopDownEstimationServiceError("TOP_DOWN_CONFIRMATION_REQUIRED")


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "ELIGIBLE_STATUSES",
    "HELP_EXPENSE_SENTENCE",
    "HELP_PRIVILEGE_SENTENCE",
    "HELP_SCOPE_SENTENCE",
    "HELP_WEIGHT_SENTENCE",
    "MAX_LIST_LIMIT",
    "TopDownEstimationService",
    "TopDownEstimationServiceError",
]
