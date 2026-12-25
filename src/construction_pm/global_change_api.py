"""Typed Global Change evaluator, preview and apply (``p6-global-change-api.v1``).

Authority for behaviour is Oracle P6 Professional Help v26 (G57535-02),
Chapter 11 *Tools*, "Global Change", printed p.14-22 of 31 (pdf p.437-445):
selection criteria, change statements, arithmetic and date arithmetic, the
mandatory *Preview Global Change in a report* step and an explicit apply. The
engineering contract that fixes the wire shape, whitelists and error codes is
``docs/workspace/architecture/p6-global-change-contract-request.md``.

Nothing here evaluates an expression language. A plan is a typed tree of
whitelisted fields, whitelisted operators and scalar values; anything that looks
like code is refused with ``GLOBAL_CHANGE_EXPRESSION_UNSUPPORTED``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Mapping, Protocol, Sequence

from .activity_master_repository import ActivityMaster, ActivityMasterRepository
from .backend_p0.models import BackendScope
from .global_change_persistence import (
    CONTRACT_VERSION,
    DEFAULT_PREVIEW_TTL_SECONDS,
    GlobalChangeIdempotencyReuse,
    GlobalChangePersistenceError,
    GlobalChangePreviewAlreadyApplied,
    GlobalChangePreviewExpired,
    GlobalChangePreviewUnknown,
    GlobalChangeRun,
    GlobalChangeRunEntry,
    GlobalChangeRunUnknown,
    GlobalChangeStore,
    ProjectRevisionSource,
    StoredPreview,
    canonical_json,
    new_preview_token,
    plan_fingerprint,
    transaction_scope,
)
from .scheduling.activity import (
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from .scheduling.time_duration import DurationUnit

KIND_TEXT = "text"
KIND_ENUM = "enum"
KIND_DECIMAL = "decimal"
KIND_INTEGER = "integer"
KIND_DATE = "date"
KIND_BOOLEAN = "boolean"

FILTER_OPERATORS: dict[str, frozenset[str]] = {
    # ``contains``/``not_contains`` exist for Edit > Replace, which Help defines over the text a
    # search found rather than over whole cell values (pages.txt:3030-3032). Equality alone cannot
    # express that, and a browser-side per-row write loop would bypass this contract's preview.
    KIND_TEXT: frozenset({"equals", "not_equals", "in", "not_in", "contains", "not_contains"}),
    KIND_ENUM: frozenset({"equals", "not_equals", "in", "not_in"}),
    KIND_DECIMAL: frozenset({
        "equals", "not_equals", "less_than", "less_or_equal", "greater_than", "greater_or_equal",
    }),
    KIND_INTEGER: frozenset({
        "equals", "not_equals", "less_than", "less_or_equal", "greater_than", "greater_or_equal",
    }),
    KIND_DATE: frozenset({"equals", "before", "on_or_before", "after", "on_or_after"}),
    KIND_BOOLEAN: frozenset({"is_true", "is_false"}),
}

ASSIGNMENT_OPERATORS: dict[str, frozenset[str]] = {
    # ``replace_text`` swaps every occurrence of the searched text inside a text field; it is the
    # write half of Help's Replace (pages.txt:3030-3032) and pairs with the ``contains`` filter.
    KIND_TEXT: frozenset({"set", "replace_text"}),
    KIND_ENUM: frozenset({"set"}),
    KIND_DECIMAL: frozenset({"set", "add", "subtract"}),
    KIND_INTEGER: frozenset({"set", "add", "subtract"}),
    KIND_DATE: frozenset({"set", "add_days", "subtract_days"}),
    KIND_BOOLEAN: frozenset({"set"}),
}


def _enum(values: type) -> frozenset[str]:
    return frozenset(str(member.value) for member in values)


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str
    writable: bool = True
    enum_values: frozenset[str] = frozenset()
    precision: str | None = None


# The frozen whitelist of the contract. ``activity_id`` and ``record_revision``
# are filterable but never assignable.
FILTERABLE_FIELDS: dict[str, FieldSpec] = {
    spec.name: spec
    for spec in (
        FieldSpec("activity_id", KIND_TEXT, writable=False),
        FieldSpec("name", KIND_TEXT),
        FieldSpec("short_name", KIND_TEXT),
        FieldSpec("activity_type", KIND_ENUM, enum_values=_enum(ActivityType)),
        FieldSpec("status", KIND_ENUM, enum_values=_enum(ActivityStatus)),
        FieldSpec("status_code", KIND_ENUM, enum_values=_enum(ActivityStatusCode)),
        FieldSpec("duration_value", KIND_DECIMAL),
        FieldSpec("duration_unit", KIND_ENUM, enum_values=_enum(DurationUnit)),
        FieldSpec("actual_start", KIND_DATE),
        FieldSpec("actual_finish", KIND_DATE),
        FieldSpec("remaining_duration", KIND_INTEGER),
        FieldSpec("remaining_start", KIND_DATE),
        FieldSpec("percent_complete", KIND_DECIMAL),
        FieldSpec("percent_complete_type", KIND_ENUM, enum_values=_enum(PercentCompleteType)),
        FieldSpec("expected_finish", KIND_DATE),
        FieldSpec("planned_finish", KIND_DATE),
        FieldSpec("leveling_priority", KIND_ENUM, enum_values=_enum(ActivityLevelingPriority)),
        FieldSpec("original_duration", KIND_INTEGER),
        FieldSpec("wbs_id", KIND_TEXT),
        FieldSpec("record_revision", KIND_INTEGER, writable=False),
    )
}

ASSIGNABLE_FIELDS: dict[str, FieldSpec] = {
    name: spec for name, spec in FILTERABLE_FIELDS.items() if spec.writable
}

SUPPORTED_SUBJECTS = frozenset({"activities"})
PREVIEW_LIMIT_MAX = 100

# Activity Master stores these fields as enum members, not bare strings.
FIELD_ENUMS: dict[str, type[Enum]] = {
    "activity_type": ActivityType,
    "status": ActivityStatus,
    "status_code": ActivityStatusCode,
    "duration_unit": DurationUnit,
    "percent_complete_type": PercentCompleteType,
    "leveling_priority": ActivityLevelingPriority,
}

# Any hit here means the caller tried to hand the server code instead of data.
EXPRESSION_MARKERS = (
    "${", "{{", "=>", "->", "eval(", "exec(", "__", "`", "require(", "import ",
    "function(", ";", "--", "/*", "*/",
    "select ", "update ", "delete ", "insert ", "drop ", "union ", "exec ",
)


class GlobalChangeError(ValueError):
    """A stable contract failure with the HTTP status the UI expects."""

    def __init__(self, code: str, status: int = 400, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.detail = detail


class Clock(Protocol):
    def now(self) -> datetime: ...


class UtcClock:
    def now(self) -> datetime:
        return datetime.utcnow()


# -- value coercion -------------------------------------------------------
def _reject_expression(value: object, *, where: str) -> None:
    if isinstance(value, bool) or value is None:
        return
    text = str(value).strip().lower()
    for marker in EXPRESSION_MARKERS:
        if marker in text:
            raise GlobalChangeError(
                "GLOBAL_CHANGE_EXPRESSION_UNSUPPORTED", 400, f"{where}:{marker.strip()}"
            )


def _as_decimal(value: object, *, where: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise GlobalChangeError("GLOBAL_CHANGE_TYPE_MISMATCH", 400, where)
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where) from exc


def _as_integer(value: object, *, where: str) -> int:
    decimal_value = _as_decimal(value, where=where)
    if decimal_value != decimal_value.to_integral_value():
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:not_an_integer")
    return int(decimal_value)


def _as_date(value: object, *, where: str) -> date:
    if isinstance(value, bool) or value is None:
        raise GlobalChangeError("GLOBAL_CHANGE_TYPE_MISMATCH", 400, where)
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text).date()
    except ValueError as exc:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where) from exc


def _validate_scalar(spec: FieldSpec, value: object, *, where: str) -> Any:
    """Coerce a plan value to the field's domain, or fail with a stable code."""
    _reject_expression(value, where=where)
    if spec.kind in (KIND_TEXT, KIND_ENUM):
        if isinstance(value, bool) or not isinstance(value, str):
            raise GlobalChangeError("GLOBAL_CHANGE_TYPE_MISMATCH", 400, where)
        if spec.kind == KIND_ENUM and value not in spec.enum_values:
            raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:enum")
        return value
    if spec.kind == KIND_DECIMAL:
        return _as_decimal(value, where=where)
    if spec.kind == KIND_INTEGER:
        return _as_integer(value, where=where)
    if spec.kind == KIND_DATE:
        return _as_date(value, where=where)
    if spec.kind == KIND_BOOLEAN:
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
            return value.strip().lower() == "true"
        raise GlobalChangeError("GLOBAL_CHANGE_TYPE_MISMATCH", 400, where)
    raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where)


