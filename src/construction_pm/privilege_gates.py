"""The privilege matrix applied to the real command endpoints.

Authority: *P6 Professional Administration Guide*, G57530-01, October 9, 2026,
Chapter 8 "Managing User Security (P6 Professional Only)". The same chapter is
committed to this repository inside *P6 Professional Help*, G57535-02, Chapter
12 "Managing User Security (P6 Professional Only)": the **Global Privilege
Definitions** section starts at PDF page 482 and the **Project Privilege
Definitions** section at PDF page 488, so every ``v26_page`` below is checkable
with ``python tools/help_pdf_lookup.py search "<Label> option"`` and
``python tools/help_pdf_lookup.py page <v26_page>``. ``help_page`` is the
corresponding page of the standalone guide, as transcribed in
:mod:`construction_pm.security_privileges`.

Guide basis for the mechanism, quoted from Chapter 8:

* p. 58 (PDF p. 58): security is managed with *modules* and *profiles* — a
  module decides whether an account can enter the product, a profile decides
  which commands inside it work.
* pp. 61-67: the 55 global privileges; pp. 68-73: the 44 project privileges.
  Each is the named owner of a concrete command in the reference product, which
  is what the table below maps onto CUBI's endpoints.
* p. 67: an Admin Superuser profile holds every global privilege; p. 73: a
  Project Superuser profile holds every project privilege.

Until this module, the matrix was only *editable*: :mod:`security_profiles`
answered ``can()`` for the Administration window, while a project mutation was
gated by the coarse role policy alone
(:class:`construction_pm.application.authorization.RoleBasedAuthorizationPolicy`).
Assigning a restricted profile to an account therefore changed nothing at the
endpoint that actually writes the data. These rules close that gap: the guarded
routes ask the account's effective privileges *before* the domain service runs.

Deliberate limits, stated rather than hidden:

* Only mutation routes are gated. Reads stay under the coarse
  ``project.read``/``form.read`` policy, because the guide's privilege list
  describes what a user may *change*, and gating reads would change the
  workspace's load behaviour without a Help basis.
* Risk, document, threshold, calendar and financial-period routes are gated
  only at the families listed in ``GATE_RULES``: ``/risks``, ``/documents`` and
  ``/thresholds`` sit beside ``/p6`` on the project path, and the calendar and
  financial-period families live under ``/p6``. The guide states each box
  explicitly — "create, modify and remove risks", "…the project documents that
  carry no security policy", "…the thresholds and issues", "…the calendars
  assigned to projects", "…financial period calendars and their data" — and
  CUBI's document register carries no P6 document security policies, so the
  guide's qualifier has no separate endpoint to exclude. Subroutes the guide
  does not name stay on the coarse policy.
* Module access (p. 59, p. 60) is gated at the environment entry points listed
  in ``ENGINEERING_PATH_PREFIXES`` instead of at a command: the guide makes the
  checkbox decide whether the user can *access the application* at all, so the
  refusal is about reaching the Engineering data plane, reads included. Sign-in
  status, session read and logout stay reachable, because refusing those would
  strand an account rather than restrict it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit

from .application.authorization import Permission
from .security_privileges import (
    GLOBAL_SCOPE,
    MODULES,
    PRIVILEGE_BY_KEY,
    PROJECT_SCOPE,
)
from .security_profiles import TargetUser

__all__ = [
    "ENGINEERING_MODULE",
    "ENGINEERING_PATH_PREFIXES",
    "GATE_RULES",
    "MODULE_DENIED",
    "PRIVILEGE_DENIED",
    "GateDecision",
    "RoutePrivilege",
    "denial_detail",
    "evaluate_gate",
    "evaluate_module_gate",
    "module_denial_detail",
    "is_engineering_path",
    "route_privilege",
]

# The contract code a gated endpoint returns when the matrix says no. It is
# distinct from AUTHORIZATION_DENIED, which the coarse role policy already owns,
# so the dialog can say "your profile lacks this privilege" instead of "you may
# not touch this project".
PRIVILEGE_DENIED = "PRIVILEGE_DENIED"

# The contract code for the other half of Chapter 8: the account may hold every
# privilege in the world, but if the Module Access tab does not tick the module
# it cannot enter the application (p. 60; G57535-02 p. 480, "mark the checkbox
# for P6 Professional. This enables the user to access the application").
MODULE_DENIED = "MODULE_ACCESS_DENIED"

ENGINEERING_MODULE = "engineering"

# Citation for the tab itself: the Administration Guide describes Module Access
# on p. 60, and the same instruction is committed inside the help at p. 480.
MODULE_HELP_PAGE = 60
MODULE_V26_PAGE = 480

# The Engineering environment, from the inside: everything the workbench reads
# or writes. ``/api/session``, ``/api/health`` and logout stay outside the list
# on purpose — an account that may not enter still has to be able to see who it
# is signed in as and to sign out.
ENGINEERING_PATH_PREFIXES: tuple[str, ...] = (
    "/api/projects/",
    "/api/shared-projects",
    "/api/organization",
    "/api/audit",
    "/api/v1/schedule/",
    "/api/v1/sync/",
    "/api/v2/workspace/",
)


def is_engineering_path(path: str) -> bool:
    """Whether this request belongs to the Engineering module's data plane."""

    clean = urlsplit(path).path
    if clean == "/api/projects":
        # The project list is the first Engineering call the shell makes; the
        # prefix above deliberately keeps its trailing slash so that
        # "/api/projects-archive" (not a route here) is not swept in.
        return True
    return any(clean.startswith(prefix) for prefix in ENGINEERING_PATH_PREFIXES)


