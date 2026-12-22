from __future__ import annotations

import sqlite3
from dataclasses import replace

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_issue_repository import (
    P6Issue,
    P6IssuePersistenceError,
    PostgresP6IssueRepository,
    SQLiteP6IssueRepository,
)

SCOPE = BackendScope("t1", "p1", 3)
AT = "2026-11-12T08:00:00+00:00"


def repo() -> SQLiteP6IssueRepository:
    return SQLiteP6IssueRepository(sqlite3.connect(":memory:"))


def issue(**overrides) -> P6Issue:
    payload = {
        "scope": SCOPE,
        "issue_id": "ISSUE-1",
        "title": "Late structural drawings",
        "description": "Drawing package issued after the planned start.",
        "issue_type": "schedule",
        "status": "open",
        "priority": "high",
        "owner": "u-owner",
        "responsible_manager": "u-manager",
        "date_identified": "2026-11-01",
        "due_date": "2026-11-20",
        "wbs_id": "WBS-1",
        "activity_id": "A100",
        "document_refs": ("DOC-1",),
    }
    payload.update(overrides)
    return P6Issue(**payload)  # type: ignore[arg-type]


def test_issue_roundtrip_and_scope_filters() -> None:
    repository = repo()
    stored = repository.create(issue(), actor_id="u1", occurred_at=AT)
    assert stored.record_revision == 1
    assert stored.created_at == AT
    assert repository.get(SCOPE, "ISSUE-1") == stored
    # Issues are project records, not revision-bound: a newer project revision
    # still reads the same issue instead of hiding it.
    later = repository.get(BackendScope("t1", "p1", 4), "ISSUE-1")
    assert later is not None and later.issue_id == "ISSUE-1"
    assert later.record_revision == 1
    assert repository.get(BackendScope("t2", "p1", 3), "ISSUE-1") is None
    assert repository.get(BackendScope("t1", "p2", 3), "ISSUE-1") is None

    repository.create(
        issue(issue_id="ISSUE-2", title="Missing safety barrier", issue_type="safety",
              priority="critical", owner="u2", date_identified="2026-11-02", due_date=None,
              wbs_id=None, activity_id=None),
        actor_id="u1",
        occurred_at=AT,
    )
    assert [item.issue_id for item in repository.list(SCOPE)] == ["ISSUE-1", "ISSUE-2"]
    assert [item.issue_id for item in repository.list(SCOPE, priority="critical")] == ["ISSUE-2"]
    assert [item.issue_id for item in repository.list(SCOPE, issue_type="safety")] == ["ISSUE-2"]
    assert [item.issue_id for item in repository.list(SCOPE, owner="u-owner")] == ["ISSUE-1"]
    assert [item.issue_id for item in repository.list(SCOPE, search="safety")] == ["ISSUE-2"]
    assert [item.issue_id for item in repository.list(SCOPE, wbs_id="WBS-1")] == ["ISSUE-1"]
    with pytest.raises(P6IssuePersistenceError, match="INVALID_PRIORITY_FILTER"):
        repository.list(SCOPE, priority="urgent")


def test_duplicate_identity_is_rejected() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_ALREADY_EXISTS"):
        repository.create(issue(title="Another"), actor_id="u1", occurred_at=AT)


def test_date_and_enum_validation() -> None:
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_DATE_ORDER_INVALID"):
        issue(due_date="2026-10-01").validate()
    with pytest.raises(P6IssuePersistenceError, match="INVALID_PRIORITY"):
        issue(priority="urgent").validate()
    with pytest.raises(P6IssuePersistenceError, match="INVALID_ISSUE_TYPE"):
        issue(issue_type="unknown").validate()
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_RESOLUTION_NOTE_REQUIRED"):
        issue(status="resolved").validate()


def test_revision_guard_and_stale_update() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)
    updated = repository.update(
        issue(title="Late structural drawings (revised)", priority="critical"),
        expected_revision=1,
        actor_id="u2",
        occurred_at="2026-11-12T09:00:00+00:00",
    )
    assert updated.record_revision == 2
    assert updated.priority == "critical"
    assert updated.created_at == AT
    assert updated.updated_at == "2026-11-12T09:00:00+00:00"

    with pytest.raises(P6IssuePersistenceError, match="ISSUE_REVISION_CONFLICT"):
        repository.update(issue(title="Lost write"), expected_revision=1, actor_id="u3", occurred_at=AT)


