"""One canonical project-context resolution for every MCP transport.

Why this module exists
----------------------

The connector catalog is scope-filtered in two independent places, and both of them read
``principal.project_id``:

* ``ai_gateway.UniversalCapabilityGateway._scope_available`` builds ``scope_values`` from the
  principal and requires every part of a contract's ``scope`` to be truthy. Every CUBI contract is
  registered with ``scope = "tenant/project"`` (``qoder_capability_registration.py``), so an empty
  project id removes *every* tool from discovery.
* ``gateway_engineering_authorization.EngineeringGatewayAuthorizer.allowed`` returns ``False`` for a
  principal whose ``project_id`` is blank before it even reads the grant row, so the same empty
  project id also removes every tool from the permission pass.

Neither filter is wrong; a session with no project must see nothing. The failure was what the
transport *said* about it. The Streamable-HTTP transport mounted the ``MCPServer`` without a
deployment pin and without any way to read the caller's memberships, so an authenticated account
that was a member of a real project got ``{"tools": []}`` back, and Qoder rendered that as
``ready`` with zero tools - indistinguishable from an account with no permissions at all. That is
the shape this module removes: the context is now resolved, and when it cannot be, the answer is a
named refusal rather than an empty list.

Sources, in the order they are trusted
--------------------------------------

Identical for stdio and Streamable HTTP, because :class:`construction_pm.mcp_server.MCPServer` is
the only caller and both transports build it.

1. **selection** - a project this credential pinned through ``cubi/project_select``, which had
   already read the membership row before storing it. Per grant, never per browser: the durable
   store keys on the OAuth token family (``mcp_project_selection``) so the choice survives an
   access-token rotation, a refresh and a request routed to another instance. Because the row now
   outlives the request that wrote it, the authority behind it is re-read on every call by
   :func:`selection_is_authorized` - a selection can never be longer-lived than the grant that
   justifies it.
2. **deployment pin** - ``MCPServerConfig.project_id``, an operator-supplied value. Honouring it
   without re-validation is deliberate: a deployment that pins one project is stating a fact about
   the installation, and ``MCPServerConfig`` is documented as deployment scope that never carries a
   principal.
3. **membership** - exactly one project the authenticated account is a member of, read from the
   deployment's own project repository over ``(tenant_id, user_id)`` derived from the resolved
   credential. One candidate means there is nothing to choose; the assistant and the product's own
   project list read the same rows.

Anything else is a refusal, each with its own code so an operator can tell the cases apart:

* ``MCP_PROJECT_MEMBERSHIP_REQUIRED`` - the account is in no project this deployment can serve.
* ``MCP_PROJECT_MEMBERSHIP_AMBIGUOUS`` - the account is in several, and naming one would be a guess.
* ``MCP_PROJECT_SELECTION_STALE`` - a project was selected for this grant, but the account may no
  longer act in it: the membership grant went, or an administrator's project left the tenant. The
  stored row is forgotten by the caller and the session returns to the ordinary resolution order.
* ``MCP_PROJECT_CONTEXT_UNRESOLVED`` - nothing could be read at all: no membership reader is
  composed, the identity carries no tenant or user, or the store call failed.

What this module never does
---------------------------

It does not read a request body, a cookie, a query string, or a header; the caller's ``project_id``
is never an input here. It does not invent an identifier, and it does not fall back to a default
project to make a filter pass. It does not widen a permission: the grant store it consults is the
same ``ProjectAccessService`` the Gateway authorizer reads on every call, and it only ever *removes*
candidates. It reports no credential, token or secret in any field - project ids are opaque
identifiers the caller already owns, and they are only ever sent back to that caller.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

# ``auth/status`` has always answered where the scope came from with these two strings, and both
# are pinned by tests. ``membership`` is the new third answer; ``unresolved`` is reported only
# beside a refusal code.
CONTEXT_SOURCE_SELECTED = "selected"
CONTEXT_SOURCE_DEPLOYMENT_DEFAULT = "deployment_default"
CONTEXT_SOURCE_MEMBERSHIP = "membership"
CONTEXT_SOURCE_UNRESOLVED = "unresolved"

REFUSAL_MEMBERSHIP_REQUIRED = "MCP_PROJECT_MEMBERSHIP_REQUIRED"
REFUSAL_MEMBERSHIP_AMBIGUOUS = "MCP_PROJECT_MEMBERSHIP_AMBIGUOUS"
REFUSAL_CONTEXT_UNRESOLVED = "MCP_PROJECT_CONTEXT_UNRESOLVED"
REFUSAL_SELECTION_STALE = "MCP_PROJECT_SELECTION_STALE"


def selection_is_authorized(
    *,
    tenant_id: str | None,
    user_id: str | None,
    project_id: str,
    project_access: object | None = None,
    reader: object | None = None,
    global_admin: bool = False,
) -> tuple[bool, str]:
    """Whether this principal may act in ``project_id`` right now, by the connector's one rule.

    Both doors use it: :meth:`~construction_pm.mcp_server.MCPServer._select_project` before a
    selection is written, and :func:`resolve_project_context` before a stored one is honoured.
    Keeping one copy is the point - a later change to membership semantics must not be able to
    land on the write path and miss the read path, which is how a revoked membership could
    otherwise keep serving a catalog from a durable row.

    The rule is the deployment's own, never a copy of it:

    * a non-administrator needs the live grant row from the same ``ProjectAccessService`` the
      Gateway authorizer reads on every call, so a deleted or altered membership ends the
      session's context on the next request;
    * a global administrator is not gated by a membership row - the product gives that account a
      role in every project of its tenant - but the project must still exist *inside that
      tenant*, which is what ``project_exists`` on the deployment's repository answers. An
      administrator on a deployment that composed no such read keeps the behaviour it had before
      this function existed, rather than being refused by a missing wire.

    A store failure is never a permission: it returns ``False`` with the exception name so the
    caller refuses instead of honoring a selection it could not check.
    """

    tenant = _clean(tenant_id)
    subject = _clean(user_id)
    if not global_admin:
        if project_access is None or tenant is None or subject is None:
            # Nothing to check the selection against. The caller already refuses a selection
            # without an access service; revalidation stays silent so it cannot invent a refusal.
            return True, ""
        try:
            grant = project_access.grant_for(tenant, project_id, subject)  # type: ignore[attr-defined]
        except Exception as exc:
            return False, f"reading the membership grant failed with {type(exc).__name__}"
        if grant is None:
            return False, "the account no longer holds a membership grant in this project"
        return True, ""
    exists = getattr(reader, "project_exists", None)
    if not callable(exists) or tenant is None:
        return True, ""
    try:
        known = bool(exists(tenant, project_id))
    except Exception as exc:
        return False, f"reading the project directory failed with {type(exc).__name__}"
    if not known:
        return False, "this project does not exist in the tenant the connection is authenticated to"
    return True, ""

# A refusal that names every project of a many-project account would be an enumeration of the
# account's tenancy in a log line. The count is always reported; ids are reported up to this cap.
_MAX_NAMED_CANDIDATES = 8


class ProjectMembershipReader(Protocol):
    """The trusted read this resolution needs, satisfied by the product's own project repository.

    ``ProjectRepository.list_for_user`` (``application/project_lifecycle.py``) is the protocol the
    web project list already uses; ``PostgresProjectRepository`` and the preview ``PreviewStore``
    both implement it, and both scope the rows by tenant *and* membership in SQL. ``revision`` on
    each row is that project's workspace data version - the same value the lifecycle compare-and-set
    reads - so the revision can never belong to a different project than the id it travels with.
    """

    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[Any, ...]: ...


@dataclass(frozen=True)
class MCPProjectContext:
    """What a session will act in, or the one reason it cannot.

    ``available`` is the only field a caller needs: a context that is not available carries a
    ``refusal`` code and a ``detail`` that says which of the three refusals it is. ``source`` is
    diagnostic and never a substitute for ``refusal``.
    """

    project_id: str | None = None
    revision_id: str | None = None
    source: str = CONTEXT_SOURCE_UNRESOLVED
    refusal: str | None = None
    detail: str = ""
    membership_count: int | None = None
    candidates: tuple[str, ...] = ()

    @property
    def available(self) -> bool:
        return self.refusal is None and bool(self.project_id)


def _clean(value: object) -> str | None:
    text = str(value if value is not None else "").strip()
    return text or None


def _revision_of(row: Any) -> str | None:
    """The row's own data version, or nothing. Never borrowed from another row."""

    return _clean(getattr(row, "revision", None))


