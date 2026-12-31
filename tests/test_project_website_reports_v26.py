"""PUB-001c: Help's Reports tab publishes the project's reports with their latest stored run.

Two printed pages carry the rule. Ch.10 "Publish Projects as Web Site", printed p. 3 of 5, step 10
(``pages.txt:22841``): "Click the Reports tab and specify which reports to include in the Web site."
Ch.14 "Reports tab - Publish Project Web Site dialog box", printed p. 129 of 187
(``pages.txt:34716-34718``): "Include in project web site: Mark to include reports on the project Web
site." / "Report Name: Specify the reports you want to include on the project Web site." The chapter's own
"Publish reports on a Project Website" procedure (``pages.txt:22872``) marks that checkbox (``:22878``),
assigns the names (``:22879-22880``), and closes — printed p. 4 of 5 (``:22892-22894``) — with "The reports
are added to the project Web site's HTML folder.", so the pages have to be served back out of the site.

A report is not a layout. What a layout carries is a column set over the snapshot; what a report carries
is a *run* the project already stored. That difference is why these legs hold three things the Graphics
suite has no equivalent for: the assignment publishes the stored cells rather than a freshly computed
result, the tab's stamp ("never run" / "2 row(s)") has to be the deployment's fact and not an artefact of
the read that feeds it, and an oversized run discloses how many rows it left out instead of silently
truncating the operator's report.
"""

from __future__ import annotations

import ast
import inspect
import pathlib
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.deployment import migrations as migrations_module
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.http.production_composition import _ComposedWebsiteReports
from construction_pm.http.project_website_routes import ProjectWebsiteHttpRoutes
from construction_pm.project_website import (
    MAX_REPORT_ROWS_PUBLISHED,
    InMemoryProjectWebsiteRegister,
    P6_PROJECT_WEBSITE_CONTRACT,
    ProjectWebsiteError,
    ProjectWebsiteService,
    WebsiteLayout,
    WebsiteLayouts,
    WebsiteReport,
    default_scheme,
    normalize_layout_selection,
    render_project_website,
    reports_enabled,
)
from construction_pm.project_website_persistence import SqliteProjectWebsiteRegister, _SITE_DDL
from construction_pm.report_persistence import SUBJECT_LABELS
from tests.test_project_website import SNAPSHOT, Context, publish_payload
from tests.test_project_website_routes import (
    BASE,
    AdministrationApi,
    Gateway,
    RecordingAudit,
    call,
)

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)

# Two subjects: one report the project has run and stored cells for, one it has never run. The stored run
# carries a cell holding markup and a cell the definition prints empty, so the page proves the cells were
# reduced to display text rather than repr'd.
REPORT_RUN = WebsiteReport(
    "rpt-late",
    "<b>Late</b> Activities",
    "activities",
    (("activity_id", "Activity ID"), ("name", "Activity Name"), ("percent_complete", "Percent Complete")),
    (("A100", "<b>Pour</b> deck", "40"), ("A200", "Backfill", "75")),
    run_id="RUN-rpt-late-2",
    generated_at="2026-12-19T18:00:00+00:00",
    generated_by="u7",
    stored_row_count=2,
)
REPORT_NEVER_RUN = WebsiteReport(
    "rpt-risk",
    "Risk Register",
    "risks",
    (("risk_id", "Risk ID"), ("title", "Title")),
)


def report_source(**overrides: Any):
    """A deployment's report read that records the ``wanted`` each caller passed it."""

    offered = tuple(overrides.get("pool", (REPORT_RUN, REPORT_NEVER_RUN)))
    seen: list[tuple[Any, Any, Any]] = []

    def source(context: Any, auth_context: Any, wanted: Any) -> tuple[WebsiteReport, ...]:
        seen.append((context, auth_context, wanted))
        if not wanted:
            return offered
        wanted_ids = {str(entry) for entry in wanted}
        return tuple(report for report in offered if report.report_id in wanted_ids)

    source.seen = seen  # type: ignore[attr-defined]
    return source


def service(*, reports: Any = None, register: Any = None) -> ProjectWebsiteService:
    return ProjectWebsiteService(
        register or InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
        report_source=reports if reports is not None else report_source(),
    )


# --------------------------------------------------------------------------- the tick


def test_the_reports_switch_only_answers_a_boolean() -> None:
    """The payload box is a checkbox, so 0/1 are refused exactly as the other flags refuse them."""

    assert reports_enabled(None) is False
    assert reports_enabled(True) is True
    assert reports_enabled(False) is False
    for bad in (0, 1, "yes", [True], {"on": True}):
        with pytest.raises(ProjectWebsiteError) as exc:
            reports_enabled(bad)
        assert exc.value.code == "INVALID_WEBSITE_INCLUDE_REPORTS"


def test_the_report_ids_reuse_the_selection_rule_and_name_their_own_field() -> None:
    assert normalize_layout_selection(None, field="report_ids") == ()
    assert normalize_layout_selection([], field="report_ids") == ()
    assert normalize_layout_selection(["b", "a", "b"], field="report_ids") == ("b", "a")
    for bad in ({"a": 1}, "not-a-list", [12], [None], ["   "]):
        with pytest.raises(ProjectWebsiteError) as exc:
            normalize_layout_selection(bad, field="report_ids")
        assert exc.value.code == "INVALID_WEBSITE_REPORT_IDS"
        assert exc.value.detail == {"field": "report_ids"}


