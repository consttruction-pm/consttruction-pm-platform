"""BASE-001 — Project > Maintain Baselines > Delete, on the route, the three registers and both engines.

Help G57535-02, Ch. "Creating Baselines", engineering-v26 ``pages.txt:14921-14929`` (printed p.11 of
61): "Choose Project, Maintain Baselines. Select the baseline you want to delete, click Delete, then
click Yes." G57529-01 user-guide-v26 ``pages.txt:7958-7966`` (printed p.9 of 54) carries the same
procedure and the same note the whole file is organised around: "You cannot delete an active baseline.
An active baseline is any baseline marked as the primary, secondary, or tertiary baseline in the Assign
Baselines dialog box."

What each leg pins:

* the delete leaves all three registers the snapshot appears in — ``p6_baseline``,
  ``p6_baseline_activity`` (child rows first, because of the foreign key) and the
  ``project_baseline_rollup`` rows that cite it as ``source_id`` — and nothing else;
* Help's refusal answers from the live slot rather than from a flag, so a baseline that only the
  history register remembers deletes normally while a comparison role still holds it does not;
* the Project Baseline slot, which Help's sentence does not cover, refuses under its own code (the
  conservative path where the corpus is silent — see ``p6_baseline_delete.PROJECT_BASELINE_ROLE``);
* every gate the rest of the register uses is present: ``PROJECT_WRITE``, the scope pair, the
  ``expected_revision`` compare-and-set, the contract version, the payload allow-list;
* the audit row names what actually left, and the PostgreSQL twin issues the same three statements
  with ``%s`` binds, so a deployment cannot answer a delete differently from the parity harness.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    PostgresP6BaselineActivityRepository,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_activity_api import P6BaselineActivityAPI
from construction_pm.p6_baseline_api import P6BaselineAPI
from construction_pm.p6_baseline_assignment import (
    P6BaselineAssignmentService,
    SQLiteP6BaselineRoleAssignmentRepository,
)
from construction_pm.p6_baseline_assignment_api import P6BaselineAssignmentAPI
from construction_pm.p6_baseline_delete import (
    P6_BASELINE_DELETE_API_VERSION,
    P6BaselineDeleteAPI,
    P6BaselineDeleteError,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    P6BaselineApplicationService,
    PostgresP6BaselineRepository,
    SQLiteP6BaselineRepository,
)
from construction_pm.summarize_persistence import (
    ProjectSummaryError,
    SQLiteProjectSummaryStore,
)
from construction_pm.summarize_postgres import PostgresProjectSummaryStore

NOW = datetime(2026, 11, 3, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self) -> None:
        self.items = {
            "p1": ProjectSummary("p1", "t1", "Target Project", 2),
            "p2": ProjectSummary("p2", "t1", "Other Project", 2),
        }

    def list_for_user(self, tenant_id: str, user_id: str):
        return tuple(
            ProjectSummary(p.project_id, tenant_id, p.name, p.revision)
            for p in self.items.values()
        )

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        project = self.items.get(project_id)
        if project is None:
            return None
        return ProjectSummary(project.project_id, tenant_id, project.name, project.revision)


class Harness:
    """The four baseline registers on one SQLite connection, plus the delete the unit adds."""

    def __init__(
        self,
        roles=frozenset({"project_admin"}),
        *,
        with_delete_api: bool = True,
        with_summary_store: bool = True,
    ) -> None:
        session = AuthenticatedSession(
            "s1", "u1", "t1", roles, NOW + timedelta(hours=1)
        )
        service = ProjectLifecycleService(
            Sessions(session), Projects(), default_project_policy()
        )
        self.lifecycle = ProjectLifecycleAPI(service)
        self.connection = sqlite3.connect(":memory:")
        self.transactions = SQLiteTransactionManager(self.connection)
        self.baselines = SQLiteP6BaselineRepository(self.connection)
        self.baseline_activities = SQLiteP6BaselineActivityRepository(self.connection)
        self.assignments = SQLiteP6BaselineRoleAssignmentRepository(self.connection)
        self.summary_store: SQLiteProjectSummaryStore | None = None
        if with_summary_store:
            self.summary_store = SQLiteProjectSummaryStore(self.connection)
            self.summary_store.initialize()
        policy = default_project_policy()
        self.delete_api = (
            P6BaselineDeleteAPI(
                self.baselines,
                self.baseline_activities,
                self.assignments,
                policy,
                self.transactions,
                summary_store=self.summary_store,
            )
            if with_delete_api
            else None
        )
        self.routes = ProjectLifecycleHttpRoutes(
            self.lifecycle,
            clock=type("Clock", (), {"now": lambda self: NOW})(),
            p6_baseline_api=P6BaselineAPI(
                P6BaselineApplicationService(self.baselines, self.transactions),
                policy,
            ),
            p6_baseline_assignment_api=P6BaselineAssignmentAPI(
                P6BaselineAssignmentService(
                    repository=self.assignments,
                    baseline_repository=self.baselines,
                    baseline_activity_repository=self.baseline_activities,
                    transaction_manager=self.transactions,
                ),
                policy,
            ),
            p6_baseline_activity_api=P6BaselineActivityAPI(
                self.baseline_activities, self.baselines, policy
            ),
            p6_baseline_delete_api=self.delete_api,
        )

    def seed(self) -> None:
        target = BackendScope("t1", "p1", 2)
        self.baselines.upsert(
            P6Baseline(target, "B-1", "Approved Baseline", "PRIMARY", 2, "2026-11-01T09:00:00Z")
        )
        self.baselines.upsert(
            P6Baseline(target, "B-2", "Draft Baseline", "SECONDARY", 2, "2026-11-02T09:00:00Z")
        )
        self.baseline_activities.save_many(
            (
                P6BaselineActivity(
                    target, "B-1", "A", date(2026, 11, 2), date(2026, 11, 6),
                    Decimal("1000"), "USD", "W-1",
                ),
                P6BaselineActivity(
                    target, "B-1", "B", date(2026, 11, 9), date(2026, 11, 13),
                    Decimal("500"), "USD", "W-2",
                ),
            )
        )
        # One batch is one snapshot: ``_validated_batch`` refuses a mix.
        self.baseline_activities.save_many(
            (
                P6BaselineActivity(
                    target, "B-2", "A", date(2026, 11, 2), date(2026, 11, 4),
                    Decimal("700"), "USD", "W-1",
                ),
            )
        )

    def rollup(self, project_id: str, source_id: str, *wbs_ids: str) -> None:
        """Store one Summarize run's baseline half, so a delete has something to clear."""

        assert self.summary_store is not None
        self.summary_store.replace_rows(
            tenant_id="t1",
            project_id=project_id,
            rows=[{"wbs_id": wbs_id, "level": 1} for wbs_id in wbs_ids],
            summarized_at=NOW,
            baseline_rows=[
                {
                    "wbs_id": wbs_id,
                    "level": 1,
                    "baseline_activity_count": 1,
                    "baseline_budgeted_cost": "1000",
                    "currency": "USD",
                }
                for wbs_id in wbs_ids
            ],
            baseline_source_kind="BASELINE",
            baseline_source_id=source_id,
        )

    def request(self, method: str, path: str, payload: dict | bytes | None = None):
        if isinstance(payload, bytes):
            body = payload
        else:
            body = b"" if payload is None else json.dumps(payload).encode()
        return self.routes.handle(
            method, path, cookies={"cp_session": "s1"}, body=body
        )

    def delete(self, baseline_id: str, **payload: object):
        body = {"contract_version": P6_BASELINE_DELETE_API_VERSION, "expected_revision": 2}
        body.update(payload)
        return self.request("DELETE", f"/api/projects/p1/p6/baselines/{baseline_id}", body)

    def assign(self, baseline_id: str, role: str):
        return self.request(
            "POST",
            f"/api/projects/p1/p6/baselines/{baseline_id}/assign",
            {"role": role, "expected_revision": 2, "replace": False},
        )

    def stored_ids(self, project_id: str = "p1") -> list[str]:
        """Read the register itself, so a refusal test does not need the list route's permission."""

        return [
            item.baseline_id
            for item in self.baselines.list(BackendScope("t1", project_id, 2))
        ]

    def activity_ids(self, baseline_id: str) -> list[str]:
        status, _, raw = self.request(
            "GET", f"/api/projects/p1/p6/baselines/{baseline_id}/activities"
        )
        assert status == 200, (status, raw)
        return [item["activity_id"] for item in json.loads(raw)["activities"]]

    def rollup_source_ids(self, project_id: str = "p1") -> list[str | None]:
        assert self.summary_store is not None
        return [
            row["source_id"]
            for row in self.summary_store.list_baseline_rows(
                tenant_id="t1", project_id=project_id
            )
        ]