def test_status_transitions_and_resolution_note() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)
    closed = repository.update(
        issue(status="closed", resolution_note="Drawings reissued"),
        expected_revision=1,
        actor_id="u1",
        occurred_at="2026-11-12T10:00:00+00:00",
    )
    assert closed.status == "closed"
    # A closed issue is final; silent reopening would hide the closure record.
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_STATUS_TRANSITION_INVALID"):
        repository.update(
            issue(status="open", resolution_note="Drawings reissued"),
            expected_revision=2,
            actor_id="u1",
            occurred_at="2026-11-12T11:00:00+00:00",
        )

    repository.create(
        issue(issue_id="ISSUE-2", title="Second issue"),
        actor_id="u1",
        occurred_at=AT,
    )
    resolved = repository.update(
        issue(issue_id="ISSUE-2", title="Second issue", status="resolved",
              resolution_note="Drawings reissued"),
        expected_revision=1,
        actor_id="u1",
        occurred_at="2026-11-12T10:00:00+00:00",
    )
    assert resolved.record_revision == 2
    assert resolved.status == "resolved"
    reopened = repository.update(
        issue(issue_id="ISSUE-2", title="Second issue", status="open",
              resolution_note="Drawings reissued"),
        expected_revision=2,
        actor_id="u1",
        occurred_at="2026-11-12T11:00:00+00:00",
    )
    assert reopened.status == "open"
    assert reopened.record_revision == 3

    history = repository.history(SCOPE, "ISSUE-2")
    assert [event.event_type for event in history] == [
        "created", "status_changed", "status_changed",
    ]
    assert history[-1].detail["from_status"] == "resolved"
    assert history[-1].detail["to_status"] == "open"


def test_comment_bumps_revision_and_is_audited() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_COMMENT_REQUIRED"):
        repository.add_comment(SCOPE, "ISSUE-1", comment="  ", expected_revision=1,
                               actor_id="u1", occurred_at=AT)
    commented = repository.add_comment(
        SCOPE, "ISSUE-1", comment="  Contractor confirmed the new date.  ",
        expected_revision=1, actor_id="u2", occurred_at="2026-11-12T12:00:00+00:00",
    )
    assert commented.record_revision == 2
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_REVISION_CONFLICT"):
        repository.add_comment(SCOPE, "ISSUE-1", comment="stale", expected_revision=1,
                               actor_id="u1", occurred_at=AT)
    history = repository.history(SCOPE, "ISSUE-1")
    assert history[-1].event_type == "commented"
    assert history[-1].detail["comment"] == "Contractor confirmed the new date."
    assert history[-1].actor_id == "u2"


def test_delete_is_revision_guarded_and_keeps_audit_history() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_REVISION_CONFLICT"):
        repository.delete(SCOPE, "ISSUE-1", expected_revision=9, actor_id="u1", occurred_at=AT)
    assert repository.delete(SCOPE, "ISSUE-1", expected_revision=1, actor_id="u1", occurred_at=AT)
    assert repository.get(SCOPE, "ISSUE-1") is None
    assert repository.delete(SCOPE, "ISSUE-1", expected_revision=1, actor_id="u1", occurred_at=AT) is False
    history = repository.history(SCOPE, "ISSUE-1")
    assert [event.event_type for event in history] == ["created", "deleted"]


def test_actor_is_required_on_create() -> None:
    repository = repo()
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_ACTOR_REQUIRED"):
        repository.create(issue(), actor_id=" ", occurred_at=AT)


# ---------------------------------------------------------------- ISSUE-002: the aggregated read


def scoped_repo_rows() -> SQLiteP6IssueRepository:
    """Two projects of one tenant, plus a row that must never join the scan."""
    repository = repo()
    repository.create(issue(issue_id="P1-2", title="Crack in level 3 slab", issue_type="quality",
                            status="open", priority="critical", owner="u-a"),
                      actor_id="u1", occurred_at=AT)
    repository.create(issue(issue_id="P1-1", title="Late structural drawings", status="resolved",
                            resolution_note="Issued drawing revision C on site."),
                      actor_id="u1", occurred_at=AT)
    repository.create(
        issue(scope=BackendScope("t1", "p2", 5), issue_id="P2-1", title="Long-lead pump late",
              issue_type="cost", priority="normal", owner="u-b", status="in_progress"),
        actor_id="u1",
        occurred_at=AT,
    )
    # Another project the caller did not ask for, and another tenant's same-named project.
    repository.create(issue(scope=BackendScope("t1", "p3", 1), issue_id="P3-1", title="Unlisted"),
                      actor_id="u1", occurred_at=AT)
    repository.create(issue(scope=BackendScope("t2", "p1", 1), issue_id="P9-1", title="Other tenant"),
                      actor_id="u1", occurred_at=AT)
    return repository


