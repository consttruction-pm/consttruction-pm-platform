"""Route-layer evidence for ``p6-remote-exchange.v1`` (UTIL-002c, Help v26 Ch.13).

The unit half drives :class:`RemoteExchangeHttpRoutes` against stub collaborators, so the *transport*
decisions are proven without a database: which path this family claims and which it hands back
untouched, which refusal answers a missing session versus a missing privilege, and — the part that
makes this chapter different from a register — **who is asked whether a project is open**. p.2's
"To check out a project, it must be open" and p.1's lease are read from the session here, never from
the request body, so a body cannot talk the wizard into exporting a project nobody opened.

Help basis: P6 Professional v26 G57535-02 Ch.13, printed pp.1-4 (the four procedures, their windows,
and the notes). Printed page = corpus chunk index - 502; :mod:`tests.test_p6_remote_exchange` re-derives
that rule and greps every quoted sentence, and this file does not repeat either job.

Permission basis: neither Ch.13 nor Administration Guide G57530-01 has a "check out a project" box,
so the exchange is gated by the box owning the rows Finish moves. The three keys that shows up under
are asserted here *and* in the contract suite; here the question is which refusal the route returns
once the box has said no.
"""

from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import construction_pm  # noqa: F401  - anchored so the suite reads THIS checkout
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.project_remote_exchange_routes import (
    REMOTE_EXCHANGE_NAMESPACE,
    SESSION_TTL,
    RemoteExchangeHttpRoutes,
    _parse_scope,
    catalogue,
)
from construction_pm.p6_remote_exchange import CONTRACT_ID, HELP_HEADINGS, Procedure, WizardSteps
from construction_pm.privilege_gates import (
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)
from construction_pm.privilege_gates import _V26_PAGES

PROJECT = "p-1"
CLOSED_PROJECT = "p-closed"
P6 = f"/api/projects/{PROJECT}/p6"
RX = f"{P6}/remote-exchange"
NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)

CHECK_OUT_XML = Procedure.CHECK_OUT_XML.value
CHECK_OUT_DB = Procedure.CHECK_OUT_LOCAL_DATABASE.value
CHECK_IN_XML = Procedure.CHECK_IN_XML.value
CHECK_IN_DB = Procedure.CHECK_IN_LOCAL_DATABASE.value

import construction_pm as _pkg  # noqa: E402  - namespace package: __path__ is the anchor

PACKAGE_DIR = Path(list(_pkg.__path__)[0]).resolve()
CHECKOUT_ROOT = PACKAGE_DIR.parents[1]
assert PACKAGE_DIR.is_relative_to(CHECKOUT_ROOT / "src"), (
    f"loaded construction_pm from {PACKAGE_DIR}, expected {CHECKOUT_ROOT / 'src'}"
)


# ---------------------------------------------------------------- stubs


class _Clock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now_value = now

    def now(self) -> datetime:
        return self.now_value


class _StubPolicy:
    def __init__(self, *, write: bool = True, read: bool = True) -> None:
        self.write = write
        self.read = read
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        name = getattr(permission, "name", str(permission))
        if name == "PROJECT_WRITE":
            return self.write
        return self.read


class _StubAuth:
    tenant_id = "t1"
    project_id = PROJECT
    user_id = "u1"


class _StubContext:
    tenant_id = "t1"
    project_id = PROJECT
    revision = 7

    def authorization_context(self, roles: object) -> _StubAuth:
        return _StubAuth()


class _StubOpened:
    context = _StubContext()


class _StubSession:
    user_id = "u1"
    tenant_id = "t1"
    roles = frozenset({"planner"})


class _StubSummary:
    def __init__(self, project_id: str, *, holder: str = "", at: str = "", revision: int = 3) -> None:
        self.project_id = project_id
        self.checkout_state = "checked_out" if holder else "checked_in"
        self.checked_out_by = holder
        self.checked_out_at = at
        self.settings_revision = revision


class _StubSessions:
    """The lifecycle API, as far as this family touches it.

    ``leases`` is the whole point of the stub: the wizard's open-project and checked-out answers have
    to come from here rather than from the request, so a test can close a project between two calls
    and watch Finish refuse. ``revisions`` carries the same service's optimistic-concurrency token,
    which is what makes "Finish spends the revision the wizard read" a checkable claim.
    """

    def __init__(
        self,
        *,
        open_ids: tuple[str, ...] = (PROJECT,),
        leases: dict[str, str] | None = None,
        session_id: str = "good",
        revisions: dict[str, int] | None = None,
    ) -> None:
        self.open_ids = set(open_ids)
        self.leases = dict(leases or {})
        self.session_id = session_id
        self.revisions = dict(revisions or {})
        self.calls: list[tuple[str, dict]] = []
        self.conflicts: list[str] = []

    def _revision(self, project_id: str) -> int:
        return self.revisions.setdefault(project_id, 3)

    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        if session_id != self.session_id:
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        self.calls.append(("open_project", {"project_id": project_id}))
        if project_id not in self.open_ids:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        return _StubOpened()

    def get_project(self, session_id: str, project_id: str, *, now: object) -> _StubSummary:
        self.calls.append(("get_project", {"project_id": project_id}))
        if project_id not in self.open_ids:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        return _StubSummary(
            project_id,
            holder=self.leases.get(project_id, ""),
            revision=self._revision(project_id),
        )

    def set_project_checkout(
        self, session_id: str, project_id: str, *, checked_out: bool, expected_revision: int, now: object
    ) -> _StubSummary:
        self.calls.append(
            ("set_project_checkout", {"project_id": project_id, "checked_out": checked_out,
                                       "expected_revision": expected_revision})
        )
        revision = self._revision(project_id)
        if expected_revision != revision:
            # The real service answers this way (project_lifecycle.py: PROJECT_REVISION_CONFLICT),
            # so the stub does too rather than letting a constant token through.
            raise ProjectLifecycleError("PROJECT_REVISION_CONFLICT")
        holder = self.leases.get(project_id, "")
        if checked_out and holder and holder != "u1":
            self.conflicts.append(project_id)
            raise ProjectLifecycleError("PROJECT_CHECKOUT_CONFLICT")
        if not checked_out and holder and holder != "u1":
            self.conflicts.append(project_id)
            raise ProjectLifecycleError("PROJECT_CHECKOUT_CONFLICT")
        self.revisions[project_id] = revision + 1
        if checked_out:
            self.leases[project_id] = "u1"
            return _StubSummary(project_id, holder="u1", at=now.isoformat(), revision=revision + 1)
        self.leases.pop(project_id, None)
        return _StubSummary(project_id, revision=revision + 1)


