"""SC-41 / row 89: the register's project delete reaches the lifecycle service.

Help v26 answers the source-delete question outright - "Q. What happens to the
reflection when I delete the source project? A. The link is deleted from the source
project field in the reflection" (engineering-v26 pages.txt:15648-15649, printed
footer "Page 24 of 61") - and the profile box that permits the command is "Delete
Projects option … delete, cut, and paste projects within the EPS node"
(pages.txt:26363, printed "Page 34 of 49", PDF p.488). ``tests/test_scenario_source_links.py``
pinned that behaviour at the service since SC-40; these pins cover the HTTP half that
makes it reachable, and every refusal is checked against the project *still being there*,
because a delete that reports a refusal while having removed the row is the failure this
family exists to prevent.

The composition is the one ``tests/test_project_lifecycle_http_routes.py`` uses for every
other project-row verb, so the request travels the real dispatch and the real error map.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes

from test_project_lifecycle_http_routes import CostAccounts, Projects, Sessions

NOW = datetime(2026, 9, 30, tzinfo=timezone.utc)
COOKIES = {"cp_session": "s1"}


class DeletableProjects(Projects):
    """The same fake register, with the repository half of DEC-023 wired.

    ``PreviewProjectRepository.delete_for_user`` answers a table-to-row-count mapping;
    the fake keeps that shape so the route's ``removed`` detail is asserted against the
    real contract rather than an invented one.
    """

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple[str, str, str]] = []

    def delete_for_user(self, tenant_id, user_id, project_id):
        self.calls.append((tenant_id, user_id, project_id))
        if self.items.pop(project_id, None) is None:
            raise AssertionError(f"fake register lost {project_id} before the delete")
        return {"preview_project": 1, "preview_activity": 7}


class RecordingAudit:
    """Stands in for the central audit recorder and keeps what it was handed."""

    def __init__(self) -> None:
        self.rows: list[dict[str, object]] = []

    def record(self, **kwargs) -> None:
        self.rows.append(kwargs)


def delete_routes(*, roles=frozenset({"project_admin"}), deletable=True):
    """One composed handler, mirroring ``routes()`` in the sibling suite."""

    projects = DeletableProjects() if deletable else Projects()
    audit = RecordingAudit()
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(
        Sessions(session), projects, default_project_policy(),
        cost_accounts=CostAccounts(),
    )
    handler = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        central_audit_recorder=audit,
    )
    return handler, projects, audit


def delete(handler, project_id="p1", *, cookies=COOKIES):
    """The route's answer as a parsed envelope, which is what the client reads."""

    status, _, raw = handler.handle("DELETE", f"/api/projects/{project_id}", cookies=cookies)
    return status, json.loads(raw) if raw else {}


def test_delete_removes_the_project_and_audits_what_it_removed():
    handler, projects, audit = delete_routes()

    status, payload = delete(handler)
    assert status == 200, payload
    assert payload["deleted"] is True
    assert payload["result"]["project_id"] == "p1"
    assert payload["result"]["removed"] == {"preview_project": 1, "preview_activity": 7}

    # The repository call is the authorized one: tenant and account come from the
    # session, never from the request.
    assert projects.calls == [("t1", "u1", "p1")]
    assert "p1" not in projects.items

    # Gone from the register and unreadable by id, which is what the browser sees next.
    listed_status, _, listed_raw = handler.handle("GET", "/api/projects", cookies=COOKIES)
    assert listed_status == 200
    assert json.loads(listed_raw)["projects"] == []
    assert delete(handler)[1]["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"

    assert [row["action"] for row in audit.rows] == ["project.delete"]
    row = audit.rows[0]
    assert row["entity_kind"] == "project"
    assert row["entity_id"] == "p1"
    assert row["actor_user_id"] == "u1"
    assert row["detail"] == {
        "project_id": "p1",
        "removed": {"preview_project": 1, "preview_activity": 7},
    }


def test_a_shared_reference_project_is_refused_and_stays_present():
    """p.68's box cannot delete what the product keeps read-only for every account."""

    handler, projects, audit = delete_routes()

    status, payload = delete(handler, "CUBI-DAM-001")
    assert status == 403, payload
    assert payload["code"] == "PROJECT_SHARED_REFERENCE_READ_ONLY"
    assert payload["message_key"] == "error.authorization.denied"
    assert payload["retryable"] is False
    assert "CUBI-DAM-001" in projects.shared_items
    assert "p1" in projects.items
    assert projects.calls == []
    # A refusal emits no delete audit row: the trail records what happened.
    assert audit.rows == []


def test_an_unknown_project_is_refused_and_nothing_was_removed():
    handler, projects, audit = delete_routes()

    status, payload = delete(handler, "CUBI-NO-SUCH")
    assert status == 403, payload
    assert payload["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    assert "p1" in projects.items
    assert projects.calls == []
    assert audit.rows == []


def test_an_account_without_project_admin_authority_is_refused():
    """The service asks for project-admin authority before it reaches the store.

    A planner is a member of the row, so the project resolves and the coarse policy is
    what says no: the code names the missing permission rather than hiding the row,
    which is the distinction the register's refusal table records.
    """

    handler, projects, audit = delete_routes(roles=frozenset({"planner"}))

    status, payload = delete(handler)
    assert status == 403, payload
    assert payload["code"] == "AUTHORIZATION_PERMISSION_DENIED"
    assert payload["message_key"] == "error.authorization.denied"
    assert "p1" in projects.items
    assert projects.calls == []
    assert audit.rows == []


def test_a_repository_without_a_deletion_path_refuses_instead_of_half_deleting():
    """DEC-023's other half: say 503 rather than leave the project half-removed."""

    handler, projects, audit = delete_routes(deletable=False)

    status, payload = delete(handler)
    assert status == 503, payload
    assert payload["code"] == "PROJECT_DELETE_UNAVAILABLE"
    assert payload["message_key"] == "error.resource.unavailable"
    assert payload["retryable"] is True
    assert "p1" in projects.items
    assert audit.rows == []


def test_the_route_needs_a_session():
    handler, projects, _ = delete_routes()

    status, payload = delete(handler, cookies={})
    assert status == 401, payload
    assert payload["code"] == "SESSION_REQUIRED"
    assert "p1" in projects.items


def test_a_deeper_delete_path_is_not_claimed_by_the_project_route():
    """Only the bare project row deletes a project; an activity delete keeps its own path."""

    handler, projects, audit = delete_routes()

    status, _, raw = handler.handle(
        "DELETE", "/api/projects/p1/p6/activities/A-100", cookies=COOKIES
    )
    assert status == 404, status
    assert json.loads(raw)["code"] == "ROUTE_NOT_FOUND"
    assert "p1" in projects.items
    assert projects.calls == []
    assert audit.rows == []