# --------------------------------------------------------------------------- the additive boundary


def test_an_unassigned_site_publishes_the_pages_this_register_always_published() -> None:
    """Scope discipline: the tab exists, so a site that does not use it must not change shape."""

    svc = service()
    plain = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]
    ticked_off = svc.publish(
        Context(),
        object(),
        publish_payload(directory="second", include_reports=False, report_ids=[]),
        actor_id="u1",
    )["website"]
    assert plain["page_count"] == ticked_off["page_count"] == 8
    assert plain["include_reports"] is False
    assert plain["report_ids"] == []
    a = svc.site("T1", "P1", plain["website_id"]).files
    b = svc.site("T1", "P1", ticked_off["website_id"]).files
    assert sorted(a) == sorted(b)
    assert not [name for name in a if name.startswith("reports/")]
    assert "reports/index.html" not in a["index.html"]
    # Identical body, different directory: the reports code path leaves no trace of itself.
    assert a["index.html"].replace("riverside-site", "second") == b["index.html"]


def test_the_assigned_reports_publish_one_page_each_over_their_stored_run() -> None:
    svc = service()
    website = svc.publish(
        Context(),
        object(),
        publish_payload(
            topics=["general", "dates"],
            include_reports=True,
            report_ids=["rpt-late", "rpt-risk"],
        ),
        actor_id="u1",
    )["website"]
    assert website["include_reports"] is True
    assert website["report_ids"] == ["rpt-late", "rpt-risk"]
    assert website["page_count"] == 11  # the plain eight, plus the group index and two report pages

    files = svc.site("T1", "P1", website["website_id"]).files
    assert sorted(name for name in files if name.startswith("reports/")) == [
        "reports/1.html",
        "reports/2.html",
        "reports/index.html",
    ]
    index = files["index.html"]
    assert '<a href="reports/index.html">Reports</a> — 2 report(s)' in index

    group = files["reports/index.html"]
    assert "Reports assigned to this Web site (2)" in group
    assert '<a href="1.html">' in group and "2 stored row(s)" in group and "0 stored row(s)" in group
    assert "Activities report, 3 column(s)" in group and "Risks report, 2 column(s)" in group

    # The report page prints the run the project stored, under the definition's own column order.
    report = files["reports/1.html"]
    assert "<th>Activity ID</th>" in report and "<th>Percent Complete</th>" in report
    assert "<td>A100</td>" in report and "<td>40</td>" in report and "<td>75</td>" in report
    assert "run RUN-rpt-late-2 on 2026-12-19T18:00:00+00:00 by u7" in report
    assert "All reports" in report and "../index.html" in report
    assert "<script" not in report
    # Both the report's name and a cell that holds markup print escaped, like every other title.
    assert "&lt;b&gt;Late&lt;/b&gt; Activities" in report and "<b>Late</b>" not in report
    assert "&lt;b&gt;Pour&lt;/b&gt; deck" in report and "<b>Pour</b>" not in report

    # A report with no stored run is published as exactly that, not as an empty table that reads as zero.
    never = files["reports/2.html"]
    assert "<h2>Risk Register</h2>" in never
    assert "Risks report, never run" in never
    assert "has never been run for this project" in never
    assert "<table" not in never

    # The publish asked for the run state of the ids it carries, and of nothing else.
    assert [entry[2] for entry in svc._report_source.seen] == [("rpt-late", "rpt-risk")]  # type: ignore[attr-defined]


def test_a_report_whose_latest_run_answered_no_rows_says_the_run_rather_than_never_run() -> None:
    empty = replace(REPORT_RUN, rows=(), stored_row_count=0)
    svc = service(reports=report_source(pool=(empty,)))
    website = svc.publish(
        Context(), object(), publish_payload(include_reports=True, report_ids=["rpt-late"]), actor_id="u1"
    )["website"]
    page = svc.site("T1", "P1", website["website_id"]).files["reports/1.html"]
    assert "The latest run (RUN-rpt-late-2) returned no rows." in page
    assert "never been run" not in page


def test_a_run_larger_than_the_printing_cap_discloses_what_it_left_out() -> None:
    rows = tuple((f"A{index:04d}", f"Activity {index}", "50") for index in range(MAX_REPORT_ROWS_PUBLISHED + 1))
    big = replace(REPORT_RUN, rows=rows, stored_row_count=len(rows))
    svc = service(reports=report_source(pool=(big,)))
    website = svc.publish(
        Context(), object(), publish_payload(include_reports=True, report_ids=["rpt-late"]), actor_id="u1"
    )["website"]
    files = svc.site("T1", "P1", website["website_id"]).files
    page = files["reports/1.html"]
    assert f"showing the first {MAX_REPORT_ROWS_PUBLISHED} of {MAX_REPORT_ROWS_PUBLISHED + 1} rows" in page
    assert page.count("<td>") == MAX_REPORT_ROWS_PUBLISHED * 3
    assert f"{MAX_REPORT_ROWS_PUBLISHED + 1} stored row(s)" in files["reports/index.html"]


