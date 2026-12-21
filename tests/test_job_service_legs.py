"""The legs behind the TOOLS-004 executor, measured against a stand-in route family.

``test_job_service_dispatcher.py`` proves the seam's contract with stub legs. This file proves the
other half: that the legs a served deployment actually installs go *through* the routes the operator
uses, so a scheduled run cannot reach an engine the window cannot reach. Every fake below answers the
way ``ApplyActualsHttpRoutes.handle`` and ``ProjectLifecycleHttpRoutes`` do — a
``(status, headers, bytes)`` triple, an envelope ``code`` on a refusal, the reason on the project row
for a 409 — and records the cookies and body it was handed, because "it called the route" is only
observable in what the route saw.

Nothing here needs a server or a browser: the seam under test is an in-process call from one route
family to another, which is the same shape ``http/project_lifecycle_routes.py:13281`` already uses
for the form builder.
"""

from __future__ import annotations

import json

import pytest

from construction_pm.http.job_service_legs import (
    JOB_SERVICE_LEG_ROUTE_UNAVAILABLE,
    apply_actuals_leg,
    build_job_service_dispatcher,
    summarize_leg,
)
from construction_pm.job_service_dispatcher import (
    JOB_SERVICE_ENGINE_UNAVAILABLE,
    JOB_SERVICE_LEG_SESSION_REQUIRED,
    JOB_SERVICE_RUN_FAILED,
)
from construction_pm.job_services import JobService, JobServiceRunContext


def row(service_type: str, **changes: object) -> JobService:
    fields: dict[str, object] = {
        "tenant_id": "T1",
        "job_num": 11,
        "job_name": "Nightly",
        "service_type": service_type,
    }
    fields.update(changes)
    return JobService(**fields)  # type: ignore[arg-type]


def principal(**changes: object) -> JobServiceRunContext:
    fields: dict[str, object] = {"session_id": "s-9", "tenant_id": "T1", "actor_user_id": "ops-1"}
    fields.update(changes)
    return JobServiceRunContext(**fields)  # type: ignore[arg-type]


class FakeRoutes:
    """A route family that answers like the served ones and remembers what it was asked."""

    def __init__(self, answers: dict[tuple[str, str], tuple[int, dict]]) -> None:
        self.answers = answers
        self.seen: list[dict] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        document = json.loads(body.decode("utf-8")) if body else {}
        self.seen.append({"method": method, "path": path, "cookies": dict(cookies or {}), "body": document})
        answer = self.answers.get((method, path))
        if answer is None:
            return None
        status, payload = answer
        return status, {"Content-Type": "application/json"}, json.dumps(payload).encode("utf-8")


APPLY_ROW = ("GET", "/api/projects/p-a/p6/apply-actuals")
APPLY_RUN = ("POST", "/api/projects/p-a/p6/apply-actuals/run")
SUMMARIZE_RUN = ("POST", "/api/projects/p-a/p6/summarize")


# ------------------------------------------------------------------ apply actuals

def test_the_apply_actuals_leg_reads_the_revision_then_runs_the_row_s_own_date() -> None:
    routes = FakeRoutes(
        {
            APPLY_ROW: (200, {"settings_present": True, "settings_revision": 7, "current_data_date": "2026-12-01"}),
            APPLY_RUN: (
                200,
                {"run_id": "run-abcd1234-x", "scope": {"project_id": "p-a"},
                 "previous_data_date": "2026-12-01", "new_data_date": "2026-12-15"},
            ),
        }
    )
    message = apply_actuals_leg(routes=routes)(
        row("apply_actuals", new_data_date="2026-12-15"), "p-a", principal()
    )
    assert message == "applied 2026-12-01 -> 2026-12-15 (run run-abcd1234-x)"
    assert [entry["method"] for entry in routes.seen] == ["GET", "POST"]
    sent = routes.seen[1]["body"]
    assert sent["new_data_date"] == "2026-12-15"
    assert sent["expected_settings_revision"] == 7, "the run honours the same compare-and-set the dialog does"
    assert routes.seen[0]["cookies"] == {"cp_session": "s-9"}, "the leg authorizes as the tick's caller"


def test_a_project_with_no_schedule_settings_is_refused_before_any_write() -> None:
    routes = FakeRoutes({APPLY_ROW: (200, {"settings_present": False, "settings_revision": None})})
    with pytest.raises(ValueError) as excinfo:
        apply_actuals_leg(routes=routes)(row("apply_actuals"), "p-a", principal())
    assert excinfo.value.code == "APPLY_ACTUALS_SETTINGS_MISSING"
    assert [entry["method"] for entry in routes.seen] == ["GET"]


