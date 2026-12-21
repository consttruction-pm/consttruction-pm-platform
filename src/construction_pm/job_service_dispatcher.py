"""TOOLS-004: the executor seam of Tools ▸ Job Services.

``job_services.py`` stores what Help's dialog stores and refuses to run anything itself: "Nothing
here runs a calculation. The five services already have their own engines … a job service only
records that one of them is owed" (module docstring, Ch.14 lines 32831-32858). Ch.14 also states the
precondition that kept that seam empty in this deployment — "The Job Service Server component must
be installed to use the Job Services feature … If a job does not run as scheduled, check with your
system administrator" (lines 23560-23562) — and while the register was unwired, :meth:`
JobServiceService.run_now` recorded ``JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED`` and the row stayed
scheduled-but-never-run.

This module is the half that changes: an injected ``JobDispatcher`` that hands each due row to the
engine which already owns that service type, and reports back the way ``run_now`` expects —
``"ok"`` writes ``OK`` into Last Run Status, "The Last Run Status field shows a status message from
the last job run. The message \"OK\" displays if the job ran without errors" (Ch.11 line 23589), and
anything else is stored verbatim so the operator can read what happened.

Two rules keep it a dispatcher rather than a sixth engine:

* every leg is a callable the *composition* supplies, bound to the object that computes the work —
  ``apply_actuals_api``, ``report_application``, ``exchange_api``, ``scheduling_job_api``,
  ``summarize``. Nothing in this file recalculates a date, a cost or a rollup; it iterates the
  projects a row is assigned to, collects what each engine said, and turns that into one outcome.
* a leg that the deployment cannot reach is reported as refused, naming the service type. An absent
  engine is not silently counted as a run: Help's Last Run field is where a real product says so, and
  a row that reports ``OK`` for work nobody did is the failure mode this unit exists to remove.

``log_to_file`` is handled the same way. Ch.11 says "You can mark the Log to File checkbox to send log
information on the current job to a file you specify" (lines 23592-23593), but this deployment has no
export output root and no allow-list of writable paths — the nearest guard is
``LocalDocumentStorage._path``, which exists to keep a
caller out of the filesystem entirely. So the dispatcher writes the run report through a configured
sink and, with no sink configured, says so in the detail instead of opening the stored path.

The third thing a leg is handed is the principal. Ch.14 says the row's own login is the one "running
the job" (line 32793), but this deployment holds no credential for a stored login and no Job Service
Server to run under it, so a leg authorizes through the platform as the caller of the tick — and a
tick with no caller at all is refused before any leg runs, rather than recorded as a run. See
``JobServiceRunContext`` for the sentence that authorizes the refusal and for the divergence itself.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Callable, Sequence

from .job_services import JobService, JobServiceRunContext, JobServiceRunResult

#: The row names a service type this deployment has no engine for. Carries the type in the detail.
JOB_SERVICE_ENGINE_UNAVAILABLE = "JOB_SERVICE_ENGINE_UNAVAILABLE"
#: Every assigned project's engine raised. The per-project codes are in the detail.
JOB_SERVICE_RUN_FAILED = "JOB_SERVICE_RUN_FAILED"
#: Some projects ran and some did not; the count and the failures are in the detail.
JOB_SERVICE_RUN_PARTIAL = "JOB_SERVICE_RUN_PARTIAL"
#: ``log_to_file`` is checked and no writable sink was composed. The run itself still happened.
JOB_SERVICE_LOG_SINK_UNSET = "JOB_SERVICE_LOG_SINK_UNSET"
#: The stored Log Path leaves the directory the deployment owns. Same guard document storage uses.
JOB_SERVICE_LOG_PATH_ESCAPE = "JOB_SERVICE_LOG_PATH_ESCAPE"

#: Last Run Detail is a dialog field, not a log. The reasons are truncated; project ids are not, so
#: a row can always be traced to the project that failed.
DETAIL_LIMIT = 480

#: One service type per leg, in the order ``SERVICE_TYPES`` lists them. A leg takes the stored row
#: (for its options), the project it is asked to run for, and who the run is happening as.
EngineLeg = Callable[[JobService, str, "JobServiceRunContext"], str]
LogSink = Callable[[JobService, str], None]

#: A leg was composed against a route family that authorizes through a session, and this tick has
#: none. Distinct from ``JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED``, which the service records
#: before any leg runs: this one says the row was dispatched and this particular leg needs a
#: principal, so an operator reading Last Run Detail can tell the two situations apart.
JOB_SERVICE_LEG_SESSION_REQUIRED = "JOB_SERVICE_LEG_SESSION_REQUIRED"


class JobServiceEngineError(ValueError):
    """An engine said no to one project. ``code`` is the engine's own code, kept verbatim."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class JobServiceRunners:
    """The five service types, each mapped to the callable that runs it for one project.

    A leg takes the stored row (for its options: New Data Date, Batch Report, Export To, the log
    flags) and one project id, and returns the message the run report should carry. It raises
    :class:`JobServiceEngineError` to refuse a project with the engine's own code, or anything else
    to report an unexpected failure; either way the project is counted as failed and the row's
    outcome says so rather than claiming ``OK``.
    """

    apply_actuals: EngineLeg | None = None
    batch_reports: EngineLeg | None = None
    export: EngineLeg | None = None
    schedule: EngineLeg | None = None
    summarize: EngineLeg | None = None

    def for_type(self, service_type: str) -> EngineLeg | None:
        leg = getattr(self, service_type, None)
        return leg if callable(leg) else None