def test_the_order_the_dialog_assigned_is_the_order_the_site_prints() -> None:
    svc = service()
    website = svc.publish(
        Context(),
        object(),
        publish_payload(include_reports=True, report_ids=["rpt-risk", "rpt-late"]),
        actor_id="u1",
    )["website"]
    files = svc.site("T1", "P1", website["website_id"]).files
    assert "<h2>Risk Register</h2>" in files["reports/1.html"]
    assert "&lt;b&gt;Late&lt;/b&gt; Activities" in files["reports/2.html"]


# --------------------------------------------------------------------------- the tab's own read


def test_the_reports_read_stamps_each_report_with_the_run_the_project_really_has() -> None:
    """The regression the browser witness was written to keep honest.

    The panel stamps every offered report with whether the project has a stored run for it, so the read
    that feeds the dialog has to answer that for every report, not only for the ids a publish happens to
    name. A read that came back blank here would print "never run" beside a report the project had run.
    """

    svc = service()
    read = svc.reports_options(Context(), object())
    assert read["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
    assert read["subjects"] == [
        {"value": "activities", "label": "Activities"},
        {"value": "risks", "label": "Risks"},
    ]
    stamped = {entry["report_id"]: entry for entry in read["reports"]}
    assert stamped["rpt-late"]["run_id"] == "RUN-rpt-late-2"
    assert stamped["rpt-late"]["stored_row_count"] == 2
    assert stamped["rpt-late"]["columns"] == [
        {"field_id": "activity_id", "header": "Activity ID"},
        {"field_id": "name", "header": "Activity Name"},
        {"field_id": "percent_complete", "header": "Percent Complete"},
    ]
    assert stamped["rpt-risk"]["run_id"] == "" and stamped["rpt-risk"]["stored_row_count"] == 0
    # The tab's read asked for everything it is about to stamp, in one call.
    assert [entry[2] for entry in svc._report_source.seen] == [None]  # type: ignore[attr-defined]
    assert read["privilege"] == svc.catalogue("T1")["privilege"]
    assert svc.catalogue("T1")["report_subjects"] == [
        {"value": subject, "label": label} for subject, label in SUBJECT_LABELS.items()
    ]


def test_a_subject_the_label_table_does_not_know_still_gets_listed() -> None:
    odd = replace(REPORT_NEVER_RUN, report_id="rpt-odd", subject="transactions")
    svc = service(reports=report_source(pool=(odd,)))
    read = svc.reports_options(Context(), object())
    assert read["subjects"] == [{"value": "transactions", "label": "transactions"}]
    website = svc.publish(
        Context(), object(), publish_payload(include_reports=True, report_ids=["rpt-odd"]), actor_id="u1"
    )["website"]
    page = svc.site("T1", "P1", website["website_id"]).files["reports/1.html"]
    # The label is unknown, so the page names the subject it holds rather than a label it invented.
    assert "transactions report" in page


def test_a_service_without_a_report_store_offers_an_empty_group_not_a_failure() -> None:
    svc = ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(), lambda context, auth: SNAPSHOT, clock=lambda: NOW
    )
    assert svc.assignable_reports(Context(), object()) == ()
    assert svc.reports_options(Context(), object())["reports"] == []
    assert svc.reports_options(Context(), object())["subjects"] == []
    website = svc.publish(Context(), object(), publish_payload(include_reports=True), actor_id="u1")["website"]
    assert website["include_reports"] is True
    assert website["page_count"] == 8
    assert svc.site("T1", "P1", website["website_id"]).files.get("reports/index.html") is None
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(
            Context(),
            object(),
            publish_payload(directory="second", include_reports=True, report_ids=["rpt-late"]),
            actor_id="u1",
        )
    assert exc.value.code == "WEBSITE_REPORT_NOT_FOUND"


# --------------------------------------------------------------------------- the refusals


def test_a_report_the_read_never_offered_refuses_the_publish_and_stores_nothing() -> None:
    register = InMemoryProjectWebsiteRegister()
    svc = service(register=register)
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(
            Context(), object(), publish_payload(include_reports=True, report_ids=["rpt-gone"]), actor_id="u1"
        )
    assert exc.value.code == "WEBSITE_REPORT_NOT_FOUND"
    assert exc.value.detail == {"report_id": "rpt-gone"}
    assert register.list_sites("T1", "P1") == ()
    # One good id beside a stale one still refuses the whole publish.
    with pytest.raises(ProjectWebsiteError) as mixed:
        svc.publish(
            Context(),
            object(),
            publish_payload(directory="mixed", include_reports=True, report_ids=["rpt-late", "rpt-gone"]),
            actor_id="u1",
        )
    assert mixed.value.code == "WEBSITE_REPORT_NOT_FOUND"
    assert register.list_sites("T1", "P1") == ()


def test_naming_reports_while_the_tab_is_off_is_refused_on_a_new_site() -> None:
    """A create that asserts both things has no honest rendering, so nothing is stored.

    An update is different: un-marking the printed checkbox is one click that Help treats as dropping the
    reports (printed p. 129 of 187), so it clears the assignment instead of refusing — leg below.
    """

    svc = service()
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(Context(), object(), publish_payload(report_ids=["rpt-late"]), actor_id="u1")
    assert exc.value.code == "INVALID_WEBSITE_INCLUDE_REPORTS"
    assert exc.value.detail == {"reason": "reports_without_include"}


