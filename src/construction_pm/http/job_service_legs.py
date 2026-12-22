"""TOOLS-004: the legs a served deployment composes behind Tools ▸ Job Services.

``job_service_dispatcher.py`` is the seam: it iterates the projects a row names and turns what each
engine answered into one outcome for Last Run Status. This file is the other half — the actual legs,
each one a call into a route family that already exists, so that authorization, the module gate and
the audit entry of a scheduled run are the same code paths an operator's click goes through. That is
the only reason a scheduled run may be recorded as ``OK``: not because a dispatcher said so, but
because the project's own engine accepted the work under a real principal.

Help names the principal, and this deployment cannot honour it literally. Ch.14 lists "Application
User Login Name: Lists the login name for the user running the job" (line 32793), but CUBI holds no
credential for a stored login and installs no Job Service Server to run under one ("The Job Service
Server component must be installed to use the Job Services feature", Ch.11 lines 23560-23561). Minting one
from a stored string would hand whatever profile ticks the dictionary the authority of a name it may
not use, so the legs act as the caller of the tick and the divergence travels in the parity register
rather than being resolved here. A leg that cannot see a session therefore refuses with
``JOB_SERVICE_LEG_SESSION_REQUIRED`` instead of running unowned, and :meth:`
JobServiceService.run_now` refuses an anonymous tick before any leg is reached.

Two of Help's five service types (Ch.14 lines 32839-32840: "Specifies the job type: Apply Actuals, Batch
Reports, Export, Schedule, or Summarize") have a reachable engine in this deployment:

* **Apply Actuals** — ``http/apply_actuals_routes.py``, whose ``POST /p6/apply-actuals/run`` moves
  the data date and records a receipt. The row's own option is Ch.14's "New Data Date: (For Apply
  Actuals only) Select the date up to which you want to apply the" (line 32818, running onto 32819),
  which is what this leg sends.
* **Summarize** — ``ProjectLifecycleHttpRoutes``, whose ``POST /p6/summarize`` writes the rollup
  Help describes, project by project.

The other three stay refused by name, and the reason is a fact about the engines rather than a gap
this file could paper over:

* **Schedule** — ``SchedulingJobAPI.submit`` takes a ``snapshot_id`` (``scheduling_job_api.py:127``)
  that the scheduling pass publishes and the dialog then hands over. Producing one inside a job
  service leg would make this seam a sixth engine, which is exactly what
  ``job_service_dispatcher.py`` exists not to be.
* **Batch Reports** and **Export** — both need an output location this deployment does not have. The
  register has no export output root and no writable allow-list (see the Log to File paragraph in
  ``job_service_dispatcher.py``), so there is nothing for a leg to report success against.

Passing ``extra_legs`` is how a later deployment adds them: the dispatcher refuses an absent type by
name, so a row's Last Run Status never reads ``OK`` for work nobody was able to do.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from ..job_service_dispatcher import (
    JOB_SERVICE_LEG_SESSION_REQUIRED,
    EngineJobDispatcher,
    EngineLeg,
    JobServiceEngineError,
    JobServiceRunners,
    LogSink,
)
from ..job_services import JobService, JobServiceRunContext
from .apply_actuals_routes import APPLY_ACTUALS_NAMESPACE, SESSION_COOKIE

#: The leg asked a route family that is not mounted in this composition. Distinct from an engine
#: refusal: this says the deployment wired a leg against a surface it does not serve.
JOB_SERVICE_LEG_ROUTE_UNAVAILABLE = "JOB_SERVICE_LEG_ROUTE_UNAVAILABLE"
#: The route answered with something that is not its own JSON envelope.
JOB_SERVICE_LEG_RESPONSE_UNREADABLE = "JOB_SERVICE_LEG_RESPONSE_UNREADABLE"


def _ask(
    routes: Any,
    method: str,
    path: str,
    run_as: JobServiceRunContext,
    body: Mapping[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Call one route family the way the browser does, and read its own answer.

    Nothing here bypasses a gate: the same ``handle`` a click reaches performs the session lookup,
    the module gate, the mutation gate and the audit write, so a scheduled run cannot acquire an
    authority the operator's window does not show.
    """

    if routes is None:
        raise JobServiceEngineError(JOB_SERVICE_LEG_ROUTE_UNAVAILABLE, path)
    raw = b"" if body is None else json.dumps(dict(body)).encode("utf-8")
    response = routes.handle(
        method, path, cookies={SESSION_COOKIE: run_as.session_id}, body=raw
    )
    if response is None:
        raise JobServiceEngineError(JOB_SERVICE_LEG_ROUTE_UNAVAILABLE, path)
    status, _headers, payload = response
    document: dict[str, Any] = {}
    if payload:
        try:
            parsed = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise JobServiceEngineError(JOB_SERVICE_LEG_RESPONSE_UNREADABLE, path) from None
        if isinstance(parsed, Mapping):
            document = dict(parsed)
    if status >= 400:
        # The engine's own code travels verbatim, which is what puts
        # APPLY_ACTUALS_DATA_DATE_NOT_FORWARD or AUTHORIZATION_DENIED in Last Run Detail rather than
        # a generic failure the operator would have to go and reproduce. A multi-project route such
        # as /p6/summarize answers 409 with the reason on the project row instead of in an envelope
        # code, so that is read too before falling back to the status.
        code = str(document.get("code") or document.get("error") or "")
        if not code:
            for row in document.get("projects") or ():
                if isinstance(row, Mapping) and row.get("error"):
                    code = str(row["error"])
                    break
        raise JobServiceEngineError(code or f"HTTP_{status}", path)
    return status, document