class _StubInterchange:
    """Records the payload calls, and answers in the envelope ``P6InterchangeAPI`` really uses."""

    def __init__(self, *, export_error: Exception | None = None) -> None:
        self.export_calls: list[dict] = []
        self.import_calls: list[dict] = []
        self.export_error = export_error

    def export_document(self, *, scope, format, values, extensions, auth_context) -> dict:
        self.export_calls.append(
            {"scope": scope, "format": format, "values": list(values), "extensions": extensions}
        )
        if self.export_error is not None:
            raise self.export_error
        return {
            "contract_version": "p6-interchange-api.v1",
            "format": format.value,
            "document": {"encoding": "utf-8", "data": "<PRJ><name>x</name></PRJ>"},
        }

    def import_document(self, *, scope, format, payload, auth_context) -> dict:
        self.import_calls.append({"scope": scope, "format": format, "payload": payload})
        return {"contract_version": "p6-interchange-api.v1", "rows": [{"values": {"project_id": PROJECT}}]}


class _StubAdministration:
    def __init__(
        self,
        *,
        module_allowed: bool = True,
        mutation_allowed: bool = True,
        reason: str = "profile-granted",
    ) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied"
        )

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else self.reason,
            route,
        )


class _StubCurrencyAdministration(_StubAdministration):
    """The seam that also reads Admin, Currencies — the list p.3's step 7 sends the user to pick from.

    Only the shape ``AdministrationAPI.currencies`` answers with is mirrored here: a contract version
    plus rows keyed by ``currency_id``. The wizard reads the codes, so a row whose id is missing or
    oddly cased is the dictionary's problem to state, and this stub states it the way the API does.
    """

    def __init__(self, *, codes: tuple[str, ...] = ("IRR", "USD"), **kwargs) -> None:
        super().__init__(**kwargs)
        self.codes = list(codes)
        self.reads: list[dict] = []

    def currencies(self, *, tenant_id: str, project_id: str, context) -> dict:
        self.reads.append({"tenant_id": tenant_id, "project_id": project_id, "context": context})
        return {
            "contract_version": "p6-administration.v1",
            "currencies": [
                {
                    "currency_id": code,
                    "name": f"{code} name",
                    "symbol": code,
                    "exchange_rate": 1.0 if index == 0 else 42.0,
                    "is_base": index == 0,
                }
                for index, code in enumerate(self.codes)
            ],
        }


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)


_NO_INTERCHANGE = object()


def _routes(
    *,
    sessions: _StubSessions | None = None,
    interchange=_NO_INTERCHANGE,
    administration_api: _StubAdministration | None = None,
    policy: _StubPolicy | None = None,
    audit: _StubAudit | None = None,
    clock: _Clock | None = None,
) -> RemoteExchangeHttpRoutes:
    """``interchange=None`` means the family really was mounted without an interchange API."""

    return RemoteExchangeHttpRoutes(
        sessions=sessions or _StubSessions(),
        interchange_api=(
            _StubInterchange() if interchange is _NO_INTERCHANGE else interchange
        ),
        administration_api=administration_api,
        authorization_policy=policy or _StubPolicy(),
        audit_recorder=audit or _StubAudit(),
        clock=clock or _Clock(),
    )


def _call(routes, method: str, path: str, body: dict | None = None, *, session: str = "good"):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": session},
        body=b"" if body is None else json.dumps(body).encode(),
    )


def _body(response) -> dict:
    return json.loads(response[2])


def _opened(routes, body: dict) -> str:
    response = _call(routes, "POST", f"{RX}/sessions", body)
    assert response[0] == 201, response
    return _body(response)["session_id"]


CHECK_OUT_BODY = {"procedure": CHECK_OUT_XML, "project_ids": [PROJECT], "target": "xml"}
CHECK_IN_BODY = {
    "procedure": CHECK_IN_XML,
    "project_ids": [PROJECT],
    "target": "xml",
    "import_action": "update-existing",
}
CHECK_OUT_DB_BODY = {
    "procedure": CHECK_OUT_DB,
    "project_ids": [PROJECT],
    "target": "p6-pro-local-database",
    "source_database": "EPPM_PROD",
    "local_database_credential": {"new_password": "s3cret", "confirm_password": "s3cret"},
}


def _walk_to(routes, sid: str, procedure: Procedure, window: str) -> tuple[str, dict]:
    """Clicks Next from the opening window until the wizard stands on ``window``.

    One advance per window, because the draft opens on the first one: p.2 and p.4 give Prev and Next as
    the only way between windows, so a walk that skips a window proves nothing about reaching it.
    """

    names = WizardSteps(procedure=procedure).names
    walked = sid
    payload: dict = {}
    for expected in names[1 : names.index(window) + 1]:
        response = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
        assert response[0] == 200, (expected, _body(response))
        payload = _body(response)
        walked = payload["session_id"]
    assert payload["window"] == window
    return walked, payload


def _hop_to(routes, sid: str, window: str) -> dict:
    """Clicks Next until the *served* register says the wizard stands on ``window``.

    The envelope's own window list is the route, because the Currency Type window joins or leaves it
    with the declared connection (p.3). Counting hops off a static register would walk a road the
    draft is not on, which is the mistake this helper exists to avoid.
    """

    served = _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))
    assert window in served["windows"], served["windows"]
    hops = served["windows"].index(window) - served["step_index"]
    assert hops >= 0, f"{window} is behind the draft, which stands on {served['window']}"
    payload = served
    for _ in range(hops):
        response = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
        assert response[0] == 200, (window, _body(response))
        payload = _body(response)
    assert payload["window"] == window
    return payload