# --------------------------------------------------------------------------- the HTTP boundary


def routes_with_reports(reports: Any = None) -> tuple[ProjectWebsiteHttpRoutes, RecordingAudit]:
    audit = RecordingAudit()
    routes = ProjectWebsiteHttpRoutes(
        service=ProjectWebsiteService(
            InMemoryProjectWebsiteRegister(),
            lambda context, auth: SNAPSHOT,
            clock=lambda: NOW,
            report_source=reports if reports is not None else report_source(),
        ),
        sessions=Gateway(),
        administration_api=AdministrationApi(),
        audit_recorder=audit,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
    )
    return routes, audit


def test_the_http_boundary_serves_the_reports_read_and_the_assigned_publish() -> None:
    routes, audit = routes_with_reports()
    status, _, read = call(routes, "GET", f"{BASE}/reports")
    assert status == 200
    assert [entry["report_id"] for entry in read["reports"]] == ["rpt-late", "rpt-risk"]
    assert read["reports"][0]["run_id"] == "RUN-rpt-late-2"
    assert read["subjects"] == [
        {"value": "activities", "label": "Activities"},
        {"value": "risks", "label": "Risks"},
    ]

    status, _, listed = call(routes, "GET", BASE)
    assert status == 200
    assert [entry["report_id"] for entry in listed["reports"]["reports"]] == ["rpt-late", "rpt-risk"]
    assert listed["report_subjects"] == [
        {"value": subject, "label": label} for subject, label in SUBJECT_LABELS.items()
    ]

    status, _, result = call(
        routes,
        "POST",
        BASE,
        body=publish_payload(include_reports=True, report_ids=["rpt-late", "rpt-risk"]),
    )
    assert status == 201
    website_id = result["website"]["website_id"]
    assert result["website"]["page_count"] == 11
    assert result["website"]["include_reports"] is True
    assert result["website"]["report_ids"] == ["rpt-late", "rpt-risk"]
    assert audit.actions()[-1] == "project_website.publish"

    status, _, page = call(routes, "GET", f"{BASE}/{website_id}/files/reports/index.html")
    assert status == 200 and "Reports assigned to this Web site (2)" in page

    status, _, missing = call(routes, "GET", f"{BASE}/{website_id}/files/reports/9.html")
    assert status == 404 and missing["code"] == "WEBSITE_FILE_NOT_FOUND"

    status, _, refused = call(
        routes,
        "POST",
        BASE,
        body=publish_payload(directory="elsewhere", include_reports=True, report_ids=["rpt-gone"]),
    )
    assert status == 404 and refused["code"] == "WEBSITE_REPORT_NOT_FOUND"
    assert refused["details"] == {"report_id": "rpt-gone"}

    status, _, half = call(routes, "POST", BASE, body=publish_payload(directory="half", report_ids=["rpt-late"]))
    assert status == 400 and half["code"] == "INVALID_WEBSITE_INCLUDE_REPORTS"

    status, _, bad_switch = call(routes, "POST", BASE, body=publish_payload(directory="bad", include_reports=1))
    assert status == 400 and bad_switch["code"] == "INVALID_WEBSITE_INCLUDE_REPORTS"


# --------------------------------------------------------------------------- persistence


def test_the_sqlite_row_carries_the_assignment_and_survives_an_update_that_omits_it() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    register = SqliteProjectWebsiteRegister(connection)  # the constructor owns the DDL
    svc = service(register=register)
    published = svc.publish(
        Context(),
        object(),
        publish_payload(include_reports=True, report_ids=["rpt-late", "rpt-risk"]),
        actor_id="u1",
    )["website"]

    reopened = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", published["website_id"])
    assert reopened is not None
    assert reopened.include_reports is True
    assert reopened.report_ids == ("rpt-late", "rpt-risk")

    # A Settings-tab rename says nothing about reports; the assignment and its pages stay.
    renamed = svc.update(
        Context(),
        object(),
        published["website_id"],
        {"revision": published["revision"], "name": "Renamed"},
        actor_id="u1",
    )["website"]
    assert renamed["revision"] == 2
    assert renamed["include_reports"] is True
    assert renamed["report_ids"] == ["rpt-late", "rpt-risk"]
    assert renamed["page_count"] == 11

    # Re-assigning while the tab stays ticked republishes the new set.
    swapped = svc.update(
        Context(),
        object(),
        published["website_id"],
        {"revision": renamed["revision"], "report_ids": ["rpt-risk"]},
        actor_id="u1",
    )["website"]
    assert swapped["report_ids"] == ["rpt-risk"]
    assert swapped["page_count"] == 10

    # Turning the tab off drops the assignment in the same write instead of refusing a combination the
    # operator can produce with one click.
    off = svc.update(
        Context(),
        object(),
        published["website_id"],
        {"revision": swapped["revision"], "include_reports": False},
        actor_id="u1",
    )["website"]
    assert off["include_reports"] is False
    assert off["report_ids"] == []
    assert off["page_count"] == 8
    assert "reports/index.html" not in svc.site("T1", "P1", published["website_id"]).files
    stored = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", published["website_id"])
    assert stored is not None and stored.include_reports is False