def test_delete_removes_the_snapshot_and_the_rows_only_it_authored():
    harness = Harness()
    harness.seed()
    harness.rollup("p1", "B-1", "W-1", "W-2")
    harness.rollup("p2", "B-1", "W-9")

    status, _, raw = harness.delete("B-1")
    assert status == 200, (status, raw)
    receipt = json.loads(raw)
    assert receipt["kind"] == "p6_baseline_deleted"
    assert receipt["contract_version"] == P6_BASELINE_DELETE_API_VERSION
    assert receipt["baseline_id"] == "B-1"
    assert receipt["name"] == "Approved Baseline"
    assert receipt["baseline_type"] == "PRIMARY"
    assert receipt["source_revision"] == 2
    assert receipt["activities_deleted"] == 2
    assert receipt["rollup_rows_cleared"] == 2

    # The registers the snapshot owned are empty; the ones it did not are untouched.
    assert harness.stored_ids() == ["B-2"]
    assert harness.activity_ids("B-2") == ["A"]
    # The windows cannot be read back, and not because the route answers an empty list: the parent
    # lookup is what the read path checks first, so the deleted snapshot is gone from the register.
    status, _, raw = harness.request(
        "GET", "/api/projects/p1/p6/baselines/B-1/activities"
    )
    assert status == 404, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_NOT_FOUND"
    assert harness.baseline_activities.list(BackendScope("t1", "p1", 2), "B-1") == ()
    assert harness.rollup_source_ids("p1") == []
    # The other project's row cites the same id and must survive: the delete is scope-bound, not
    # a sweep over every rollup that ever named the snapshot.
    assert harness.rollup_source_ids("p2") == ["B-1"]