def _validate_assignment_value(spec: FieldSpec, operator: str, value: object, *, where: str) -> Any:
    """Validate an assignment operand in the domain the *operator* needs.

    ``add_days``/``subtract_days`` carry a day count onto a date field, so the
    operand is an integer even though the field itself is a date; treating it as
    a date would reject every legitimate P6 "shift by N days" statement.
    """
    _reject_expression(value, where=where)
    if operator == "replace_text":
        # The pair's two halves are checked on their own, so the expression guard reads the text a
        # user typed rather than the Python repr of the object that carries it.
        return _validate_replacement(value, where=where)
    if operator in {"add_days", "subtract_days"}:
        return _as_integer(value, where=f"{where}:days")
    return _validate_scalar(spec, value, where=where)


def _stored_value(activity: ActivityMaster, field: str) -> Any:
    raw = getattr(activity, field, None)
    if isinstance(raw, Enum):
        return str(raw.value)
    return raw


def _normalize_stored(spec: FieldSpec, value: Any) -> Any:
    if value is None:
        return None
    if spec.kind in (KIND_TEXT, KIND_ENUM):
        return str(value)
    if spec.kind == KIND_DECIMAL:
        return _as_decimal(value, where=spec.name)
    if spec.kind == KIND_INTEGER:
        return _as_integer(value, where=spec.name)
    if spec.kind == KIND_DATE:
        return _as_date(value, where=spec.name)
    return bool(value)


