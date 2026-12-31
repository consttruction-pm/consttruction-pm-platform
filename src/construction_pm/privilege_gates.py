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
* pp. 61-67: the 55 global privileges; pp. 68-72: the 44 project privileges.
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

* ``GATE_RULES`` gates mutation routes only, with the one exception the guide
  creates itself: chapter 10 (p. 84) makes a *read* depend on project access - "The
  EPS-level activity codes that a user has access to is based on their project
  access", committed again at G57535-02 p. 503 - so the activity-code dictionary is
  governed by ``project_access_route`` and :func:`evaluate_project_access_gate`.
  Every other read stays under the coarse ``project.read``/``form.read`` policy,
  because Chapter 8's privilege list describes what a user may *change* and no page
  of it speaks about those routes.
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
    MODULE_KEYS,
    PRIVILEGE_BY_KEY,
    PROJECT_SCOPE,
)
from .security_profiles import TargetUser

__all__ = [
    "ENGINEERING_MODULE",
    "ENGINEERING_PATH_PREFIXES",
    "GATE_RULES",
    "MODULE_DENIED",
    "MODULE_UNLISTED",
    "PRIVILEGE_DENIED",
    "GateDecision",
    "RoutePrivilege",
    "denial_detail",
    "evaluate_gate",
    "evaluate_module_gate",
    "module_denial_detail",
    "PROJECT_ACCESS_KEY",
    "PROJECT_ACCESS_LABEL",
    "PROJECT_ACCESS_HELP_PAGE",
    "PROJECT_ACCESS_V26_PAGE",
    "project_access_route",
    "evaluate_project_access_gate",
    "is_engineering_path",
    "route_privilege",
    "matrix_role_tokens",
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

# The reason the module gate answers for a key the Module Access tab does not
# list. The tab is a closed set of checkboxes (G57530-01 p. 60; G57535-02 p. 480
# "mark the checkbox for P6 Professional. This enables the user to access the
# application"), so a key outside it has no checkbox that could ever enable it —
# and the store already says so on the write side:
# :meth:`SecurityProfileService.set_module_access` raises ``MODULE_UNKNOWN``
# (security_profiles.py:1590) and Admin > Users answers the same code
# (user_directory.py:868, :1078). Refusing here is the read half of that rule,
# not a new policy: the legacy bridge below exists for accounts with no rows for
# the modules the tab *does* write.
MODULE_UNLISTED = "module-unknown"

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
    # Cross-project reads that belong to the /p6 namespace but not to one project id —
    # today the Issue Navigator. They sit inside the environment just like the
    # /api/projects/{id}/p6/... registers they aggregate.
    "/api/p6/",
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
# path; their privileges are still project-scope boxes of Chapter 8. The external-
# application dictionary is beside /p6 too, but its box is decided per path segment
# (Ch.14 gives it a global and a project owner), so only the write methods of that
# family are swept in here and the scope split happens in :func:`route_privilege`.
_BESIDE_P6 = frozenset({"risks", "documents", "thresholds", "external-applications"})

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

    label_override: str = ""
    """Name for a gate the catalogue has no box for, such as project access."""

    @property
    def label(self) -> str:
        if self.label_override:
            return self.label_override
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
    # "Delete Projects option … Determines whether the profile will enable users to
    # delete, cut, and paste projects within the EPS node", read out of the committed
    # text on the same page as "Add Projects option" (footer "Page 34 of 49", which is
    # PDF p.488 of the committed engineering-v26 corpus; the sentence is
    # pages.txt:26363). Chapter 8's matching box is p.68.
    "project.delete_projects": 488,
    "global.add_resources": 482,
    "global.edit_resources": 482,
    "global.delete_resources": 482,
    "global.add_edit_delete_roles": 483,
    # The three Global Activity Codes boxes are consecutive in the committed global
    # definitions block: "Add Global Activity Codes option … create global activity codes and
    # code values data. This privilege also selects the 'Edit Global Activity Codes' global
    # privilege" (pages.txt:26114, footer "Page 29 of 49"), with Edit at :26110 and Delete at
    # :26117 on the same page. Chapter 12's own box list is p.63, which is the help_page the
    # catalogue already carries for all three ids.
    "global.add_global_activity_codes": 483,
    "global.edit_global_activity_codes": 483,
    "global.delete_global_activity_codes": 483,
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
    # "Edit Global Change Definitions option … create, modify, and remove Global
    # Change specifications available to all users in P6 Professional" (G57530-01
    # p.61) heads the box inside the Global Privilege Definitions block, a quarter
    # of the way down the committed page (footer "Page 28 of 49").
    "global.edit_global_change_definitions": 482,
    # "Edit Global Tracking Layouts option" (G57530-01 p.63) sits in the global
    # definitions block, read out of the committed text at p.483.
    "global.edit_global_tracking_layouts": 483,
    # "Level Resources option" heads the project box on the page after "Schedule
    # Projects option", read out of the committed text at p.489.
    "project.level_resources": 489,
    # "Summarize Projects option … determines whether the profile will enable users to
    # summarize data for all projects in the EPS" heads the project box on the page that
    # carries "Add Projects option", read out of the committed text at p.488 (footer
    # "Page 34 of 49").
    "project.summarize_projects": 488,
    # "Apply Actuals option … Determines whether the profile will enable users to apply
    # actuals to activities in a project", read out of the same committed chunk, right
    # below the Level Resources box (footer "Page 35 of 49").
    "project.apply_actuals": 489,
    # "Edit Future Periods option … enter, modify, and delete future period assignment
    # values in the Planned Units and Remaining (Early) Units fields of the Resource
    # Usage Spreadsheet using P6 Professional", read out of the same committed chunk
    # alongside "Add/Edit Activities Except Relationships" (footer "Page 38 of 49").
    "project.edit_future_periods": 492,
    # Ch.12's definitions block carries the two boxes Ch.14's Tools windows are built
    # from. p.485: "Administer Global External Applications option … enable users to
    # create, modify, and remove entries in the list of global external applications in
    # P6 Professional". p.489: "Administer Project External Applications option … enable
    # users to modify entries in the External Applications feature in P6 Professional" --
    # narrower wording than the global box, which the register documents as divergence
    # D3 rather than answering by inventing a third box. Both labels are re-read from the
    # committed text by the paired test.
    "global.administer_global_external_applications": 485,
    "project.administer_project_external_applications": 489,
    # TOOLS-004: the same Ch.12 page carries the third Tools window's box. p.485 (footer
    # "Page 31 of 49"): "Administer Job Services option Determines whether the profile will
    # enable users to set up the Apply Actuals, Batch Reports, Export, Schedule, and Summarize
    # services to run at specific time intervals using the Job Service." The label is re-read
    # from the committed text by the paired test.
    "global.administer_job_services": 485,
    # PUB-001: Tools > Publish > Project Web Site spends the project box the catalogue already
    # carries - "Publish Project Web site option" (G57535-02 Ch.12, PDF p.491, footer "Page 37
    # of 49"; G57530-01 p.71). The label is re-read from the committed text by the paired test.
    "project.publish_project_website": 491,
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
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/codes[...]"
        " (scope_kind=GLOBAL with an activity subject_area falls to"
        " global.add/edit/delete_global_activity_codes)",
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
    # The Resource Usage Spreadsheet's future buckets (G57535-02 PDF pp. 226-249,
    # printed pp. 32-34 and 51-55 of 68). The 'Edit Future Periods' box is quoted at
    # PDF p. 492 as "enter, modify, and delete future period assignment values in
    # the Planned Units and Remaining (Early) Units fields of the Resource Usage
    # Spreadsheet", and the chapter repeats the requirement twice ("You must have
    # the 'Edit Future Periods' project privilege to enter or edit future
    # period data manually", PDF p. 247). All three verbs land on this one route family:
    # POST writes a bucket, PUT/PATCH edits it, DELETE removes it.
    _rule(
        "resource-assignment-periods",
        WRITE_METHODS,
        "project.edit_future_periods",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/resource-assignment-periods[...]",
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
    # The box owns every write in the Financial Periods dialog, not just the add
    # path: G57530-01 repeats "You must have the Add/Edit/Delete Financial Period
    # Calendars global privilege to add or edit data in the Financial Periods
    # dialog box" on pp. 55, 56 and 57, and p. 57 is the delete instruction.
    _rule(
        "calendars",
        WRITE_METHODS,
        "project.add_edit_delete_project_calendars",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/calendars[...]",
    ),
    _rule(
        "financial-periods",
        WRITE_METHODS,
        "global.add_edit_delete_financial_period_calendars",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/financial-periods[...]",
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
    # The saved-specification register of the same tool (G57535-02 Ch.11 pp.16-20,
    # chunks 439-443). One rule, two boxes: the guide gives this tool a run box and a
    # definitions box, and the difference between a specification that stays yours and
    # one that becomes everybody's is exactly what the global box is worded for —
    # "create, modify, and remove Global Change specifications available to all users"
    # (p.482). Which of the two owns a given write is decided by the document it
    # carries, in :func:`route_privilege`, the same way an activity-operations body
    # decides between its own two boxes.
    _rule(
        "global-change-definitions",
        WRITE_METHODS,
        "project.run_global_change",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/global-change-definitions[/…]"
        " (available_to=all-users falls to global.edit_global_change_definitions)",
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
    # Help v26 Ch.13 gives the remote-project exchange no box of its own, and G57530-01 has none
    # either, so Finish is gated by the box that owns the rows it moves: the project's own details
    # for a check-out, and the activity boxes for a check-in. A *replace* check-in costs Delete
    # Activities because p.3 says that option exists "to delete the existing project and replace it
    # with the project checked in from the XML file" -- the same reasoning that gives the activity
    # journal its own delete box above.
    _rule(
        "remote-exchange",
        WRITE_METHODS,
        "project.edit_project_details_except_costs",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/remote-exchange[/…]",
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
    # "Summarize Projects option … determines whether the profile will enable users to
    # summarize data for all projects in the EPS" (G57530-01 p.68, committed inside
    # G57535-02 Ch.12 at p.488). Tools > Summarize writes the summary register for the
    # projects in scope, so its run answers to that box before the register's own
    # compare-and-set gets a turn -- the same shape as the leveling-log rule above.
    _rule(
        "summarize",
        WRITE_METHODS,
        "project.summarize_projects",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/summarize[/…]",
    ),
    # PRO-002: Tools > Apply Actuals is the only place the data date moves through this
    # family, and it writes activity rows. Both POSTs (plan and run) answer to the same
    # box, so a profile without "Apply Actuals" cannot even preview a plan it may not
    # apply; the dialog's reads stay on the ordinary project read.
    _rule(
        "apply-actuals",
        WRITE_METHODS,
        "project.apply_actuals",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/apply-actuals[/…]",
    ),
    # PRO-001: Tools > Update Progress is the other place the data date moves, and it writes
    # the same activity rows G57530-01 describes ("apply actuals to activities in a project").
    # The reference product's Admin > Project matrix names no separate "Update Progress" box,
    # so no privilege is invented here: both POSTs answer to the box that owns bulk actuals,
    # and the dialog's reads stay on the ordinary project read.
    _rule(
        "update-progress",
        WRITE_METHODS,
        "project.apply_actuals",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/update-progress[/…]",
    ),
    # TOOLS-003: Tools > Launching External Applications (Ch.11) is a dictionary with two
    # owners (Ch.14), so one route family answers to two boxes. The declared key is the
    # global one -- p.485 owns the tenant-wide list -- and :func:`route_privilege` falls to
    # the project box, p.489, when the path's first segment is exactly "project". The menu
    # and the resolve payload are reads, so they stay on the coarse policy: Ch.11 lets any
    # user launch a tool the administrator defined for them.
    _rule(
        "external-applications",
        WRITE_METHODS,
        "global.administer_global_external_applications",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/external-applications[/…] "
        "(/project/… falls to project.administer_project_external_applications)",
    ),
    # TOOLS-006: Tools > Top Down Estimation names its own box in the reference product's
    # procedure -- "To apply top-down estimations to a project, you must have the "Add/Edit
    # Activities Except Relationships" privilege, which is set in the Security Profiles dialog
    # box." (G57535-02 Ch.11, printed "Page 29 of 31"). Applying an estimate writes remaining
    # units onto activity resource assignments, which is the same writing that box governs for
    # the activity rows (the two "activities" rules above), so weights, Save As and Apply all
    # answer to it. The window's reads stay on the ordinary project read: Ch.11 gates the apply,
    # not the browsing.
    _rule(
        "top-down-estimation",
        WRITE_METHODS,
        "project.add_edit_activities_except_relationships",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/top-down-estimation[/…]",
    ),
    # PCT-001: Tools > Approvals > Status Updates names no box of its own. Ch.11 says only "If
    # they have the appropriate OBS privileges, reviewers can process those updates in P6
    # Professional" (G57535-02 Ch.11), and the one action that writes project data is Approve --
    # "Applies the data from the selected status updates to the associated activities" (Status
    # Updates dialog, printed "Page 168 of 187"). That is the same writing "Add/Edit Activities
    # Except Relationships" governs for activity rows, and it is the box TOOLS-006 read for the
    # estimation apply (G57535-02 Ch.11, printed "Page 29 of 31"), so the window answers to it
    # whole: Hold, Remove Hold, Reject and Override are taken from the same selected cards in the
    # same dialog, and a reviewer who could approve but not hold would be unable to use the
    # dialog as documented. Discussion posts and Send Email are the same card's review trail. The
    # window's reads (cards, project list, details) stay on the ordinary project read, as Ch.11
    # gates the processing rather than the browsing.
    _rule(
        "status-update",
        WRITE_METHODS,
        "project.add_edit_activities_except_relationships",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/status-update[/…]",
    ),
    # TOOLS-004: Tools > Job Services is the one Tools window whose privilege box Ch.12 names for
    # the window itself -- "Administer Job Services option … Determines whether the profile will
    # enable users to set up the Apply Actuals, Batch Reports, Export, Schedule, and Summarize
    # services to run at specific time intervals using the Job Service" (G57535-02 Ch.12, PDF
    # p.485, footer "Page 31 of 49"), and Ch.14 states the same precondition in its own words:
    # "using the Job Services feature requires the appropriate level of security". Adding,
    # editing, assigning or deleting a job, and Run Now, are all that setup, so the whole write
    # family answers to the global box -- it is global because the dictionary is the tenant's, not
    # the open project's. The dialog's reads stay on the ordinary project read, as in every other
    # Tools window here.
    _rule(
        "job-services",
        WRITE_METHODS,
        "global.administer_job_services",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/job-services[/…]",
    ),
    # PUB-001: Tools > Publish > Project Web Site. The project privilege catalogue already
    # carries the box - "Publish Project Web site" (G57530-01 p.71; G57535-02 Ch.12 PDF p.491
    # "Publish Project Web site option") - and nothing consumed it before this family. Schemes
    # and publications are both written through this namespace, so saving, deleting or
    # publishing a scheme answers to the same box; reads stay on the ordinary project read.
    _rule(
        "project-websites",
        WRITE_METHODS,
        "project.publish_project_website",
        "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/project-websites[/…]",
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
    if len(segments) == 3 and verb == "DELETE":
        # SC-41: "Delete Projects option - Determines whether the profile will enable
        # users to delete, cut, and paste projects within the EPS node"
        # (engineering-v26 pages.txt:26363, printed footer "Page 34 of 49", PDF p.488;
        # Chapter 8's box is p.68). The catalogue carried this box with no route standing
        # on it until the project delete path existed; DELETE /api/projects/<id> is that
        # route, so the box is now the thing that decides.
        return RoutePrivilege(
            key="project.delete_projects",
            route="DELETE /api/projects/<id>",
            help_page=PRIVILEGE_BY_KEY["project.delete_projects"].page,
            v26_page=_V26_PAGES["project.delete_projects"],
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
        key = path_diversion(namespace, verb, suffix, rule.key)
        if namespace == "activity-operations":
            # The journal carries create/update/delete/move under one route, and
            # the guide gives Delete Activities its own box (p. 72), so the
            # operation decides which box applies.
            if _operation_is_delete(body):
                key = "project.delete_activities"
        if namespace == "remote-exchange":
            # The wizard carries four procedures under one namespace, and Ch.13 gives them no box of
            # their own, so the direction and the option decide which box is spent. A check-out only
            # reads the project and takes its lease; a check-in rewrites activities, and the replace
            # option deletes rows the file does not carry.
            direction = _exchange_direction(body)
            if direction == "check-in":
                key = (
                    "project.delete_activities"
                    if _exchange_replaces(body)
                    else "project.add_edit_activities_except_relationships"
                )
        if namespace == "external-applications":
            # Chapter 14 gives the dictionary two administrators, so the path decides which
            # box a write spends. The segment has to *be* "project", not merely start with
            # it: Ch.11 lets the administrator name a tool anything ("Each node must have a
            # unique name"), so a global entry called project-sync still belongs to p.485.
            if rest and rest[0] == "project":
                key = "project.administer_project_external_applications"
        if namespace == "codes":
            # Help pp.145-148 put "Create global activity codes" and "Create global activity
            # code values" under Enterprise > Activity Codes, and Ch.12 gives that window three
            # boxes of its own (p.63, committed text at pages.txt:26110-26117 under the footer
            # "Page 29 of 49"): Add, Edit and Delete Global Activity Codes. The route stays
            # project-shaped for the reason written at privilege_gates.py:425-427, so the
            # record's own fields decide which family answers the write, and a row that is not a
            # Global *activity* code keeps project.add_project_activity_codes above untouched.
            if _requests_global_activity_code(body):
                key = _GLOBAL_CODE_BOXES[verb]
        if namespace == "global-change-definitions":
            # A specification the caller keeps to themselves is exercised by the run
            # box (p.491) alone; one published to everybody is what the global box is
            # worded for (p.482: "specifications available to all users"). Only the two
            # shapes that store an audience are read for it — a create and a document
            # replace — so a run-plan or copy body that merely mentions the field
            # cannot borrow a box it is not asking for. The availability path always
            # costs the definitions box: all it does is change an audience. A DELETE
            # carries no audience at all, so the register checks the row it is about to
            # destroy and asks for the same box that way.
            stores_an_audience = (verb == "POST" and not suffix) or verb in {"PUT", "PATCH"}
            if "/availability" in suffix or (
                stores_an_audience and _requests_all_users(body)
            ):
                key = "global.edit_global_change_definitions"
        return RoutePrivilege(
            key=key, route=rule.route,
            help_page=PRIVILEGE_BY_KEY[key].page, v26_page=_V26_PAGES[key],
        )
    return None


def _exchange_direction(body: bytes) -> str:
    """``"check-out"`` or ``"check-in"`` for a remote-exchange document, else ``""``.

    Reads one field and nothing else, like the two helpers beside it: a body this gate cannot parse
    is not a request to move project data, and the wizard refuses it for its own reasons.
    """

    procedure = _exchange_field(body, "procedure")
    if "check-out" in procedure:
        return "check-out"
    if "check-in" in procedure:
        return "check-in"
    return ""


def _exchange_replaces(body: bytes) -> bool:
    """Whether the check-in document asks for p.3's "Replace Existing Project" rule."""

    return _exchange_field(body, "import_action") in {"replace-existing", "replace existing"}


def _exchange_field(body: bytes, field: str) -> str:
    if not body:
        return ""
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, ValueError):
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get(field) or "").strip().lower()


# The verb a Global Activity Codes window uses, mapped to the box Ch.12 gives it. Only POST
# has a handler standing on it today - /p6/codes creates a definition - so the PUT/PATCH and
# DELETE entries are gate-level facts proven in pytest, not doors a client can walk through:
# the global edit/delete windows are ADM-004q's work, and rows 131/132/134/135 stay GAP until
# then. The mapping is a dict rather than an inline branch so that limitation is one list a
# reader can see, not four conditions.
_GLOBAL_CODE_BOXES = {
    "POST": "global.add_global_activity_codes",
    "PUT": "global.edit_global_activity_codes",
    "PATCH": "global.edit_global_activity_codes",
    "DELETE": "global.delete_global_activity_codes",
}


def _requests_global_activity_code(body: bytes) -> bool:
    """Whether this code definition asks to be a tenant-wide *activity* code.

    Reads the two fields that decide which box answers rather than the one that decides the
    tenancy. ``scope_kind`` says whether the row is the tenant's; ``subject_area`` says which of
    Chapter 12's five dictionary families it belongs to - Global Activity Codes on p.63, Project,
    Assignment, Resource and Role Codes on p.64. The route honours the tenancy for every family
    (D-731 §2), so a gate that asked on ``scope_kind`` alone would refuse a Global *resource*
    code for "Add Global Activity Codes": ``sp-resource-manager`` is seeded
    ``global.edit_resource_codes`` and holds no activity-code box at all
    (security_profiles.py:315), so the sentence would send the administrator to a box that
    governs a different dictionary. The p.64 families keep the route's project box here, which is
    what they were gated by before this unit and what their own booking has to change once their
    v26 pages are measured; an unreadable, absent or unrelated body is simply not a request to
    widen an activity code to the tenant, and the route refuses a malformed body for its own
    reasons before this answer matters.
    """

    if not body:
        return False
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    if str(payload.get("scope_kind") or "").strip().upper() != "GLOBAL":
        return False
    return str(payload.get("subject_area") or "").strip().upper() in ("", "ACTIVITY")


def _requests_all_users(body: bytes) -> bool:
    """Whether this Global Change specification document publishes itself to everybody.

    Reads the one field that decides which of the tool's two boxes applies, and reads
    nothing else: an unreadable or unrelated body is simply not a request to widen an
    audience, so it stays with the run box. The register refuses a malformed body for
    its own reasons before this answer matters.
    """

    if not body:
        return False
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    return str(payload.get("available_to") or "").strip().lower() in {
        "all-users",
        "all users",
        "allusers",
    }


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


# The coarse Engineering role tokens that stand for a granted command. Chapter 8
# writes boxes (pp. 61-73), and an application service asks a ``Permission``
# family when it runs one, so a caller that has just been granted a command needs
# the family that command belongs to: a project box needs ``PROJECT_WRITE``, which
# ``planner`` carries, and a global box - the administrator profiles of pp. 63 and
# 67 - needs the administration family, which ``project_admin`` carries. Both
# names are tokens ``default_role_permissions()`` already knows; nothing here
# invents a role, and the answer is only consulted while the matrix itself grants
# the command.
MATRIX_WRITE_ROLE = "planner"
MATRIX_ADMIN_ROLE = "project_admin"


def matrix_role_tokens(route: RoutePrivilege) -> frozenset[str]:
    """The coarse roles that stand for this command the matrix just granted.

    A profile that does not grant the command never reaches this: a caller asks
    after :func:`evaluate_gate` answered ``profile-granted``, and a route with no
    pair in ``GATE_RULES`` has no matrix answer to stand on either.
    """

    if route.scope == GLOBAL_SCOPE:
        return frozenset({MATRIX_ADMIN_ROLE})
    return frozenset({MATRIX_WRITE_ROLE})


# ----------------------------------------------------- chapter 10: access as read rule
#
# Everything above answers "may this account run this command?". Chapter 10 asks
# the other half: "does this account have access to this project at all?". Its
# first sentence is the rule - G57530-01 p. 84, "The EPS-level activity codes that
# a user has access to is based on their project access" - and the copy committed
# in the engineering help adds the two corroborations this gate needs. G57535-02
# p. 523 describes the dictionary as a *read* of the accessible EPS levels ("The
# list includes the EPS levels the user has access to use"), and p. 534 shows the
# same rows arriving through the Project Access list of the Users window
# ("Assign: Assigns the selected OBS element to the Project Access list"). p. 78's
# Note then decides what happens when there is no project profile: "a user cannot
# access project information without a project profile".
#
# CUBI has no EPS-level code dictionary and no Secure checkbox, so the half that
# chapter 10 can speak about today is this: the activity-code dictionary and the
# code-value assignments of a project are project information, and project
# information follows the assigned project profile.

PROJECT_ACCESS_KEY = "project.access"
PROJECT_ACCESS_LABEL = "Project access (project profile)"
PROJECT_ACCESS_HELP_PAGE = 84
PROJECT_ACCESS_V26_PAGE = 503

# The two read families the chapter names: the code dictionary and, through it,
# the values attached to activities. Writes keep their own boxes (pp. 70-71).
_CODE_READ_NAMESPACES = frozenset({"codes", "code-assignments"})


def project_access_route(
    method: str, path: str, *, project_id: str = ""
) -> RoutePrivilege | None:
    """The read route chapter 10 governs, or ``None`` for everything else.

    Deliberately narrow: a GET on the activity-code namespace only. An account
    that cannot reach the project still gets the route's own answer for every
    other read, because no page of chapter 10 speaks about those.
    """

    if (method or "").upper() != "GET":
        return None
    segments = [segment for segment in urlsplit(path).path.split("/") if segment]
    if segments[:2] != ["api", "projects"] or len(segments) < 5:
        return None
    if not project_id:
        project_id = segments[2]
    if not project_id:
        return None
    if segments[3] != "p6" or segments[4] not in _CODE_READ_NAMESPACES:
        return None
    return RoutePrivilege(
        key=PROJECT_ACCESS_KEY,
        route="GET /api/projects/<id>/p6/codes[/<code_id>] and /p6/code-assignments",
        help_page=PROJECT_ACCESS_HELP_PAGE,
        v26_page=PROJECT_ACCESS_V26_PAGE,
        label_override=PROJECT_ACCESS_LABEL,
    )


def evaluate_project_access_gate(
    *,
    route: RoutePrivilege,
    target: TargetUser,
    project_id: str,
    service: Any,
    coarse_allowed: bool,
) -> GateDecision:
    """Whether p. 84 lets this account read this project's code information.

    The same precedence :func:`evaluate_gate` applies to a command, because the
    guide gives the read and the write one authority - the assigned project
    profile:

    1. no profile store means there is no matrix to consult, so the coarse role
       answer stands;
    2. an account the Administration window has never assigned a profile to keeps
       the answer it had before this rule existed. The bridge is the same one
       chapter 8 ships for, and it disappears with the first row;
    3. after that :meth:`SecurityProfileService.project_access_for` answers, which
       already puts the platform owner first (D-44) and an Admin Superuser
       everywhere (pp. 78, 61) and otherwise asks the project's own element
       (p. 60).
    """

    if service is None:
        return GateDecision(coarse_allowed, "no-profile-store", route)
    if not service.has_assigned_profiles(target):
        return GateDecision(coarse_allowed, "legacy-profile-bridge", route)
    answer = service.project_access_for(target, project_id)
    return GateDecision(bool(answer["granted"]), str(answer["reason"]), route)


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
    2. the key has to be a module this product has. The Module Access tab is a
       closed list (``MODULE_KEYS``), nothing outside it can be ticked, and the
       store refuses to write a row for it, so there is no grant to discover and
       the answer is a refusal. Without this clause the bridge in (4) — which is
       meant for accounts the tab never spoke about — silently grants entry to
       any key a caller invents;
    3. without a profile store there is no Module Access tab, so nothing is
       enforced;
    4. an account the tab has never touched keeps the behaviour it had before
       the tab existed. Seated identities and every account that signed up
       belong here; only Admin > Users writes explicit rows, so this cannot
       turn an existing login into a refusal by accident;
    5. after that the checkbox is the answer: ticked enters, cleared does not.

    Unlike :func:`evaluate_gate` this says nothing about individual commands — a
    granted module still has to pass the privilege matrix.
    """

    if target.is_platform_owner:
        return GateDecision(True, "platform-owner", None)
    if module_key not in MODULE_KEYS:
        return GateDecision(False, MODULE_UNLISTED, None)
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


# One command whose path lands inside another family's rule, so the namespace alone names the wrong
# box. Kept as a table beside ``route_privilege`` instead of as an extra ``GATE_RULES`` entry because
# the deciding part is the *tail* of the path, not a namespace of its own: an ordered rule would have
# to be inserted among the activity rules, and every coordinate this module is cited by downstream
# would move with it.
_PATH_DIVERSIONS: tuple[tuple[str, str, str, str], ...] = (
    # Edit > Dissolve, committed at pages.txt:2077 (the ``Alt-E, O`` chord row) and
    # pages.txt:2920-2926 ("joins its predecessor and successor activities with a finish to start
    # relationship"), and pages.txt:11283-11333 (the rejoin rule, its worked example, and the
    # Retain lag preference). The command writes relationships and deletes a row in one
    # transaction. Its path shape is
    # ``/p6/activities/<activity>/dissolve``, which the activity rules above would otherwise charge
    # to ``project.add_edit_activities_except_relationships`` - and that box is worded to *exclude*
    # relationships (G57530-01 p. 72: "all activity information except relationships"), so a profile
    # that cannot add, edit or delete one link would still be able to dissolve rows across the
    # network. The relationships box (p. 71, "Add/Edit/Delete Activity Relationships") is what the
    # rejoin actually spends; the delete half is charged beside it by the route through
    # :func:`companion_privilege`, because ``route_privilege`` answers one key per request.
    ("activities", "POST", "/dissolve", "project.add_edit_delete_activity_relationships"),
)


def path_diversion(namespace: str, verb: str, suffix: str, mapped: str) -> str:
    """The box a path's tail decides, or ``mapped`` when the namespace already named it.

    The marker has to be the last segment rather than merely present: an activity id is a user's
    string (Help lets it carry anything, ``A 130/1`` is legal), and only a path that *ends* in the
    command is that command.
    """

    for space, wanted_verb, marker, box in _PATH_DIVERSIONS:
        if space == namespace and wanted_verb == verb and suffix.endswith(marker):
            return box
    return mapped


def companion_privilege(key: str, route: str) -> RoutePrivilege:
    """A second matrix box for a route that performs two governed acts in one command.

    ``GATE_RULES`` carries one key per route, and :func:`route_privilege` returns one
    :class:`RoutePrivilege`, because the matrix it mirrors has one box per command. A few commands
    here are not one act: a dissolve rejoins links *and* deletes the row, and the reference product
    gives each half its own checkbox (G57530-01 p. 72, both boxes; committed at G57535-02 pp.
    491-492). Such a route asks the table for the box it lands on and this function for the box the
    table cannot name, so both refusals carry the same shape, the same label lookup and the same
    pages an auditor would check.

    An unknown key raises ``KeyError`` here exactly as :func:`_rule` does, because a route asking for
    a box the catalogue has not read out of the guide is a defect to fix at the catalogue, not a
    request to refuse at runtime.
    """

    definition = PRIVILEGE_BY_KEY[key]
    return RoutePrivilege(
        key=key,
        route=route,
        help_page=definition.page,
        v26_page=_V26_PAGES[key],
    )