_PROJECT_PREFIX = "/api/projects/"

# Route families that carry mutations beside the /p6 namespace on the project
# path; their privileges are still project-scope boxes of Chapter 8.
_BESIDE_P6 = frozenset({"risks", "documents", "thresholds"})

# The coarse grant an un-assigned account needs to keep working. Every guarded
# route writes, so project.write is the honest equivalent of the pre-matrix
# behaviour; the matrix takes over as soon as a profile is assigned.
BRIDGE_PERMISSION = Permission.PROJECT_WRITE


@dataclass(frozen=True)
class RoutePrivilege:
    """One guarded mutation route and the privilege that owns it."""

    key: str
    """Catalogue key, e.g. ``project.delete_activities``."""

    route: str
    """Human-readable route pattern, for the audit detail and the docs."""

    help_page: int
    """Page of G57530-01 Chapter 8 the privilege is defined on."""

    v26_page: int
    """Page of the committed G57535-02 PDF carrying the same definition."""

    @property
    def label(self) -> str:
        definition = PRIVILEGE_BY_KEY.get(self.key)
        return definition.label_en if definition is not None else self.key

    @property
    def scope(self) -> str:
        definition = PRIVILEGE_BY_KEY.get(self.key)
        return definition.scope if definition is not None else PROJECT_SCOPE

    def as_dict(self) -> dict[str, Any]:
        return {
            "privilege": self.key,
            "privilege_label": self.label,
            "scope": self.scope,
            "route": self.route,
            "help_document": "G57530-01",
            "help_page": self.help_page,
            "v26_help_document": "G57535-02",
            "v26_page": self.v26_page,
        }


@dataclass(frozen=True)
class _Rule:
    """Matcher for :class:`RoutePrivilege`; first matching rule wins."""

    namespace: str
    methods: frozenset[str]
    key: str
    route: str
    help_page: int
    v26_page: int
    suffix: str = ""
    """Path suffix that must be present, for the routes that split by action."""

    absent_suffix: str = ""
    """Path suffix that must be absent, so a more specific rule can win first."""


def _rule(
    namespace: str,
    methods: tuple[str, ...],
    key: str,
    route: str,
    *,
    suffix: str = "",
    absent_suffix: str = "",
) -> _Rule:
    definition = PRIVILEGE_BY_KEY[key]
    return _Rule(
        namespace=namespace,
        methods=frozenset(methods),
        key=key,
        route=route,
        help_page=definition.page,
        v26_page=_V26_PAGES[key],
        suffix=suffix,
        absent_suffix=absent_suffix,
    )


# Every v26_page below was read out of the committed G57535-02 text by locating
# the "<Label> option" heading and the page footer that closes it. The paired
# test re-derives each one, so a wrong number fails instead of rotting.
_V26_PAGES: dict[str, int] = {
    "project.add_edit_activities_except_relationships": 492,
    "project.delete_activities": 492,
    "project.add_edit_delete_activity_relationships": 492,
    "project.add_edit_delete_wbs_except_costs": 491,
    "project.add_edit_delete_issues": 488,
    "project.add_edit_delete_expenses": 491,
    "project.add_edit_delete_project_baselines": 488,
    "project.run_baseline_update": 490,
    "project.add_project_activity_codes": 490,
    "project.edit_project_activity_codes": 490,
    "project.add_edit_delete_project_level_layouts": 492,
    "project.edit_project_details_except_costs": 488,
    "global.add_resources": 482,
    "global.edit_resources": 482,
    "global.delete_resources": 482,
    "global.add_edit_delete_roles": 483,
    "global.add_edit_delete_cost_accounts": 482,
    "global.add_edit_delete_obs": 484,
    "global.add_edit_delete_user_defined_fields": 487,
    "global.add_edit_delete_financial_period_calendars": 487,
    "project.add_edit_delete_risks": 489,
    "project.add_edit_delete_documents": 489,
    "project.add_edit_delete_project_calendars": 488,
    # "Run Global Change option" heads the box on the page below the Project
    # Privilege Definitions heading, read out of the committed text.
    "project.run_global_change": 491,
    # "Edit Global Tracking Layouts option" (G57530-01 p.63) sits in the global
    # definitions block, read out of the committed text at p.483.
    "global.edit_global_tracking_layouts": 483,
    # "Level Resources option" heads the project box on the page after "Schedule
    # Projects option", read out of the committed text at p.489.
    "project.level_resources": 489,
}

WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")

GATE_RULES: tuple[_Rule, ...] = (
    # Admin > Project > Activities: F9-style edits, then the two delete paths.
    # p. 72 says Add/Edit Activities Except Relationships covers "all activity
    # information except relationships", and Delete Activities is its own box.
    _rule(
        "baselines",
        ("POST",),
        "project.run_baseline_update",
        "POST /api/projects/<id>/p6/baselines/<baseline>/update/{preview,compare,apply}",
        suffix="/update/",
    ),
    _rule(
        "baselines",
        ("POST",),
        "project.add_edit_delete_project_baselines",
        "POST /api/projects/<id>/p6/baselines (and /p6/baselines/capture)",
        absent_suffix="/update/",
    ),
    _rule(
        "activities",
        ("DELETE",),
        "project.delete_activities",
        "DELETE /api/projects/<id>/p6/activities/<activity>",
    ),
    _rule(
        "activities",
        ("POST", "PUT", "PATCH"),
        "project.add_edit_activities_except_relationships",
        "POST|PUT|PATCH /api/projects/<id>/p6/activities[/<activity>]",
    ),
    _rule(
        "activity-operations",
        ("POST",),
        "project.add_edit_activities_except_relationships",
        "POST /api/projects/<id>/p6/activity-operations",
    ),
    _rule(
        "relationships",
        WRITE_METHODS,
        "project.add_edit_delete_activity_relationships",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/relationships[...]",
    ),
    _rule(
        "wbs",
        WRITE_METHODS,
        "project.add_edit_delete_wbs_except_costs",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/wbs[...]",
    ),
    _rule(
        "issues",
        WRITE_METHODS,
        "project.add_edit_delete_issues",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/issues[...]",
    ),
    _rule(
        "expenses",
        WRITE_METHODS,
        "project.add_edit_delete_expenses",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/expenses[...]",
    ),
    _rule(
        "codes",
        ("POST", "PUT", "PATCH", "DELETE"),
        "project.add_project_activity_codes",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/codes[...]",
    ),
    _rule(
        "code-assignments",
        ("POST", "DELETE"),
        "project.edit_project_activity_codes",
        "POST|DELETE /api/projects/<id>/p6/code-assignments",
    ),
    _rule(
        "layouts",
        ("POST", "PUT", "PATCH", "DELETE"),
        "project.add_edit_delete_project_level_layouts",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/layouts[...]",
    ),
    # Global-scope privileges reached through a project window: the reference
    # product keeps these records tenant-wide, so their boxes live in the
    # global catalogue (pp. 62-66) even though the request is project-scoped.
    _rule(
        "resources",
        ("POST",),
        "global.add_resources",
        "POST /api/projects/<id>/p6/resources[...]",
    ),
    _rule(
        "resources",
        ("PUT", "PATCH"),
        "global.edit_resources",
        "PUT|PATCH /api/projects/<id>/p6/resources[...]",
    ),
    _rule(
        "resources",
        ("DELETE",),
        "global.delete_resources",
        "DELETE /api/projects/<id>/p6/resources[...]",
    ),
    _rule(
        "roles",
        WRITE_METHODS,
        "global.add_edit_delete_roles",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/roles[...]",
    ),
    _rule(
        "cost-accounts",
        WRITE_METHODS,
        "global.add_edit_delete_cost_accounts",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/cost-accounts[...]",
    ),
    _rule(
        "obs-nodes",
        WRITE_METHODS,
        "global.add_edit_delete_obs",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/obs-nodes[...]",
    ),
    _rule(
        "udfs",
        ("POST", "PUT", "PATCH", "DELETE"),
        "global.add_edit_delete_user_defined_fields",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/udfs[...]",
    ),
    # Families that sit beside /p6 on the project path. The guide's boxes name
    # the same operation set CUBI's routes expose: risks (p. 68), thresholds as
    # part of "…thresholds and issues" (p. 68), work products and documents
    # (p. 69).
    _rule(
        "risks",
        WRITE_METHODS,
        "project.add_edit_delete_risks",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/risks[...]",
    ),
    _rule(
        "thresholds",
        WRITE_METHODS,
        "project.add_edit_delete_issues",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/thresholds[...]",
    ),
    _rule(
        "documents",
        WRITE_METHODS,
        "project.add_edit_delete_documents",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/documents[...]",
    ),
    # Under /p6: calendars assigned to projects (p. 68) and the financial-period
    # register, whose box lives in the global catalogue (p. 67) even though the
    # route is project-scoped — the same pattern as resources and roles above.
    _rule(
        "calendars",
        WRITE_METHODS,
        "project.add_edit_delete_project_calendars",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/calendars[...]",
    ),
    _rule(
        "financial-periods",
        ("POST",),
        "global.add_edit_delete_financial_period_calendars",
        "POST /api/projects/<id>/p6/financial-periods",
    ),
    # Admin > Project > Global Change (G57530-01 p. 71, G57535-02 p. 491): the
    # box says "run Global Change to update activity detail information", which
    # is what both the preview and the apply of p6-global-change-api.v1 do --
    # the preview is refused by the same box because it evaluates a plan against
    # the project's activities. A stored run is never mutated or deleted, so the
    # write methods on /<run_id> are refused by the route itself.
    _rule(
        "global-changes",
        WRITE_METHODS,
        "project.run_global_change",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/global-changes[/…]",
    ),
    # Admin > Global > Layouts & Filters: "Edit Global Tracking Layouts option …
    # create, modify, and remove global tracking layouts" (G57530-01 p.63,
    # G57535-02 p.483). Tracking layouts are not project data in the reference
    # product, so the register's writes fall in the global box while the route
    # stays project-scoped -- the resources/roles pattern above.
    _rule(
        "tracking-layouts",
        WRITE_METHODS,
        "global.edit_global_tracking_layouts",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/tracking-layouts[/…]",
    ),
    # "Level Resources option … determines whether the profile will enable users to
    # level resources" (G57530-01 p.69, committed inside G57535-02 Ch.12 at p.489).
    # The leveling log has no client-facing write -- rows come from the evaluation seam
    # -- so the rule's job is to answer an attempt to write leveling history with the
    # same box that decides whether the user may level resources at all, before the
    # register's own immutability refusal gets a turn.
    _rule(
        "leveling-log",
        WRITE_METHODS,
        "project.level_resources",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/leveling-log[/…]",
    ),
)