def _serialize(spec: FieldSpec, value: Any) -> str | None:
    if value is None:
        return None
    if spec.kind == KIND_DATE and isinstance(value, date):
        return value.isoformat()
    return str(value)


def _matches(spec: FieldSpec, stored: Any, operator: str, operand: Any) -> bool:
    if operator in {"is_true", "is_false"}:
        return bool(stored) if operator == "is_true" else not bool(stored)
    if stored is None:
        # A blank field only answers the blank-oriented comparisons; every other
        # operator is false rather than an exception, matching a filter list.
        return False
    if operator in {"in", "not_in"}:
        members = {str(item) if spec.kind in (KIND_TEXT, KIND_ENUM) else item for item in operand}
        result = stored in members if spec.kind not in (KIND_TEXT, KIND_ENUM) else str(stored) in members
        return result if operator == "in" else not result
    if operator in {"contains", "not_contains"}:
        # Case-insensitive because the search that produced these rows is case-insensitive:
        # the grid's haystack is lowercased, so Replace must answer for the same rows.
        found = str(operand).casefold() in str(stored).casefold()
        return found if operator == "contains" else not found
    if operator == "equals":
        return stored == operand
    if operator == "not_equals":
        return stored != operand
    if operator in {"less_than", "less_or_equal", "greater_than", "greater_or_equal"}:
        if stored < operand:
            return operator in {"less_than", "less_or_equal"}
        if stored > operand:
            return operator in {"greater_than", "greater_or_equal"}
        return operator in {"less_or_equal", "greater_or_equal"}
    if operator == "before":
        return stored < operand
    if operator == "on_or_before":
        return stored <= operand
    if operator == "after":
        return stored > operand
    if operator == "on_or_after":
        return stored >= operand
    raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, f"filter:{operator}")


def _replace_text(text: str, find: str, replace: str) -> str:
    """Swap every case-insensitive occurrence of ``find`` for ``replace``.

    ``str.replace`` cannot do this without lowering the whole cell, and lowering it would rewrite
    text the user never searched for. The scan keeps the untouched characters exactly as stored.
    """
    if not find:
        return text
    needle = find.casefold()
    haystack = text.casefold()
    parts: list[str] = []
    cursor = 0
    while True:
        hit = haystack.find(needle, cursor)
        if hit < 0:
            parts.append(text[cursor:])
            return "".join(parts)
        parts.append(text[cursor:hit])
        parts.append(replace)
        cursor = hit + len(find)


def _validate_replacement(value: object, *, where: str) -> dict[str, str]:
    """``replace_text`` carries a pair: the text to find and the text to put in its place."""
    if not isinstance(value, Mapping) or set(value) != {"find", "replace"}:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:replace_text")
    parts: dict[str, str] = {}
    for name in ("find", "replace"):
        part = value.get(name)
        if isinstance(part, bool) or not isinstance(part, str):
            raise GlobalChangeError("GLOBAL_CHANGE_TYPE_MISMATCH", 400, f"{where}:{name}")
        _reject_expression(part, where=f"{where}:{name}")
        parts[name] = part
    if not parts["find"]:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:find")
    return parts


