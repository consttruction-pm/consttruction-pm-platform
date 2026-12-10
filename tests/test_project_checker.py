"""The Project Checker's option semantics, checked over a real SQLite database.

Every rule asserted here is Help v26's, not the implementation's: G57535-02 Ch.11,
``pages.txt`` indices 452-454 (printed "Page 29 of 31" to "Page 31 of 31"). The
database is built from the DDL the repositories declare, so a column that moves in a
repository breaks these tests rather than passing silently.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from construction_pm.project_checker import (
    BUSINESS_RULE_CHECKS,
    CHECKS,
    CHECK_GROUPS,
    CONTRACT_VERSION,
    FOREIGN_KEY_CHECKS,
    SEVERITY_LABELS,
    UNIQUE_KEY_CHECKS,
    ProjectCheckerRefusal,
    build_report,
    digest_of,
    report_file_name,
    summarise,
)

SRC = Path(__file__).resolve().parents[1] / "src" / "construction_pm"

#: Where each table the checker reads is declared. The test creates the table from
#: that source text so the checker's statements are validated against the shipped
#: schema rather than a hand-copied approximation.
DDL_SOURCES: dict[str, str] = {
    "activity_master": "activity_master_repository.py",
    "activity_wbs_assignment": "activity_master_repository.py",
    "wbs_master": "wbs_master_repository.py",
    "relationship_master": "relationship_master_repository.py",
    "resources": "resources/persistence.py",
    "resource_assignments": "resources/persistence.py",
    "p6_resource_assignment": "p6_resource_assignment_repository.py",
    "p6_resource_master": "p6_resource_master_repository.py",
    "p6_code_definition": "p6_code_repository.py",
    "p6_code_assignment": "p6_code_assignment_repository.py",
    "p6_baseline": "p6_baseline_repository.py",
    "p6_baseline_activity": "p6_baseline_activity_repository.py",
    "activity_progress_event": "activity_progress_history.py",
    "project_lifecycle_projects": "postgres_project_lifecycle.py",
}


def _first_ddl(module: str, table: str) -> str:
    text = (SRC / module).read_text(encoding="utf-8", errors="replace")
    marker = "CREATE TABLE IF NOT EXISTS " + table
    start = text.index(marker)
    open_at = text.index("(", start)
    depth = 0
    for index in range(open_at, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise AssertionError(f"unterminated CREATE TABLE for {table} in {module}")


@pytest.fixture()
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for table, module in DDL_SOURCES.items():
        conn.execute(_first_ddl(module, table))
    conn.commit()
    return conn


def add_project(conn: sqlite3.Connection, tenant: str, project: str, **kwargs: object) -> None:
    conn.execute(
        "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) VALUES (?, ?, ?)",
        (tenant, project, kwargs.get("name") or project),
    )
    conn.commit()


def add_activity(
    conn: sqlite3.Connection,
    tenant: str,
    project: str,
    activity_id: str,
    **columns: object,
) -> None:
    fields = {
        "tenant_id": tenant,
        "project_id": project,
        "project_revision": 1,
        "activity_id": activity_id,
        "duration_value": "5d",
        "duration_unit": "d",
        "record_revision": 1,
        **columns,
    }
    names = ", ".join(fields)
    marks = ", ".join("?" for _ in fields)
    conn.execute(
        f"INSERT INTO activity_master ({names}) VALUES ({marks})",
        tuple(fields.values()),
    )
    conn.commit()


def add_wbs(conn: sqlite3.Connection, tenant: str, project: str, wbs_id: str) -> None:
    conn.execute(
        "INSERT INTO wbs_master (tenant_id, project_id, project_revision, wbs_id, parent_kind,"
        " parent_wbs_id, code, name, sequence_number, record_revision)"
        " VALUES (?, ?, 1, ?, 'project', NULL, ?, ?, 1, 1)",
        (tenant, project, wbs_id, wbs_id, wbs_id),
    )
    conn.commit()


def add_assignment(conn: sqlite3.Connection, tenant: str, project: str, activity: str, wbs: str) -> None:
    conn.execute(
        "INSERT INTO activity_wbs_assignment (tenant_id, project_id, activity_id, wbs_id) VALUES (?, ?, ?, ?)",
        (tenant, project, activity, wbs),
    )
    conn.commit()


def clean_project(conn: sqlite3.Connection, tenant: str = "T1", project: str = "P1") -> None:
    """A project with consistent data, so a finding can only come from what a test adds."""

    add_project(conn, tenant, project)
    add_wbs(conn, tenant, project, "W1")
    add_activity(conn, tenant, project, "A100", actual_start="2026-01-05", actual_finish="2026-01-09")


def report(conn: sqlite3.Connection, **kwargs: object) -> dict:
    arguments: dict = {"tenant_id": "T1", "project_ids": ["P1"], "generated_at": datetime(2026, 12, 10, 9, 30, 42)}
    arguments.update(kwargs)
    return build_report(conn, **arguments)  # type: ignore[arg-type]


def checks_in(document: dict) -> dict[str, dict]:
    return {check["check_id"]: check for section in document["sections"] for check in section["checks"]}


# --------------------------------------------------------------------------- #
# The rule set itself                                                           #
# --------------------------------------------------------------------------- #


def test_the_contract_names_the_three_groups_and_four_severities() -> None:
    assert CONTRACT_VERSION == "cubi-project-checker.v1"
    assert CHECK_GROUPS == ("business_rule", "foreign_key", "unique_key")
    assert SEVERITY_LABELS == {1: "Important", 2: "Significant", 3: "Moderate", 4: "Low"}
    assert len(CHECKS) == len(BUSINESS_RULE_CHECKS) + len(FOREIGN_KEY_CHECKS) + len(UNIQUE_KEY_CHECKS)
    assert len({check.check_id for check in CHECKS}) == len(CHECKS)


def test_every_check_carries_the_statement_it_runs() -> None:
    """Help index 454: "You can view the SQL query used to check for each report criteria"."""

    for check in CHECKS:
        assert check.group in CHECK_GROUPS
        assert check.severity in SEVERITY_LABELS
        assert check.sql.upper().startswith("SELECT")
        assert check.requires, check.check_id
        if check.global_scope:
            assert ":tenant" not in check.sql, check.check_id
        else:
            assert ":tenant" in check.sql, check.check_id


def test_help_names_a_primary_resource_rule_and_this_build_reports_it_as_low() -> None:
    """The baseline, primary-resource and duplicate-ID examples of index 453 are all present."""

    by_id = {check.check_id: check for check in CHECKS}
    assert "one project at a time" in by_id["BR-01"].basis
    assert "primary resource" in by_id["BR-07"].basis
    assert by_id["BR-07"].severity == 4
    assert "same ID in the same project" in by_id["UK-01"].basis
    assert "two projects with the same" in by_id["UK-02"].basis


def test_the_statements_run_against_the_schema_the_repositories_declare(db: sqlite3.Connection) -> None:
    """A column that moves in a repository fails here, not in a deployed report."""

    clean_project(db)
    document = report(db)
    for check_id, entry in checks_in(document).items():
        assert entry["status"] == "ran", f"{check_id} did not run: {entry['findings']}"
    assert document["totals"]["checks_not_run"] == 0


# --------------------------------------------------------------------------- #
# Findings, per group                                                          #
# --------------------------------------------------------------------------- #


def test_an_activity_pointing_at_a_missing_wbs_element_is_reported_against_that_activity(
    db: sqlite3.Connection,
) -> None:
    clean_project(db)
    add_assignment(db, "T1", "P1", "A100", "W-MISSING")
    entry = checks_in(report(db))["FK-01"]
    assert entry["violation_count"] == 1
    assert entry["findings"][0]["subject"] == "A100"
    assert entry["findings"][0]["activity_id"] == "A100"
    assert "W-MISSING" in entry["findings"][0]["detail"]
    assert entry["per_project"] == {"P1": 1}


def test_a_baseline_shared_by_two_projects_violates_the_business_rule(db: sqlite3.Connection) -> None:
    clean_project(db)
    add_project(db, "T1", "P2")
    for project in ("P1", "P2"):
        db.execute(
            "INSERT INTO p6_baseline (tenant_id, project_id, project_revision, baseline_id, name,"
            " baseline_type, source_revision, created_at) VALUES (?, ?, 1, ?, 'Design Baseline',"
            " 'primary', 1, '2026-01-01T00:00:00')",
            ("T1", project, "B-" + project),
        )
    db.commit()
    entry = checks_in(report(db))["BR-01"]
    assert entry["violation_count"] == 1
    assert entry["findings"][0]["subject"] == "Design Baseline"
    assert set(entry["findings"][0]["detail"].split(",")) == {"P1", "P2"}


def test_an_assigned_activity_without_a_primary_marker_is_a_severity_four_finding(
    db: sqlite3.Connection,
) -> None:
    clean_project(db)
    db.execute(
        "INSERT INTO p6_resource_assignment (tenant_id, project_id, project_revision, assignment_id,"
        " activity_id, resource_id) VALUES ('T1','P1',1,'AS1','A100','R1')"
    )
    db.commit()
    entry = checks_in(report(db))["BR-07"]
    assert entry["severity"] == 4 and entry["severity_label"] == "Low"
    assert entry["findings"][0]["subject"] == "A100"
    assert "none marked primary" in entry["findings"][0]["detail"]


def test_a_self_relationship_and_a_reversed_actual_are_both_named(db: sqlite3.Connection) -> None:
    clean_project(db)
    add_activity(db, "T1", "P1", "A200", actual_start="2026-02-10", actual_finish="2026-02-02")
    db.execute(
        "INSERT INTO relationship_master (tenant_id, project_id, project_revision, relationship_id,"
        " predecessor_id, successor_id, relationship_type, lag_value, lag_unit, record_revision)"
        " VALUES ('T1','P1',1,'RL1','A100','A100','FS','0','d',1)"
    )
    db.commit()
    entries = checks_in(report(db))
    assert [finding["subject"] for finding in entries["BR-02"]["findings"]] == ["A100"]
    reversed_dates = {finding["subject"] for finding in entries["BR-03"]["findings"]}
    assert reversed_dates == {"A200"}


def test_a_progress_event_for_a_deleted_activity_is_an_orphan(db: sqlite3.Connection) -> None:
    clean_project(db)
    db.execute(
        "INSERT INTO activity_progress_event (tenant_id, project_id, event_id, activity_id, recorded_at,"
        " actor_user_id, from_record_revision, to_record_revision, changes_json, findings_json)"
        " VALUES ('T1','P1','E1','A-GONE','2026-03-01T00:00:00','u1',1,2,'{}','[]')"
    )
    db.commit()
    entry = checks_in(report(db))["FK-07"]
    assert entry["findings"][0]["activity_id"] == "A-GONE"


# --------------------------------------------------------------------------- #
# The options of the dialog                                                    #
# --------------------------------------------------------------------------- #


def test_no_project_selected_is_refused_before_anything_runs(db: sqlite3.Connection) -> None:
    with pytest.raises(ProjectCheckerRefusal) as refused:
        report(db, project_ids=[])
    assert refused.value.code == "PROJECT_CHECKER_NO_PROJECT"


def test_an_unknown_group_and_a_repeated_project_are_refused(db: sqlite3.Connection) -> None:
    clean_project(db)
    with pytest.raises(ProjectCheckerRefusal) as unknown:
        report(db, groups=["cost_check"])
    assert unknown.value.code == "PROJECT_CHECKER_UNKNOWN_GROUP"
    with pytest.raises(ProjectCheckerRefusal) as empty:
        report(db, groups=[])
    assert empty.value.code == "PROJECT_CHECKER_NO_GROUP"
    with pytest.raises(ProjectCheckerRefusal) as twice:
        report(db, project_ids=["P1", "P1"])
    assert twice.value.code == "PROJECT_CHECKER_DUPLICATE_PROJECT"


def test_an_unselected_group_is_skipped_by_group_and_not_silently_absent(db: sqlite3.Connection) -> None:
    clean_project(db)
    document = report(db, groups=["foreign_key"])
    assert [section["group"] for section in document["sections"]] == ["foreign_key"]
    skipped = {entry["check_id"]: entry["reason"] for entry in document["skipped"]}
    for check in BUSINESS_RULE_CHECKS + UNIQUE_KEY_CHECKS:
        assert skipped[check.check_id] == "group"
    assert not [entry for entry in document["skipped"] if entry["reason"] == "priority"]


def test_priority_only_drops_severity_three_and_four_from_the_run_and_the_grid(db: sqlite3.Connection) -> None:
    clean_project(db)
    full = report(db)
    priority = report(db, priority_only=True)
    skipped = {entry["check_id"] for entry in priority["skipped"]}
    for check in CHECKS:
        if check.severity >= 3:
            assert skipped & {check.check_id}, check.check_id
        else:
            assert check.check_id not in skipped
    assert all(cell["checks"] == 0 for cell in priority["overview"] if cell["severity"] >= 3)
    heavy = {(check.group, check.severity) for check in CHECKS if check.severity >= 3}
    occupied = {(cell["group"], cell["severity"]) for cell in full["overview"] if cell["checks"] > 0}
    assert occupied <= {(check.group, check.severity) for check in CHECKS}
    assert occupied & heavy
    assert any(cell["checks"] > 0 for cell in full["overview"] if cell["severity"] <= 2)
    assert priority["totals"]["checks_run"] < full["totals"]["checks_run"]


def test_survivors_keep_their_identity_when_priority_only_changes_the_set(db: sqlite3.Connection) -> None:
    clean_project(db)
    priority = checks_in(report(db, priority_only=True))
    full = checks_in(report(db))
    for check_id, entry in priority.items():
        assert full[check_id]["sql"] == entry["sql"]
        assert full[check_id]["severity"] == entry["severity"]


def test_errors_only_removes_clean_checks_but_a_full_run_reports_them(db: sqlite3.Connection) -> None:
    clean_project(db)
    full = checks_in(report(db))
    errors = checks_in(report(db, errors_only=True))
    clean_ids = {check_id for check_id, entry in full.items() if entry["violation_count"] == 0}
    assert clean_ids, "a healthy project should produce at least one clean check"
    assert not (set(errors) & clean_ids)
    assert set(errors) <= set(full)
    for check_id, entry in errors.items():
        assert entry["violation_count"] > 0
    assert report(db, errors_only=True)["totals"]["checks_run"] == report(db)["totals"]["checks_run"]


def test_grouping_numbers_checks_per_section_and_the_flat_list_carries_no_numbers(
    db: sqlite3.Connection,
) -> None:
    clean_project(db)
    grouped = report(db)
    for section in grouped["sections"]:
        assert [check["number"] for check in section["checks"]] == list(
            range(1, len(section["checks"]) + 1)
        )
    flat_document = report(db, group_by_options=False)
    assert all(check["number"] is None for section in flat_document["sections"] for check in section["checks"])
    assert [entry["check_id"] for entry in flat_document["flat"]] == [
        check["check_id"] for section in flat_document["sections"] for check in section["checks"]
    ]


def test_the_overview_grid_is_the_group_by_severity_cross_section(db: sqlite3.Connection) -> None:
    clean_project(db)
    document = report(db)
    assert [(cell["group"], cell["severity"]) for cell in document["overview"]] == [
        (group, severity) for group in CHECK_GROUPS for severity in (1, 2, 3, 4)
    ]
    assert sum(cell["violations"] for cell in document["overview"]) == document["totals"]["violations"]
    assert sum(cell["checks"] for cell in document["overview"]) == sum(
        len(section["checks"]) for section in document["sections"]
    )
    assert sum(cell["checks"] for cell in document["overview"]) > 0


# --------------------------------------------------------------------------- #
# Identity of the report                                                        #
# --------------------------------------------------------------------------- #


def test_the_file_name_follows_the_overwrite_choice(db: sqlite3.Connection) -> None:
    stamp = datetime(2023, 4, 17, 9, 30, 42)
    assert report_file_name(stamp, True) == "ProjectCheckReport.html"
    # Help's own example ("ProjectCheckReport202304017093042.html") repeats the day
    # twice; the rule it states is "the date and time in reversal notation", which is
    # the 14-digit form asserted here, and the divergence is logged in the unit doc.
    assert report_file_name(stamp, False) == "ProjectCheckReport20230417093042.html"
    assert report(db, overwrite_existing=False)["report_file_name"].endswith("20261210093042.html")


def test_the_digest_covers_the_findings_and_not_the_run_identity(db: sqlite3.Connection) -> None:
    clean_project(db)
    first = report(db, run_id="R1")
    again = report(db, run_id="R2")
    assert first["digest"] == again["digest"]
    add_assignment(db, "T1", "P1", "A100", "W-GONE")
    changed = report(db, run_id="R1")
    assert changed["digest"] != first["digest"]
    assert changed["totals"]["violations"] > first["totals"]["violations"]


def test_a_missing_table_is_reported_as_not_run_rather_than_raising(tmp_path: Path) -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(_first_ddl("activity_master_repository.py", "activity_master"))
    conn.commit()
    document = build_report(conn, tenant_id="T1", project_ids=["P1"], generated_at=datetime(2026, 12, 10))
    entries = checks_in(document)
    assert entries["BR-01"]["status"] == "table_absent"
    assert entries["UK-01"]["status"] == "ran"
    assert document["totals"]["checks_not_run"] > 0
    assert document["totals"]["checks_run"] < document["totals"]["checks_selected"]
    assert "absent" in entries["BR-01"]["findings"][0]["detail"]
    # The explanatory row is a statement about the database, not about the project's
    # data, so it never inflates the violation counts the report headlines.
    assert entries["BR-01"]["violation_count"] == 0
    assert document["totals"]["violations"] == 0
    assert sum(cell["violations"] for cell in document["overview"]) == 0


def test_the_clock_does_not_change_what_the_findings_are(db: sqlite3.Connection) -> None:
    clean_project(db)
    add_assignment(db, "T1", "P1", "A100", "W-GONE")
    first = report(db, generated_at=datetime(2026, 12, 10, 9, 0, 0), overwrite_existing=False)
    again = report(db, generated_at=datetime(2026, 12, 10, 9, 0, 31), overwrite_existing=False)
    assert first["report_file_name"] != again["report_file_name"]
    assert first["digest"] == again["digest"]
    assert digest_of(again) == again["digest"]


def test_the_report_counts_the_activities_it_scanned(db: sqlite3.Connection) -> None:
    clean_project(db)
    add_activity(db, "T1", "P1", "A200")
    add_activity(db, "T1", "P2", "A300")
    add_project(db, "T1", "P2")
    document = report(db)
    assert document["totals"]["activities_scanned"] == 2
    both = report(db, project_ids=["P1", "P2"])
    assert both["totals"]["activities_scanned"] == 3
    assert len(both["projects"]) == 2


def test_the_summary_line_names_the_groups_and_the_digest(db: sqlite3.Connection) -> None:
    clean_project(db)
    line = summarise(report(db, groups=["business_rule", "foreign_key"]))
    assert "business_rule+foreign_key" in line
    assert "digest" in line and "checks ran" in line
