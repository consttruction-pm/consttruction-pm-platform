"""Tools > Job Services: the stored service definitions (TOOLS-004).

Help describes a tenant-wide dictionary of scheduled services, not a per-project screen. The
procedure opens it from the menu ("Choose Tools, Job Services", then "Click Add", G57535-02 Ch.11
printed "Page 11 of 31" / "Page 12 of 31"), and the dialog reference lists what one row of that
dictionary holds: "Job #: A reference number associated with each job", "Job Name: Enter a brief
description of the job. You can enter 100 characters", "Status: Choose Enabled for jobs that you
want to run at a designated date and time; choose Disabled to turn off any job that you do not
want to run", "Service Type: Specifies the job type: Apply Actuals, Batch Reports, Export,
Schedule, or Summarize. You cannot change the job service type once a project/EPS node is assigned
in the Job Options tab", "Last Run: Displays the last date and time that the job was run", "Next
Run: Displays the next scheduled date and time for the job", plus the two buttons "Add: Adds a new
job service" and "Delete: Removes the selected job service" (G57535-02 Ch.14, printed "Page 93 of
187", corpus lines 32831-32858).

The Job Details tab adds when the job runs: "In the Run Job field, choose when to run the job,
such as every week/2weeks/month at a specific time, or immediately after a previous job has
completed" (Ch.11, line 23590-23592) and "Run Job: Specify a specific date and time or choose to
run the job immediately after a previous job number" (Ch.14, line 32806). The Job Options tab
holds the assignment list and the per-service fields: Assign/Remove, "Default Project: (For
Schedule only) If multiple projects are open, select which projects scheduling options to use when
you schedule", "New Data Date: (For Apply Actuals only)", "Batch Report: (For Batch Reports
only)" with "You must select a batch report to properly add the Batch Reports job service",
"Send Report To: (For Batch Reports only)" and "Export To: (For Export only)" (lines 32813-32828).

Nothing here runs a calculation. The five services already have their own engines —
``apply_actuals_api``, ``report_application``, ``project_portability``/``exchange_api``,
``scheduling_job_api`` and ``summarize`` — and a job service only records that one of them is
owed, for which projects, on what schedule. :meth:`JobServiceService.run_now` hands the work to an
injected dispatcher for exactly that reason: this module must not grow a sixth engine beside the
five it schedules.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from .report_schedules import ReportScheduleError, compute_next_run

P6_JOB_SERVICE_CONTRACT = "p6-job-services.v1"

# "Service Type: Specifies the job type: Apply Actuals, Batch Reports, Export, Schedule, or
# Summarize" (Ch.14 line 32839). The order is the dialog's order, so a picker built from this
# tuple lists the five in the same sequence the reference product uses.
JOB_SERVICE_TYPES: tuple[str, ...] = (
    "apply_actuals",
    "batch_reports",
    "export",
    "schedule",
    "summarize",
)
JOB_SERVICE_TYPE_LABELS: Mapping[str, str] = {
    "apply_actuals": "Apply Actuals",
    "batch_reports": "Batch Reports",
    "export": "Export",
    "schedule": "Schedule",
    "summarize": "Summarize",
}

# "Status: Choose Enabled ... choose Disabled ..." (line 32837).
JOB_SERVICE_STATUSES: tuple[str, ...] = ("enabled", "disabled")

# "every week/2weeks/month at a specific time, or immediately after a previous job has
# completed" (line 23591); Ch.14 words the last one against a job number (line 32806).
RUN_JOB_MODES: tuple[str, ...] = (
    "every_week",
    "every_two_weeks",
    "every_month",
    "after_previous_job",
)

RUN_JOB_MODE_LABELS: Mapping[str, str] = {
    "every_week": "Every week",
    "every_two_weeks": "Every 2 weeks",
    "every_month": "Every month",
    "after_previous_job": "Immediately after a previous job has completed",
}

JOB_NAME_MAX = 100  # "You can enter 100 characters." (line 32836)

# The two statuses the Job Details tab reports for the last run. Help names only the success
# message — 'The Last Run Status field shows a status message from the last job run. The message
# "OK" displays if the job ran without errors' (line 23589) — so the failure side keeps the
# dispatcher's own code rather than a word the guide never prints.
LAST_RUN_OK = "OK"

TARGET_KINDS: tuple[str, ...] = ("project", "eps")


class JobServiceError(ValueError):
    """A job service the guide does not allow, with the code the surface shows."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class JobServiceTarget:
    """One row of the Job Options list: a project or an EPS node assigned to the job."""

    kind: str
    node_id: str

    def validate(self) -> None:
        if self.kind not in TARGET_KINDS:
            raise JobServiceError("INVALID_JOB_SERVICE_TARGET_KIND", self.kind)
        if not isinstance(self.node_id, str) or not self.node_id.strip():
            raise JobServiceError("INVALID_JOB_SERVICE_TARGET_ID")


