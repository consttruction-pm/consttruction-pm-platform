"""The Project Checker register: stored runs, read-back, and the HTML report (TOOLS-001).

The engine's own semantics live in ``test_project_checker.py``. What is proven here is what a
report has to survive: being written once, read back later, filtered by project, and rendered as
the HTML document Help index 454 describes. The database is still built from the DDL the
repositories declare, so the register is exercised against the shipped schema.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.project_checker import (
    CHECKS,
    CHECK_GROUPS,
    CONTRACT_VERSION,
    SEVERITY_LABELS,
    digest_of,
)
from construction_pm.project_checker_api import (
    OPEN_DECISIONS,
    ProjectCheckerApiError,
    ProjectCheckerService,
    RunRequest,
    run_id_for,
)
from construction_pm.project_checker_persistence import (
    MAX_LIST_LIMIT,
    ProjectCheckerPersistenceError,
    SQLiteProjectCheckerRunStore,
)
from construction_pm.project_checker_report import FULL_REPORT_ANCHOR, render_report_html
from test_project_checker import (
    _first_ddl,
    add_activity,
    add_assignment,
    add_project,
    add_wbs,
    clean_project,
    report,
)

TENANT = "T1"
PROJECT = "P1"


@pytest.fixture()
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    for table, module in {
        "activity_master": "activity_master_repository.py",
        "activity_wbs_assignment": "activity_master_repository.py",
        "wbs_master": "wbs_master_repository.py",
        "p6_baseline": "p6_baseline_repository.py",
        "resources": "resources/persistence.py",
        "resource_assignments": "resources/persistence.py",
        "p6_resource_assignment": "p6_resource_assignment_repository.py",
        "p6_resource_master": "p6_resource_master_repository.py",
        "project_lifecycle_projects": "postgres_project_lifecycle.py",
    }.items():
        connection.execute(_first_ddl(module, table))
    connection.commit()
    return connection


@pytest.fixture()
def store(conn: sqlite3.Connection) -> SQLiteProjectCheckerRunStore:
    register = SQLiteProjectCheckerRunStore(conn)
    register.initialize()
    return register


@pytest.fixture()
def service(conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore) -> ProjectCheckerService:
    clean_project(conn)
    return ProjectCheckerService(
        connection=conn, store=store, clock=lambda: datetime(2026, 12, 10, 9, 30, 42)
    )


def scope(project: str = PROJECT) -> BackendScope:
    return BackendScope(TENANT, project, 1)


# --------------------------------------------------------------------------- #
# The stored run                                                               #
# --------------------------------------------------------------------------- #


def test_digest_of_reports_what_the_builder_attached(conn: sqlite3.Connection) -> None:
    """The register's verification rests on a digest a caller can recompute."""

    clean_project(conn)
    document = report(conn)
    assert digest_of(document) == document["digest"]


def test_a_stored_run_reads_back_as_the_document_it_was(store: SQLiteProjectCheckerRunStore) -> None:
    document = report(store.connection, run_id="pc-one")
    summary = store.insert(document, actor_user_id="hasan")
    assert summary["run_id"] == "pc-one"
    assert summary["digest"] == document["digest"]
    assert summary["totals"]["violations"] == document["totals"]["violations"]
    assert summary["projects"] == (PROJECT,)
    assert summary["groups"] == tuple(CHECK_GROUPS)
    assert store.get(TENANT, "pc-one") == document


def test_the_shard_of_the_record_answers_the_register_question(
    store: SQLiteProjectCheckerRunStore,
) -> None:
    """Every number the run list shows is a column, so listing does not parse payloads."""

    document = report(store.connection, run_id="pc-cols")
    store.insert(document)
    row = store.connection.execute(
        "SELECT * FROM project_checker_runs WHERE run_id='pc-cols'"
    ).fetchone()
    columns = set(row.keys())
    assert {
        "groups",
        "priority_only",
        "errors_only",
        "report_file_name",
        "checks_run",
        "checks_not_run",
        "violations",
        "activities_scanned",
        "digest",
        "payload",
    } <= columns
    assert json.loads(row["payload"]) == document