def test_naming_reports_on_an_update_that_keeps_the_tab_off_is_refused() -> None:
    svc = service()
    plain = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.update(
            Context(),
            object(),
            plain["website_id"],
            {"revision": plain["revision"], "report_ids": ["rpt-late"]},
            actor_id="u1",
        )
    assert exc.value.code == "INVALID_WEBSITE_INCLUDE_REPORTS"


def test_a_pre_reports_row_reads_as_an_unassigned_site() -> None:
    """Step 39's precedent: a row written before the columns exist has never been assigned reports.

    The table below is the shipped DDL with the two step-72 lines removed, so it is exactly the shape a
    deployment recorded through step 71 has — including every column the publisher's own select names.
    """

    legacy_ddl = _SITE_DDL
    for line in (
        "    include_reports INTEGER NOT NULL DEFAULT 0,\n",
        "    report_ids_json TEXT NOT NULL DEFAULT '[]',\n",
    ):
        assert line in legacy_ddl, line
        legacy_ddl = legacy_ddl.replace(line, "", 1)
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(legacy_ddl)
    connection.execute(
        "INSERT INTO p6_project_website (tenant_id, project_id, website_id, directory, name, scheme_id,"
        " scheme_name, published_at, contract_version) VALUES (?,?,?,?,?,?,?,?,?)",
        (
            "T1", "P1", "ws-old", "old", "Old", "default", "Default",
            "2026-12-19T09:00:00+00:00", P6_PROJECT_WEBSITE_CONTRACT,
        ),
    )
    connection.commit()
    # Migration steps belong to the Postgres boot; a legacy SQLite database reaches the same shape through
    # the register's own additive ALTERs, which is what a deployment that recorded step 71 looks like after
    # the storage layer opens it.
    for column, default in (
        ("include_reports", "INTEGER NOT NULL DEFAULT 0"),
        ("report_ids_json", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        connection.execute(f"ALTER TABLE p6_project_website ADD COLUMN {column} {default}")
    connection.commit()
    legacy = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", "ws-old")
    assert legacy is not None
    assert legacy.include_reports is False
    assert legacy.report_ids == ()


# --------------------------------------------------------------------------- migration step 72


def test_step_72_is_additive_idempotent_and_holds_the_tail_slot() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "project-website-report-columns"]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 72
    assert step.revision == 1
    assert step.run is migrations_module._initialize_website_report_columns
    assert PRODUCTION_STEPS[-1].version == 75
    assert [entry.version for entry in PRODUCTION_STEPS] == list(range(1, len(PRODUCTION_STEPS) + 1))

    source = inspect.getsource(migrations_module._initialize_website_report_columns)
    # CI's live Postgres legs are the reason this is pinned. A statement that raises inside the migration
    # transaction aborts every statement after it, so the step may not learn a column exists by catching an
    # error; it reads the catalog and skips the statement instead.
    assert "information_schema.columns" in source
    tree = ast.parse(source[source.index("def ") :])
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Try)], (
        "step 72 recovers from a statement that raised, which on Postgres aborts the caller's transaction"
    )

    class Cursor:
        def __init__(self, rows: list[tuple[str]]) -> None:
            self.rows = rows

        def fetchall(self) -> list[tuple[str]]:
            return self.rows

    class Connection:
        """Postgres semantics: an ALTER on a column that exists aborts the caller's transaction."""

        def __init__(self, present: tuple[str, ...]) -> None:
            self.present = present
            self.issued: list[str] = []
            self.aborted = False

        def execute(self, sql: str, params: Any = ()) -> Cursor:
            if self.aborted:
                raise RuntimeError("current transaction is aborted, commands ignored until end of transaction block")
            if sql.lstrip().upper().startswith("SELECT"):
                return Cursor([(name,) for name in self.present])
            self.issued.append(sql)
            target = next(column for column in ("include_reports", "report_ids_json") if column in sql)
            if target in self.present:
                self.aborted = True
                raise RuntimeError('column "%s" of relation "p6_project_website" already exists' % target)
            return Cursor([])

    # A deployed database builds p6_project_website from the shipped DDL, which already carries the columns.
    fresh = Connection(("include_reports", "report_ids_json"))
    migrations_module._initialize_website_report_columns(fresh)  # type: ignore[arg-type]
    assert fresh.issued == [], fresh.issued
    assert not fresh.aborted

    legacy = Connection(())
    migrations_module._initialize_website_report_columns(legacy)  # type: ignore[arg-type]
    assert len(legacy.issued) == 2, legacy.issued
    assert all(statement.lstrip().upper().startswith("ALTER TABLE") for statement in legacy.issued)
    assert all("ADD COLUMN " in statement for statement in legacy.issued)
    assert not [statement for statement in legacy.issued if "IF NOT EXISTS" in statement.upper()]
    assert {
        column
        for statement in legacy.issued
        for column in ("include_reports", "report_ids_json")
        if column in statement
    } == {"include_reports", "report_ids_json"}
    assert not [statement for statement in legacy.issued if "DROP" in statement.upper() or "UPDATE " in statement.upper()]

    # A database that is half-migrated reaches the same end state without touching the column it already has.
    half = Connection(("include_reports",))
    migrations_module._initialize_website_report_columns(half)  # type: ignore[arg-type]
    assert len(half.issued) == 1, half.issued
    assert not any("include_reports" in statement for statement in half.issued)
    assert not half.aborted

    # The SQLite path needs no step at all — the register builds its own table from the same DDL, which is
    # why a fresh preview can store an assignment the moment it boots.
    assert all(
        line in _SITE_DDL
        for line in (
            "    include_reports INTEGER NOT NULL DEFAULT 0,",
            "    report_ids_json TEXT NOT NULL DEFAULT '[]',",
        )
    )
    real = sqlite3.connect(":memory:")
    real.row_factory = sqlite3.Row
    store = SqliteProjectWebsiteRegister(real)
    columns = {row[1] for row in real.execute("PRAGMA table_info(p6_project_website)")}
    assert {"include_reports", "report_ids_json"} <= columns
    assert store.list_sites("T1", "P1") == ()


