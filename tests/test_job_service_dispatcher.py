"""The executor seam of Tools ▸ Job Services (TOOLS-004).

``test_job_services.py`` proves that a stored row records a run, and
``test_job_services_production_composition.py`` used to prove that this deployment had no executor
at all. This file measures the executor itself: the outcome one row gets when five different engines
sit behind it, and the vocabulary the dialog has to be able to show.

What the reference product says about the field these tests write to: "The Last Run Status field
shows a status message from the last job run. The message \"OK\" displays if the job ran without
errors" (G57535-02 Ch.11 lines 23589-23590), and "You can mark the Log to File checkbox to send log
information on the current job to a file you specify" (lines 23592-23593). Both sentences are
load-bearing here: a row must not read OK when an engine refused a project, and a checked Log to File
that nothing wrote must not disappear.

Every leg is a stub. The module under test knows nothing about the real engines, and this file proves
the contract it holds: one outcome per row, the engine's own code preserved, project ids preserved,
and a refusal that names the service type it could not run.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from construction_pm.job_service_dispatcher import (
    DETAIL_LIMIT,
    JOB_SERVICE_ENGINE_UNAVAILABLE,
    JOB_SERVICE_LEG_SESSION_REQUIRED,
    JOB_SERVICE_LOG_PATH_ESCAPE,
    JOB_SERVICE_LOG_SINK_UNSET,
    JOB_SERVICE_RUN_FAILED,
    JOB_SERVICE_RUN_PARTIAL,
    EngineJobDispatcher,
    JobServiceEngineError,
    JobServiceRunners,
)
from construction_pm.job_services import JobService, JobServiceRunContext, JobServiceRunResult


def row(service_type: str = "schedule", **changes: object) -> JobService:
    fields: dict[str, object] = {
        "tenant_id": "T1",
        "job_num": 7,
        "job_name": "Nightly schedule",
        "service_type": service_type,
    }
    fields.update(changes)
    return JobService(**fields)  # type: ignore[arg-type]


def dispatch(
    runners: JobServiceRunners,
    projects=("p-a", "p-b"),
    *,
    job: JobService | None = None,
    log_sink=None,
    run_as: JobServiceRunContext | None = None,
) -> JobServiceRunResult:
    return EngineJobDispatcher(runners, log_sink=log_sink)(
        job or row(), list(projects), run_as or JobServiceRunContext(session_id="s-1", tenant_id="t-1")
    )


# ---------------------------------------------------------------- outcomes

def test_every_assigned_project_is_asked_once_and_the_row_reports_ok() -> None:
    asked: list[str] = []

    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        asked.append(project_id)
        return f"queued {job.job_num}"

    result = dispatch(JobServiceRunners(schedule=leg), ["p-a", "p-b", "p-c"])
    assert asked == ["p-a", "p-b", "p-c"]
    assert result.state == "ok"
    assert all(project in result.detail for project in asked), "an OK row still says which projects it ran"


def test_a_service_type_with_no_engine_is_refused_by_name_not_reported_as_a_run() -> None:
    # The unit exists to remove the claim that a scheduled row ran. Silence would be worse.
    result = dispatch(JobServiceRunners(), ["p-a"])
    assert result.state == "refused"
    assert result.detail == f"{JOB_SERVICE_ENGINE_UNAVAILABLE}:schedule"


def test_a_missing_leg_for_one_type_does_not_answer_for_the_others() -> None:
    runners = JobServiceRunners(summarize=lambda job, project_id, run_as: "rolled up")
    assert dispatch(runners, ["p-a"], job=row("summarize")).state == "ok"
    assert dispatch(runners, ["p-a"], job=row("export")).state == "refused"


def test_an_engine_refusal_keeps_its_own_code_and_the_project_it_came_from() -> None:
    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        if project_id == "p-b":
            raise JobServiceEngineError("SCHEDULING_JOB_SNAPSHOT_MISSING", "no published snapshot")
        return "queued"

    result = dispatch(JobServiceRunners(schedule=leg))
    assert result.state == "failed"
    assert result.detail.startswith(JOB_SERVICE_RUN_PARTIAL)
    assert "p-b" in result.detail and "SCHEDULING_JOB_SNAPSHOT_MISSING" in result.detail
    assert "p-a" in result.detail, "the project that did run stays named"


def test_a_project_that_fails_is_never_recorded_as_ok() -> None:
    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        raise JobServiceEngineError("APPLY_ACTUALS_WINDOW_EMPTY")

    result = dispatch(JobServiceRunners(apply_actuals=leg), ["p-a"], job=row("apply_actuals"))
    assert result.state == "failed"
    assert result.detail.startswith(JOB_SERVICE_RUN_FAILED)
    assert "APPLY_ACTUALS_WINDOW_EMPTY" in result.detail


def test_an_unexpected_engine_failure_is_reported_by_type_rather_than_swallowed() -> None:
    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        raise RuntimeError("engine exploded")

    result = dispatch(JobServiceRunners(schedule=leg), ["p-a"])
    assert result.state == "failed"
    assert "RuntimeError" in result.detail
    assert "engine exploded" not in result.detail, "the message is the engine's business, the type is ours"


def test_the_dispatcher_always_answers_in_the_shape_run_now_demands() -> None:
    # Anything else makes JobServiceService.run_now raise JOB_SERVICE_DISPATCHER_SHAPE, which the
    # route answers as a 500 on a tick the operator never asked to fail.
    assert isinstance(dispatch(JobServiceRunners(), ["p-a"]), JobServiceRunResult)
    assert isinstance(dispatch(JobServiceRunners(schedule=lambda job, p, c: "x"), ["p-a"]), JobServiceRunResult)


def test_the_detail_budget_spends_itself_on_reasons_and_keeps_every_project_id() -> None:
    projects = [f"project-{index:02d}" for index in range(40)]

    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        raise JobServiceEngineError("REPORT_PERSISTENCE_ERROR", "x" * 600)

    result = dispatch(JobServiceRunners(batch_reports=leg), projects, job=row("batch_reports"))
    assert len(result.detail) <= DETAIL_LIMIT
    kept = [name for name in projects if name in result.detail]
    assert kept, "a detail that names nothing is not a diagnosis"
    assert f"+{len(projects) - len(kept)} more" in result.detail, "a trimmed id list says how many it cut"


# ---------------------------------------------------------------- log to file

def test_a_checked_log_to_file_writes_under_the_root_it_was_given(tmp_path: Path) -> None:
    sink = lambda job, report: JobFileLogSinkHarness(tmp_path).sink(job, report)  # noqa: E731
    from construction_pm.job_service_dispatcher import JobFileLogSink

    job = row("schedule", log_to_file=True, log_path="logs/nightly.log")
    dispatcher = EngineJobDispatcher(
        JobServiceRunners(schedule=lambda j, p, c: "queued"), log_sink=JobFileLogSink(str(tmp_path))
    )
    result = dispatcher(job, ["p-a"])
    assert result.state == "ok"
    written = (tmp_path / "logs" / "nightly.log").read_text(encoding="utf-8")
    assert "queued" in written and "p-a" in written
    assert sink is not None  # the closure above documents that a sink is just a callable


def test_a_stored_path_that_leaves_the_root_is_refused_and_nothing_is_written(tmp_path: Path) -> None:
    from construction_pm.job_service_dispatcher import JobFileLogSink

    job = row("schedule", log_to_file=True, log_path="../../escaped.log")
    result = EngineJobDispatcher(
        JobServiceRunners(schedule=lambda j, p, c: "queued"), log_sink=JobFileLogSink(str(tmp_path / "root"))
    )(job, ["p-a"])
    assert result.state == "failed"
    assert JOB_SERVICE_LOG_PATH_ESCAPE in result.detail
    assert not list(tmp_path.glob("escaped.log")), "the row chooses a name, not a location"


def test_log_as_html_wraps_the_report_and_escapes_what_a_project_is_named_with(tmp_path: Path) -> None:
    from construction_pm.job_service_dispatcher import JobFileLogSink

    job = row("schedule", log_to_file=True, log_path="report.html", log_as_html=True)
    sink = JobFileLogSink(str(tmp_path))
    EngineJobDispatcher(JobServiceRunners(schedule=lambda j, p, c: "<b>queued</b>"), log_sink=sink)(job, ["p-a"])
    body = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert body.startswith("<!doctype html>")
    assert "&lt;b&gt;queued&lt;/b&gt;" in body, "engine text is content, not markup"


def test_a_row_that_asked_for_a_log_with_no_sink_configured_does_not_read_ok() -> None:
    # Ch.11: OK "displays if the job ran without errors". A requested file nobody wrote is an error
    # the operator can act on, and a silent OK hides that this deployment has no log root.
    job = row("schedule", log_to_file=True, log_path="nightly.log")
    result = EngineJobDispatcher(JobServiceRunners(schedule=lambda j, p, c: "queued"))(job, ["p-a"])
    assert result.state == "failed"
    assert JOB_SERVICE_LOG_SINK_UNSET in result.detail
    assert "p-a" in result.detail


def test_a_sink_that_raises_is_reported_and_the_run_is_not_recorded_clean(tmp_path: Path) -> None:
    def angry(job: JobService, report: str) -> None:
        raise OSError("disk full")

    job = row("schedule", log_to_file=True)
    result = EngineJobDispatcher(JobServiceRunners(schedule=lambda j, p, c: "queued"), log_sink=angry)(job, ["p-a"])
    assert result.state == "failed"
    assert "OSError" in result.detail and "log_to_file" in result.detail


def test_a_run_that_did_not_ask_for_a_log_writes_nothing(tmp_path: Path) -> None:
    from construction_pm.job_service_dispatcher import JobFileLogSink

    written: list[str] = []

    class CountingSink(JobFileLogSink):
        def __call__(self, job: JobService, report: str) -> str:
            written.append(job.job_name)
            return super().__call__(job, report)

    result = EngineJobDispatcher(
        JobServiceRunners(schedule=lambda j, p, c: "queued"), log_sink=CountingSink(str(tmp_path))
    )(row("schedule", log_to_file=False), ["p-a"])
    assert result.state == "ok"
    assert written == []


# ---------------------------------------------------------------- the sink alone

class JobFileLogSinkHarness:
    """Documents, in the test that reads it, that a sink is an ordinary two-argument callable."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def sink(self, job: JobService, report: str) -> str:
        target = self.root / (job.log_path or f"job-{job.job_num}.log")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(report, encoding="utf-8")
        return str(target)


