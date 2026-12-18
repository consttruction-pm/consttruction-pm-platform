"""The Project Checker: a named rule pass over stored project data (TOOLS-001).

Help v26 describes this tool as a health check over the *database*, not over the
schedule. "Use the Project Checker to assess the health of the data that
constitutes projects. The project checker searches for data that violates unique
key constraints, foreign key constraints, and P6 Professional business rules"
(G57535-02 Ch.11, ``pages.txt`` index 452, printed "Page 29 of 31"), and it is
explicit that a finding is information rather than a fault: "Violations of
business rules, foreign keys and unique key constraints in a database are not
necessarily a problem, but can be an indication that a database contains
orphaned data that could be cleaned up" (index 453, printed "Page 30 of 31").

Everything this module does is traceable to those three printed pages:

* **Three groups** -- business rules, foreign keys, unique keys (index 452).
  Each group is selectable (index 453: "select or clear the options to determine
  the aspects of the project to check"), and a group that is not selected
  contributes no section and no numbers.
* **Four severities** -- "Important, Significant, Moderate, and Low"
  (index 454, printed "Page 31 of 31"), which are also the priority axis:
  "If you choose to Run Priority Checks Only, severity 3 and 4 checks will not be
  run against the projects selected" (index 454).
* **The overview grid** -- "The top of the report provides an overview grid. The
  grid breaks down the report results by check group ... and the severity"
  (index 454), so :func:`build_report` emits a group x severity cross-section
  with clickable-count semantics preserved as integers.
* **Per-check SQL** -- "You can view the SQL query used to check for each report
  criteria" (index 454), so every check carries the exact statement it ran, and
  the finding count in the report is the count of rows that statement returns.
* **Errors-only** -- "If you choose to clear this option, the report will include
  information about all ... checks even where no violations were found"
  (index 454), so a zero-violation check is a reported result, not a silence.
* **Numbering** -- with *Group By Options* selected "each of the checks performed
  will be numbered"; cleared, "the report will list all checks ... in a flat list
  without numbering" (index 453).
* **Report identity** -- ``ProjectCheckReport.html``, or the same name with "the
  date and time in reversal notation" appended when existing reports are not
  overwritten (index 454, example ``ProjectCheckReport202304017093042.html``).
* **Project scope** -- "Select at least one project from the list of available
  projects and click Add to list" (index 453), which is why an empty selection is
  refused rather than run as "everything".

The checks themselves are the ones Help names plus the ones this build's schema
can actually answer. Help gives three worked examples -- "a baseline can only be
associated with one project at a time", "if an activity has resources assigned
one of them must be assigned as the primary resource" (index 453), and "two
activities with the same ID in the same project, or two projects with the same
ID" -- and each is implemented below against the real tables
(`p6_baseline`, ``p6_resource_assignment``, ``activity_master``). Where the build
cannot satisfy the rule by storage rather than by data, the check still runs and
is filed at severity 4 so that *Run Priority Checks Only* skips it; that is the
documented mechanism for a low-priority check, and it keeps the gap visible in a
full run instead of pretending the rule is unimplementable.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping, Sequence

from .project_checker_sql import SQLITE, dialect_of, list_tables, render_statement

CONTRACT_VERSION = "cubi-project-checker.v1"

#: Help's three option checkboxes, in the order the dialog lists them (index 453).
CHECK_GROUPS: tuple[str, ...] = ("business_rule", "foreign_key", "unique_key")

GROUP_LABELS: dict[str, str] = {
    "business_rule": "Business Rules",
    "foreign_key": "Foreign Key",
    "unique_key": "Unique Key",
}

#: Printed "Important, Significant, Moderate, and Low" (index 454), numbered so
#: that "severity 3 and 4" from the same page is a real predicate.
SEVERITY_LABELS: dict[int, str] = {
    1: "Important",
    2: "Significant",
    3: "Moderate",
    4: "Low",
}


class ProjectCheckerRefusal(ValueError):
    """A refusal the checker raises before anything is read or written."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Check:
    """One criterion, with the statement that expresses it."""

    check_id: str
    group: str
    severity: int
    title: str
    sql: str
    #: Table the statement needs. A missing table is reported as "not run" rather
    #: than raising, because the deployed database is created per feature family.
    requires: tuple[str, ...] = ()
    #: Why the check exists, in the register's own words; surfaced so a reader of
    #: the report can tell a Help clause from a schema-local rule.
    basis: str = ""
    #: ``True`` when the statement is deliberately enterprise-wide because the
    #: table it reads carries no tenant column (``resources``).
    global_scope: bool = False

    @property
    def severity_label(self) -> str:
        return SEVERITY_LABELS[self.severity]


