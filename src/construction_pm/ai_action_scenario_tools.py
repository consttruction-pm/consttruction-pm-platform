from __future__ import annotations

"""AI action tool for what-if schedule impact simulation over reflections.

The tool drives the canonical Scenario Service (the P6 Reflection flow) and the
Shared Scheduling Core only: it copies the source into an isolated what-if
project, applies a typed change set there, publishes a schedule snapshot so the
authoritative engine calculates it, and reports the difference the Scenario
Difference service already produces. The source project is read — every write
lands in the reflection, and the tool proves the source revision did not move.

Unsupported change semantics are refused with the supported list instead of
being approximated: this tool never invents a second scheduler, a date-shift
engine or a resource/cost model. Sections whose facts the composed services do
not carry report an explicit insufficient-data reason.
"""

import json
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Mapping

from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .backend_p0.models import BackendScope
from .calendar_exception_repository import CalendarException
from .calendar_master_repository import CalendarMaster
from .calendar_work_hours_repository import WORK_HOUR_KINDS, CalendarWorkHourRule
from .scheduling.calendar_system import CalendarSystem
from .relationship_master_repository import RelationshipMaster
from .scheduling.relationships import RelationshipType
from .scheduling.time_duration import DurationUnit

if TYPE_CHECKING:
    from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
    from .ai_action_boundary import AIActionProposal
    from .application.project_lifecycle import ProjectLifecycleService
    from .backend_p0.authoritative_schedule_facts import PublishedScheduleFactsProvider
    from .p6_activity_master_api import P6ActivityMasterAPI
    from .p6_calendar_assignment_api import P6CalendarAssignmentAPI
    from .p6_relationship_api import P6RelationshipAPI
    from .p6_schedule_snapshot_publication_api import P6ScheduleSnapshotPublicationAPI
    from .scenario_api import ScenarioService
    from .scenario_diff import ScenarioDifferenceService

SUPPORTED_CHANGE_KINDS = (
    "activity_duration_set",
    "activity_duration_extension",
    "activity_start_delay",
    "activity_finish_delay",
    "relationship_create",
    "relationship_update",
    "relationship_delete",
    "calendar_assignment",
)


@dataclass(frozen=True)
class ScenarioSimulationDependencies:
    """The canonical services one simulation runs through."""

    scenario_service: ScenarioService
    difference: ScenarioDifferenceService
    lifecycle: ProjectLifecycleService
    publication_api: P6ScheduleSnapshotPublicationAPI
    schedule_facts_provider: PublishedScheduleFactsProvider
    activity_api: P6ActivityMasterAPI
    calendar_api: Any
    settings_repository: Any
    relationship_api: P6RelationshipAPI | None = None
    calendar_assignment: P6CalendarAssignmentAPI | None = None


def _session_id(context: AIActionRuntimeContext) -> str:
    session_id = getattr(context, "session_id", None)
    if not isinstance(session_id, str) or not session_id.strip():
        raise AIActionRuntimeError("AI_ACTION_SCENARIO_SESSION_REQUIRED")
    return session_id.strip()


def _auth(context: AIActionRuntimeContext) -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
    )