def _refusal(
    code: str,
    detail: str,
    *,
    membership_count: int | None = None,
    candidates: tuple[str, ...] = (),
) -> MCPProjectContext:
    return MCPProjectContext(
        source=CONTEXT_SOURCE_UNRESOLVED,
        refusal=code,
        detail=detail,
        membership_count=membership_count,
        candidates=candidates,
    )


def resolve_project_context(
    *,
    selected: tuple[str | None, str | None] | None = None,
    pinned_project_id: str | None = None,
    pinned_revision_id: str | None = None,
    reader: object | None = None,
    tenant_id: str | None = None,
    user_id: str | None = None,
    project_access: object | None = None,
    global_admin: bool = False,
) -> MCPProjectContext:
    """Resolve the one project a session acts in, from trusted sources only.

    ``selected`` is the ``(project_id, revision_id)`` pair this credential pinned earlier, present
    only when the credential actually pinned one. ``pinned_*`` are the deployment's own config
    fields. ``reader`` and ``project_access`` are composed by the deployment, never by a caller.
    """

    if selected is not None:
        project_id = _clean(selected[0])
        if project_id is None:
            # A stored selection with no project id is a composition bug, not a caller's choice.
            return _refusal(
                REFUSAL_CONTEXT_UNRESOLVED,
                "a selection is stored for this credential but names no project",
            )
        # The selection outlives the request that wrote it, so the authority behind it is read
        # again here rather than trusted from the moment it was stored. ``selection_is_authorized``
        # is the same rule the write path applied, and a refusal is what an account that left the
        # project gets: no catalog, and a code that says why.
        allowed, why = selection_is_authorized(
            tenant_id=tenant_id,
            user_id=user_id,
            project_id=project_id,
            project_access=project_access,
            reader=reader,
            global_admin=global_admin,
        )
        if not allowed:
            return _refusal(
                REFUSAL_SELECTION_STALE,
                f"{project_id} was selected for this connection, but {why}",
            )
        return MCPProjectContext(
            project_id=project_id,
            revision_id=_clean(selected[1]),
            source=CONTEXT_SOURCE_SELECTED,
        )

    pin = _clean(pinned_project_id)
    if pin is not None:
        return MCPProjectContext(
            project_id=pin,
            revision_id=_clean(pinned_revision_id),
            source=CONTEXT_SOURCE_DEPLOYMENT_DEFAULT,
        )

    if reader is None or not callable(getattr(reader, "list_for_user", None)):
        return _refusal(
            REFUSAL_CONTEXT_UNRESOLVED,
            "this transport composes no project membership reader, so nothing pins the session to "
            "a project - select one with cubi/project_select or pin one in the deployment config",
        )
    tenant = _clean(tenant_id)
    subject = _clean(user_id)
    if tenant is None or subject is None:
        return _refusal(
            REFUSAL_CONTEXT_UNRESOLVED,
            "the resolved identity carries no tenant or no user, so membership cannot be read",
        )

    try:
        rows = reader.list_for_user(tenant, subject) or ()  # type: ignore[attr-defined]
    except Exception as exc:  # a store failure is a refusal, never an empty catalog
        return _refusal(
            REFUSAL_CONTEXT_UNRESOLVED,
            f"reading the account's projects failed with {type(exc).__name__}",
        )

    candidates: list[tuple[str, str | None]] = []
    seen: set[str] = set()
    for row in rows:
        project_id = _clean(getattr(row, "project_id", None))
        if project_id is None or project_id in seen:
            continue
        seen.add(project_id)
        if not global_admin and project_access is not None:
            # The grant row is the Engineering authority, and it is the same object the Gateway
            # authorizer reads per call. A listing row whose grant has gone is not a project this
            # session may act in.
            try:
                grant = project_access.grant_for(tenant, project_id, subject)  # type: ignore[attr-defined]
            except Exception as exc:
                return _refusal(
                    REFUSAL_CONTEXT_UNRESOLVED,
                    f"reading the membership grant failed with {type(exc).__name__}",
                )
            if grant is None:
                continue
        candidates.append((project_id, _revision_of(row)))

    count = len(candidates)
    if count == 0:
        return _refusal(
            REFUSAL_MEMBERSHIP_REQUIRED,
            "the account is a member of no project this deployment serves - join one, or select "
            "one with cubi/project_select if a membership row exists that this read did not return",
            membership_count=0,
        )
    named = tuple(project_id for project_id, _ in candidates[:_MAX_NAMED_CANDIDATES])
    if count > 1:
        return _refusal(
            REFUSAL_MEMBERSHIP_AMBIGUOUS,
            "the account is a member of {} projects ({}); call cubi/project_select with the "
            "project_id this session should act in".format(
                count, ", ".join(named) + (", ..." if count > len(named) else "")
            ),
            membership_count=count,
            candidates=named,
        )
    project_id, revision_id = candidates[0]
    return MCPProjectContext(
        project_id=project_id,
        revision_id=revision_id,
        source=CONTEXT_SOURCE_MEMBERSHIP,
        membership_count=1,
        candidates=(project_id,),
    )


__all__ = [
    "CONTEXT_SOURCE_DEPLOYMENT_DEFAULT",
    "CONTEXT_SOURCE_MEMBERSHIP",
    "CONTEXT_SOURCE_SELECTED",
    "CONTEXT_SOURCE_UNRESOLVED",
    "MCPProjectContext",
    "ProjectMembershipReader",
    "REFUSAL_CONTEXT_UNRESOLVED",
    "REFUSAL_MEMBERSHIP_AMBIGUOUS",
    "REFUSAL_MEMBERSHIP_REQUIRED",
    "REFUSAL_SELECTION_STALE",
    "resolve_project_context",
    "selection_is_authorized",
]
