"""The Project Checker service (TOOLS-001): read the stored data, run the checks, keep the report.

Three things happen here and none of them is a write to the project:

* **The selection.** Help index 453 opens the dialog on "the list of available projects". The list
  is the deployment's own project registry, so a project the tenant does not have cannot be
  checked by naming it, and the anchored project is always in the answer.
* **The run.** :func:`construction_pm.project_checker.build_report` executes the selected checks
  over the connection the deployment composed this service with -- SQLite in preview and the
  connector, PostgreSQL behind the request-scoped proxy -- and this module stamps the document with
  an identity before it is stored.
* **The register.** Every finished run is stored once and read back without re-running anything,
  because the whole point of a health report is that it outlives the data it found.

The contract's vocabularies, the divergences this build takes, and the checks with their SQL are
answered here rather than in the client, so a reader can see which rule the product applied.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence

from .backend_p0.models import BackendScope
from .project_checker import (
    CHECKS,
    CHECK_GROUPS,
    CONTRACT_VERSION,
    GROUP_LABELS,
    SEVERITY_LABELS,
    ProjectCheckerRefusal,
    build_report,
    summarise,
)
from .project_checker_persistence import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    ProjectCheckerPersistenceError,
)
from .project_checker_report import render_report_html
from .project_checker_sql import dialect_of, list_tables, render_statement

RUN_ID_PREFIX = "pc-"
PROJECT_REGISTRY_TABLE = "project_lifecycle_projects"
ACTIVITY_TABLE = "activity_master"

#: Every clause of Ch.11 this build cannot answer exactly as the reference product does, with
#: **both** choices written down and their real cost. None of them is a decision: the owner picks,
#: and until then the matrix row stays open (charter rule 1 — no documented Help capability is
#: removed, simplified or left incomplete by an implementation choice made here).
OPEN_DECISIONS: tuple[dict[str, str], ...] = (
    {
        "topic": "report medium",
        "clause": "Help index 454 saves the report as ProjectCheckReport.html in the Documents "
        "folder of the machine that ran the report, from a Report section that names the location.",
        "implemented_today": "The same HTML document is served at runs/<id>/report.html and named "
        "the same way; nothing is written to a filesystem path.",
        "option_a_implement": "Add a Save Report To field, write the rendered document to that "
        "directory, and refuse anything outside an allow-list.",
        "option_a_cost": "About 70 lines across the service and the router plus a path-handling "
        "review and 4 tests; the deployment needs a writable reports directory per tenant.",
        "option_b_diverge": "Keep serving the document from the deployment.",
        "option_b_consequence": "No file appears in a Documents folder, so a reader used to the "
        "reference product's artifact has to save the served page instead.",
    },
    {
        "topic": "primary resource",
        "clause": "Help index 453: 'if an activity has resources assigned one of them must be "
        "assigned as the primary resource'.",
        "implemented_today": "BR-07 reports every assigned activity whose assignments carry no "
        "primary marker at severity 4, and no column stores a primary marker today "
        "(resource_assignments has none; p6_field_registry.py only defines the display field).",
        "option_a_implement": "Add an is_primary column to resource_assignments, a toggle in the "
        "Resources tab of Activity Details, and the write path through the resource family.",
        "option_a_cost": "One schema migration plus resources persistence and API changes, a cell "
        "in workspace-activity-details.ts, and tests across the resource family; PRO-002's period "
        "arithmetic is unaffected because the marker is not a quantity.",
        "option_b_diverge": "Leave the marker unmodelled and keep BR-07 reporting every assigned "
        "activity.",
        "option_b_consequence": "The Help rule can never be satisfied, so the report's severity 4 "
        "row is permanent noise rather than a finding a user can clear.",
    },
    {
        "topic": "duplicate identifiers",
        "clause": "Help index 453: unique keys 'prevent there being two activities with the same ID "
        "in the same project, or two projects with the same ID'.",
        "implemented_today": "UK-01 and UK-02 run and report zero, because the shipped primary keys "
        "make both states unrepresentable in SQLite.",
        "option_a_implement": "Drop the primary keys to unique indexes that permit duplicates and "
        "let the checker find them.",
        "option_a_cost": "Every repository that updates activity_master or the project registry by "
        "primary key, the revision compare-and-set paths, and the seeded fixtures; this is a data "
        "model change well outside one unit and would put stored rows in a state the writers cannot "
        "address.",
        "option_b_diverge": "Keep the keys and keep the two checks as honest zero-finding checks.",
        "option_b_consequence": "Two of the five unique-key examples in Help can never fire here; "
        "the three that can (duplicate WBS code, duplicate resource code, two WBS parents) still do.",
    },
    {
        "topic": "enable project checker",
        "clause": "Ch.14 printed page 49 of 187 (corpus index 570) lists an 'Enable Project Checker' "
        "option in the "
        "Database Configuration dialog box, beside the Microsoft SQL Server settings, and index 453 "
        "repeats it as a tip.",
        "implemented_today": "Nothing: this deployment configures no database alias, so there is no "
        "dialog to carry the option.",
        "option_a_implement": "Model the option as an administrative preference in the Administration "
        "family and hide the Tools menu entry when it is off.",
        "option_a_cost": "A preference row, an Admin dialog cell and a menu visibility rule in the "
        "desktop shell; the Administration line owns that persistence, so it belongs to ADM-004 and "
        "needs a row there rather than one here.",
        "option_b_diverge": "Leave the option out while the deployment is SQLite.",
        "option_b_consequence": "An operator who wants the tool unavailable has no switch to turn.",
    },
    {
        "topic": "superuser access",
        "clause": "Help index 453: on Oracle, MS SQL Server or Cloud Connect only Admin Superuser or "
        "Project Superuser may reach the tool, and 'If P6 Professional is using SQLite, any user can "
        "access the Project Checker.'",
        "implemented_today": "The SQLite sentence: the run is answered on the project read, because "
        "the tool writes nothing to the project.",
        "option_a_implement": "Gate the run to a superuser role for any backend that is not SQLite.",
        "option_a_cost": "Blocked on the backend itself: no Oracle or MS SQL deployment exists here, "
        "so the branch would be untestable; it needs the Enterprise connector line, not this unit.",
        "option_b_diverge": "Keep the single SQLite rule.",
        "option_b_consequence": "If this product later runs against Oracle or MS SQL, any reader "
        "could run the checker, which Help forbids.",
    },
    {
        "topic": "report file name",
        "clause": "Help index 454 states 'append the date and time in reverse notation' and its "
        "example reads ProjectCheckReport202304017093042.html for 9:30:42 on April 17th 2023 — the "
        "example repeats the day, which the stated rule does not.",
        "implemented_today": "The stated rule: the 14-digit form 20261210093042.",
        "option_a_implement": "Reproduce the printed example byte for byte, including the repeated "
        "day.",
        "option_a_cost": "One line in report_file_name and one assertion in the engine suite.",
        "option_b_consequence": "A file name that differs from Help's example while following the "
        "sentence the example is meant to illustrate.",
        "option_b_diverge": "Follow the stated rule as implemented.",
    },
)


class ProjectCheckerApiError(ValueError):
    """A refusal about the request or the register, phrased with a stable code."""

    def __init__(self, code: str, detail: Any = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def run_id_for(*, tenant_id: str, generated_at: datetime, digest: str) -> str:
    """Deterministic run identity: the same findings, the same second, the same id.

    A retried request therefore meets the idempotent insert in the register instead of adding a
    second copy of one report, which is what a reader of the run list would expect.
    """

    seed = "|".join((tenant_id, generated_at.isoformat(timespec="seconds"), digest))
    return RUN_ID_PREFIX + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class RunRequest:
    """The Options area of the dialog, exactly as index 453 and 454 describe it."""

    project_ids: tuple[str, ...]
    groups: tuple[str, ...] = CHECK_GROUPS
    group_by_options: bool = True
    priority_only: bool = False
    errors_only: bool = False
    overwrite_existing: bool = True

    @classmethod
    def from_payload(
        cls, payload: Mapping[str, Any], *, default_project_id: str
    ) -> "RunRequest":
        projects = _project_selection(payload, default_project_id=default_project_id)
        groups = payload.get("groups")
        if groups is None:
            groups = tuple(CHECK_GROUPS)
        elif isinstance(groups, str):
            groups = tuple(part for part in groups.split(",") if part)
        elif not isinstance(groups, Sequence) or isinstance(groups, (bytes, bytearray)):
            raise ProjectCheckerApiError(
                "PROJECT_CHECKER_GROUP_LIST_INVALID", {"groups": groups}
            )
        return cls(
            project_ids=projects,
            groups=tuple(str(group) for group in groups),
            group_by_options=_flag(payload, "group_by_options", True),
            priority_only=_flag(payload, "priority_only", False),
            errors_only=_flag(payload, "errors_only", False),
            overwrite_existing=_flag(payload, "overwrite_existing", True),
        )


class ProjectCheckerService:
    """The dialog's needs: what can be checked, the run, and what earlier runs said."""

    def __init__(
        self,
        *,
        connection: Any,
        store: Any,
        clock: Callable[[], datetime] | None = None,
        project_names: Callable[[str, Sequence[str]], Mapping[str, str]] | None = None,
        dialect: str | None = None,
    ) -> None:
        self.connection = connection
        self.store = store
        self.clock = clock
        self._project_names = project_names
        # One engine decision per service, taken from the connection the caller handed over, so the
        # project list, the checks and the register all speak the same dialect.
        self.dialect = dialect if dialect is not None else dialect_of(connection)

    # -- vocabularies -----------------------------------------------------
    def catalogue(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT_VERSION,
            "groups": [
                {"group": group, "label": GROUP_LABELS[group], "checks": len(
                    [check for check in CHECKS if check.group == group]
                )}
                for group in CHECK_GROUPS
            ],
            "severities": [
                {"severity": severity, "label": SEVERITY_LABELS[severity]}
                for severity in sorted(SEVERITY_LABELS)
            ],
            "priority_threshold": 3,
            "checks": [
                {
                    "check_id": check.check_id,
                    "group": check.group,
                    "group_label": GROUP_LABELS[check.group],
                    "severity": check.severity,
                    "severity_label": check.severity_label,
                    "title": check.title,
                    "basis": check.basis,
                    "sql": check.sql,
                    "requires": list(check.requires),
                }
                for check in CHECKS
            ],
            "report_file_default": "ProjectCheckReport.html",
            "open_decisions": [dict(entry) for entry in OPEN_DECISIONS],
        }

    # -- the project list -------------------------------------------------
    def available_projects(self, scope: BackendScope) -> tuple[dict[str, Any], ...]:
        rows = self._registry_rows(scope.tenant_id)
        return tuple(rows)

    def _registry_rows(self, tenant_id: str) -> list[dict[str, Any]]:
        tables = _table_names(self.connection, dialect=self.dialect)
        if PROJECT_REGISTRY_TABLE in tables:
            cursor = self.connection.execute(
                render_statement(
                    "SELECT project_id, name FROM " + PROJECT_REGISTRY_TABLE
                    + " WHERE tenant_id = :tenant ORDER BY project_id",
                    dialect=self.dialect,
                ),
                {"tenant": tenant_id},
            )
            rows = [
                {"project_id": str(row[0]), "name": str(row[1] or row[0])}
                for row in cursor.fetchall()
            ]
            if rows:
                return rows
        if ACTIVITY_TABLE in tables:
            cursor = self.connection.execute(
                render_statement(
                    "SELECT DISTINCT project_id FROM " + ACTIVITY_TABLE
                    + " WHERE tenant_id = :tenant ORDER BY project_id",
                    dialect=self.dialect,
                ),
                {"tenant": tenant_id},
            )
            return [
                {"project_id": str(row[0]), "name": str(row[0])}
                for row in cursor.fetchall()
            ]
        return []

    def dialog_row(self, scope: BackendScope) -> dict[str, Any]:
        projects = self.available_projects(scope)
        runs = self.store.list(scope.tenant_id, project_id=scope.project_id, limit=1)
        return {
            "contract": CONTRACT_VERSION,
            "tenant_id": scope.tenant_id,
            "project_id": scope.project_id,
            "available_projects": list(projects),
            "defaults": {
                "groups": list(CHECK_GROUPS),
                "group_by_options": True,
                "priority_only": False,
                "errors_only": False,
                "overwrite_existing": True,
            },
            "last_run": runs[0] if runs else None,
            "runs_recorded": len(self.store.list(scope.tenant_id, limit=MAX_LIST_LIMIT)),
        }

    # -- the run ----------------------------------------------------------
    def run(self, scope: BackendScope, request: RunRequest, *, actor_user_id: str = "") -> dict[str, Any]:
        self._confirm_selection(scope, request.project_ids)
        stamp = self._now()
        known = {str(project) for project in self._known_projects(scope.tenant_id)}
        missing = [project for project in request.project_ids if project not in known]
        if missing:
            raise ProjectCheckerApiError(
                "PROJECT_CHECKER_PROJECT_UNKNOWN", {"project_ids": missing}
            )
        document = build_report(
            self.connection,
            tenant_id=scope.tenant_id,
            project_ids=list(request.project_ids),
            groups=list(request.groups),
            group_by_options=request.group_by_options,
            priority_only=request.priority_only,
            errors_only=request.errors_only,
            overwrite_existing=request.overwrite_existing,
            generated_at=stamp,
            dialect=self.dialect,
        )
        document["run_id"] = run_id_for(
            tenant_id=scope.tenant_id, generated_at=stamp, digest=document["digest"]
        )
        # Stored before anything is attached: the register verifies the document against its own
        # digest, so the run's summary line and report path belong to the answer, not the record.
        summary = self.store.insert(document, actor_user_id=actor_user_id)
        answer = dict(document)
        answer["actor_user_id"] = actor_user_id
        answer["summary"] = summarise(document)
        answer["report_html_path"] = _report_path(scope.project_id, document["run_id"])
        answer["register"] = summary
        answer["stored"] = isinstance(summary, dict)
        return answer

    def _known_projects(self, tenant_id: str) -> Sequence[str]:
        return [row["project_id"] for row in self._registry_rows(tenant_id)]

    def _confirm_selection(self, scope: BackendScope, project_ids: Sequence[str]) -> None:
        if not project_ids:
            raise ProjectCheckerRefusal(
                "PROJECT_CHECKER_NO_PROJECT",
                "Help index 453: 'Select at least one project from the list of available projects'",
            )
        if scope.project_id not in project_ids:
            raise ProjectCheckerApiError(
                "PROJECT_CHECKER_SCOPE_PROJECT_MISSING",
                {"project_id": scope.project_id, "project_ids": list(project_ids)},
            )

    # -- the register -----------------------------------------------------
    def list_runs(
        self,
        scope: BackendScope,
        *,
        project_id: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        if limit < 1 or limit > MAX_LIST_LIMIT:
            raise ProjectCheckerApiError("PROJECT_CHECKER_LIMIT_INVALID", {"limit": limit})
        target = scope.project_id if project_id is None else project_id
        if target and target != scope.project_id:
            raise ProjectCheckerApiError("CROSS_SCOPE_ACCESS", {"project_id": target})
        runs = self.store.list(scope.tenant_id, project_id=target or None, limit=limit)
        return {
            "contract": CONTRACT_VERSION,
            "project_id": target,
            "runs": list(runs),
            "limit": limit,
            "limit_max": MAX_LIST_LIMIT,
        }

    def open_run(self, scope: BackendScope, run_id: str) -> dict[str, Any]:
        if not str(run_id or "").strip():
            raise ProjectCheckerApiError("PROJECT_CHECKER_RUN_ID_REQUIRED")
        document = self.store.get(scope.tenant_id, str(run_id))
        if document is None:
            raise ProjectCheckerApiError("PROJECT_CHECKER_RUN_NOT_FOUND", {"run_id": run_id})
        document = dict(document)
        document["summary"] = summarise(document)
        return document

    def report_html(self, scope: BackendScope, run_id: str) -> str:
        return render_report_html(self.open_run(scope, run_id), decisions=OPEN_DECISIONS)

    def find_by_digest(self, scope: BackendScope, digest: str) -> dict[str, Any] | None:
        finder = getattr(self.store, "find", None)
        if finder is None or not str(digest or "").strip():
            return None
        return finder(scope.tenant_id, str(digest))

    def _now(self) -> datetime:
        return self.clock() if self.clock is not None else datetime.now()


def _report_path(project_id: str, run_id: str) -> str:
    return (
        "/api/projects/"
        + project_id
        + "/p6/project-checker/runs/"
        + run_id
        + "/report.html"
    )


def _project_selection(payload: Mapping[str, Any], *, default_project_id: str) -> tuple[str, ...]:
    raw = payload.get("project_ids")
    if raw is None:
        raw = payload.get("project_id")
    if isinstance(raw, str):
        parts = [part.strip() for part in raw.split(",")]
    elif isinstance(raw, Sequence) and not isinstance(raw, (bytes, bytearray)):
        parts = [str(part).strip() for part in raw]
    elif raw is None:
        parts = [default_project_id]
    else:
        raise ProjectCheckerApiError("PROJECT_CHECKER_PROJECT_LIST_INVALID", {"project_ids": raw})
    projects = tuple(part for part in parts if part)
    return projects or (default_project_id,)


def _flag(payload: Mapping[str, Any], key: str, default: bool) -> bool:
    value = payload.get(key)
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "checked"}
    return bool(value)


def _table_names(connection: Any, *, dialect: str | None = None) -> set[str]:
    try:
        return list_tables(connection, dialect=dialect)
    except Exception:  # noqa: BLE001 - a store we cannot probe simply has nothing to report
        return set()


__all__ = [
    "ACTIVITY_TABLE",
    "CHECK_GROUPS",
    "CONTRACT_VERSION",
    "DEFAULT_LIST_LIMIT",
    "OPEN_DECISIONS",
    "MAX_LIST_LIMIT",
    "PROJECT_REGISTRY_TABLE",
    "ProjectCheckerApiError",
    "ProjectCheckerPersistenceError",
    "ProjectCheckerService",
    "RunRequest",
    "run_id_for",
]
