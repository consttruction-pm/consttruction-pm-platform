"""The deployed AI-action permission adapter decides by the product's authority.

Line 4 measured F-11 on the canonical Postgres runtime: ``POST
/api/projects/<pid>/ai/actions/proposals`` answered ``403 AI_TOOL_NOT_PERMITTED``
for a session that had just created an activity over REST with ``project_level:
write`` and ``is_project_owner: true``. The adapter behind that answer,
``deployment.production_runtime.PostgresAIPermissionAdapter``, demanded the
legacy role tokens ``planner``/``project_admin`` on the identity row, while the
product's decision model (``application/authorization.py``) says a Pro User's
project permissions come from the membership row, not from role tokens. A
self-registered owner carries ``pro_user``/``viewer`` tokens and an explicit
owner grant, so every proposal it made was refused no matter what the membership
said.

These legs pin the corrected contract: the standing question is asked of
``RoleBasedAuthorizationPolicy`` over the same ``ProjectAccessService.grant_for``
row every REST surface reads (``ASSISTANT_ACTION`` is the assistant's own
permission), the tool allow-list and every earlier refusal stay exactly as they
were, and the F-11 leg fails on the token-based adapter.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.application.authorization import (
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import ProjectSummary
from construction_pm.deployment.production_runtime import PostgresAIPermissionAdapter
from construction_pm.identity_session import IdentityUser
from construction_pm.project_collaboration import ProjectAccessGrant


NOW = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)
REVISION = 2


class _Identity:
    def __init__(self, user: IdentityUser | None) -> None:
        self.user = user

    def find_user_by_id(self, user_id: str) -> IdentityUser | None:
        return self.user if self.user is not None and self.user.user_id == user_id else None


class _Projects:
    """Membership-scoped project read, as the deployment repository answers.

    ``get_for_user`` hides a project the account has no membership row for; the
    platform-owner lookup is the documented exception.
    """

    def __init__(self, project: ProjectSummary | None, *, member: bool = True) -> None:
        self.project = project
        self.member = member

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str) -> ProjectSummary | None:
        return self.project if self.member else None

    def get_for_platform_owner(self, tenant_id: str, project_id: str) -> ProjectSummary | None:
        return self.project


class _Access:
    def __init__(self, grant: ProjectAccessGrant | None) -> None:
        self.grant = grant

    def grant_for(self, tenant_id: str, project_id: str, user_id: str) -> ProjectAccessGrant | None:
        return self.grant


class _Audit:
    """Records nothing and fails nothing; the runtime's audit sink contract."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def record_event(self, proposal, event_type, **kwargs) -> None:
        self.events.append((event_type, proposal.tool_name))

    def record(self, proposal, decision) -> None:
        self.events.append((decision.decision, proposal.tool_name))

    def record_scope_event(self, **kwargs) -> None:
        self.events.append((str(kwargs.get("event_type")), ""))


def _user(
    *,
    roles: frozenset[str] = frozenset({"pro_user", "viewer"}),
    account_type: str = "pro_user",
    active: bool = True,
    locked_at=None,
    expires_at=None,
    tenant_id: str = "t1",
) -> IdentityUser:
    return IdentityUser(
        user_id="u1",
        tenant_id=tenant_id,
        email="u1@example.test",
        display_name="Pro Owner",
        roles=roles,
        password_hash="x",
        active=active,
        locked_at=locked_at,
        expires_at=expires_at,
        account_type=account_type,
    )


def _proposal(**overrides) -> AIActionProposal:
    values = dict(
        tenant_id="t1",
        project_id="p1",
        proposal_id="prop-1",
        tool_name="activity.create",
        action="create",
        requires_human_approval=True,
        requested_by="u1",
        project_revision_id=str(REVISION),
        resource_domain="activities",
    )
    values.update(overrides)
    return AIActionProposal(**values)


_ABSENT = object()


def _adapter(
    user: IdentityUser | None,
    *,
    grant: ProjectAccessGrant | None,
    member: bool = True,
    project: object = _ABSENT,
) -> PostgresAIPermissionAdapter:
    """Build the adapter over fakes; ``project=None`` really means "no project"."""

    resolved = (
        ProjectSummary("p1", "t1", "Project One", REVISION) if project is _ABSENT else project
    )
    return PostgresAIPermissionAdapter(
        _Identity(user),
        _Projects(resolved, member=member),
        policy=default_project_policy(),
        access=_Access(grant),
    )


def _owner_grant() -> ProjectAccessGrant:
    return ProjectAccessGrant(
        tenant_id="t1", project_id="p1", user_id="u1", level=ACCESS_LEVEL_WRITE, is_owner=True
    )


def _context() -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        subject_id="u1",
        tenant_id="t1",
        project_id="p1",
        project_revision_id=str(REVISION),
        roles=frozenset({"pro_user", "viewer"}),
        session_id="session-1",
    )


def test_the_owner_that_writes_over_rest_may_propose_the_same_write():
    """The F-11 witness: an owner with no legacy role token is refused no more.

    ``is_project_owner`` grants every project-scoped permission of that project
    (``_OWNER_PERMISSIONS``), so the same session that created an activity over
    REST may now propose ``activity.create`` -- which still requires human
    approval before anything executes.
    """

    adapter = _adapter(_user(), grant=_owner_grant())
    assert adapter.allowed(_proposal(), subject_id="u1") is True