def test_the_sink_refuses_an_empty_root_instead_of_defaulting_to_the_working_directory() -> None:
    from construction_pm.job_service_dispatcher import JobFileLogSink

    with pytest.raises(ValueError, match="JOB_SERVICE_LOG_ROOT_INVALID"):
        JobFileLogSink("   ")


# ---------------------------------------------------------------- the principal

def test_the_who_behind_the_tick_reaches_the_leg_that_needs_it() -> None:
    # Ch.14 line 32793 lists the login "for the user running the job". This deployment cannot hold a
    # credential for a stored login, so a leg authorizes as whoever ticked the row — and the only way
    # to know that is to see the tick's own identity inside the leg.
    seen: list[JobServiceRunContext] = []

    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        seen.append(run_as)
        return "queued"

    result = dispatch(
        JobServiceRunners(schedule=leg),
        ["p-a", "p-b"],
        run_as=JobServiceRunContext(session_id="s-9", tenant_id="t-9", actor_user_id="u-9"),
    )
    assert result.state == "ok"
    assert len(seen) == 2, "every project is run as the same principal, not as a fresh anonymous one"
    assert all(ctx.session_id == "s-9" and ctx.tenant_id == "t-9" and ctx.actor_user_id == "u-9" for ctx in seen)


def test_a_tick_with_nobody_behind_it_arrives_anonymous_rather_than_as_a_default_user() -> None:
    # A silent fallback principal would make a scheduled-server run look like an operator's edit.
    arrived: list[bool] = []
    dispatch(
        JobServiceRunners(schedule=lambda job, project_id, run_as: arrived.append(run_as.anonymous) or "queued"),
        ["p-a"],
        run_as=JobServiceRunContext(),
    )
    assert arrived == [True]