def test_active_baseline_is_refused_and_stays_stored():
    harness = Harness()
    harness.seed()
    assert harness.assign("B-1", "PRIMARY")[0] == 200

    status, _, raw = harness.delete("B-1")
    assert status == 409, (status, raw)
    body = json.loads(raw)
    assert body["code"] == "BASELINE_ACTIVE_CANNOT_DELETE:PRIMARY"
    assert body["message_key"] == "error.p6.baseline.conflict"

    # Help's refusal is a refusal, not a partial delete: the snapshot and its windows all remain.
    assert harness.stored_ids() == ["B-1", "B-2"]
    assert harness.activity_ids("B-1") == ["A", "B"]


def test_each_comparison_role_refuses_under_its_own_name():
    for role in ("PRIMARY", "SECONDARY", "TERTIARY"):
        harness = Harness()
        harness.seed()
        assert harness.assign("B-1", role)[0] == 200
        status, _, raw = harness.delete("B-1")
        assert status == 409, (role, status, raw)
        assert json.loads(raw)["code"] == f"BASELINE_ACTIVE_CANNOT_DELETE:{role}"


def test_project_slot_refuses_under_a_distinct_code():
    """Help's "active" sentence names three roles; the fourth slot still blocks the delete.

    ``p6_baseline_role_assignment`` carries a real foreign key for every slot, so a Project Baseline
    cannot be removed either. The code says which gate refused, because the operator's next click
    differs: reassign the field, not pick another snapshot.
    """

    harness = Harness()
    harness.seed()
    assert harness.assign("B-1", "PROJECT")[0] == 200
    status, _, raw = harness.delete("B-1")
    assert status == 409, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_PROJECT_SLOT_IN_USE"
    assert harness.stored_ids() == ["B-1", "B-2"]