def _apply_assignment(spec: FieldSpec, operator: str, stored: Any, operand: Any) -> Any:
    if operator == "set":
        return operand
    if operator in {"add", "subtract"}:
        if spec.kind == KIND_DECIMAL:
            base = Decimal(0) if stored is None else Decimal(str(stored))
            return base + operand if operator == "add" else base - operand
        if spec.kind == KIND_INTEGER:
            base = 0 if stored is None else int(stored)
            return base + int(operand) if operator == "add" else base - int(operand)
        raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, f"assign:{operator}")
    if operator == "replace_text":
        # Every occurrence counts, matched the way the search matched, and the characters the
        # replacement does not touch keep their own casing (pages.txt:3030-3032).
        if stored is None:
            return None
        return _replace_text(str(stored), str(operand["find"]), str(operand["replace"]))
    if operator in {"add_days", "subtract_days"}:
        base = _as_date(stored, where=spec.name)
        days = _as_integer(operand, where=spec.name)
        return base + timedelta(days=days) if operator == "add_days" else base - timedelta(days=days)
    raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, f"assign:{operator}")


# -- plan validation ------------------------------------------------------
@dataclass(frozen=True)
class ValidatedCondition:
    field: str
    operator: str
    value: Any
    spec: FieldSpec


@dataclass(frozen=True)
class ValidatedAssignment:
    field: str
    operator: str
    value: Any
    spec: FieldSpec


@dataclass(frozen=True)
class ValidatedPlan:
    subject: str
    match: str
    conditions: tuple[ValidatedCondition, ...]
    assignments: tuple[ValidatedAssignment, ...]
    expected_revision: int
    preview_limit: int

    def as_payload(self) -> dict[str, object]:
        return {
            "contract_version": CONTRACT_VERSION,
            "subject": self.subject,
            "filter": {
                "match": self.match,
                "conditions": [
                    {"field": item.field, "operator": item.operator, "value": _serialize(item.spec, item.value)}
                    for item in self.conditions
                ],
            },
            "action": {
                "kind": "assign",
                "assignments": [
                    # ``replace_text`` carries a find/replace pair, not a value in the field's own
                    # domain, so running it through the field serializer would store Python's repr
                    # of the pair and the revalidation on apply would rightly refuse it.
                    {
                        "field": item.field,
                        "operator": item.operator,
                        "value": item.value if item.operator == "replace_text" else _serialize(item.spec, item.value),
                    }
                    for item in self.assignments
                ],
            },
            "expected_revision": self.expected_revision,
            "preview_limit": self.preview_limit,
        }