class EngineJobDispatcher:
    """The ``JobDispatcher`` a deployment injects into :class:`~.job_services.JobServiceService`.

    Callable with ``(job, projects, context)`` and always returns a ``JobServiceRunResult``, because
    ``run_now`` raises ``JOB_SERVICE_DISPATCHER_SHAPE`` on anything else and that answer is a 500.

    ``requires_principal`` is how the service knows whether an anonymous tick may reach these legs.
    It is true here: every leg this file can be given runs an engine through the platform's own
    authorization, so a tick with neither a session nor a named actor has nothing to authorize
    against and is recorded as the missing server component rather than run and refused project by
    project. A deployment that installs a real job-service server and can supply the row's own
    identity passes ``requires_principal=False`` and gets its legs called regardless.
    """

    def __init__(
        self,
        runners: JobServiceRunners,
        *,
        log_sink: LogSink | None = None,
        requires_principal: bool = True,
    ) -> None:
        self._runners = runners
        self._log_sink = log_sink
        self.requires_principal = requires_principal

    def __call__(
        self,
        job: JobService,
        projects: Sequence[str],
        context: JobServiceRunContext | None = None,
    ) -> JobServiceRunResult:
        run_as = context or JobServiceRunContext()
        leg = self._runners.for_type(job.service_type)
        if leg is None:
            return JobServiceRunResult(
                "refused", f"{JOB_SERVICE_ENGINE_UNAVAILABLE}:{job.service_type}"
            )
        ran: list[str] = []
        failed: list[str] = []
        for project_id in projects:
            try:
                message = leg(job, project_id, run_as)
            except JobServiceEngineError as exc:
                failed.append(f"{project_id}: {exc.code}")
                continue
            except Exception as exc:  # noqa: BLE001 - one project must not abort the scheduled run
                failed.append(f"{project_id}: {type(exc).__name__}")
                continue
            text = str(message).strip()
            ran.append(f"{project_id}: {text}" if text else project_id)
        report = self.report(job, ran, failed)
        logged = True
        if job.log_to_file:
            if self._log_sink is None:
                logged = False
            else:
                try:
                    self._log_sink(job, report)
                except JobServiceEngineError as exc:
                    logged = False
                    failed = [*failed, f"log_to_file: {exc.code}"]
                except Exception as exc:  # noqa: BLE001 - a failed write is reported, never swallowed
                    logged = False
                    failed = [*failed, f"log_to_file: {type(exc).__name__}"]
        if failed:
            # A row whose work happened but whose log write did not is still not an OK row: Ch.11's
            # field shows OK only "if the job ran without errors".
            prefix = JOB_SERVICE_RUN_PARTIAL if ran else JOB_SERVICE_RUN_FAILED
            detail = self.detail(failed, ran, prefix=prefix)
            if job.log_to_file and not logged and JOB_SERVICE_LOG_SINK_UNSET not in detail:
                detail = f"{detail}; {JOB_SERVICE_LOG_SINK_UNSET}"
            return JobServiceRunResult("failed", detail)
        if job.log_to_file and not logged:
            # The operator asked for a file and this deployment cannot give it one. Saying so is the
            # honest half of "The Last Run Status field shows a status message from the last job run".
            return JobServiceRunResult(
                "failed",
                self.detail([JOB_SERVICE_LOG_SINK_UNSET], ran, prefix=JOB_SERVICE_RUN_FAILED),
            )
        return JobServiceRunResult("ok", self.detail(ran, [], prefix="ran"))

    # -- reporting -------------------------------------------------------
    def report(self, job: JobService, ran: Sequence[str], failed: Sequence[str]) -> str:
        """The text a ``log_to_file`` run would have written, and the source of the detail."""

        return (
            f"job {job.job_num} {job.service_type}: {len(ran)} ran, {len(failed)} failed; "
            + "; ".join([*ran, *failed])
        )

    def detail(
        self, primary: Sequence[str], secondary: Sequence[str], *, prefix: str
    ) -> str:
        """One field's worth of text that spends its room on names before reasons.

        The project ids are the answer to "which project", and the reasons repeat; so the budget goes
        to the ids first, an explicit ``+N more`` keeps a trimmed id list honest, and only the reason
        tail is elided. An earlier draft cut the assembled string from the end, which silently dropped
        the last ids whenever a row was assigned enough projects.
        """

        items = [item for item in [*primary, *secondary] if item]
        names = sorted({item.split(":", 1)[0].strip() for item in items if item.split(":", 1)[0].strip()})
        reasons = sorted({
            item.split(":", 1)[1].strip() for item in items if ":" in item and item.split(":", 1)[1].strip()
        })
        head = f"{prefix}: "
        budget = DETAIL_LIMIT - len(head)
        kept: list[str] = []
        used = 0
        for name in names:
            step = len(name) + (2 if kept else 0)
            if used + step > budget - 12:
                break
            kept.append(name)
            used += step
        text = head + ", ".join(kept)
        if len(kept) < len(names):
            text += f" (+{len(names) - len(kept)} more)"
        if reasons:
            room = DETAIL_LIMIT - len(text) - 3
            if room > 12:
                joined = ", ".join(reasons)
                if len(joined) > room:
                    joined = joined[: room - 1].rstrip(" ,;—") + "…"
                text += f" — {joined}"
        return text


