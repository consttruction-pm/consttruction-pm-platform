"""The Leveling Log: an immutable record of one resource-leveling run (SCH-005).

Oracle P6 does not treat leveling as a silent side effect of scheduling. Tools >
Level Resources carries the options that bound the run and, in step 6 of "Level
resources" (G57535-02 Ch.6, ``pages.txt`` index 301, printed "Page 39 of 61"),
"Mark the **Log to File** checkbox to record your leveling results in a log file".
The same chapter states what the record must contain beyond the moves: "If any
resource assignment fails leveling, **it is noted in the leveling report**, even in
cases where the driving resources succeed" (index 302, printed "Page 40 of 61").

This module is that record, as a typed document. It is *derived*, never authored:
:func:`leveling_log_from_run` takes the objects the leveling engine already
returns -- :class:`~construction_pm.scheduling.resource_leveling.LevelingShift`,
``BackwardLevelingShift``, the ``SchedulerLevelingInput`` options/capacities and the
final CPM activities -- and nothing else. A log that could not be produced by a real
run cannot be written at all, which is what keeps the surface from becoming a form
that stores whatever the client typed.

Sections, each traceable to a committed page:

* ``options`` -- the run's bounds: "Level All Resources" / Select Resources,
  "Level Resources Only Within Activity Total Float", "Preserve Minimum Float When
  Leveling", "Max Percent to Overallocate Resources", "preserve scheduled early and
  late dates" (indices 301, 299) and the priority list with its directions (index
  300), plus "Consider assignments in other projects with priority equal/higher
  than" (index 616, "Level Resources dialog box").
* ``capacity`` -- what was over-allocated before the run: resource, period, demand,
  base and effective capacity, excess. Effective capacity is the base plus the
  Max Percent to Overallocate allowance, exactly as
  :func:`~construction_pm.scheduling.resource_leveling.detect_over_allocations`
  computes it, so the log and the engine can never disagree about a conflict.
* ``moves`` -- forward and backward shifts, with the dates they produced and, for
  forward shifts, the float consumed and the float left (``LevelingShift``).
* ``deferred`` -- conflicts the run could not resolve, with the reason. This is the
  "fails leveling" note of index 302; an empty list is a claim of success, so the
  reason codes are enumerated rather than free text. A note comes from one of the two
  ledgers the run actually produced: the activity conflict ledger, or the Resource
  Dependent placement ledger when an assignment failed while its activity moved.
* ``feasibility`` -- the final state: residual over-allocations after rebasing demand
  onto the authoritative result dates, and the counts that make the verdict readable.

Immutability is deliberate. A log is evidence about a run; the register therefore
accepts an insert and a read, and a resubmission of the same run's content is a
replay rather than a second row (see :mod:`construction_pm.leveling_log_persistence`).
There is no update or delete in this contract, and
:func:`LevelingLogService` refuses one with ``LEVELING_LOG_IMMUTABLE``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping, Protocol, Sequence

from .scheduling.resource_dependent_placement import (
    ASSIGNMENT_FAILED,
    demands_at_final_schedule,
)
from .scheduling.resource_leveling import (
    detect_over_allocations,
    is_leveling_activity_included,
    select_leveling_resources,
)

LEVELING_LOG_CONTRACT = "p6-leveling-log.v1"

# A recorded run is addressed by this prefix plus a hex suffix, like every other
# Line 3 document id; the suffix is derived from the run identity, never typed.
LOG_ID_PREFIX = "ll-"

# Vocabulary the leveling engine itself uses; a log may not invent a fifth value.
FORWARD = "forward"
BACKWARD = "backward"
MOVE_DIRECTIONS = (FORWARD, BACKWARD)

# Why a conflict survived the run. Derived from the engine's own inputs:
#  * ``float-limit``   -- within-float leveling or Preserve Minimum Float bounded
#    the move (index 301: "delay activities with resource conflicts only up to
#    their late dates", "the minimum amount of total float you want to maintain").
#  * ``resource-selection`` -- the resource was in conflict but not in the run's
#    selected set ("Level All Resources" cleared, Select Resources used).
#  * ``no-accepted-shift`` -- the resource was selected, the activity was movable,
#    and the engine still returned no accepted shift for the conflict.
#  * ``assignment-placement-failed`` -- the conflict path cannot see this one: a
#    Resource Dependent activity whose *driving* assignment placed successfully has
#    moved, so no pre-run conflict survives to be noted, yet a *nondriving*
#    assignment of the same activity found no window. Index 302 requires exactly this
#    case to be noted "even in cases where the driving resources succeed", so the
#    note is taken from the Shared Core's own placement ledger rather than from the
#    activity ledger, and it names the assignment, its driving flag and the engine's
#    diagnostic code.
DEFERRED_REASONS = (
    "float-limit",
    "resource-selection",
    "no-accepted-shift",
    "assignment-placement-failed",
)

# The one reason that must name an assignment: a deferral of this kind has no
# meaning without the assignment, the flag and the code that produced it.
DEFERRED_ASSIGNMENT_REASON = "assignment-placement-failed"

PRIORITY_SORT_ORDERS = ("ASCENDING", "DESCENDING")

FEASIBILITY_VERDICTS = ("feasible", "over-allocated", "no-capacity-data")


class LevelingLogError(ValueError):
    """Raised when a leveling-log contract is invalid."""

    def __init__(self, code: str, detail: str | None = None, status: int = 400) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.status = status


def _iso(value: object, code: str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raise LevelingLogError(code, repr(value))


def _date_text(value: object, code: str) -> str:
    if not isinstance(value, str) or len(value) != 10:
        raise LevelingLogError(code, repr(value))
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise LevelingLogError(code, repr(value)) from exc
    return value


def _decimal_text(value: object, code: str) -> str:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise LevelingLogError(code, repr(value))
        return str(value)
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise LevelingLogError(code, repr(value))
    try:
        parsed = Decimal(str(value))
    except InvalidOperation as exc:
        raise LevelingLogError(code, repr(value)) from exc
    if not parsed.is_finite():
        raise LevelingLogError(code, repr(value))
    return str(parsed)


def _non_negative_int(value: object, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise LevelingLogError(code, repr(value))
    return value


def _normalize(row: object, **fields: object) -> None:
    """Store a validated value on a frozen record.

    Normalization (Decimal -> canonical text) is part of construction, not a later
    edit, so it bypasses the frozen guard instead of weakening the immutability that
    makes a recorded log trustworthy.
    """

    for name, value in fields.items():
        object.__setattr__(row, name, value)


def _flag(value: object, code: str) -> bool:
    if not isinstance(value, bool):
        raise LevelingLogError(code, repr(value))
    return value


@dataclass(frozen=True)
class RunIdentity:
    """Which calculation this log belongs to, and nothing the client asserted."""

    snapshot_id: str
    snapshot_hash: str
    calculation_identity: str
    calculation_run_identity: str
    project_revision: int
    mode: str
    evaluated_at: str | None = None

    def __post_init__(self) -> None:
        for name in ("snapshot_id", "snapshot_hash", "calculation_identity", "calculation_run_identity"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise LevelingLogError("LEVELING_LOG_RUN_IDENTITY", f"{name}={value!r}")
        _non_negative_int(self.project_revision, "LEVELING_LOG_PROJECT_REVISION")
        if self.mode not in ("DATE_BASED", "TIME_BASED"):
            raise LevelingLogError("LEVELING_LOG_MODE", self.mode)
        if self.evaluated_at is not None:
            if not isinstance(self.evaluated_at, str) or not self.evaluated_at.strip():
                raise LevelingLogError("LEVELING_LOG_EVALUATED_AT", repr(self.evaluated_at))

    def as_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "snapshot_hash": self.snapshot_hash,
            "calculation_identity": self.calculation_identity,
            "calculation_run_identity": self.calculation_run_identity,
            "project_revision": self.project_revision,
            "mode": self.mode,
            "evaluated_at": self.evaluated_at,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "RunIdentity":
        return cls(
            snapshot_id=str(payload["snapshot_id"]),
            snapshot_hash=str(payload["snapshot_hash"]),
            calculation_identity=str(payload["calculation_identity"]),
            calculation_run_identity=str(payload["calculation_run_identity"]),
            project_revision=payload["project_revision"],
            mode=str(payload["mode"]),
            evaluated_at=payload.get("evaluated_at"),
        )


@dataclass(frozen=True)
class PriorityRule:
    """One row of the Leveling Priorities table (index 300)."""

    field_name: str
    sort_order: str

    def __post_init__(self) -> None:
        if not isinstance(self.field_name, str) or not self.field_name.strip():
            raise LevelingLogError("LEVELING_LOG_PRIORITY_FIELD", repr(self.field_name))
        if self.sort_order not in PRIORITY_SORT_ORDERS:
            raise LevelingLogError("LEVELING_LOG_PRIORITY_SORT_ORDER", self.sort_order)

    def as_dict(self) -> dict[str, Any]:
        return {"field_name": self.field_name, "sort_order": self.sort_order}


@dataclass(frozen=True)
class LevelingOptionRecord:
    """The options that bounded the run, in the engine's own terms."""

    level_all_resources: bool = False
    level_within_float: bool = False
    preserve_scheduled_early_and_late_dates: bool = True
    min_float_to_preserve: str = "0"
    over_allocation_percentage: str = "0"
    resource_ids: tuple[str, ...] = ()
    priorities: tuple[PriorityRule, ...] = ()
    external_project_priority_limit: int = 0
    source_project_id: str | None = None

    def __post_init__(self) -> None:
        _flag(self.level_all_resources, "LEVELING_LOG_OPTION_FLAG")
        _flag(self.level_within_float, "LEVELING_LOG_OPTION_FLAG")
        _flag(self.preserve_scheduled_early_and_late_dates, "LEVELING_LOG_OPTION_FLAG")
        min_float = _decimal_text(
            self.min_float_to_preserve, "LEVELING_LOG_MIN_FLOAT"
        )
        if Decimal(min_float) < 0:
            raise LevelingLogError("LEVELING_LOG_MIN_FLOAT", min_float)
        over_allocation = _decimal_text(
            self.over_allocation_percentage, "LEVELING_LOG_OVER_ALLOCATION"
        )
        percentage = Decimal(over_allocation)
        if percentage < 0 or percentage > 100:
            raise LevelingLogError("LEVELING_LOG_OVER_ALLOCATION", over_allocation)
        _normalize(
            self,
            min_float_to_preserve=min_float,
            over_allocation_percentage=over_allocation,
        )
        if not isinstance(self.resource_ids, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.resource_ids
        ):
            raise LevelingLogError("LEVELING_LOG_RESOURCE_IDS", repr(self.resource_ids))
        if len(set(self.resource_ids)) != len(self.resource_ids):
            raise LevelingLogError("LEVELING_LOG_RESOURCE_IDS", "duplicate")
        if not isinstance(self.priorities, tuple) or any(
            not isinstance(item, PriorityRule) for item in self.priorities
        ):
            raise LevelingLogError("LEVELING_LOG_PRIORITIES", repr(self.priorities))
        if (
            isinstance(self.external_project_priority_limit, bool)
            or not isinstance(self.external_project_priority_limit, int)
            or not 0 <= self.external_project_priority_limit <= 100
        ):
            raise LevelingLogError(
                "LEVELING_LOG_EXTERNAL_PRIORITY_LIMIT", repr(self.external_project_priority_limit)
            )
        if self.source_project_id is not None and (
            not isinstance(self.source_project_id, str) or not self.source_project_id.strip()
        ):
            raise LevelingLogError("LEVELING_LOG_SOURCE_PROJECT", repr(self.source_project_id))
        if self.external_project_priority_limit > 0 and self.source_project_id is None:
            raise LevelingLogError("LEVELING_LOG_SOURCE_PROJECT_REQUIRED")

    def as_dict(self) -> dict[str, Any]:
        return {
            "level_all_resources": self.level_all_resources,
            "level_within_float": self.level_within_float,
            "preserve_scheduled_early_and_late_dates": self.preserve_scheduled_early_and_late_dates,
            "min_float_to_preserve": self.min_float_to_preserve,
            "over_allocation_percentage": self.over_allocation_percentage,
            "resource_ids": list(self.resource_ids),
            "priorities": [item.as_dict() for item in self.priorities],
            "external_project_priority_limit": self.external_project_priority_limit,
            "source_project_id": self.source_project_id,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "LevelingOptionRecord":
        return cls(
            level_all_resources=payload.get("level_all_resources", False),
            level_within_float=payload.get("level_within_float", False),
            preserve_scheduled_early_and_late_dates=payload.get(
                "preserve_scheduled_early_and_late_dates", True
            ),
            min_float_to_preserve=payload.get("min_float_to_preserve", "0"),
            over_allocation_percentage=payload.get("over_allocation_percentage", "0"),
            resource_ids=tuple(payload.get("resource_ids", ())),
            priorities=tuple(
                PriorityRule(item["field_name"], item["sort_order"])
                for item in payload.get("priorities", ())
            ),
            external_project_priority_limit=payload.get("external_project_priority_limit", 0),
            source_project_id=payload.get("source_project_id"),
        )


@dataclass(frozen=True)
class CapacityRecord:
    """A resource-period conflict: what was asked, what was available, what spilled."""

    resource_id: str
    period: str
    demand: str
    base_capacity: str
    effective_capacity: str
    excess: str

    def __post_init__(self) -> None:
        if not isinstance(self.resource_id, str) or not self.resource_id.strip():
            raise LevelingLogError("LEVELING_LOG_CAPACITY_RESOURCE", repr(self.resource_id))
        period = _date_text(self.period, "LEVELING_LOG_CAPACITY_PERIOD")
        values = {
            name: _decimal_text(getattr(self, name), f"LEVELING_LOG_CAPACITY_{name.upper()}")
            for name in ("demand", "base_capacity", "effective_capacity", "excess")
        }
        _normalize(self, period=period, **values)
        if Decimal(values["demand"]) - Decimal(values["effective_capacity"]) <= 0:
            # A recorded conflict must actually be a conflict: the log is derived
            # from detect_over_allocations, so a non-positive excess means a
            # hand-authored document.
            raise LevelingLogError(
                "LEVELING_LOG_CAPACITY_NOT_OVER_ALLOCATED", f"{self.resource_id}@{period}"
            )

    def key(self) -> tuple[str, str]:
        return (self.resource_id, self.period)

    def as_dict(self) -> dict[str, Any]:
        return {
            "resource_id": self.resource_id,
            "period": self.period,
            "demand": self.demand,
            "base_capacity": self.base_capacity,
            "effective_capacity": self.effective_capacity,
            "excess": self.excess,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "CapacityRecord":
        return cls(
            resource_id=payload["resource_id"],
            period=payload["period"],
            demand=payload["demand"],
            base_capacity=payload["base_capacity"],
            effective_capacity=payload["effective_capacity"],
            excess=payload["excess"],
        )


@dataclass(frozen=True)
class MoveRecord:
    """One accepted shift: the activity, where it landed, and what it cost in float."""

    activity_id: str
    direction: str
    shift_working_days: int
    new_start: str
    new_finish: str
    consumed_float: int | None = None
    remaining_float: int | None = None
    advanced_days: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.activity_id, str) or not self.activity_id.strip():
            raise LevelingLogError("LEVELING_LOG_MOVE_ACTIVITY", repr(self.activity_id))
        if self.direction not in MOVE_DIRECTIONS:
            raise LevelingLogError("LEVELING_LOG_MOVE_DIRECTION", self.direction)
        if self.direction == FORWARD:
            _non_negative_int(self.shift_working_days, "LEVELING_LOG_MOVE_DAYS")
        else:
            # The Shared Core expresses a backward pass as a negative working-day
            # offset (``_shift_date_backward`` rejects a positive one), so the sign
            # is part of the direction, not a mistake to normalize away.
            if isinstance(self.shift_working_days, bool) or not isinstance(
                self.shift_working_days, int
            ) or self.shift_working_days > 0:
                raise LevelingLogError("LEVELING_LOG_MOVE_DAYS", repr(self.shift_working_days))
        _normalize(
            self,
            new_start=_date_text(self.new_start, "LEVELING_LOG_MOVE_START"),
            new_finish=_date_text(self.new_finish, "LEVELING_LOG_MOVE_FINISH"),
        )
        if self.direction == FORWARD:
            if self.consumed_float is None or self.remaining_float is None:
                # A forward move is only meaningful with the float it used (index
                # 300's priorities are float-based), so the fields are required.
                raise LevelingLogError("LEVELING_LOG_MOVE_FLOAT_REQUIRED", self.activity_id)
            if self.advanced_days is not None:
                raise LevelingLogError("LEVELING_LOG_MOVE_SHAPE", self.activity_id)
        else:
            if self.advanced_days is None:
                raise LevelingLogError("LEVELING_LOG_MOVE_ADVANCE_REQUIRED", self.activity_id)
            _non_negative_int(self.advanced_days, "LEVELING_LOG_MOVE_ADVANCE")
        for name in ("consumed_float", "remaining_float"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                raise LevelingLogError("LEVELING_LOG_MOVE_FLOAT", f"{name}={value!r}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "direction": self.direction,
            "shift_working_days": self.shift_working_days,
            "new_start": self.new_start,
            "new_finish": self.new_finish,
            "consumed_float": self.consumed_float,
            "remaining_float": self.remaining_float,
            "advanced_days": self.advanced_days,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "MoveRecord":
        return cls(
            activity_id=payload["activity_id"],
            direction=payload["direction"],
            shift_working_days=payload["shift_working_days"],
            new_start=payload["new_start"],
            new_finish=payload["new_finish"],
            consumed_float=payload.get("consumed_float"),
            remaining_float=payload.get("remaining_float"),
            advanced_days=payload.get("advanced_days"),
        )


@dataclass(frozen=True)
class DeferredRecord:
    """A conflict the run could not resolve -- the note index 302 requires."""

    activity_id: str
    resource_id: str
    period: str
    reason: str
    excess: str
    total_float: int | None = None
    still_over_allocated: bool = False
    # An assignment-level note (``assignment-placement-failed``) names the assignment
    # the Shared Core refused to place, whether it drove the activity's dates, and the
    # diagnostic code the placement returned. The three are absent for a conflict-level
    # note, because that note is about a resource-day the activity ledger saw.
    assignment_id: str | None = None
    is_driving: bool | None = None
    diagnostic_code: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.activity_id, str) or not self.activity_id.strip():
            raise LevelingLogError("LEVELING_LOG_DEFERRED_ACTIVITY", repr(self.activity_id))
        if not isinstance(self.resource_id, str) or not self.resource_id.strip():
            raise LevelingLogError("LEVELING_LOG_DEFERRED_RESOURCE", repr(self.resource_id))
        period = _date_text(self.period, "LEVELING_LOG_DEFERRED_PERIOD")
        if self.reason not in DEFERRED_REASONS:
            raise LevelingLogError("LEVELING_LOG_DEFERRED_REASON", self.reason)
        excess = _decimal_text(self.excess, "LEVELING_LOG_DEFERRED_EXCESS")
        if not isinstance(self.still_over_allocated, bool):
            raise LevelingLogError(
                "LEVELING_LOG_DEFERRED_RESIDUAL", repr(self.still_over_allocated)
            )
        _normalize(self, period=period, excess=excess)
        if Decimal(excess) <= 0:
            raise LevelingLogError("LEVELING_LOG_DEFERRED_EXCESS", excess)
        if self.total_float is not None and (
            isinstance(self.total_float, bool) or not isinstance(self.total_float, int)
        ):
            raise LevelingLogError("LEVELING_LOG_DEFERRED_FLOAT", repr(self.total_float))
        # An assignment-level note must be able to stand on its own: the whole point of
        # index 302's sentence is that a reader can tell *which* assignment failed and
        # whether it was driving, so a note of that reason without its identity is a
        # claim the log cannot support.
        if self.reason == DEFERRED_ASSIGNMENT_REASON:
            if not isinstance(self.assignment_id, str) or not self.assignment_id.strip():
                raise LevelingLogError(
                    "LEVELING_LOG_DEFERRED_ASSIGNMENT", repr(self.assignment_id)
                )
            if not isinstance(self.is_driving, bool):
                raise LevelingLogError(
                    "LEVELING_LOG_DEFERRED_DRIVING", repr(self.is_driving)
                )
            if not isinstance(self.diagnostic_code, str) or not self.diagnostic_code.strip():
                raise LevelingLogError(
                    "LEVELING_LOG_DEFERRED_DIAGNOSTIC", repr(self.diagnostic_code)
                )
        for field, value, code in (
            ("assignment_id", self.assignment_id, "LEVELING_LOG_DEFERRED_ASSIGNMENT"),
            ("diagnostic_code", self.diagnostic_code, "LEVELING_LOG_DEFERRED_DIAGNOSTIC"),
        ):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise LevelingLogError(code, repr(value))
        if self.is_driving is not None and not isinstance(self.is_driving, bool):
            raise LevelingLogError("LEVELING_LOG_DEFERRED_DRIVING", repr(self.is_driving))

    def as_dict(self) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "resource_id": self.resource_id,
            "period": self.period,
            "reason": self.reason,
            "excess": self.excess,
            "total_float": self.total_float,
            "still_over_allocated": self.still_over_allocated,
            "assignment_id": self.assignment_id,
            "is_driving": self.is_driving,
            "diagnostic_code": self.diagnostic_code,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "DeferredRecord":
        return cls(
            activity_id=payload["activity_id"],
            resource_id=payload["resource_id"],
            period=payload["period"],
            reason=payload["reason"],
            excess=payload["excess"],
            total_float=payload.get("total_float"),
            still_over_allocated=bool(payload.get("still_over_allocated", False)),
            assignment_id=payload.get("assignment_id"),
            is_driving=payload.get("is_driving"),
            diagnostic_code=payload.get("diagnostic_code"),
        )


@dataclass(frozen=True)
class FeasibilityRecord:
    """The verdict: what still does not fit after the run produced its dates."""

    verdict: str
    residual_over_allocations: tuple[CapacityRecord, ...] = ()
    conflict_count: int = 0
    moved_activity_count: int = 0
    deferred_activity_count: int = 0
    resources_considered: int = 0

    def __post_init__(self) -> None:
        if self.verdict not in FEASIBILITY_VERDICTS:
            raise LevelingLogError("LEVELING_LOG_VERDICT", self.verdict)
        if not isinstance(self.residual_over_allocations, tuple) or any(
            not isinstance(item, CapacityRecord) for item in self.residual_over_allocations
        ):
            raise LevelingLogError("LEVELING_LOG_RESIDUALS", repr(self.residual_over_allocations))
        _normalize(
            self,
            **{
                name: _non_negative_int(getattr(self, name), f"LEVELING_LOG_{name.upper()}")
                for name in (
                    "conflict_count",
                    "moved_activity_count",
                    "deferred_activity_count",
                    "resources_considered",
                )
            },
        )
        if self.verdict == "feasible" and self.residual_over_allocations:
            # The verdict must agree with its own evidence.
            raise LevelingLogError("LEVELING_LOG_VERDICT_INCONSISTENT", "feasible with residuals")
        if self.verdict == "over-allocated" and not self.residual_over_allocations:
            raise LevelingLogError("LEVELING_LOG_VERDICT_INCONSISTENT", "over-allocated without residuals")

    @property
    def feasible(self) -> bool:
        return self.verdict == "feasible"

    def as_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "feasible": self.feasible,
            "residual_over_allocations": [item.as_dict() for item in self.residual_over_allocations],
            "conflict_count": self.conflict_count,
            "moved_activity_count": self.moved_activity_count,
            "deferred_activity_count": self.deferred_activity_count,
            "resources_considered": self.resources_considered,
        }

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "FeasibilityRecord":
        return cls(
            verdict=payload["verdict"],
            residual_over_allocations=tuple(
                CapacityRecord.from_mapping(item) for item in payload.get("residual_over_allocations", ())
            ),
            conflict_count=payload.get("conflict_count", 0),
            moved_activity_count=payload.get("moved_activity_count", 0),
            deferred_activity_count=payload.get("deferred_activity_count", 0),
            resources_considered=payload.get("resources_considered", 0),
        )


@dataclass(frozen=True)
class LevelingLog:
    """One leveling run, recorded. Scope columns live in the register, not here."""

    log_id: str
    run: RunIdentity
    options: LevelingOptionRecord
    conflicts: tuple[CapacityRecord, ...] = ()
    moves: tuple[MoveRecord, ...] = ()
    deferred: tuple[DeferredRecord, ...] = ()
    feasibility: FeasibilityRecord | None = None
    logged_at: str | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.run, RunIdentity):
            raise LevelingLogError("LEVELING_LOG_RUN_REQUIRED", repr(self.run))
        if not isinstance(self.options, LevelingOptionRecord):
            raise LevelingLogError("LEVELING_LOG_OPTIONS_REQUIRED", repr(self.options))
        for name, value, kind in (
            ("conflicts", self.conflicts, CapacityRecord),
            ("moves", self.moves, MoveRecord),
            ("deferred", self.deferred, DeferredRecord),
        ):
            if not isinstance(value, tuple) or any(not isinstance(item, kind) for item in value):
                raise LevelingLogError(f"LEVELING_LOG_{name.upper()}_SHAPE", repr(value))
        if self.feasibility is None:
            # Every log states a verdict; "no log" and "an empty log" are different
            # claims and only the first is allowed to omit it.
            raise LevelingLogError("LEVELING_LOG_FEASIBILITY_REQUIRED")
        if not isinstance(self.feasibility, FeasibilityRecord):
            raise LevelingLogError("LEVELING_LOG_FEASIBILITY_SHAPE", repr(self.feasibility))
        _normalize(self, log_id=self._validated_log_id(self.log_id))
        if self.logged_at is not None:
            if not isinstance(self.logged_at, str) or not self.logged_at.strip():
                raise LevelingLogError("LEVELING_LOG_LOGGED_AT", repr(self.logged_at))
        if self.note is not None and (not isinstance(self.note, str) or len(self.note) > 512):
            raise LevelingLogError("LEVELING_LOG_NOTE")
        self._validate_deterministic_order()
        self._validate_counts()

    @staticmethod
    def _validated_log_id(value: object) -> str:
        if not isinstance(value, str) or not value.startswith(LOG_ID_PREFIX):
            raise LevelingLogError("LEVELING_LOG_ID", repr(value))
        suffix = value[len(LOG_ID_PREFIX) :]
        if len(suffix) < 8 or any(char not in "0123456789abcdef" for char in suffix):
            raise LevelingLogError("LEVELING_LOG_ID", value)
        return value

    def _validate_deterministic_order(self) -> None:
        """A log must be reproducible, so its rows are stored sorted."""

        def check(rows: Sequence[Any], key, label: str) -> None:
            keys = [key(row) for row in rows]
            if keys != sorted(keys):
                raise LevelingLogError("LEVELING_LOG_NOT_ORDERED", label)

        check(self.conflicts, lambda item: (item.period, item.resource_id), "conflicts")
        check(
            self.moves,
            lambda item: (item.direction, item.activity_id, item.new_start),
            "moves",
        )
        check(
            self.deferred,
            lambda item: (item.period, item.resource_id, item.activity_id),
            "deferred",
        )
        check(
            self.feasibility.residual_over_allocations,
            lambda item: (item.period, item.resource_id),
            "residuals",
        )

    def _validate_counts(self) -> None:
        # "Moved" means the activity actually relocated: a forward shift advanced it,
        # a backward pass is recorded as a negative offset and advanced it by
        # ``advanced_days``. A zero-length shift of either kind is not a move.
        moved = {
            item.activity_id
            for item in self.moves
            if (item.shift_working_days > 0
                if item.direction == FORWARD
                else (item.advanced_days or 0) > 0)
        }
        deferred = {item.activity_id for item in self.deferred}
        if self.feasibility.moved_activity_count != len(moved):
            raise LevelingLogError("LEVELING_LOG_COUNT_MISMATCH", "moved_activity_count")
        if self.feasibility.deferred_activity_count != len(deferred):
            raise LevelingLogError("LEVELING_LOG_COUNT_MISMATCH", "deferred_activity_count")
        if self.feasibility.conflict_count != len(self.conflicts):
            raise LevelingLogError("LEVELING_LOG_COUNT_MISMATCH", "conflict_count")

    # -- serialization ---------------------------------------------------
    def as_document(self) -> dict[str, Any]:
        return {
            "schema_version": LEVELING_LOG_CONTRACT,
            "log_id": self.log_id,
            "run": self.run.as_dict(),
            "options": self.options.as_dict(),
            "conflicts": [item.as_dict() for item in self.conflicts],
            "moves": [item.as_dict() for item in self.moves],
            "deferred": [item.as_dict() for item in self.deferred],
            "feasibility": self.feasibility.as_dict(),
            "logged_at": self.logged_at,
            "note": self.note,
        }

    def as_entry(self) -> dict[str, Any]:
        """The row the Leveling Log window lists: a verdict, not the whole run."""

        return {
            "log_id": self.log_id,
            "snapshot_id": self.run.snapshot_id,
            "calculation_run_identity": self.run.calculation_run_identity,
            "project_revision": self.run.project_revision,
            "logged_at": self.logged_at,
            "verdict": self.feasibility.verdict,
            "conflict_count": self.feasibility.conflict_count,
            "moved_activity_count": self.feasibility.moved_activity_count,
            "deferred_activity_count": self.feasibility.deferred_activity_count,
            "level_all_resources": self.options.level_all_resources,
            "level_within_float": self.options.level_within_float,
        }

    def canonical(self) -> str:
        """Content hash input: the whole document, deterministically encoded."""

        return json.dumps(self.as_document(), sort_keys=True, separators=(",", ":"))

    def content_hash(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()

    def validate(self) -> None:
        """Re-run every contract rule; kept explicit for service-side revalidation."""

        LevelingLog(
            log_id=self.log_id,
            run=self.run,
            options=self.options,
            conflicts=self.conflicts,
            moves=self.moves,
            deferred=self.deferred,
            feasibility=self.feasibility,
            logged_at=self.logged_at,
            note=self.note,
        )


def log_from_payload(
    payload: Mapping[str, Any],
    *,
    log_id: str,
    logged_at: str | None = None,
) -> LevelingLog:
    """Rebuild a log from its stored document, refusing unknown shapes."""

    if not isinstance(payload, Mapping):
        raise LevelingLogError("LEVELING_LOG_DOCUMENT_SHAPE", type(payload).__name__)
    unknown = set(payload) - {
        "schema_version",
        "log_id",
        "run",
        "options",
        "conflicts",
        "moves",
        "deferred",
        "feasibility",
        "logged_at",
        "note",
    }
    if unknown:
        raise LevelingLogError("LEVELING_LOG_UNKNOWN_FIELD", ",".join(sorted(unknown)))
    version = payload.get("schema_version")
    if version != LEVELING_LOG_CONTRACT:
        raise LevelingLogError("LEVELING_LOG_CONTRACT", repr(version))
    body = dict(payload)
    feasibility = body.get("feasibility")
    return LevelingLog(
        log_id=body.get("log_id") or log_id,
        run=RunIdentity.from_mapping(body["run"]),
        options=LevelingOptionRecord.from_mapping(body["options"]),
        conflicts=tuple(CapacityRecord.from_mapping(item) for item in body.get("conflicts", ())),
        moves=tuple(MoveRecord.from_mapping(item) for item in body.get("moves", ())),
        deferred=tuple(DeferredRecord.from_mapping(item) for item in body.get("deferred", ())),
        feasibility=FeasibilityRecord.from_mapping(feasibility) if feasibility else None,
        logged_at=body.get("logged_at", logged_at),
        note=body.get("note"),
    )


# ------------------------------------------------------------------ derivation


@dataclass(frozen=True)
class LevelingRunFacts:
    """What one leveling run produced, as the evaluation seam hands it over.

    The Shared Core returns shifts; this carries them together with the identities
    needed to bind them to a snapshot, so the recorder never has to re-read a
    repository and the log can be replayed against the same calculation later.
    ``outcome`` distinguishes the run the scheduler returned from the attempt it
    refused to return; a refused attempt is still something the operator needs to
    see, and it is the only way a log can honestly say "over-allocated".
    """

    outcome: str
    snapshot_id: str
    snapshot_hash: str
    calculation_identity: str
    calculation_run_identity: str
    project_id: str
    project_revision: int
    mode: str
    leveling_input: Any
    forward_shifts: tuple[Any, ...] = ()
    backward_shifts: tuple[Any, ...] = ()
    conflicts_before: tuple[Any, ...] = ()
    residual_over_allocations: tuple[Any, ...] = ()
    # The Shared Core's assignment ledger for the same run, when the run had one.
    # Carried so an assignment that failed placement can be noted in the log even
    # though its activity moved (index 302's "even in cases where the driving
    # resources succeed"). None means the run placed no Resource Dependent
    # assignments, which is not the same claim as "nothing failed".
    resource_dependent_placement: Any = None
    # The scheduler's own refusal text, carried so a failed run explains itself.
    error: str | None = None

    def __post_init__(self) -> None:
        if self.outcome not in ("recorded", "failed"):
            raise LevelingLogError("LEVELING_LOG_OUTCOME", self.outcome)
        if self.outcome == "failed" and not (
            isinstance(self.error, str) and self.error.strip()
        ):
            # A refusal with no reason recorded would be an unattributable row.
            raise LevelingLogError("LEVELING_LOG_ERROR_REQUIRED", self.outcome)
        if self.outcome == "recorded" and self.error is not None:
            raise LevelingLogError("LEVELING_LOG_ERROR_UNEXPECTED", self.outcome)
        for name in ("forward_shifts", "backward_shifts", "conflicts_before", "residual_over_allocations"):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                raise LevelingLogError("LEVELING_LOG_FACTS_SHAPE", f"{name}={type(value).__name__}")


class LevelingSink(Protocol):
    """Where the evaluation seam hands a finished (or refused) leveling run.

    Scope is passed separately and deliberately: the calculation knows what it did,
    the request knows who asked. :meth:`LevelingLogService.sink` is the production
    implementation.
    """

    def __call__(
        self,
        facts: LevelingRunFacts,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
    ) -> None: ...


def _scoped_ledger(leveling_input: Any) -> tuple[Any, ...]:
    """The activities the run was allowed to move, in the engine's own terms."""

    options = leveling_input.options
    return tuple(
        activity
        for activity in leveling_input.forward_activities
        if is_leveling_activity_included(
            activity,
            external_project_priority_limit=options.external_project_priority_limit,
            source_project_id=options.source_project_id,
        )
    )


def _selected_resources(demands: tuple[Any, ...], options: Any) -> frozenset[str]:
    """The resources this run may be reported against.

    :func:`~construction_pm.scheduling.resource_leveling.select_leveling_resources`
    is the engine's own rule, and it is reused rather than restated. The one
    difference is deliberate: the engine raises ``UNKNOWN_RESOURCE`` when the
    dialog names a resource the ledger does not contain, and that refusal belongs
    to the schedule run. A log observer must not turn it into a second error -- or,
    worse, replace the scheduling exception the caller was about to receive -- so an
    unknown id simply has nothing to report and drops out of the scope.
    """

    try:
        return frozenset(
            select_leveling_resources(
                demands,
                level_all_resources=options.level_all_resources,
                resource_ids=options.resource_ids,
            )
        )
    except ValueError:
        available = {demand.resource_id for demand in demands}
        return frozenset(str(item) for item in options.resource_ids if str(item) in available)


def _conflicts_of(leveling_input: Any, ledger: Iterable[Any]) -> tuple[Any, ...]:
    """Conflicts the way the scheduler counts them, not a second opinion.

    ``_validate_final_resource_load`` limits the ledger to activities inside the
    cross-project priority threshold and to resources the run selected; the log
    must use the same scope or it would report conflicts the engine was never
    asked to resolve -- and miss the ones it was.
    """

    options = leveling_input.options
    demands = tuple(ledger)
    selected = _selected_resources(demands, options)
    return detect_over_allocations(
        tuple(demand for demand in demands if demand.resource_id in selected),
        leveling_input.capacities,
        over_allocation_percentage=options.over_allocation_percentage,
    )


def conflicts_before_leveling(leveling_input: Any) -> tuple[Any, ...]:
    """Over-allocations as the run was asked to start: the engine's input ledger."""

    return _conflicts_of(
        leveling_input,
        tuple(
            demand
            for activity in _scoped_ledger(leveling_input)
            for demand in activity.resource_demands
        ),
    )


def residual_conflicts_after_leveling(
    leveling_input: Any,
    *,
    final_activities: Mapping[str, Any],
    resolver: Any,
    activity_resolvers: Mapping[str, Any] | None = None,
) -> tuple[Any, ...]:
    """Over-allocations left on the authoritative final dates.

    Demand rows are rebased with :func:`demands_at_final_schedule`, the same
    function the resource-dependent placement seam uses, so the log and the
    scheduler measure the finished schedule identically.
    """

    return _conflicts_of(
        leveling_input,
        demands_at_final_schedule(
            forward_activities=_scoped_ledger(leveling_input),
            final_activities=final_activities,
            resolver=resolver,
            activity_resolvers=activity_resolvers,
        ),
    )


def _priority_records(priorities: Iterable[Any]) -> tuple[PriorityRule, ...]:
    rows: list[PriorityRule] = []
    for priority in priorities or ():
        sort_order = getattr(priority, "sort_order", priority)
        value = getattr(sort_order, "value", sort_order)
        rows.append(PriorityRule(str(getattr(priority, "field_name", value)), str(value)))
    return tuple(rows)


def _option_record(options: Any) -> LevelingOptionRecord:
    return LevelingOptionRecord(
        level_all_resources=bool(options.level_all_resources),
        level_within_float=bool(options.level_within_float),
        preserve_scheduled_early_and_late_dates=bool(options.preserve_scheduled_early_and_late_dates),
        min_float_to_preserve=str(options.min_float_to_preserve),
        over_allocation_percentage=str(options.over_allocation_percentage),
        resource_ids=tuple(options.resource_ids),
        priorities=_priority_records(options.priorities),
        external_project_priority_limit=int(options.external_project_priority_limit),
        source_project_id=options.source_project_id,
    )


def _capacity_records(rows: Iterable[Any]) -> tuple[CapacityRecord, ...]:
    return tuple(
        sorted(
            (
                CapacityRecord(
                    resource_id=row.resource_id,
                    period=row.period.isoformat(),
                    demand=str(row.demand),
                    base_capacity=str(row.base_capacity),
                    effective_capacity=str(row.effective_capacity),
                    excess=str(row.excess),
                )
                for row in rows
            ),
            key=lambda item: (item.period, item.resource_id),
        )
    )


def _move_records(
    forward_shifts: Iterable[Any], backward_shifts: Iterable[Any]
) -> tuple[MoveRecord, ...]:
    rows = [
        MoveRecord(
            activity_id=shift.activity_id,
            direction=FORWARD,
            shift_working_days=shift.shift_working_days,
            new_start=shift.new_start.isoformat(),
            new_finish=shift.new_finish.isoformat(),
            consumed_float=shift.consumed_float,
            remaining_float=shift.remaining_float,
        )
        for shift in forward_shifts
    ] + [
        MoveRecord(
            activity_id=shift.activity_id,
            direction=BACKWARD,
            shift_working_days=shift.shift_working_days,
            new_start=shift.new_start.isoformat(),
            new_finish=shift.new_finish.isoformat(),
            advanced_days=shift.advanced_days,
        )
        for shift in backward_shifts
    ]
    return tuple(sorted(rows, key=lambda item: (item.direction, item.activity_id, item.new_start)))


def _demands_of(activity: Any) -> tuple[Any, ...]:
    return tuple(getattr(activity, "resource_demands", ()) or ())


def _placement_deferrals(
    placement: Any,
    *,
    by_activity: Mapping[str, Any],
    residual_keys: set[tuple[str, str]],
) -> list[DeferredRecord]:
    """Turn the Shared Core's own failed placements into leveling notes (index 302).

    The activity ledger cannot see this case. When a Resource Dependent activity's
    driving assignment places and its nondriving assignment does not, the activity has
    moved, so no pre-run conflict survives to be noted -- and the assignment that
    failed is exactly the one Help says must still be noted. Every field here is read
    off the placement row: the period is the window the engine derived (its early
    start, else its late start, else the activity start it was anchored to), the excess
    is the assignment's own unplaced units, and the diagnostic code is the engine's.
    A row with no derived date or no demanded units is skipped rather than given a
    date or an amount this run never produced.
    """

    records: list[DeferredRecord] = []
    for item in getattr(placement, "failed_assignments", ()) or ():
        period = next(
            (
                value.isoformat()
                for value in (
                    getattr(item, "early_start", None),
                    getattr(item, "late_start", None),
                    getattr(item, "activity_start", None),
                )
                if value is not None
            ),
            None,
        )
        if period is None:
            continue
        units = getattr(item, "total_units", None)
        try:
            excess = Decimal(str(units))
        except (InvalidOperation, TypeError, ValueError):
            continue
        if excess <= 0:
            # Nothing was demanded, so nothing was left unplaced: there is no failure
            # for the report to note and no amount that could be honestly printed.
            continue
        code = (
            getattr(item, "diagnostic_code", None)
            or getattr(item, "early_window_code", None)
            or getattr(item, "late_window_code", None)
            or ASSIGNMENT_FAILED
        )
        activity = by_activity.get(getattr(item, "activity_id", ""))
        records.append(
            DeferredRecord(
                activity_id=item.activity_id,
                resource_id=item.resource_id,
                period=period,
                reason=DEFERRED_ASSIGNMENT_REASON,
                excess=str(excess),
                total_float=None if activity is None else int(activity.total_float),
                still_over_allocated=(item.resource_id, period) in residual_keys,
                assignment_id=item.assignment_id,
                is_driving=bool(item.is_driving),
                diagnostic_code=str(code),
            )
        )
    return records


def leveling_log_from_run(
    *,
    log_id: str,
    run: RunIdentity,
    leveling_input: Any,
    forward_shifts: Sequence[Any] = (),
    backward_shifts: Sequence[Any] = (),
    conflicts_before: Iterable[Any] = (),
    residual_over_allocations: Iterable[Any] = (),
    resource_dependent_placement: Any = None,
    logged_at: str | None = None,
    note: str | None = None,
) -> LevelingLog:
    """Build the log from the objects one leveling run actually produced.

    ``conflicts_before`` and ``residual_over_allocations`` are the tuples returned by
    :func:`~construction_pm.scheduling.resource_leveling.detect_over_allocations`, so
    the recorded excess is the engine's arithmetic rather than a restatement of it.

    Deferrals are derived, not supplied: every pre-run conflict whose resource took no
    accepted shift is noted, and the reason is the option that bounded it -- the
    within-float/preserve-float limits, the resource selection, or neither (the engine
    simply found no move). Assignment failures come from the other ledger: pass the
    run's ``resource_dependent_placement`` and every placement the Shared Core marked
    ``FAILED`` is noted against its own assignment, driving flag and diagnostic code.
    That is the "fails leveling" note of index 302, and both sources are engine output:
    the log has no way to state a deferral that no run produced.
    """

    options = _option_record(leveling_input.options)
    forward_activities = tuple(leveling_input.forward_activities)
    by_activity = {activity.activity_id: activity for activity in forward_activities}
    moved_forward = {shift.activity_id for shift in forward_shifts if shift.shift_working_days > 0}
    moved_backward = {
        shift.activity_id for shift in backward_shifts if getattr(shift, "advanced_days", 0) > 0
    }
    moved = moved_forward | moved_backward
    capacity = {record.resource_id for record in leveling_input.capacities}
    selected = set(options.resource_ids)

    conflicts = _capacity_records(conflicts_before)
    residual = _capacity_records(residual_over_allocations)

    deferred: list[DeferredRecord] = []
    residual_keys = {(item.resource_id, item.period) for item in residual}
    for conflict in conflicts:
        if conflict.resource_id not in capacity:
            continue
        activity_id = next(
            (
                activity.activity_id
                for activity in forward_activities
                if any(
                    demand.resource_id == conflict.resource_id
                    and demand.period == date.fromisoformat(conflict.period)
                    for demand in _demands_of(activity)
                )
            ),
            None,
        )
        if activity_id is None or activity_id in moved:
            continue
        # A conflict that survived the run is noted here *and* in the feasibility
        # section: the residual list says which resource-day is still over-allocated,
        # and this row names the activity that was left holding it. Index 302 promises
        # the assignment "is noted in the leveling report", which needs a name.
        if not options.level_all_resources and selected and conflict.resource_id not in selected:
            reason = "resource-selection"
        elif options.level_within_float or Decimal(options.min_float_to_preserve) > 0:
            reason = "float-limit"
        else:
            reason = "no-accepted-shift"
        activity = by_activity.get(activity_id)
        deferred.append(
            DeferredRecord(
                activity_id=activity_id,
                resource_id=conflict.resource_id,
                period=conflict.period,
                reason=reason,
                excess=conflict.excess,
                total_float=None if activity is None else int(activity.total_float),
                still_over_allocated=(conflict.key() in residual_keys),
            )
        )

    # Index 302's other half: an assignment that failed placement is noted even when
    # its activity's driving resources succeeded, which the conflict loop above cannot
    # express because a moved activity suppresses its own conflict note. A note that
    # lands on the same resource-day key as a conflict note already recorded is not
    # doubled; the conflict row is the one the engine's arithmetic produced.
    seen_keys = {(item.period, item.resource_id, item.activity_id) for item in deferred}
    for record in _placement_deferrals(
        resource_dependent_placement,
        by_activity=by_activity,
        residual_keys=residual_keys,
    ):
        key = (record.period, record.resource_id, record.activity_id)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deferred.append(record)

    # A run against no capacity data at all resolved nothing: saying "feasible"
    # would claim the final schedule fits resources when the engine was never
    # told what the resources are. The log states the absence instead.
    feasibility = FeasibilityRecord(
        verdict=(
            "over-allocated"
            if residual
            else "no-capacity-data"
            if not capacity
            else "feasible"
        ),
        residual_over_allocations=residual,
        conflict_count=len(conflicts),
        moved_activity_count=len(moved),
        deferred_activity_count=len({item.activity_id for item in deferred}),
        resources_considered=len(capacity) or len({item.resource_id for item in conflicts}),
    )
    return LevelingLog(
        log_id=log_id,
        run=run,
        options=options,
        conflicts=conflicts,
        moves=_move_records(forward_shifts, backward_shifts),
        deferred=tuple(
            sorted(deferred, key=lambda item: (item.period, item.resource_id, item.activity_id))
        ),
        feasibility=feasibility,
        logged_at=logged_at,
        note=note,
    )


__all__ = [
    "BACKWARD",
    "DEFERRED_ASSIGNMENT_REASON",
    "DEFERRED_REASONS",
    "FEASIBILITY_VERDICTS",
    "FORWARD",
    "LEVELING_LOG_CONTRACT",
    "LOG_ID_PREFIX",
    "MOVE_DIRECTIONS",
    "PRIORITY_SORT_ORDERS",
    "CapacityRecord",
    "DeferredRecord",
    "FeasibilityRecord",
    "LevelingLog",
    "LevelingLogError",
    "LevelingOptionRecord",
    "LevelingRunFacts",
    "LevelingSink",
    "MoveRecord",
    "PriorityRule",
    "RunIdentity",
    "conflicts_before_leveling",
    "leveling_log_from_run",
    "log_from_payload",
    "residual_conflicts_after_leveling",
]