def _require_mapping(value: object, code: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise GlobalChangeError(code, 400)
    return value


def validate_plan(payload: object) -> ValidatedPlan:
    """Validate a raw request into a typed plan. Unknown input is rejected, never ignored."""
    body = _require_mapping(payload, "GLOBAL_CHANGE_PLAN_REQUIRED")
    version = body.get("contract_version")
    if version != CONTRACT_VERSION:
        raise GlobalChangeError("GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED", 400)
    subject = body.get("subject")
    if not isinstance(subject, str) or subject not in SUPPORTED_SUBJECTS:
        raise GlobalChangeError("GLOBAL_CHANGE_SUBJECT_UNSUPPORTED", 400)

    expected_revision = body.get("expected_revision")
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, "expected_revision")

    filter_block = _require_mapping(body.get("filter"), "GLOBAL_CHANGE_FILTER_REQUIRED")
    match = filter_block.get("match", "all")
    if match not in {"all", "any"}:
        raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, "filter.match")
    conditions_raw = filter_block.get("conditions")
    if not isinstance(conditions_raw, Sequence) or isinstance(conditions_raw, (str, bytes)) or not conditions_raw:
        # An unfiltered bulk change is exactly what the contract refuses.
        raise GlobalChangeError("GLOBAL_CHANGE_FILTER_REQUIRED", 400)

    conditions: list[ValidatedCondition] = []
    for index, raw in enumerate(conditions_raw):
        item = _require_mapping(raw, "GLOBAL_CHANGE_CONDITION_INVALID")
        field = item.get("field")
        if not isinstance(field, str) or field not in FILTERABLE_FIELDS:
            raise GlobalChangeError("GLOBAL_CHANGE_FIELD_UNSUPPORTED", 400, f"condition[{field}]")
        spec = FILTERABLE_FIELDS[field]
        operator = item.get("operator")
        if not isinstance(operator, str) or operator not in FILTER_OPERATORS[spec.kind]:
            raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, f"condition[{field}].{operator}")
        where = f"condition[{index}].{field}"
        if operator in {"in", "not_in"}:
            values = item.get("value")
            if not isinstance(values, Sequence) or isinstance(values, (str, bytes)) or not values:
                raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:set")
            coerced = tuple(_validate_scalar(spec, entry, where=where) for entry in values)
            conditions.append(ValidatedCondition(field, operator, coerced, spec))
            continue
        if operator in {"is_true", "is_false"}:
            conditions.append(ValidatedCondition(field, operator, None, spec))
            continue
        if operator in {"contains", "not_contains"}:
            # A blank search term would make every row a hit and Replace a mass rewrite, so the
            # condition refuses it here instead of letting the preview stand on an empty needle.
            if "value" not in item:
                raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where)
            text = _validate_scalar(spec, item.get("value"), where=where)
            if not text.strip():
                raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{where}:text")
            conditions.append(ValidatedCondition(field, operator, text, spec))
            continue
        if "value" not in item:
            raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where)
        value = _validate_scalar(spec, item.get("value"), where=where)
        conditions.append(ValidatedCondition(field, operator, value, spec))

    action = _require_mapping(body.get("action"), "GLOBAL_CHANGE_FIELDS_REQUIRED")
    if action.get("kind", "assign") != "assign":
        raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, "action.kind")
    assignments_raw = action.get("assignments")
    if not isinstance(assignments_raw, Sequence) or isinstance(assignments_raw, (str, bytes)) or not assignments_raw:
        raise GlobalChangeError("GLOBAL_CHANGE_FIELDS_REQUIRED", 400)

    assignments: list[ValidatedAssignment] = []
    for index, raw in enumerate(assignments_raw):
        item = _require_mapping(raw, "GLOBAL_CHANGE_ASSIGNMENT_INVALID")
        field = item.get("field")
        if not isinstance(field, str) or field not in FILTERABLE_FIELDS:
            raise GlobalChangeError("GLOBAL_CHANGE_FIELD_UNSUPPORTED", 400, f"assignment[{field}]")
        if field not in ASSIGNABLE_FIELDS:
            raise GlobalChangeError("GLOBAL_CHANGE_ASSIGNMENT_FIELD_READ_ONLY", 400, field)
        spec = ASSIGNABLE_FIELDS[field]
        operator = item.get("operator")
        if not isinstance(operator, str) or operator not in ASSIGNMENT_OPERATORS[spec.kind]:
            raise GlobalChangeError("GLOBAL_CHANGE_OPERATOR_UNSUPPORTED", 400, f"assignment[{field}].{operator}")
        where = f"assignment[{index}].{field}"
        if "value" not in item:
            raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, where)
        value = _validate_assignment_value(spec, operator, item.get("value"), where=where)
        assignments.append(ValidatedAssignment(field, operator, value, spec))

    preview_limit = body.get("preview_limit", PREVIEW_LIMIT_MAX)
    if isinstance(preview_limit, bool) or not isinstance(preview_limit, int) or preview_limit < 1:
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, "preview_limit")
    preview_limit = min(preview_limit, PREVIEW_LIMIT_MAX)

    return ValidatedPlan(subject, str(match), tuple(conditions), tuple(assignments), expected_revision, preview_limit)


# -- service --------------------------------------------------------------
@dataclass(frozen=True)
class _MatchResult:
    matched: tuple[ActivityMaster, ...]
    changed: tuple[tuple[ActivityMaster, dict[str, Any]], ...]
    unchanged: tuple[ActivityMaster, ...]