# --------------------------------------------------------------------------- the composed source


class _FakeReportApi:
    """The deployment's own report API, narrow enough to show which calls each read costs.

    The methods answer the shapes ``report_api.py`` ships, so a change to that contract fails here rather
    than quietly handing the publisher an empty tab.
    """

    def __init__(self, definitions: tuple[dict[str, Any], ...], runs: dict[str, list[dict[str, Any]]]) -> None:
        self.definitions = list(definitions)
        self.runs = runs
        self.list_runs_calls: list[str] = []
        self.read_run_calls: list[tuple[str, str]] = []
        self.contexts: list[Any] = []

    def list_definitions(self, *, tenant_id: str, project_id: str, context: Any, **_: Any) -> dict[str, Any]:
        self.contexts.append(context)
        return {"contract_version": "cubi-reports-v26.v1", "reports": list(self.definitions)}

    def list_runs(self, *, tenant_id: str, project_id: str, report_id: str, context: Any) -> dict[str, Any]:
        self.list_runs_calls.append(report_id)
        return {"runs": self.runs.get(report_id, [])}

    def read_run(
        self, *, tenant_id: str, project_id: str, report_id: str, run_id: str, context: Any
    ) -> dict[str, Any]:
        self.read_run_calls.append((report_id, run_id))
        for entry in self.runs.get(report_id, []):
            if entry["run_id"] == run_id:
                return {
                    "run_id": run_id,
                    "generated_at": entry["generated_at"],
                    "generated_by": entry["generated_by"],
                    "rows": entry["cells"],
                }
        return {"run_id": run_id, "rows": []}


def _definition(report_id: str, name: str, subject: str, columns: tuple[str, ...]) -> dict[str, Any]:
    return {"report_id": report_id, "name": name, "subject": subject, "columns": list(columns)}


DEFS = (
    _definition("rpt-act", "Late Activities", "activities", ("activity_id", "name", "percent_complete")),
    _definition("rpt-res", "Resource Usage", "resources", ("resource_id", "name")),
    _definition("rpt-risk", "Risk Register", "risks", ("risk_id", "title")),
)
RUNS = {
    "rpt-act": [
        {
            "run_id": "RUN-rpt-act-2",
            "generated_at": "2026-12-19T18:00:00+00:00",
            "generated_by": "u7",
            "row_count": 2,
            "cells": [
                {"activity_id": "A100", "name": "Pour deck", "percent_complete": 40},
                {"activity_id": "A200", "name": "Backfill", "percent_complete": None},
            ],
        }
    ],
    "rpt-res": [
        {
            "run_id": "RUN-rpt-res-1",
            "generated_at": "2026-12-18T10:00:00+00:00",
            "generated_by": "u8",
            "row_count": 14,
            "cells": [{"resource_id": "R1", "name": "Concrete Crew"}],
        }
    ],
    "rpt-risk": [],
}


def _composed() -> tuple[_ComposedWebsiteReports, _FakeReportApi]:
    api = _FakeReportApi(DEFS, RUNS)
    return _ComposedWebsiteReports(report_api=api), api


def test_the_composed_tab_read_stamps_every_report_and_pulls_no_cells() -> None:
    source, api = _composed()
    auth = object()
    pool = source(Context(), auth, None)
    stamped = {report.report_id: report for report in pool}
    assert [report.report_id for report in pool] == ["rpt-act", "rpt-res", "rpt-risk"]
    # The header labels come from the deployment's own field catalogue, not from the publisher.
    assert stamped["rpt-act"].columns == (
        ("activity_id", "Activity ID"),
        ("name", "Activity Name"),
        ("percent_complete", "Percent Complete"),
    )
    assert stamped["rpt-act"].run_id == "RUN-rpt-act-2"
    assert stamped["rpt-act"].stored_row_count == 2
    assert stamped["rpt-act"].rows == ()
    assert stamped["rpt-res"].stored_row_count == 14
    assert stamped["rpt-risk"].run_id == "" and stamped["rpt-risk"].stored_row_count == 0
    # The stamp costs one listing per definition and no cell read at all.
    assert api.list_runs_calls == ["rpt-act", "rpt-res", "rpt-risk"]
    assert api.read_run_calls == []
    # The read happened under the caller's own authorization context, so a report the caller may not list
    # never reaches the tab.
    assert api.contexts == [auth]