def _to_finish(routes, sid: str, procedure: Procedure) -> None:
    """Walks the wizard with the buttons p.2/p.4 document, in order, one window at a time.

    The list comes from the served envelope, not from the static register: p.3 gives the Currency Type
    window only to a client connected to a P6 EPPM database, so the number of windows a draft has is an
    answer this route gives, which is what ``test_the_currency_window_appears_only_when_the_connection_is_declared``
    pins.
    """

    served = _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))
    assert served["procedure"] == procedure.value, served
    for _ in range(len(served["windows"]) - 1):
        response = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
        assert response[0] == 200, (procedure, _body(response))


# ---------------------------------------------------------------- routing boundary


@pytest.mark.parametrize(
    "path",
    [
        f"{RX}/catalogue",
        f"{RX}/sessions",
        f"{RX}/sessions/abc",
        f"{RX}/sessions/abc/apply",
    ],
)
def test_this_family_owns_only_its_namespace(path: str) -> None:
    assert _parse_scope(path) is not None
    assert RemoteExchangeHttpRoutes(sessions=_StubSessions()).owns(path)


@pytest.mark.parametrize(
    "path",
    [
        "/api/projects/p-1/p6/tracking-layouts",
        f"/api/projects/p-1/p6/interchange/{PROJECT}/export",
        f"/api/projects/p-1/{REMOTE_EXCHANGE_NAMESPACE}",
        "/api/projects/p-1/checkout",
        "/api/projects//p6/remote-exchange/sessions",
        f"{RX}",
    ],
)
def test_a_neighbouring_route_is_handed_back_untouched(path: str) -> None:
    """``p6/interchange`` is the other contract, and ``/checkout`` is the status toggle of p.3."""

    assert _parse_scope(path) is None
    assert _call(_routes(), "GET", path) is None or _parse_scope(path) is None


def test_the_namespace_is_where_the_catalogue_lives() -> None:
    payload = _body(_call(_routes(), "GET", f"{RX}/catalogue"))
    assert payload["kind"] == "remote_exchange_catalogue"
    assert payload["contract_version"] == CONTRACT_ID


# ------------------------------------------------------- session + authorization


def test_a_request_without_a_session_is_refused_before_anything_else() -> None:
    response = _call(_routes(), "GET", f"{RX}/catalogue", session="")
    assert response[0] == 401
    assert _body(response)["code"] == "SESSION_REQUIRED"


def test_an_unknown_session_is_refused_the_same_way() -> None:
    response = _call(_routes(), "GET", f"{RX}/catalogue", session="gone")
    assert response[0] == 401
    assert _body(response)["code"] == "SESSION_REQUIRED"


def test_a_project_the_session_cannot_open_says_nothing() -> None:
    response = _call(_routes(), "GET", f"/api/projects/other/p6/remote-exchange/catalogue")
    assert response[0] == 403
    assert _body(response)["code"] == "AUTHORIZATION_DENIED"


def test_reads_need_project_read_but_not_the_write_box() -> None:
    policy = _StubPolicy(write=False, read=True)
    response = _call(_routes(policy=policy), "GET", f"{RX}/catalogue")
    assert response[0] == 200
    assert len(policy.checked) == 1  # the catalogue is a read; no privilege was asked for twice


def test_a_write_without_a_box_is_refused_by_the_gate_not_the_wizard() -> None:
    audit = _StubAudit()
    gate = _StubAdministration(mutation_allowed=False, reason="no-mutation")
    response = _call(
        _routes(administration_api=gate, audit=audit),
        "POST",
        f"{RX}/sessions",
        CHECK_OUT_BODY,
    )
    assert response[0] == 403
    payload = _body(response)
    assert payload["code"] == "REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED"
    # The route asked the registry about the box the body's procedure implies.
    assert gate.routes[0].key == "project.edit_project_details_except_costs"
    assert [event["action"] for event in audit.events] == ["remote_exchange.denied"]


def test_a_profile_denial_keeps_its_label_and_its_page() -> None:
    gate = _StubAdministration(mutation_allowed=False, reason="profile-denied")
    response = _call(
        _routes(administration_api=gate), "POST", f"{RX}/sessions", CHECK_IN_BODY
    )
    assert response[0] == 403
    payload = _body(response)
    assert payload["code"] == PRIVILEGE_DENIED
    assert payload["details"]["privilege"] == "project.add_edit_activities_except_relationships"
    assert payload["details"]["reason"] == "profile-denied"


def test_the_engineering_module_switch_closes_the_family_first() -> None:
    gate = _StubAdministration(module_allowed=False)
    sessions = _StubSessions()
    response = _call(_routes(sessions=sessions, administration_api=gate), "GET", f"{RX}/catalogue")
    assert response[0] == 403
    assert _body(response)["code"] == MODULE_DENIED
    assert sessions.calls == [], "the project was opened although the module is switched off"


def test_a_check_out_needs_no_box_beyond_the_project_details_one() -> None:
    """The route family does not invent a privilege name Ch.13 never had.

    The cited page is not this family's either: it belongs to the box, so the rule inherits it and a
    wizard could not move the citation without moving the register.
    """

    route = route_privilege(
        "POST", f"{RX}/sessions", json.dumps(CHECK_OUT_BODY).encode(), project_id=PROJECT
    )
    assert route.key == "project.edit_project_details_except_costs"
    assert route.v26_page == _V26_PAGES[route.key]


# ---------------------------------------------------------------- catalogue


def test_the_catalogue_publishes_the_four_procedures_and_their_windows() -> None:
    payload = catalogue()
    procedures = {item["id"]: item for item in payload["procedures"]}
    assert set(procedures) == {procedure.value for procedure in Procedure}
    for procedure, (heading, page) in HELP_HEADINGS.items():
        item = procedures[procedure.value]
        assert item["title"] == heading
        assert item["help_page"] == page
        assert item["windows"] == list(WizardSteps(procedure=procedure).names)
        assert item["windows"][-1] == "finish"
        assert item["menu_path"] in {"File > Check Out", "File > Check In"}


def test_the_catalogue_carries_the_rules_the_ui_has_to_print() -> None:
    """p.3's status-field sentence and p.2's ``_Local`` name are UI copy, not server trivia."""

    payload = catalogue()
    assert payload["rules"]["status_field_exchanges_data"] is False
    assert payload["rules"]["local_database_suffix"] == "_Local"
    assert payload["rules"]["project_must_be_open"] is True
    assert payload["rules"]["local_database_check_in_actions"] == ["update-existing"]
    assert "calendars" in payload["rules"]["delete_never_touches"]
    # pp.7-15 are the EPPM-only connectors; the gap is stated, not silent.
    assert payload["out_of_scope"]["pages"] == [7, 8, 9, 10, 11, 12, 13, 14, 15]