def test_history_of_a_replaced_slot_does_not_hold_the_delete():
    harness = Harness()
    harness.seed()
    assert harness.assign("B-1", "SECONDARY")[0] == 200
    assert harness.request(
        "POST",
        "/api/projects/p1/p6/baselines/B-2/assign",
        {"role": "SECONDARY", "expected_revision": 2, "replace": True},
    )[0] == 200

    status, _, raw = harness.delete("B-1")
    assert status == 200, (status, raw)

    # The audit register is never rewritten by a delete, so the slot's story still names the
    # snapshot that left — the difference between an unassign and a delete, readable afterwards.
    status, _, raw = harness.request(
        "GET", "/api/projects/p1/p6/baselines/roles/SECONDARY/history"
    )
    assert status == 200, (status, raw)
    # ``history`` reads ``ORDER BY history_sequence``, so the slot's story comes back oldest first.
    assert [row["baseline_id"] for row in json.loads(raw)["history"]] == ["B-1", "B-2"]


def test_replay_and_unknown_snapshot_answer_not_found():
    harness = Harness()
    harness.seed()
    assert harness.delete("B-1")[0] == 200

    status, _, raw = harness.delete("B-1")
    assert status == 404, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_NOT_FOUND"

    status, _, raw = harness.delete("B-99")
    assert status == 404, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_NOT_FOUND"
    assert harness.stored_ids() == ["B-2"]


def test_delete_is_guarded_by_the_project_revision():
    harness = Harness()
    harness.seed()

    status, _, raw = harness.delete("B-1", expected_revision=1)
    assert status == 409, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_DELETE_STALE_REVISION"

    for value in (None, "2", True, -1, 2.0):
        payload: dict[str, object] = {"contract_version": P6_BASELINE_DELETE_API_VERSION}
        if value is not None:
            payload["expected_revision"] = value
        status, _, raw = harness.request(
            "DELETE", "/api/projects/p1/p6/baselines/B-1", payload
        )
        assert status == 400, (value, status, raw)
        code = json.loads(raw)["code"]
        # A CAS value that is not a non-negative int is a malformed request; only a real number that
        # disagrees with the project answers as a conflict (the 409 case above).
        assert code == "BASELINE_DELETE_REVISION_INVALID", (value, raw)

    assert harness.stored_ids() == ["B-1", "B-2"]


def test_delete_body_is_an_allow_list_on_a_known_contract():
    harness = Harness()
    harness.seed()

    status, _, raw = harness.delete("B-1", name="Renamed")
    assert status == 400, (status, raw)
    assert json.loads(raw)["code"] == "P6_BASELINE_REQUEST_INVALID"

    status, _, raw = harness.delete("B-1", contract_version="p6-baseline-delete.v0")
    assert status == 400, (status, raw)
    assert json.loads(raw)["code"] == "BASELINE_DELETE_CONTRACT_VERSION_UNSUPPORTED"

    status, _, raw = harness.request("DELETE", "/api/projects/p1/p6/baselines/B-1", b"not json")
    assert status == 400, (status, raw)
    assert json.loads(raw)["code"] == "P6_BASELINE_REQUEST_INVALID"

    assert harness.stored_ids() == ["B-1", "B-2"]


def test_delete_needs_project_write_and_refuses_cross_scope_readers():
    harness = Harness(roles=frozenset({"project_viewer"}))
    harness.seed()
    status, _, raw = harness.delete("B-1")
    assert status == 403, (status, raw)
    assert harness.stored_ids() == ["B-1", "B-2"]


def test_delete_route_is_absent_without_the_api_and_does_not_claim_nested_paths():
    harness = Harness(with_delete_api=False)
    harness.seed()
    status, _, raw = harness.delete("B-1")
    assert status == 404, (status, raw)
    assert json.loads(raw)["code"] == "ROUTE_NOT_FOUND"

    # A nested snapshot path stays the other handler's problem: the grammar only takes one segment,
    # so "B-1/activities" cannot be read as a baseline id and answered 400.
    status, _, raw = harness.request(
        "DELETE", "/api/projects/p1/p6/baselines/B-1/activities"
    )
    assert json.loads(raw).get("code") != "P6_BASELINE_REQUEST_INVALID", (status, raw)