def test_navigator_read_lists_the_projects_it_was_given() -> None:
    repository = scoped_repo_rows()
    rows = repository.list_across_projects("t1", ["p2", "p1"])
    # Ordered by project then issue id, so the window's order is stable across reloads.
    assert [(row.scope.project_id, row.issue_id) for row in rows] == [
        ("p1", "P1-1"), ("p1", "P1-2"), ("p2", "P2-1"),
    ]
    assert all(row.scope.tenant_id == "t1" for row in rows)
    assert rows[0].resolution_note == "Issued drawing revision C on site."
    # The row carries its owning project and no revision: issues outlive project revisions.
    assert {row.scope.project_revision for row in rows} == {0}


def test_navigator_read_narrows_by_the_same_vocabulary_as_the_register() -> None:
    repository = scoped_repo_rows()
    open_rows = repository.list_across_projects("t1", ["p1", "p2"], statuses=("open", "in_progress"))
    assert [row.issue_id for row in open_rows] == ["P1-2", "P2-1"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], priority="critical")] == ["P1-2"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], owner="u-b")] == ["P2-1"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], issue_type="cost")] == ["P2-1"]
    # The search covers the four columns the register's own filter does, case-insensitively, and no
    # others: a resolution note is not a searchable column in either read, which is why the
    # navigator's search field names the columns it really searches.
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], search="PUMP")] == ["P2-1"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], search="slab")] == ["P1-2"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], search="u-a")] == ["P1-2"]
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], search="p1-2")] == ["P1-2"]
    assert repository.list_across_projects("t1", ["p1", "p2"], search="revision C") == ()


def test_navigator_read_applies_the_limit_after_ordering() -> None:
    repository = scoped_repo_rows()
    assert [row.issue_id for row in repository.list_across_projects("t1", ["p1", "p2"], limit=2)] == [
        "P1-1", "P1-2",
    ]
    # The API asks for limit+1 rows to learn whether the list was cut, so a full page must not
    # claim a cut that does not exist: two of three rows are returned, and the third is the proof.
    assert len(repository.list_across_projects("t1", ["p1", "p2"], limit=3)) == 3
    assert len(repository.list_across_projects("t1", ["p1", "p2"], limit=4)) == 3


def test_navigator_read_of_no_projects_emits_no_query() -> None:
    class Exploding:
        def execute(self, *_args, **_kwargs):  # pragma: no cover - must never run
            raise AssertionError("an empty scan must not reach the database")

    assert PostgresP6IssueRepository(Exploding()).list_across_projects("t1", []) == ()
    assert SQLiteP6IssueRepository(sqlite3.connect(":memory:")).list_across_projects("t1", ["p1"]) == ()


def test_navigator_read_refuses_what_an_aggregated_scan_must_not_carry() -> None:
    repository = scoped_repo_rows()
    cases = [
        ({"tenant_id": "  "}, "INVALID_TENANT_SCOPE"),
        ({"tenant_id": ""}, "INVALID_TENANT_SCOPE"),
        ({"project_ids": "p1"}, "INVALID_PROJECT_SCOPE"),          # a bare string is not a project set
        ({"project_ids": ["p1", "  "]}, "INVALID_PROJECT_SCOPE"),
        ({"statuses": ()}, "INVALID_STATUS_FILTER"),               # empty would mean "no status", not "all"
        ({"statuses": "open"}, "INVALID_STATUS_FILTER"),
        ({"statuses": ("done",)}, "INVALID_STATUS_FILTER"),
        ({"priority": "urgent"}, "INVALID_PRIORITY_FILTER"),
        ({"issue_type": "design"}, "INVALID_ISSUE_TYPE_FILTER"),
        ({"limit": 0}, "INVALID_LIMIT_FILTER"),
        ({"limit": True}, "INVALID_LIMIT_FILTER"),
    ]
    for override, code in cases:
        kwargs = {"tenant_id": "t1", "project_ids": ["p1", "p2"]}
        kwargs.update(override)
        with pytest.raises(P6IssuePersistenceError) as refused:
            repository.list_across_projects(**kwargs)
        assert str(refused.value) == code, override