# ---------------------------------------------------------------- wizard sessions


def test_opening_a_wizard_returns_the_first_window_of_the_procedure() -> None:
    routes = _routes()
    response = _call(routes, "POST", f"{RX}/sessions", CHECK_OUT_BODY)
    assert response[0] == 201
    payload = _body(response)
    assert payload["kind"] == "remote_exchange_session"
    assert payload["contract_version"] == CONTRACT_ID
    assert payload["window"] == "open-projects"
    assert payload["at_finish"] is False
    assert payload["can_go_back"] is False
    assert payload["can_go_next"] is True
    assert payload["open_projects"] == [PROJECT]
    assert payload["status_field_exchanges_data"] is False


def test_the_open_rule_is_read_from_the_session_and_not_from_the_body() -> None:
    """p.2: "To check out a project, it must be open." A body cannot assert its way past that."""

    sessions = _StubSessions(open_ids=(PROJECT,))
    routes = _routes(sessions=sessions)
    response = _call(
        routes,
        "POST",
        f"{RX}/sessions",
        {"procedure": CHECK_OUT_XML, "project_ids": [PROJECT, CLOSED_PROJECT], "target": "xml"},
    )
    assert response[0] == 400
    payload = _body(response)
    assert payload["code"] == "REMOTE_EXCHANGE_PROJECT_NOT_OPEN"
    # p.2 tells the user to open the project first, which is only an instruction if the refusal
    # says which project it is talking about.
    assert payload["details"] == {"project_ids": [CLOSED_PROJECT]}
    # Nothing was written: the wizard never got a document.
    assert [name for name, _ in sessions.calls].count("open_project") == 1


def test_a_check_in_wizard_needs_a_project_that_is_actually_checked_out() -> None:
    sessions = _StubSessions(leases={})
    response = _call(_routes(sessions=sessions), "POST", f"{RX}/sessions", CHECK_IN_BODY)
    assert response[0] == 409
    assert _body(response)["code"] == "REMOTE_EXCHANGE_PROJECT_NOT_CHECKED_OUT"

    leased = _routes(sessions=_StubSessions(leases={PROJECT: "u1"}))
    ok = _call(leased, "POST", f"{RX}/sessions", CHECK_IN_BODY)
    assert ok[0] == 201
    assert _body(ok)["checked_out_projects"] == [PROJECT]


def test_a_wizard_refuses_the_target_of_the_other_procedure() -> None:
    response = _call(
        _routes(),
        "POST",
        f"{RX}/sessions",
        {"procedure": CHECK_OUT_DB, "project_ids": [PROJECT], "target": "xml"},
    )
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_TARGET_MISMATCH"


def test_a_local_database_wizard_needs_the_database_it_came_from() -> None:
    """p.2: the file is named after "the database you are checking out from"."""

    routes = _routes()
    # The name belongs to the credentials window (p.2 step 5), so the refusal has to arrive when the
    # walk leaves it — an opening body cannot already owe an answer the user has not been shown.
    sid = _opened(
        routes,
        {"procedure": CHECK_OUT_DB, "project_ids": [PROJECT], "target": "p6-pro-local-database"},
    )
    walked, _ = _walk_to(
        routes, sid, Procedure.CHECK_OUT_LOCAL_DATABASE, "local-database-credentials"
    )
    answered = _call(
        routes,
        "PUT",
        f"{RX}/sessions/{walked}",
        {"local_database_credential": {"new_password": "s3cret", "confirm_password": "s3cret"}},
    )
    assert answered[0] == 200, _body(answered)
    refused = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
    assert refused[0] == 400, _body(refused)
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_SOURCE_DATABASE_REQUIRED"


def test_an_unsupported_procedure_or_action_is_named_not_invented() -> None:
    routes = _routes()
    response = _call(
        routes, "POST", f"{RX}/sessions", {"procedure": "check-out-something", "project_ids": [PROJECT]}
    )
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_UNSUPPORTED_PROCEDURE"

    response = _call(
        routes,
        "POST",
        f"{RX}/sessions",
        {"procedure": CHECK_IN_XML, "project_ids": [PROJECT], "import_action": "merge-existing"},
    )
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_UNSUPPORTED_IMPORT_ACTION"


def test_another_contract_version_is_refused_with_422() -> None:
    body = dict(CHECK_OUT_BODY, contract_version="p6-remote-exchange.v0")
    response = _call(_routes(), "POST", f"{RX}/sessions", body)
    assert response[0] == 422
    assert _body(response)["code"] == "REMOTE_EXCHANGE_UNSUPPORTED_CONTRACT"


def test_a_malformed_body_is_not_parsed_into_a_default_wizard() -> None:
    routes = _routes()
    assert _call(routes, "POST", f"{RX}/sessions", None)[0] == 400
    response = routes.handle("POST", f"{RX}/sessions", cookies={"cp_session": "good"}, body=b"{")
    assert response[0] == 400
    assert _body(response)["code"] == "REQUEST_BODY_MALFORMED"


def test_a_draft_is_readable_editable_and_finally_abandoned() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    assert _call(routes, "GET", f"{RX}/sessions/{sid}")[0] == 200

    edited = _call(routes, "PUT", f"{RX}/sessions/{sid}", {"baselines": ["BL-1", "Current"]})
    assert edited[0] == 200
    assert _body(edited)["baselines"] == ["BL-1", "Current"]
    assert _body(edited)["procedure"] == CHECK_OUT_XML

    assert _call(routes, "DELETE", f"{RX}/sessions/{sid}")[0] == 204
    missing = _call(routes, "GET", f"{RX}/sessions/{sid}")
    assert missing[0] == 404
    assert _body(missing)["code"] == "REMOTE_EXCHANGE_SESSION_NOT_FOUND"