def test_the_composed_publish_reads_cells_only_for_the_reports_it_carries() -> None:
    source, api = _composed()
    pool = source(Context(), object(), ("rpt-act",))
    # A publish still lists every report the caller may see — the tab has to repaint the same group —
    # and only the id it carries pays for the cells.
    assert [report.report_id for report in pool] == ["rpt-act", "rpt-res", "rpt-risk"]
    carried = pool[0]
    assert [report.run_id for report in pool] == ["RUN-rpt-act-2", "", ""]
    assert carried.run_id == "RUN-rpt-act-2" and carried.stored_row_count == 2
    # Cells arrive in the definition's column order, with None reduced to an empty cell.
    assert carried.rows == (("A100", "Pour deck", "40"), ("A200", "Backfill", ""))
    assert carried.generated_at == "2026-12-19T18:00:00+00:00" and carried.generated_by == "u7"
    assert api.list_runs_calls == ["rpt-act"]
    assert api.read_run_calls == [("rpt-act", "RUN-rpt-act-2")]


def test_the_composed_source_publishes_a_stored_run_through_the_service() -> None:
    svc = ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
        report_source=_composed()[0],
    )
    website = svc.publish(
        Context(), object(), publish_payload(include_reports=True, report_ids=["rpt-act", "rpt-risk"]), actor_id="u1"
    )["website"]
    files = svc.site("T1", "P1", website["website_id"]).files
    page = files["reports/1.html"]
    assert "<td>A100</td>" in page and "<td>40</td>" in page
    assert "<td></td>" in page  # the None cell prints empty rather than "None"
    assert "run RUN-rpt-act-2" in page
    assert "never been run" in files["reports/2.html"]


def test_a_deployment_with_no_report_api_offers_nothing() -> None:
    source = _ComposedWebsiteReports(report_api=None)
    assert source(Context(), object(), None) == ()
    assert source(Context(), object(), ("rpt-act",)) == ()


def test_a_report_api_that_answers_an_error_is_read_as_no_reports() -> None:
    class _Broken:
        def list_definitions(self, **_: Any) -> dict[str, Any]:
            return {"code": "REPORT_SCOPE_INVALID", "category": "authorization"}

        def list_runs(self, **_: Any) -> dict[str, Any]:
            raise AssertionError("the tab must not read runs off a failed listing")

    source = _ComposedWebsiteReports(report_api=_Broken())
    assert source(Context(), object(), None) == ()
    assert source(Context(), object(), ("rpt-act",)) == ()


def test_a_definition_without_a_name_is_not_offered() -> None:
    class _Nameless:
        def list_definitions(self, **_: Any) -> dict[str, Any]:
            return {"reports": [{"report_id": "rpt-x", "name": "", "subject": "activities", "columns": ["activity_id"]}]}

    source = _ComposedWebsiteReports(report_api=_Nameless())
    assert source(Context(), object(), None) == ()


# --------------------------------------------------------------------------- the renderer's boundary


def test_the_rendered_reports_only_reach_a_site_that_asked_for_them() -> None:
    scheme = default_scheme("T1", now="2026-12-20T09:00:00+00:00")
    plain = render_project_website(
        SNAPSHOT,
        name="N",
        description="",
        scheme=scheme,
        topics=("general",),
        published_at="2026-12-20T09:00:00+00:00",
        published_by="u1",
    )
    with_reports = render_project_website(
        SNAPSHOT,
        name="N",
        description="",
        scheme=scheme,
        topics=("general",),
        published_at="2026-12-20T09:00:00+00:00",
        published_by="u1",
        reports=(REPORT_RUN,),
    )
    assert set(with_reports) - set(plain) == {"reports/1.html", "reports/index.html"}
    assert set(plain) <= set(with_reports)
    assert with_reports["activities.html"] == plain["activities.html"]
    assert with_reports["index.html"] != plain["index.html"]  # the group is reachable from the home page


def test_a_site_with_both_tabs_publishes_both_groups_over_the_same_snapshot() -> None:
    layout = WebsiteLayout(
        "act:default",
        "Activity Table",
        "activity",
        (("activity.id", "Activity ID"), ("activity.name", "Name")),
    )
    svc = ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
        layout_source=lambda context, auth: WebsiteLayouts(activity=(layout,)),
        report_source=report_source(),
    )
    website = svc.publish(
        Context(),
        object(),
        publish_payload(
            include_graphics=True,
            activity_layouts=["act:default"],
            include_reports=True,
            report_ids=["rpt-late"],
        ),
        actor_id="u1",
    )["website"]
    assert website["page_count"] == 12  # eight plain, one graphics pair, one reports pair
    files = svc.site("T1", "P1", website["website_id"]).files
    assert "All graphics" in files["graphics/1.html"]
    assert "All reports" in files["reports/1.html"]
    assert '<a href="graphics/index.html">Graphics</a>' in files["index.html"]
    assert '<a href="reports/index.html">Reports</a>' in files["index.html"]
# --------------------------------------------------------------------------- Help authority (rule 2)