def _require_session(leg_name: str, run_as: JobServiceRunContext) -> None:
    if not run_as.session_id:
        raise JobServiceEngineError(JOB_SERVICE_LEG_SESSION_REQUIRED, leg_name)


def apply_actuals_leg(*, routes: Any) -> EngineLeg:
    """Run the project's own Apply Actuals pass for the row's New Data Date.

    The engine's compare-and-set is unconditional on a run (``apply_actuals_api.py:466`` calls
    ``_check_settings_revision`` with no ``None`` escape), so the leg reads the settings revision the
    same way the dialog's GET does before it posts. A scheduled row has no dialog state to reuse;
    reading the row first is what keeps the guard meaningful instead of invented.
    """

    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        _require_session("apply_actuals", run_as)
        base = f"/api/projects/{project_id}/p6/{APPLY_ACTUALS_NAMESPACE}"
        _status, row = _ask(routes, "GET", base, run_as)
        revision = row.get("settings_revision")
        if not row.get("settings_present") or not isinstance(revision, int):
            # Without schedule settings there is no data date to move (apply_actuals_api.py:283).
            raise JobServiceEngineError("APPLY_ACTUALS_SETTINGS_MISSING", project_id)
        _run_status, receipt = _ask(
            routes,
            "POST",
            f"{base}/run",
            run_as,
            {
                "expected_settings_revision": revision,
                "new_data_date": (job.new_data_date or "").strip() or None,
            },
        )
        scope = receipt.get("scope") if isinstance(receipt.get("scope"), Mapping) else {}
        named = str(scope.get("project_id") or "")
        if named and named != project_id:
            raise JobServiceEngineError("JOB_SERVICE_LEG_SCOPE_MISMATCH", project_id)
        moved = str(receipt.get("run_id") or "").strip()
        # The full receipt id belongs in the report: ``EngineJobDispatcher.detail`` trims the dialog
        # field on its own, and a Log to File reader has to be able to open the run it was told about.
        suffix = f" (run {moved})" if moved else ""
        return (
            f"applied {receipt.get('previous_data_date')} -> "
            f"{receipt.get('new_data_date')}{suffix}"
        )

    return leg


def summarize_leg(*, routes: Any) -> EngineLeg:
    """Roll the project up through the same ``/p6/summarize`` the Summary Service dialog posts to.

    A job service row is assigned to projects, and the route's ``open_projects`` scope takes exactly
    that list, so each dispatched project runs alone: the row's projects stay separable in Last Run
    Detail, and one project that cannot be opened cannot decide the outcome of the others.
    """

    def leg(job: JobService, project_id: str, run_as: JobServiceRunContext) -> str:
        _require_session("summarize", run_as)
        _status, answer = _ask(
            routes,
            "POST",
            f"/api/projects/{project_id}/p6/summarize",
            run_as,
            {"scope": "open_projects", "open_project_ids": [project_id]},
        )
        rows = [item for item in answer.get("projects") or [] if isinstance(item, Mapping)]
        failed = [item for item in rows if item.get("error")]
        if failed or not rows:
            code = str(failed[0].get("error")) if failed else "SUMMARIZE_TARGETS_EMPTY"
            raise JobServiceEngineError(code, project_id)
        return (
            f"summarized {answer.get('rows_written', 0)} rows, "
            f"{answer.get('spreads_written', 0)} spreads, "
            f"{answer.get('baseline_rows_written', 0)} baseline"
        )

    return leg


def build_job_service_dispatcher(
    *,
    apply_actuals_routes: Any = None,
    lifecycle_routes: Any = None,
    log_sink: LogSink | None = None,
    log_root: str | None = None,
    extra_legs: Mapping[str, EngineLeg] | None = None,
    requires_principal: bool = True,
) -> EngineJobDispatcher:
    """The executor a served composition injects into ``JobServiceService``.

    Only the legs whose route family is actually present are handed over. A row of a type with no
    leg is refused by name by the dispatcher, so mounting this with half the engines still reports
    the truth in Last Run Status rather than an ``OK`` the deployment did not earn.
    """

    from ..job_service_dispatcher import JobFileLogSink

    if log_sink is None and log_root:
        log_sink = JobFileLogSink(log_root)
    legs: dict[str, EngineLeg] = {}
    if apply_actuals_routes is not None:
        legs["apply_actuals"] = apply_actuals_leg(routes=apply_actuals_routes)
    if lifecycle_routes is not None:
        legs["summarize"] = summarize_leg(routes=lifecycle_routes)
    legs.update(dict(extra_legs or {}))
    runners = JobServiceRunners(**legs)
    return EngineJobDispatcher(
        runners, log_sink=log_sink, requires_principal=requires_principal
    )


__all__ = [
    "JOB_SERVICE_LEG_RESPONSE_UNREADABLE",
    "JOB_SERVICE_LEG_ROUTE_UNAVAILABLE",
    "apply_actuals_leg",
    "build_job_service_dispatcher",
    "summarize_leg",
    "_ask",
]
