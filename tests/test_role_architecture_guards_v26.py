"""Architecture guards for CUBI-ARCH-ROLE-001 and decision D-59.

The rule these tests protect is short:

* ``global_admin`` is the owner's exclusive role and a deliberate exception. No
  Enterprise surface may deny it, and nothing may hand it out.
* Every other role is decided by the Engineering role model. Enterprise is a
  reporting/view layer and must not grow its own role or grant authority.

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
from construction_pm.global_administration import (
    GLOBAL_ADMIN_ROLE,
    ROLE_CATALOG,
    GlobalAdministrationError,
    role_catalog_payload,
    tokens_for,
)

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "construction_pm"
WEB_ROOT = Path(__file__).resolve().parents[1] / "apps" / "web" / "src"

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