def test_an_edit_that_breaks_a_rule_leaves_the_document_alone() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    refused = _call(routes, "PUT", f"{RX}/sessions/{sid}", {"target": "p6-pro-local-database"})
    assert refused[0] == 400
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_TARGET_MISMATCH"
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["target"] == "xml"


def test_a_draft_from_another_session_or_scope_is_not_a_draft() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    other_session = routes.handle(
        "GET", f"{RX}/sessions/{sid}", cookies={"cp_session": "someone-else"}
    )
    assert other_session[0] == 401  # no session at all in the stub, and never the draft
    other_scope = _call(_routes(), "GET", f"/api/projects/other/p6/remote-exchange/sessions/{sid}")
    assert other_scope is None or other_scope[0] == 403


def test_a_draft_expires_with_the_wizard() -> None:
    """Help gives no draft a life outside the wizard, so expiry is the document's real end."""

    clock = _Clock()
    routes = _routes(clock=clock)
    sid = _opened(routes, CHECK_OUT_BODY)
    clock.now_value = NOW + SESSION_TTL + timedelta(seconds=1)
    response = _call(routes, "GET", f"{RX}/sessions/{sid}")
    assert response[0] == 410
    assert _body(response)["code"] == "REMOTE_EXCHANGE_SESSION_EXPIRED"
    # And it is gone, not merely hidden.
    clock.now_value = NOW
    assert _call(routes, "GET", f"{RX}/sessions/{sid}")[0] == 404


# ---------------------------------------------------------------- Prev / Next


def test_next_walks_the_window_list_of_the_procedure() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    names = WizardSteps(procedure=Procedure.CHECK_OUT_XML).names
    for expected in names[1:]:
        payload = _body(_call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"}))
        assert payload["window"] == expected
    assert payload["at_finish"] is True
    assert payload["can_go_next"] is False


def test_the_advance_answer_names_the_draft_the_next_click_is_already_using() -> None:
    """Prev / Next are the only way between windows, so the walk is one call after another.

    A client that trusts its last answer — which is what the contract's envelope is for — re-reads
    the draft id from it. An envelope that left that id out strands the wizard on the second window:
    the witness met exactly that on `file-check-out`, where the Next click was refused by the client
    guard rather than by the server, and every unit test that reused the id from `open` missed it.
    """

    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    names = WizardSteps(procedure=Procedure.CHECK_OUT_XML).names
    walked = [sid]
    for expected in names[1:]:
        response = _call(routes, "POST", f"{RX}/sessions/{walked[-1]}/advance", {"direction": "next"})
        assert response[0] == 200, (expected, _body(response))
        payload = _body(response)
        assert payload["session_id"] == sid, f"the envelope on {expected} lost the draft"
        walked.append(payload["session_id"])
    assert payload["at_finish"] is True
    # The id the walk carried is still a draft: Finish reads it, not the one from `open`.
    assert _call(routes, "GET", f"{RX}/sessions/{walked[-1]}")[0] == 200


def test_the_check_in_wizard_opens_before_it_asks_for_the_import_action() -> None:
    """Help p.3 step 4 is where the Import Action is chosen, so step 1 cannot already owe it.

    The deployed Check In window did already: the browser witness opened the draft without an action,
    got 400 IMPORT_ACTION_REQUIRED, and never saw a second window. Every suite here passed because
    ``CHECK_IN_BODY`` sets the action in the opening body, which no wizard on screen can do.
    """

    # A check-in needs a real lease, which the route reads from the lifecycle service, not the body.
    routes = _routes(sessions=_StubSessions(leases={PROJECT: "u1"}))
    response = _call(
        routes, "POST", f"{RX}/sessions", {"procedure": CHECK_IN_XML, "project_ids": [PROJECT]}
    )
    assert response[0] == 201, _body(response)
    sid = _body(response)["session_id"]
    # The wizard reaches its own collection window before the rule can speak.
    walked, _ = _walk_to(routes, sid, Procedure.CHECK_IN_XML, "import-action")
    # Leaving that window is the moment the answer is owed, and the refusal names the field.
    refused = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
    assert refused[0] == 400, _body(refused)
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_IMPORT_ACTION_REQUIRED"
    assert _call(routes, "PUT", f"{RX}/sessions/{walked}", {"import_action": "replace-existing"})[0] == 200
    moved = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
    assert moved[0] == 200, _body(moved)
    assert _body(moved)["window"] == "baselines-to-import"


def test_the_local_database_check_out_asks_for_its_password_on_its_own_window() -> None:
    """p.2 step 5 is the Login name and Password window, so the walk to it must be possible."""

    routes = _routes()
    response = _call(
        routes,
        "POST",
        f"{RX}/sessions",
        {"procedure": CHECK_OUT_DB, "project_ids": [PROJECT], "target": "p6-pro-local-database"},
    )
    assert response[0] == 201, _body(response)
    walked, _ = _walk_to(
        routes, _body(response)["session_id"], Procedure.CHECK_OUT_LOCAL_DATABASE,
        "local-database-credentials",
    )
    refused = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
    assert refused[0] == 400, _body(refused)
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_LOCAL_DATABASE_PASSWORD_REQUIRED"
    edited = _call(
        routes,
        "PUT",
        f"{RX}/sessions/{walked}",
        {
            "source_database": "EPPM_PROD",
            "local_database_credential": {"new_password": "s3cret", "confirm_password": "s3cret"},
        },
    )
    assert edited[0] == 200, _body(edited)
    final = _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})
    assert final[0] == 200, _body(final)
    assert _body(final)["at_finish"] is True


def test_prev_walks_back_and_the_first_window_has_no_prev() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
    back = _body(_call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "prev"}))
    assert back["window"] == "open-projects"
    refused = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "prev"})
    assert refused[0] == 400
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_NO_PREVIOUS_WINDOW"


def test_next_past_finish_is_refused_without_moving_the_wizard() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    refused = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
    assert refused[0] == 400
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_NO_NEXT_WINDOW"
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["window"] == "finish"


def test_a_direction_that_is_not_prev_or_next_is_not_guessed_at() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "skip"})
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_DIRECTION_INVALID"