def test_postgres_twin_reads_the_same_columns_with_its_own_placeholders() -> None:
    issued: list[tuple[str, tuple[object, ...]]] = []

    class Result:
        def __init__(self, rows) -> None:
            self._rows = rows

        def fetchall(self):
            return self._rows

    class Connection:
        def execute(self, sql, params=()):
            issued.append((sql, tuple(params)))
            return Result([
                ("p1", "P1-1", "Late structural drawings", "", "schedule", "open", "high", "u-owner",
                 None, "2026-11-01", None, "WBS-1", "A100", "R-CIVIL", "TL-WEEKLY", "[]", None, 1, AT, AT),
            ])

    rows = PostgresP6IssueRepository(Connection()).list_across_projects(
        "t1", ["p2", "p1", "p1"], statuses=("open", "in_progress"), priority="high", limit=201,
    )
    sql, params = issued[0]
    assert "%s" in sql and "?" not in sql
    assert "tenant_id=%s" in sql and "project_id IN (%s, %s)" in sql
    assert "status IN (%s, %s)" in sql and "priority=%s" in sql
    assert sql.endswith(" ORDER BY project_id, issue_id LIMIT %s")
    # Duplicated project ids collapse, so one project cannot be scanned twice.
    assert params == ("t1", "p1", "p2", "open", "in_progress", "high", 201)
    assert [(row.scope.tenant_id, row.scope.project_id, row.issue_id) for row in rows] == [
        ("t1", "p1", "P1-1")
    ]
    # The aggregated navigator read crosses the same column list, so the two links an issue
    # carries have to survive it in the right positions: Help's Issue Navigator dialog box
    # (printed Page 92 of 187) makes Resources and Tracking destinations of the selected row,
    # and a row that lost its ids would jump to the wrong place. A shifted column list in
    # _SELECT_SCOPED lands this assertion on the floor instead.
    assert [(row.resource_id, row.tracking_layout_id) for row in rows] == [
        ("R-CIVIL", "TL-WEEKLY")
    ]


def test_postgres_twin_validates_before_it_queries() -> None:
    class Connection:
        def execute(self, sql, params=()):  # pragma: no cover - must never run
            raise AssertionError("validation must reject before any SQL is sent")

    with pytest.raises(P6IssuePersistenceError) as refused:
        PostgresP6IssueRepository(Connection()).list_across_projects("t1", ["p1"], statuses=("done",))
    assert str(refused.value) == "INVALID_STATUS_FILTER"


def test_the_two_issue_links_round_trip_and_show_up_in_the_audit_trail() -> None:
    """An issue that names a resource and a tracking layout must still name them when read back.

    Help, Project Issues window (printed Page 44 of 79) lists "Assign a tracking layout to an
    issue" and "Assign an issue to a resource" among the tasks a user performs on the record, and
    the Issue Navigator dialog box (printed Page 92 of 187) turns both into jump destinations.
    Neither is possible if the write is accepted and then lost, so the columns, the row parse and
    the changed-field census are all demanded here.
    """

    repository = repo()
    stored = repository.create(
        issue(resource_id="R-CIVIL", tracking_layout_id="TL-WEEKLY"),
        actor_id="u1",
        occurred_at=AT,
    )
    assert stored.resource_id == "R-CIVIL"
    assert stored.tracking_layout_id == "TL-WEEKLY"
    read = repository.get(SCOPE, "ISSUE-1")
    assert read is not None and read.resource_id == "R-CIVIL"
    assert read.tracking_layout_id == "TL-WEEKLY"

    moved = repository.update(
        replace(read, resource_id="R-ELECTRIC", tracking_layout_id=None),
        expected_revision=1,
        actor_id="u1",
        occurred_at="2026-11-13T08:00:00+00:00",
    )
    assert moved.record_revision == 2
    after = repository.get(SCOPE, "ISSUE-1")
    assert after is not None
    assert (after.resource_id, after.tracking_layout_id) == ("R-ELECTRIC", None)
    events = repository.history(SCOPE, "ISSUE-1")
    updated = [event for event in events if event.event_type == "updated"]
    assert updated and {"resource_id", "tracking_layout_id"} <= set(
        updated[-1].detail["fields"]
    ), updated[-1].detail

    # Unassigned is the state Help's empty field shows, and it has to survive a read too.
    plain = repository.create(issue(issue_id="ISSUE-9"), actor_id="u1", occurred_at=AT)
    assert plain.resource_id is None and plain.tracking_layout_id is None
    assert repository.get(SCOPE, "ISSUE-9").resource_id is None