@dataclass(frozen=True)
class GateDecision:
    """What the matrix said about one request."""

    allowed: bool
    reason: str
    route: RoutePrivilege | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "privilege": self.route.key if self.route else None,
        }


def route_privilege(
    method: str, path: str, body: bytes = b"", project_id: str = ""
) -> RoutePrivilege | None:
    """The privilege that owns this mutation, or ``None`` when unguarded.

    ``project_id`` lets a caller that already resolved the scope skip the
    parse; the path is authoritative when it is empty.
    """

    verb = (method or "").upper()
    split = urlsplit(path)
    segments = [segment for segment in split.path.split("/") if segment]
    if segments[:2] != ["api", "projects"]:
        return None
    if not project_id:
        project_id = segments[2] if len(segments) > 2 else ""
    if not project_id:
        return None
    if len(segments) == 3 and verb == "PATCH":
        # PATCH /api/projects/<id> is Project Details (p. 68).
        return RoutePrivilege(
            key="project.edit_project_details_except_costs",
            route="PATCH /api/projects/<id>",
            help_page=PRIVILEGE_BY_KEY["project.edit_project_details_except_costs"].page,
            v26_page=_V26_PAGES["project.edit_project_details_except_costs"],
        )
    if len(segments) <= 3:
        return None
    root = segments[3]
    if root == "p6":
        if len(segments) <= 4:
            return None
        namespace = segments[4]
        rest = segments[5:]
    elif root in _BESIDE_P6:
        namespace = root
        rest = segments[4:]
    else:
        return None
    suffix = "/" + "/".join(rest) if rest else ""
    for rule in GATE_RULES:
        if rule.namespace != namespace or verb not in rule.methods:
            continue
        if rule.suffix and rule.suffix not in suffix:
            continue
        if rule.absent_suffix and rule.absent_suffix in suffix:
            continue
        key = rule.key
        if namespace == "activity-operations":
            # The journal carries create/update/delete/move under one route, and
            # the guide gives Delete Activities its own box (p. 72), so the
            # operation decides which box applies.
            if _operation_is_delete(body):
                key = "project.delete_activities"
        return RoutePrivilege(
            key=key, route=rule.route,
            help_page=PRIVILEGE_BY_KEY[key].page, v26_page=_V26_PAGES[key],
        )
    return None