@dataclass(frozen=True)
class JobService:
    """One row of Tools > Job Services, with both tabs' fields."""

    tenant_id: str
    job_num: int
    job_name: str
    service_type: str
    status: str = "enabled"
    application_user_login: str = ""
    run_job: str = "every_week"
    run_time: str = "12:00"
    timezone_name: str = "UTC"
    weekday: int | None = None
    day_of_month: int | None = None
    after_job_num: int | None = None
    log_to_file: bool = False
    log_path: str = ""
    log_as_html: bool = False
    targets: tuple[JobServiceTarget, ...] = ()
    default_project_id: str = ""
    new_data_date: str = ""
    batch_report_id: str = ""
    send_report_to: str = ""
    export_to: str = ""
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_run_status: str | None = None
    last_run_detail: str = ""
    revision: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None

    # -- validation ------------------------------------------------------
    def validate(self) -> None:
        if not isinstance(self.tenant_id, str) or not self.tenant_id.strip():
            raise JobServiceError("INVALID_JOB_SERVICE_TENANT")
        if isinstance(self.job_num, bool) or not isinstance(self.job_num, int) or self.job_num < 1:
            raise JobServiceError("INVALID_JOB_SERVICE_NUM")
        if not isinstance(self.job_name, str) or not self.job_name.strip():
            # "In the Job Name field, type a brief job description." (step 3, line 23581)
            raise JobServiceError("JOB_SERVICE_NAME_REQUIRED")
        if len(self.job_name) > JOB_NAME_MAX:
            raise JobServiceError("JOB_SERVICE_NAME_TOO_LONG", str(len(self.job_name)))
        if self.service_type not in JOB_SERVICE_TYPES:
            raise JobServiceError("INVALID_JOB_SERVICE_TYPE", self.service_type)
        if self.status not in JOB_SERVICE_STATUSES:
            raise JobServiceError("INVALID_JOB_SERVICE_STATUS", self.status)
        if self.run_job not in RUN_JOB_MODES:
            raise JobServiceError("INVALID_JOB_SERVICE_RUN_MODE", self.run_job)
        for value, code in (
            (self.log_to_file, "INVALID_JOB_SERVICE_LOG_TO_FILE"),
            (self.log_as_html, "INVALID_JOB_SERVICE_LOG_AS_HTML"),
        ):
            if not isinstance(value, bool):
                raise JobServiceError(code)
        if not isinstance(self.revision, bool) and (
            not isinstance(self.revision, int) or self.revision < 1
        ):
            raise JobServiceError("INVALID_JOB_SERVICE_REVISION")
        targets = self.targets
        if not isinstance(targets, tuple):
            raise JobServiceError("INVALID_JOB_SERVICE_TARGETS")
        seen: set[tuple[str, str]] = set()
        for target in targets:
            if not isinstance(target, JobServiceTarget):
                raise JobServiceError("INVALID_JOB_SERVICE_TARGETS")
            target.validate()
            key = (target.kind, target.node_id)
            if key in seen:
                raise JobServiceError("JOB_SERVICE_TARGET_DUPLICATE", str(key))
            seen.add(key)
        if self.default_project_id:
            self._validate_default_project()
        # The Batch Reports rule ("You must select a batch report to properly add the Batch Reports
        # job service", Ch.14 line 32822) is *not* checked here. Ch.11's procedure reaches the Batch
        # Report field only after the projects are assigned ("...add each project/EPS node for which
        # you want to run the batch report. ... In the Batch Report field, click …"), so a creation-
        # or assignment-time check would make the documented type impossible to add. It is enforced
        # where the reference product's sentence actually bites — when the job is run — by
        # :meth:`JobServiceService._run_blocker`, which records the reason in Last Run Status.
        if self.run_job == "after_previous_job":
            if (
                isinstance(self.after_job_num, bool)
                or not isinstance(self.after_job_num, int)
                or self.after_job_num < 1
            ):
                # "...run the job immediately after a previous job number." (line 32806)
                raise JobServiceError("JOB_SERVICE_AFTER_JOB_REQUIRED")
            if self.after_job_num == self.job_num:
                raise JobServiceError("JOB_SERVICE_AFTER_JOB_SELF")
            if self.weekday is not None or self.day_of_month is not None:
                raise JobServiceError("INVALID_JOB_SERVICE_CADENCE_FIELDS")
            return
        if self.batch_report_id and self.service_type != "batch_reports":
            # The field exists on the Job Options tab only "(For Batch Reports only)" (32821), and
            # "For Batch Reports jobs, only one batch report can be run." (line 23665)
            raise JobServiceError("JOB_SERVICE_BATCH_REPORT_NOT_APPLICABLE")
        if self.new_data_date and self.service_type != "apply_actuals":
            raise JobServiceError("JOB_SERVICE_DATA_DATE_NOT_APPLICABLE")
        if self.export_to and self.service_type != "export":
            raise JobServiceError("JOB_SERVICE_EXPORT_TO_NOT_APPLICABLE")
        if self.send_report_to and self.service_type != "batch_reports":
            raise JobServiceError("JOB_SERVICE_SEND_REPORT_NOT_APPLICABLE")
        if self.new_data_date:
            _parse_date(self.new_data_date)
        if self.run_job == "every_week":
            _require_weekday(self.weekday)
            if self.day_of_month is not None:
                raise JobServiceError("INVALID_JOB_SERVICE_CADENCE_FIELDS")
        elif self.run_job == "every_two_weeks":
            _require_weekday(self.weekday)
            if self.day_of_month is not None:
                raise JobServiceError("INVALID_JOB_SERVICE_CADENCE_FIELDS")
        elif self.run_job == "every_month":
            if self.weekday is not None:
                raise JobServiceError("INVALID_JOB_SERVICE_CADENCE_FIELDS")
            if (
                isinstance(self.day_of_month, bool)
                or not isinstance(self.day_of_month, int)
                or not 1 <= self.day_of_month <= 28
            ):
                raise JobServiceError("INVALID_JOB_SERVICE_DAY")
        if self.log_to_file and not self.log_path.strip():
            # "Enter a location for the file or accept the default." (line 32809) — a default
            # exists in the reference product; this deployment has no workstation to write to,
            # so the field is kept explicit instead of silently pointed somewhere invented.
            raise JobServiceError("JOB_SERVICE_LOG_PATH_REQUIRED")

    def _validate_default_project(self) -> None:
        """The Default Project checkbox has to be able to name a listed project.

        "Mark the checkbox for the project you want to use as the Default Project. If the project
        you want to select as the default is not listed because it is part of an EPS node you have
        listed, you must add the project separately to the list." (Ch.11 lines 23605-23607). The
        rule is stated twice in the procedure — once for Apply Actuals, once for Schedule — so it
        is enforced for every service that shows the checkbox rather than for Schedule alone.
        """
        if self.service_type not in {"apply_actuals", "schedule"}:
            raise JobServiceError("JOB_SERVICE_DEFAULT_PROJECT_NOT_APPLICABLE")
        listed = {t.node_id for t in self.targets if t.kind == "project"}
        if self.default_project_id not in listed:
            raise JobServiceError("JOB_SERVICE_DEFAULT_PROJECT_UNLISTED", self.default_project_id)

    # -- derived views ---------------------------------------------------
    def slot_after(self, after: datetime) -> datetime | None:
        """The next calendar occurrence strictly after ``after``, or ``None``.

        Weekly and monthly slots come from ``compute_next_run``, which is the same DST-aware
        helper the report schedule uses; a two-week job takes that weekly slot and, when the
        parity against its own anchor is wrong, the week after it. A job chained to another
        job's completion has no calendar slot at all.
        """
        if self.run_job == "after_previous_job":
            return None
        if after.tzinfo is None:
            after = after.replace(tzinfo=timezone.utc)
        if self.run_job == "every_two_weeks":
            # Fourteen days, counted from the job's own first weekly slot rather than from an
            # invented epoch: the dialog offers "every 2weeks … at a specific time" beside the
            # weekly choice (Ch.11 line 23591), so the row needs its own anchor and the only
            # date it owns before its first run is the one it was created on.
            anchor_day = self.created_at or self.last_run_at
            if anchor_day is None:
                raise JobServiceError("INVALID_JOB_SERVICE_ANCHOR")
            first = compute_next_run(
                cadence="weekly",
                run_time=self.run_time,
                timezone_name=self.timezone_name,
                weekday=self.weekday,
                after=anchor_day,
            )
            candidate = compute_next_run(
                cadence="weekly",
                run_time=self.run_time,
                timezone_name=self.timezone_name,
                weekday=self.weekday,
                after=after,
            )
            weeks = (candidate.astimezone(timezone.utc).date()
                     - first.astimezone(timezone.utc).date()).days // 7
            if weeks % 2:
                candidate = candidate + timedelta(days=7)
            return candidate
        cadence = "weekly" if self.run_job == "every_week" else "monthly"
        return compute_next_run(
            cadence=cadence,
            run_time=self.run_time,
            timezone_name=self.timezone_name,
            weekday=self.weekday,
            day_of_month=self.day_of_month,
            after=after,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "job_num": self.job_num,
            "job_name": self.job_name,
            "service_type": self.service_type,
            "service_type_label": JOB_SERVICE_TYPE_LABELS[self.service_type],
            "status": self.status,
            "application_user_login": self.application_user_login,
            "run_job": self.run_job,
            "run_job_label": RUN_JOB_MODE_LABELS[self.run_job],
            "run_time": self.run_time,
            "timezone": self.timezone_name,
            "weekday": self.weekday,
            "day_of_month": self.day_of_month,
            "after_job_num": self.after_job_num,
            "log_to_file": self.log_to_file,
            "log_path": self.log_path,
            "log_as_html": self.log_as_html,
            "targets": [{"kind": t.kind, "node_id": t.node_id} for t in self.targets],
            "default_project_id": self.default_project_id,
            "new_data_date": self.new_data_date,
            "batch_report_id": self.batch_report_id,
            "send_report_to": self.send_report_to,
            "export_to": self.export_to,
            "last_run_at": _iso(self.last_run_at),
            "next_run_at": _iso(self.next_run_at),
            "last_run_status": self.last_run_status,
            "last_run_detail": self.last_run_detail,
            "revision": self.revision,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "type_locked": bool(self.targets),
        }


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(timezone.utc).isoformat()