def test_a_write_level_member_may_ask_but_a_reader_may_not():
    write_member = ProjectAccessGrant(
        tenant_id="t1", project_id="p1", user_id="u1", level=ACCESS_LEVEL_WRITE
    )
    assert _adapter(_user(), grant=write_member).allowed(_proposal(), subject_id="u1") is True

    reader = ProjectAccessGrant(
        tenant_id="t1", project_id="p1", user_id="u1", level=ACCESS_LEVEL_READ
    )
    assert _adapter(_user(), grant=reader).allowed(_proposal(), subject_id="u1") is False


def test_no_membership_row_stays_default_deny():
    assert _adapter(_user(), grant=None).allowed(_proposal(), subject_id="u1") is False
    assert _adapter(None, grant=_owner_grant()).allowed(_proposal(), subject_id="u1") is False


def test_the_revision_membership_and_tenant_checks_stay_as_they_were():
    adapter = _adapter(_user(), grant=_owner_grant())
    assert adapter.allowed(_proposal(project_revision_id=str(REVISION + 1)), subject_id="u1") is False

    other_tenant = _adapter(_user(tenant_id="t2"), grant=_owner_grant())
    assert other_tenant.allowed(_proposal(), subject_id="u1") is False

    no_project = _adapter(_user(), grant=_owner_grant(), project=None)
    assert no_project.allowed(_proposal(), subject_id="u1") is False


def test_identity_sanity_still_refuses_inactive_locked_and_expired_subjects():
    grant = _owner_grant()
    for broken in (
        _user(active=False),
        _user(locked_at=NOW - timedelta(days=1)),
        _user(expires_at=NOW - timedelta(days=1)),
    ):
        assert _adapter(broken, grant=grant).allowed(_proposal(), subject_id="u1") is False
    assert _adapter(_user(), grant=grant).allowed(_proposal(), subject_id=None) is False
    assert _adapter(_user(), grant=grant).allowed(_proposal(), subject_id="  ") is False


def test_the_tool_allow_list_and_approval_gate_are_unchanged():
    adapter = _adapter(_user(), grant=_owner_grant())
    assert adapter.allowed(_proposal(tool_name="wbs.create"), subject_id="u1") is False
    assert adapter.allowed(_proposal(action="update"), subject_id="u1") is False
    assert adapter.allowed(_proposal(requires_human_approval=False), subject_id="u1") is False
    assert adapter.allowed(_proposal(resource_domain="cost"), subject_id="u1") is False


def test_an_unclassified_project_keeps_the_role_token_authority_it_already_had():
    legacy = ProjectAccessGrant(
        tenant_id="t1", project_id="p1", user_id="u1", level="", legacy_unclassified=True
    )
    planner = _user(roles=frozenset({"planner"}), account_type="")
    assert _adapter(planner, grant=legacy).allowed(_proposal(), subject_id="u1") is True
    viewer = _user(roles=frozenset({"viewer"}), account_type="")
    assert _adapter(viewer, grant=legacy).allowed(_proposal(), subject_id="u1") is False


def test_the_platform_owner_holds_the_project_scoped_permissions_of_its_tenant():
    owner = _user(roles=frozenset({"global_admin"}), account_type="global_admin")
    adapter = _adapter(owner, grant=None, member=False)
    assert adapter.allowed(_proposal(), subject_id="u1") is True


def test_a_missing_policy_or_grant_resolver_refuses_instead_of_inventing_authority():
    bare = PostgresAIPermissionAdapter(
        _Identity(_user()), _Projects(ProjectSummary("p1", "t1", "P", REVISION))
    )
    assert bare.allowed(_proposal(), subject_id="u1") is False


# ------------------------------------------- the measured call, through the runtime


def _runtime(adapter: PostgresAIPermissionAdapter) -> AIActionRuntime:
    def validate_payload(payload):
        return dict(payload)

    def execute(payload, proposal, idempotency_key, context):
        return {"ok": True}

    return AIActionRuntime(
        store=SQLiteAIActionRuntimeStore(sqlite3.connect(":memory:")),
        permission_adapter=adapter,
        audit_sink=_Audit(),
        tools=[
            AIActionToolDefinition(
                tool_name="activity.create",
                action="create",
                resource_domain="activities",
                requires_human_approval=True,
                validate_payload=validate_payload,
                execute=execute,
            )
        ],
        clock=lambda: NOW,
    )


def test_the_owner_session_that_writes_over_rest_can_create_the_proposal():
    """The exact F-11 call: ``propose`` stores the proposal instead of refusing it."""

    runtime = _runtime(_adapter(_user(), grant=_owner_grant()))
    record = runtime.propose(
        _context(), tool_name="activity.create", payload={"name": "Foundation"}
    )
    assert record.status == "proposed"
    assert record.proposal.tool_name == "activity.create"


def test_a_reader_session_is_still_refused_at_propose():
    reader = ProjectAccessGrant(
        tenant_id="t1", project_id="p1", user_id="u1", level=ACCESS_LEVEL_READ
    )
    runtime = _runtime(_adapter(_user(), grant=reader))
    with pytest.raises(AIActionRuntimeError, match="AI_TOOL_NOT_PERMITTED"):
        runtime.propose(_context(), tool_name="activity.create", payload={"name": "Foundation"})
