"""Versioned application boundary for the project issue register."""

from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_issue_repository import (
    ISSUE_OPEN_STATUSES,
    ISSUE_STATUSES,
    P6Issue,
    P6IssueEvent,
    P6IssueRepository,
    P6IssuePersistenceError,
)
from .tracking_layout import TrackingLayoutError

P6_ISSUE_API_VERSION = "p6-issue-api.v1"
P6_ISSUE_NAVIGATOR_VERSION = "p6-issue-navigator.v1"

# Help, Issue Navigator dialog box: the table "Lists open issues (and associated
# details)", so the default read excludes resolved and closed work. "all" is the
# Display Options override, and an explicit status narrows it further.
NAVIGATOR_STATES = frozenset({"open", "all"})


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(f"authorization denied for permission={permission.value}")


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _dto(issue: P6Issue) -> dict[str, Any]:
    return {
        "contract_version": P6_ISSUE_API_VERSION,
        "kind": "p6_issue",
        "scope": _scope_dto(issue.scope),
        "issue": {
            "issue_id": issue.issue_id,
            "title": issue.title,
            "description": issue.description,
            "issue_type": issue.issue_type,
            "status": issue.status,
            "priority": issue.priority,
            "owner": issue.owner,
            "responsible_manager": issue.responsible_manager,
            "date_identified": issue.date_identified,
            "due_date": issue.due_date,
            "wbs_id": issue.wbs_id,
            "activity_id": issue.activity_id,
            # The two assignments Help's Project Issues page teaches (printed Page 44 of 79:
            # "Assign a tracking layout to an issue", "Assign an issue to a resource"). They are
            # reported as absent rather than as an empty string so the window can tell "no
            # resource assigned" from "assigned to the resource whose id is empty".
            "resource_id": issue.resource_id,
            "tracking_layout_id": issue.tracking_layout_id,
            "document_refs": list(issue.document_refs),
            "resolution_note": issue.resolution_note,
            "record_revision": issue.record_revision,
            "created_at": issue.created_at,
            "updated_at": issue.updated_at,
        },
    }


def _event_dto(event: P6IssueEvent) -> dict[str, Any]:
    return {
        "contract_version": P6_ISSUE_API_VERSION,
        "kind": "p6_issue_event",
        "issue_id": event.issue_id,
        "event": event.as_dict(),
    }


class IssueResourceDictionary(Protocol):
    """The resource master, read the way an assignment write reads it.

    ``get_any_revision`` is the lookup :class:`P6ResourceWriteAPI` uses for the same reason
    (p6_resource_write_api.py:107-116): an id typed into a field is not a resource until this
    project's dictionary says it is.
    """

    def get_any_revision(self, tenant_id: str, project_id: str, resource_id: str) -> Any: ...


class IssueTrackingLayoutRegister(Protocol):
    """The tracking layout register, as the store exposes it (tracking_layout_persistence.py:95)."""

    def get(
        self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str
    ) -> Any: ...


class IssueRecipientDirectory(Protocol):
    """The Users window's store, read for one account's name and address.

    ``get_user`` is what that window already uses (user_directory.py), and the Notify Issue dialog's
    first two columns come from it: "email Address" and "Name" (Help, printed Page 106 of 187). The
    third column, "Responsibility", is not in the directory - it is the person's role on this issue -
    so :meth:`P6IssueAPI.notify` supplies it from the record instead.
    """

    def get_user(self, tenant_id: str, user_id: str) -> Any: ...


def _issue_digest(issue: P6Issue) -> str:
    """The issue's own details, which is what Help's Contents field displays.

    Help, Notify Issue dialog box (printed Page 106 of 187): "Contents: Displays the selected issue's
    details. Type additional details and comments in this field." The line order follows the fields the
    Project Issues window lists (printed Page 44 of 79), and only links the record actually carries are
    written, so the body never claims an assignment the issue does not have.
    """

    lines = [
        f"Issue: {issue.issue_id} - {issue.title}",
        f"Type: {issue.issue_type} | Status: {issue.status} | Priority: {issue.priority}",
        f"Identified: {issue.date_identified}"
        + (f" | Due: {issue.due_date}" if issue.due_date else ""),
        f"Owner: {issue.owner}"
        + (f" | Responsible manager: {issue.responsible_manager}"
           if issue.responsible_manager else ""),
    ]
    if issue.wbs_id:
        lines.append(f"WBS: {issue.wbs_id}")
    if issue.activity_id:
        lines.append(f"Activity: {issue.activity_id}")
    if issue.resource_id:
        lines.append(f"Resource: {issue.resource_id}")
    if issue.tracking_layout_id:
        lines.append(f"Tracking layout: {issue.tracking_layout_id}")
    if issue.document_refs:
        lines.append("Documents: " + ", ".join(issue.document_refs))
    description = issue.description.strip()
    if description:
        lines.append(f"Description: {description}")
    resolution = (issue.resolution_note or "").strip()
    if resolution:
        lines.append(f"Resolution: {resolution}")
    return "\n".join(lines)


