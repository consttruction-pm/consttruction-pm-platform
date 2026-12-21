from __future__ import annotations

"""BASE-001 — deleting a stored baseline, the one write the baseline register was missing.

Help G57535-02, Ch. "Creating Baselines", printed p.11 of 61 (engineering-v26
``pages.txt:14921-14929``): "Choose Project, Maintain Baselines. Select the baseline you want to
delete, click Delete, then click Yes." The same procedure is G57529-01 user-guide
``pages.txt:7958-7966``, printed p.9 of 54. Both copies carry the refusal this module exists to
enforce: "You cannot delete an active baseline. An active baseline is any baseline marked as the
primary, secondary, or tertiary baseline in the Assign Baselines dialog box."

One delete is one transaction over three registers the capture path already writes: the baseline
row (``p6_baseline``), its immutable activity windows (``p6_baseline_activity``), and — because the
rollup names the snapshot it rolled from — the Project Baseline register
(``project_baseline_rollup``). The activity rows go first because they carry the foreign key. The
role-assignment register is never rewritten here: Help makes an assigned baseline undeletable rather
than silently unassigning it, and ``p6_baseline_role_assignment_history`` keeps the audit of every
slot that ever pointed at the deleted snapshot. A baseline no slot names any more is the only one this
command removes — and the Project Baseline slot counts, because its foreign key is real even though
Help's "active" sentence stops at the three comparison roles.
"""

from dataclasses import dataclass
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_baseline_activity_repository import P6BaselineActivityRepository
from .p6_baseline_repository import P6BaselineRepository

P6_BASELINE_DELETE_API_VERSION = "p6-baseline-delete.v1"

#: Help's own vocabulary: a baseline is active when a comparison role names it. The role constant lives
#: in ``p6_baseline_assignment``; the names are repeated here as the refusal's readable half.
ACTIVE_BASELINE_ROLES = ("PRIMARY", "SECONDARY", "TERTIARY")

#: The fourth Assign Baselines field, which Help's note does not name. Its slot is not an "active"
#: baseline, but the register's own foreign key (``p6_baseline_role_assignment`` → ``p6_baseline``)
#: binds it to a stored snapshot all the same, so the delete refuses rather than unassigning the
#: project's own Project Baseline. Help decides nothing here; the conservative answer is the refusal,
#: stated in its own code so an operator is never told a Project Baseline is "active".
PROJECT_BASELINE_ROLE = "PROJECT"


class P6BaselineDeleteError(ValueError):
    """Raised when a baseline cannot be deleted, or the request itself is malformed."""


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if (
        scope.tenant_id != auth_context.tenant_id
        or scope.project_id != auth_context.project_id
    ):
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(
            f"authorization denied for permission={permission.value}"
        )


def _require_contract(contract_version: str) -> None:
    if contract_version != P6_BASELINE_DELETE_API_VERSION:
        raise P6BaselineDeleteError("BASELINE_DELETE_CONTRACT_VERSION_UNSUPPORTED")


def _require_revision(scope: BackendScope, expected_revision: object) -> None:
    if (
        isinstance(expected_revision, bool)
        or not isinstance(expected_revision, int)
        or expected_revision < 0
    ):
        raise P6BaselineDeleteError("BASELINE_DELETE_REVISION_INVALID")
    if expected_revision != scope.project_revision:
        raise P6BaselineDeleteError("BASELINE_DELETE_STALE_REVISION")


def _scope_payload(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


@dataclass(frozen=True)
class P6BaselineDeleteAPI:
    """Deletes one stored baseline and the registers that only it authored."""

    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository
    role_assignment_repository: Any
    authorization_policy: AuthorizationPolicy
    transaction_manager: object
    summary_store: Any | None = None

    def delete(
        self,
        scope: BackendScope,
        baseline_id: str,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
        contract_version: str = P6_BASELINE_DELETE_API_VERSION,
    ) -> dict[str, Any]:
        """Remove ``baseline_id``; refuse when a summary role still names it.

        The response names what actually left the registers rather than echoing the request:
        ``activities_deleted`` is the activity-window rows the snapshot owned and
        ``rollup_rows_cleared`` is the Project Baseline register's rows that cited it. Both are
        recomputed on a replay of the same click, which is why a second attempt answers
        ``BASELINE_NOT_FOUND`` instead of succeeding silently.
        """

        _require_contract(contract_version)
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        if not isinstance(baseline_id, str) or not baseline_id.strip():
            raise P6BaselineDeleteError("BASELINE_DELETE_REQUEST_INVALID")
        _require_revision(scope, expected_revision)

        stored = self.baseline_repository.get(scope, baseline_id)
        if stored is None:
            raise P6BaselineDeleteError("BASELINE_NOT_FOUND")

        # Help's note, read off the register that stores the roles rather than off a flag on the
        # baseline: the assignment is the fact, and the same slot is what Summarize resolves.
        for assignment in self.role_assignment_repository.list(scope):
            if assignment.baseline_id != baseline_id:
                continue
            if assignment.role in ACTIVE_BASELINE_ROLES:
                raise P6BaselineDeleteError(
                    f"BASELINE_ACTIVE_CANNOT_DELETE:{assignment.role}"
                )
            if assignment.role == PROJECT_BASELINE_ROLE:
                # Not Help's "active" — the Project Baseline slot's foreign key is what stands in the
                # way, and the code says which, because the fix is a different click.
                raise P6BaselineDeleteError("BASELINE_PROJECT_SLOT_IN_USE")

        with self.transaction_manager.transaction():
            activities_deleted = self.baseline_activity_repository.delete_baseline(
                scope, baseline_id
            )
            if not self.baseline_repository.delete(scope, baseline_id):
                raise P6BaselineDeleteError("BASELINE_NOT_FOUND")

        rollup_rows_cleared = 0
        if self.summary_store is not None:
            # Derived register, re-creatable by the next Summarize run, and it cannot be left naming
            # a snapshot this click removed. A deployment without the summarize register clears
            # nothing, which is the same answer the read path gives for a project that never
            # summarized.
            rollup_rows_cleared = int(
                self.summary_store.clear_baseline_rows(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    source_id=baseline_id,
                )
                or 0
            )

        return {
            "contract_version": P6_BASELINE_DELETE_API_VERSION,
            "kind": "p6_baseline_deleted",
            "scope": _scope_payload(scope),
            "baseline_id": baseline_id,
            "name": stored.name,
            "baseline_type": stored.baseline_type,
            "source_revision": stored.source_revision,
            "activities_deleted": activities_deleted,
            "rollup_rows_cleared": rollup_rows_cleared,
        }


__all__ = [
    "ACTIVE_BASELINE_ROLES",
    "P6_BASELINE_DELETE_API_VERSION",
    "P6BaselineDeleteAPI",
    "P6BaselineDeleteError",
]