@dataclass(frozen=True)
class Finding:
    subject: str
    detail: str
    activity_id: str | None = None


@dataclass
class CheckResult:
    check: Check
    findings: list[Finding] = field(default_factory=list)
    #: ``ran``, ``skipped_priority``, ``skipped_group`` or ``table_absent``.
    status: str = "ran"
    per_project: dict[str, int] = field(default_factory=dict)

    @property
    def violation_count(self) -> int:
        """Data problems only.

        A ``table_absent`` result carries one explanatory row so the report can say
        why the statement did not run; that row describes the database, not the
        project's data, so it is not counted as a violation anywhere in the report.
        """

        return len(self.findings) if self.status == "ran" else 0

    @property
    def has_violations(self) -> bool:
        return bool(self.findings)


def _q(sql: str) -> str:
    """Collapse a statement to one line so the report renders it readably."""

    return " ".join(line.strip() for line in sql.strip().splitlines() if line.strip())


# --------------------------------------------------------------------------- #
# Business rules (Help index 453: "Business rule checks")                       #
# --------------------------------------------------------------------------- #

BUSINESS_RULE_CHECKS: tuple[Check, ...] = (
    Check(
        check_id="BR-01",
        group="business_rule",
        severity=1,
        title="A baseline is associated with more than one project",
        basis="Help index 453: 'a baseline can only be associated with one project at a time'",
        sql=_q(
            """
            SELECT b.name AS subject,
                   (SELECT group_concat(DISTINCT o.project_id)
                      FROM p6_baseline o
                     WHERE o.tenant_id = b.tenant_id AND o.name = b.name) AS detail,
                   NULL AS activity_id
              FROM p6_baseline b
             WHERE b.tenant_id = :tenant AND b.project_id = :project
             GROUP BY b.tenant_id, b.name
            HAVING (SELECT COUNT(DISTINCT o.project_id)
                      FROM p6_baseline o
                     WHERE o.tenant_id = b.tenant_id AND o.name = b.name) > 1
            """
        ),
        requires=("p6_baseline",),
    ),
    Check(
        check_id="BR-02",
        group="business_rule",
        severity=2,
        title="A relationship links an activity to itself",
        basis="self-links are rejected by the scheduling model, so a stored one is orphan data",
        sql=_q(
            """
            SELECT r.predecessor_id AS subject,
                   'relationship ' || r.relationship_id || ' links an activity to itself' AS detail,
                   r.predecessor_id AS activity_id
              FROM relationship_master r
             WHERE r.tenant_id = :tenant AND r.project_id = :project
               AND r.predecessor_id = r.successor_id
            """
        ),
        requires=("relationship_master",),
    ),
    Check(
        check_id="BR-03",
        group="business_rule",
        severity=2,
        title="An actual finish precedes the actual start",
        basis="Apply Actuals banks both dates, so a reversed pair is data the dialog cannot produce",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   'actual start ' || a.actual_start || ' is after actual finish ' || a.actual_finish AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
               AND a.actual_start IS NOT NULL AND a.actual_finish IS NOT NULL
               AND a.actual_finish < a.actual_start
            """
        ),
        requires=("activity_master",),
    ),
    Check(
        check_id="BR-04",
        group="business_rule",
        severity=3,
        title="An activity carries an activity type outside the documented set",
        basis="the six types of the Activity Details dialog (Help Ch.5/Ch.6 status vocabulary)",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   'activity_type is ' || COALESCE(a.activity_type, 'NULL') AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
               AND a.activity_type NOT IN
                   ('Task Dependent', 'Resource Dependent', 'Level of Effort',
                    'Start Milestone', 'Finish Milestone', 'WBS Summary')
            """
        ),
        requires=("activity_master",),
    ),
    Check(
        check_id="BR-05",
        group="business_rule",
        severity=3,
        title="An activity carries a status outside the documented set",
        basis="'Not Started', 'In Progress' and 'Completed' are the status values the module writes",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   'status is ' || COALESCE(a.status, 'NULL') AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
               AND a.status NOT IN ('Not Started', 'In Progress', 'Completed')
            """
        ),
        requires=("activity_master",),
    ),
    Check(
        check_id="BR-06",
        group="business_rule",
        severity=3,
        title="Percent complete falls outside 0 to 100",
        basis="the Status tab accepts a percentage, so a value off that range cannot have come from it",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   'percent_complete is ' || CAST(a.percent_complete AS TEXT) AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
               AND a.percent_complete IS NOT NULL
               AND (a.percent_complete < 0 OR a.percent_complete > 100)
            """
        ),
        requires=("activity_master",),
    ),
    Check(
        check_id="BR-07",
        group="business_rule",
        severity=4,
        title="An activity has assignments but no primary resource recorded",
        basis=(
            "Help index 453: 'if an activity has resources assigned one of them must be assigned as the "
            "primary resource'. Nothing in this build stores a primary marker (p6_resource_assignment has no "
            "such column, and its is_driving flag is Primavera's scheduling driver, not the primary "
            "resource; p6_field_registry.py only defines the display field), so the rule is reported as "
            "unmet for every assigned activity at severity 4 and is skipped by Run Priority Checks Only."
        ),
        sql=_q(
            """
            SELECT ra.activity_id AS subject,
                   COUNT(*) || ' assignment(s), none marked primary' AS detail,
                   ra.activity_id AS activity_id
              FROM p6_resource_assignment ra
             WHERE ra.tenant_id = :tenant AND ra.project_id = :project
             GROUP BY ra.activity_id
            HAVING COUNT(*) > 0
            """
        ),
        requires=("p6_resource_assignment",),
    ),
)

