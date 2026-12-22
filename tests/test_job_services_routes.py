"""The Job Services HTTP surface: four reads, five actions, one privilege box (TOOLS-004).

``test_job_services.py`` measures the model and ``test_job_services_persistence.py`` the two
registers. What is proven here is the boundary the dialog calls, read off the live router rather
than from its docstring:

| verb | path | answer |
| --- | --- | --- |
| GET | ``/p6/job-services`` | 200 the tenant's rows plus the vocabulary |
| GET | ``/p6/job-services/catalogue`` | 200 five types, two statuses, four Run Job settings |
| GET | ``/p6/job-services/<job num>`` | 200 one row, or 404 |
| GET | ``/p6/job-services/<job num>/history`` | 200 the two dates the Job Details tab prints |
| POST | ``/p6/job-services`` | 201 the added row at revision 1 |
| PATCH/PUT | ``/p6/job-services/<job num>`` | 200, or 409 on the locked Service Type cell |
| POST | ``/p6/job-services/<job num>/assign`` | 200 the Job Options list after Assign/Remove |
| POST | ``/p6/job-services/run-due`` | 200 the tick's tally, each refusal recorded, not hidden |
| DELETE | ``/p6/job-services/<job num>`` | 200, and the row answers 404 afterwards |

Every write answers to the one box the reference product prints for this window -- "Administer Job
Services option Determines whether the profile will enable users to set up the Apply Actuals, Batch
Reports, Export, Schedule, and Summarize services to run at specific time intervals using the Job
Service" (G57535-02 Ch.12, PDF p.485) -- while browsing needs only the ordinary project read, as in
every other Tools window. The tick is here because Ch.11 puts execution on a component this
deployment does not have: "The Job Service Server component must be installed to use the Job
Services feature." (line 23560) A refused run still writes Last Run, which is what the dialog's own
column shows, so this file proves the refusal is visible rather than swallowed. A service whose own
option is missing is refused the same way rather than at the write: Ch.11 assigns the projects before
the Job Options fields are typed, so saving the row is legal and only running it needs the batch
report or the export path.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http import job_services_routes as routes_module
from construction_pm.http.job_services_routes import (
    _BAD_REQUEST,
    _CONFLICT,
    _NOT_FOUND,
    _RESERVED_TAILS,
    _SERVER,
    SESSION_COOKIE,
    JobServicesHttpRoutes,
    _action_for,
    _message_key,
    _parse_scope,
    _status_for,
)
from construction_pm.job_services import (
    JOB_SERVICE_RUN_REFUSALS,
    JOB_SERVICE_TYPES,
    P6_JOB_SERVICE_CONTRACT,
    RUN_JOB_MODES,
    InMemoryJobServiceRegister,
    JobServiceRunResult,
    JobServiceService,
)
from construction_pm.privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)

SCOPE = BackendScope("T1", "P1", 3)
BASE = "/api/projects/P1/p6/job-services"
FIXED_NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
PRIVILEGE = "global.administer_job_services"

#: The Add the dialog can actually make: a Schedule service on the weekly slot. Schedule needs nothing
#: beyond the fields Add collects, unlike the Batch Reports and Export services whose extra option is
#: typed on the Job Options tab after the row exists -- see
#: ``test_a_batch_report_service_without_a_batch_saves_and_refuses_its_run``.
SCHEDULE_JOB = {
    "job_name": "Weekly schedule",
    "service_type": "schedule",
    "run_job": "every_week",
    "weekday": 0,
    "run_time": "02:00",
    "timezone_name": "UTC",
}


class Clock:
    """One clock for both halves of the family, with the hour-hand the tick test needs.

    ``advance`` exists because the due question is a comparison against ``now``: a register built at
    a fixed date can only be shown to hold a due job by moving the deployment's clock past the
    stored Next Run, never by writing the date behind the service's back.
    """

    def __init__(self) -> None:
        self._now = FIXED_NOW

    def now(self) -> datetime:
        self._now = self._now + timedelta(minutes=1)
        return self._now

    def advance(self, **kwargs: int) -> None:
        self._now = self._now + timedelta(**kwargs)


class RecordingAudit:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, **row: Any) -> None:
        self.rows.append(row)

    def actions(self) -> list[str]:
        return [str(row["action"]) for row in self.rows]

    def last(self, action: str) -> dict[str, Any]:
        matches = [row for row in self.rows if row["action"] == action]
        assert matches, action
        return matches[-1]


class ExplodingAudit:
    def record(self, **row: Any) -> None:
        raise RuntimeError("the audit store is down")


class Gateway:
    """A session whose project, roles and tenant can each be made to fail."""

    def __init__(
        self,
        *,
        user_id: str = "ops-1",
        roles: tuple[str, ...] = ("planner",),
        unknown_session: bool = False,
        no_project: bool = False,
        foreign_tenant: bool = False,
    ) -> None:
        self.user_id = user_id
        self.roles = roles
        self.unknown_session = unknown_session
        self.no_project = no_project
        self.foreign_tenant = foreign_tenant
        self.seen: list[tuple[str, str]] = []

    def get_session(self, session_id: str, *, now: datetime) -> Any:
        self.seen.append(("session", session_id))
        if self.unknown_session:
            raise SessionError("expired")
        return type(
            "S",
            (),
            {"user_id": self.user_id, "tenant_id": SCOPE.tenant_id, "roles": self.roles},
        )()

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any:
        self.seen.append(("project", project_id))
        if self.no_project:
            raise ProjectLifecycleError("not a member")

        class Context:
            revision = SCOPE.project_revision
            tenant_id = SCOPE.tenant_id

            def __init__(self, project_id: str, *, auth_tenant: str, user_id: str) -> None:
                self.project_id = project_id
                self.auth_tenant = auth_tenant
                self.user_id = user_id

            def authorization_context(self, roles):
                return AuthorizationContext(
                    tenant_id=self.auth_tenant,
                    project_id=self.project_id,
                    user_id=self.user_id,
                    roles=frozenset(roles),
                )

        return type(
            "R",
            (),
            {
                "context": Context(
                    project_id,
                    auth_tenant="tenant-2" if self.foreign_tenant else SCOPE.tenant_id,
                    user_id=self.user_id,
                )
            },
        )()


class AdministrationApi:
    """The Module Access checkbox and the profile matrix, both answerable on one knob."""

    def __init__(
        self, *, module_allowed: bool = True, decision: GateDecision | None = None
    ) -> None:
        self.module_allowed = module_allowed
        self.decision = decision
        self.route_keys: list[Any] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> GateDecision:
        return GateDecision(
            allowed=self.module_allowed,
            reason="module-off" if not self.module_allowed else "module-on",
        )

    def mutation_gate(self, auth: Any, *, route: Any) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.decision is not None:
            return (
                self.decision
                if self.decision.route is not None
                else replace_route(self.decision, route)
            )
        return GateDecision(allowed=True, reason="profile-allowed", route=route)


def replace_route(decision: GateDecision, route: Any) -> GateDecision:
    from dataclasses import replace

    return replace(decision, route=route)


def profile_denied() -> GateDecision:
    """The answer a profile without the Administer Job Services box gets.

    The reason string is the administration API's own: ``profile-denied`` is what makes the router
    answer ``PRIVILEGE_DENIED`` with the box named, rather than the coarser write refusal.
    """

    return GateDecision(allowed=False, reason="profile-denied")


def build_routes(
    *,
    register: Any | None = None,
    gateway: Gateway | None = None,
    administration: AdministrationApi | None = ...,  # type: ignore[assignment]
    dispatcher: Any | None = None,
    eps_children: Any | None = None,
    audit: Any | None = ...,  # type: ignore[assignment]
    clock: Clock | None = None,
) -> tuple[JobServicesHttpRoutes, Any, Gateway, Clock, Any]:
    tick = clock or Clock()
    store = register if register is not None else InMemoryJobServiceRegister()
    session = gateway or Gateway()
    gate = AdministrationApi() if administration is ... else administration
    recorder = RecordingAudit() if audit is ... else audit
    routes = JobServicesHttpRoutes(
        service=JobServiceService(
            store,
            clock=tick.now,
            dispatcher=dispatcher,
            **({"eps_children": eps_children} if eps_children is not None else {}),
        ),
        sessions=session,
        **({"administration_api": gate} if gate is not None else {}),
        **({"audit_recorder": recorder} if recorder is not None else {}),
        clock=tick,
    )
    return routes, store, session, tick, recorder


def call(
    routes: JobServicesHttpRoutes,
    verb: str,
    path: str,
    *,
    body: Any = None,
    cookies: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    response = routes.handle(
        verb, path, cookies={"cp_session": "s-1"} if cookies is None else cookies, body=raw
    )
    assert response is not None, (verb, path)
    status, headers, payload = response
    assert headers["Content-Type"].startswith("application/json")
    return status, json.loads(payload.decode("utf-8"))


def added(routes: JobServicesHttpRoutes, **changes: Any) -> dict[str, Any]:
    status, body = call(routes, "POST", BASE, body={**SCHEDULE_JOB, **changes})
    assert status == 201, body
    return body


# -- the route table itself ------------------------------------------------


def test_the_family_owns_only_its_own_namespace() -> None:
    routes, *_ = build_routes()
    assert routes.owns(BASE)
    assert routes.owns(BASE + "/3/history")
    assert not routes.owns("/api/projects/P1/p6/leveling-log")
    assert not routes.owns("/api/projects/P1/p6/status-update/1")
    assert not routes.owns("/api/projects/P1")
    assert routes.handle("GET", "/api/projects/P1/p6/reporting", cookies={"cp_session": "s-1"}) is None


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (BASE, ("P1", [])),
        (BASE + "/catalogue", ("P1", ["catalogue"])),
        (BASE + "/7", ("P1", ["7"])),
        (BASE + "/7/history", ("P1", ["7", "history"])),
        # The id is taken as it arrived, escaped or not, exactly as the other p6 families parse it:
        # the lifecycle router owns percent-decoding, and a second decoder here could disagree.
        ("/api/projects/P%201/p6/job-services", ("P%201", [])),
        ("/api/projects/P1/p6/job-services/", ("P1", [])),
    ],
)
def test_the_scope_parser_recovers_the_project_and_the_tail(path: str, expected: Any) -> None:
    assert _parse_scope(path) == expected


@pytest.mark.parametrize(
    "path",
    [
        "/api/projects/P1",
        "/api/projects/P1/p6",
        "/api/projects//p6/job-services",
        "/api/enterprise/P1/p6/job-services",
        "/api/projects/P1/p6/job_services",
    ],
)
def test_a_path_outside_the_namespace_is_left_to_the_lifecycle_router(path: str) -> None:
    assert _parse_scope(path) is None


@pytest.mark.parametrize(
    ("verb", "tail", "action"),
    [
        ("POST", [], "add"),
        ("POST", ["run-due"], "run_due"),
        ("POST", ["4", "assign"], "assign"),
        ("PATCH", ["4"], "edit"),
        ("PUT", ["4"], "edit"),
        ("DELETE", ["4"], "delete"),
        ("POST", ["4"], None),
        ("POST", ["assign"], None),
        ("PATCH", ["run-due"], None),
        ("DELETE", ["catalogue"], None),
        ("PUT", ["4", "assign"], None),
    ],
)
def test_each_path_resolves_to_exactly_one_service_call(
    verb: str, tail: list[str], action: str | None
) -> None:
    assert _action_for(verb=verb, tail=tail) == action


def test_no_verb_reads_a_reserved_tail_as_though_it_were_a_job_number() -> None:
    # A job number is an integer (Help's "Job #" column), so the four reserved words can never name
    # a row; GET /run-due is a wrong verb, not a wrong number.
    routes, *_ = build_routes()
    assert "run-due" in _RESERVED_TAILS
    for tail in sorted(_RESERVED_TAILS):
        if tail == "catalogue":
            continue
        status, body = call(routes, "GET", f"{BASE}/{tail}")
        assert status == 405, tail
        assert body["code"] == "METHOD_NOT_ALLOWED", tail


# -- session, module and scope ---------------------------------------------


def test_a_request_without_a_session_is_refused_before_any_register_is_read() -> None:
    routes, store, session, _tick, _audit = build_routes()
    status, body = call(routes, "GET", BASE, cookies={})
    assert (status, body["code"]) == (401, "SESSION_REQUIRED")
    assert session.seen == []


def test_an_expired_session_answers_the_same_401_as_no_session_at_all() -> None:
    routes, *_ = build_routes(gateway=Gateway(unknown_session=True))
    status, body = call(routes, "GET", BASE)
    assert (status, body["code"]) == (401, "SESSION_REQUIRED")


def test_the_module_access_checkbox_closes_the_whole_family_before_the_project_is_opened() -> None:
    routes, _store, session, _tick, audit = build_routes(
        gateway=Gateway(), administration=AdministrationApi(module_allowed=False)
    )
    status, body = call(routes, "GET", BASE)
    assert (status, body["code"]) == (403, MODULE_DENIED)
    assert [step for step in session.seen if step[0] == "project"] == [], (
        "the project is never opened for a module that is off"
    )
    assert audit.last("module.denied")["entity_id"] == ENGINEERING_MODULE


def test_a_project_the_session_cannot_open_leaves_the_dictionary_unreachable() -> None:
    routes, *_ = build_routes(gateway=Gateway(no_project=True))
    status, body = call(routes, "GET", BASE)
    assert (status, body["code"]) == (403, "AUTHORIZATION_DENIED")


def test_an_authorization_context_from_another_tenant_is_cross_scope_access() -> None:
    routes, *_ = build_routes(gateway=Gateway(foreign_tenant=True))
    status, body = call(routes, "GET", BASE)
    assert (status, body["code"]) == (403, "CROSS_SCOPE_ACCESS")


# -- reads ------------------------------------------------------------------


def test_the_empty_dictionary_answers_with_rows_and_the_vocabulary_in_one_response() -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "GET", BASE)
    assert status == 200
    assert body["contract_version"] == P6_JOB_SERVICE_CONTRACT
    assert body["jobs"] == []
    assert [i["value"] for i in body["catalogue"]["service_types"]] == list(JOB_SERVICE_TYPES)


def test_the_catalogue_carries_the_dialog_s_own_option_lists_and_privilege() -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "GET", f"{BASE}/catalogue")
    assert status == 200
    assert body["privilege"] == PRIVILEGE
    assert body["statuses"] == ["enabled", "disabled"]
    assert [i["value"] for i in body["run_job_modes"]] == list(RUN_JOB_MODES)
    assert [i["label"] for i in body["service_types"]] == [
        "Apply Actuals",
        "Batch Reports",
        "Export",
        "Schedule",
        "Summarize",
    ]
    assert body["job_name_max"] == 100


def test_a_browse_needs_only_the_project_read_that_every_other_tools_window_needs() -> None:
    # No administration API at all: the coarse role decides. A viewer reads the list and cannot
    # write it, which is the reading of Ch.12's box ("…enable users to set up…") as a write gate.
    routes, *_ = build_routes(gateway=Gateway(roles=("viewer",)), administration=None)
    status, body = call(routes, "GET", BASE)
    assert status == 200, body
    status, body = call(routes, "POST", BASE, body=SCHEDULE_JOB)
    assert (status, body["code"]) == (403, "JOB_SERVICE_WRITE_REFUSED")


def test_one_row_and_its_history_are_addressable_by_job_number() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    num = row["job_num"]
    status, body = call(routes, "GET", f"{BASE}/{num}")
    assert status == 200
    assert body["service_type"] == "schedule"
    assert body["revision"] == 1
    status, history = call(routes, "GET", f"{BASE}/{num}/history")
    assert status == 200
    assert history["last_run_at"] is None, "a service that never ran has no Last Run to print"
    assert history["next_run_at"] == row["next_run_at"]


def test_a_job_number_the_dictionary_does_not_hold_answers_404_on_every_read() -> None:
    routes, *_ = build_routes()
    for path in (f"{BASE}/9", f"{BASE}/9/history"):
        status, body = call(routes, "GET", path)
        assert (status, body["code"]) == (404, "JOB_SERVICE_NOT_FOUND"), path


@pytest.mark.parametrize("raw", ["abc", "0", "-3", "1.5", "%20", "  "])
def test_a_job_number_that_is_not_an_integer_is_a_bad_request(raw: str) -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "GET", f"{BASE}/{raw}")
    assert status == 400, raw
    assert body["code"] == "INVALID_JOB_SERVICE_NUM", raw


# -- Add --------------------------------------------------------------------


def test_add_writes_the_row_at_revision_one_with_a_next_run_and_no_last_run() -> None:
    routes, store, _session, _tick, audit = build_routes()
    status, body = call(routes, "POST", BASE, body=SCHEDULE_JOB)
    assert status == 201
    row = body
    assert row["job_name"] == "Weekly schedule"
    assert row["status"] == "enabled"
    assert row["revision"] == 1
    assert row["last_run_at"] is None
    assert row["next_run_at"] is not None, "the row a dialog shows carries a scheduled date"
    assert row["targets"] == []
    assert [j.job_num for j in store.list(SCOPE.tenant_id)] == [row["job_num"]]
    recorded = audit.last("job_services.add")
    assert recorded["entity_kind"] == "job_services"
    assert recorded["entity_id"] == str(row["job_num"])
    assert recorded["detail"]["service_type"] == "schedule"


def test_job_numbers_are_allocated_by_the_tenant_not_by_the_opened_project() -> None:
    # The dictionary is the tenant's: Ch.12 puts the box on the profile and Ch.14 has one Job
    # Services list per installation, opened through any project of that tenant.
    routes, *_ = build_routes()
    first = added(routes)
    second = added(
        routes,
        job_name="Monthly schedule",
        run_job="every_month",
        day_of_month=5,
        weekday=None,
    )
    assert second["job_num"] == first["job_num"] + 1
    status, body = call(routes, "GET", "/api/projects/P2/p6/job-services")
    assert status == 200
    assert [row["job_num"] for row in body["jobs"]] == [first["job_num"], second["job_num"]]


def test_add_refuses_the_service_types_and_statuses_the_dialog_does_not_offer() -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "service_type": "publish"})
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_TYPE")
    status, body = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "status": "paused"})
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_STATUS")


def test_a_batch_report_service_without_a_batch_saves_and_refuses_its_run() -> None:
    # "You must select a batch report to properly add the Batch Reports job service." (line 32822)
    # Ch.11's procedure types the options after the projects are assigned, so the row is saveable and
    # the sentence bites when the service runs: the reason lands in Last Run Status, which is the field
    # Help describes as showing "a status message from the last job run".
    routes, store, _session, tick, _audit = build_routes()
    status, row = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "service_type": "batch_reports"})
    assert status == 201, row
    assert row["service_type"] == "batch_reports"
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    _tick_status, tick_body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert tick_body["ran"] == 0, tick_body
    assert tick_body["refused"] == 1, tick_body
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.last_run_status == "refused"
    assert stored.last_run_detail == "JOB_SERVICE_BATCH_REPORT_REQUIRED"
    _history_status, history = call(routes, "GET", f"{BASE}/{row['job_num']}/history")
    assert history["last_run_status"] == "refused", history
    assert history["last_run_detail"] == "JOB_SERVICE_BATCH_REPORT_REQUIRED", history


def test_a_batch_report_service_with_its_batch_reaches_the_executor() -> None:
    # The refusal above is the missing option, not the service type: name the batch report and the
    # same tick gets as far as this deployment's missing Job Service Server component.
    seen: list[tuple[int, tuple[str, ...]]] = []

    def dispatcher(job, projects, run_as):
        seen.append((job.job_num, tuple(projects)))
        return JobServiceRunResult("ok", "batch delivered")

    routes, store, _session, tick, _audit = build_routes(dispatcher=dispatcher)
    _status, row = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "service_type": "batch_reports"})
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    _edit_status, edited = call(
        routes,
        "PATCH",
        f"{BASE}/{row['job_num']}",
        body={"changes": {"batch_report_id": "batch-7"}, "revision": 2},
    )
    assert edited["batch_report_id"] == "batch-7", edited
    tick.advance(days=8)
    _tick_status, tick_body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert tick_body["ran"] == 1, tick_body
    assert seen == [(row["job_num"], ("p-a",))]
    assert store.list(SCOPE.tenant_id)[0].last_run_detail == "batch delivered"


def test_an_export_service_without_a_destination_refuses_its_run() -> None:
    # "(For Export only) Click to specify the name and location for the export file" (line 32826).
    routes, store, _session, tick, _audit = build_routes()
    _status, row = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "service_type": "export"})
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    _tick_status, tick_body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert tick_body["refused"] == 1, tick_body
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.job_num == row["job_num"]
    assert stored.last_run_detail == "JOB_SERVICE_EXPORT_TARGET_REQUIRED"


def test_a_service_assigned_to_nothing_reports_that_it_has_no_targets() -> None:
    # Help's Job Options tab is the field list a job runs against; with no project and no EPS node the
    # executor would be asked to schedule nothing, so the tick says so in Last Run Status.
    routes, store, _session, tick, _audit = build_routes()
    added_row = added(routes)
    tick.advance(days=8)
    _status, tick_body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert tick_body["refused"] == 1, tick_body
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.job_num == added_row["job_num"]
    assert stored.last_run_detail == "JOB_SERVICE_NO_TARGETS"


def test_a_malformed_body_is_refused_before_the_register_is_touched() -> None:
    routes, store, *_ = build_routes()
    response = routes.handle("POST", BASE, cookies={"cp_session": "s-1"}, body=b"{not json")
    assert response is not None
    status, _headers, payload = response
    assert (status, json.loads(payload)["code"]) == (400, "JOB_SERVICE_BODY_INVALID")
    assert store.list(SCOPE.tenant_id) == []


def test_a_weekly_service_without_a_weekday_is_a_bad_request() -> None:
    routes, *_ = build_routes()
    payload = {k: v for k, v in SCHEDULE_JOB.items() if k != "weekday"}
    status, body = call(routes, "POST", BASE, body=payload)
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_WEEKDAY")


def test_log_to_file_without_a_location_is_refused_with_the_dialog_s_own_conflict() -> None:
    # "...enter a location for the file or accept the default." (line 32809) This deployment has no
    # workstation default to accept, so the field stays explicit and the refusal is a 409.
    routes, *_ = build_routes()
    status, body = call(routes, "POST", BASE, body={**SCHEDULE_JOB, "log_to_file": True})
    assert (status, body["code"]) == (409, "JOB_SERVICE_LOG_PATH_REQUIRED")


# -- Edit -------------------------------------------------------------------


def test_edit_moves_the_row_and_the_revision_forward_together() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"job_name": "Nightly schedule", "run_time": "23:30"}, "revision": 1},
    )
    assert status == 200
    assert body["job_name"] == "Nightly schedule"
    assert body["run_time"] == "23:30"
    assert body["revision"] == 2
    assert body["next_run_at"] != row["next_run_at"], "a moved run time moves the scheduled slot"


def test_put_answers_the_same_edit_as_patch() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PUT", f"{BASE}/{row['job_num']}",
        body={"changes": {"status": "disabled"}, "revision": 1},
    )
    assert status == 200
    assert body["status"] == "disabled"
    assert body["next_run_at"] is None, "Ch.14: a disabled service is not scheduled"


def test_an_edit_against_a_revision_the_row_has_moved_past_is_a_conflict() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"job_name": "Second"}, "revision": 1},
    )
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"job_name": "Third"}, "revision": 1},
    )
    assert (status, body["code"]) == (409, "JOB_SERVICE_STALE_REVISION")
    # The detail is the revision the row actually holds, which is the number a client has to read
    # before it can retry; the submitted one is the value the caller already knows.
    assert body["details"]["reason"] == "2"


def test_an_edit_that_names_a_field_the_tab_has_no_cell_for_is_refused_by_name() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"job_num": 99}, "revision": 1},
    )
    assert (status, body["code"]) == (400, "JOB_SERVICE_FIELD_UNKNOWN")
    assert "job_num" in body["details"]["reason"]


def test_an_empty_change_set_is_refused_rather_than_bumping_the_revision() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(routes, "PATCH", f"{BASE}/{row['job_num']}", body={"changes": {}, "revision": 1})
    assert (status, body["code"]) == (400, "JOB_SERVICE_NO_CHANGES")
    _status, again = call(routes, "GET", f"{BASE}/{row['job_num']}")
    assert again["revision"] == 1


def test_the_service_type_cell_locks_once_a_project_is_assigned() -> None:
    # "You cannot change the job service type once a project/EPS node is assigned in the Job
    # Options tab." (Ch.14)
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"service_type": "summarize"}, "revision": 2},
    )
    assert (status, body["code"]) == (409, "JOB_SERVICE_TYPE_LOCKED")
    _status, still = call(routes, "GET", f"{BASE}/{row['job_num']}")
    assert still["service_type"] == "schedule"


def test_a_service_type_edit_before_any_assignment_is_allowed() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"service_type": "summarize"}, "revision": 1},
    )
    assert status == 200, body
    assert body["service_type"] == "summarize"


def test_the_revision_may_come_from_the_query_string_for_a_replacing_put() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PUT", f"{BASE}/{row['job_num']}?revision=1",
        body={"changes": {"job_name": "Query revision"}},
    )
    assert status == 200, body
    assert body["revision"] == 2


def test_a_revision_that_is_not_a_number_is_a_bad_request() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}", body={"changes": {"job_name": "x"}, "revision": "old"}
    )
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_REVISION")


# -- Job Options (assign) ---------------------------------------------------


def test_assign_lists_the_nodes_the_tab_adds_and_keeps_their_kinds() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={
            "add": [
                {"kind": "project", "node_id": "p-a"},
                {"kind": "eps", "node_id": "eps-1"},
            ],
            "remove": [],
            "revision": 1,
        },
    )
    assert status == 200
    assert [(t["kind"], t["node_id"]) for t in body["targets"]] == [
        ("project", "p-a"),
        ("eps", "eps-1"),
    ]
    assert body["revision"] == 2


def test_assign_removes_a_node_and_an_absent_key_is_read_as_nothing_to_add() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}, {"kind": "project", "node_id": "p-b"}],
              "remove": [], "revision": 1},
    )
    status, body = call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"remove": [{"kind": "project", "node_id": "p-a"}], "revision": 2},
    )
    assert status == 200, body
    assert [t["node_id"] for t in body["targets"]] == ["p-b"]


def test_the_default_project_has_to_be_one_of_the_listed_projects() -> None:
    # "If the project you want to select as the default is not listed because it is part of an EPS
    # node you have listed, you must add the project separately to the list." (Ch.11)
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"default_project_id": "p-zzz"}, "revision": 2},
    )
    assert (status, body["code"]) == (409, "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED")


def test_assigning_an_eps_node_stores_the_node_the_operator_assigned() -> None:
    # Assigning an EPS node "automatically includes all child EPS nodes and projects in the job
    # list" (Ch.11) — an expansion the run performs, not a list of rows the dialog invents, so the
    # stored targets keep the node and the tick is what widens it.
    routes, *_ = build_routes(eps_children=lambda tenant, node: ["p-child"])
    row = added(routes)
    _status, assigned = call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "eps", "node_id": "eps-1"}], "remove": [], "revision": 1},
    )
    assert [t["node_id"] for t in assigned["targets"]] == ["eps-1"]
    _status, again = call(routes, "GET", f"{BASE}/{row['job_num']}")
    assert [t["kind"] for t in again["targets"]] == ["eps"]


def test_a_target_list_that_is_not_a_list_of_objects_is_refused_at_the_edge() -> None:
    # A client that sends "remove": "p-a" must not be read as "nothing to remove": the node would
    # silently stay assigned.
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": "p-a", "remove": [], "revision": 1},
    )
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_TARGETS")


def test_assigning_an_unknown_node_kind_is_a_bad_request() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "wbs", "node_id": "x"}], "remove": [], "revision": 1},
    )
    assert (status, body["code"]) == (400, "INVALID_JOB_SERVICE_TARGET_KIND")


# -- Delete -----------------------------------------------------------------


def test_delete_removes_the_row_and_every_later_read_answers_404() -> None:
    # Dialog button "Delete: Removes the selected job service." (line 32858)
    routes, store, _session, _tick, audit = build_routes()
    row = added(routes)
    status, body = call(routes, "DELETE", f"{BASE}/{row['job_num']}", body={})
    assert status == 200
    assert body["deleted"] == row["job_num"]
    assert store.list(SCOPE.tenant_id) == []
    assert call(routes, "GET", f"{BASE}/{row['job_num']}")[0] == 404
    assert audit.last("job_services.delete")["entity_id"] == str(row["job_num"])


def test_delete_may_carry_the_revision_the_row_was_read_at() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"job_name": "Renamed"}, "revision": 1},
    )
    status, body = call(routes, "DELETE", f"{BASE}/{row['job_num']}?revision=1", body={})
    assert (status, body["code"]) == (409, "JOB_SERVICE_STALE_REVISION")
    status, _body = call(routes, "DELETE", f"{BASE}/{row['job_num']}?revision=2", body={})
    assert status == 200


def test_deleting_a_row_that_is_already_gone_is_a_404_and_not_a_silent_success() -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "DELETE", f"{BASE}/55", body={})
    assert (status, body["code"]) == (404, "JOB_SERVICE_NOT_FOUND")


# -- the tick (the deployment's stand-in for the Job Service Server) ---------


def test_run_due_reports_what_it_checked_and_records_the_refusal_it_could_not_avoid() -> None:
    # "The Job Service Server component must be installed to use the Job Services feature." (Ch.14)
    # CUBI has no such component, so the honest answer is a recorded refusal in the same column a
    # real run would write -- not a silently empty tick and not a Last Run that never happened. The
    # project is assigned first so the missing component is what stops this run, not an empty list.
    routes, store, _session, tick, audit = build_routes()
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert status == 200
    assert (body["checked"], body["ran"], body["refused"]) == (1, 0, 1)
    assert body["results"][0]["state"] == "refused"
    assert body["results"][0]["detail"] == "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.last_run_status == "refused"
    assert stored.last_run_detail == "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
    assert stored.last_run_at is not None
    assert stored.next_run_at > FIXED_NOW, "a refused attempt still takes its next slot"
    assert audit.last("job_services.run_due")["detail"]["refused"] == 1


def test_a_disabled_service_is_never_due_no_matter_how_far_the_clock_moves() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"status": "disabled"}, "revision": 1},
    )
    _status, before = call(routes, "GET", f"{BASE}/{row['job_num']}")
    assert before["next_run_at"] is None
    # Moving the clock past the original slot must not resurrect it.
    status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert body["checked"] == 0
    _status, after = call(routes, "GET", f"{BASE}/{row['job_num']}")
    assert after["last_run_at"] is None


def test_a_future_service_is_not_checked_by_the_tick() -> None:
    routes, *_ = build_routes()
    added(routes)
    status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert status == 200
    assert body["checked"] == 0


def test_an_injected_dispatcher_runs_for_real_and_its_outcome_reaches_the_row() -> None:
    # The dispatcher is the deployment's executor. Bound to one, the same tick writes an OK row, so
    # the refusal above is the missing component rather than a missing code path.
    seen: list[tuple[int, tuple[str, ...]]] = []

    def dispatcher(job, projects, run_as):
        seen.append((job.job_num, tuple(projects)))
        return JobServiceRunResult("ok", "scheduled 3 projects")

    routes, store, _session, tick, _audit = build_routes(dispatcher=dispatcher)
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    _status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert body["ran"] == 1, body
    assert seen == [(row["job_num"], ("p-a",))]
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.last_run_status == "OK"
    assert stored.last_run_detail == "scheduled 3 projects"


def test_a_dispatcher_that_returns_the_wrong_shape_cannot_store_a_run_that_never_happened() -> None:
    # The executor's contract is one object; a dict is a bug in the deployment, not a run. The tick
    # answers a 500 -- the client did nothing wrong -- and leaves Last Run empty rather than recording
    # an outcome it cannot read.
    routes, store, _session, tick, _audit = build_routes(dispatcher=lambda job, projects, run_as: {"state": "ok"})
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert status == 500, body
    assert body["code"] == "JOB_SERVICE_DISPATCHER_SHAPE"
    assert body["retryable"] is True, "a broken executor is worth another tick"
    stored = store.list(SCOPE.tenant_id)[0]
    assert stored.job_num == row["job_num"]
    assert stored.last_run_at is None
    assert stored.last_run_status is None, "no attempt is recorded for a run that cannot be read"


def test_the_served_tick_hands_the_executor_the_caller_it_authenticated() -> None:
    # The route is the only place this deployment knows who asked. If the principal stopped at the
    # route, every leg would answer JOB_SERVICE_LEG_SESSION_REQUIRED and the dictionary would fill
    # with refusals for work a real operator did ask for.
    seen: list[Any] = []

    class PrincipalAware:
        requires_principal = True

        def __call__(self, job, projects, run_as):
            seen.append(run_as)
            return JobServiceRunResult("ok", "ran")

    routes, _store, _session, tick, _audit = build_routes(dispatcher=PrincipalAware())
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "project", "node_id": "p-a"}], "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert status == 200, body
    assert body["ran"] == 1, body
    assert [item.session_id for item in seen] == ["s-1"]
    assert [item.actor_user_id for item in seen] == ["ops-1"]


def test_the_tick_expands_an_eps_target_only_when_the_deployment_can_name_its_children() -> None:
    asked: list[str] = []

    def dispatcher(job, projects, run_as):
        asked.extend(projects)
        return JobServiceRunResult("ok", "ran")

    routes, _store, _session, tick, _audit = build_routes(
        dispatcher=dispatcher, eps_children=lambda tenant, node: ["p-child", "p-child-2"]
    )
    row = added(routes)
    call(
        routes, "POST", f"{BASE}/{row['job_num']}/assign",
        body={"add": [{"kind": "eps", "node_id": "eps-1"}, {"kind": "project", "node_id": "p-child"}],
              "remove": [], "revision": 1},
    )
    tick.advance(days=8)
    _status, body = call(routes, "POST", f"{BASE}/run-due", body={})
    assert asked == ["p-child", "p-child-2"], "the duplicate the expansion yields runs once"


# -- the privilege box ------------------------------------------------------


def test_every_write_is_asked_of_the_one_box_ch_12_names_for_this_window() -> None:
    routes, *_ = build_routes()
    row = added(routes)  # allowed by the default profile gate
    gate: AdministrationApi = routes._administration_api  # noqa: SLF001 - the fake is the fixture
    for verb, path, body in (
        ("POST", BASE, SCHEDULE_JOB),
        ("PATCH", f"{BASE}/{row['job_num']}", {"changes": {"job_name": "x"}, "revision": 1}),
        ("POST", f"{BASE}/{row['job_num']}/assign", {"add": [], "remove": [], "revision": 1}),
        ("DELETE", f"{BASE}/{row['job_num']}", {}),
        ("POST", f"{BASE}/run-due", {}),
    ):
        call(routes, verb, path, body=body)
    assert set(gate.route_keys) == {PRIVILEGE}, gate.route_keys


def test_a_profile_without_the_box_is_answered_privilege_denied_with_the_box_named() -> None:
    routes, store, _session, _tick, audit = build_routes(
        administration=AdministrationApi(decision=profile_denied())
    )
    status, body = call(routes, "POST", BASE, body=SCHEDULE_JOB)
    assert status == 403
    assert body["code"] == PRIVILEGE_DENIED
    assert PRIVILEGE in json.dumps(body)
    assert store.list(SCOPE.tenant_id) == [], "the refusal happens before the register is written"
    denied = audit.last("privilege.denied")
    assert denied["entity_kind"] == "security"
    assert denied["entity_id"] == PRIVILEGE


def test_reads_do_not_ask_the_mutation_gate_at_all() -> None:
    routes, *_ = build_routes(administration=AdministrationApi(decision=profile_denied()))
    added_status, _ = call(routes, "GET", BASE)
    gate: AdministrationApi = routes._administration_api  # noqa: SLF001
    assert added_status == 200
    assert gate.route_keys == []


def test_the_gate_table_maps_the_namespace_onto_the_privilege_for_each_write_verb() -> None:
    for verb in ("POST", "PUT", "PATCH", "DELETE"):
        route = route_privilege(verb, f"{BASE}/4/assign", project_id="P1")
        assert route is not None, verb
        assert route.key == PRIVILEGE, verb
    assert route_privilege("GET", BASE, project_id="P1") is None


def test_the_privilege_carries_the_help_page_that_prints_the_box() -> None:
    from construction_pm.privilege_gates import _V26_PAGES

    assert _V26_PAGES[PRIVILEGE] == 485


# -- the refusal envelope ---------------------------------------------------


def test_a_refusal_carries_a_code_a_message_key_and_no_prose() -> None:
    routes, *_ = build_routes()
    status, body = call(routes, "PATCH", f"{BASE}/nope", body={"changes": {"job_name": "x"}, "revision": 1})
    assert status == 400
    assert body == {
        "code": "INVALID_JOB_SERVICE_NUM",
        "retryable": False,
        "message_key": "error.job_services.job_service_num",
        "available_actions": [],
        "contract_version": P6_JOB_SERVICE_CONTRACT,
        "details": {"reason": "nope"},
    }
    # The same bad number on a read answers identically: one refusal, one shape, whichever verb
    # carried it, so the client needs no per-verb table.
    read_status, read_body = call(routes, "GET", f"{BASE}/nope")
    assert (read_status, read_body) == (status, body)


def test_a_405_is_answered_by_the_family_rather_than_falling_through_to_the_lifecycle_router() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, body = call(routes, "POST", f"{BASE}/{row['job_num']}", body={})
    assert (status, body["code"]) == (405, "METHOD_NOT_ALLOWED")
    status, body = call(routes, "DELETE", f"{BASE}/{row['job_num']}/assign", body={})
    assert (status, body["code"]) == (405, "METHOD_NOT_ALLOWED")


@pytest.mark.parametrize("code", sorted(_NOT_FOUND))
def test_every_documented_missing_row_code_answers_404(code: str) -> None:
    assert _status_for(code) == 404


@pytest.mark.parametrize("code", sorted(_CONFLICT))
def test_every_documented_state_conflict_answers_409(code: str) -> None:
    assert _status_for(code) == 409


@pytest.mark.parametrize("code", sorted(_BAD_REQUEST))
def test_every_documented_malformed_request_code_answers_400(code: str) -> None:
    assert _status_for(code) == 400


@pytest.mark.parametrize("code", sorted(_SERVER))
def test_every_documented_executor_fault_answers_500(code: str) -> None:
    assert _status_for(code) == 500


def test_the_status_sets_do_not_overlap_so_one_code_cannot_answer_two_ways() -> None:
    assert not (_BAD_REQUEST & _CONFLICT)
    assert not (_BAD_REQUEST & _NOT_FOUND)
    assert not (_BAD_REQUEST & _SERVER)
    assert not (_CONFLICT & _NOT_FOUND)
    assert not (_CONFLICT & _SERVER)
    assert not (_NOT_FOUND & _SERVER)


def test_a_run_refusal_is_never_an_http_status_because_the_write_was_allowed() -> None:
    # JOB_SERVICE_RUN_REFUSALS are recorded in Last Run Status by the tick, not returned by the
    # request that created the row. If one ever entered a status set, saving the row would start
    # failing on a rule Ch.11 puts after the Assign step.
    for code in JOB_SERVICE_RUN_REFUSALS:
        assert code not in _CONFLICT, code
        assert code not in _NOT_FOUND, code
        assert code not in _BAD_REQUEST, code
    assert "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED" in JOB_SERVICE_RUN_REFUSALS


def test_every_refusal_the_register_can_raise_gets_its_own_message_key() -> None:
    codes = [
        "JOB_SERVICE_NOT_FOUND",
        "JOB_SERVICE_STALE_REVISION",
        "JOB_SERVICE_TYPE_LOCKED",
        "JOB_SERVICE_BATCH_REPORT_REQUIRED",
        "INVALID_JOB_SERVICE_TYPE",
        "INVALID_JOB_SERVICE_WEEKDAY",
    ]
    keys = [_message_key(code) for code in codes]
    assert len(set(keys)) == len(keys), keys
    assert all(key.startswith("error.job_services.") for key in keys), keys
    assert _message_key("anything_else") == "error.request.invalid"


def test_an_audit_failure_never_loses_the_write_it_was_recording() -> None:
    routes, store, *_ = build_routes(audit=ExplodingAudit())
    status, body = call(routes, "POST", BASE, body=SCHEDULE_JOB)
    assert status == 201, body
    assert len(store.list(SCOPE.tenant_id)) == 1


def test_the_namespace_constant_matches_the_path_the_family_answers_on() -> None:
    assert routes_module.JOB_SERVICES_NAMESPACE == "job-services"
    assert _parse_scope(f"{BASE}/1/history") == ("P1", ["1", "history"])
    assert SESSION_COOKIE == "cp_session"


def test_a_refusal_after_the_box_allowed_it_is_a_security_trail() -> None:
    # The register refused a write the profile permitted: that gap is exactly what an auditor asks
    # about, so it is recorded rather than returned and forgotten.
    routes, _store, _session, _tick, audit = build_routes()
    row = added(routes)
    status, body = call(
        routes, "PATCH", f"{BASE}/{row['job_num']}",
        body={"changes": {"default_project_id": "p-zzz"}, "revision": 1},
    )
    assert status == 409, body
    refused = audit.last("job_services.refused")
    assert refused["entity_id"] == "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED"
    assert refused["detail"]["action"] == "edit"


def test_a_bad_request_below_the_conflict_line_is_not_recorded_as_a_security_event() -> None:
    routes, *_ = build_routes()
    row = added(routes)
    status, _body = call(routes, "PATCH", f"{BASE}/{row['job_num']}", body={"changes": {}, "revision": 1})
    assert status == 400
    assert "job_services.refused" not in [
        r["action"] for r in routes._audit_recorder.rows  # noqa: SLF001 - the recorder is the fixture
    ]