def _decimal(value: object, code: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise AIActionRuntimeError(code)
    try:
        parsed = Decimal(str(value))
    except (ArithmeticError, ValueError) as exc:
        raise AIActionRuntimeError(code) from exc
    if not parsed.is_finite():
        raise AIActionRuntimeError(code)
    return parsed


def _unit(value: object, code: str) -> DurationUnit:
    if not isinstance(value, str):
        raise AIActionRuntimeError(code)
    try:
        return DurationUnit(value.strip())
    except ValueError as exc:
        raise AIActionRuntimeError(code) from exc


def _relation_type(value: object, code: str) -> RelationshipType:
    if not isinstance(value, str):
        raise AIActionRuntimeError(code)
    try:
        return RelationshipType(value.strip())
    except ValueError as exc:
        raise AIActionRuntimeError(code) from exc


def _require_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def _copy_calendars_and_assignments(
    simulation: "ScenarioSimulationDependencies",
    source_scope: BackendScope,
    reflection_scope: BackendScope,
    source_auth: AuthorizationContext,
    reflection_auth: AuthorizationContext,
) -> dict[str, int]:
    """Carry every stored calendar fact and calendar assignment to the reflection.

    The reflection copy the Scenario Service makes holds WBS, activities,
    relationships and baselines; the authoritative calculation additionally
    needs the project's calendars and its calendar overrides. They are moved
    through the same calendar API the workbook import restores them with, so
    the reflection calculates under exactly the source's calendar semantics.
    """
    copied_calendars = 0
    masters = list(simulation.calendar_api.calendar_repository.list(source_scope))

    def ready(item: CalendarMaster) -> bool:
        if not item.base_calendar_id:
            return True
        return any(
            done.calendar_id == item.base_calendar_id
            and done.calendar_version == item.base_calendar_version
            for done in done_list
        )

    done_list: list[CalendarMaster] = []
    pending = list(masters)
    while pending:
        progress = [item for item in pending if ready(item)]
        if not progress:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CALENDAR_BASE_CYCLE")
        for item in progress:
            bundle = simulation.calendar_api.get_definition(
                source_scope, item.calendar_id, item.calendar_version,
                auth_context=source_auth,
            )
            definition = None if bundle is None else bundle["definition"]
            exceptions = tuple(
                CalendarException(
                    reflection_scope,
                    item.calendar_id,
                    item.calendar_version,
                    date.fromisoformat(entry["date"]),
                    entry["mode"],
                    entry["total_work_hours"],
                    tuple(
                        (time.fromisoformat(start), time.fromisoformat(end))
                        for start, end in entry["intervals"]
                    ),
                    CalendarSystem(entry["system"]),
                )
                for entry in simulation.calendar_api.list_exceptions(
                    source_scope, item.calendar_id, item.calendar_version,
                    auth_context=source_auth,
                )
            )
            rules = tuple(
                CalendarWorkHourRule(
                    reflection_scope,
                    item.calendar_id,
                    item.calendar_version,
                    rule["kind"],
                    rule["weekday"],
                    rule["is_working_day"],
                    None if rule["total_work_hours"] is None
                    else Decimal(str(rule["total_work_hours"])),
                    tuple((str(start), str(end)) for start, end in rule["intervals"]),
                )
                for kind in sorted(WORK_HOUR_KINDS)
                for rule in simulation.calendar_api.list_work_hours(
                    source_scope, item.calendar_id, item.calendar_version, kind,
                    auth_context=source_auth,
                )
            )
            simulation.calendar_api.import_calendar(
                reflection_scope,
                calendar=replace(item, scope=reflection_scope),
                definition=definition,
                exceptions=exceptions,
                work_hours=rules,
                auth_context=reflection_auth,
            )
            done_list.append(item)
            copied_calendars += 1
            pending.remove(item)

    assignments = simulation.calendar_assignment
    copied_assignments = 0
    if assignments is not None:
        repository = assignments.assignment_repository
        for model in repository.list_activities(source_scope):
            assignments.assign(
                reflection_scope,
                activity_id=str(model.activity_id),
                calendar_id=str(model.calendar_id),
                calendar_version=str(model.calendar_version),
                auth_context=reflection_auth,
            )
            copied_assignments += 1
        save_lag = getattr(repository, "save_relationship_lag", None)
        for model in repository.list_relationship_lag(source_scope):
            if save_lag is None:
                raise AIActionRuntimeError(
                    "AI_ACTION_SCENARIO_LAG_ASSIGNMENT_SERVICE_NOT_COMPOSED"
                )
            save_lag(replace(model, scope=reflection_scope), expected_revision=None)
            copied_assignments += 1
    return {"calendars": copied_calendars, "calendar_assignments": copied_assignments}


def build_simulate_schedule_impact_tool(
    *,
    simulation: ScenarioSimulationDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build the what-if simulation tool over the canonical scenario services."""
    connection = getattr(transaction_manager, "connection", None)
    activity_connection = getattr(
        getattr(simulation.activity_api, "repository", None), "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or activity_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_SCENARIO_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_PAYLOAD_INVALID")
        if set(payload) - {"name", "timezone_name", "changes"}:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_PAYLOAD_INVALID")
        validated: dict[str, object] = {}
        name = payload.get("name")
        if name is not None:
            validated["name"] = _require_text(name, "AI_ACTION_SCENARIO_NAME_INVALID")
        timezone_name = payload.get("timezone_name")
        if timezone_name is not None:
            validated["timezone_name"] = _require_text(
                timezone_name, "AI_ACTION_SCENARIO_TIMEZONE_INVALID"
            )
        changes = payload.get("changes")
        if not isinstance(changes, list) or not 1 <= len(changes) <= 12:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGES_INVALID")
        validated_changes: list[dict[str, object]] = []
        for change in changes:
            validated_changes.append(_validate_change(change))
        validated["changes"] = validated_changes
        return validated

    def _validate_change(change: object) -> dict[str, object]:
        if not isinstance(change, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
        kind = change.get("kind")
        if kind not in SUPPORTED_CHANGE_KINDS:
            # Explicit abstention with the supported list: the roadmap requires
            # named delay semantics, not an approximate one.
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_KIND_UNSUPPORTED")
        if kind in ("activity_duration_set", "activity_duration_extension"):
            if set(change) - {"kind", "activity_id", "duration_value", "duration_unit"}:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
            duration = _decimal(
                change.get("duration_value"), "AI_ACTION_SCENARIO_DURATION_INVALID"
            )
            out: dict[str, object] = {
                "kind": kind,
                "activity_id": _require_text(
                    change.get("activity_id"), "AI_ACTION_SCENARIO_ACTIVITY_INVALID"
                ),
                # Strings, not Decimal: the runtime proves the payload is
                # JSON-serializable before a proposal record exists.
                "duration_value": str(duration),
            }
            if "duration_unit" in change:
                out["duration_unit"] = _unit(
                    change.get("duration_unit"), "AI_ACTION_SCENARIO_DURATION_INVALID"
                )
            if kind == "activity_duration_extension" and duration <= 0:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_DURATION_INVALID")
            return out
        if kind == "relationship_create":
            if set(change) - {
                "kind", "relationship_id", "predecessor_id", "successor_id",
                "relationship_type", "lag_value", "lag_unit",
            }:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
            created: dict[str, object] = {
                "kind": kind,
                "relationship_id": _require_text(
                    change.get("relationship_id"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ),
                "predecessor_id": _require_text(
                    change.get("predecessor_id"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ),
                "successor_id": _require_text(
                    change.get("successor_id"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ),
                "relationship_type": (
                    _relation_type(
                        change.get("relationship_type"),
                        "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID",
                    ).value
                    if "relationship_type" in change
                    else RelationshipType.FS.value
                ),
                "lag_value": (
                    str(_decimal(
                        change.get("lag_value"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                    ))
                    if "lag_value" in change
                    else "0"
                ),
                "lag_unit": (
                    _unit(change.get("lag_unit"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID").value
                    if "lag_unit" in change
                    else DurationUnit.WORKING_DAY.value
                ),
            }
            return created
        if kind == "relationship_update":
            if not change.get("relationship_id") or set(change) - {
                "kind", "relationship_id", "relationship_type", "lag_value", "lag_unit"
            }:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
            updated: dict[str, object] = {
                "kind": kind,
                "relationship_id": _require_text(
                    change.get("relationship_id"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ),
            }
            if "relationship_type" in change:
                updated["relationship_type"] = _relation_type(
                    change.get("relationship_type"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ).value
            if "lag_value" in change:
                updated["lag_value"] = str(_decimal(
                    change.get("lag_value"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ))
            if "lag_unit" in change:
                updated["lag_unit"] = _unit(
                    change.get("lag_unit"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ).value
            return updated
        if kind == "relationship_delete":
            if set(change) - {"kind", "relationship_id"}:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
            return {
                "kind": kind,
                "relationship_id": _require_text(
                    change.get("relationship_id"), "AI_ACTION_SCENARIO_RELATIONSHIP_INVALID"
                ),
            }
        if kind in ("activity_start_delay", "activity_finish_delay"):
            if set(change) - {"kind", "activity_id", "days"}:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
            days = _decimal(change.get("days"), "AI_ACTION_SCENARIO_DELAY_INVALID")
            if days <= 0 or days != days.to_integral_value() or days > 3650:
                raise AIActionRuntimeError("AI_ACTION_SCENARIO_DELAY_INVALID")
            return {
                "kind": kind,
                "activity_id": _require_text(
                    change.get("activity_id"), "AI_ACTION_SCENARIO_ACTIVITY_INVALID"
                ),
                "days": int(days),
            }
        # calendar_assignment
        if set(change) - {"kind", "activity_id", "calendar_id", "calendar_version"}:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CHANGE_INVALID")
        return {
            "kind": kind,
            "activity_id": _require_text(
                change.get("activity_id"), "AI_ACTION_SCENARIO_ACTIVITY_INVALID"
            ),
            "calendar_id": _require_text(
                change.get("calendar_id"), "AI_ACTION_SCENARIO_CALENDAR_INVALID"
            ),
            "calendar_version": _require_text(
                change.get("calendar_version"), "AI_ACTION_SCENARIO_CALENDAR_INVALID"
            ),
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        """Refuse a proposal whose referenced records the source does not hold."""
        context.validate()
        _session_id(context)
        revision = int(context.project_revision_id, 10)
        source_scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = _auth(context)
        for change in payload["changes"]:
            kind = change["kind"]
            if kind in (
                "activity_duration_set",
                "activity_duration_extension",
                "activity_start_delay",
                "activity_finish_delay",
            ):
                if simulation.activity_api.repository.get(
                    source_scope, str(change["activity_id"])
                ) is None:
                    raise AIActionRuntimeError(
                        f"AI_ACTION_SCENARIO_ACTIVITY_NOT_FOUND:{change['activity_id']}"
                    )
            elif kind == "relationship_create":
                if simulation.relationship_api is None:
                    raise AIActionRuntimeError(
                        "AI_ACTION_SCENARIO_RELATIONSHIP_SERVICE_NOT_COMPOSED"
                    )
                for key in ("predecessor_id", "successor_id"):
                    if simulation.activity_api.repository.get(
                        source_scope, str(change[key])
                    ) is None:
                        raise AIActionRuntimeError(
                            f"AI_ACTION_SCENARIO_ACTIVITY_NOT_FOUND:{change[key]}"
                        )
            elif kind in ("relationship_update", "relationship_delete"):
                if simulation.relationship_api is None:
                    raise AIActionRuntimeError(
                        "AI_ACTION_SCENARIO_RELATIONSHIP_SERVICE_NOT_COMPOSED"
                    )
                if simulation.relationship_api.get(
                    source_scope, str(change["relationship_id"]), auth_context=auth
                ) is None:
                    raise AIActionRuntimeError(
                        f"AI_ACTION_SCENARIO_RELATIONSHIP_NOT_FOUND:{change['relationship_id']}"
                    )
            elif kind == "calendar_assignment":
                if simulation.calendar_assignment is None:
                    raise AIActionRuntimeError(
                        "AI_ACTION_SCENARIO_CALENDAR_SERVICE_NOT_COMPOSED"
                    )
                if simulation.activity_api.repository.get(
                    source_scope, str(change["activity_id"])
                ) is None:
                    raise AIActionRuntimeError(
                        f"AI_ACTION_SCENARIO_ACTIVITY_NOT_FOUND:{change['activity_id']}"
                    )

    def _apply_change(
        change: Mapping[str, object],
        scope: BackendScope,
        auth: AuthorizationContext,
    ) -> dict[str, object]:
        kind = change["kind"]
        if kind in ("activity_start_delay", "activity_finish_delay"):
            existing = simulation.activity_api.repository.get(
                scope, str(change["activity_id"])
            )
            if existing is None:
                raise AIActionRuntimeError(
                    f"AI_ACTION_SCENARIO_ACTIVITY_NOT_FOUND:{change['activity_id']}"
                )
            days = int(change["days"])

            def shift(value: object) -> object:
                if value is None:
                    return None
                return date.fromisoformat(str(value).strip()) + timedelta(days=days)

            fields: dict[str, object] = {}
            before_values: dict[str, object] = {}
            after_values: dict[str, object] = {}
            if kind == "activity_start_delay":
                # The whole stored window moves: an unshifted actual_finish
                # would precede the new actual_start and the composer refuses
                # the activity instead of silently reordering the dates.
                fields["actual_start"] = shift(existing.actual_start)
                fields["actual_finish"] = shift(existing.actual_finish)
                fields["expected_finish"] = shift(existing.expected_finish)
            else:
                fields["actual_finish"] = shift(existing.actual_finish)
                fields["expected_finish"] = shift(existing.expected_finish)
            for field in fields:
                before_values[field] = (
                    None if getattr(existing, field) is None
                    else str(getattr(existing, field))
                )
                after_values[field] = (
                    None if fields[field] is None else str(fields[field])
                )
            updated = replace(existing, **fields)
            simulation.activity_api.update(
                updated, auth_context=auth, expected_revision=existing.record_revision
            )
            return {
                "kind": kind,
                "activity_id": str(change["activity_id"]),
                "field": "stored_dates",
                "before": before_values,
                "after": after_values,
            }
        if kind in ("activity_duration_set", "activity_duration_extension"):
            existing = simulation.activity_api.repository.get(
                scope, str(change["activity_id"])
            )
            if existing is None:
                raise AIActionRuntimeError(
                    f"AI_ACTION_SCENARIO_ACTIVITY_NOT_FOUND:{change['activity_id']}"
                )
            before = str(existing.duration_value)
            if kind == "activity_duration_set":
                duration = Decimal(str(change["duration_value"]))
            else:
                duration = Decimal(before) + Decimal(str(change["duration_value"]))
            updated = replace(
                existing,
                duration_value=duration,
                duration_unit=change.get("duration_unit", existing.duration_unit),
            )
            simulation.activity_api.update(
                updated, auth_context=auth, expected_revision=existing.record_revision
            )
            return {
                "kind": kind,
                "activity_id": str(change["activity_id"]),
                "field": "duration_value",
                "before": before,
                "after": str(duration),
            }
        if simulation.relationship_api is None:
            raise AIActionRuntimeError(
                "AI_ACTION_SCENARIO_RELATIONSHIP_SERVICE_NOT_COMPOSED"
            )
        if kind == "relationship_create":
            relationship = RelationshipMaster(
                scope=scope,
                relationship_id=str(change["relationship_id"]),
                predecessor_id=str(change["predecessor_id"]),
                successor_id=str(change["successor_id"]),
                relationship_type=RelationshipType(str(change["relationship_type"])),
                lag_value=Decimal(str(change["lag_value"])),
                lag_unit=DurationUnit(str(change["lag_unit"])),
            )
            simulation.relationship_api.create(
                relationship, auth_context=auth, expected_revision=None
            )
            return {
                "kind": kind,
                "relationship_id": str(change["relationship_id"]),
                "before": None,
                "after": {
                    "predecessor_id": str(change["predecessor_id"]),
                    "successor_id": str(change["successor_id"]),
                    "relationship_type": str(change["relationship_type"]),
                    "lag_value": str(change["lag_value"]),
                    "lag_unit": str(change["lag_unit"]),
                },
            }
        if kind == "relationship_delete":
            existing = simulation.relationship_api.get(
                scope, str(change["relationship_id"]), auth_context=auth
            )
            if existing is None:
                raise AIActionRuntimeError(
                    f"AI_ACTION_SCENARIO_RELATIONSHIP_NOT_FOUND:{change['relationship_id']}"
                )
            simulation.relationship_api.delete(
                scope,
                str(change["relationship_id"]),
                expected_revision=int(existing["record_revision"]),
                auth_context=auth,
            )
            return {
                "kind": kind,
                "relationship_id": str(change["relationship_id"]),
                "before": existing,
                "after": None,
            }
        if kind == "relationship_update":
            existing = simulation.relationship_api.get(
                scope, str(change["relationship_id"]), auth_context=auth
            )
            if existing is None:
                raise AIActionRuntimeError(
                    f"AI_ACTION_SCENARIO_RELATIONSHIP_NOT_FOUND:{change['relationship_id']}"
                )
            relationship = RelationshipMaster(
                scope=scope,
                relationship_id=str(change["relationship_id"]),
                predecessor_id=str(existing["predecessor_id"]),
                successor_id=str(existing["successor_id"]),
                relationship_type=RelationshipType(
                    str(change.get("relationship_type", existing["relationship_type"]))
                ),
                lag_value=(
                    Decimal(str(change["lag_value"]))
                    if "lag_value" in change
                    else Decimal(str(existing["lag_value"]))
                ),
                lag_unit=DurationUnit(
                    str(change.get("lag_unit", existing["lag_unit"]))
                ),
            )
            simulation.relationship_api.update(
                relationship,
                expected_revision=int(existing["record_revision"]),
                auth_context=auth,
            )
            return {
                "kind": kind,
                "relationship_id": str(change["relationship_id"]),
                "before": {
                    "relationship_type": str(existing["relationship_type"]),
                    "lag_value": str(existing["lag_value"]),
                    "lag_unit": str(existing["lag_unit"]),
                },
                "after": {
                    "relationship_type": str(relationship.relationship_type.value),
                    "lag_value": str(relationship.lag_value),
                    "lag_unit": str(relationship.lag_unit.value),
                },
            }
        # calendar_assignment
        if simulation.calendar_assignment is None:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_CALENDAR_SERVICE_NOT_COMPOSED")
        result = simulation.calendar_assignment.assign(
            scope,
            activity_id=str(change["activity_id"]),
            calendar_id=str(change["calendar_id"]),
            calendar_version=str(change["calendar_version"]),
            auth_context=auth,
        )
        return {
            "kind": kind,
            "activity_id": str(change["activity_id"]),
            "before": result.get("previous_calendar") if isinstance(result, Mapping) else None,
            "after": {
                "calendar_id": str(change["calendar_id"]),
                "calendar_version": str(change["calendar_version"]),
            },
        }

    def _facts_summary(scope: BackendScope, auth: AuthorizationContext) -> dict[str, object]:
        data = simulation.schedule_facts_provider(scope, auth)
        if not isinstance(data, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")
        activities = data.get("activities")
        if not isinstance(activities, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")
        critical = [
            (activity_id, facts)
            for activity_id, facts in activities.items()
            if isinstance(facts, Mapping) and facts.get("critical") is True
        ]
        critical.sort(key=lambda item: (str(item[1].get("early_start")), str(item[0])))
        floats = [
            facts["total_float"]
            for facts in activities.values()
            if isinstance(facts, Mapping) and isinstance(facts.get("total_float"), (int, float))
        ]
        summary: dict[str, object] = {
            "activity_count": data.get("activity_count", len(activities)),
            "critical_activity_count": len(critical),
            "critical_path_activity_ids": [activity_id for activity_id, _facts in critical],
            "project_finish": data.get("project_finish"),
            "calculation_run_identity": data.get("calculation_run_identity"),
        }
        if floats:
            summary["total_float_min"] = min(floats)
            summary["total_float_max"] = max(floats)
        return summary

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_TOOL_SCOPE_MISMATCH")
        session_id = _session_id(context)
        auth = _auth(context)
        revision = int(context.project_revision_id, 10)
        source_scope = BackendScope(context.tenant_id, context.project_id, revision)

        source_before = simulation.lifecycle.get_project(
            session_id, context.project_id, now=datetime.now(timezone.utc)
        )
        source_revision_before = source_before.revision

        reflection_id = f"{context.project_id}-sim-{idempotency_key.strip()[:8] or 'run'}"
        created = simulation.scenario_service.create_reflection(
            session_id,
            context.project_id,
            name=str(payload.get("name") or f"What-if {idempotency_key.strip()[:8]}"),
            reflection_project_id=reflection_id,
        )
        record = simulation.scenario_service.require_reflection(
            context.tenant_id, reflection_id
        )
        reflection = simulation.lifecycle.get_project(
            session_id, reflection_id, now=datetime.now(timezone.utc)
        )
        # The write boundaries authorize against the scope they serve, so the
        # reflection writes carry a reflection-scoped authorization context;
        # the source context is used only for reading the source.
        reflection_auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=reflection_id,
            user_id=context.subject_id,
            roles=context.roles,
        )

        applied = [
            _apply_change(
                change,
                BackendScope(context.tenant_id, reflection_id, reflection.revision),
                reflection_auth,
            )
            for change in payload["changes"]
        ]

        # The changes advanced the reflection's revision. Re-read it and carry
        # the source's own schedule settings onto the reflection, so the same
        # authoritative calculation runs on the changed copy; the settings row
        # must live at the exact scope the snapshot is published from.
        reflection = simulation.lifecycle.get_project(
            session_id, reflection_id, now=datetime.now(timezone.utc)
        )
        reflection_scope = BackendScope(
            context.tenant_id, reflection_id, reflection.revision
        )
        copied_calendar_rows = _copy_calendars_and_assignments(
            simulation, source_scope, reflection_scope, auth, reflection_auth
        )
        source_settings = simulation.settings_repository.get(source_scope)
        if source_settings is None:
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_SOURCE_SETTINGS_MISSING")
        simulation.settings_repository.save(
            replace(source_settings, scope=reflection_scope), expected_revision=0
        )

        publish = simulation.publication_api.publish(
            reflection_scope,
            timezone_name=str(payload.get("timezone_name") or "UTC"),
            auth_context=reflection_auth,
            idempotency_key=f"{idempotency_key}:publish",
        )
        after = _facts_summary(reflection_scope, reflection_auth)
        before = _facts_summary(source_scope, auth)

        difference = simulation.difference.compare(
            session_id, reflection_id, persist=True
        )
        # The difference service answers with its own recorded facts; both the
        # mapping shape (an HTTP-shaped run) and the result object shape are
        # read here and nothing is recomputed.
        if isinstance(difference, Mapping):
            difference_payload = (
                difference.get("result")
                if isinstance(difference.get("result"), Mapping)
                else difference
            )
            run_record = difference.get("run")
        else:
            difference_payload = (
                difference.summary() if hasattr(difference, "summary") else {}
            )
            run_record = None
        difference_summary = json.loads(
            json.dumps(difference_payload.get("summary"), default=str)
        ) if isinstance(difference_payload, Mapping) else None
        changed_ids = (
            [str(item) for item in difference_payload.get("changed_activity_ids", ())]
            if isinstance(difference_payload, Mapping)
            and difference_payload.get("changed_activity_ids")
            else []
        )
        source_moved = bool(
            getattr(difference, "source_moved_after_reflection", False)
        )

        source_after = simulation.lifecycle.get_project(
            session_id, context.project_id, now=datetime.now(timezone.utc)
        )
        source_unchanged = source_after.revision == source_revision_before

        return {
            "contract_version": "ai-simulate-schedule-impact.v1",
            "kind": "simulate_schedule_impact",
            "scenario": {
                "reflection_project_id": reflection_id,
                "reflection_name": reflection.name,
                "source_project_id": context.project_id,
                "source_revision_at_creation": record.source_revision,
                "copied": created if isinstance(created, Mapping) else None,
            },
            "changes": applied,
            "before": before,
            "after": after,
            "difference": {
                "summary": difference_summary,
                "changed_activity_count": (
                    len(changed_ids)
                    if changed_ids
                    else int((difference_summary or {}).get("changed_activities", 0))
                ),
                "changed_activity_ids_sample": changed_ids[:10],
                "run": run_record,
                "source_moved_after_reflection": source_moved,
            },
            "resources": {
                "status": "insufficient_data",
                "reason": "AI_ACTION_SCENARIO_RESOURCES_OUTSIDE_DIFF_CONTRACT",
            },
            "cost": {
                "status": "insufficient_data",
                "reason": "AI_ACTION_SCENARIO_COST_OUTSIDE_DIFF_CONTRACT",
            },
            "provenance": {
                "engine": "shared-scheduling-core",
                "copied_calendar_rows": copied_calendar_rows,
                "timezone_name": str(payload.get("timezone_name") or "UTC"),
                "source_snapshot_identity": (
                    simulation.schedule_facts_provider.latest_snapshot_id(source_scope)
                ),
                "reflection_snapshot_id": publish.get("snapshot_id"),
                "reflection_calculation_identity": publish.get("calculation_identity"),
                "reflection_snapshot_hash": publish.get("snapshot_hash"),
            },
            "source_immutability": {
                "source_revision_before": source_revision_before,
                "source_revision_after": source_after.revision,
                "unchanged": source_unchanged,
            },
        }

    return AIActionToolDefinition(
        tool_name="scenario.simulate_impact",
        action="create",
        resource_domain="scenario",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Run a what-if schedule impact simulation: copy the project into an "
            "isolated reflection, apply a typed change set there (activity "
            "duration set/extension, relationship create/update/delete, calendar "
            "assignment), calculate it through the Shared Scheduling Core and "
            "report before/after finish, critical chain, float and the stored "
            "difference. The source project is never modified; unsupported change "
            "kinds are refused with the supported list."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "name": {"type": "string", "minLength": 1},
                "timezone_name": {"type": "string", "minLength": 1},
                "changes": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 12,
                    "items": {"type": "object"},
                },
            },
            "required": ["changes"],
        },
    )


__all__ = [
    "SUPPORTED_CHANGE_KINDS",
    "ScenarioSimulationDependencies",
    "build_simulate_schedule_impact_tool",
]