def test_a_route_backed_leg_refuses_a_principalless_tick_with_its_own_code() -> None:
    # The shape of every leg http/job_service_legs.py builds: it calls a route family that
    # authorizes through a session, so with no session it must say so instead of running unowned.
    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        if run_as.anonymous:
            raise JobServiceEngineError(JOB_SERVICE_LEG_SESSION_REQUIRED, "apply_actuals")
        return "applied"

    refused = dispatch(JobServiceRunners(apply_actuals=leg), ["p-a"], job=row("apply_actuals"),
                       run_as=JobServiceRunContext(tenant_id="T1"))
    assert refused.state == "failed"
    assert refused.detail.startswith(JOB_SERVICE_RUN_FAILED)
    assert JOB_SERVICE_LEG_SESSION_REQUIRED in refused.detail and "p-a" in refused.detail

    # The same leg on the same row is a run the moment a caller exists to authorize against.
    ran = dispatch(JobServiceRunners(apply_actuals=leg), ["p-a"], job=row("apply_actuals"),
                   run_as=JobServiceRunContext(session_id="s-9"))
    assert ran.state == "ok"


def test_a_dispatcher_declares_whether_an_anonymous_tick_may_reach_its_legs() -> None:
    assert EngineJobDispatcher(JobServiceRunners()).requires_principal is True
    # A deployment with a real Job Service Server can run the row's own login; it says so here, and
    # job_services.run_now stops refusing the tick before any leg is called.
    assert EngineJobDispatcher(JobServiceRunners(), requires_principal=False).requires_principal is False


def test_a_dispatcher_answers_without_a_context_argument_at_all() -> None:
    # run_now always passes one; a caller that does not must still get a JobServiceRunResult, not a
    # TypeError that the route would report as a 500 on a row nobody asked to fail.
    result = EngineJobDispatcher(JobServiceRunners(schedule=lambda job, p, c: "queued"))(
        row("schedule"), ["p-a"]
    )
    assert isinstance(result, JobServiceRunResult)
    assert result.state == "ok"

