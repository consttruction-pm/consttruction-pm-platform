"""Task #23: a project id that is already taken must answer 409, not 503.

The project id is supplied by the client (`http/project_lifecycle_routes.py:11862`
reads `payload["project_id"]`), and the only thing that stops a reuse is the store's
primary key. The two repositories disagreed about what that means:

* the preview repository checked first and raised `ValueError("PROJECT_ALREADY_EXISTS")`
  (`preview/storage.py:1559-1560`), which reached the route-wide ValueError handler and was
  reported as a malformed request - a 400;
* the PostgreSQL repository had no check at all (`postgres_project_lifecycle.py`), so the
  driver raised a unique violation that is not a `ValueError`, the request escaped
  `handle()`, and the runtime boundary answered its transport-level 503
  `{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}`
  (`deployment/production_runtime.py:2938-2961`) - the same bytes a database outage
  produces, on a non-idempotent POST, for what is simply a code the tenant already used.
  A caller cannot tell the two apart, and neither answer says the id is taken.

Help's New Project window treats the code as user-entered data that must be unique
(G57530-01 ch.12, the project id field), and the platform already has the right shape for
this class of answer: a taken name is a 409 (`deployment/production_web.py:714` for
`USERNAME_TAKEN`, `global_change_definition_api.py:244` for a taken global-change name).
So the id collision becomes the same kind of refusal everywhere: **409**, code
`PROJECT_ALREADY_EXISTS`, `retryable: false`, and nothing written.

The refusal is tenant-scoped on purpose: `project_exists` is keyed on
`(tenant_id, project_id)`, so one tenant's id tells another tenant nothing - the second
tenant simply owns a different project with the same code, exactly as it did before.

Nothing else about the create path moved. Every labelled lifecycle refusal still travels
to the handler that already answered it (`PROJECT_NAME_REQUIRED`, `PROJECT_ID_REQUIRED`,
the id-length ceiling), and any other `ValueError` still gets the route-wide answer it had.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import ProjectLifecycleService
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.identity_session import (
    IdentitySessionRepository,
    IdentityService,
    SQLiteIdentityStore,
)
from construction_pm.postgres_project_lifecycle import PostgresProjectRepository
from construction_pm.preview.runtime import (
    PreviewProjectInitializer,
    PreviewRepositories,
    open_preview_runtime,
)
from construction_pm.preview.storage import PreviewProjectRepository

CSRF_SECRET = "d" * 32
PASSWORD = "Create-Pass-2026-12"
NOW = datetime(2026, 12, 31, 8, 0, tzinfo=timezone.utc)


class _Clock:
    def now(self) -> datetime:
        return NOW


class _World:
    """The real preview composition, the production session adapter and the real routes."""

    def __init__(self, database: Path) -> None:
        self.preview = open_preview_runtime(database, reset=True)
        self.connection = self.preview.connection
        store = SQLiteIdentityStore(self.connection)
        store.initialize()
        self.identity = IdentityService(store, csrf_secret=CSRF_SECRET, now=lambda: NOW)
        repositories = PreviewRepositories.create(self.connection)
        projects = PreviewProjectRepository(
            self.preview.store,
            initializer=PreviewProjectInitializer(repositories),
            # A new project belongs to its creator alone, which is the hosted rule.
            member_user_ids=(),
        )
        self.service = ProjectLifecycleService(
            IdentitySessionRepository(self.identity),
            projects,
            default_project_policy(),
        )
        self.routes = ProjectLifecycleHttpRoutes(
            ProjectLifecycleAPI(self.service), clock=_Clock()
        )
        self.tokens: dict[str, str] = {}

    def signup(self, username: str) -> str:
        token = self.identity.register(
            username, PASSWORD, display_name=username.title()
        ).token
        self.tokens[username] = token
        return token

    def create(self, username: str, project_id: str, name: str = "Tower"):
        return self.routes.handle(
            "POST",
            "/api/projects",
            cookies={"cp_session": self.tokens[username]},
            body=json.dumps({"project_id": project_id, "name": name}).encode(),
        )

    def listed(self, username: str) -> list[str]:
        status, _, body = self.routes.handle(
            "GET", "/api/projects", cookies={"cp_session": self.tokens[username]}
        )
        assert status == 200, body
        return [row["project_id"] for row in json.loads(body)["projects"]]

    def close(self) -> None:
        self.preview.close()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    built = _World(tmp_path_factory.mktemp("dup-id") / "dup.sqlite3")
    try:
        yield built
    finally:
        built.close()


# ------------------------------------------------------------------- over HTTP


def test_a_reused_project_id_answers_409_and_writes_nothing(world) -> None:
    """The whole unit in one walk: create, then the same id again."""

    world.signup("dup.owner")
    status, _, body = world.create("dup.owner", "DUP-001", "First naming")
    assert status == 201, body

    status, headers, body = world.create("dup.owner", "DUP-001", "Second naming")
    assert status == 409, body
    assert headers["Content-Type"].startswith("application/json")
    refusal = json.loads(body)
    assert refusal["code"] == "PROJECT_ALREADY_EXISTS"
    # The answer a client can act on: the project exists, retrying cannot help.
    assert refusal["retryable"] is False
    assert refusal["available_actions"] == []
    assert refusal["message_key"] == "error.project.already_exists"
    # The message body never carries the request's prose, and the first project is
    # untouched by the attempt that was refused.
    assert "Second naming" not in body.decode("utf-8")
    assert world.listed("dup.owner") == ["DUP-001"]

    status, _, body = world.routes.handle(
        "GET", "/api/projects/DUP-001", cookies={"cp_session": world.tokens["dup.owner"]}
    )
    assert status == 200, body
    assert json.loads(body)["project"]["name"] == "First naming"


def test_a_different_personal_space_may_use_the_same_code(world) -> None:
    """Tenant scoping: another tenant's code is neither a block nor a leak."""

    world.signup("dup.other")
    status, _, body = world.create("dup.other", "DUP-001", "Someone else's tower")
    assert status == 201, body
    assert world.listed("dup.other") == ["DUP-001"]
    # The first owner still sees only its own project, under its own name.
    assert world.listed("dup.owner") == ["DUP-001"]
    first_session = world.identity.resolve(world.tokens["dup.owner"])
    second_session = world.identity.resolve(world.tokens["dup.other"])
    assert first_session.tenant_id != second_session.tenant_id