def test_delete_records_one_audit_row_naming_what_left():
    harness = Harness()
    harness.seed()
    harness.rollup("p1", "B-1", "W-1")
    audits = []

    class Recorder:
        def record(self, **kwargs):
            audits.append(kwargs)

    harness.routes._central_audit_recorder = Recorder()  # noqa: SLF001 - the recorder is optional

    assert harness.delete("B-1")[0] == 200
    assert len(audits) == 1
    entry = audits[0]
    assert entry["action"] == "baseline.delete"
    assert entry["entity_kind"] == "baseline"
    assert entry["entity_id"] == "B-1"
    assert entry["detail"]["activities_deleted"] == 2
    assert entry["detail"]["rollup_rows_cleared"] == 1


def test_api_without_a_summary_register_clears_nothing_and_still_deletes():
    """A deployment that never ran Summarize gets the same delete, with an honest zero.

    ``project_baseline_rollup`` is derived data the next run recreates; its absence is not a reason
    to refuse the command Help documents.
    """

    harness = Harness(with_summary_store=False)
    harness.seed()
    assert harness.delete_api is not None
    session = harness.lifecycle.open_project("s1", "p1", now=NOW)
    scope = BackendScope("t1", "p1", 2)
    auth = session.context.authorization_context(frozenset({"project_admin"}))

    result = harness.delete_api.delete(
        scope, "B-1", expected_revision=2, auth_context=auth
    )
    assert result["rollup_rows_cleared"] == 0
    assert result["activities_deleted"] == 2
    assert harness.baselines.get(scope, "B-1") is None


def test_delete_api_rejects_an_empty_snapshot_id_before_touching_a_register():
    harness = Harness()
    harness.seed()
    session = harness.lifecycle.open_project("s1", "p1", now=NOW)
    scope = BackendScope("t1", "p1", 2)
    auth = session.context.authorization_context(frozenset({"project_admin"}))
    assert harness.delete_api is not None

    with pytest.raises(P6BaselineDeleteError, match="BASELINE_DELETE_REQUEST_INVALID"):
        harness.delete_api.delete(
            scope, "   ", expected_revision=2, auth_context=auth
        )
    assert harness.baselines.get(scope, "B-1") is not None

    # The scope pair has to agree with the session, the same rule every other baseline route checks.
    with pytest.raises(Exception, match="CROSS_SCOPE_ACCESS"):
        harness.delete_api.delete(
            BackendScope("t2", "p1", 2), "B-1", expected_revision=2, auth_context=auth
        )


def test_repository_delete_is_scope_bound_and_reports_nothing_for_a_missing_row():
    harness = Harness()
    harness.seed()
    scope = BackendScope("t1", "p1", 2)
    other = BackendScope("t1", "p2", 2)

    assert harness.baselines.delete(scope, "B-99") is False
    assert harness.baseline_activities.delete_baseline(scope, "B-99") == 0
    # A scope the row does not live in cannot delete it, even with the right id.
    assert harness.baselines.delete(other, "B-1") is False
    assert harness.baselines.get(scope, "B-1") is not None
    assert harness.baseline_activities.delete_baseline(scope, "B-1") == 2
    assert harness.baseline_activities.list(scope, "B-1") == ()
    assert harness.baselines.delete(scope, "B-1") is True
    assert harness.baselines.get(scope, "B-1") is None


def test_sqlite_store_refuses_a_rollup_delete_that_names_no_source():
    harness = Harness()
    harness.seed()
    harness.rollup("p1", "B-1", "W-1")
    assert harness.summary_store is not None

    with pytest.raises(ProjectSummaryError, match="BASELINE_ROLLUP_SOURCE_INVALID"):
        harness.summary_store.clear_baseline_rows(
            tenant_id="t1", project_id="p1", source_id="  "
        )
    with pytest.raises(ProjectSummaryError):
        harness.summary_store.clear_baseline_rows(
            tenant_id="", project_id="p1", source_id="B-1"
        )
    assert harness.rollup_source_ids("p1") == ["B-1"]
    # An id nobody stored clears zero rows rather than the whole register.
    assert (
        harness.summary_store.clear_baseline_rows(
            tenant_id="t1", project_id="p1", source_id="B-7"
        )
        == 0
    )
    assert harness.rollup_source_ids("p1") == ["B-1"]


