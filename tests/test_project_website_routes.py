"""The Project Web Site Publisher HTTP boundary: reads, writes, files and the privilege box."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.project_website_routes import (
    PROJECT_WEBSITE_NAMESPACE,
    SESSION_COOKIE,
    ProjectWebsiteHttpRoutes,
    _action_for,
    _parse_scope,
    _status_for,
)
from construction_pm.privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    _V26_PAGES,
    route_privilege,
)
from construction_pm.project_website import (
    P6_PROJECT_WEBSITE_CONTRACT,
    WEBSITE_PRIVILEGE,
    InMemoryProjectWebsiteRegister,
    ProjectWebsiteService,
    WebsiteActivity,
    WebsiteSnapshot,
    WebsiteWbs,
)

SCOPE_TENANT = "T1"
BASE = "/api/projects/P1/p6/project-websites"
FIXED_NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
PRIVILEGE = "project.publish_project_website"

SNAPSHOT = WebsiteSnapshot(
    project_id="P1",
    project_name="Riverside",
    wbs=(WebsiteWbs("W1", "1", "Civil", None, 1, "planned"),),
    activities=(WebsiteActivity("A100", "Pour deck", wbs_id="W1", status="Not Started"),),
)


class Clock:
    def now(self) -> datetime:
        return FIXED_NOW


class RecordingAudit:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, **row: Any) -> None:
        self.rows.append(row)

    def actions(self) -> list[str]:
        return [str(row["action"]) for row in self.rows]


class Gateway:
    def __init__(
        self,
        *,
        roles: tuple[str, ...] = ("project_admin",),
        unknown_session: bool = False,
        no_project: bool = False,
        foreign_tenant: bool = False,
        list_projects_available: bool = True,
    ) -> None:
        self.roles = roles
        self.unknown_session = unknown_session
        self.no_project = no_project
        self.foreign_tenant = foreign_tenant
        self.list_projects_available = list_projects_available

    def get_session(self, session_id: str, *, now: datetime) -> Any:
        if self.unknown_session:
            raise SessionError("expired")
        return type(
            "S",
            (),
            {"user_id": "u1", "tenant_id": SCOPE_TENANT, "roles": frozenset(self.roles)},
        )()

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any:
        if self.no_project:
            raise ProjectLifecycleError("not a member")

        class Context:
            revision = 4
            tenant_id = SCOPE_TENANT

            def __init__(self, project_id: str, *, auth_tenant: str) -> None:
                self.project_id = project_id
                self.auth_tenant = auth_tenant

            def authorization_context(self, roles: Any) -> AuthorizationContext:
                return AuthorizationContext(
                    tenant_id=self.auth_tenant,
                    project_id=self.project_id,
                    user_id="u1",
                    roles=frozenset(roles),
                )

        return type(
            "R",
            (),
            {
                "context": Context(
                    project_id,
                    auth_tenant="tenant-2" if self.foreign_tenant else SCOPE_TENANT,
                )
            },
        )()

    if True:  # keep list_projects optional per instance
        def list_projects(self, session_id: str, *, now: datetime) -> Any:
            if not self.list_projects_available:
                raise ProjectLifecycleError("unavailable")
            summary = type(
                "Summary", (), {"project_id": "P1", "name": "Riverside Pump Station"}
            )()
            return type("Listing", (), {"projects": (summary,)})()


class AdministrationApi:
    def __init__(
        self, *, module_allowed: bool = True, decision: GateDecision | None = None
    ) -> None:
        self.module_allowed = module_allowed
        self.decision = decision
        self.route_keys: list[Any] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> GateDecision:
        return GateDecision(
            allowed=self.module_allowed,
            reason="module-on" if self.module_allowed else "module-off",
        )

    def mutation_gate(self, auth: Any, *, route: Any) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.decision is None:
            return GateDecision(allowed=True, reason="profile-allowed", route=route)
        if self.decision.route is not None:
            return self.decision
        return replace(self.decision, route=route)


def build(
    *,
    gateway: Gateway | None = None,
    administration: AdministrationApi | None = None,
) -> tuple[ProjectWebsiteHttpRoutes, RecordingAudit, InMemoryProjectWebsiteRegister, Gateway]:
    register = InMemoryProjectWebsiteRegister()
    audit = RecordingAudit()
    session = gateway or Gateway()
    routes = ProjectWebsiteHttpRoutes(
        service=ProjectWebsiteService(
            register, lambda context, auth: SNAPSHOT, clock=Clock().now
        ),
        sessions=session,
        administration_api=administration if administration is not None else AdministrationApi(),
        audit_recorder=audit,
        clock=Clock(),
    )
    return routes, audit, register, session


def call(
    routes: ProjectWebsiteHttpRoutes,
    method: str,
    path: str,
    *,
    body: Any = None,
    cookie: bool = True,
) -> tuple[int, dict[str, str], Any]:
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    result = routes.handle(
        method,
        path,
        cookies={SESSION_COOKIE: "s1"} if cookie else {},
        body=payload,
    )
    assert result is not None
    status, headers, raw = result
    if headers.get("Content-Type", "").startswith("application/json"):
        return status, headers, json.loads(raw.decode("utf-8"))
    return status, headers, raw.decode("utf-8")


def publish_payload(**overrides: Any) -> dict[str, Any]:
    payload = {"name": "Riverside Web Site", "description": "Snapshot", "directory": "riverside"}
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------------- routing helpers


def test_parse_scope_owns_only_the_project_namespace() -> None:
    assert _parse_scope(BASE) == ("P1", [])
    assert _parse_scope(BASE + "/ws-1/files/index.html") == (
        "P1",
        ["ws-1", "files", "index.html"],
    )
    assert _parse_scope("/api/projects//p6/project-websites") is None
    assert _parse_scope("/api/projects/P1/p6/job-services") is None
    assert _parse_scope("/api/enterprise/P1/p6/project-websites") is None


def test_action_table_maps_every_documented_route() -> None:
    assert _action_for(verb="POST", tail=[]) == "publish"
    assert _action_for(verb="POST", tail=["schemes"]) == "scheme_save"
    assert _action_for(verb="DELETE", tail=["schemes", "ocean"]) == "scheme_delete"
    assert _action_for(verb="PATCH", tail=["ws-1"]) == "update"
    assert _action_for(verb="DELETE", tail=["ws-1"]) == "delete"
    assert _action_for(verb="DELETE", tail=[]) is None
    assert _action_for(verb="POST", tail=["catalogue"]) is None


def test_status_and_privilege_citations() -> None:
    assert _status_for("WEBSITE_NOT_FOUND") == 404
    assert _status_for("WEBSITE_FILE_NOT_FOUND") == 404
    assert _status_for("WEBSITE_SCHEME_NOT_FOUND") == 404
    assert _status_for("WEBSITE_DIRECTORY_NOT_EMPTY") == 409
    assert _status_for("WEBSITE_STALE_REVISION") == 409
    assert _status_for("WEBSITE_SCHEME_DEFAULT_REQUIRED") == 409
    assert _status_for("INVALID_WEBSITE_NAME") == 400
    assert _status_for("WEBSITE_FIELD_UNKNOWN") == 400
    assert _V26_PAGES[PRIVILEGE] == 491
    for verb in ("POST", "PUT", "PATCH", "DELETE"):
        route = route_privilege(verb, BASE, project_id="P1")
        assert route is not None and route.key == PRIVILEGE
        assert route.help_page == 71
        assert route.v26_page == 491
    assert route_privilege("GET", BASE, project_id="P1") is None
    assert PROJECT_WEBSITE_NAMESPACE == "project-websites"


# --------------------------------------------------------------------------- auth and gates


def test_unauthenticated_and_foreign_scope_requests_are_refused() -> None:
    routes, _, _, _ = build()
    assert call(routes, "GET", BASE, cookie=False)[0] == 401
    unknown, _, _, _ = build(gateway=Gateway(unknown_session=True))
    assert call(unknown, "GET", BASE)[0] == 401
    no_project, _, _, _ = build(gateway=Gateway(no_project=True))
    assert call(no_project, "GET", BASE)[0] == 403
    foreign, _, _, _ = build(gateway=Gateway(foreign_tenant=True))
    status, _, body = call(foreign, "GET", BASE)
    assert status == 403 and body["code"] == "CROSS_SCOPE_ACCESS"
    reader, _, _, _ = build(gateway=Gateway(roles=()))
    status, _, body = call(reader, "GET", BASE)
    assert status == 403 and body["code"] == "AUTHORIZATION_DENIED"


def test_module_gate_runs_before_the_register() -> None:
    administration = AdministrationApi(module_allowed=False)
    routes, audit, _, _ = build(administration=administration)
    status, _, body = call(routes, "GET", BASE)
    assert status == 403 and body["code"] == MODULE_DENIED
    assert "module.denied" in audit.actions()
    assert body["details"]["module"] == ENGINEERING_MODULE


def test_write_asks_the_profile_matrix_for_the_publish_project_web_site_box() -> None:
    administration = AdministrationApi()
    routes, _, _, _ = build(administration=administration)
    status, _, body = call(routes, "POST", BASE, body=publish_payload())
    assert status == 201, body
    assert administration.route_keys == [PRIVILEGE]


def test_profile_denial_names_the_box_and_does_not_fall_through() -> None:
    denial = GateDecision(allowed=False, reason="profile-denied")
    administration = AdministrationApi(decision=denial)
    routes, audit, register, _ = build(administration=administration)
    status, _, body = call(routes, "POST", BASE, body=publish_payload())
    assert status == 403
    assert body["code"] == PRIVILEGE_DENIED
    assert body["details"]["privilege"] == PRIVILEGE
    assert body["details"]["v26_page"] == 491
    assert register.list_sites("T1", "P1") == ()
    assert "privilege.denied" in audit.actions()


def test_non_profile_denial_answers_the_write_refusal() -> None:
    administration = AdministrationApi(decision=GateDecision(allowed=False, reason="role"))
    routes, audit, _, _ = build(administration=administration)
    status, _, body = call(routes, "POST", BASE, body=publish_payload())
    assert status == 403 and body["code"] == "WEBSITE_WRITE_REFUSED"
    assert "project_website.denied" in audit.actions()


# --------------------------------------------------------------------------- reads and publishing


def test_list_returns_the_vocabulary_and_schemes() -> None:
    routes, _, _, _ = build()
    status, _, body = call(routes, "GET", BASE)
    assert status == 200
    assert body["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
    assert body["websites"] == []
    assert body["privilege"] == WEBSITE_PRIVILEGE
    assert [topic["value"] for topic in body["topics"]] == [
        "general",
        "status",
        "dates",
        "codes",
        "resources",
    ]
    assert body["fonts"] == ["sans", "serif", "monospace"]
    assert [(s["scheme_id"], s["name"]) for s in body["schemes"]] == [("default", "Default")]
    catalogue = call(routes, "GET", BASE + "/catalogue")[2]
    assert catalogue["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
    schemes = call(routes, "GET", BASE + "/schemes")[2]
    assert schemes["schemes"][0]["scheme_id"] == "default"


def test_publish_then_fetch_the_rendered_site_and_delete_only_that_one() -> None:
    routes, audit, _, _ = build()
    status, _, body = call(routes, "POST", BASE, body=publish_payload())
    assert status == 201, body
    assert body["replaced"] is False
    website = body["website"]
    assert website["page_count"] >= 8
    wid = website["website_id"]
    assert audit.rows[-1]["action"] == "project_website.publish"
    assert audit.rows[-1]["entity_id"] == wid

    listed = call(routes, "GET", BASE)[2]["websites"]
    assert [row["website_id"] for row in listed] == [wid]
    detail = call(routes, "GET", f"{BASE}/{wid}")[2]
    assert "index.html" in detail["files"]

    status, headers, html = call(routes, "GET", f"{BASE}/{wid}/files/index.html")
    assert status == 200
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "Riverside Web Site" in html
    activities_html = call(routes, "GET", f"{BASE}/{wid}/files/activities.html")[2]
    assert "Pour deck" in activities_html

    # A conflicting directory answers 409 with the existing id, then overwrite replaces.
    status, _, conflict = call(routes, "POST", BASE, body=publish_payload(description="again"))
    assert status == 409 and conflict["code"] == "WEBSITE_DIRECTORY_NOT_EMPTY"
    assert conflict["details"]["website_id"] == wid
    status, _, replaced = call(
        routes, "POST", BASE, body=publish_payload(description="again", overwrite=True)
    )
    assert status == 200 and replaced["replaced"] is True
    assert replaced["website"]["revision"] == 2

    # PATCH is revisioned.
    status, _, stale = call(routes, "PATCH", f"{BASE}/{wid}", body={"description": "x", "revision": 1})
    assert status == 409 and stale["code"] == "WEBSITE_STALE_REVISION"
    status, _, updated = call(
        routes,
        "PATCH",
        f"{BASE}/{wid}",
        body={"description": "edited", "topics": ["status"], "revision": 2},
    )
    assert status == 200 and updated["website"]["revision"] == 3
    html = call(routes, "GET", f"{BASE}/{wid}/files/activities/A100.html")[2]
    assert 'data-topic="status"' in html and 'data-topic="general"' not in html

    # A second site, then delete removes only the first.
    second = call(routes, "POST", BASE, body=publish_payload(directory="second"))[2]["website"]
    deleted = call(routes, "DELETE", f"{BASE}/{wid}")
    assert deleted[0] == 200 and deleted[2]["deleted"] == wid
    remaining = [row["website_id"] for row in call(routes, "GET", BASE)[2]["websites"]]
    assert remaining == [second["website_id"]]
    assert call(routes, "GET", f"{BASE}/{wid}")[0] == 404
    assert call(routes, "GET", f"{BASE}/{wid}/files/index.html")[0] == 404
    assert call(routes, "GET", f"{BASE}/{second['website_id']}/files/index.html")[0] == 200


def test_scheme_save_replace_and_delete_routes() -> None:
    routes, audit, _, _ = build()
    status, _, created = call(
        routes,
        "POST",
        BASE + "/schemes",
        body={
            "name": "Ocean",
            "splash_text": "Welcome",
            "accent_color": "#004466",
            "background_color": "#ffffff",
            "font_family": "serif",
        },
    )
    assert status == 201 and created["created"] is True
    status, _, replaced = call(
        routes,
        "POST",
        BASE + "/schemes",
        body={"name": "ocean", "splash_text": "Again"},
    )
    assert status == 200 and replaced["created"] is False
    assert replaced["scheme"]["scheme_id"] == "ocean"
    assert audit.rows[-1]["action"] == "project_website.scheme_save"
    status, _, refused = call(routes, "DELETE", BASE + "/schemes/default")
    assert status == 409 and refused["code"] == "WEBSITE_SCHEME_DEFAULT_REQUIRED"
    status, _, deleted = call(routes, "DELETE", BASE + "/schemes/ocean")
    assert status == 200 and deleted["deleted"] == "ocean"
    assert call(routes, "DELETE", BASE + "/schemes/ocean")[0] == 404


def test_the_listing_carries_the_display_properties_inventory() -> None:
    routes, _, _, _ = build()
    listing = call(routes, "GET", BASE)[2]
    catalogue = call(routes, "GET", BASE + "/catalogue")[2]
    assert listing["scheme_tabs"] == catalogue["scheme_tabs"] == [
        {"value": "splash", "label": "Splash"},
        {"value": "main", "label": "Main Form"},
    ]
    assert [entry["value"] for entry in listing["scheme_elements"]] == [
        "site-name",
        "splash-text",
        "description",
        "navigation",
        "page-heading",
        "table-heading",
        "body-text",
    ]
    assert [entry["tab"] for entry in listing["scheme_elements"]] == [
        "splash",
        "splash",
        "splash",
        "main",
        "main",
        "main",
        "main",
    ]
    assert all(entry["selectors"] for entry in listing["scheme_elements"])
    assert all(
        entry["fields"] == ["color", "format_color", "x", "y", "font", "size", "bold", "italic"]
        for entry in listing["scheme_elements"]
    )
    assert listing["element_limits"] == catalogue["element_limits"]


def test_elements_survive_the_scheme_route_and_reach_the_served_page() -> None:
    routes, _, _, _ = build()
    status, _, saved = call(
        routes,
        "POST",
        BASE + "/schemes",
        body={
            "name": "Ocean",
            "elements": {"page-heading": {"format_color": "#FFCC00", "size": 30}, "site-name": {"x": 8, "y": -2}},
        },
    )
    assert status == 201
    assert list(saved["scheme"]["elements"]) == ["site-name", "page-heading"]
    assert saved["scheme"]["elements"]["page-heading"]["format_color"] == "#ffcc00"
    website = call(routes, "POST", BASE, body=publish_payload(scheme_id="ocean"))[2]["website"]
    html = call(routes, "GET", f"{BASE}/{website['website_id']}/files/index.html")[2]
    assert "/* scheme-element page-heading */ main h2{color:#ffcc00;font-size:30px}" in html
    assert "/* scheme-element site-name */ header.splash h1{position:relative;left:8px;top:-2px}" in html
    # The write response is not the record; a reload of the schemes route has to answer the same styles.
    reloaded = call(routes, "GET", BASE + "/schemes")[2]["schemes"]
    assert [row["scheme_id"] for row in reloaded] == ["default", "ocean"]
    assert reloaded[1]["elements"]["site-name"] == saved["scheme"]["elements"]["site-name"]
    status, _, refused = call(
        routes, "POST", BASE + "/schemes", body={"name": "Bad", "elements": {"logo": {"size": 10}}}
    )
    assert status == 400 and refused["code"] == "INVALID_WEBSITE_SCHEME_ELEMENT"
    assert refused["message_key"] == "error.project_website.scheme_element"
    assert refused["details"] == {"element": "logo"}


def test_refusals_keep_the_contract_envelope_and_codes() -> None:
    routes, _, _, _ = build()
    status, _, body = call(routes, "POST", BASE, body={"name": "", "directory": "x"})
    assert status == 400
    assert body["code"] == "INVALID_WEBSITE_NAME"
    assert body["message_key"] == "error.project_website.name"
    assert body["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
    raw = routes.handle("POST", BASE, cookies={SESSION_COOKIE: "s1"}, body=b"{not json")
    assert raw is not None and raw[0] == 400
    assert json.loads(raw[2].decode())["code"] == "WEBSITE_BODY_INVALID"
    status, _, body = call(routes, "GET", BASE + "/missing/files/index.html")
    assert status == 404 and body["code"] == "WEBSITE_NOT_FOUND"


def test_list_projects_failure_does_not_block_publishing() -> None:
    routes, _, _, _ = build(gateway=Gateway(list_projects_available=False))
    status, _, body = call(routes, "POST", BASE, body=publish_payload())
    assert status == 201, body
    html = call(routes, "GET", f"{BASE}/{body['website']['website_id']}/files/index.html")[2]
    assert "Riverside" in html