@dataclass(frozen=True)
class P6IssueAPI:
    """Authoritative issue operations with permission and scope enforcement."""

    repository: P6IssueRepository
    authorization_policy: AuthorizationPolicy
    transaction_manager: object | None = None
    # Both dictionaries are optional so a deployment that composes the register without them
    # keeps working, exactly as P6ResourceWriteAPI.assignment_service is optional. When they are
    # wired, an issue cannot name a resource or a layout that does not exist in this project.
    resource_repository: IssueResourceDictionary | None = None
    tracking_layout_store: IssueTrackingLayoutRegister | None = None
    # Optional for the same reason the other two are: a deployment that composes the register without
    # the Users window can still record a Notify, it just cannot promise an address for every name.
    user_directory: IssueRecipientDirectory | None = None

    def _transaction(self) -> AbstractContextManager[None]:
        if self.transaction_manager is None:
            return nullcontext()
        return self.transaction_manager.transaction()  # type: ignore[attr-defined,no-any-return]

    def _require_issue_links(self, issue: P6Issue, auth_context: AuthorizationContext) -> None:
        """Refuse an issue whose assignments name nothing this project can open.

        Help makes both links operations on the record ("Assign a tracking layout to an issue",
        "Assign an issue to a resource", Project Issues window, printed Page 44 of 79) and makes
        them the row's destinations in the Issue Navigator dialog box (printed Page 92 of 187,
        Resources and Tracking). A stored id that resolves to nothing would turn those two
        buttons into a jump to a blank window, so the id is checked here, at the write boundary,
        the same way a resource id is checked before an assignment is written.
        """

        if issue.resource_id is not None and self.resource_repository is not None:
            resource = self.resource_repository.get_any_revision(
                issue.scope.tenant_id, issue.scope.project_id, issue.resource_id
            )
            if resource is None:
                raise P6IssuePersistenceError("ISSUE_RESOURCE_NOT_FOUND")
            if not resource.is_active:
                raise P6IssuePersistenceError("ISSUE_RESOURCE_INACTIVE")
        if issue.tracking_layout_id is not None and self.tracking_layout_store is not None:
            try:
                self.tracking_layout_store.get(
                    tenant_id=issue.scope.tenant_id,
                    project_id=issue.scope.project_id,
                    layout_id=issue.tracking_layout_id,
                    actor_user_id=auth_context.user_id,
                )
            except TrackingLayoutError as exc:
                if exc.code != "TRACKING_LAYOUT_NOT_FOUND":
                    raise P6IssuePersistenceError(f"TRACKING_LAYOUT_REFUSED:{exc.code}") from exc
                # Not visible is not found, which is what the register itself reports; the issue
                # write refuses it under the same word so the window can say why.
                raise P6IssuePersistenceError("TRACKING_LAYOUT_NOT_FOUND") from exc

    def create(
        self, issue: P6Issue, *, auth_context: AuthorizationContext, occurred_at: str
    ) -> dict[str, Any]:
        _require_scope(issue.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        self._require_issue_links(issue, auth_context)
        with self._transaction():
            stored = self.repository.create(
                issue, actor_id=auth_context.user_id, occurred_at=occurred_at
            )
        return _dto(_subject(stored, issue))

    def get(
        self, scope: BackendScope, issue_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        stored = self.repository.get(scope, issue_id)
        return None if stored is None else _dto(stored)

    def list(
        self,
        scope: BackendScope,
        *,
        status: str | None = None,
        priority: str | None = None,
        owner: str | None = None,
        issue_type: str | None = None,
        wbs_id: str | None = None,
        activity_id: str | None = None,
        search: str | None = None,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(
            _dto(item)
            for item in self.repository.list(
                scope,
                status=status,
                priority=priority,
                owner=owner,
                issue_type=issue_type,
                wbs_id=wbs_id,
                activity_id=activity_id,
                search=search,
            )
        )

    def navigator(
        self,
        targets: Sequence[tuple[BackendScope, AuthorizationContext]],
        *,
        state: str = "open",
        status: str | None = None,
        priority: str | None = None,
        owner: str | None = None,
        issue_type: str | None = None,
        search: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Aggregate the register across projects as one authorised read.

        Each project arrives as its own (scope, auth_context) pair, resolved by the
        caller exactly as a single-project read resolves one. A pair that fails
        authorisation is reported on its own row instead of aborting the request or
        vanishing from it, and contributes no rows. ``limit`` is applied by the store
        after ordering, and one extra row is fetched so ``truncated`` states whether
        rows exist beyond what was returned rather than guessing from the count.
        """
        if state not in NAVIGATOR_STATES:
            raise P6IssuePersistenceError("INVALID_STATE_FILTER")
        if status is not None and status not in ISSUE_STATUSES:
            raise P6IssuePersistenceError("INVALID_STATUS_FILTER")
        tenant_ids = {scope.tenant_id for scope, _ in targets}
        if len(tenant_ids) > 1:
            raise P6IssuePersistenceError("NAVIGATOR_TENANT_MIXED")
        scanned: list[BackendScope] = []
        skipped: list[dict[str, Any]] = []
        for scope, auth_context in targets:
            try:
                _require_scope(scope, auth_context)
                _require_permission(
                    self.authorization_policy, auth_context, Permission.PROJECT_READ
                )
            except (AuthorizationError, P6IssuePersistenceError, ValueError):
                skipped.append({"project_id": scope.project_id, "error": "PROJECT_NOT_READABLE"})
                continue
            scanned.append(scope)
        rows: tuple[P6Issue, ...] = ()
        if scanned:
            statuses: Sequence[str] | None
            if status is not None:
                statuses = (status,)
            elif state == "open":
                statuses = tuple(sorted(ISSUE_OPEN_STATUSES))
            else:
                statuses = None
            rows = self.repository.list_across_projects(
                scanned[0].tenant_id,
                [scope.project_id for scope in scanned],
                statuses=statuses,
                priority=priority,
                owner=owner,
                issue_type=issue_type,
                search=search,
                limit=None if limit is None else limit + 1,
            )
        truncated = limit is not None and len(rows) > limit
        listed = rows[:limit] if truncated else rows
        revision_by_project = {scope.project_id: scope.project_revision for scope in scanned}
        counts: dict[str, int] = {}
        issues: list[dict[str, Any]] = []
        for issue in listed:
            project_id = issue.scope.project_id
            counts[project_id] = counts.get(project_id, 0) + 1
            issues.append(
                _dto(
                    replace(
                        issue,
                        scope=BackendScope(
                            issue.scope.tenant_id,
                            project_id,
                            revision_by_project.get(project_id, 0),
                        ),
                    )
                )
            )
        return {
            "contract_version": P6_ISSUE_NAVIGATOR_VERSION,
            "kind": "p6_issue_navigator",
            "state": state,
            "status": status,
            "scanned_projects": len(scanned),
            "skipped": skipped,
            "truncated": truncated,
            "limit": limit,
            "listed_by_project": [
                {"project_id": project_id, "count": counts[project_id]}
                for project_id in sorted(counts)
            ],
            "issues": issues,
        }

    def update(
        self,
        issue: P6Issue,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
        occurred_at: str,
    ) -> dict[str, Any]:
        _require_scope(issue.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        self._require_issue_links(issue, auth_context)
        with self._transaction():
            stored = self.repository.update(
                issue,
                expected_revision=expected_revision,
                actor_id=auth_context.user_id,
                occurred_at=occurred_at,
            )
        return _dto(_subject(stored, issue))

    def delete(
        self,
        scope: BackendScope,
        issue_id: str,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
        occurred_at: str,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        with self._transaction():
            deleted = self.repository.delete(
                scope,
                issue_id,
                expected_revision=expected_revision,
                actor_id=auth_context.user_id,
                occurred_at=occurred_at,
            )
        if not deleted:
            raise P6IssuePersistenceError("ISSUE_NOT_FOUND")
        return {
            "contract_version": P6_ISSUE_API_VERSION,
            "kind": "p6_issue_delete",
            "issue_id": issue_id,
            "deleted": True,
        }

    def add_comment(
        self,
        scope: BackendScope,
        issue_id: str,
        *,
        comment: str,
        expected_revision: int,
        auth_context: AuthorizationContext,
        occurred_at: str,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        with self._transaction():
            stored = self.repository.add_comment(
                scope,
                issue_id,
                comment=comment,
                expected_revision=expected_revision,
                actor_id=auth_context.user_id,
                occurred_at=occurred_at,
            )
        return _dto(stored)

    def notify(
        self,
        scope: BackendScope,
        issue_id: str,
        *,
        recipients: Sequence[Any] | None = None,
        addition: str | None = None,
        auth_context: AuthorizationContext,
        occurred_at: str,
    ) -> dict[str, Any]:
        """Record Help's Notify Issue for one issue, and say plainly that nothing was sent.

        Two Help pages describe this verb. The Issue Navigator dialog box lists "Notify: Sends email
        about the selected issue." (printed Page 92 of 187); the Notify Issue dialog box then says what
        the window holds - "Subject: Displays the selected issue's name", "Contents: Displays the
        selected issue's details. Type additional details and comments in this field", and an Add /
        Remove list whose columns are "email Address", "Name", "Responsibility" (printed Page 106 of
        187). Both the subject and the body are therefore read from the record, never typed here.

        This product has no mail transport - ledger row 113, "Enter email settings", is that gap - so
        the verb stores the request the way the Status of User Acceptance tab's Email does, as one
        issue event an operator can read back in History, and answers ``delivered: false``. A record
        edit it is not: the issue's ``record_revision`` is unchanged, which is why no expected revision
        is accepted.

        The audience defaults to the two people the record itself names, Owner and Responsible Manager
        (Project Issues window, printed Page 44 of 79), because Help's sentence names the subject of the
        mail and no one else. An operator who names people is trusted over that fallback rather than
        merged with it. Names are resolved through the Users window where it is wired, so an address
        comes from the directory rather than from the browser; a name the directory cannot resolve
        stays in the receipt under ``unresolved``, because silently dropping a recipient would be the
        one failure an operator could not see.
        """

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        current = self.repository.get(scope, issue_id)
        if current is None:
            raise P6IssuePersistenceError("ISSUE_NOT_FOUND")
        # A list of rows, or nothing at all. A bare string would read back as characters and an object
        # as keys, which is an audience nobody asked for.
        if recipients is not None and not isinstance(recipients, (list, tuple)):
            raise P6IssuePersistenceError("ISSUE_NOTIFY_RECIPIENTS_INVALID")
        if recipients:
            rows = [
                item if isinstance(item, dict) else {"user_id": str(item), "name": str(item)}
                for item in recipients
            ]
            source = "operator"
        else:
            rows = [{"user_id": current.owner, "name": current.owner, "responsibility": "Owner"}]
            manager = (current.responsible_manager or "").strip()
            if manager:
                rows.append(
                    {"user_id": manager, "name": manager, "responsibility": "Responsible Manager"}
                )
            source = "issue-owner-and-responsible-manager"
        unresolved: list[str] = []
        directory = self.user_directory
        for row in rows:
            if not isinstance(row, dict):
                continue  # the repository refuses this shape; the refusal names it
            identity = (row.get("user_id") or row.get("name") or "").strip()
            if not identity or row.get("email"):
                continue
            if directory is None:
                unresolved.append(identity)
                continue
            user = directory.get_user(scope.tenant_id, identity)
            if user is None:
                unresolved.append(identity)
                continue
            row["email"] = str(getattr(user, "email", "") or "")
            row["name"] = str(getattr(user, "personal_name", "") or "") or identity
            if not row["email"]:
                unresolved.append(identity)
        body = _issue_digest(current)
        extra = addition.strip() if isinstance(addition, str) else ""
        if extra:
            body = f"{body}\n{extra}"
        with self._transaction():
            event = self.repository.record_notification(
                scope,
                issue_id,
                recipients=rows,
                subject=current.title,
                contents=body,
                actor_id=auth_context.user_id,
                occurred_at=occurred_at,
            )
        return {
            "contract_version": P6_ISSUE_API_VERSION,
            "kind": "p6_issue_notify",
            "issue_id": issue_id,
            "subject": current.title,
            "contents": body,
            "recipients": [dict(row) for row in event.detail["recipients"]],
            "audience_source": source,
            # A recipient this product could not put an address on. Help's dialog edits the address per
            # row, so the gap belongs in the receipt rather than in a guess.
            "unresolved": sorted(set(unresolved)),
            "delivered": False,
            "reason": "NO_MAIL_TRANSPORT",
            "event_sequence": event.event_sequence,
            "record_revision": current.record_revision,
        }

    def history(
        self, scope: BackendScope, issue_id: str, *, auth_context: AuthorizationContext
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        if self.repository.get(scope, issue_id) is None:
            raise P6IssuePersistenceError("ISSUE_NOT_FOUND")
        return tuple(_event_dto(event) for event in self.repository.history(scope, issue_id))


def _subject(stored: P6Issue, requested: P6Issue) -> P6Issue:
    """A write must never change the identity or tenant scope of the record."""

    if (
        stored.scope.tenant_id != requested.scope.tenant_id
        or stored.scope.project_id != requested.scope.project_id
        or stored.issue_id != requested.issue_id
    ):
        raise P6IssuePersistenceError("ISSUE_IDENTITY_CHANGED")
    return stored


__all__ = [
    "P6_ISSUE_API_VERSION",
    "IssueRecipientDirectory",
    "IssueResourceDictionary",
    "IssueTrackingLayoutRegister",
    "P6IssueAPI",
]