def test_the_engine_s_own_refusal_code_reaches_the_row_unchanged() -> None:
    routes = FakeRoutes(
        {
            APPLY_ROW: (200, {"settings_present": True, "settings_revision": 3}),
            APPLY_RUN: (409, {"code": "APPLY_ACTUALS_SETTINGS_STALE"}),
        }
    )
    with pytest.raises(ValueError) as excinfo:
        apply_actuals_leg(routes=routes)(row("apply_actuals", new_data_date="2026-12-20"), "p-a", principal())
    assert excinfo.value.code == "APPLY_ACTUALS_SETTINGS_STALE"


def test_a_receipt_that_names_another_project_is_not_counted_as_this_one() -> None:
    routes = FakeRoutes(
        {
            APPLY_ROW: (200, {"settings_present": True, "settings_revision": 3}),
            APPLY_RUN: (200, {"scope": {"project_id": "p-other"}, "run_id": "r"}),
        }
    )
    with pytest.raises(ValueError) as excinfo:
        apply_actuals_leg(routes=routes)(row("apply_actuals", new_data_date="2026-12-20"), "p-a", principal())
    assert excinfo.value.code == "JOB_SERVICE_LEG_SCOPE_MISMATCH"


def test_apply_actuals_without_a_principal_refuses_rather_than_running_unowned() -> None:
    routes = FakeRoutes({APPLY_ROW: (200, {"settings_present": True, "settings_revision": 3})})
    with pytest.raises(ValueError) as excinfo:
        apply_actuals_leg(routes=routes)(row("apply_actuals"), "p-a", principal(session_id=None))
    assert excinfo.value.code == JOB_SERVICE_LEG_SESSION_REQUIRED
    assert routes.seen == [], "no route is called for a run nobody can be held to"


# ------------------------------------------------------------------ summarize

def test_the_summarize_leg_runs_the_assigned_project_alone_and_reports_its_totals() -> None:
    routes = FakeRoutes(
        {
            SUMMARIZE_RUN: (
                200,
                {"kind": "p6_summarize_result", "projects": [{"project_id": "p-a", "rows_written": 4}],
                 "rows_written": 4, "spreads_written": 2, "baseline_rows_written": 1},
            )
        }
    )
    message = summarize_leg(routes=routes)(row("summarize"), "p-a", principal())
    assert message == "summarized 4 rows, 2 spreads, 1 baseline"
    assert routes.seen[0]["path"] == "/api/projects/p-a/p6/summarize"
    assert routes.seen[0]["body"] == {"scope": "open_projects", "open_project_ids": ["p-a"]}
    assert routes.seen[0]["cookies"] == {"cp_session": "s-9"}


def test_a_project_the_run_could_not_open_is_refused_with_the_error_the_route_put_on_its_row() -> None:
    routes = FakeRoutes(
        {SUMMARIZE_RUN: (409, {"projects": [{"project_id": "p-a", "error": "AUTHORIZATION_DENIED"}]})}
    )
    with pytest.raises(ValueError) as excinfo:
        summarize_leg(routes=routes)(row("summarize"), "p-a", principal())
    assert excinfo.value.code == "AUTHORIZATION_DENIED", "the per-project reason survives, not a bare 409"


def test_a_summarize_that_named_no_target_did_not_run() -> None:
    routes = FakeRoutes({SUMMARIZE_RUN: (200, {"projects": [], "rows_written": 0})})
    with pytest.raises(ValueError) as excinfo:
        summarize_leg(routes=routes)(row("summarize"), "p-a", principal())
    assert excinfo.value.code == "SUMMARIZE_TARGETS_EMPTY"


def test_a_route_family_that_is_not_mounted_is_reported_as_such() -> None:
    with pytest.raises(ValueError) as excinfo:
        apply_actuals_leg(routes=None)(row("apply_actuals"), "p-a", principal())
    assert excinfo.value.code == JOB_SERVICE_LEG_ROUTE_UNAVAILABLE


# ------------------------------------------------------------------ composition