def _require_weekday(value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 6:
        raise JobServiceError("INVALID_JOB_SERVICE_WEEKDAY", repr(value))


def _parse_date(value: str) -> datetime:
    try:
        return datetime.combine(date.fromisoformat(value), time()).replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise JobServiceError("INVALID_JOB_SERVICE_DATA_DATE", value) from exc


#: The calendar helper this family borrows from the report schedule speaks its own codes. Only the
#: tails a job service can actually reach are translated; an unlisted one is passed through, because
#: relabelling a failure this family cannot produce would hide which argument of the shared helper
#: the deployment got wrong.
_SCHEDULE_CODES = {
    "INVALID_REPORT_SCHEDULE_WEEKDAY": "INVALID_JOB_SERVICE_WEEKDAY",
    "INVALID_REPORT_SCHEDULE_DAY": "INVALID_JOB_SERVICE_DAY",
    "INVALID_REPORT_SCHEDULE_RUN_TIME": "INVALID_JOB_SERVICE_RUN_TIME",
    "INVALID_REPORT_SCHEDULE_TIMEZONE": "INVALID_JOB_SERVICE_TIMEZONE",
    "INVALID_REPORT_SCHEDULE_CADENCE": "INVALID_JOB_SERVICE_CADENCE_FIELDS",
}


def _schedule_code(code: str) -> str:
    return _SCHEDULE_CODES.get(code, code)


@dataclass(frozen=True)
class JobServiceRunResult:
    """What one dispatched run reported back."""

    state: str
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"state": self.state, "detail": self.detail}