class GlobalChangeService:
    """Preview and apply against the authoritative Activity Master persistence."""

    def __init__(
        self,
        *,
        activities: ActivityMasterRepository,
        store: GlobalChangeStore,
        revisions: ProjectRevisionSource,
        clock: Clock | None = None,
        preview_ttl_seconds: int = DEFAULT_PREVIEW_TTL_SECONDS,
    ) -> None:
        self._activities = activities
        self._store = store
        self._revisions = revisions
        self._clock = clock or UtcClock()
        self._ttl = timedelta(seconds=preview_ttl_seconds)

    # -- read side --------------------------------------------------------
    def preview(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        plan: object,
    ) -> dict[str, object]:
        validated = validate_plan(plan)
        stored_revision = self._revisions.current(tenant_id, project_id)
        if validated.expected_revision != stored_revision:
            raise GlobalChangeError("GLOBAL_CHANGE_REVISION_CONFLICT", 409)

        result = self._evaluate(tenant_id, project_id, validated)
        if not result.matched:
            raise GlobalChangeError("GLOBAL_CHANGE_NO_MATCHES", 404)

        rows = [
            {
                "activity_id": activity.activity_id,
                "label": activity.name or activity.activity_id,
                "before": {
                    field: _serialize(ASSIGNABLE_FIELDS[field], _stored_value(activity, field))
                    for field, _ in changes.items()
                },
                "after": {field: _serialize(ASSIGNABLE_FIELDS[field], value) for field, value in changes.items()},
                # The apply re-checks this per-record revision; a concurrent edit
                # invalidates the preview instead of silently overwriting.
                "record_revision": activity.record_revision,
            }
            for activity, changes in result.changed
        ]
        truncated = len(rows) > validated.preview_limit
        shown = rows[: validated.preview_limit]
        now = self._clock.now()
        payload = validated.as_payload()
        record = StoredPreview(
            tenant_id=tenant_id,
            project_id=project_id,
            token=new_preview_token(),
            plan_sha256=plan_fingerprint(payload),
            plan_json=canonical_json(payload),
            actor_id=actor_id,
            project_revision=stored_revision,
            matched_count=len(result.matched),
            unchanged_count=len(result.unchanged),
            affected_count=len(result.changed),
            rows_json=canonical_json(shown),
            truncated=truncated,
            unsupported_json=canonical_json([]),
            created_at=now,
            expires_at=now + self._ttl,
            state="open",
        )
        self._store.save_preview(record)
        return {
            "contract_version": CONTRACT_VERSION,
            "kind": "global_change_preview",
            "run_id": None,
            "preview_token": record.token,
            "expires_at": record.expires_at.isoformat(),
            "project_revision": stored_revision,
            "matched_count": record.matched_count,
            "unchanged_count": record.unchanged_count,
            "affected_count": record.affected_count,
            "rows": shown,
            "truncated": truncated,
            "unsupported": [],
        }

    def _evaluate(self, tenant_id: str, project_id: str, plan: ValidatedPlan) -> _MatchResult:
        scope = BackendScope(tenant_id=tenant_id, project_id=project_id, project_revision=plan.expected_revision)
        activities = tuple(self._activities.list(scope))
        matched: list[ActivityMaster] = []
        changed: list[tuple[ActivityMaster, dict[str, Any]]] = []
        unchanged: list[ActivityMaster] = []
        for activity in activities:
            if not self._passes(plan, activity):
                continue
            matched.append(activity)
            updates: dict[str, Any] = {}
            for assignment in plan.assignments:
                current = _stored_value(activity, assignment.field)
                normalized_current = (
                    _normalize_stored(assignment.spec, current)
                    if assignment.operator in {"add", "subtract", "add_days", "subtract_days"}
                    else current
                )
                updates[assignment.field] = _apply_assignment(
                    assignment.spec, assignment.operator, normalized_current, assignment.value
                )
            if all(_normalize_stored(spec, updates[field]) == _normalize_stored(spec, _stored_value(activity, field))
                   for field, spec in ((a.field, a.spec) for a in plan.assignments)):
                unchanged.append(activity)
            else:
                changed.append((activity, updates))
        return _MatchResult(tuple(matched), tuple(changed), tuple(unchanged))

    def _passes(self, plan: ValidatedPlan, activity: ActivityMaster) -> bool:
        outcomes = []
        for condition in plan.conditions:
            stored = _normalize_stored(condition.spec, _stored_value(activity, condition.field))
            operand = condition.value
            if condition.operator not in {"in", "not_in", "is_true", "is_false"}:
                operand = _normalize_stored(condition.spec, condition.value)
            outcomes.append(_matches(condition.spec, stored, condition.operator, operand))
        if not outcomes:
            return False
        return all(outcomes) if plan.match == "all" else any(outcomes)

    def list_runs(self, *, tenant_id: str, project_id: str, limit: int = 50) -> list[dict[str, object]]:
        return [run.as_dict() for run in self._store.list_runs(tenant_id, project_id, limit)]

    def read_run(self, *, tenant_id: str, project_id: str, run_id: str) -> dict[str, object]:
        try:
            run = self._store.get_run(tenant_id, project_id, run_id)
        except GlobalChangeRunUnknown as exc:
            raise GlobalChangeError("GLOBAL_CHANGE_RUN_NOT_FOUND", 404) from exc
        payload = run.as_dict()
        # The History route is specified as "one run with its plan and before/after
        # audit" (contract p. 55), and the plan is immutable, so the canonical JSON
        # stored with the run is the answer. The list envelope stays lean.
        payload["plan"] = json_loads(run.plan_json)
        payload["idempotency_key"] = run.idempotency_key
        return payload

    # -- write side -------------------------------------------------------
    def apply(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        preview_token: str,
        idempotency_key: str | None = None,
        selected_activity_ids: Sequence[str] | None = None,
    ) -> dict[str, object]:
        """Commit a preview, in whole or row by row.

        ``selected_activity_ids`` is Help Ch.11 printed p.19 step 5, "Select the rows to
        apply to your data", carried into step 7's Commit: the report is shown first, the
        operator ticks the rows they accept, and only those rows are written. The key's
        absence is the pre-CB-68 request shape and still means every row the preview
        showed, so an older client is never silently narrowed.
        """
        selection = _selection_rows(selected_activity_ids)
        try:
            existing = (
                self._store.find_by_idempotency_key(tenant_id, project_id, idempotency_key)
                if idempotency_key
                else None
            )
        except GlobalChangePersistenceError as exc:
            raise GlobalChangeError(str(exc), 404) from exc
        preview = self._raw_preview(tenant_id, project_id, preview_token)
        plan = validate_plan(json_loads(preview.plan_json))

        if existing is not None:
            stored_run, stored_sha = existing
            # The key identifies one *request*, and after CB-68 the row selection is part
            # of that request. ``plan_sha256`` cannot carry it - it is the preview's own
            # identity, and one preview serves both a whole commit and a row-selected one -
            # so the replay compares the rows the stored run actually wrote. A retry of the
            # same body replays; a key reused to widen or narrow the selection is refused
            # with the code the contract already defines for that, instead of answering a
            # question the caller never got an answer to.
            if stored_sha != plan_fingerprint(plan.as_payload()) or (
                selection is not None and {entry.activity_id for entry in stored_run.entries} != set(selection)
            ):
                raise GlobalChangeError("GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE", 409)
            # A replay is answered before the token's own state is re-checked:
            # the caller is retrying the request that consumed the token, not
            # asking for a second change.
            return {**stored_run.as_dict(), "replayed": True}

        self._check_token_usable(preview)

        current_revision = self._revisions.current(tenant_id, project_id)
        if current_revision != preview.project_revision:
            raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_STALE", 409)

        expected_before = self._preview_before_by_activity(tenant_id, project_id, preview)
        if selection is not None:
            if not selection:
                # Deselecting every row is not a commit. Refusing keeps the token alive, so
                # the operator can tick a row and commit it, instead of spending the preview
                # on a change nobody asked for.
                raise GlobalChangeError("GLOBAL_CHANGE_SELECTION_EMPTY", 400, preview_token)
            outside = [entry for entry in selection if entry not in expected_before]
            if outside:
                # A selection is only meaningful over the rows the report painted; an id the
                # preview never showed would be a write the operator did not see.
                raise GlobalChangeError("GLOBAL_CHANGE_SELECTION_UNKNOWN", 400, outside[0])
        result = self._evaluate(tenant_id, project_id, plan)
        wanted = None if selection is None else set(selection)
        changed = [pair for pair in result.changed if wanted is None or pair[0].activity_id in wanted]
        for activity, _updates in changed:
            snapshot = expected_before.get(activity.activity_id)
            if snapshot is None:
                raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_STALE", 409, activity.activity_id)
            if activity.record_revision != snapshot["record_revision"] or any(
                _serialize(snapshot["specs"][field], _stored_value(activity, field)) != value
                for field, value in snapshot["before"].items()
                if field in snapshot["specs"]
            ):
                # The row moved under the preview: apply refuses rather than
                # writing a value the operator never saw.
                raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_STALE", 409, activity.activity_id)

        entries: list[GlobalChangeRunEntry] = []
        owner = getattr(self._activities, "connection", None)
        # One transaction for the whole batch: either every activity this request is
        # committing is written and the run recorded, or none of it is. The scope is
        # dialect-aware because the connection is: ``BEGIN IMMEDIATE`` on SQLite, and
        # a savepoint inside the request's own transaction on the Postgres
        # deployment, where psycopg has no ``in_transaction`` to ask.
        try:
            with transaction_scope(owner):
                for activity, updates in changed:
                    previous_revision = activity.record_revision
                    merged = activity
                    for field, value in updates.items():
                        merged = _replace_field(merged, field, value)
                    saved = self._activities.save(
                        merged, expected_revision=previous_revision
                    )
                    entries.append(
                        GlobalChangeRunEntry(
                            activity_id=saved.activity_id,
                            before={field: _serialize(ASSIGNABLE_FIELDS[field], _stored_value(activity, field)) for field in updates},
                            after={field: _serialize(ASSIGNABLE_FIELDS[field], _stored_value(saved, field)) for field in updates},
                            previous_record_revision=previous_revision,
                            new_record_revision=saved.record_revision,
                        )
                    )
                run = GlobalChangeRun(
                    run_id="",
                    tenant_id=tenant_id,
                    project_id=project_id,
                    status="applied",
                    actor_id=actor_id,
                    applied_at=self._clock.now(),
                    project_revision_before=preview.project_revision,
                    # No authoritative project revision counter exists to advance; the
                    # contract's "equivalent project-level change token" is recorded
                    # instead and is reported honestly as unchanged.
                    project_revision_after=preview.project_revision,
                    plan_sha256=preview.plan_sha256,
                    plan_json=preview.plan_json,
                    matched_count=preview.matched_count,
                    unchanged_count=preview.unchanged_count,
                    affected_count=len(entries),
                    entries=tuple(entries),
                    idempotency_key=idempotency_key,
                )
                stored_run = self._store.save_run(run)
                self._store.mark_preview_applied(tenant_id, project_id, preview_token, stored_run.run_id)
                if hasattr(self._store, "record_project_change_token"):
                    self._store.record_project_change_token(
                        tenant_id, project_id, stored_run.project_revision_after, stored_run.run_id
                    )
        except GlobalChangeError:
            raise
        except Exception as exc:  # any storage failure rolls the whole batch back
            raise GlobalChangeError("GLOBAL_CHANGE_APPLY_FAILED", 500, type(exc).__name__) from exc
        return stored_run.as_dict()

    def _raw_preview(self, tenant_id: str, project_id: str, token: str) -> StoredPreview:
        try:
            return self._store.get_preview(tenant_id, project_id, token)
        except GlobalChangePreviewUnknown as exc:
            raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_UNKNOWN", 404) from exc
        except GlobalChangePersistenceError as exc:
            raise GlobalChangeError(str(exc), 400) from exc

    def _check_token_usable(self, preview: StoredPreview) -> None:
        if preview.state == "applied":
            raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED", 409)
        if preview.expires_at <= self._clock.now():
            raise GlobalChangeError("GLOBAL_CHANGE_PREVIEW_EXPIRED", 409)

    def _preview_before_by_activity(
        self, tenant_id: str, project_id: str, preview: StoredPreview
    ) -> dict[str, dict[str, Any]]:
        rows = json_loads(preview.rows_json)
        plan = validate_plan(json_loads(preview.plan_json))
        specs = {assignment.field: assignment.spec for assignment in plan.assignments}
        out: dict[str, dict[str, Any]] = {}
        for row in rows if isinstance(rows, list) else []:
            activity_id = str(row.get("activity_id"))
            out[activity_id] = {
                "before": dict(row.get("before") or {}),
                "record_revision": int(row.get("record_revision", -1)),
                "specs": specs,
            }
        return out