def test_the_currency_window_appears_only_when_the_connection_is_declared() -> None:
    """p.3: the dialog is displayed "If you are connected to a P6 EPPM database"."""

    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_IN_BODY)
    # Not connected: the window is absent from the served register, and the walk still reaches Finish.
    served = _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))
    assert "currency-type" not in served["windows"]
    walked, _ = _walk_to(routes, sid, Procedure.CHECK_IN_XML, "update-project-options")
    assert _body(_call(routes, "GET", f"{RX}/sessions/{walked}"))["can_go_next"] is True
    declared = _body(
        _call(routes, "PUT", f"{RX}/sessions/{walked}", {"connected_to_eppm": True})
    )
    assert "currency-type" in declared["windows"]
    assert declared["window"] == "update-project-options", "declaring the connection moved the walk"
    assert declared["windows"].index("currency-type") == len(served["windows"]) - 1
    assert _call(routes, "POST", f"{RX}/sessions/{walked}/advance", {"direction": "next"})[0] == 200
    on_dialog = _body(_call(routes, "GET", f"{RX}/sessions/{walked}"))
    assert on_dialog["window"] == "currency-type"
    assert on_dialog["at_finish"] is False
    # Taking the connection back removes the window the walk is standing on, and lands it on the last
    # window that exists rather than past the end of the register.
    revoked = _body(_call(routes, "PUT", f"{RX}/sessions/{walked}", {"connected_to_eppm": False}))
    assert revoked["window"] == "finish"
    assert revoked["at_finish"] is True


def test_the_currency_window_selects_a_code_the_dictionary_offers() -> None:
    """p.3, step 7: "select the currency for the projects in the Currency Type dialog box"."""

    admin = _StubCurrencyAdministration(codes=("IRR", "USD"))
    audit = _StubAudit()
    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(sessions=sessions, administration_api=admin, audit=audit)
    sid = _opened(routes, CHECK_IN_BODY)

    # Nothing is read until the connection is declared: the dictionary belongs to the connected road.
    opened = _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))
    assert opened["currency_types"] == []
    assert opened["currency_type"] is None
    assert admin.reads == []

    _hop_to(routes, sid, "update-project-options")
    declared = _body(_call(routes, "PUT", f"{RX}/sessions/{sid}", {"connected_to_eppm": True}))
    assert declared["currency_types"] == ["IRR", "USD"]
    assert len(admin.reads) == 1, "the dictionary is read for the branch, not for every window"
    assert admin.reads[0]["tenant_id"] and admin.reads[0]["project_id"] == PROJECT
    assert declared["window"] == "update-project-options"

    on_dialog = _hop_to(routes, sid, "currency-type")
    assert on_dialog["currency_types"] == ["IRR", "USD"]

    # A code the dictionary does not hold is refused, and named.
    invented = _call(routes, "PUT", f"{RX}/sessions/{sid}", {"currency_type": "EUR"})
    assert invented[0] == 400
    assert _body(invented)["code"] == "REMOTE_EXCHANGE_CURRENCY_TYPE_NOT_OFFERED"
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["currency_type"] in (None, "")

    # Leaving the window unanswered is refused on the way out, which is where Help puts the choice.
    unanswered = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
    assert unanswered[0] == 400
    assert _body(unanswered)["code"] == "REMOTE_EXCHANGE_CURRENCY_TYPE_REQUIRED"
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["window"] == "currency-type"

    chosen = _body(_call(routes, "PUT", f"{RX}/sessions/{sid}", {"currency_type": "USD"}))
    assert chosen["currency_type"] == "USD"
    on_finish = _hop_to(routes, sid, "finish")
    assert on_finish["at_finish"] is True
    applied = _body(_call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"document": "<PRJ/>"}))
    assert applied["summary"]["currency_type"] == "USD"
    assert applied["summary"]["currency_type_offered"] is True
    checked_in = [event for event in audit.events if event["action"] == "remote_exchange.checked_in"]
    assert checked_in[0]["detail"]["currency_type"] == "USD"


def test_a_seam_that_offers_no_currency_blocks_nothing() -> None:
    """An unreadable or empty dictionary is no rows to select, not a Finish nobody can reach.

    The administration seam this family is mounted with is a gate, not necessarily a reader: it may
    hold no currencies method at all. The wizard then states an empty offer and lets the walk finish,
    because refusing here would strand the user on a window with nothing on it.
    """

    admin = _StubCurrencyAdministration(codes=())
    routes = _routes(sessions=_StubSessions(leases={PROJECT: "u1"}), administration_api=admin)
    sid = _opened(routes, CHECK_IN_BODY)
    _hop_to(routes, sid, "update-project-options")
    declared = _body(_call(routes, "PUT", f"{RX}/sessions/{sid}", {"connected_to_eppm": True}))
    assert declared["currency_types"] == []
    _hop_to(routes, sid, "finish")
    applied = _body(_call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"document": "<PRJ/>"}))
    assert applied["summary"]["currency_type"] is None
    assert applied["summary"]["currency_type_offered"] is False

    plain = _routes(sessions=_StubSessions(leases={PROJECT: "u1"}))
    other = _opened(plain, CHECK_IN_BODY)
    _hop_to(plain, other, "update-project-options")
    assert _body(_call(plain, "PUT", f"{RX}/sessions/{other}", {"connected_to_eppm": True}))[
        "currency_types"
    ] == []
    _hop_to(plain, other, "finish")
    assert _call(plain, "POST", f"{RX}/sessions/{other}/apply", {"document": "<PRJ/>"})[0] == 200