class JobFileLogSink:
    """Writes each run report inside a root the deployment owns.

    Ch.11's procedure is "You can mark the Log to File checkbox to send log information on the current
    job to a file you specify" (lines 23592-23593) — the file is named by the row, so an unwritten rule
    would let any profile with the Administer Job Services access level place a file anywhere the
    service process can reach. The confinement is the one document storage already uses
    (``LocalDocumentStorage._path``): resolve, then require the result to sit under the root, and
    refuse with a code the row can show.
    """

    def __init__(self, root: str) -> None:
        cleaned = str(root).strip()
        if not cleaned:
            raise ValueError("JOB_SERVICE_LOG_ROOT_INVALID")
        self._root = Path(cleaned).resolve()

    def path_for(self, job: JobService) -> Path:
        wanted = (job.log_path or "").strip() or f"job-{job.job_num}.log"
        candidate = (self._root / wanted).resolve()
        if candidate != self._root and not str(candidate).startswith(str(self._root) + os.sep):
            raise JobServiceEngineError(JOB_SERVICE_LOG_PATH_ESCAPE, wanted)
        return candidate

    def __call__(self, job: JobService, report: str) -> str:
        target = self.path_for(job)
        target.parent.mkdir(parents=True, exist_ok=True)
        body = report if report.endswith("\n") else report + "\n"
        if job.log_as_html:
            body = (
                "<!doctype html><meta charset=\"utf-8\"><title>Job "
                f"{job.job_num}</title><pre>{escape(body)}</pre>"
            )
        target.write_text(body, encoding="utf-8")
        return str(target)

