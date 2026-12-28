"""Compliance checking as an assistant capability, over the Project Checker rule set.

The roadmap capability ``check_compliance`` asks for "supported project checks against
explicitly mapped rule sets", and its acceptance boundary is the interesting part: no
generic check may be labelled DCMA 14-point, PMBOK or ISO compliance without a verified
rule-by-rule mapping, evidence and version. So the only rule set this tool can run is the
one the deployment actually has -- :data:`construction_pm.project_checker.CONTRACT_VERSION`,
the 22 named checks in Help's three groups, each carrying the printed clause it implements
and the SQL it ran. A caller that names a standard instead is refused with the list of what
is unmapped and why, rather than being handed a data-integrity report under another name.

Two tools, because a model cannot cite a rule set it has never seen:
``compliance.rule_set`` reads the mapping, ``compliance.run_checks`` executes it. Both are
reads of stored data -- the checker writes nothing to the project, only its own immutable
report row -- so neither waits for an approval, and both answer on ``project.read`` exactly as
the Project Checker window does.

Neither tool computes a finding. :class:`construction_pm.project_checker_api.ProjectCheckerService`
is the same service the HTTP surface mounts, so the assistant, the dialog and the saved
``ProjectCheckReport.html`` cannot disagree about what a violation is.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping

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
from .backend_p0.models import BackendScope
from .project_checker import (
    CHECKS,
    CHECK_GROUPS,
    CONTRACT_VERSION,
    GROUP_LABELS,
    ProjectCheckerRefusal,
)
from .project_checker_api import (
    ProjectCheckerApiError,
    ProjectCheckerService,
    RunRequest,
)
from .project_checker_persistence import (
    PostgresProjectCheckerRunStore,
    ProjectCheckerPersistenceError,
    SQLiteProjectCheckerRunStore,
)
from .project_checker_sql import POSTGRES, dialect_of

#: The one rule set this build can answer rule-by-rule, with its version.
RULE_SETS: dict[str, dict[str, Any]] = {
    CONTRACT_VERSION: {
        "id": CONTRACT_VERSION,
        "label": "CUBI stored-data integrity checks (Project Checker)",
        "version": CONTRACT_VERSION,
        "groups": list(CHECK_GROUPS),
        "group_labels": [GROUP_LABELS[group] for group in CHECK_GROUPS],
        "checks": len(CHECKS),
        "standard": None,
        "standard_mapping": "none",
        "basis": "Help G57535-02 Ch.11, business rule / foreign key / unique key groups",
    }
}

#: Standards a caller may reasonably ask for that this build must not answer with the
#: integrity run. Each reason is what the refusal says back, so the model repeats the gap
#: instead of inventing a score. Adding a mapping here means writing the rule-by-rule
#: evidence, not renaming a check.
UNMAPPED_STANDARDS: dict[str, str] = {
    "dcma-14-point": (
        "The DCMA 14-point discipline checks are not implemented as 14 named rules with "
        "thresholds, evidence and a version in this build."
    ),
    "pmbok": (
        "PMBOK is a body of knowledge, not a checkable rule set; no per-clause mapping "
        "exists here to score a project against."
    ),
    "iso-19650": (
        "ISO 19650 concerns information management and the Common Data Environment, which "
        "this checker does not examine."
    ),
    "iso-21500": (
        "No rule-by-rule mapping from ISO 21500 guidance to executable checks exists in this "
        "build."
    ),
}

COMPLIANCE_TOOL_NAMES = ("compliance.rule_set", "compliance.run_checks")

#: A findings list is for reading on a phone, not for replacing the report: the full
#: excerpt is one HTTP hop away through ``report_html_path``.
_MAX_FINDINGS_PER_CHECK = 5
_MAX_FINDINGS_TOTAL = 40


@dataclass(frozen=True)
class ComplianceToolDependencies:
    """The canonical checker service plus the grant source the deployment authorizes with.

    ``project_access`` is optional because a role-based policy answers accounts that carry
    their permissions directly; where a per-project membership store exists the grant is
    re-read on every invoke, so revocation bites on the next call.
    """

    checker: ProjectCheckerService
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None


def _rule_set_key(value: object) -> str:
    # "DCMA 14 Point", "dcma_14point" and "DCMA-14-point" are one request to a reader, so
    # they must be one request to the refusal too. The same fold lets a caller spell the
    # supported id with a dash where the contract has a dot.
    if not isinstance(value, str):
        return ""
    parts: list[str] = []
    current: list[str] = []
    for char in value.strip().lower():
        if char.isalnum():
            current.append(char)
        elif current:
            parts.append("".join(current))
            current = []
    if current:
        parts.append("".join(current))
    return "-".join(parts)


#: Normalized spelling -> contract id, so the request and the refusal share one vocabulary.
RULE_SET_ALIASES: dict[str, str] = {_rule_set_key(key): key for key in RULE_SETS}


def _requested_rule_set(value: object) -> str:
    key = _rule_set_key(value)
    if not key:
        return CONTRACT_VERSION
    if key in RULE_SET_ALIASES:
        return RULE_SET_ALIASES[key]
    # A named standard gets its own code so a refusal reads as "this standard is not
    # mapped here" rather than as a malformed request the model might retry.
    if key in UNMAPPED_STANDARDS:
        raise AIActionRuntimeError(
            "COMPLIANCE_RULE_SET_" + key.upper().replace("-", "_") + "_UNMAPPED"
        )
    raise AIActionRuntimeError("COMPLIANCE_RULE_SET_UNSUPPORTED")


def _auth_context(
    context: AIActionRuntimeContext, dependencies: ComplianceToolDependencies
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
    context: AIActionRuntimeContext, dependencies: ComplianceToolDependencies
) -> BackendScope:
    """Server-side identity, membership and revision, never taken from the payload."""

    if not context.project_id.strip():
        raise AIActionRuntimeError("COMPLIANCE_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("COMPLIANCE_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("COMPLIANCE_PROJECT_REVISION_INVALID")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("COMPLIANCE_NOT_AUTHORIZED")
    return BackendScope(context.tenant_id, context.project_id, revision)


def _groups(payload: Mapping[str, object]) -> tuple[str, ...]:
    raw = payload.get("groups")
    if raw is None:
        return tuple(CHECK_GROUPS)
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.split(",")]
    if not isinstance(raw, (list, tuple)) or not raw:
        raise AIActionRuntimeError("COMPLIANCE_GROUP_LIST_INVALID")
    groups = tuple(str(item).strip() for item in raw)
    unknown = [group for group in groups if group not in CHECK_GROUPS]
    if unknown:
        raise AIActionRuntimeError("COMPLIANCE_GROUP_UNSUPPORTED")
    return tuple(dict.fromkeys(groups))


def _flag(payload: Mapping[str, object], key: str, default: bool) -> bool:
    value = payload.get(key)
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(value, bool):
        return value
    raise AIActionRuntimeError(f"COMPLIANCE_{key.upper()}_INVALID")


def _findings_excerpt(document: Mapping[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """The first findings per check, capped, with the truncation said out loud."""

    excerpt: list[dict[str, Any]] = []
    truncated = False
    for section in document.get("sections") or ():
        group = section["group"]
        for check in section.get("checks") or ():
            findings = check.get("findings") or ()
            if len(findings) > _MAX_FINDINGS_PER_CHECK:
                truncated = True
            for finding in findings[:_MAX_FINDINGS_PER_CHECK]:
                if len(excerpt) >= _MAX_FINDINGS_TOTAL:
                    truncated = True
                    break
                excerpt.append(
                    {
                        "check_id": check["check_id"],
                        "group": group,
                        "severity": check["severity"],
                        "severity_label": check["severity_label"],
                        "title": check["title"],
                        **finding,
                    }
                )
            if len(excerpt) >= _MAX_FINDINGS_TOTAL:
                break
        if len(excerpt) >= _MAX_FINDINGS_TOTAL:
            break
    return excerpt, truncated


def build_compliance_rule_set_tool(
    *,
    dependencies: ComplianceToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Advertise the mapped rule set, and name the standards that have no mapping."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {"rule_set", "detail"}:
            raise AIActionRuntimeError("COMPLIANCE_RULE_SET_PAYLOAD_INVALID")
        rule_set = _requested_rule_set(payload.get("rule_set"))
        detail = payload.get("detail")
        if detail is None:
            detail = "summary"
        if not isinstance(detail, str) or detail.strip() not in {"summary", "full"}:
            raise AIActionRuntimeError("COMPLIANCE_RULE_SET_DETAIL_INVALID")
        return {"rule_set": rule_set, "detail": detail.strip()}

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
        scope = _checked_scope(context, dependencies)
        catalogue = dependencies.checker.catalogue()
        full = payload["detail"] == "full"
        checks: list[dict[str, Any]] = []
        for check in catalogue["checks"]:
            entry = {
                "check_id": check["check_id"],
                "group": check["group"],
                "group_label": check["group_label"],
                "severity": check["severity"],
                "severity_label": check["severity_label"],
                "title": check["title"],
                "basis": check["basis"],
                "requires": check["requires"],
            }
            if full:
                entry["sql"] = check["sql"]
            checks.append(entry)
        decisions = catalogue["open_decisions"]
        return {
            "contract_version": "ai-compliance-rule-set.v1",
            "kind": "compliance_rule_set",
            "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
            "supported_rule_sets": [RULE_SETS[key] for key in sorted(RULE_SETS)],
            "requested_rule_set": RULE_SETS[str(payload["rule_set"])],
            "groups": catalogue["groups"],
            "severities": catalogue["severities"],
            "priority_threshold": catalogue["priority_threshold"],
            "checks": checks,
            "check_count": len(checks),
            "sql_included": full,
            "open_decision_topics": (
                [dict(entry) for entry in decisions]
                if full
                else [entry["topic"] for entry in decisions]
            ),
            "unmapped_standards": dict(UNMAPPED_STANDARDS),
            "provenance": {
                "service": "project-checker-api",
                "service_contract": CONTRACT_VERSION,
                "actor_id": context.subject_id,
                "rule_set": str(payload["rule_set"]),
            },
        }

    return AIActionToolDefinition(
        tool_name="compliance.rule_set",
        action="read",
        resource_domain="compliance",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the compliance rule sets this deployment can actually run: the stored-data "
            "integrity checks with their group, severity, Help basis and (on request) SQL, "
            "plus the open decisions. DCMA 14-point, PMBOK and ISO are listed as unmapped "
            "with the reason, never scored."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "rule_set": {"type": "string", "minLength": 1},
                "detail": {"type": "string", "enum": ["summary", "full"]},
            },
        },
    )


def build_check_compliance_tool(
    *,
    dependencies: ComplianceToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Run the mapped rule set over the authenticated project and read the run back."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "rule_set", "groups", "priority_only", "errors_only",
        }:
            raise AIActionRuntimeError("COMPLIANCE_RUN_PAYLOAD_INVALID")
        validated: dict[str, object] = {
            "rule_set": _requested_rule_set(payload.get("rule_set")),
            "groups": _groups(payload),
            "priority_only": _flag(payload, "priority_only", False),
            "errors_only": _flag(payload, "errors_only", False),
        }
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        scope = _checked_scope(context, dependencies)
        known = {row["project_id"] for row in dependencies.checker.available_projects(scope)}
        if scope.project_id not in known:
            # The assistant may only audit a project the tenant actually holds; naming one
            # that is not there is a refusal here rather than an empty report below.
            raise AIActionRuntimeError("COMPLIANCE_PROJECT_UNKNOWN")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        scope = _checked_scope(context, dependencies)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("COMPLIANCE_TOOL_SCOPE_MISMATCH")
        checker = dependencies.checker
        request = RunRequest(
            project_ids=(scope.project_id,),
            groups=tuple(payload["groups"]),
            group_by_options=True,
            priority_only=bool(payload["priority_only"]),
            errors_only=bool(payload["errors_only"]),
            overwrite_existing=True,
        )
        # A run over unchanged data meets the register's earlier row of the same digest
        # instead of adding a copy, so a different run id below reads as "the findings are
        # the same as a report you already have" rather than "this is new".
        try:
            document = checker.run(scope, request, actor_user_id=context.subject_id)
        except (
            ProjectCheckerApiError,
            ProjectCheckerRefusal,
            ProjectCheckerPersistenceError,
        ) as exc:
            code = getattr(exc, "code", None) or "COMPLIANCE_RUN_REFUSED"
            raise AIActionRuntimeError(str(code)) from exc
        digest = str(document["digest"])
        run_id = str(document["run_id"])
        # A second run over unchanged data inside the same second meets the register's
        # idempotent insert and keeps its run id, so "you already have this report" has to
        # be read from the *other* rows of this digest. The newest row is this run.
        prior_run = next(
            (
                str(row["run_id"])
                for row in checker.list_runs(scope)["runs"]
                if str(row.get("digest", "")) == digest
                and str(row.get("run_id", "")) != run_id
            ),
            None,
        )
        stored = checker.open_run(scope, run_id)
        if not isinstance(stored, Mapping) or str(stored.get("digest", "")) != digest:
            # The stored report is the deliverable. A run the register cannot hand back
            # under its own digest is a failure to answer, not a result to cite.
            raise AIActionRuntimeError("COMPLIANCE_RUN_READ_BACK_FAILED")
        excerpt, truncated = _findings_excerpt(document)
        rule_set_id = str(payload["rule_set"])
        return {
            "contract_version": "ai-compliance-check.v1",
            "kind": "compliance_checks_run",
            "rule_set": RULE_SETS[rule_set_id],
            "project_id": scope.project_id,
            "generated_at": document["generated_at"],
            "options": document["options"],
            "overview": document["overview"],
            "checks": document["flat"],
            "skipped": document["skipped"],
            "totals": document["totals"],
            "findings_excerpt": excerpt,
            "findings_excerpt_truncated": truncated,
            "digest": digest,
            "run_id": run_id,
            "report_html_path": document["report_html_path"],
            "summary": document["summary"],
            "prior_run_with_same_findings": prior_run,
            "read_back": {
                "run_id": str(stored["run_id"]),
                "digest": str(stored["digest"]),
                "verified": True,
                "summary": stored.get("summary"),
            },
            "standards_note": (
                "These are stored-data integrity checks (business rules, foreign keys, "
                "unique keys). They are not a conformity score: DCMA 14-point, PMBOK and "
                "ISO have no rule-by-rule mapping, evidence or version in this build."
            ),
            "unmapped_standards": dict(UNMAPPED_STANDARDS),
            "provenance": {
                "service": "project-checker-api",
                "service_contract": CONTRACT_VERSION,
                "actor_id": context.subject_id,
                "rule_set": rule_set_id,
                "idempotency_key": idempotency_key,
                "activities_scanned": document["totals"]["activities_scanned"],
            },
        }

    return AIActionToolDefinition(
        tool_name="compliance.run_checks",
        # The run is recorded: ``ProjectCheckerApi.run`` inserts the document into the run register
        # (``project_checker_api.py``: ``summary = self.store.insert(...)``) and the answer carries
        # that stored ``run_id``. A capability that leaves a row behind is not a read, so it is
        # proposed and needs a human approval, and a repeat of the same payload appends a second run.
        action="create",
        resource_domain="compliance",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose running the mapped Project Checker rule set over the authenticated project: "
            "business-rule, foreign-key and unique-key checks, optionally only the priority "
            "severities or only checks with violations. Returns the group-by-severity "
            "overview, per-check counts, a bounded findings excerpt, the report path and a "
            "stored run id; the run itself is written to the checker register. It reports data "
            "integrity, never DCMA, PMBOK or ISO conformity. Waits for human approval."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "rule_set": {"type": "string", "minLength": 1},
                "groups": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "enum": list(CHECK_GROUPS)},
                },
                "priority_only": {"type": "boolean"},
                "errors_only": {"type": "boolean"},
            },
        },
    )


def build_compliance_dependencies(
    *,
    connection: Any,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ComplianceToolDependencies:
    """Compose the checker service the tools read, over the deployment's own connection.

    The register is chosen by the engine that connection speaks. On SQLite the table is created here
    because on the assistant path the tool can be the first thing in a process to touch it;
    ``initialize`` is idempotent, so a deployment that also mounted the dialog's routes simply finds
    the table already there. On PostgreSQL nothing may run at all: the constructor's ``PRAGMA`` and
    the DDL would each raise ``REQUEST_CONNECTION_MISSING`` against the request-scoped proxy while the
    WSGI app is still being built -- the CB-15 failure shape -- so ``PostgresProjectCheckerRunStore``
    only holds the connection and its schema arrives from migration step 63.
    """

    if dialect_of(connection) == POSTGRES:
        store: Any = PostgresProjectCheckerRunStore(connection)
    else:
        sqlite_store = SQLiteProjectCheckerRunStore(connection)
        sqlite_store.initialize()
        store = sqlite_store
    return ComplianceToolDependencies(
        checker=ProjectCheckerService(
            connection=connection,
            store=store,
            **({"clock": clock} if clock is not None else {}),
        ),
        authorization_policy=authorization_policy,
        project_access=project_access,
    )


def build_compliance_tools(
    *,
    dependencies: ComplianceToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the compliance surface over the deployment's own checker service."""

    connection = getattr(transaction_manager, "connection", None)
    checker_connection = getattr(dependencies.checker, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or checker_connection is not connection
        or idempotency_connection is not connection
    ):
        # The run and its register row commit with the execution transaction, so a second
        # connection would leave a report the assistant cites but nothing stored beside it.
        raise AIActionRuntimeError(
            "AI_ACTION_COMPLIANCE_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )
    return (
        build_compliance_rule_set_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_check_compliance_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "COMPLIANCE_TOOL_NAMES",
    "ComplianceToolDependencies",
    "RULE_SETS",
    "UNMAPPED_STANDARDS",
    "build_check_compliance_tool",
    "build_compliance_dependencies",
    "build_compliance_rule_set_tool",
    "build_compliance_tools",
]