def _selection_rows(value: Sequence[str] | None) -> list[str] | None:
    """Normalise a row selection into an ordered, de-duplicated id list.

    ``None`` (the key absent from the request) is kept as ``None`` so the caller's
    intent stays distinguishable from an empty selection, which is a real answer the
    operator can give by unticking everything and which ``apply`` refuses rather than
    widening to "the whole preview".
    """
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, "selected_activity_ids")
    out: list[str] = []
    for entry in value:
        if not isinstance(entry, str) or not entry.strip():
            raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, "selected_activity_ids")
        if entry not in out:
            out.append(entry)
    return out


def _replace_field(activity: ActivityMaster, field: str, value: Any) -> ActivityMaster:
    """Write a validated value back in the type the authoritative store expects."""
    enum_type = FIELD_ENUMS.get(field)
    if enum_type is not None and not isinstance(value, enum_type):
        try:
            value = enum_type(value)
        except ValueError as exc:
            raise GlobalChangeError("GLOBAL_CHANGE_VALUE_INVALID", 400, f"{field}:enum") from exc
    if isinstance(value, Decimal):
        # The store is typed per column, not per plan kind: the duration counts the
        # Activity Master keeps as integers are ``int``, ``percent_complete`` is a
        # ``float``, and only ``duration_value`` is a ``Decimal``. Handing a Decimal to
        # either of the first two makes ``validate()`` refuse the row, which rolls the
        # whole batch back as GLOBAL_CHANGE_APPLY_FAILED after a preview that looked
        # correct, so the value is written in the field's own domain.
        if field in {"remaining_duration", "original_duration"}:
            value = int(value)
        elif field == "percent_complete":
            value = float(value)
    return replace(activity, **{field: value})


def json_loads(text: str) -> Any:
    return json.loads(text)


__all__ = [
    "ASSIGNABLE_FIELDS",
    "ASSIGNMENT_OPERATORS",
    "CONTRACT_VERSION",
    "FILTERABLE_FIELDS",
    "FILTER_OPERATORS",
    "GlobalChangeError",
    "GlobalChangeService",
    "PREVIEW_LIMIT_MAX",
    "SUPPORTED_SUBJECTS",
    "validate_plan",
]