def test_a_blank_issue_link_is_refused_rather_than_stored_as_whitespace() -> None:
    repository = repo()
    for field in ("resource_id", "tracking_layout_id"):
        with pytest.raises(P6IssuePersistenceError) as refused:
            repository.create(issue(**{field: "   "}), actor_id="u1", occurred_at=AT)
        assert str(refused.value) == f"INVALID_{field.upper()}"


def test_a_register_written_before_the_links_existed_is_widened_not_refused() -> None:
    """Existing databases keep their issues.

    ``CREATE TABLE IF NOT EXISTS`` cannot add a column, so a deployment whose p6_issue table predates
    the links would fail every read the moment the SELECT names them. The repository widens the
    table on open, the way activity_master_repository.py:425-450 does, and an old row reads back as
    Help's unassigned issue rather than as an error.
    """

    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE p6_issue ("
        "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, issue_id TEXT NOT NULL, "
        "title TEXT NOT NULL, description TEXT NOT NULL, issue_type TEXT NOT NULL, "
        "status TEXT NOT NULL, priority TEXT NOT NULL, owner TEXT NOT NULL, "
        "responsible_manager TEXT, date_identified TEXT NOT NULL, due_date TEXT, "
        "wbs_id TEXT, activity_id TEXT, document_refs_json TEXT NOT NULL, "
        "resolution_note TEXT, record_revision INTEGER NOT NULL, "
        "created_at TEXT NOT NULL, updated_at TEXT NOT NULL, "
        "PRIMARY KEY (tenant_id, project_id, issue_id))"
    )
    connection.execute(
        "INSERT INTO p6_issue VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "t1", "p1", "LEGACY-1", "Late structural drawings", "", "schedule", "open", "high",
            "u-owner", None, "2026-11-01", None, "WBS-1", "A100", "[]", None, 1, AT, AT,
        ),
    )
    connection.commit()

    repository = SQLiteP6IssueRepository(connection)
    legacy = repository.get(SCOPE, "LEGACY-1")
    assert legacy is not None
    assert (legacy.resource_id, legacy.tracking_layout_id) == (None, None)

    repository.update(
        replace(legacy, resource_id="R-CIVIL"),
        expected_revision=1,
        actor_id="u1",
        occurred_at="2026-11-14T08:00:00+00:00",
    )
    assert repository.get(SCOPE, "LEGACY-1").resource_id == "R-CIVIL"
    # The columns really exist now, so a second open of the same database is a no-op.
    assert SQLiteP6IssueRepository(connection).get(SCOPE, "LEGACY-1").resource_id == "R-CIVIL"


def test_a_notification_is_recorded_and_edits_nothing() -> None:
    """Help's Notify writes an event, not a record edit.

    "Notify: Sends email about the selected issue." (Issue Navigator dialog box, printed Page 92 of
    187) and the Notify Issue dialog box, whose list rows are "email Address", "Name" and
    "Responsibility" and whose Subject "Displays the selected issue's name" (printed Page 106 of 187).
    Nothing in either page edits the issue, so the record has to come back unchanged — including its
    revision — while the audience, the composed text and the honest ``delivered: false`` land in the
    audit trail where the History tab can read them.
    """

    repository = repo()
    created = repository.create(issue(), actor_id="u1", occurred_at=AT)
    event = repository.record_notification(
        SCOPE,
        "ISSUE-1",
        recipients=[
            {"user_id": "u-owner", "name": "D. Patel", "email": "d.patel@tower.example",
             "responsibility": "Owner"},
            {"user_id": "u-manager", "name": "M. Ito", "responsibility": "Responsible Manager"},
        ],
        subject="Late structural drawings",
        contents="Issue: Late structural drawings\nOwner: u-owner",
        actor_id="u-planner",
        occurred_at="2026-11-12T12:00:00+00:00",
    )
    assert event.event_type == "notified"
    assert event.event_sequence == 2
    assert event.detail["delivered"] is False
    assert event.detail["subject"] == "Late structural drawings"
    # A row the caller gave no address for keeps the empty string rather than a guess.
    assert [(row["user_id"], row["email"], row["responsibility"]) for row in event.detail["recipients"]] == [
        ("u-owner", "d.patel@tower.example", "Owner"),
        ("u-manager", "", "Responsible Manager"),
    ]
    # The revision the request was made against is stored with it, so a later read can tell which
    # state of the record the composed Contents described.
    assert event.detail["record_revision"] == created.record_revision

    read_back = repository.get(SCOPE, "ISSUE-1")
    assert read_back == created, "a notification must not move the record it reports on"
    history = repository.history(SCOPE, "ISSUE-1")
    assert [entry.event_type for entry in history] == ["created", "notified"]
    assert history[-1].actor_id == "u-planner"
    assert history[-1].detail["contents"].startswith("Issue: Late structural drawings")