@dataclass(frozen=True)
class JobServiceRunContext:
    """Who the run is happening as, and where its identity came from.

    The reference product runs a job service on its own server, under the identity the row stores:
    "Application User Login Name: Lists the login name for the user running the job" (Ch.14 line
    32793), and Ch.11 tells the operator to "Be sure that this user has appropriate rights to perform
    the job" (line 23589). CUBI holds no credential for that login and no job-service server to run
    under it -- "The Job Service Server component must be installed to use the Job Services feature.
    Also, using the Job Services feature requires the appropriate level of security" (Ch.11 lines
    23560-23562) -- so the only principal this deployment can run an engine as is the one the platform
    already authenticated. Minting authority from a stored login string would let any profile that can
    write a row run a service as somebody who cannot.

    So a tick that arrives with a session runs the engines as that session, with every one of the
    engine's own gates in front of it; a tick that arrives without one gets
    ``JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED``, which is what the reference product's own Last Run
    Status reports when its server is missing. Running as the operator rather than as the row's
    Application User Login is a deliberate divergence, recorded as such in the parity register.
    """

    session_id: str | None = None
    tenant_id: str = ""
    actor_user_id: str = ""

    @property
    def anonymous(self) -> bool:
        """No session and no named principal: nobody this deployment could run an engine as."""

        return not self.session_id and not self.actor_user_id


