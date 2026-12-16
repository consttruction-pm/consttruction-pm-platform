"""HTTP contract for Tools > Launching External Applications (Help v26 Ch. 11, row 113).

These are the requests the Tools menu actually makes, answered by the composed route family in
``project_lifecycle_routes._handle_external_application_route``. Three things are proved here that
no unit test of the store can prove:

* which privilege box each URL charges (Ch. 14 gives the tenant list and the open project's list
  two different boxes, and :func:`privilege_gates.route_privilege` splits them on the path), and
  that the split is checked twice — once by the gate before the handler, once by the service;
* that a launch is a payload and not a process (decision D1: ``execution == "not_performed"``,
  with the spawn entry points booby-trapped so the test fails if that ever stops being true);
* that Help's menu rules arrive in the read the shell renders: hidden entries absent (23092),
  project-bound entries disabled when nothing is open (23048, 23089-23091).
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.external_application_api import (
    EXTERNAL_APPLICATION_API_VERSION as CONTRACT,
)
from construction_pm.external_application_api import (
    EXECUTION_DEFERRED_REASON,
    EXECUTION_NOT_PERFORMED,
    GLOBAL_PRIVILEGE,
    PROJECT_PRIVILEGE,
    ExternalApplicationAPI,
    ExternalApplicationService,
)
from construction_pm.external_application_persistence import (
    GLOBAL_SCOPE,
    PROJECT_SCOPE,
    SQLiteExternalApplicationStore,
)
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.privilege_gates import (
    PRIVILEGE_DENIED,
    GateDecision,
)

NOW = datetime(2026, 11, 12, 15, 0, tzinfo=timezone.utc)
BASE = "/api/projects/p1/external-applications"


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("p1", tenant_id, "Project One", 2),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "p1":
            return None
        return ProjectSummary("p1", tenant_id, "Project One", 2)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class StubAdministration:
    """Answers the matrix from a set of granted keys and records what each request was charged.

    The recorded route objects are the evidence: a test that only checks the status code cannot
    tell "refused because that box is unticked" from "refused for an unrelated reason".
    """

    def __init__(self, *, granted: set[str] | None = None, module_allowed: bool = True) -> None:
        self.granted = granted
        self.module_allowed = module_allowed
        self.charged: list[str] = []

    def module_gate(self, **_kwargs):
        return GateDecision(self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied")

    def mutation_gate(self, _auth, *, route):
        self.charged.append(route.key)
        allowed = self.granted is None or route.key in self.granted
        return GateDecision(allowed, "profile-granted" if allowed else "profile-denied", route)


class Audit:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def record(self, **kwargs) -> None:
        self.rows.append(kwargs)


class Box:
    """A composed register plus the two recorders a test reads back."""

    def __init__(self, router, gate: StubAdministration, audit: Audit, state: dict) -> None:
        self.router = router
        self.gate = gate
        self.audit = audit
        self.state = state


def routes(
    roles: frozenset[str] = frozenset({"planner"}),
    *,
    gate_granted: set[str] | None = None,
    service_granted: set[str] | None = None,
    with_register: bool = True,
    share: dict | None = None,
):
    """One composed register: SQLite store, service, transport adapter, route family, matrix.

    ``share`` is a previous call's ``state``: two identities over the same dictionary, which is
    what the read/write split actually looks like — the author and the operator open the same rows.
    """

    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    lifecycle = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    if share is None:
        connection = sqlite3.connect(":memory:")
        store = SQLiteExternalApplicationStore(connection)
        store.initialize()
    else:
        connection, store = share["connection"], share["store"]
    service = ExternalApplicationService(
        store,
        default_project_policy(),
        SQLiteTransactionManager(connection),
        # Both halves of the entitlement check are live here: the stub matrix above refuses the
        # request before the handler, this callback refuses it inside the service.
        privilege_granted=lambda _context, key: (
            True if service_granted is None else key in service_granted
        ),
    )
    audit = Audit()
    gate = StubAdministration(granted=gate_granted)
    router = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(lifecycle),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        external_application_api=ExternalApplicationAPI(service) if with_register else None,
        administration_api=gate,
        central_audit_recorder=audit,
    )
    return router, Box(router, gate, audit, {"connection": connection, "store": store})


def _call(
    router,
    method: str,
    path: str,
    payload: dict | None = None,
    *,
    session: str | None = "s1",
    headers: dict[str, str] | None = None,
):
    body = b"" if payload is None else json.dumps(payload).encode()
    cookies = {} if session is None else {"cp_session": session}
    status, _, raw = router.handle(method, path, cookies=cookies, body=body, headers=headers or {})
    return status, (json.loads(raw) if raw else {})


def _entry(**overrides) -> dict:
    """A Ch. 11 node with all seven tags, in Help's spelling."""

    payload = {
        "entry_name": "status-report",
        "menu_name": "Status Report",
        "api_application": "N",
        "application": "p6report.exe",
        "enable_if_no_projects": "Y",
        "parameters": '/user="$USER"',
        "visible_in_menu": "Y",
        "working_dir": "C:\\p6",
        "sort_order": 10,
        "idempotency_key": "key-create-1",
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------- dictionary lifecycle


def test_external_application_http_lifecycle_through_the_route_family() -> None:
    router, _ = routes()

    status, empty = _call(router, "GET", BASE)
    assert status == 200, empty
    assert empty == {
        "contract_version": CONTRACT,
        "scope": GLOBAL_SCOPE,
        "project_id": "",
        "applications": [],
    }

    status, created = _call(router, "POST", BASE, _entry())
    assert status == 200, created
    assert created["entry_name"] == "status-report" and created["revision"] == 1
    # Help 23044: the flag is stored in the XML spelling, not as a JSON boolean.
    assert created["api_application"] == "N" and created["visible_in_menu"] == "Y"

    status, listed = _call(router, "GET", BASE)
    assert status == 200, listed
    assert [item["entry_name"] for item in listed["applications"]] == ["status-report"]

    status, read = _call(router, "GET", f"{BASE}/status-report")
    assert status == 200 and read["application"] == "p6report.exe", read
    assert read["scope"] == GLOBAL_SCOPE and read["project_id"] == ""

    status, patched = _call(
        router, "PATCH", f"{BASE}/status-report", {"menu_name": "Monthly Report", "expected_revision": 1}
    )
    assert status == 200, patched
    assert patched["revision"] == 2 and patched["menu_name"] == "Monthly Report"
    # A PATCH body that names no flag leaves the stored spelling alone; it does not default to N.
    assert patched["api_application"] == "N" and patched["visible_in_menu"] == "Y"

    status, history = _call(router, "GET", f"{BASE}/status-report/history")
    assert status == 200, history
    assert [(event["event_type"], event["revision"]) for event in history["events"]] == [
        ("created", 1),
        ("updated", 2),
    ]
    assert history["events"][0]["actor_id"] == "u1"

    status, gone = _call(router, "DELETE", f"{BASE}/status-report?expected_revision=2")
    assert status == 200, gone
    assert gone["deleted"] is True and gone["revision"] == 2

    status, missing = _call(router, "GET", f"{BASE}/status-report")
    assert status == 404, missing
    assert missing["code"] == "EXTERNAL_APPLICATION_NOT_FOUND"
    assert missing["retryable"] is False
    assert missing["message_key"] == "error.external_application.not_found"


# ---------------------------------------------------------------- two privilege boxes


def test_the_project_box_is_a_separate_privilege_from_the_global_box() -> None:
    """Ch. 14: "create, modify, and remove entries in the list of global external applications"
    is the global box; the project box is the other one. Ticking only the first must still allow
    the tenant list and refuse the open project's own list."""

    router, box = routes(gate_granted={GLOBAL_PRIVILEGE}, service_granted={GLOBAL_PRIVILEGE})

    status, global_entry = _call(router, "POST", BASE, _entry())
    assert status == 200, global_entry

    status, refused = _call(router, "POST", f"{BASE}/project", _entry(entry_name="p6-open", idempotency_key="key-p"))
    assert status == 403, refused
    assert refused["code"] == PRIVILEGE_DENIED
    assert refused["details"]["privilege"] == PROJECT_PRIVILEGE
    assert any(row["action"] == "privilege.denied" for row in box.audit.rows)
    assert box.gate.charged == [GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE]

    # The global half is untouched by the refusal, and the project list is still empty.
    status, listed = _call(router, "GET", BASE)
    assert [item["entry_name"] for item in listed["applications"]] == ["status-report"]
    status, project_list = _call(router, "GET", f"{BASE}/project")
    assert status == 200 and project_list["applications"] == []


def test_granting_only_the_project_box_leaves_the_global_list_read_only() -> None:
    router, _ = routes(gate_granted={PROJECT_PRIVILEGE}, service_granted={PROJECT_PRIVILEGE})

    status, denied = _call(router, "POST", BASE, _entry())
    assert status == 403 and denied["details"]["privilege"] == GLOBAL_PRIVILEGE, denied

    status, created = _call(
        router, "POST", f"{BASE}/project", _entry(entry_name="site-tool", menu_name="Site Tool", idempotency_key="key-site")
    )
    assert status == 200, created
    assert created["scope"] == PROJECT_SCOPE and created["project_id"] == "p1"

    # The two lists are separate dictionaries: the project row is not in the tenant list, and a
    # read of the same name at the global path is a 404 rather than a leak across boxes.
    status, global_list = _call(router, "GET", BASE)
    assert global_list["applications"] == []
    status, cross = _call(router, "GET", f"{BASE}/site-tool")
    assert status == 404 and cross["code"] == "EXTERNAL_APPLICATION_NOT_FOUND", cross
    status, own = _call(router, "GET", f"{BASE}/project/site-tool")
    assert status == 200 and own["menu_name"] == "Site Tool", own


def test_the_route_gate_charges_a_global_entry_named_like_a_segment_to_the_global_box() -> None:
    """The scope split matches the segment "project" exactly, so an administrator who names a
    tenant entry "project-sync" keeps it in the tenant list instead of losing it to the box."""

    router, box = routes()
    status, created = _call(
        router, "POST", BASE, _entry(entry_name="project-sync", menu_name="Project Sync", idempotency_key="key-sync")
    )
    assert status == 200, created
    assert created["scope"] == GLOBAL_SCOPE and created["project_id"] == ""
    assert box.gate.charged == [GLOBAL_PRIVILEGE]

    status, read = _call(router, "GET", f"{BASE}/project-sync")
    assert status == 200 and read["scope"] == GLOBAL_SCOPE, read
    status, listed = _call(router, "GET", BASE)
    assert [item["entry_name"] for item in listed["applications"]] == ["project-sync"]


def test_delete_is_charged_to_the_box_that_holds_the_row() -> None:
    """A DELETE body carries nothing, so the scope comes from the row being destroyed; the two
    boxes cannot be crossed by deleting through the other path."""

    router, box = routes(gate_granted={GLOBAL_PRIVILEGE}, service_granted={GLOBAL_PRIVILEGE})
    status, created = _call(
        router, "POST", f"{BASE}/project", _entry(entry_name="project-tool", idempotency_key="key-pt")
    )
    assert status == 403 and box.gate.charged == [PROJECT_PRIVILEGE], created

    router_granted, box_both = routes(
        gate_granted={GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE},
        service_granted={GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE},
    )
    status, created = _call(
        router_granted, "POST", f"{BASE}/project", _entry(entry_name="project-tool", idempotency_key="key-pt")
    )
    assert status == 200, created
    status, deleted = _call(router_granted, "DELETE", f"{BASE}/project/project-tool?expected_revision=1")
    assert status == 200 and deleted["deleted"] is True and deleted["scope"] == PROJECT_SCOPE, deleted
    assert box_both.gate.charged == [PROJECT_PRIVILEGE, PROJECT_PRIVILEGE]
    # The same name at the tenant path is a different row, and it was never created.
    status, missing = _call(router_granted, "DELETE", f"{BASE}/project-tool?expected_revision=1")
    assert status == 404 and missing["code"] == "EXTERNAL_APPLICATION_NOT_FOUND", missing


def test_reads_of_the_dictionary_are_not_guarded_by_the_write_boxes() -> None:
    """An operator who may not administer the dictionary still uses the tools defined for them:
    /menu and the lists are reads, so neither Ch. 14 box applies to them."""

    author, box = routes()
    status, created = _call(
        author, "POST", BASE, _entry(entry_name="qa-tool", menu_name="QA Tool", idempotency_key="key-qa")
    )
    assert status == 200, created

    reader, reader_box = routes(
        frozenset({"viewer"}),
        gate_granted={GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE},
        service_granted={GLOBAL_PRIVILEGE, PROJECT_PRIVILEGE},
        share=box.state,
    )
    status, listed = _call(reader, "GET", BASE)
    assert status == 200 and [item["entry_name"] for item in listed["applications"]] == ["qa-tool"], listed
    status, menu = _call(reader, "GET", f"{BASE}/menu")
    assert status == 200 and menu["items"][0]["entry_name"] == "qa-tool", menu
    assert reader_box.gate.charged == []  # no mutation was ever charged for this reader

    # The same viewer may not write, and the refusal is the coarse policy's, not the matrix's.
    status, denied = _call(reader, "POST", BASE, _entry(entry_name="viewer-tool", idempotency_key="key-v"))
    assert status == 403 and denied["code"] == "EXTERNAL_APPLICATION_PERMISSION_DENIED", denied


def test_unauthenticated_request_is_refused_before_the_dictionary_is_touched() -> None:
    router, _ = routes()
    status, body = _call(router, "GET", BASE, session=None)
    assert status == 401 and body["code"] == "SESSION_REQUIRED", body


def test_uncomposed_register_answers_route_not_found() -> None:
    router, _ = routes(with_register=False)
    status, body = _call(router, "GET", BASE)
    assert status == 404 and body["code"] == "ROUTE_NOT_FOUND", body


# ---------------------------------------------------------------- menu rules from Ch. 11


def test_menu_hides_invisible_entries_and_disables_project_bound_ones_without_open_projects() -> None:
    router, _ = routes()

    assert _call(router, "POST", BASE, _entry(entry_name="shown", menu_name="Shown Tool", idempotency_key="k1"))[0] == 200
    assert (
        _call(
            router,
            "POST",
            BASE,
            _entry(entry_name="hidden", menu_name="Hidden Tool", visible_in_menu="N", idempotency_key="k2"),
        )[0]
        == 200
    )
    # Help 23089-23091: a project-bound parameter disables the row even with EnableIfNoProjects=Y.
    assert (
        _call(
            router,
            "POST",
            BASE,
            _entry(
                entry_name="bound",
                menu_name="Project Bound",
                enable_if_no_projects="Y",
                parameters='/ids="$PROJECT_IDS"',
                sort_order=1,
                idempotency_key="k3",
            ),
        )[0]
        == 200
    )
    assert _call(router, "POST", f"{BASE}/project", _entry(entry_name="own", menu_name="Own Tool", sort_order=5, idempotency_key="k4"))[0] == 200

    status, menu = _call(router, "GET", f"{BASE}/menu")
    assert status == 200, menu
    names = [item["entry_name"] for item in menu["items"]]
    assert "hidden" not in names, names
    # Global rows first in sort_order, then the open project's own rows: the order the shell renders.
    assert names == ["bound", "shown", "own"], names
    assert {item["scope"] for item in menu["items"] if item["entry_name"] == "own"} == {PROJECT_SCOPE}
    assert [item["enabled"] for item in menu["items"] if item["entry_name"] == "bound"] == [True]

    # The same read with nothing open disables the project-bound row and names why.
    status, closed = _call(router, "GET", f"{BASE}/menu?open_projects=")
    assert status == 200, closed
    row = [item for item in closed["items"] if item["entry_name"] == "bound"][0]
    assert row["enabled"] is False
    assert row["disabled_reason"] == "EXTERNAL_APPLICATION_NO_OPEN_PROJECT"
    # EnableIfNoProjects=N is the other half of the same rule (23048).
    assert _call(router, "POST", BASE, _entry(entry_name="needs-one", menu_name="Needs A Project", enable_if_no_projects="N", idempotency_key="k5"))[0] == 200
    status, closed_again = _call(router, "GET", f"{BASE}/menu?open_projects=")
    assert [item["enabled"] for item in closed_again["items"] if item["entry_name"] == "needs-one"] == [False]
    status, open_again = _call(router, "GET", f"{BASE}/menu?open_projects=p1")
    assert [item["enabled"] for item in open_again["items"] if item["entry_name"] == "needs-one"] == [True]


def test_list_visible_filter_and_search_follow_the_stored_dictionary() -> None:
    router, _ = routes()
    _call(router, "POST", BASE, _entry(entry_name="alpha", menu_name="Alpha Watch", idempotency_key="v1"))
    _call(router, "POST", BASE, _entry(entry_name="beta", menu_name="Beta Hidden", visible_in_menu="N", idempotency_key="v2"))

    status, visible = _call(router, "GET", f"{BASE}?visible=true")
    assert status == 200 and [item["entry_name"] for item in visible["applications"]] == ["alpha"], visible
    status, searched = _call(router, "GET", f"{BASE}?search=hidden")
    assert status == 200, searched
    assert [item["entry_name"] for item in searched["applications"]] == ["beta"]


# ---------------------------------------------------------------- the launch payload (D1)


def test_resolve_returns_a_command_line_and_starts_no_process(monkeypatch) -> None:
    """Decision D1: Help's <Application> is a workstation executable, and this deployment has no
    workstation. The route answers with the resolved command line and says so in the payload, and
    the spawn entry points are trapped so a future change that starts a process fails here."""

    def _boom(*_args, **_kwargs):
        raise AssertionError("EXTERNAL_APPLICATION_SPAWN_MUST_NOT_BE_PERFORMED")

    monkeypatch.setattr(subprocess, "Popen", _boom)
    monkeypatch.setattr(subprocess, "run", _boom)
    monkeypatch.setattr(os, "system", _boom)
    monkeypatch.setattr(os, "spawnl", _boom)

    router, _ = routes()
    status, created = _call(
        router,
        "POST",
        BASE,
        _entry(
            entry_name="credential-tool",
            menu_name="Credential Tool",
            parameters='/username="$USER" /password=$AESPASSWORD; /lang=$LANGUAGE /db=$CURRENT_DBNAME',
            idempotency_key="launch-1",
        ),
    )
    assert status == 200, created

    status, resolved = _call(router, "GET", f"{BASE}/credential-tool/resolve?project_codes=CUBI-1")
    assert status == 200, resolved
    assert resolved["execution"] == EXECUTION_NOT_PERFORMED
    assert resolved["execution_reason"] == EXECUTION_DEFERRED_REASON
    # The raw entry is returned beside the resolved one so the client can show what was defined.
    assert resolved["parameters"].startswith('/username="$USER"')
    assert resolved["substituted"]["$USER"] == "u1"
    assert resolved["substituted"]["$LANGUAGE"] == "en"
    assert "/username=\"u1\"" in resolved["resolved_parameters"]
    # A credential placeholder is withheld, and an unanswerable workstation token is named, not invented.
    assert resolved["withheld"] == ["$AESPASSWORD"]
    assert "$AESPASSWORD" in resolved["resolved_parameters"]
    assert resolved["unresolved"] == ["$CURRENT_DBNAME"]
    assert "$CURRENT_DBNAME" in resolved["resolved_parameters"]
    assert "revision" in resolved and resolved["scope"] == GLOBAL_SCOPE


def test_resolve_refuses_a_hidden_entry_and_an_unopened_project() -> None:
    router, _ = routes()
    _call(router, "POST", BASE, _entry(entry_name="quiet", menu_name="Quiet", visible_in_menu="N", idempotency_key="h1"))
    _call(router, "POST", BASE, _entry(entry_name="locked", menu_name="Locked", enable_if_no_projects="N", idempotency_key="h2"))

    status, hidden = _call(router, "GET", f"{BASE}/quiet/resolve")
    assert status == 400 and hidden["code"] == "EXTERNAL_APPLICATION_NOT_VISIBLE", hidden
    status, no_project = _call(router, "GET", f"{BASE}/locked/resolve?open_projects=")
    assert status == 400 and no_project["code"] == "EXTERNAL_APPLICATION_NO_OPEN_PROJECT", no_project
    status, ok = _call(router, "GET", f"{BASE}/locked/resolve?open_projects=p1")
    assert status == 200 and ok["execution"] == EXECUTION_NOT_PERFORMED, ok


def test_resolve_substitutes_selected_ids_and_leaves_an_empty_selection_honest() -> None:
    router, _ = routes()
    _call(
        router,
        "POST",
        BASE,
        _entry(
            entry_name="ids",
            menu_name="Ids",
            parameters='$PROJECT_IDS $SELECTED_PROJECT_ID $PROJECT_CODES $TSLDSELECTEDPROJECTS $APPNAME $CALLING_APP',
            idempotency_key="ids-1",
        ),
    )

    status, with_selection = _call(
        router, "GET", f"{BASE}/ids/resolve?open_projects=p1,p2&selected_project=p2&project_codes=CUBI-1,CUBI-2"
    )
    assert status == 200, with_selection
    assert with_selection["substituted"]["$PROJECT_IDS"] == "p1,p2"
    assert with_selection["substituted"]["$SELECTED_PROJECT_ID"] == "p2"
    assert with_selection["substituted"]["$PROJECT_CODES"] == "CUBI-1,CUBI-2"
    assert with_selection["substituted"]["$TSLDSELECTEDPROJECTS"] == "p1,p2"
    assert with_selection["substituted"]["$APPNAME"] == "CUBI Engineering"

    # With no baseline selected, the payload names nothing that the session does not hold.
    status, empty_selection = _call(
        router, "GET", f"{BASE}/ids/resolve?open_projects=p1&project_codes=CUBI-1"
    )
    assert status == 200, empty_selection
    assert empty_selection["unresolved"] == []
    assert empty_selection["substituted"]["$PROJECT_IDS"] == "p1"
    assert "$SELECTED_BASELINE_ID" not in empty_selection["resolved_parameters"]


# ---------------------------------------------------------------- storage rules over HTTP


def test_duplicate_node_name_is_refused_as_a_conflict() -> None:
    """Help 22999: "Each node must have a unique name"."""

    router, _ = routes()
    assert _call(router, "POST", BASE, _entry(idempotency_key="dup-1"))[0] == 200
    status, clash = _call(router, "POST", BASE, _entry(menu_name="Other Label", idempotency_key="dup-2"))
    assert status == 409 and clash["code"] == "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE", clash
    # Case-folded: the same name in other capitalisation is the same node.
    status, cased = _call(router, "POST", BASE, _entry(entry_name="Status-Report", idempotency_key="dup-3"))
    assert status == 409 and cased["code"] == "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE", cased
    # The same name in the other dictionary is a different node (22988 shows the two separately).
    status, project_copy = _call(router, "POST", f"{BASE}/project", _entry(idempotency_key="dup-4"))
    assert status == 200 and project_copy["scope"] == PROJECT_SCOPE, project_copy


def test_reserved_entry_names_cannot_impersonate_a_route_segment() -> None:
    router, _ = routes()
    for name in ("project", "menu", "resolve", "history", "Menu"):
        status, body = _call(router, "POST", BASE, _entry(entry_name=name, idempotency_key=f"res-{name}"))
        assert status == 400, (name, body)
        assert body["code"] == "EXTERNAL_APPLICATION_ENTRY_NAME_RESERVED", body


def test_stale_expected_revision_is_a_conflict_on_both_verbs() -> None:
    router, _ = routes()
    _call(router, "POST", BASE, _entry(idempotency_key="rev-1"))
    assert _call(router, "PATCH", f"{BASE}/status-report", {"menu_name": "Second", "expected_revision": 1})[0] == 200

    status, stale_patch = _call(router, "PATCH", f"{BASE}/status-report", {"menu_name": "Third", "expected_revision": 1})
    assert status == 409 and stale_patch["code"] == "EXTERNAL_APPLICATION_REVISION_CONFLICT", stale_patch
    status, stale_delete = _call(router, "DELETE", f"{BASE}/status-report?expected_revision=1")
    assert status == 409 and stale_delete["code"] == "EXTERNAL_APPLICATION_REVISION_CONFLICT", stale_delete
    # The revision is required, not optional: guessing the row version is how a lost update starts.
    status, no_revision = _call(router, "DELETE", f"{BASE}/status-report")
    assert status == 400 and no_revision["code"] == "INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION", no_revision

    status, fresh = _call(router, "PATCH", f"{BASE}/status-report", {"menu_name": "Third", "expected_revision": 2})
    assert status == 200 and fresh["revision"] == 3, fresh
    # The header is the third accepted spelling, for a client that sends no body.
    status, header = _call(
        router, "DELETE", f"{BASE}/status-report", headers={"X-Expected-Revision": "3"}
    )
    assert status == 200 and header["deleted"] is True, header


def test_idempotency_key_replays_a_create_and_refuses_a_different_payload() -> None:
    router, _ = routes()
    first = _call(router, "POST", BASE, _entry(idempotency_key="idem-1"))
    assert first[0] == 200, first
    status, replay = _call(router, "POST", BASE, _entry(idempotency_key="idem-1"))
    assert status == 200 and replay["entry_name"] == "status-report" and replay["revision"] == 1, replay
    status, reused = _call(
        router, "POST", BASE, _entry(menu_name="Different Label", idempotency_key="idem-1")
    )
    assert status == 409 and reused["code"] == "EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE", reused
    status, header_key = _call(
        router,
        "POST",
        BASE,
        _entry(entry_name="header-key", idempotency_key="ignored"),
        headers={"Idempotency-Key": "idem-header"},
    )
    assert status == 200, header_key
    status, listed = _call(router, "GET", BASE)
    assert sorted(item["entry_name"] for item in listed["applications"]) == [
        "header-key",
        "status-report",
    ], listed


def test_a_missing_idempotency_key_is_refused_not_stored_anonymously() -> None:
    router, _ = routes()
    body = _entry()
    body.pop("idempotency_key")
    status, refused = _call(router, "POST", BASE, body)
    assert status == 400 and refused["code"] == "INVALID_EXTERNAL_APPLICATION_IDEMPOTENCY_KEY", refused


def test_helps_value_domain_and_placeholder_list_are_enforced_on_write() -> None:
    router, _ = routes()

    # "Possible values are Y and N" (23044, 23092) — and a JSON boolean, which means the same thing.
    status, bad_flag = _call(router, "POST", BASE, _entry(api_application="maybe", idempotency_key="d1"))
    assert status == 400 and bad_flag["code"] == "INVALID_EXTERNAL_APPLICATION_API_APPLICATION", bad_flag
    status, bool_flag = _call(router, "POST", BASE, _entry(entry_name="bool-tool", api_application=True, idempotency_key="d2"))
    assert status == 200 and bool_flag["api_application"] == "Y", bool_flag

    status, bad_sort = _call(router, "POST", BASE, _entry(entry_name="sort-tool", sort_order="10", idempotency_key="d3"))
    assert status == 400 and bad_sort["code"] == "INVALID_EXTERNAL_APPLICATION_SORT_ORDER", bad_sort

    # A token outside Help's 23067-23088 list is refused rather than passed through to a launcher.
    status, unknown = _call(router, "POST", BASE, _entry(entry_name="bogus", parameters="/x=$NOT_A_HELP_TOKEN", idempotency_key="d4"))
    assert status == 400, unknown
    assert unknown["code"] == "EXTERNAL_APPLICATION_PARAMETER_UNKNOWN:$NOT_A_HELP_TOKEN", unknown

    # The blank required tags have no Help spelling, so nothing is stored for them.
    status, blank = _call(router, "POST", BASE, _entry(entry_name="blank", application="   ", idempotency_key="d5"))
    assert status == 400, blank
    status, listed = _call(router, "GET", BASE)
    assert sorted(item["entry_name"] for item in listed["applications"]) == ["bool-tool"], listed


def test_identity_fields_cannot_be_moved_by_a_patch_body() -> None:
    """entry_name, scope and project_id decide which row and which box apply; a body that names
    another project must not relocate the entry."""

    router, _ = routes()
    _call(router, "POST", BASE, _entry(idempotency_key="mv-1"))
    status, patched = _call(
        router,
        "PATCH",
        f"{BASE}/status-report",
        {"expected_revision": 1, "scope": PROJECT_SCOPE, "project_id": "p2", "entry_name": "elsewhere"},
    )
    assert status == 200, patched
    assert patched["scope"] == GLOBAL_SCOPE and patched["project_id"] == ""
    assert patched["entry_name"] == "status-report"


def test_write_requests_do_not_trust_a_tenant_or_actor_claimed_by_the_body() -> None:
    router, _ = routes()
    status, created = _call(
        router, "POST", BASE, _entry(tenant_id="t2", scope="project", project_id="p9", idempotency_key="spoof-1")
    )
    assert status == 200, created
    assert created["tenant_id"] == "t1" and created["scope"] == GLOBAL_SCOPE and created["project_id"] == ""


def test_unroutable_paths_in_the_namespace_fall_through_to_the_next_handler() -> None:
    router, _ = routes()
    _call(router, "POST", BASE, _entry(idempotency_key="fall-1"))
    # A third segment that is neither "resolve" nor "history" belongs to no handler here.
    status, body = _call(router, "GET", f"{BASE}/status-report/nothing")
    assert status == 404 and body["code"] == "ROUTE_NOT_FOUND", body
    status, body = _call(router, "POST", f"{BASE}/status-report", _entry(idempotency_key="fall-2"))
    assert status == 404 and body["code"] == "ROUTE_NOT_FOUND", body