def test_a_notify_audience_is_normalised_and_refused_before_any_write() -> None:
    repository = repo()
    repository.create(issue(), actor_id="u1", occurred_at=AT)

    # A plain id is what the navigator's button hands over; it becomes a row named by itself.
    single = repository.record_notification(
        SCOPE, "ISSUE-1", recipients=["u-owner"], subject="s", contents="c",
        actor_id="u1", occurred_at=AT,
    )
    assert single.detail["recipients"] == [
        {"user_id": "u-owner", "name": "u-owner", "email": "", "responsibility": ""}
    ]
    # The same person twice is one recipient, because the dialog's list would show one row.
    deduped = repository.record_notification(
        SCOPE, "ISSUE-1",
        recipients=[{"user_id": "u-a"}, {"user_id": "u-a", "name": "A"}, "u-a"],
        subject="s", contents="c", actor_id="u1", occurred_at=AT,
    )
    assert [row["user_id"] for row in deduped.detail["recipients"]] == ["u-a"]

    for bad, code in (
        ([], "ISSUE_NOTIFY_RECIPIENTS_REQUIRED"),
        ([{"user_id": "u-a", "phone": "+1"}], "ISSUE_NOTIFY_RECIPIENTS_INVALID"),
        ([{"email": "   "}], "ISSUE_NOTIFY_RECIPIENTS_INVALID"),
        (["   "], "ISSUE_NOTIFY_RECIPIENTS_INVALID"),
        ("u-owner", "ISSUE_NOTIFY_RECIPIENTS_INVALID"),
        ({("user_id", "u-owner")}, "ISSUE_NOTIFY_RECIPIENTS_INVALID"),
    ):
        with pytest.raises(P6IssuePersistenceError) as refused:
            repository.record_notification(
                SCOPE, "ISSUE-1", recipients=bad, subject="s", contents="c",
                actor_id="u1", occurred_at=AT,
            )
        assert str(refused.value) == code

    with pytest.raises(P6IssuePersistenceError, match="ISSUE_NOT_FOUND"):
        repository.record_notification(
            SCOPE, "ISSUE-GONE", recipients=["u-a"], subject="s", contents="c",
            actor_id="u1", occurred_at=AT,
        )
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_ACTOR_REQUIRED"):
        repository.record_notification(
            SCOPE, "ISSUE-1", recipients=["u-a"], subject="s", contents="c",
            actor_id=" ", occurred_at=AT,
        )
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_ACTOR_REQUIRED"):
        repository.record_notification(
            SCOPE, "ISSUE-1", recipients=["u-a"], subject="s", contents="c",
            actor_id="u1", occurred_at="",
        )
    # Nothing above reached the trail, so the only events left are the two writes that did.
    assert [entry.event_type for entry in repository.history(SCOPE, "ISSUE-1")] == [
        "created", "notified", "notified"
    ]


def test_the_postgres_twin_refuses_a_notify_it_cannot_name_before_it_queries() -> None:
    class Connection:
        def execute(self, sql, params=()):  # pragma: no cover - must never run
            raise AssertionError("an audience the dialog cannot show must reject before any SQL is sent")

    repository = PostgresP6IssueRepository(Connection())
    with pytest.raises(P6IssuePersistenceError) as refused:
        repository.record_notification(
            SCOPE, "ISSUE-1", recipients="u-owner", subject="s", contents="c",
            actor_id="u1", occurred_at=AT,
        )
    assert str(refused.value) == "ISSUE_NOTIFY_RECIPIENTS_INVALID"
    with pytest.raises(P6IssuePersistenceError) as refused:
        repository.record_notification(
            SCOPE, "ISSUE-1", recipients=[], subject="s", contents="c",
            actor_id="u1", occurred_at=AT,
        )
    assert str(refused.value) == "ISSUE_NOTIFY_RECIPIENTS_REQUIRED"