def test_a_retried_request_stores_one_run(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    document = report(conn, run_id="pc-twice")
    first = store.insert(document, actor_user_id="hasan")
    again = store.insert(dict(document), actor_user_id="hasan")
    assert again["run_id"] == first["run_id"]
    assert store.list(TENANT) == (first,)


def test_a_run_id_reused_for_different_findings_is_refused(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    store.insert(report(conn, run_id="pc-clash"))
    add_assignment(conn, TENANT, PROJECT, "A100", "W-MISSING")
    changed = report(conn, run_id="pc-clash")
    with pytest.raises(ProjectCheckerPersistenceError) as refused:
        store.insert(changed)
    assert refused.value.code == "PROJECT_CHECKER_RUN_ID_CONFLICT"


def test_a_record_that_no_longer_matches_its_digest_is_not_served(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    """Silently serving a tampered or truncated report would be worse than serving nothing."""

    document = report(conn, run_id="pc-tampered")
    store.insert(document)
    sections = json.loads(json.dumps(document["sections"]))
    sections[0]["checks"] = []
    conn.execute(
        "UPDATE project_checker_runs SET payload=? WHERE run_id='pc-tampered'",
        (json.dumps({**document, "sections": sections}, sort_keys=True, default=str),),
    )
    conn.commit()
    with pytest.raises(ProjectCheckerPersistenceError) as refused:
        store.get(TENANT, "pc-tampered")
    assert refused.value.code == "PROJECT_CHECKER_DIGEST_MISMATCH"


def test_insert_refuses_an_unverifiable_document(conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore) -> None:
    document = report(conn, run_id="pc-bad")
    tampered = {**document, "digest": "0" * 64}
    with pytest.raises(ProjectCheckerPersistenceError) as refused:
        store.insert(tampered)
    assert refused.value.code == "PROJECT_CHECKER_DIGEST_MISMATCH"
    assert store.list(TENANT) == ()


def test_missing_identity_is_refused_before_anything_is_written(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    for run_id, code in (
        ("", "PROJECT_CHECKER_RUN_ID_REQUIRED"),
        ("pc-x", "PROJECT_CHECKER_TENANT_REQUIRED"),
    ):
        document = report(conn, run_id=run_id)
        if run_id:
            document = {**document, "tenant_id": ""}
        with pytest.raises(ProjectCheckerPersistenceError) as refused:
            store.insert(document)
        assert refused.value.code == code


def test_the_register_lists_newest_first_and_filters_by_project(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    add_project(conn, TENANT, "P2")
    add_wbs(conn, TENANT, "P2", "W2")
    add_activity(conn, TENANT, "P2", "A900")
    first = report(conn, run_id="r-early", project_ids=["P1"], generated_at=datetime(2026, 12, 1, 8, 0, 0))
    second = report(conn, run_id="r-late", project_ids=["P1", "P2"], generated_at=datetime(2026, 12, 9, 8, 0, 0))
    store.insert(first)
    store.insert(second)
    assert [entry["run_id"] for entry in store.list(TENANT)] == ["r-late", "r-early"]
    assert [entry["run_id"] for entry in store.list(TENANT, project_id="P2")] == ["r-late"]
    assert store.list(TENANT, project_id="P2")[0]["projects"] == ("P1", "P2")
    assert [entry["run_id"] for entry in store.list(TENANT, limit=1)] == ["r-late"]


def test_a_limit_outside_the_family_bounds_is_refused(
    store: SQLiteProjectCheckerRunStore,
) -> None:
    for limit in (0, MAX_LIST_LIMIT + 1):
        with pytest.raises(ProjectCheckerPersistenceError) as refused:
            store.list(TENANT, limit=limit)
        assert refused.value.code == "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE"


def test_find_by_digest_returns_the_run_that_reported_those_findings(
    conn: sqlite3.Connection, store: SQLiteProjectCheckerRunStore
) -> None:
    document = report(conn, run_id="pc-d")
    store.insert(document)
    assert store.find(TENANT, document["digest"])["run_id"] == "pc-d"
    assert store.find(TENANT, "f" * 64) is None


def test_the_register_works_on_a_connection_that_reads_tuples(tmp_path) -> None:
    """The store maps its own rows: the deployment's shared connection keeps reading tuples."""

    connection = sqlite3.connect(tmp_path / "shared.sqlite3")
    for table, module in {
        "activity_master": "activity_master_repository.py",
        "activity_wbs_assignment": "activity_master_repository.py",
        "wbs_master": "wbs_master_repository.py",
        "project_lifecycle_projects": "postgres_project_lifecycle.py",
    }.items():
        connection.execute(_first_ddl(module, table))
    connection.commit()
    assert connection.row_factory is None
    register = SQLiteProjectCheckerRunStore(connection)
    register.initialize()
    names = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {"project_checker_runs", "project_checker_run_projects"} <= names
    assert connection.execute("SELECT 1 UNION SELECT 2").fetchall()[0] == (1,)
    add_project(connection, TENANT, PROJECT)
    add_wbs(connection, TENANT, PROJECT, "W1")
    add_activity(connection, TENANT, PROJECT, "A100")
    document = report(connection, run_id="pc-tuple")
    register.insert(document)
    assert register.get(TENANT, "pc-tuple") == document
    assert register.list(TENANT)[0]["run_id"] == "pc-tuple"


# --------------------------------------------------------------------------- #
# The service                                                                  #
# --------------------------------------------------------------------------- #


def test_the_run_stores_itself_and_answers_with_the_path_to_its_report(
    service: ProjectCheckerService, store: SQLiteProjectCheckerRunStore
) -> None:
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT,)), actor_user_id="hasan")
    assert answer["run_id"].startswith("pc-")
    assert answer["actor_user_id"] == "hasan"
    assert answer["stored"] is True
    assert answer["report_html_path"] == (
        f"/api/projects/{PROJECT}/p6/project-checker/runs/{answer['run_id']}/report.html"
    )
    assert "checks ran" in answer["summary"]
    assert store.get(TENANT, answer["run_id"])["digest"] == answer["digest"]
    assert answer["register"]["run_id"] == answer["run_id"]


def test_the_run_identity_is_the_findings_and_the_second(
    service: ProjectCheckerService,
) -> None:
    first = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    again = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    assert first["run_id"] == again["run_id"]
    assert store_count(service) == 1


def store_count(service: ProjectCheckerService) -> int:
    return len(service.store.list(TENANT))


def test_run_id_for_is_deterministic() -> None:
    stamp = datetime(2026, 12, 10, 9, 30, 42)
    assert run_id_for(tenant_id=TENANT, generated_at=stamp, digest="abc") == run_id_for(
        tenant_id=TENANT, generated_at=stamp, digest="abc"
    )
    assert run_id_for(tenant_id=TENANT, generated_at=stamp, digest="abd") != run_id_for(
        tenant_id=TENANT, generated_at=stamp, digest="abc"
    )


def test_a_selection_without_the_opened_project_is_refused(service: ProjectCheckerService) -> None:
    with pytest.raises(ProjectCheckerApiError) as refused:
        service.run(scope(), RunRequest(project_ids=("P-OTHER",)))
    assert refused.value.code == "PROJECT_CHECKER_SCOPE_PROJECT_MISSING"


def test_a_project_the_tenant_does_not_have_cannot_be_checked(
    service: ProjectCheckerService,
) -> None:
    with pytest.raises(ProjectCheckerApiError) as refused:
        service.run(scope(), RunRequest(project_ids=(PROJECT, "P-GHOST")))
    assert refused.value.code == "PROJECT_CHECKER_PROJECT_UNKNOWN"
    assert refused.value.detail == {"project_ids": ["P-GHOST"]}


def test_the_dialog_row_lists_the_projects_the_registry_holds(
    service: ProjectCheckerService, conn: sqlite3.Connection
) -> None:
    add_project(conn, TENANT, "P2", name="Substation")
    add_project(conn, "T2", "P9", name="Other tenant")
    row = service.dialog_row(scope())
    assert [entry["project_id"] for entry in row["available_projects"]] == [PROJECT, "P2"]
    assert row["available_projects"][1]["name"] == "Substation"
    assert row["defaults"]["groups"] == list(CHECK_GROUPS)
    assert row["last_run"] is None
    service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    assert service.dialog_row(scope())["last_run"]["run_id"].startswith("pc-")


def test_the_project_list_falls_back_to_activities_without_a_registry(
    conn: sqlite3.Connection,
) -> None:
    """A store with no project rows still answers with what it can actually check."""

    conn.execute("DELETE FROM project_lifecycle_projects")
    conn.commit()
    add_activity(conn, TENANT, "P7", "A10")
    register = SQLiteProjectCheckerRunStore(conn)
    register.initialize()
    service = ProjectCheckerService(connection=conn, store=register)
    assert [entry["project_id"] for entry in service.available_projects(scope("P7"))] == ["P7"]


def test_the_catalogue_names_every_check_with_the_statement_it_runs(
    service: ProjectCheckerService,
) -> None:
    catalogue = service.catalogue()
    assert catalogue["contract"] == CONTRACT_VERSION
    assert [group["group"] for group in catalogue["groups"]] == list(CHECK_GROUPS)
    assert [entry["severity"] for entry in catalogue["severities"]] == [1, 2, 3, 4]
    assert catalogue["priority_threshold"] == 3
    assert [entry["check_id"] for entry in catalogue["checks"]] == [
        check.check_id for check in CHECKS
    ]
    for entry in catalogue["checks"]:
        assert entry["sql"].upper().startswith("SELECT")
        assert entry["severity_label"] == SEVERITY_LABELS[entry["severity"]]
        assert entry["group_label"]
    assert [entry["topic"] for entry in catalogue["open_decisions"]] == [
        entry["topic"] for entry in OPEN_DECISIONS
    ]
    for entry in catalogue["open_decisions"]:
        # A divergence is a proposal: both choices and their cost have to be on the page.
        assert set(entry) >= {
            "clause",
            "implemented_today",
            "option_a_implement",
            "option_a_cost",
            "option_b_diverge",
            "option_b_consequence",
        }
        assert entry["option_a_cost"] and entry["option_b_consequence"]


def test_an_unknown_run_is_not_found_rather_than_empty(
    service: ProjectCheckerService,
) -> None:
    with pytest.raises(ProjectCheckerApiError) as refused:
        service.open_run(scope(), "pc-nope")
    assert refused.value.code == "PROJECT_CHECKER_RUN_NOT_FOUND"
    with pytest.raises(ProjectCheckerApiError) as blank:
        service.open_run(scope(), "  ")
    assert blank.value.code == "PROJECT_CHECKER_RUN_ID_REQUIRED"


def test_the_run_list_covers_the_opened_project_only(
    service: ProjectCheckerService, conn: sqlite3.Connection
) -> None:
    add_project(conn, TENANT, "P2")
    service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    with pytest.raises(ProjectCheckerApiError) as refused:
        service.list_runs(scope(), project_id="P2")
    assert refused.value.code == "CROSS_SCOPE_ACCESS"
    assert service.list_runs(scope())["runs"][0]["projects"] == (PROJECT,)


def test_the_request_envelope_reads_the_dialog_options(
    service: ProjectCheckerService,
) -> None:
    request = RunRequest.from_payload(
        {
            "project_ids": [PROJECT, "P2"],
            "groups": "business_rule,foreign_key",
            "priority_only": "true",
            "errors_only": 0,
            "group_by_options": "no",
        },
        default_project_id=PROJECT,
    )
    assert request.project_ids == (PROJECT, "P2")
    assert request.groups == ("business_rule", "foreign_key")
    assert request.priority_only and not request.errors_only
    assert not request.group_by_options
    assert RunRequest.from_payload({}, default_project_id="P9").project_ids == ("P9",)
    with pytest.raises(ProjectCheckerApiError) as refused:
        RunRequest.from_payload({"groups": 5}, default_project_id=PROJECT)
    assert refused.value.code == "PROJECT_CHECKER_GROUP_LIST_INVALID"


# --------------------------------------------------------------------------- #
# The report document (Help index 454)                                         #
# --------------------------------------------------------------------------- #


def test_the_report_leads_with_the_overview_grid_and_a_link_to_the_whole_thing(
    service: ProjectCheckerService,
) -> None:
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    html = service.report_html(scope(), answer["run_id"])
    assert html.startswith("<!doctype html>")
    assert 'id="overview"' in html and "<table>" in html
    for group in CHECK_GROUPS:
        assert group in html
    for label in SEVERITY_LABELS.values():
        assert label in html
    assert 'href="#' + FULL_REPORT_ANCHOR + '"' in html
    assert 'id="' + FULL_REPORT_ANCHOR + '"' in html
    # Every cross-section number links somewhere in the document.
    assert 'href="#group-business_rule-severity-1"' in html


def test_each_check_in_the_report_carries_the_sql_it_ran_and_its_finding_or_cleanliness(
    conn: sqlite3.Connection, service: ProjectCheckerService
) -> None:
    add_assignment(conn, TENANT, PROJECT, "A100", "W-MISSING")
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    html = service.report_html(scope(), answer["run_id"])
    assert "<pre>" in html and "SELECT" in html
    assert "FK-01" in html and "A100" in html
    assert "No violations found." in html  # errors_only was cleared
    for entry in answer["sections"][0]["checks"]:
        assert f'id="check-{entry["check_id"]}"' in html


def test_the_report_honours_the_options_it_was_run_with(
    conn: sqlite3.Connection, service: ProjectCheckerService
) -> None:
    grouped = service.run(scope(), RunRequest(project_ids=(PROJECT,), group_by_options=True))
    flat = service.run(
        scope(),
        RunRequest(
            project_ids=(PROJECT,),
            groups=("business_rule",),
            group_by_options=False,
            errors_only=True,
        ),
    )
    grouped_html = service.report_html(scope(), grouped["run_id"])
    flat_html = service.report_html(scope(), flat["run_id"])
    assert "<details open>" in grouped_html and "1. BR-01" in grouped_html
    assert "<details open>" not in flat_html
    assert "Check groups" in flat_html and "business_rule" in flat_html
    assert "flat list, all severities, errors only" in flat_html


def test_a_finding_is_escaped_not_executed(service: ProjectCheckerService, conn: sqlite3.Connection) -> None:
    """Report subjects come from stored data, so they cannot be markup."""

    add_project(conn, TENANT, "P2")
    for project in (PROJECT, "P2"):
        conn.execute(
            "INSERT INTO p6_baseline (tenant_id, project_id, project_revision, baseline_id, name,"
            " baseline_type, source_revision, created_at) VALUES (?, ?, 1, ?, ?,"
            " 'primary', 1, '2026-01-01T00:00:00')",
            (TENANT, project, "B-" + project, "<script>alert(1)</script>"),
        )
    conn.commit()
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT, "P2")))
    assert answer["totals"]["violations"] >= 1
    html = service.report_html(scope(), answer["run_id"])
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_the_rendered_report_is_the_stored_one(
    service: ProjectCheckerService, store: SQLiteProjectCheckerRunStore
) -> None:
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    stored = store.get(TENANT, answer["run_id"])
    assert render_report_html(stored) == render_report_html(answer)


def test_the_served_report_carries_both_options_for_every_open_decision(
    service: ProjectCheckerService,
) -> None:
    answer = service.run(scope(), RunRequest(project_ids=(PROJECT,)))
    html = service.report_html(scope(), answer["run_id"])
    assert "Open decisions" in html
    assert "Option A — implement" in html and "Its consequence" in html
    for entry in OPEN_DECISIONS:
        assert entry["topic"] in html
        assert entry["option_a_cost"][:24] in html
    bare = render_report_html(answer)
    assert "Open decisions" not in bare  # the block is added by the server, not the document
