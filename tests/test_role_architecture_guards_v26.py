"""Architecture guards for CUBI-ARCH-ROLE-001 and decision D-59.

The rule these tests protect is short:

* ``global_admin`` is the owner's exclusive role and a deliberate, **owner-approved
  exception**: it is precedent over every other role and over every profile, it is
  decided outside the profile system, and nothing may hand it out (D-59, D-61). No
  Enterprise surface may deny it.
* Every other account is decided by the Engineering role model and by the
  Help-native profile + Module Access model. Enterprise is a reporting/view layer
  and must not grow its own role or grant authority.

The guards are behavioural *and* source-level. The parallel Enterprise role model
this branch removes was not introduced in one commit; it grew one "harmless"
``"enterprise_admin" in session.roles`` check at a time, so a prose rule alone has
already proven insufficient here.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from construction_pm.application.authorization import (
    ENGINEERING_ADMIN_ROLES,
    ENGINEERING_READ_ROLES,
    ENGINEERING_WRITE_ROLES,
    LEGACY_ENTERPRISE_ROLE_TOKENS,
    PLATFORM_OWNER_ROLE,
    is_platform_owner,
    unified_roles,
)
from construction_pm.enterprise_dashboard import ENTERPRISE_ROLES as DASHBOARD_SHARE_VOCABULARY
from construction_pm.enterprise_dashboard_application import (
    EnterpriseDashboardApplicationService,
    EnterpriseDashboardAuthorizationError,
)
from construction_pm.enterprise_task_application import (
    _ENTERPRISE_READ_ROLES as TASK_READ_ROLES,
    _ENTERPRISE_WRITE_ROLES as TASK_WRITE_ROLES,
)
from construction_pm.enterprise_workbench_http import (
    _ADMIN_KINDS,
    _KINDS,
    ENTERPRISE_ADMIN_ROLES as WORKBENCH_ADMIN_ROLES,
    ENTERPRISE_READ_ROLES as WORKBENCH_READ_ROLES,
    ENTERPRISE_WRITE_ROLES as WORKBENCH_WRITE_ROLES,
    EnterpriseApiError,
    EnterpriseWorkbenchHttpMiddleware,
)
from construction_pm.deployment.production_web import ENTERPRISE_ACCESS_ROLES as PRODUCTION_DOC_ROLES
from construction_pm.enterprise_organization_access_repository import (
    PostgresEnterpriseOrganizationAccessRepository,
)
from construction_pm.global_administration import (
    GLOBAL_ADMIN_ROLE,
    ROLE_CATALOG,
    GlobalAdministrationError,
    role_catalog_payload,
    tokens_for,
)
from construction_pm.security_privileges import GLOBAL_PRIVILEGES, PROJECT_PRIVILEGES

TENANT = "tenant-a"
PROJECT = "prj-1"

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "construction_pm"
WEB_ROOT = Path(__file__).resolve().parents[1] / "apps" / "web" / "src"
REPO_ROOT = Path(__file__).resolve().parents[1]

# The only places the legacy enterprise_* vocabulary may still appear. Each entry
# is a synonym table or a display catalogue, never an authorization decision.
LEGACY_TOKEN_ALLOWLIST = {
    "application/authorization.py": "the single legacy-to-Engineering synonym table",
    "enterprise_dashboard.py": "share-target vocabulary that still accepts stored rows",
    "deployment/production_web.py": "document gate synonyms for sessions that predate unification",
    "global_administration.py": "role catalogue labels that map onto Engineering tokens",
    "preview/storage.py": "demo persona that carries both the legacy and Engineering token",
}
LEGACY_TOKEN_FRONTEND_ALLOWLIST = {
    "enterprise/session.ts": "tier resolution keeps reading legacy tokens as synonyms",
    "global-admin.ts": "translated labels for the assignable role catalogue",
}

LEGACY_TOKEN_PATTERN = re.compile(r'"(enterprise_admin|enterprise_user|enterprise_viewer)"')


def _session(*roles: str, user_id: str = "u-1", tenant_id: str = "tenant-a") -> SimpleNamespace:
    return SimpleNamespace(user_id=user_id, tenant_id=tenant_id, roles=frozenset(roles))


def _occurrences(root: Path, allowlist: dict[str, str]) -> list[str]:
    offenders: list[str] = []
    extension = "*.ts" if root is WEB_ROOT else "*.py"
    for path in sorted(root.rglob(extension)):
        rel = path.relative_to(root).as_posix()
        if rel in allowlist or path.name.endswith(".test.ts"):
            continue
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            stripped = line.strip()
            if stripped.startswith(("//", "#", "*")):
                continue  # prose about the legacy vocabulary is allowed
            if LEGACY_TOKEN_PATTERN.search(line):
                offenders.append(f"{rel}:{number}: {stripped}")
    return offenders


# --------------------------------------------------------------------------
# Principle 1: global_admin is the owner's exception and is never weakened.
# --------------------------------------------------------------------------


def test_every_enterprise_gate_admits_the_platform_owner() -> None:
    owner = {PLATFORM_OWNER_ROLE}

    # Workbench read/write/admin gates.
    EnterpriseWorkbenchHttpMiddleware._require_read(frozenset(owner))
    EnterpriseWorkbenchHttpMiddleware._require_write(frozenset(owner), "settings")
    assert PLATFORM_OWNER_ROLE in WORKBENCH_READ_ROLES
    assert PLATFORM_OWNER_ROLE in WORKBENCH_WRITE_ROLES
    assert PLATFORM_OWNER_ROLE in WORKBENCH_ADMIN_ROLES

    # Dashboard view, manage and administration gates.
    assert EnterpriseDashboardApplicationService._is_admin(_session(PLATFORM_OWNER_ROLE)) is True
    EnterpriseDashboardApplicationService._require_enterprise(
        _session(PLATFORM_OWNER_ROLE), write=True
    )

    # Task entitlement sets.
    assert PLATFORM_OWNER_ROLE in TASK_READ_ROLES
    assert PLATFORM_OWNER_ROLE in TASK_WRITE_ROLES

    # Document gates for /cubi and /enterprise.
    assert PLATFORM_OWNER_ROLE in PRODUCTION_DOC_ROLES
    assert ENGINEERING_READ_ROLES <= PRODUCTION_DOC_ROLES

    assert is_platform_owner(frozenset(owner)) is True


def test_owner_authority_survives_the_unified_model() -> None:
    # The unification must not turn the owner into "just another role": an owner
    # session that carries no project role, no membership and no grant still reads
    # and writes every Enterprise register, and still administers admin kinds.
    owner = frozenset({PLATFORM_OWNER_ROLE})
    EnterpriseWorkbenchHttpMiddleware._require_read(owner)
    EnterpriseWorkbenchHttpMiddleware._require_write(owner, "organizations")
    with pytest.raises(EnterpriseApiError) as normal_role:
        EnterpriseWorkbenchHttpMiddleware._require_write(frozenset({"viewer"}), "organizations")
    assert normal_role.value.status == 403
    assert normal_role.value.code == "ENTERPRISE_ADMIN_REQUIRED"


def test_global_admin_is_never_assignable_or_demotable() -> None:
    owner_rows = [row for row in ROLE_CATALOG if row.key == GLOBAL_ADMIN_ROLE]
    assert len(owner_rows) == 1
    assert owner_rows[0].assignable is False
    assert [row for row in role_catalog_payload() if row["key"] == GLOBAL_ADMIN_ROLE][0][
        "assignable"
    ] is False
    with pytest.raises(GlobalAdministrationError, match="GLOBAL_ADMIN_NOT_ASSIGNABLE"):
        tokens_for(["global_admin"])


# --------------------------------------------------------------------------
# Principle 2: one role model, and Enterprise decides nothing on its own.
# --------------------------------------------------------------------------


def test_enterprise_gates_are_the_engineering_sets_plus_the_owner() -> None:
    # No Enterprise module may add an authority the Engineering model lacks; the
    # only permitted addition is the platform-owner exception.
    assert WORKBENCH_READ_ROLES == ENGINEERING_READ_ROLES | {PLATFORM_OWNER_ROLE}
    assert WORKBENCH_WRITE_ROLES == ENGINEERING_WRITE_ROLES | {PLATFORM_OWNER_ROLE}
    assert WORKBENCH_ADMIN_ROLES == ENGINEERING_ADMIN_ROLES | {PLATFORM_OWNER_ROLE}
    assert TASK_READ_ROLES == ENGINEERING_READ_ROLES | {PLATFORM_OWNER_ROLE}
    assert TASK_WRITE_ROLES == ENGINEERING_WRITE_ROLES | {PLATFORM_OWNER_ROLE}


def test_legacy_tokens_are_synonyms_and_not_a_second_authority() -> None:
    assert set(LEGACY_ENTERPRISE_ROLE_TOKENS) == {
        "enterprise_admin",
        "enterprise_user",
        "enterprise_viewer",
    }
    for legacy, engineering in LEGACY_ENTERPRISE_ROLE_TOKENS.items():
        resolved = frozenset(unified_roles({legacy}))
        assert engineering in resolved, legacy
        assert resolved & ENGINEERING_READ_ROLES, legacy
        EnterpriseWorkbenchHttpMiddleware._require_read(resolved)

    # A legacy viewer token writes nothing, and a legacy admin token is exactly a
    # project_admin act — never an Enterprise-only privilege.
    viewer = frozenset(unified_roles({"enterprise_viewer"}))
    with pytest.raises(EnterpriseApiError) as denied:
        EnterpriseWorkbenchHttpMiddleware._require_write(viewer, "risks")
    assert denied.value.code == "ENTERPRISE_WRITE_DENIED"

    admin = frozenset(unified_roles({"enterprise_admin"}))
    EnterpriseWorkbenchHttpMiddleware._require_write(admin, "settings")
    assert EnterpriseDashboardApplicationService._is_admin(_session("enterprise_admin")) is True
    assert EnterpriseDashboardApplicationService._is_admin(_session("enterprise_viewer")) is False


def test_a_normal_engineering_role_needs_no_enterprise_grant() -> None:
    for role in ENGINEERING_READ_ROLES:
        EnterpriseWorkbenchHttpMiddleware._require_read(frozenset({role}))
        EnterpriseDashboardApplicationService._require_enterprise(_session(role), write=False)
    for role in ENGINEERING_WRITE_ROLES:
        EnterpriseWorkbenchHttpMiddleware._require_write(frozenset({role}), "risks")
    for role in ENGINEERING_ADMIN_ROLES:
        EnterpriseWorkbenchHttpMiddleware._require_write(frozenset({role}), "organizations")


def test_enterprise_registers_define_no_roles_or_grants() -> None:
    # The parallel authority was a data register: /api/enterprise/roles and
    # /api/enterprise/grants. Removing the routes, not just the buttons, is what
    # makes the rule hold for a client that ignores this UI.
    assert "roles" not in _KINDS
    assert "grants" not in _KINDS
    assert not {"roles", "grants"} & _ADMIN_KINDS


def test_dashboard_share_vocabulary_follows_the_engineering_model() -> None:
    # A dashboard is shared to Engineering roles. The owner needs no share at all,
    # so it is deliberately absent, and no Enterprise-only role may be shareable.
    assert ENGINEERING_READ_ROLES <= set(DASHBOARD_SHARE_VOCABULARY)
    assert set(DASHBOARD_SHARE_VOCABULARY) <= (
        ENGINEERING_READ_ROLES | set(LEGACY_ENTERPRISE_ROLE_TOKENS)
    )


def test_no_module_decides_on_a_legacy_enterprise_token() -> None:
    offenders = _occurrences(SRC_ROOT, LEGACY_TOKEN_ALLOWLIST) + _occurrences(
        WEB_ROOT, LEGACY_TOKEN_FRONTEND_ALLOWLIST
    )
    assert offenders == [], "legacy Enterprise role tokens outside the synonym tables:\n" + "\n".join(
        offenders
    )


def test_preview_never_denies_the_owner_on_behalf_of_administration() -> None:
    # The preview and hosted demo mount no administration service. They must
    # report the missing capability, because 403 GLOBAL_ADMIN_REQUIRED would
    # state that a platform owner lacks the owner role in that runtime.
    for rel in ("preview/server.py", "deployment/vercel_preview.py"):
        lines = (SRC_ROOT / rel).read_text(encoding="utf-8").splitlines()
        code_lines = [
            line
            for line in lines
            if not line.strip().startswith("#") and "GLOBAL_ADMIN_REQUIRED" in line
        ]
        assert not code_lines, f"{rel} still emits an owner denial: {code_lines}"
        assert "GLOBAL_ADMINISTRATION_NOT_MOUNTED" in "\n".join(lines), rel


def test_enterprise_access_page_is_read_only() -> None:
    # CUBI-ARCH-ROLE-001 keeps Enterprise a reporting surface: the access screen
    # may read registers, but it may not write or delete a role, grant or record.
    pages = WEB_ROOT / "enterprise" / "pages"
    access = (pages / "access.ts").read_text(encoding="utf-8")
    assert "api.enterpriseCreate" not in access
    assert "api.enterpriseUpdate" not in access
    assert "api.enterpriseDelete" not in access
    assert 'method: "POST"' not in access
    assert 'method: "DELETE"' not in access
    assert "/api/enterprise/roles" in access  # asserted as a 404, not as a register


# --------------------------------------------------------------------------
# Principle 3: the removed parallel authority must not exist as stored schema.
# --------------------------------------------------------------------------

_CREATE_OBJECT = re.compile(
    r"CREATE\s+(?:TABLE|INDEX|TRIGGER|VIEW)(?:\s+IF\s+NOT\s+EXISTS)?\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
_REGISTER_NAME = re.compile(r"(^|_)(roles?|grants?)(_|$)")


def _created_objects(sql: str) -> set[str]:
    return {match.group(1) for match in _CREATE_OBJECT.finditer(sql)}


def test_no_migration_or_schema_ever_created_a_role_or_grant_register() -> None:
    """G7: "Enterprise has no role/grant register" is a schema fact, not a page.

    The authority this architecture retires was a *data* register, so the durable
    proof cannot be a screenshot: no DDL in the repository may create it. Three
    layers are checked. The production organization-access repository is driven
    through its own ``initialize()`` with a recording connection; every
    ``CREATE TABLE``/``INDEX``/``TRIGGER``/``VIEW`` in the Enterprise modules, the
    migration runner and ``infra/*.sql`` is collected; and the one ``role`` column
    that does exist is shown to be an organization label whose CHECK vocabulary
    holds neither a legacy Enterprise token nor the owner role, so it can never be
    mistaken for - or upgraded into - a second authority.
    """

    recorded: list[str] = []

    class RecordingConnection:
        def execute(self, statement, *args, **kwargs):  # noqa: ANN001, D401
            recorded.append(str(statement))
            return SimpleNamespace(
                fetchall=lambda: [], fetchone=lambda: None, rowcount=0
            )

    PostgresEnterpriseOrganizationAccessRepository(RecordingConnection()).initialize()
    ddl = "\n".join(recorded)
    created = _created_objects(ddl)
    assert created == {
        "enterprise_teams",
        "enterprise_team_memberships",
        "enterprise_team_memberships_user_active",
        "enterprise_access_audit",
        "enterprise_access_audit_immutable",
    }, sorted(created)
    assert [name for name in sorted(created) if _REGISTER_NAME.search(name)] == []

    # The whole shipped schema agrees: among the objects an Enterprise surface
    # owns, not one is a role or grant register.
    scanned = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(SRC_ROOT.glob("enterprise_*.py"))
        + [SRC_ROOT / "deployment" / "migrations.py"]
        + sorted((REPO_ROOT / "infra").glob("*.sql"))
    )
    objects = _created_objects(scanned)
    assert objects, "the DDL scan found nothing to check"
    enterprise_objects = {name for name in objects if name.startswith("enterprise_")}
    assert enterprise_objects, "no enterprise-owned schema was found"
    assert (
        [name for name in sorted(enterprise_objects) if _REGISTER_NAME.search(name)] == []
    ), sorted(enterprise_objects)
    assert "enterprise_roles" not in objects
    assert "enterprise_grants" not in objects

    # The surviving ``role`` column is a team label. It is not the Engineering
    # authority vocabulary, carries no Enterprise synonym token, and cannot hold the
    # owner role, so no row can turn it into an assignable register (D-44, D-59).
    check = re.search(r"role TEXT NOT NULL CHECK \(role IN \(([^)]*)\)\)", ddl)
    assert check, ddl
    labels = [item.strip().strip("'") for item in check.group(1).split(",")]
    assert labels == [
        "owner",
        "admin",
        "project_manager",
        "approver",
        "field_worker",
        "member",
        "viewer",
    ], labels
    assert PLATFORM_OWNER_ROLE not in labels
    assert not set(labels) & set(LEGACY_ENTERPRISE_ROLE_TOKENS)

# --------------------------------------------------------------------------
# Principle 1b - the owner's precedence, as the owner ruled it on 2026-12-08
# (D-61). ``global_admin`` is an *approved exception*: it precedes every role and
# every profile, it lives outside the profile system, and it is never
# delegable. The Help-native model (account + Module Access + global profile +
# OBS-keyed project profile) governs ordinary accounts; it is not the authority
# the owner's own account is measured against, so this is not a gap to close.
# --------------------------------------------------------------------------

# The functions that decide authority, and the first stored read each of them
# would perform if the owner were not answered first.
OWNER_PRECEDENCE_POINTS = {
    "privilege_gates.py": ("evaluate_module_gate", "service.stored_module_access("),
    "security_profiles.py": ("effective_privileges", "profile_ids = list("),
}


def _function_body(source: str, name: str) -> str:
    """One function, from its ``def`` line to the next line at the same indent.

    The signature is collected across its continuation lines, so a closing
    ``) -> Return:` at column zero does not end the body before it starts.
    """

    lines = source.splitlines()
    start = next(
        index
        for index, line in enumerate(lines)
        if re.match(rf"^\s*def {re.escape(name)}\(", line)
    )
    indent = len(lines[start]) - len(lines[start].lstrip())
    body: list[str] = []
    depth = 0
    for line in lines[start:]:
        body.append(line)
        depth += sum(line.count(opened) for opened in "([{")
        depth -= sum(line.count(closed) for closed in ")]}")
        if depth <= 0 and line.rstrip().endswith(":"):
            break
    for line in lines[start + len(body) :]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        body.append(line)
    return "\n".join(body)


def test_the_owner_is_answered_before_any_stored_row() -> None:
    """Property 1 - precedence. The owner branch runs before the matrix is read."""

    for file_name, (function, first_stored_read) in OWNER_PRECEDENCE_POINTS.items():
        source = (SRC_ROOT / file_name).read_text(encoding="utf-8")
        body = _function_body(source, function)
        assert "is_platform_owner" in body, f"{file_name}::{function} lost its owner branch"
        assert first_stored_read in body, f"{function} no longer reads {first_stored_read}"
        assert body.index("is_platform_owner") < body.index(first_stored_read), (
            f"{file_name}::{function} consults a stored row before the owner"
        )
    # The reason string is part of the contract: the Users window and the denial
    # detail both surface it, so a rename is a behaviour change, not a refactor.
    assert '"platform-owner"' in (SRC_ROOT / "privilege_gates.py").read_text(encoding="utf-8")
    assert '"platform-owner"' in (SRC_ROOT / "security_profiles.py").read_text(encoding="utf-8")


def test_nothing_the_profile_surface_stores_can_subtract_the_owner(
    tmp_path: Path,
) -> None:
    """Properties 1-3 together, on a real profile store.

    A hostile world is built first - the narrowest profile that grants anything,
    and a cleared Module Access row - and then applied to two accounts that differ
    only in the owner token. The ordinary account is locked out; the owner keeps
    everything, and is not even writable from this surface.
    """

    import sqlite3

    from construction_pm.privilege_gates import evaluate_module_gate
    from construction_pm.security_privileges import (
        GLOBAL_SCOPE,
        MODULE_KEYS,
        PROJECT_SCOPE,
        catalogue,
    )
    from construction_pm.security_profiles import (
        GLOBAL_ADMIN_PROTECTED,
        Actor,
        SecurityProfileError,
        SecurityProfileService,
        SecurityProfileStore,
        TargetUser,
    )

    connection = sqlite3.connect(tmp_path / "owner-precedence.sqlite3")
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.initialize(TENANT)
    service = SecurityProfileService(store)
    admin = Actor("usr-admin", TENANT, frozenset({"project_admin"}))
    owner = TargetUser("usr-platform-owner", TENANT, frozenset({PLATFORM_OWNER_ROLE}))
    twin = TargetUser("usr-planner-twin", TENANT, frozenset({"planner"}))

    narrow = service.create_profile(
        admin, scope=GLOBAL_SCOPE, name="Narrow", privileges=["global.view_secure_codes"]
    )["profile"]["profile_id"]
    for target in (owner, twin):
        # Written straight to the store: the service refuses to touch the owner,
        # which is the point, and a stray row must not decide anything either.
        store.assign_profile(
            tenant_id=TENANT,
            user_id=target.user_id,
            scope=GLOBAL_SCOPE,
            project_id="",
            profile_id=narrow,
            actor_id=admin.user_id,
            when="2026-12-08T00:00:00+00:00",
        )
        if target is twin:
            service.set_module_access(admin, twin, module_key="engineering", granted=False)

    assert service.effective_privileges(owner, GLOBAL_SCOPE) == frozenset(
        definition.key for definition in catalogue(GLOBAL_SCOPE)
    )
    assert service.effective_privileges(owner, PROJECT_SCOPE, PROJECT) == frozenset(
        definition.key for definition in catalogue(PROJECT_SCOPE)
    )
    assert service.effective_module_access(owner) == {key: True for key in MODULE_KEYS}
    assert service.project_access(owner)["access"]["mode"] == "all-projects"
    assert service.project_access(owner)["access"]["reason"] == "platform-owner"
    for module_key in MODULE_KEYS:
        decision = evaluate_module_gate(module_key=module_key, target=owner, service=service)
        assert (decision.allowed, decision.reason) == (True, "platform-owner"), module_key

    # The same rows on an ordinary account decide the opposite, so the owner's
    # answer is precedence rather than an empty store.
    assert service.effective_module_access(twin)["engineering"] is False
    denied = evaluate_module_gate(module_key="engineering", target=twin, service=service)
    assert (denied.allowed, denied.reason) == (False, "module-denied")

    # Property 3: no writer on this surface reaches the owner, and the role itself
    # cannot be handed out.
    for attempt in (
        lambda: service.set_module_access(
            admin, owner, module_key="engineering", granted=False
        ),
        lambda: service.assign_global_profile(admin, owner, narrow),
    ):
        with pytest.raises(SecurityProfileError) as refused:
            attempt()
        assert refused.value.code == GLOBAL_ADMIN_PROTECTED
    with pytest.raises(GlobalAdministrationError) as not_assignable:
        tokens_for([GLOBAL_ADMIN_ROLE])
    assert not_assignable.value.code == "GLOBAL_ADMIN_NOT_ASSIGNABLE"
    connection.close()


def test_the_owner_token_has_no_second_definition_or_grant_path() -> None:
    """The precedence belongs to one token, decided in one place.

    ``global_admin`` is defined once, in ``application/authorization.py``. A local
    string copy would let a module grant owner status to some other account, which
    is exactly what this ruling forbids.
    """

    authority = (SRC_ROOT / "application" / "authorization.py").read_text(encoding="utf-8")
    assert re.search(r'^PLATFORM_OWNER_ROLE = "global_admin"$', authority, re.MULTILINE)
    for relative in (
        "security_profiles.py",
        "privilege_gates.py",
        "user_directory.py",
        "global_administration.py",
        "preview/server.py",
    ):
        text = (SRC_ROOT / relative).read_text(encoding="utf-8")
        assert "PLATFORM_OWNER_ROLE = " not in text, f"{relative} redefines the owner token"
    # No profile privilege is named after the owner token: the strongest profile in
    # the native model is still a profile, not the owner.
    assert all(
        "global_admin" not in definition.key
        for definition in (*GLOBAL_PRIVILEGES, *PROJECT_PRIVILEGES)
    )