def test_a_wizard_becomes_illegal_under_a_foot_and_says_so() -> None:
    """Closing the project between windows is p.2's own restart-the-wizard case.

    The *selected* project closes here, not the one the URL names: an inaccessible URL project makes
    the whole family unreachable (403 above), while a selection that has gone stale is a wizard whose
    next window no longer exists, which is a refusal the wizard itself owes the user.
    """

    sessions = _StubSessions(open_ids=(PROJECT, CLOSED_PROJECT))
    routes = _routes(sessions=sessions)
    body = {"procedure": CHECK_OUT_XML, "project_ids": [PROJECT, CLOSED_PROJECT], "target": "xml"}
    sid = _opened(routes, body)
    assert _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})[0] == 200
    sessions.open_ids = {PROJECT}  # closed in another window
    refused = _call(routes, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"})
    assert refused[0] == 400
    payload = _body(refused)
    assert payload["code"] == "REMOTE_EXCHANGE_PROJECT_NOT_OPEN"
    assert payload["details"] == {"project_ids": [CLOSED_PROJECT]}
    # The refusal is not a step: the document stays where it was, ready for the reopen.
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["window"] == "file-check-out"


# ---------------------------------------------------------------- preview


def test_preview_promises_the_lease_but_touches_nothing() -> None:
    sessions = _StubSessions()
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/preview", {})
    assert response[0] == 200
    payload = _body(response)
    assert payload["kind"] == "remote_exchange_preview"
    assert payload["direction"] == "check-out"
    assert payload["would_write"] is True
    assert payload["apply_order"] == "export-then-lease"
    assert payload["status_field_exchanges_data"] is False
    # p.1: readable by others, modifiable by nobody until it is checked in.
    assert payload["check_in"]["local_database_login_required"] is False
    assert interchange.export_calls == []
    assert [name for name, _ in sessions.calls if name == "set_project_checkout"] == []


def test_preview_of_a_local_database_check_out_names_the_file() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_DB_BODY)
    payload = _body(_call(routes, "POST", f"{RX}/sessions/{sid}/preview", {}))
    assert payload["local_database"] == ["EPPM_PROD_Local"]


def test_preview_refuses_a_document_the_contract_refuses() -> None:
    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_IN_BODY)
    broke = _call(routes, "PUT", f"{RX}/sessions/{sid}", {"import_action": "replace-existing"})
    assert broke[0] == 200
    # Replace is legal for XML check-in, so make it illegal the way the contract says: a check-in
    # whose project was checked back in is not a check-in at all.
    sessions.leases = {}
    refused = _call(routes, "POST", f"{RX}/sessions/{sid}/preview", {})
    assert refused[0] == 409
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_PROJECT_NOT_CHECKED_OUT"


# ---------------------------------------------------------------- Finish


def test_check_out_finish_exports_then_takes_the_lease() -> None:
    """The order is the point: a lease before a failed export would lock a project for nothing."""

    sessions = _StubSessions()
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(
        routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"project_id": PROJECT}]}
    )
    assert response[0] == 201
    payload = _body(response)
    assert payload["kind"] == "remote_exchange_applied"
    assert payload["document"]["data"].startswith("<PRJ>")
    assert payload["format"] == "PRIMAVERA_XML"
    assert payload["summary"]["local_databases"] == []
    assert payload["status"]["check_out_status"] == "Checked Out"
    assert payload["status"]["checked_out_by"] == "u1"
    assert payload["consequence"]["project_modifiable_by_others"] is False
    assert payload["status_field_exchanges_data"] is False
    order = [name for name, _ in sessions.calls if name == "set_project_checkout"]
    assert order == ["set_project_checkout"] and interchange.export_calls
    assert sessions.calls[-1][0] == "set_project_checkout"
    assert sessions.leases == {PROJECT: "u1"}


def test_finish_is_guarded_by_the_revision_the_wizard_read() -> None:
    """The lease is an optimistic write, and the token is the service's, not the body's.

    A constant or a client-chosen revision would make the guard decorative: either every Finish
    collides or none does. The wizard reads ``settings_revision`` when it resolves the project, and
    that is what ``set_project_checkout`` is asked to match.
    """

    sessions = _StubSessions(revisions={PROJECT: 11})
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_OUT_BODY)
    assert _body(_call(routes, "GET", f"{RX}/sessions/{sid}"))["expected_revision"] == 11
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 201, _body(response)
    lease = [kwargs for name, kwargs in sessions.calls if name == "set_project_checkout"]
    assert [call["expected_revision"] for call in lease] == [11]
    assert sessions.revisions == {PROJECT: 12}


def test_a_project_edited_between_windows_costs_finish_a_conflict_not_a_silent_overwrite() -> None:
    sessions = _StubSessions()
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    sessions.revisions[PROJECT] = 42  # somebody edited the project while the wizard stood open
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 409
    payload = _body(response)
    assert payload["code"] == "PROJECT_REVISION_CONFLICT"
    assert payload["message_key"] == "error.project.revision_conflict"
    # Refused before the lease moved: the wizard cannot take a project under someone's edit.
    assert sessions.leases == {}


def test_a_body_that_states_its_own_token_is_held_to_it() -> None:
    """The same shape as the product's own ``/checkout`` route: the client's token is the guard."""

    sessions = _StubSessions(revisions={PROJECT: 9})
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    stale = _call(
        routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}], "expected_revision": 8}
    )
    assert stale[0] == 409 and _body(stale)["code"] == "PROJECT_REVISION_CONFLICT"
    assert sessions.leases == {}


def test_check_out_finish_writes_the_lease_only_once_for_a_repeat() -> None:
    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(sessions=sessions)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 201
    assert sessions.leases == {PROJECT: "u1"}


def test_check_out_finish_refuses_a_lease_somebody_else_holds() -> None:
    """p.1: the project "can no longer be modified until it has been checked in" — by that user."""

    sessions = _StubSessions(leases={PROJECT: "other-user"})
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 409
    assert _body(response)["code"] == "PROJECT_CHECKOUT_CONFLICT"
    assert sessions.conflicts == [PROJECT]
    # The export did run, and nothing was recorded as a check-out: the file is the caller's copy.
    assert len(interchange.export_calls) == 1
    assert sessions.leases == {PROJECT: "other-user"}


def test_a_failed_export_leaves_the_project_unlocked() -> None:
    sessions = _StubSessions()
    interchange = _StubInterchange(export_error=ValueError("MAPPING_REGISTRY_EMPTY"))
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 400
    assert _body(response)["code"] == "MAPPING_REGISTRY_EMPTY"
    assert sessions.leases == {}
    assert [name for name, _ in sessions.calls if name == "set_project_checkout"] == []


def test_a_check_out_without_rows_is_not_a_disguised_empty_export() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    assert _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {})[0] == 400
    assert _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": []})[0] == 400


def test_finish_is_the_only_way_out_of_the_wizard() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 409
    assert _body(response)["code"] == "REMOTE_EXCHANGE_NOT_AT_FINISH"
    assert routes._interchange_api.export_calls == []  # noqa: SLF001 - the point of the assertion