def test_a_composition_with_no_engines_still_refuses_each_service_type_by_name() -> None:
    dispatcher = build_job_service_dispatcher()
    assert dispatcher.requires_principal is True
    for service_type in ("apply_actuals", "batch_reports", "export", "schedule", "summarize"):
        result = dispatcher(row(service_type), ["p-a"], principal())
        assert result.state == "refused"
        assert result.detail == f"{JOB_SERVICE_ENGINE_UNAVAILABLE}:{service_type}"


def test_the_composed_dispatcher_runs_the_legs_it_was_given_and_records_who_asked() -> None:
    apply_routes = FakeRoutes(
        {
            APPLY_ROW: (200, {"settings_present": True, "settings_revision": 7}),
            APPLY_RUN: (200, {"scope": {"project_id": "p-a"}, "run_id": "r-1",
                             "previous_data_date": "2026-12-01", "new_data_date": "2026-12-15"}),
        }
    )
    summarize_routes = FakeRoutes({SUMMARIZE_RUN: (200, {"projects": [{"project_id": "p-a"}],
                                                        "rows_written": 1, "spreads_written": 0,
                                                        "baseline_rows_written": 0})})
    dispatcher = build_job_service_dispatcher(
        apply_actuals_routes=apply_routes, lifecycle_routes=summarize_routes
    )
    ok = dispatcher(row("apply_actuals", new_data_date="2026-12-15"), ["p-a"], principal())
    assert ok.state == "ok" and "p-a" in ok.detail
    rolled = dispatcher(row("summarize"), ["p-a"], principal())
    assert rolled.state == "ok" and "summarized 1 rows" in rolled.detail
    # The same dispatcher on a tick with nobody behind it: the legs refuse, and the row says so.
    anonymous = dispatcher(row("apply_actuals"), ["p-a"], JobServiceRunContext(tenant_id="T1"))
    assert anonymous.state == "failed"
    assert anonymous.detail.startswith(JOB_SERVICE_RUN_FAILED)
    assert JOB_SERVICE_LEG_SESSION_REQUIRED in anonymous.detail


def test_one_project_refusing_does_not_answer_for_the_project_that_ran(tmp_path) -> None:
    class PerProjectRoutes:
        def __init__(self) -> None:
            self.seen: list[str] = []

        def handle(self, method, path, *, cookies=None, body=b"", headers=None):
            self.seen.append(path)
            if path.endswith("/run") and "p-b" in path:
                payload = {"code": "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD"}
                return 400, {"Content-Type": "application/json"}, json.dumps(payload).encode("utf-8")
            if path.endswith("/apply-actuals"):
                payload = {"settings_present": True, "settings_revision": 2}
            else:
                payload = {"scope": {"project_id": "p-a"}, "run_id": "r-2",
                           "previous_data_date": "2026-12-01", "new_data_date": "2026-12-15"}
            return 200, {"Content-Type": "application/json"}, json.dumps(payload).encode("utf-8")

    routes = PerProjectRoutes()
    dispatcher = build_job_service_dispatcher(apply_actuals_routes=routes, log_root=str(tmp_path))
    result = dispatcher(
        row("apply_actuals", new_data_date="2026-12-15"), ["p-a", "p-b"], principal()
    )
    assert result.state == "failed", "a row whose second project was refused is not an OK row"
    assert "p-a" in result.detail and "p-b" in result.detail
    assert "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD" in result.detail
    assert [entry for entry in routes.seen if entry.endswith("/run")] == [
        "/api/projects/p-a/p6/apply-actuals/run",
        "/api/projects/p-b/p6/apply-actuals/run",
    ], "each assigned project is asked on its own"


def test_a_log_root_handed_to_the_composition_is_what_a_checked_log_writes_to(tmp_path) -> None:
    routes = FakeRoutes(
        {
            APPLY_ROW: (200, {"settings_present": True, "settings_revision": 2}),
            APPLY_RUN: (200, {"scope": {"project_id": "p-a"}, "run_id": "r-3",
                             "previous_data_date": "2026-12-01", "new_data_date": "2026-12-15"}),
        }
    )
    dispatcher = build_job_service_dispatcher(apply_actuals_routes=routes, log_root=str(tmp_path))
    result = dispatcher(
        row("apply_actuals", new_data_date="2026-12-15", log_to_file=True, log_path="nightly.log"),
        ["p-a"],
        principal(),
    )
    assert result.state == "ok", result.detail
    written = (tmp_path / "nightly.log").read_text(encoding="utf-8")
    assert "run r-3" in written and "p-a" in written, "Ch.11's Log to File has a file behind it here"