#: What one run knows beyond the row and its targets. A leg that calls an engine needs its principal
#: from here; a leg that computes without one (a deployment that installed its own server) can ignore
#: it, which is why it arrives as an argument rather than as constructor state.
RunContext = JobServiceRunContext

JobDispatcher = Callable[
    [JobService, Sequence[str], "JobServiceRunContext"], JobServiceRunResult
]

#: The reasons a stored row can report at the tick without an HTTP status of its own. None of them is
#: a refusal of the *request*: the write that produced the row was allowed, and the row simply has
#: nothing to run against or is missing the option its Service Type needs. Each one is recorded the way
#: a real run is, so the Job Details tab can show the operator why the scheduled job did nothing.
JOB_SERVICE_RUN_REFUSALS = (
    "JOB_SERVICE_NO_TARGETS",
    "JOB_SERVICE_BATCH_REPORT_REQUIRED",
    "JOB_SERVICE_EXPORT_TARGET_REQUIRED",
    "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
)


class InMemoryJobServiceRegister:
    """The dictionary for a process without a database (tests, the preview's first boot)."""

    def __init__(self) -> None:
        self._jobs: dict[tuple[str, int], JobService] = {}
        self._next_num: dict[str, int] = {}

    def list(self, tenant_id: str) -> list[JobService]:
        return [j for (t, _), j in sorted(self._jobs.items()) if t == tenant_id]

    def get(self, tenant_id: str, job_num: int) -> JobService | None:
        return self._jobs.get((tenant_id, job_num))

    def save(self, job: JobService) -> JobService:
        job.validate()
        self._jobs[(job.tenant_id, job.job_num)] = job
        if job.job_num >= self._next_num.get(job.tenant_id, 0):
            self._next_num[job.tenant_id] = job.job_num + 1
        return job

    def delete(self, tenant_id: str, job_num: int) -> bool:
        return self._jobs.pop((tenant_id, job_num), None) is not None

    def allocate_job_num(self, tenant_id: str) -> int:
        return self._next_num.get(tenant_id, 1)