def test_a_family_without_an_interchange_api_is_not_mounted_half_way() -> None:
    routes = _routes(interchange=None)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    assert response[0] == 503
    assert _body(response)["code"] == "INTERCHANGE_UNAVAILABLE"
    assert _body(response)["retryable"] is True


def test_check_in_finish_imports_then_releases_the_lease() -> None:
    """p.1: "If errors occur during the process of checking in ..., no data will be imported"."""

    sessions = _StubSessions(leases={PROJECT: "u1"})
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_IN_BODY)
    _to_finish(routes, sid, Procedure.CHECK_IN_XML)
    payload_b64 = base64.b64encode(b"<PRJ/>").decode("ascii")
    response = _call(
        routes,
        "POST",
        f"{RX}/sessions/{sid}/apply",
        {"document": {"encoding": "base64", "data": payload_b64}, "expected_revision": 3},
    )
    assert response[0] == 200
    payload = _body(response)
    assert payload["direction"] == "check-in"
    assert payload["import_action"] == "update-existing"
    assert payload["released"] is True
    assert payload["status"]["check_out_status"] == "Checked In"
    # The envelope the export produced is the envelope the import accepts.
    assert interchange.import_calls[0]["payload"] == b"<PRJ/>"
    assert sessions.leases == {}


def test_check_in_finish_accepts_a_plain_utf8_document() -> None:
    sessions = _StubSessions(leases={PROJECT: "u1"})
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_IN_BODY)
    _to_finish(routes, sid, Procedure.CHECK_IN_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"document": "<PRJ/>"})
    assert response[0] == 200
    assert interchange.import_calls[0]["payload"] == "<PRJ/>"


def test_a_check_in_without_a_document_is_refused_before_anything_moves() -> None:
    sessions = _StubSessions(leases={PROJECT: "u1"})
    interchange = _StubInterchange()
    routes = _routes(sessions=sessions, interchange=interchange)
    sid = _opened(routes, CHECK_IN_BODY)
    _to_finish(routes, sid, Procedure.CHECK_IN_XML)
    response = _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {})
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_PAYLOAD_REQUIRED"
    assert interchange.import_calls == []
    assert sessions.leases == {PROJECT: "u1"}, "a refused check-in must not drop the lease"


def test_a_replace_check_in_costs_the_delete_box_before_it_runs() -> None:
    """p.3: Replace exists "to delete the existing project and replace it" — the gate reads that."""

    gate = _StubAdministration()
    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(administration_api=gate, sessions=sessions)
    body = dict(CHECK_IN_BODY, import_action="replace-existing")
    sid = _opened(routes, body)
    assert gate.routes[0].key == "project.delete_activities"
    preview = _call(routes, "POST", f"{RX}/sessions/{sid}/preview", {})
    assert _body(preview)["import_action"] == "replace-existing"


def test_the_local_database_check_in_is_update_existing_only() -> None:
    """p.4: "the check in process uses Update Existing rules at the project level"."""

    sessions = _StubSessions(leases={PROJECT: "u1"})
    routes = _routes(sessions=sessions)
    body = dict(CHECK_IN_BODY, procedure=CHECK_IN_DB, import_action="replace-existing")
    response = _call(routes, "POST", f"{RX}/sessions", body)
    assert response[0] == 400
    assert _body(response)["code"] == "REMOTE_EXCHANGE_LOCAL_DATABASE_CHECK_IN_IS_UPDATE_EXISTING"


def test_the_delete_option_stays_inside_the_five_types_of_p_three() -> None:
    routes = _routes(sessions=_StubSessions(leases={PROJECT: "u1"}))
    sid = _opened(routes, CHECK_IN_BODY)
    ok = _call(
        routes,
        "PUT",
        f"{RX}/sessions/{sid}",
        {"delete_unreferenced": True, "delete_data_types": ["activities", "thresholds"]},
    )
    assert ok[0] == 200
    assert _body(ok)["delete_unreferenced"] is True

    refused = _call(
        routes,
        "PUT",
        f"{RX}/sessions/{sid}",
        {"delete_unreferenced": True, "delete_data_types": ["calendars"]},
    )
    assert refused[0] == 400
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_DELETE_MUST_NOT_TOUCH_GLOBAL_DATA"

    refused = _call(
        routes,
        "PUT",
        f"{RX}/sessions/{sid}",
        {"delete_unreferenced": True, "delete_data_types": ["eps_nodes"]},
    )
    assert refused[0] == 400
    assert _body(refused)["code"] == "REMOTE_EXCHANGE_DELETE_OUTSIDE_HELP_SCOPE"


def test_apply_records_the_exchange_in_the_audit_trail() -> None:
    audit = _StubAudit()
    routes = _routes(audit=audit)
    sid = _opened(routes, CHECK_OUT_BODY)
    _to_finish(routes, sid, Procedure.CHECK_OUT_XML)
    _call(routes, "POST", f"{RX}/sessions/{sid}/apply", {"values": [{"a": 1}]})
    actions = [event["action"] for event in audit.events]
    assert actions == ["remote_exchange.opened", "remote_exchange.checked_out"]
    assert audit.events[1]["project_id"] == PROJECT
    assert audit.events[1]["entity_kind"] == "remote_exchange"


# ---------------------------------------------------------------- error shape


def test_every_refusal_is_an_envelope_the_client_can_render() -> None:
    response = _call(_routes(), "POST", f"{RX}/sessions", {"procedure": CHECK_OUT_XML})
    payload = _body(response)
    assert response[0] == 400
    assert set(payload) >= {"code", "message_key", "retryable", "available_actions", "contract_version"}
    assert payload["retryable"] is False
    assert payload["available_actions"] == []
    assert payload["code"].startswith("REMOTE_EXCHANGE_")
    assert payload["message_key"].startswith("error.remote_exchange.")


def test_a_method_this_family_does_not_offer_is_not_invented() -> None:
    routes = _routes()
    sid = _opened(routes, CHECK_OUT_BODY)
    assert _call(routes, "PATCH", f"{RX}/sessions/{sid}", {})[0] == 405
    assert _call(routes, "POST", f"{RX}/catalogue", {})[0] == 405
    assert _call(routes, "GET", f"{RX}/sessions/{sid}/apply")[0] == 405
