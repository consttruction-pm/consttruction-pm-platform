"""Coaching sessions as assistant capabilities, over the reference bundle and the journal.

The Roadmap's P2 row asks for "Guided, stateful coaching by skill level using approved reference
projects", and draws the boundary that shapes this module: "Read-only against reference data;
session progress may be persisted separately; pre-flight readiness for each lesson/activity"
(docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44). So three things are separated here:
the immutable reference bundle (read by :mod:`construction_pm.coaching_preflight`), the coach's
own append-only journal (:mod:`construction_pm.coaching_persistence`), and these tools, which
compose the two and never let a payload name a tenant, an actor or a session scope.

Three tools:

``coaching.session_start``
    Runs the pre-flight against an approved reference project, freezes the lesson plan the
    readiness answer produced, and appends the session's first journal version. A project whose
    pre-flight is BLOCKED starts nothing: the answer carries the diagnostics and the blocked
    lessons instead of a session id, because "the lesson cannot be taught on this data" is the
    useful reply, not a silently degraded one. The session stores the digest of the readiness
    report it was approved against, so a later read can prove which facts it rested on.

``coaching.progress_record``
    Appends the next version: a completed lesson, a status change, or a note. The plan stays
    frozen, the readiness digest is carried forward rather than re-decided, and the writer names
    the version it read, so two concurrent writers cannot both believe they are current.

``coaching.session_read``
    The session as stored -- current version, progress against the frozen plan, and the version
    trail -- or the actor's recent sessions. Reads never write, and every row is scoped to the
    authenticated tenant and actor rather than to anything the caller supplied.

All three are classified ``read``/``project.read``, the way ``compliance.run_checks`` is: they
change no engineering data, and the only row they append is the coach's own record of a lesson.
The append is stated in the answer (``"writes"``) and proved by reading it back, so the
classification is a claim the response verifies rather than one it hides.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Mapping
from uuid import uuid4

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
    ProjectAccessResolver,
)
from .coaching_persistence import (
    ENTRY_KINDS,
    LIST_LIMIT_MAX,
    MAX_PLAN_LESSONS,
    SESSION_CONTRACT,
    SESSION_STATUSES,
    CoachingSessionError,
    CoachingSessionRecord,
    session_readiness_digest,
)
from .coaching_playbook import (
    DEFAULT_PLAYBOOK,
    PLAYBOOK_VERSION,
    SKILL_LEVELS,
    CoachingPlaybook,
)
from .coaching_preflight import (
    PreflightError,
    PreflightReport,
    preflight_reference_project,
)
from .importing.reference_persistence import load_bundle

COACHING_TOOL_NAMES = (
    "coaching.session_start",
    "coaching.progress_record",
    "coaching.session_read",
)

COACHING_CONTRACT_VERSION = "ai-coaching-session-tools.v1"

#: The entry kinds this tool may append. ``started`` belongs to ``coaching.session_start`` alone:
#: a second start of one session is a defect, not progress.
PROGRESS_ENTRY_KINDS = tuple(kind for kind in ENTRY_KINDS if kind != "started")

DEFAULT_REFERENCE_PROJECT = "CUBI-REF-001"
MAX_NOTE_CHARS = 1_000
MAX_SESSION_ID_CHARS = 64
#: A session read returns at most this many journal versions; the rest are counted, not listed.
MAX_LISTED_HISTORY = 40
_SESSION_ID_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_"
)


@dataclass(frozen=True)
class CoachingToolDependencies:
    """The journal store, the reference bundle, and the policy the deployment already runs.

    ``bundle`` is optional because the fixture bundle is large and a long-lived process should
    load it once; a caller that supplies its own mapping (a test, or a deployment that materialised
    the reference projects elsewhere) keeps the tools honest about which rows they measured.
    """

    session_store: object
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    bundle: Mapping[str, object] | None = None
    playbook: CoachingPlaybook = DEFAULT_PLAYBOOK
    clock: Callable[[], datetime] | None = None


_SHARED_BUNDLE: Mapping[str, object] | None = None


def _reference_bundle(dependencies: CoachingToolDependencies) -> Mapping[str, object]:
    """The approved reference bundle, loaded once per process unless the caller supplies one.

    Reading the bundle is the whole cost of a coaching measurement, and the file is versioned
    immutable data, so one parse per process is what a long-lived deployment should do. The
    pre-flight is proven read-only against this mapping by ``tests/test_coaching_preflight.py``,
    and every answer here carries the digest it measured, so a shared read stays auditable.
    """

    global _SHARED_BUNDLE
    if dependencies.bundle is not None:
        return dependencies.bundle
    if _SHARED_BUNDLE is None:
        _SHARED_BUNDLE = load_bundle()
    return _SHARED_BUNDLE


def _reference_projects(dependencies: CoachingToolDependencies) -> tuple[str, ...]:
    projects = _reference_bundle(dependencies).get("projects")
    if not isinstance(projects, Mapping) or not projects:
        raise AIActionRuntimeError("COACHING_REFERENCE_BUNDLE_EMPTY")
    return tuple(sorted(str(code) for code in projects))


def _bundle_digest(bundle: Mapping[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(bundle, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def _auth_context(
    context: AIActionRuntimeContext, dependencies: CoachingToolDependencies
) -> AuthorizationContext:
    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = dependencies.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(context.tenant_id, context.project_id, context.subject_id)
        )
    return auth


def _checked_scope(
    context: AIActionRuntimeContext, dependencies: CoachingToolDependencies
) -> AuthorizationContext:
    """Server-side identity and grant, never taken from the payload.

    The coaching surface is scoped to the signed-in person: a journal row names a tenant and an
    actor, and reading another engineer's coaching history is not a capability this deployment
    offers. The grant asked for is ``project.read`` -- the same one the pre-flight's own reads and
    ``compliance.run_checks`` answer on -- because these tools change no engineering data.
    """

    if not context.tenant_id.strip() or not context.subject_id.strip():
        raise AIActionRuntimeError("COACHING_SESSION_SCOPE_REQUIRED")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("COACHING_NOT_AUTHORIZED")
    return auth


def _checked_execution(
    proposal: AIActionProposal, context: AIActionRuntimeContext
) -> None:
    """The proposal being executed must be the one the authenticated scope produced.

    A coaching journal row is keyed on the tenant and actor it was written for and carries the
    proposal's idempotency key, so an execution handed another subject's proposal would append a
    session its own author cannot read back.
    """

    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("COACHING_TOOL_SCOPE_MISMATCH")


def _now(dependencies: CoachingToolDependencies) -> datetime:
    value = dependencies.clock() if dependencies.clock is not None else datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("COACHING_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _text(value: object, code: str, *, limit: int = 0) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    text = value.strip()
    if limit and len(text) > limit:
        raise AIActionRuntimeError(code)
    return text


def _optional_text(
    payload: Mapping[str, object], key: str, code: str, *, limit: int = 0
) -> str | None:
    value = payload.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _text(value, code, limit=limit)


def _skill_level(value: object, playbook: CoachingPlaybook) -> str:
    level = _text(value, "COACHING_SKILL_LEVEL_INVALID")
    if level not in playbook.skill_levels:
        raise AIActionRuntimeError("COACHING_SKILL_LEVEL_INVALID")
    return level


def _lesson_ids(value: object) -> tuple[str, ...] | None:
    if value is None:
        return None
    raw = value.split(",") if isinstance(value, str) else value
    if not isinstance(raw, (list, tuple)) or not raw:
        raise AIActionRuntimeError("COACHING_LESSON_IDS_INVALID")
    ids = tuple(dict.fromkeys(_text(item, "COACHING_LESSON_IDS_INVALID") for item in raw))
    if len(ids) > MAX_PLAN_LESSONS:
        raise AIActionRuntimeError("COACHING_PLAN_TOO_LARGE")
    return ids


def _session_id(value: object, *, required: bool) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise AIActionRuntimeError("COACHING_SESSION_ID_REQUIRED")
        return None
    text = _text(value, "COACHING_SESSION_ID_INVALID", limit=MAX_SESSION_ID_CHARS)
    # The id becomes part of a primary key and appears in answers; keeping it to a plain alphabet
    # means a caller cannot smuggle a separator into a scope string.
    if any(char not in _SESSION_ID_CHARS for char in text):
        raise AIActionRuntimeError("COACHING_SESSION_ID_INVALID")
    return text


def _persisted(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise AIActionRuntimeError("COACHING_PERSISTED_STATE_INVALID")
    unknown = set(value) - {"exists", "run", "capacity_load", "leveling_log"}
    if unknown:
        raise AIActionRuntimeError("COACHING_PERSISTED_STATE_INVALID")
    return dict(value)


def _progress(current: CoachingSessionRecord) -> dict[str, object]:
    remaining = [lesson_id for lesson_id in current.plan if lesson_id not in set(current.completed)]
    return {
        "plan_size": len(current.plan),
        "completed_count": len(current.completed),
        "remaining_count": len(remaining),
        "remaining_lessons": remaining,
        "next_lesson": remaining[0] if remaining else None,
        "percent_complete": round(100.0 * len(current.completed) / len(current.plan), 1),
    }


def _lesson_brief(dependencies: CoachingToolDependencies, lesson_id: str) -> dict[str, object]:
    lesson = dependencies.playbook.lesson(lesson_id)
    if lesson is None:
        return {"lesson_id": lesson_id, "unknown_in_curriculum": True}
    return {
        "lesson_id": lesson.lesson_id,
        "title": lesson.title,
        "objective": lesson.objective,
        "domain": lesson.domain,
        "skill_level": lesson.skill_level,
        "practice_activity": lesson.practice_activity,
        "tools": list(lesson.tools),
        "steps": list(lesson.steps),
        "success_criteria": list(lesson.success_criteria),
        "reference_sections": list(lesson.reference_sections),
        "estimated_minutes": lesson.estimated_minutes,
    }


def _lesson_plan(
    dependencies: CoachingToolDependencies, report: PreflightReport
) -> list[dict[str, object]]:
    return [
        {
            **_lesson_brief(dependencies, readiness.lesson_id),
            "readiness": readiness.status,
            "blockers": list(readiness.blockers),
            "warnings": list(readiness.warnings),
            "skipped": list(readiness.skipped),
        }
        for readiness in report.lessons
    ]


def _report_summary(report: PreflightReport) -> dict[str, object]:
    return {
        "status": report.status,
        "blocking_checks": list(report.blocking_checks),
        "warning_checks": list(report.warning_checks),
        "skipped_checks": list(report.skipped_checks),
        "lesson_readiness": [
            {
                "lesson_id": item.lesson_id,
                "status": item.status,
                "blockers": list(item.blockers),
            }
            for item in report.lessons
        ],
        "capability_readiness": dict(report.capability_readiness),
    }


def _record_of(
    *,
    session_id: str,
    session_version: int,
    context: AIActionRuntimeContext,
    project_code: str,
    skill_level: str,
    status: str,
    readiness: str,
    readiness_digest: str,
    plan: tuple[str, ...],
    completed: tuple[str, ...],
    entry: Mapping[str, object],
    idempotency_key: str,
    recorded_at: datetime,
    playbook: CoachingPlaybook,
) -> CoachingSessionRecord:
    return CoachingSessionRecord(
        session_id=session_id,
        session_version=session_version,
        tenant_id=context.tenant_id,
        actor_user_id=context.subject_id,
        project_code=project_code,
        playbook_version=playbook.version,
        skill_level=skill_level,
        status=status,
        readiness=readiness,
        readiness_digest=readiness_digest,
        plan=tuple(plan),
        completed=tuple(completed),
        entry=dict(entry),
        idempotency_key=idempotency_key,
        recorded_at=recorded_at,
    )


def _progress_view(
    dependencies: CoachingToolDependencies, record: CoachingSessionRecord
) -> dict[str, object]:
    """What a stored journal version says about itself, independent of who asked.

    Both the fresh append and the replayed retry answer with this mapping, so a caller parsing a
    progress answer never has to know which of the two paths produced it.
    """

    progress = _progress(record)
    return {
        "entry": dict(record.entry),
        "session": record.as_dict(),
        "progress": progress,
        "completed_lessons": list(record.completed),
        "next_lesson": (
            _lesson_brief(dependencies, record.plan[len(record.completed)])
            if len(record.completed) < len(record.plan)
            else None
        ),
        "session_complete": record.status == "completed" or not progress["remaining_lessons"],
        "readiness_carried_forward": {
            "readiness": record.readiness,
            "readiness_digest": record.readiness_digest,
            "reason": (
                "The session keeps the readiness answer its plan was frozen against; "
                "coaching.session_start re-measures when a new session is opened."
            ),
        },
    }


def build_coaching_session_start_tool(
    *,
    dependencies: CoachingToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Measure a reference project, freeze a plan, and open the session the plan belongs to."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "reference_project", "skill_level", "lesson_ids", "session_id", "note", "persisted",
        }:
            raise AIActionRuntimeError("COACHING_START_PAYLOAD_INVALID")
        validated: dict[str, object] = {
            "reference_project": (
                _text(payload["reference_project"], "COACHING_REFERENCE_PROJECT_INVALID")
                if payload.get("reference_project") is not None
                else DEFAULT_REFERENCE_PROJECT
            ),
            "skill_level": _skill_level(
                payload.get("skill_level") or "foundation", dependencies.playbook
            ),
            "lesson_ids": _lesson_ids(payload.get("lesson_ids")),
            "session_id": _session_id(payload.get("session_id"), required=False),
            "note": _optional_text(
                payload, "note", "COACHING_NOTE_INVALID", limit=MAX_NOTE_CHARS
            ),
            "persisted": _persisted(payload.get("persisted")),
        }
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)
        if payload["reference_project"] not in _reference_projects(dependencies):
            raise AIActionRuntimeError("COACHING_REFERENCE_PROJECT_UNKNOWN")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        bundle = _reference_bundle(dependencies)
        project_code = str(payload["reference_project"])
        if project_code not in _reference_projects(dependencies):
            raise AIActionRuntimeError("COACHING_REFERENCE_PROJECT_UNKNOWN")
        # The boundary is measured, not asserted: the same digest before and after the pre-flight
        # is the proof that coaching read the reference project without editing it.
        before = _bundle_digest(bundle)
        try:
            report = preflight_reference_project(
                bundle,
                project_code,
                playbook=dependencies.playbook,
                skill_level=str(payload["skill_level"]),
                lesson_ids=payload["lesson_ids"],
                persisted=payload["persisted"],
            )
            readiness_digest = session_readiness_digest(report.as_dict())
        except (PreflightError, CoachingSessionError) as exc:
            raise AIActionRuntimeError(str(exc.code)) from exc
        if _bundle_digest(bundle) != before:
            raise AIActionRuntimeError("COACHING_REFERENCE_BUNDLE_CHANGED")

        session_id = str(payload["session_id"] or f"cs-{uuid4().hex[:20]}")
        plan = tuple(item.lesson_id for item in report.lessons)
        if not plan:
            raise AIActionRuntimeError("COACHING_PLAN_EMPTY")
        entry: dict[str, object] = {
            "kind": "started",
            "reference_project": project_code,
            "playbook_version": report.playbook_version,
            "asked_from_project": context.project_id,
            "note": payload["note"],
            "readiness": _report_summary(report),
        }
        record = _record_of(
            session_id=session_id,
            session_version=1,
            context=context,
            project_code=project_code,
            skill_level=str(payload["skill_level"]),
            status="active",
            readiness=report.status,
            readiness_digest=readiness_digest,
            plan=plan,
            completed=(),
            entry=entry,
            idempotency_key=idempotency_key,
            recorded_at=_now(dependencies),
            playbook=dependencies.playbook,
        )

        if report.status == "BLOCKED":
            # Nothing is written for a session the pre-flight refuses: the answer is the
            # diagnostics, so the learner is told what has to be repaired on the reference data.
            return {
                "contract_version": COACHING_CONTRACT_VERSION,
                "kind": "coaching_session_start_refused",
                "started": False,
                "refusal": "COACHING_PREFLIGHT_BLOCKED",
                "session": None,
                "session_id": session_id,
                "reference_project": project_code,
                "readiness": _report_summary(report),
                "blocked_lessons": [
                    {
                        "lesson_id": item.lesson_id,
                        "blockers": list(item.blockers),
                        "unavailable_operations": list(item.unavailable_operations),
                    }
                    for item in report.lessons
                    if item.status == "BLOCKED"
                ],
                "writes": "none: a blocked pre-flight appends no journal version",
                "provenance": {
                    "service": "coaching-preflight",
                    "preflight_contract": report.contract_version,
                    "playbook_version": report.playbook_version,
                    "reference_digest": report.reference_digest,
                    "actor_id": context.subject_id,
                    "idempotency_key": idempotency_key,
                },
            }

        # Neither journal index names an actor: a version is keyed on (tenant, session, version)
        # and a replay on (tenant, idempotency key). So a session id another engineer already
        # opened in this tenant is refused here, where the answer is a named collision, instead of
        # reaching the store where the loser's insert is silently a no-op.
        spoken_for = dependencies.session_store.get_current(
            tenant_id=context.tenant_id, session_id=session_id
        )
        if spoken_for is not None and spoken_for.actor_user_id != context.subject_id:
            raise AIActionRuntimeError("COACHING_SESSION_ID_TAKEN")
        started_before = dependencies.session_store.get_current(
            tenant_id=context.tenant_id, session_id=session_id, actor_user_id=context.subject_id
        )
        if started_before is not None and started_before.idempotency_key != idempotency_key:
            # Only this request's own key may produce version 1 of a session id: a second start
            # under a different key is a collision the caller has to resolve, not a retry.
            raise AIActionRuntimeError("COACHING_SESSION_ALREADY_STARTED")
        try:
            stored = dependencies.session_store.append(record, expected_version=0)
        except CoachingSessionError as exc:
            raise AIActionRuntimeError(str(exc.code)) from exc
        if stored.session_id != session_id or stored.actor_user_id != context.subject_id:
            # A key that already produced someone else's entry is a conflict, not a replay: serving
            # that record back would describe a session this actor cannot read or progress.
            raise AIActionRuntimeError("COACHING_SESSION_REQUEST_CONFLICT")
        reopened = dependencies.session_store.get_current(
            tenant_id=context.tenant_id, session_id=session_id, actor_user_id=context.subject_id
        )
        if reopened is None or reopened.as_dict() != stored.as_dict():
            raise AIActionRuntimeError("COACHING_SESSION_READ_BACK_FAILED")
        if _bundle_digest(bundle) != before:
            raise AIActionRuntimeError("COACHING_REFERENCE_BUNDLE_CHANGED")

        return {
            "contract_version": COACHING_CONTRACT_VERSION,
            "kind": "coaching_session_start",
            "session_contract": SESSION_CONTRACT,
            "started": True,
            # A retry of the same request key replays the stored version instead of starting a
            # second session, which is what the journal's unique idempotency index guarantees.
            "replayed": started_before is not None,
            "session": reopened.as_dict(),
            "session_id": session_id,
            "reference_project": project_code,
            "skill_level": reopened.skill_level,
            "plan": _lesson_plan(dependencies, report),
            "progress": _progress(reopened),
            "first_lesson": _lesson_brief(dependencies, plan[0]),
            "readiness": _report_summary(report),
            "readiness_report": report.as_dict(),
            "supported_operations": list(report.supported_operations),
            "vocabularies": {
                "skill_levels": list(dependencies.playbook.skill_levels),
                "session_statuses": list(SESSION_STATUSES),
                "entry_kinds": list(ENTRY_KINDS),
                "reference_projects": list(_reference_projects(dependencies)),
            },
            "writes": (
                "one append-only coaching-journal version; no engineering row and no reference "
                "bundle row changed"
            ),
            "reference_immutability": {
                "bundle_digest_before": before,
                "bundle_digest_after": _bundle_digest(bundle),
                "unchanged": True,
            },
            "provenance": {
                "service": "coaching-preflight",
                "preflight_contract": report.contract_version,
                "playbook_version": report.playbook_version,
                "reference_digest": report.reference_digest,
                "readiness_digest": reopened.readiness_digest,
                "actor_id": context.subject_id,
                "asked_from_project": context.project_id,
                "idempotency_key": idempotency_key,
                "recorded_at": reopened.recorded_at.isoformat(),
            },
        }

    return AIActionToolDefinition(
        tool_name="coaching.session_start",
        # Not a read: the answer is durable. ``session_store.append`` writes the session's first
        # journal version, so the contract says create and a human approves the exact payload
        # before the row exists. The pre-flight it runs is read-only; the recording is not.
        action="create",
        resource_domain="coaching",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose starting a guided coaching session on an approved reference project. Runs "
            "the read-only pre-flight for the chosen skill level, freezes the lesson plan that "
            "answer supports, and records the session's first journal version with the readiness "
            "it was approved against. A blocked pre-flight returns its diagnostics and records "
            "nothing; the reference project itself is never modified. Waits for human approval."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "reference_project": {"type": "string", "minLength": 1},
                "skill_level": {"type": "string", "enum": list(SKILL_LEVELS)},
                "lesson_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                "session_id": {"type": "string", "minLength": 1, "maxLength": MAX_SESSION_ID_CHARS},
                "note": {"type": "string", "maxLength": MAX_NOTE_CHARS},
                "persisted": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "exists": {"type": "boolean"},
                        "run": {"type": "object"},
                        "capacity_load": {"type": "object"},
                        # The Gateway refuses an array schema with no element type, and a leveling
                        # log is a list of recorded passes rather than a free-form value.
                        "leveling_log": {"type": "array", "items": {"type": "object"}},
                    },
                },
            },
        },
    )


def build_coaching_progress_record_tool(
    *,
    dependencies: CoachingToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Append one piece of progress to a session the caller can already see."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "session_id", "entry_kind", "lesson_id", "status", "note", "expected_version",
        }:
            raise AIActionRuntimeError("COACHING_PROGRESS_PAYLOAD_INVALID")
        kind = _text(payload.get("entry_kind"), "COACHING_PROGRESS_ENTRY_KIND_INVALID")
        if kind not in PROGRESS_ENTRY_KINDS:
            raise AIActionRuntimeError("COACHING_PROGRESS_ENTRY_KIND_INVALID")
        expected = payload.get("expected_version")
        if expected is not None:
            if isinstance(expected, str):
                expected = int(expected) if expected.strip().lstrip("-").isdigit() else -1
            if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                raise AIActionRuntimeError("COACHING_EXPECTED_VERSION_INVALID")
        return {
            "session_id": _session_id(payload.get("session_id"), required=True),
            "entry_kind": kind,
            "lesson_id": _optional_text(
                payload, "lesson_id", "COACHING_LESSON_ID_INVALID", limit=MAX_SESSION_ID_CHARS
            ),
            "status": (
                _text(payload["status"], "COACHING_SESSION_STATUS_INVALID")
                if payload.get("status") is not None
                else None
            ),
            "note": _optional_text(
                payload, "note", "COACHING_NOTE_INVALID", limit=MAX_NOTE_CHARS
            ),
            "expected_version": expected,
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)
        if payload["status"] is not None and payload["status"] not in SESSION_STATUSES:
            raise AIActionRuntimeError("COACHING_SESSION_STATUS_INVALID")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        session_id = str(payload["session_id"])
        kind = str(payload["entry_kind"])
        try:
            rows = tuple(
                dependencies.session_store.history(
                    tenant_id=context.tenant_id,
                    session_id=session_id,
                    actor_user_id=context.subject_id,
                )
            )
        except CoachingSessionError as exc:
            raise AIActionRuntimeError(str(exc.code)) from exc
        if not rows:
            raise AIActionRuntimeError("COACHING_SESSION_NOT_FOUND")
        current = rows[-1]

        def build(base: CoachingSessionRecord, version: int) -> CoachingSessionRecord:
            completed = base.completed
            status = base.status
            entry: dict[str, object] = {
                "kind": kind,
                "actor_id": context.subject_id,
                "asked_from_project": context.project_id,
            }
            if kind == "lesson_completed":
                lesson_id = payload["lesson_id"]
                if lesson_id is None:
                    raise AIActionRuntimeError("COACHING_LESSON_ID_REQUIRED")
                if lesson_id not in base.plan:
                    raise AIActionRuntimeError("COACHING_LESSON_NOT_IN_PLAN")
                if lesson_id in completed:
                    raise AIActionRuntimeError("COACHING_LESSON_ALREADY_COMPLETED")
                completed = (*completed, str(lesson_id))
                entry["lesson_id"] = lesson_id
                # The journal keeps what the lesson was called when it was completed, not a copy
                # of the curriculum: a later playbook revision must not rewrite history.
                entry["lesson_title"] = _lesson_brief(dependencies, str(lesson_id))["title"]
            elif kind == "status_changed":
                requested = payload["status"]
                if requested is None:
                    raise AIActionRuntimeError("COACHING_SESSION_STATUS_REQUIRED")
                if requested == base.status:
                    raise AIActionRuntimeError("COACHING_SESSION_STATUS_UNCHANGED")
                status = str(requested)
                entry["from_status"] = base.status
                entry["to_status"] = status
            if payload["note"] is not None:
                entry["note"] = payload["note"]
            if kind == "note" and payload["note"] is None:
                raise AIActionRuntimeError("COACHING_NOTE_REQUIRED")
            return _record_of(
                session_id=session_id,
                session_version=version,
                context=context,
                project_code=base.project_code,
                skill_level=base.skill_level,
                status=status,
                # Carried, not re-decided: the session was approved against one readiness
                # answer, and quietly re-measuring it here would move the ground under a plan
                # that was frozen on the old one.
                readiness=base.readiness,
                readiness_digest=base.readiness_digest,
                plan=base.plan,
                completed=completed,
                entry=entry,
                idempotency_key=idempotency_key,
                recorded_at=_now(dependencies),
                playbook=dependencies.playbook,
            )

        prior_index = next(
            (index for index, row in enumerate(rows) if row.idempotency_key == idempotency_key),
            None,
        )
        if prior_index is not None:
            prior = rows[prior_index]
            if prior_index == 0:
                # Version 1 is the start, which only ``coaching.session_start`` produces. A key
                # that already belongs to it cannot also be a progress request's key.
                raise AIActionRuntimeError("COACHING_SESSION_REQUEST_CONFLICT")
            # Rebuild what this request would have written, from the version that preceded it:
            # the digest decides a retry from a different request sharing one key.
            replay = build(rows[prior_index - 1], prior.session_version)
            if replay.request_digest() != prior.request_digest():
                raise AIActionRuntimeError("COACHING_SESSION_REQUEST_CONFLICT")
            return {
                "contract_version": COACHING_CONTRACT_VERSION,
                "kind": "coaching_progress",
                **_progress_view(dependencies, prior),
                "replayed": True,
                "session_id": session_id,
                "version_before": prior.session_version - 1,
                "version_after": prior.session_version,
                "journal_versions": len(rows),
                "writes": "none: this request already produced that journal version",
                "provenance": {
                    "actor_id": context.subject_id,
                    "idempotency_key": idempotency_key,
                    "playbook_version": prior.playbook_version,
                },
            }

        expected_version = (
            int(payload["expected_version"])
            if payload["expected_version"] is not None
            else current.session_version
        )
        record = build(current, current.session_version + 1)
        try:
            stored = dependencies.session_store.append(record, expected_version=expected_version)
        except CoachingSessionError as exc:
            raise AIActionRuntimeError(str(exc.code)) from exc
        reopened = dependencies.session_store.get_current(
            tenant_id=context.tenant_id, session_id=session_id, actor_user_id=context.subject_id
        )
        if reopened is None or reopened.as_dict() != stored.as_dict():
            raise AIActionRuntimeError("COACHING_SESSION_READ_BACK_FAILED")
        if reopened.session_version != record.session_version:
            raise AIActionRuntimeError("COACHING_SESSION_READ_BACK_FAILED")

        return {
            "contract_version": COACHING_CONTRACT_VERSION,
            "kind": "coaching_progress",
            **_progress_view(dependencies, reopened),
            "replayed": False,
            "session_id": session_id,
            "version_before": current.session_version,
            "version_after": reopened.session_version,
            "journal_versions": len(rows) + 1,
            "writes": "one append-only coaching-journal version",
            "provenance": {
                "actor_id": context.subject_id,
                "asked_from_project": context.project_id,
                "idempotency_key": idempotency_key,
                "playbook_version": reopened.playbook_version,
                "recorded_at": reopened.recorded_at.isoformat(),
            },
        }

    return AIActionToolDefinition(
        tool_name="coaching.progress_record",
        # Same reason as the session start: one append-only journal version is written per answer.
        action="create",
        resource_domain="coaching",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose recording coaching progress: a completed lesson from the session's frozen "
            "plan, a status change, or a note. Appends the next journal version for the signed-in "
            "actor, refuses a lesson outside the plan or a writer that read a stale version, and "
            "carries the session's original readiness answer forward instead of re-deciding it. "
            "Engineering data is never modified. Waits for human approval."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["session_id", "entry_kind"],
            "properties": {
                "session_id": {"type": "string", "minLength": 1, "maxLength": MAX_SESSION_ID_CHARS},
                "entry_kind": {"type": "string", "enum": list(PROGRESS_ENTRY_KINDS)},
                "lesson_id": {"type": "string", "minLength": 1, "maxLength": MAX_SESSION_ID_CHARS},
                "status": {"type": "string", "enum": list(SESSION_STATUSES)},
                "note": {"type": "string", "maxLength": MAX_NOTE_CHARS},
                "expected_version": {"type": "integer", "minimum": 0},
            },
        },
    )


def build_coaching_session_read_tool(
    *,
    dependencies: CoachingToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read back the coach's own memory: the session as stored, or the actor's recent sessions."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "session_id", "reference_project", "status", "include_history", "include_lessons",
            "limit",
        }:
            raise AIActionRuntimeError("COACHING_READ_PAYLOAD_INVALID")
        status = payload.get("status")
        if status is not None:
            status = _text(status, "COACHING_SESSION_STATUS_INVALID")
            if status not in SESSION_STATUSES:
                raise AIActionRuntimeError("COACHING_SESSION_STATUS_INVALID")
        limit = payload.get("limit")
        if limit is None:
            limit = 20
        if isinstance(limit, str):
            limit = int(limit) if limit.strip().isdigit() else -1
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= LIST_LIMIT_MAX:
            raise AIActionRuntimeError("COACHING_LIMIT_INVALID")
        return {
            "session_id": _session_id(payload.get("session_id"), required=False),
            "reference_project": _optional_text(
                payload, "reference_project", "COACHING_REFERENCE_PROJECT_INVALID"
            ),
            "status": status,
            "include_history": bool(payload.get("include_history", False)),
            "include_lessons": bool(payload.get("include_lessons", False)),
            "limit": limit,
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        session_id = payload["session_id"]
        try:
            if session_id:
                current = dependencies.session_store.get_current(
                    tenant_id=context.tenant_id,
                    session_id=str(session_id),
                    actor_user_id=context.subject_id,
                )
                if current is None:
                    raise AIActionRuntimeError("COACHING_SESSION_NOT_FOUND")
                rows = (
                    tuple(
                        dependencies.session_store.history(
                            tenant_id=context.tenant_id,
                            session_id=str(session_id),
                            actor_user_id=context.subject_id,
                        )
                    )
                    if payload["include_history"]
                    else ()
                )
                sessions = [current]
            else:
                sessions = list(
                    dependencies.session_store.list_sessions(
                        tenant_id=context.tenant_id,
                        actor_user_id=context.subject_id,
                        project_code=payload["reference_project"],
                        status=payload["status"],
                        limit=int(payload["limit"]),
                    )
                )
                rows = ()
        except CoachingSessionError as exc:
            raise AIActionRuntimeError(str(exc.code)) from exc

        def summarise(record: CoachingSessionRecord) -> dict[str, object]:
            summary: dict[str, object] = {
                "session_id": record.session_id,
                "session_version": record.session_version,
                "reference_project": record.project_code,
                "skill_level": record.skill_level,
                "status": record.status,
                "readiness": record.readiness,
                "readiness_digest": record.readiness_digest,
                "playbook_version": record.playbook_version,
                "recorded_at": record.recorded_at.isoformat(),
                "progress": _progress(record),
                "completed_lessons": list(record.completed),
                "latest_entry_kind": record.entry.get("kind"),
            }
            if payload["include_lessons"]:
                summary["plan"] = [
                    _lesson_brief(dependencies, lesson_id) for lesson_id in record.plan
                ]
            return summary

        listed = [summarise(record) for record in sessions]
        history_rows = [
            {
                "session_version": row.session_version,
                "entry_kind": row.entry.get("kind"),
                "lesson_id": row.entry.get("lesson_id"),
                "status": row.status,
                "recorded_at": row.recorded_at.isoformat(),
                "idempotency_key": row.idempotency_key,
            }
            for row in rows[:MAX_LISTED_HISTORY]
        ]
        return {
            "contract_version": COACHING_CONTRACT_VERSION,
            "kind": "coaching_sessions",
            "session_contract": SESSION_CONTRACT,
            "scope": {
                "tenant_id": context.tenant_id,
                "actor_user_id": context.subject_id,
            },
            "sessions": listed,
            "session_count": len(listed),
            "history": history_rows,
            "history_versions": len(rows),
            "history_truncated": len(rows) > MAX_LISTED_HISTORY,
            "curriculum": {
                "playbook_version": PLAYBOOK_VERSION,
                "lesson_count": len(dependencies.playbook.lessons),
                "skill_levels": list(dependencies.playbook.skill_levels),
            },
            "vocabularies": {
                "session_statuses": list(SESSION_STATUSES),
                "entry_kinds": list(ENTRY_KINDS),
                "reference_projects": list(_reference_projects(dependencies)),
            },
            "writes": "none",
            "provenance": {
                "service": "coaching-session-store",
                "actor_id": context.subject_id,
                "idempotency_key": idempotency_key,
                "as_of": _now(dependencies).isoformat(),
            },
        }

    return AIActionToolDefinition(
        tool_name="coaching.session_read",
        action="read",
        resource_domain="coaching",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the signed-in person's coaching sessions as the journal stores them: one "
            "session's current version with progress against its frozen plan and its version "
            "trail, or the recent sessions for an actor filtered by reference project and status. "
            "Returns the lesson content behind a plan when asked, and writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "session_id": {"type": "string", "minLength": 1, "maxLength": MAX_SESSION_ID_CHARS},
                "reference_project": {"type": "string", "minLength": 1},
                "status": {"type": "string", "enum": list(SESSION_STATUSES)},
                "include_history": {"type": "boolean"},
                "include_lessons": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": LIST_LIMIT_MAX},
            },
        },
    )


def build_coaching_dependencies(
    *,
    session_store: object,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    bundle: Mapping[str, object] | None = None,
    playbook: CoachingPlaybook = DEFAULT_PLAYBOOK,
    clock: Callable[[], datetime] | None = None,
) -> CoachingToolDependencies:
    """Compose the coaching surface over a journal store the caller already owns.

    No statement runs here. On the deployed runtime this builder runs while the WSGI app is being
    built, outside any request, where the request-proxy connection refuses DDL; the register
    arrives from migration step 54 instead, so the tools read and append the same rows a restart
    preserved rather than a table they created for themselves.
    """

    return CoachingToolDependencies(
        session_store=session_store,
        authorization_policy=authorization_policy,
        project_access=project_access,
        bundle=bundle,
        playbook=playbook,
        clock=clock,
    )


def build_coaching_tools(
    *,
    dependencies: CoachingToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the coaching surface over the deployment's own journal store."""

    connection = getattr(transaction_manager, "connection", None)
    store_connection = getattr(dependencies.session_store, "connection", None)
    if connection is None or store_connection is not connection:
        # The read-back proof only means something if the journal the tool cites and the
        # transaction the execution journals through are the same database connection.
        raise AIActionRuntimeError("AI_ACTION_COACHING_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    return tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in (
            build_coaching_session_start_tool,
            build_coaching_progress_record_tool,
            build_coaching_session_read_tool,
        )
    )


__all__ = [
    "COACHING_CONTRACT_VERSION",
    "COACHING_TOOL_NAMES",
    "DEFAULT_REFERENCE_PROJECT",
    "PROGRESS_ENTRY_KINDS",
    "CoachingToolDependencies",
    "build_coaching_dependencies",
    "build_coaching_progress_record_tool",
    "build_coaching_session_read_tool",
    "build_coaching_session_start_tool",
    "build_coaching_tools",
]