# --------------------------------------------------------------------------- #
# Foreign keys (Help index 453: "Foreign key checks")                           #
# --------------------------------------------------------------------------- #

FOREIGN_KEY_CHECKS: tuple[Check, ...] = (
    Check(
        check_id="FK-01",
        group="foreign_key",
        severity=1,
        title="An activity points at a WBS element that does not exist",
        sql=_q(
            """
            SELECT aw.activity_id AS subject,
                   'wbs_id ' || aw.wbs_id || ' is not in wbs_master' AS detail,
                   aw.activity_id AS activity_id
              FROM activity_wbs_assignment aw
              LEFT JOIN wbs_master w
                ON w.tenant_id = aw.tenant_id AND w.project_id = aw.project_id AND w.wbs_id = aw.wbs_id
             WHERE aw.tenant_id = :tenant AND aw.project_id = :project AND w.wbs_id IS NULL
            """
        ),
        requires=("activity_wbs_assignment", "wbs_master"),
    ),
    Check(
        check_id="FK-02",
        group="foreign_key",
        severity=1,
        title="A resource assignment belongs to no activity in the project",
        sql=_q(
            """
            SELECT ra.activity_id AS subject,
                   'assignment to resource ' || ra.resource_id || ' has no activity_master row' AS detail,
                   ra.activity_id AS activity_id
              FROM p6_resource_assignment ra
             WHERE ra.tenant_id = :tenant AND ra.project_id = :project
               AND ra.activity_id NOT IN
                   (SELECT a.activity_id FROM activity_master a
                     WHERE a.tenant_id = :tenant AND a.project_id = :project)
            """
        ),
        requires=("p6_resource_assignment", "activity_master"),
    ),
    Check(
        check_id="FK-03",
        group="foreign_key",
        severity=2,
        title="An assignment names a resource that does not exist",
        sql=_q(
            """
            SELECT ra.resource_id AS subject,
                   'referenced by activity ' || ra.activity_id AS detail,
                   ra.activity_id AS activity_id
              FROM p6_resource_assignment ra
              LEFT JOIN p6_resource_master r
                ON r.tenant_id = ra.tenant_id AND r.project_id = ra.project_id
               AND r.resource_id = ra.resource_id
             WHERE r.resource_id IS NULL
               AND ra.tenant_id = :tenant AND ra.project_id = :project
            """
        ),
        requires=("p6_resource_assignment", "p6_resource_master"),
    ),
    Check(
        check_id="FK-04",
        group="foreign_key",
        severity=2,
        title="A relationship endpoint is not an activity of the project",
        sql=_q(
            """
            SELECT r.relationship_id AS subject,
                   r.predecessor_id || ' -> ' || r.successor_id || ' (' || r.relationship_type || ')' AS detail,
                   CASE WHEN p.activity_id IS NULL THEN r.predecessor_id ELSE r.successor_id END AS activity_id
              FROM relationship_master r
              LEFT JOIN activity_master p
                ON p.tenant_id = r.tenant_id AND p.project_id = r.project_id AND p.activity_id = r.predecessor_id
              LEFT JOIN activity_master s
                ON s.tenant_id = r.tenant_id AND s.project_id = r.project_id AND s.activity_id = r.successor_id
             WHERE r.tenant_id = :tenant AND r.project_id = :project
               AND (p.activity_id IS NULL OR s.activity_id IS NULL)
            """
        ),
        requires=("relationship_master", "activity_master"),
    ),
    Check(
        check_id="FK-05",
        group="foreign_key",
        severity=3,
        title="A code assignment names a code that does not exist",
        basis="Help index 453: 'how activity code values are associated with activity codes'",
        sql=_q(
            """
            SELECT ca.code_id AS subject,
                   'value ' || ca.value_id || ' on ' || ca.owner_type || ' ' || ca.owner_id
                     || ' has no p6_code_definition row' AS detail,
                   CASE WHEN ca.owner_type = 'activity' THEN ca.owner_id ELSE NULL END AS activity_id
              FROM p6_code_assignment ca
              LEFT JOIN p6_code_definition cd
                ON cd.tenant_id = ca.tenant_id AND cd.project_id = ca.project_id AND cd.code_id = ca.code_id
             WHERE ca.tenant_id = :tenant AND ca.project_id = :project AND cd.code_id IS NULL
            GROUP BY ca.code_id, ca.value_id, ca.owner_type, ca.owner_id
            """
        ),
        requires=("p6_code_assignment", "p6_code_definition"),
    ),
    Check(
        check_id="FK-06",
        group="foreign_key",
        severity=2,
        title="A baseline activity points at a baseline that does not exist",
        sql=_q(
            """
            SELECT ba.baseline_id AS subject,
                   'baseline row for activity ' || ba.activity_id || ' has no p6_baseline row' AS detail,
                   ba.activity_id AS activity_id
              FROM p6_baseline_activity ba
              LEFT JOIN p6_baseline b
                ON b.tenant_id = ba.tenant_id AND b.project_id = ba.project_id AND b.baseline_id = ba.baseline_id
             WHERE ba.tenant_id = :tenant AND ba.project_id = :project AND b.baseline_id IS NULL
            GROUP BY ba.baseline_id, ba.activity_id
            """
        ),
        requires=("p6_baseline_activity", "p6_baseline"),
    ),
    Check(
        check_id="FK-07",
        group="foreign_key",
        severity=2,
        title="A progress event belongs to no activity",
        basis="Update Progress guarantees every moved activity owns a row, so an orphan is corruption",
        sql=_q(
            """
            SELECT e.activity_id AS subject,
                   'progress event ' || e.event_id || ' has no activity_master row' AS detail,
                   e.activity_id AS activity_id
              FROM activity_progress_event e
             WHERE e.tenant_id = :tenant AND e.project_id = :project
               AND e.activity_id NOT IN
                   (SELECT a.activity_id FROM activity_master a
                     WHERE a.tenant_id = :tenant AND a.project_id = :project)
            GROUP BY e.activity_id, e.event_id
            """
        ),
        requires=("activity_progress_event",),
    ),
    Check(
        check_id="FK-08",
        group="foreign_key",
        severity=1,
        title="An activity belongs to no project in the register",
        basis="Help index 453: 'which activities belong to which projects'",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   'project_id ' || a.project_id || ' is not a registered project' AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
               AND NOT EXISTS
                   (SELECT 1 FROM project_lifecycle_projects p
                     WHERE p.tenant_id = a.tenant_id AND p.project_id = a.project_id)
            """
        ),
        requires=("activity_master", "project_lifecycle_projects"),
    ),
)

# --------------------------------------------------------------------------- #
# Unique keys (Help index 453: "Unique key checks")                             #
# --------------------------------------------------------------------------- #

UNIQUE_KEY_CHECKS: tuple[Check, ...] = (
    Check(
        check_id="UK-01",
        group="unique_key",
        severity=1,
        title="Two activities share an ID in the same project",
        basis="Help index 453: 'two activities with the same ID in the same project'",
        sql=_q(
            """
            SELECT a.activity_id AS subject,
                   COUNT(*) || ' rows for the same activity_id' AS detail,
                   a.activity_id AS activity_id
              FROM activity_master a
             WHERE a.tenant_id = :tenant AND a.project_id = :project
             GROUP BY a.tenant_id, a.project_id, a.activity_id
            HAVING COUNT(*) > 1
            """
        ),
        requires=("activity_master",),
    ),
    Check(
        check_id="UK-02",
        group="unique_key",
        severity=1,
        title="Two projects share a project ID",
        basis="Help index 453: 'two projects with the same ID'",
        sql=_q(
            """
            SELECT p.project_id AS subject,
                   COUNT(*) || ' rows for the same project_id' AS detail,
                   NULL AS activity_id
              FROM project_lifecycle_projects p
             WHERE p.tenant_id = :tenant
             GROUP BY p.tenant_id, p.project_id
            HAVING COUNT(*) > 1
            """
        ),
        requires=("project_lifecycle_projects",),
    ),
    Check(
        check_id="UK-03",
        group="unique_key",
        severity=2,
        title="Two WBS elements share an ID in the same project",
        sql=_q(
            """
            SELECT w.wbs_id AS subject,
                   COUNT(*) || ' rows for the same wbs_id' AS detail,
                   NULL AS activity_id
              FROM wbs_master w
             WHERE w.tenant_id = :tenant AND w.project_id = :project
             GROUP BY w.tenant_id, w.project_id, w.wbs_id
            HAVING COUNT(*) > 1
            """
        ),
        requires=("wbs_master",),
    ),
    Check(
        check_id="UK-04",
        group="unique_key",
        severity=3,
        title="Two resources share a code",
        sql=_q(
            """
            SELECT r.code AS subject,
                   COUNT(*) || ' resources with the same code' AS detail,
                   NULL AS activity_id
              FROM resources r
             GROUP BY r.code
            HAVING COUNT(*) > 1
            """
        ),
        requires=("resources",),
        global_scope=True,
    ),
    Check(
        check_id="UK-05",
        group="unique_key",
        severity=2,
        title="An activity is assigned to two WBS elements",
        basis="activity_wbs_assignment is keyed by activity, so two rows would be a second parent",
        sql=_q(
            """
            SELECT aw.activity_id AS subject,
                   group_concat(aw.wbs_id) || ' are claimed as parents of one activity' AS detail,
                   aw.activity_id AS activity_id
              FROM activity_wbs_assignment aw
             WHERE aw.tenant_id = :tenant AND aw.project_id = :project
             GROUP BY aw.tenant_id, aw.project_id, aw.activity_id
            HAVING COUNT(DISTINCT aw.wbs_id) > 1
            """
        ),
        requires=("activity_wbs_assignment",),
    ),
    Check(
        check_id="UK-06",
        group="unique_key",
        severity=3,
        title="Two baselines share a name inside one project",
        sql=_q(
            """
            SELECT b.name AS subject,
                   COUNT(*) || ' baselines with the same name' AS detail,
                   NULL AS activity_id
              FROM p6_baseline b
             WHERE b.tenant_id = :tenant AND b.project_id = :project
             GROUP BY b.tenant_id, b.project_id, b.name
            HAVING COUNT(*) > 1
            """
        ),
        requires=("p6_baseline",),
    ),
    Check(
        check_id="UK-07",
        group="unique_key",
        severity=3,
        title="The same relationship is stored twice",
        sql=_q(
            """
            SELECT r.predecessor_id || '-' || r.successor_id AS subject,
                   COUNT(*) || ' rows for the same link and type' AS detail,
                   r.predecessor_id AS activity_id
              FROM relationship_master r
             WHERE r.tenant_id = :tenant AND r.project_id = :project
             GROUP BY r.tenant_id, r.project_id, r.predecessor_id, r.successor_id, r.relationship_type
            HAVING COUNT(*) > 1
            """
        ),
        requires=("relationship_master",),
    ),
)

CHECKS: tuple[Check, ...] = BUSINESS_RULE_CHECKS + FOREIGN_KEY_CHECKS + UNIQUE_KEY_CHECKS
CHECK_INDEX: dict[str, Check] = {check.check_id: check for check in CHECKS}


def available_tables(conn: Any, *, dialect: str | None = None) -> set[str]:
    """The tables this connection can actually answer a statement about."""

    return list_tables(conn, dialect=dialect)


def run_check(
    conn: Any,
    check: Check,
    *,
    tenant_id: str,
    project_ids: Sequence[str],
    known_tables: set[str] | None = None,
    dialect: str | None = None,
) -> CheckResult:
    """Execute one criterion over each selected project and keep the rows."""

    result = CheckResult(check=check)
    engine = dialect if dialect is not None else dialect_of(conn)
    tables = available_tables(conn, dialect=engine) if known_tables is None else known_tables
    missing = [name for name in check.requires if name not in tables]
    if missing:
        result.status = "table_absent"
        result.per_project = {project_id: 0 for project_id in project_ids}
        result.findings = [
            Finding(
                subject=check.check_id,
                detail="the statement was not run: table " + ", ".join(missing) + " is absent from this database",
            )
        ]
        return result
    statement = render_statement(check.sql, dialect=engine)
    for project_id in project_ids:
        cursor = conn.execute(
            statement, {"tenant": tenant_id, "project": project_id}
        )
        rows = cursor.fetchall()
        result.per_project[project_id] = len(rows)
        for row in rows:
            result.findings.append(
                Finding(
                    subject=str(row[0]),
                    detail=str(row[1]),
                    activity_id=None if row[2] is None else str(row[2]),
                )
            )
    return result


def report_file_name(generated_at: datetime, overwrite_existing: bool) -> str:
    """``ProjectCheckReport.html``, or the same name with the timestamp in reverse
    notation (Help index 454: "P6 Professional will append the date and time in
    reversal notation to the report file name", example
    ``ProjectCheckReport202304017093042.html`` for 9:30:42 on April 17 2023)."""

    if overwrite_existing:
        return "ProjectCheckReport.html"
    return "ProjectCheckReport" + generated_at.strftime("%Y%m%d%H%M%S") + ".html"


def build_report(
    conn: Any,
    *,
    tenant_id: str,
    project_ids: Sequence[str],
    groups: Sequence[str] = CHECK_GROUPS,
    group_by_options: bool = True,
    priority_only: bool = False,
    errors_only: bool = False,
    overwrite_existing: bool = True,
    generated_at: datetime | None = None,
    run_id: str = "",
    dialect: str | None = None,
) -> dict[str, Any]:
    """Run the selected checks and shape the document Help describes."""

    if not project_ids:
        raise ProjectCheckerRefusal(
            "PROJECT_CHECKER_NO_PROJECT",
            "Help index 453: 'Select at least one project from the list of available projects'",
        )
    unknown = [group for group in groups if group not in CHECK_GROUPS]
    if unknown:
        raise ProjectCheckerRefusal(
            "PROJECT_CHECKER_UNKNOWN_GROUP", "unrecognised check group: " + ", ".join(unknown)
        )
    if not groups:
        raise ProjectCheckerRefusal(
            "PROJECT_CHECKER_NO_GROUP",
            "at least one of Business Rule Checks, Foreign Key Checks or Unique Key Constraints is required",
        )
    seen: list[str] = []
    for project_id in project_ids:
        if project_id in seen:
            raise ProjectCheckerRefusal(
                "PROJECT_CHECKER_DUPLICATE_PROJECT", "project listed twice in the selection: " + project_id
            )
        seen.append(project_id)

    stamp = generated_at or datetime.now()
    engine = dialect if dialect is not None else dialect_of(conn)
    tables = available_tables(conn, dialect=engine)
    results: list[CheckResult] = []
    skipped: list[dict[str, str]] = []
    for check in CHECKS:
        if check.group not in groups:
            skipped.append({"check_id": check.check_id, "reason": "group"})
            continue
        if priority_only and check.severity >= 3:
            skipped.append({"check_id": check.check_id, "reason": "priority"})
            continue
        results.append(
            run_check(
                conn,
                check,
                tenant_id=tenant_id,
                project_ids=project_ids,
                known_tables=tables,
                dialect=engine,
            )
        )

    body: list[CheckResult] = []
    for result in results:
        if errors_only and result.status == "ran" and not result.has_violations:
            continue
        body.append(result)

    sections: list[dict[str, Any]] = []
    for group in groups:
        in_group = [result for result in body if result.check.group == group]
        if not in_group:
            continue
        checks: list[dict[str, Any]] = []
        for number, result in enumerate(in_group, start=1):
            checks.append(
                {
                    "check_id": result.check.check_id,
                    "title": result.check.title,
                    "severity": result.check.severity,
                    "severity_label": result.check.severity_label,
                    "status": result.status,
                    "sql": result.check.sql,
                    "basis": result.check.basis,
                    "violation_count": result.violation_count,
                    "per_project": dict(sorted(result.per_project.items())),
                    "findings": [
                        {
                            "subject": finding.subject,
                            "detail": finding.detail,
                            "activity_id": finding.activity_id,
                        }
                        for finding in sorted(result.findings, key=lambda f: (f.subject, f.detail))
                    ],
                    "number": number if group_by_options else None,
                }
            )
        sections.append({"group": group, "group_label": GROUP_LABELS[group], "checks": checks})

    flat = [
        {
            "check_id": result.check.check_id,
            "group": result.check.group,
            "severity": result.check.severity,
            "severity_label": result.check.severity_label,
            "title": result.check.title,
            "status": result.status,
            "violation_count": result.violation_count,
        }
        for result in body
    ]

    overview: list[dict[str, Any]] = []
    for group in groups:
        for severity in (1, 2, 3, 4):
            cell = [
                result
                for result in body
                if result.check.group == group and result.check.severity == severity
            ]
            overview.append(
                {
                    "group": group,
                    "group_label": GROUP_LABELS[group],
                    "severity": severity,
                    "severity_label": SEVERITY_LABELS[severity],
                    "checks": len(cell),
                    "violations": sum(result.violation_count for result in cell),
                }
            )

    document: dict[str, Any] = {
        "contract": CONTRACT_VERSION,
        "run_id": run_id,
        "generated_at": stamp.isoformat(timespec="seconds"),
        "report_file_name": report_file_name(stamp, overwrite_existing),
        "overwrite_existing": bool(overwrite_existing),
        "tenant_id": tenant_id,
        "projects": list(project_ids),
        "options": {
            "groups": list(groups),
            "group_by_options": bool(group_by_options),
            "priority_only": bool(priority_only),
            "errors_only": bool(errors_only),
        },
        "overview": overview,
        "sections": sections,
        "flat": flat,
        "skipped": skipped,
        "totals": {
            "checks_selected": len(results),
            "checks_run": sum(1 for result in results if result.status == "ran"),
            "checks_not_run": sum(1 for result in results if result.status == "table_absent"),
            "checks_skipped": len(skipped),
            "violations": sum(result.violation_count for result in body),
            "activities_scanned": _activity_count(conn, tenant_id, project_ids, tables, engine),
        },
    }
    document["digest"] = _digest(document)
    return document


def _activity_count(
    conn: Any, tenant_id: str, project_ids: Sequence[str], tables: set[str], dialect: str
) -> int:
    if "activity_master" not in tables:
        return 0
    # ``?`` is invisible to psycopg, which counts its own ``%s`` markers and refuses the statement as
    # having no placeholders at all, so the marker follows the engine the rest of the run speaks.
    marker = "?" if dialect == SQLITE else "%s"
    placeholders = ",".join(marker for _ in project_ids)
    row = conn.execute(
        "SELECT COUNT(*) FROM activity_master WHERE tenant_id = " + marker
        + " AND project_id IN (" + placeholders + ")",
        (tenant_id, *project_ids),
    ).fetchone()
    return int(row[0]) if row else 0


def digest_of(document: Mapping[str, Any]) -> str:
    """The digest :func:`build_report` would attach to ``document``.

    Exposed so the register can verify a stored report against its own content on
    read-back instead of trusting the ``digest`` field it is about to hand out.
    """

    return _digest(document)


def _digest(document: Mapping[str, Any]) -> str:
    # ``run_id`` and ``report_file_name`` are derived from the wall clock, and two
    # runs a second apart over unchanged data must read as the same findings, so
    # neither the timestamp nor anything derived from it participates.
    volatile = ("run_id", "digest", "generated_at", "report_file_name")
    payload = {key: value for key, value in document.items() if key not in volatile}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def summarise(document: Mapping[str, Any]) -> str:
    """One line that names the groups, severities and counts a reader chose."""

    groups = "+".join(document["options"]["groups"])
    return (
        f"{document['totals']['checks_run']}/{document['totals']['checks_selected']} checks ran over "
        f"{len(document['projects'])} project(s) [{groups}], "
        f"{document['totals']['violations']} violation(s), digest {document['digest'][:12]}"
    )