HELP_PATH = pathlib.Path(__file__).resolve().parents[1] / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"


def _help_line(number: int) -> str:
    """The line ``grep -n`` would answer for a ``:NNNNN`` citation: the file split on LF only.

    The read is normalised before that split. `core.autocrlf` is true at system scope on a Windows host
    and the repo ships no `.gitattributes`, so `pages.txt` reaches this checkout with CRLF endings and the
    runners with LF. Without the normalisation every piece returned here keeps a trailing CR on one host
    and not on the other, which is the `bare-lf-split-on-raw-read` claim `lf-needle-audit.py` was written
    for (PUB-001f, D-744). Splitting on LF after it keeps the numbering equal to `grep -n` on both hosts.
    """

    return HELP_PATH.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n")[number - 1]


def test_every_help_line_the_reports_legs_cite_says_the_sentence_they_quote() -> None:
    # Ch. 10, printed p. 3 of 5 (footer at :22887): step 10 is the assignment this tab implements, and the
    # section "Publish reports on a Project Website" walks its own steps 1-7 underneath it.
    assert _help_line(22841).lstrip().startswith("10."), _help_line(22841)
    assert "Click the Reports tab and specify which reports to include in the Web site." in _help_line(22841)
    assert _help_line(22872).strip() == "Publish reports on a Project Website"
    assert "Mark the Include in Project Web Site checkbox to include reports" in _help_line(22878)
    assert _help_line(22879).strip().endswith("Click the Assign button.")
    assert "Select the reports you want to include in the Web site, then click the Select button." in _help_line(22880)
    assert "Page 3 of 5" in _help_line(22887)
    # The section's step 7 is printed on the next page — that is why the folder sentence is not inside the
    # page that carries the tick it belongs to, and why a range read off one page misses it.
    assert _help_line(22892).lstrip().startswith("7."), _help_line(22892)
    assert "The reports are added to the project Web site's HTML folder." in "".join(
        _help_line(number) for number in (22892, 22893, 22894)
    )
    assert "Page 4 of 5" in "".join(
        _help_line(number) for number in range(22895, 22936)
    )
    # Ch. 14's control list, printed p. 129 of 187 (footer at :34734).
    assert _help_line(34716).strip() == "Reports tab - Publish Project Web Site dialog box"
    assert "Include in project web site: Mark to include reports on the project Web site." in _help_line(34717)
    assert "Report Name: Specify the reports you want to include on the project Web site." in _help_line(34718)
    assert "Page 129 of 187" in _help_line(34734)


def test_the_folder_sentence_is_not_in_the_chapter_procedure_range_it_was_first_cited_as() -> None:
    """A citation has to name the sentence it leans on, so the wrong range stays provably wrong.

    The server half of this unit cited the folder sentence to ":22874-22880", which is this section's own
    intro sentence and its steps 1-6: the tick at step 4, Assign at step 5, Select at step 6. Those say what to
    click and never where the files land. The sentence is answerable only at :22892-22894 — the section's step 7,
    printed on the following page — and the chapter's own procedure runs steps 1-11, so "steps 11-14" named no
    range in either document.
    """

    assert "added to the project Web site" not in "".join(
        _help_line(number) for number in range(22874, 22881)
    )
def test_the_module_docstrings_help_numbers_point_at_the_sentences_they_quote() -> None:
    """PUB-001's module docstring carried five numbers from a counting this tree does not use.

    Chapter 10's Web-site section is printed as a five-page pamphlet, so a citation has to name the LF line the
    sentence sits on. Each stale number landed in chapters 11-12; the printed page it claimed was right, and the
    three footers below are what make "p.1 / p.3 / p.4 / p.5 of 5" checkable rather than decorative.
    """

    assert "Page 1 of 5" in _help_line(22778)
    assert "Page 2 of 5" in _help_line(22832)
    assert "Page 5 of 5" in _help_line(22969)
    # ":23151" -> the publisher's own sentence, printed p. 1 of 5.
    assert "publish project plans in HTML format using the Project Web Site Publisher" in _help_line(22733)
    # ":23171" -> the scheme note, three lines printed p. 1 of 5.
    assert 'You can use the default Web site template, or "scheme," to build your project Web site.' in _help_line(
        22753
    )
    assert "adding or changing" in _help_line(22754)
    assert "graphics, fonts, and colors." in _help_line(22755)
    # ":23263" -> the chapter procedure's step 11 and the folder warning it carries, printed p. 3 of 5.
    assert _help_line(22843).lstrip().startswith("11.")
    warning = "".join(_help_line(number) for number in (22843, 22844, 22845))
    assert "If the folder you selected contains older Web site files or other files," in warning
    assert "those files will be deleted. Choose Yes to continue or No to" in warning
    # ":23327" -> Save As, the "Customize a Project Website" procedure's step 7, printed p. 4 of 5.
    assert _help_line(22906).lstrip().startswith("7.")
    assert "Click Save As to save the modified scheme" in _help_line(22906)
    assert "project Web site scheme." in _help_line(22908)
    # ":23383" -> the Delete section and its four steps, printed p. 5 of 5.
    assert _help_line(22958).strip() == "Delete a Project Website scheme"
    assert _help_line(22962).strip().endswith("Click Delete.")