def test_other_create_refusals_keep_their_own_answers(world) -> None:
    """The new catch is narrow: a labelled lifecycle refusal is not a conflict."""

    world.signup("dup.naming")
    status, _, body = world.routes.handle(
        "POST",
        "/api/projects",
        cookies={"cp_session": world.tokens["dup.naming"]},
        body=json.dumps({"project_id": "DUP-777", "name": "   "}).encode(),
    )
    assert status == 400, body
    assert json.loads(body)["code"] == "PROJECT_NAME_REQUIRED"

    status, _, body = world.routes.handle(
        "POST",
        "/api/projects",
        cookies={"cp_session": world.tokens["dup.naming"]},
        body=b"[]",
    )
    assert status == 400, body
    assert json.loads(body)["code"] == "PROJECT_REQUEST_INVALID"
    assert world.listed("dup.naming") == []


# ---------------------------------------------------------------- the two stores


def test_the_preview_repository_refuses_with_the_labelled_code(world) -> None:
    """Both repositories raise the same fact, which is what the route maps once."""

    from construction_pm.preview.storage import PREVIEW_TENANT_ID

    repository = world.service._projects
    repository.create_for_user(
        PREVIEW_TENANT_ID, "store-author", "STORE-001", "Store project"
    )
    with pytest.raises(ValueError) as raised:
        repository.create_for_user(
            PREVIEW_TENANT_ID, "store-author", "STORE-001", "Store project again"
        )
    assert raised.value.args[0] == "PROJECT_ALREADY_EXISTS"


class _RecordingConnection:
    """A driver double that only answers the tenant-scoped existence read.

    The PostgreSQL legs of this unit are decided against the real driver in
    ``tests/integration/test_production_login_postgres_live.py``; what is pinned here is
    that the repository asks before it writes, and what it writes when the answer is no.
    """

    def __init__(self, rows: set[tuple[str, str]]) -> None:
        self.rows = rows
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params: tuple = ()):
        self.calls.append((sql, tuple(params)))
        if sql.strip().upper().startswith("SELECT"):
            tenant_id, project_id = params[0], params[1]
            if (tenant_id, project_id) in self.rows:
                return _Result([(1,)])
            return _Result([])
        return _Result([])


class _Result:
    def __init__(self, rows: list[tuple]) -> None:
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def _create(repository, tenant_id: str, project_id: str):
    return repository.create_for_user(
        tenant_id, "user-1", project_id, "Name", description="", start_date=None
    )


def test_the_postgres_repository_refuses_before_it_inserts() -> None:
    connection = _RecordingConnection({("tenant-a", "P-1")})
    repository = PostgresProjectRepository(connection)

    with pytest.raises(ValueError) as raised:
        _create(repository, "tenant-a", "P-1")

    assert raised.value.args[0] == "PROJECT_ALREADY_EXISTS"
    statements = [sql.strip().upper()[:6] for sql, _ in connection.calls]
    # One read, and no INSERT: the request leaves the transaction as it found it, so the
    # client is never told a server fault happened while a row was half-written.
    assert statements == ["SELECT"], statements
    assert ("tenant-a", "P-1") in [params for _, params in connection.calls]


def test_the_postgres_refusal_is_scoped_to_the_callers_tenant() -> None:
    connection = _RecordingConnection({("tenant-b", "P-1")})
    repository = PostgresProjectRepository(connection)

    created = _create(repository, "tenant-a", "P-1")

    assert created.project_id == "P-1"
    assert created.tenant_id == "tenant-a"
    statements = [sql.strip().upper()[:6] for sql, _ in connection.calls]
    assert statements[0] == "SELECT"
    assert "INSERT" in "".join(statements)