class RecordingCursor:
    def __init__(self, rows=(), rowcount=0) -> None:
        self._rows = tuple(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class RecordingConnection:
    """The three PostgreSQL statements the delete issues, captured without a server.

    ``psycopg`` connections have no ``executescript`` and bind ``%s``; a fake that only records lets
    this leg run in the parity suite instead of skipping on a host with no DSN. ``scripted`` is one
    entry per ``execute``: ``(rows, rowcount)``, and an ``execute`` past the end answers an empty set.
    """

    def __init__(self, scripted=()) -> None:
        self.statements: list[tuple[str, tuple]] = []
        self._scripted = list(scripted)
        self.committed = 0

    def execute(self, statement, params=None):
        self.statements.append((statement, tuple(params or ())))
        if self._scripted:
            entry = self._scripted.pop(0)
            rows, rowcount = entry if isinstance(entry, tuple) else (entry, 0)
            return RecordingCursor(rows, rowcount)
        return RecordingCursor()

    @contextmanager
    def transaction(self):
        yield
        self.committed += 1

    @property
    def text(self):
        return [statement for statement, _ in self.statements]


BASELINE_ROW = (2, "B-1", "Approved Baseline", "PRIMARY", 2, "2026-11-01T09:00:00Z", None)
# ``list`` reads nine columns (baseline_id, activity_id, planned pair, budget, currency, wbs,
# technique, project_revision) and rebuilds the model, so the fake carries a row the model accepts.
ACTIVITY_ROW_A = (
    "B-1", "A", "2026-11-02", "2026-11-06", "1000", "USD", "W-1",
    "ACTIVITY_PERCENT_COMPLETE", 2,
)
ACTIVITY_ROW_B = (
    "B-1", "B", "2026-11-09", "2026-11-13", "500", "USD", "W-2",
    "ACTIVITY_PERCENT_COMPLETE", 2,
)


def test_postgres_twin_issues_the_same_three_deletes_with_percent_binds():
    scope = BackendScope("t1", "p1", 2)

    connection = RecordingConnection([((BASELINE_ROW,), 0)])
    assert PostgresP6BaselineRepository(connection).delete(scope, "B-1") is True
    select, delete = connection.text
    assert "SELECT project_revision" in select and "%s" in select
    assert delete == (
        "DELETE FROM p6_baseline WHERE tenant_id=%s AND project_id=%s AND baseline_id=%s"
    )
    assert connection.statements[-1][1] == ("t1", "p1", "B-1")

    connection = RecordingConnection()
    assert PostgresP6BaselineRepository(connection).delete(scope, "B-1") is False
    assert len(connection.statements) == 1, "a missing row must not issue a DELETE"

    connection = RecordingConnection([((ACTIVITY_ROW_A, ACTIVITY_ROW_B), 2)])
    assert PostgresP6BaselineActivityRepository(connection).delete_baseline(scope, "B-1") == 2
    assert connection.text[-1] == (
        "DELETE FROM p6_baseline_activity "
        "WHERE tenant_id=%s AND project_id=%s AND baseline_id=%s"
    )
    assert connection.statements[-1][1] == ("t1", "p1", "B-1")

    connection = RecordingConnection([((), 3)])
    store = PostgresProjectSummaryStore(connection)
    assert (
        store.clear_baseline_rows(tenant_id="t1", project_id="p1", source_id="B-1") == 3
    )
    assert connection.text[-1] == (
        "DELETE FROM project_baseline_rollup"
        " WHERE tenant_id = %s AND project_id = %s AND source_id = %s"
    )
    assert connection.statements[-1][1] == ("t1", "p1", "B-1")
    assert connection.committed == 1, "the rollup delete owns its transaction"

    # The list-first rule is the SQLite store's rule too: no windows means no DELETE statement.
    connection = RecordingConnection([((), 0)])
    assert PostgresP6BaselineActivityRepository(connection).delete_baseline(scope, "B-9") == 0
    assert len(connection.statements) == 1