class JobServiceService:
    """Adds, edits, runs and deletes the services of one tenant's dictionary."""

    def __init__(
        self,
        register: Any,
        *,
        clock: Callable[[], datetime] | None = None,
        dispatcher: JobDispatcher | None = None,
        eps_children: Callable[[str, str], Iterable[str]] | None = None,
    ) -> None:
        self._register = register
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._dispatcher = dispatcher
        self._eps_children = eps_children

    # -- reads -----------------------------------------------------------
    def catalogue(self) -> dict[str, Any]:
        """The option lists the dialog's pickers are built from."""

        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "service_types": [
                {"value": v, "label": JOB_SERVICE_TYPE_LABELS[v]} for v in JOB_SERVICE_TYPES
            ],
            "statuses": list(JOB_SERVICE_STATUSES),
            "run_job_modes": [
                {"value": v, "label": RUN_JOB_MODE_LABELS[v]} for v in RUN_JOB_MODES
            ],
            "job_name_max": JOB_NAME_MAX,
            "privilege": "global.administer_job_services",
        }

    def rows(self, tenant_id: str) -> dict[str, Any]:
        jobs = self._register.list(tenant_id)
        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "jobs": [job.as_dict() for job in jobs],
            "catalogue": self.catalogue(),
        }

    def job(self, tenant_id: str, job_num: int) -> JobService:
        job = self._register.get(tenant_id, job_num)
        if job is None:
            raise JobServiceError("JOB_SERVICE_NOT_FOUND", str(job_num))
        return job

    def history(self, tenant_id: str, job_num: int) -> dict[str, Any]:
        """The two dates the Job Details tab reports, plus what the last run said."""

        job = self.job(tenant_id, job_num)
        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "job_num": job.job_num,
            "last_run_at": _iso(job.last_run_at),
            "last_run_status": job.last_run_status,
            "last_run_detail": job.last_run_detail,
            "next_run_at": _iso(job.next_run_at),
            "application_user_login": job.application_user_login,
            "log_to_file": job.log_to_file,
            "log_path": job.log_path,
            "log_as_html": job.log_as_html,
        }

    # -- writes ----------------------------------------------------------
    def add(
        self,
        tenant_id: str,
        *,
        job_name: str,
        service_type: str,
        status: str = "enabled",
        application_user_login: str = "",
        run_job: str = "every_week",
        run_time: str = "12:00",
        timezone_name: str = "UTC",
        weekday: int | None = None,
        day_of_month: int | None = None,
        after_job_num: int | None = None,
        log_to_file: bool = False,
        log_path: str = "",
        log_as_html: bool = False,
    ) -> JobService:
        """Job Services dialog, steps 2-6: Add, Job Name, Status, Service Type, Job Details."""

        now = self._clock()
        job_num = self._register.allocate_job_num(tenant_id)
        job = JobService(
            tenant_id=tenant_id,
            job_num=job_num,
            job_name=job_name.strip(),
            service_type=service_type,
            status=status,
            application_user_login=application_user_login,
            run_job=run_job,
            run_time=run_time,
            timezone_name=timezone_name,
            weekday=weekday,
            day_of_month=day_of_month,
            after_job_num=after_job_num,
            log_to_file=log_to_file,
            log_path=log_path,
            log_as_html=log_as_html,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        # Validated before the slot is computed: a weekly service with no weekday is a bad Add, and
        # the dialog has to hear that in this family's own code, not the borrowed calendar helper's.
        job.validate()
        job = self._with_schedule(job, after=now)
        return self._register.save(job)

    def edit(
        self, tenant_id: str, job_num: int, changes: Mapping[str, Any], revision: int
    ) -> JobService:
        """Steps 3-6 again on a selected row; the Service Type cell is the dialog's locked one."""

        job = self.job(tenant_id, job_num)
        if job.revision != revision:
            raise JobServiceError("JOB_SERVICE_STALE_REVISION", f"{job.revision}")
        if "service_type" in changes and changes["service_type"] != job.service_type:
            if job.targets:
                # "You cannot change the job service type once a project/EPS node is assigned in
                # the Job Options tab." (Ch.14 line 32840)
                raise JobServiceError("JOB_SERVICE_TYPE_LOCKED", str(job_num))
        fields = {
            "job_name": "job_name",
            "status": "status",
            "service_type": "service_type",
            "application_user_login": "application_user_login",
            "run_job": "run_job",
            "run_time": "run_time",
            # The row reads back as "timezone" (it is the column the dialog prints) while the Add body
            # names the same value "timezone_name"; both spellings are accepted on the edit so a client
            # can round-trip what it read.
            "timezone": "timezone_name",
            "timezone_name": "timezone_name",
            "weekday": "weekday",
            "day_of_month": "day_of_month",
            "after_job_num": "after_job_num",
            "log_to_file": "log_to_file",
            "log_path": "log_path",
            "log_as_html": "log_as_html",
            "default_project_id": "default_project_id",
            "new_data_date": "new_data_date",
            "batch_report_id": "batch_report_id",
            "send_report_to": "send_report_to",
            "export_to": "export_to",
        }
        unknown = set(changes) - set(fields)
        if unknown:
            raise JobServiceError("JOB_SERVICE_FIELD_UNKNOWN", ",".join(sorted(unknown)))
        updates: dict[str, Any] = {}
        for key, value in changes.items():
            target = fields[key]
            if target == "job_name" and isinstance(value, str):
                value = value.strip()
            updates[target] = value
        if not updates:
            raise JobServiceError("JOB_SERVICE_NO_CHANGES")
        now = self._clock()
        edited = replace(job, **updates, revision=job.revision + 1, updated_at=now)
        edited.validate()
        edited = self._with_schedule(edited, after=now)
        return self._register.save(edited)

    def assign(
        self, tenant_id: str, job_num: int, *, add: Sequence[Mapping[str, str]],
        remove: Sequence[Mapping[str, str]], revision: int,
    ) -> JobService:
        """The Job Options tab's Assign/Remove pair (Ch.14 lines 32816-32817)."""

        job = self.job(tenant_id, job_num)
        if job.revision != revision:
            raise JobServiceError("JOB_SERVICE_STALE_REVISION", f"{job.revision}")
        rows = list(job.targets)
        present = {(t.kind, t.node_id) for t in rows}
        for item in add:
            target = JobServiceTarget(str(item.get("kind", "")), str(item.get("node_id", "")))
            target.validate()
            if (target.kind, target.node_id) not in present:
                rows.append(target)
                present.add((target.kind, target.node_id))
        for item in remove:
            key = (str(item.get("kind", "")), str(item.get("node_id", "")))
            rows = [t for t in rows if (t.kind, t.node_id) != key]
        # Removing an EPS node is not taken to remove the projects under it that the operator listed
        # by hand: "If the project you want to select as the default is not listed because it is part
        # of an EPS node you have listed, you must add the project separately to the list."
        # (Ch.11 lines 23605-23607) — the separate row is the operator's own row, and the automatic
        # inclusion the guide mentions is the expansion the run performs over the stored list
        # (:meth:`_project_ids`), not a set of rows the tab keeps.
        if tuple(rows) == job.targets:
            # Assign and Remove are the only two buttons the tab has (lines 32816-32817), and a
            # request that leaves the list as it found it changes nothing. Letting it through would
            # bump the revision and reschedule Next Run for a row nobody edited, so it answers the
            # same refusal an empty cell edit does.
            raise JobServiceError("JOB_SERVICE_NO_CHANGES")
        now = self._clock()
        edited = replace(
            job,
            targets=tuple(rows),
            revision=job.revision + 1,
            updated_at=now,
            # A default project that was listed only because its parent EPS node was, and is now
            # gone with it, cannot stay marked: the checkbox names a listed project (line 23606).
            default_project_id=(
                job.default_project_id
                if not job.default_project_id
                or any(t.kind == "project" and t.node_id == job.default_project_id for t in rows)
                else ""
            ),
        )
        edited.validate()
        edited = self._with_schedule(edited, after=now)
        return self._register.save(edited)

    def delete(self, tenant_id: str, job_num: int, revision: int | None = None) -> None:
        """Dialog button "Delete: Removes the selected job service." (line 32858)."""

        job = self.job(tenant_id, job_num)
        if revision is not None and job.revision != revision:
            raise JobServiceError("JOB_SERVICE_STALE_REVISION", f"{job.revision}")
        if not self._register.delete(tenant_id, job_num):
            raise JobServiceError("JOB_SERVICE_NOT_FOUND", str(job_num))

    def _run_blocker(
        self, job: JobService, projects: Sequence[str]
    ) -> str | None:
        """Why this row cannot run yet, or ``None`` when the engine may be asked.

        Each reason is one of Ch.11/Ch.14's own sentences about the Job Options tab:

        * no listed project or EPS node — "Use the Job Options tab to list the projects/EPS nodes
          you want to run the job service for" (line 32814);
        * a Batch Reports service without the batch report — "You must select a batch report to
          properly add the Batch Reports job service" (line 32822);
        * an Export service with nowhere to write — "Export To: (For Export only) Click to specify
          the name and location for the export file" (line 32826).

        A service that is missing its options is still a row the operator is entitled to save (the
        fields are reached after the Assign step in Ch.11's procedure), so the refusal belongs to the
        run rather than to the write, and it lands in Last Run Status, which is the field Ch.11 says
        shows "a status message from the last job run".
        """

        if not projects:
            return "JOB_SERVICE_NO_TARGETS"
        if job.service_type == "batch_reports" and not job.batch_report_id.strip():
            return "JOB_SERVICE_BATCH_REPORT_REQUIRED"
        if job.service_type == "export" and not job.export_to.strip():
            return "JOB_SERVICE_EXPORT_TARGET_REQUIRED"
        return None

    def run_now(
        self,
        tenant_id: str,
        job_num: int,
        *,
        context: JobServiceRunContext | None = None,
    ) -> dict[str, Any]:
        """Run the service once, now, through the engine that already owns the work.

        ``context`` is who the run happens as. With no dispatcher at all, or with one whose legs need
        a principal and none given, the row records
        ``JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED`` rather than an ``OK`` nobody earned.
        """

        job = self.job(tenant_id, job_num)
        now = self._clock()
        projects = self._project_ids(job)
        run_as = context or JobServiceRunContext(tenant_id=tenant_id)
        blocker = self._run_blocker(job, projects)
        if blocker is not None:
            # The row is complete enough to store but cannot run. Ch.11's procedure reports this in the
            # same column a real run would fill — "The Last Run Status field shows a status message
            # from the last job run" (line 23589) — so the reason is recorded rather than raised: the
            # operator sees why the scheduled job did nothing.
            ran = JobServiceRunResult("refused", blocker)
        elif self._dispatcher is None or (
            getattr(self._dispatcher, "requires_principal", False) and run_as.anonymous
        ):
            # The reference product needs its own server for this: "The Job Service Server
            # component must be installed to use the Job Services feature." (line 23560). CUBI
            # has no such component in this deployment, so an unwired dispatcher -- or one whose
            # legs authorize through the platform and have been handed no principal -- is
            # reported as what it is instead of storing a run that never happened.
            ran = JobServiceRunResult(
                "refused", "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
            )
        else:
            ran = self._dispatcher(job, projects, run_as)
            if not isinstance(ran, JobServiceRunResult):
                raise JobServiceError("JOB_SERVICE_DISPATCHER_SHAPE")
        edited = replace(
            job,
            last_run_at=now,
            last_run_status=LAST_RUN_OK if ran.state == "ok" else ran.state,
            last_run_detail=ran.detail,
            next_run_at=self._slot(job, after=now),
            revision=job.revision + 1,
            updated_at=now,
        )
        self._register.save(edited)
        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "job_num": job_num,
            "state": ran.state,
            "detail": ran.detail,
            "projects": list(projects),
            "record": edited.as_dict(),
        }

    def due(self, tenant_id: str) -> list[JobService]:
        """Enabled jobs whose Next Run date has arrived.

        Help makes the schedule the server's business, not the client's ("If a job does not run as
        scheduled, check with your system administrator", line 23562), so this is the honest half
        of that in this deployment: the dates are stored and readable, and a job is due when its
        stored date has passed.
        """
        now = self._clock()
        due: list[JobService] = []
        for job in self._register.list(tenant_id):
            if job.status != "enabled" or job.next_run_at is None:
                continue
            if job.next_run_at <= now:
                due.append(job)
        return due

    def run_due(
        self,
        tenant_id: str,
        *,
        context: JobServiceRunContext | None = None,
    ) -> dict[str, Any]:
        """The deployment's stand-in for the Job Service Server: run every job that is due.

        Ch.11 gives the schedule to the server rather than the dialog — "If a job does not run as
        scheduled, check with your system administrator" (line 23562) — so this is the tick a
        deployment calls, the same shape as ``ReportScheduleRunner.run_due``, and not a button the
        reference product does not have. Each job goes through :meth:`run_now`, the only path that
        writes Last Run, so a job the dispatcher refused is recorded as refused instead of reported
        as a run.

        ``context`` carries the principal the engines are asked to act for. The served tick has one
        (the caller of ``POST /p6/job-services/run-due``); a cron with no session gets the
        server-component refusal, because CUBI cannot run a row as the login stored on it.
        """

        results = [
            self.run_now(tenant_id, job.job_num, context=context)
            for job in self.due(tenant_id)
        ]
        return {
            "contract_version": P6_JOB_SERVICE_CONTRACT,
            "checked": len(results),
            "ran": len([item for item in results if item["state"] == "ok"]),
            "refused": len([item for item in results if item["state"] != "ok"]),
            "results": results,
        }

    # -- internals -------------------------------------------------------
    def _project_ids(self, job: JobService) -> tuple[str, ...]:
        ids: list[str] = []
        for target in job.targets:
            if target.kind == "project":
                if target.node_id not in ids:
                    ids.append(target.node_id)
            elif self._eps_children is not None:
                for child in self._eps_children(job.tenant_id, target.node_id):
                    if str(child) not in ids:
                        ids.append(str(child))
        return tuple(ids)

    def _slot(self, job: JobService, *, after: datetime) -> datetime | None:
        if job.status != "enabled":
            return None
        try:
            return job.slot_after(after)
        except ReportScheduleError as exc:
            raise JobServiceError(_schedule_code(str(exc))) from exc

    def _with_schedule(self, job: JobService, *, after: datetime) -> JobService:
        return replace(job, next_run_at=self._slot(job, after=after))


__all__ = [
    "JOB_NAME_MAX",
    "JOB_SERVICE_RUN_REFUSALS",
    "JOB_SERVICE_STATUSES",
    "JOB_SERVICE_TYPES",
    "LAST_RUN_OK",
    "P6_JOB_SERVICE_CONTRACT",
    "RUN_JOB_MODES",
    "InMemoryJobServiceRegister",
    "JobDispatcher",
    "JobService",
    "JobServiceError",
    "JobServiceRunContext",
    "JobServiceRunResult",
    "JobServiceService",
    "JobServiceTarget",
]