def _operation_is_delete(body: bytes) -> bool:
    if not body:
        return False
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    operation = payload.get("operation")
    if isinstance(operation, list):
        return any(str(item).strip().lower() == "delete" for item in operation)
    return str(operation or "").strip().lower() == "delete"


def evaluate_gate(
    *,
    route: RoutePrivilege,
    target: TargetUser,
    project_id: str,
    service: Any,
    coarse_allowed: bool,
) -> GateDecision:
    """Apply Chapter 8's precedence to one request.

    1. the platform owner passes every gate (the invariants Unit A/B shipped for
       the Administration window: nothing stored here can subtract the owner's
       access);
    2. without a security-profile store there is no matrix to consult, so the
       coarse policy answer stands;
    3. the assigned profiles decide, through
       :meth:`construction_pm.security_profiles.SecurityProfileService.can`,
       which already resolves superuser profiles, ``implies`` closure and the
       project-profile requirement of p. 68/p. 77;
    4. an account that has never been assigned a profile keeps the coarse role
       answer, so switching the matrix on cannot lock out a legacy
       administrator who could already reach the command. The bridge disappears
       the moment any profile is assigned — assigning "Read Only" then really
       takes the command away.
    """

    if target.is_platform_owner:
        return GateDecision(True, "platform-owner", route)
    if service is None:
        return GateDecision(coarse_allowed, "no-profile-store", route)
    if service.can(target, route.key, project_id if route.scope == PROJECT_SCOPE else ""):
        return GateDecision(True, "profile-granted", route)
    assigned = bool(
        service.assigned_profile_ids(target, GLOBAL_SCOPE)
        or service.assigned_profile_ids(target, PROJECT_SCOPE, project_id)
    )
    if not assigned:
        return GateDecision(coarse_allowed, "legacy-role-bridge", route)
    return GateDecision(False, "profile-denied", route)


def denial_detail(decision: GateDecision) -> Mapping[str, Any]:
    """What the client is told when the matrix refuses the command."""

    if decision.route is None:
        return {"reason": decision.reason}
    detail = dict(decision.route.as_dict())
    detail["reason"] = decision.reason
    return detail


_MODULE_BY_KEY = {module.key: module for module in MODULES}


def evaluate_module_gate(
    *,
    module_key: str,
    target: TargetUser,
    service: Any,
) -> GateDecision:
    """Whether the account may enter the module at all (p. 60, p. 480).

    The same precedence the profile matrix uses, with the module's own answer:

    1. the platform owner always enters — the owner's own environment cannot be
       restricted by a row this surface writes (Invariant 1);
    2. without a profile store there is no Module Access tab, so nothing is
       enforced;
    3. an account the tab has never touched keeps the behaviour it had before
       the tab existed. Seated identities and every account that signed up
       belong here; only Admin > Users writes explicit rows, so this cannot
       turn an existing login into a refusal by accident;
    4. after that the checkbox is the answer: ticked enters, cleared does not.

    Unlike :func:`evaluate_gate` this says nothing about individual commands — a
    granted module still has to pass the privilege matrix.
    """

    if target.is_platform_owner:
        return GateDecision(True, "platform-owner", None)
    if service is None:
        return GateDecision(True, "no-profile-store", None)
    stored = service.stored_module_access(target)
    if module_key not in stored:
        return GateDecision(True, "legacy-module-bridge", None)
    if stored[module_key]:
        return GateDecision(True, "module-granted", None)
    return GateDecision(False, "module-denied", None)


def module_denial_detail(
    module_key: str, decision: GateDecision | None = None
) -> dict[str, Any]:
    """What the client is told when the module checkbox refuses the account."""

    module = _MODULE_BY_KEY.get(module_key)
    detail: dict[str, Any] = {
        "module": module_key,
        "module_label": module.label_en if module is not None else module_key,
        "route": module.route if module is not None else "",
        "help_document": "G57530-01",
        "help_page": MODULE_HELP_PAGE,
        "v26_help_document": "G57535-02",
        "v26_page": MODULE_V26_PAGE,
    }
    if decision is not None:
        detail["reason"] = decision.reason
    return detail
