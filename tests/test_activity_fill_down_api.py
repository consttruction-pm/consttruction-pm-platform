"""
Targeted tests for ActivityFillDownAPI (Help v26 pages.txt:1847-1880, 3000, 4837).

The contract is one column copied from the first selected row to the rows listed after it, in one
transaction. What these files hold is that sentence and the four defects K033 carried under it
(``activity_fill_down_api.py`` module docstring): one revision for every row, a write that skipped
the activity update door, an idempotency key nothing consulted, and a reported project revision no
reader could reproduce.

test_fill_down_copies_field_to_targets asserts ``project_revision == 1`` where the file it replaces
asserted ``2``. That is not a loosened expectation: the store stamps a written row with the scope
revision it ran at and bumps only that row's ``record_revision``
(``activity_master_repository.py:571-575``), so ``2`` was never a number the project carried - the
same invention #2920 removed from dissolve (``activity_dissolve_api.py:292-298``). Every other row
below was true of the old engine too and stays true of this one.
"""

import sqlite3
from dataclasses import replace
from decimal import Decimal

import pytest

from construction_pm.activity_fill_down_api import (
    ActivityFillDownAPI,
    ActivityFillDownError,
    ActivityFillDownFieldNotWritableError,
    ActivityFillDownRevisionError,
    ActivityFillDownSourceNotFoundError,
    ActivityFillDownTargetNotFoundError,
    ActivityFillDownTargetsError,
    FILLABLE_FIELDS,
    fill_down_targets,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.activity_master_repository import (
    ActivityPersistenceError,
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import ActivityOperationStore, P6ActivityOperationAPI
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
    WBSStatus,
)


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


@pytest.fixture
def scope():
    return BackendScope("tenant-1", "project-1", 1)


@pytest.fixture
def other_scope():
    # A second tenant holding a row with the same id: the isolation leg below needs the id to exist
    # somewhere the fill must not reach.
    return BackendScope("tenant-2", "project-1", 1)


@pytest.fixture
def auth():
    return AuthorizationContext(
        tenant_id="tenant-1",
        project_id="project-1",
        user_id="user-1",
        roles=frozenset({"planner"}),
    )


@pytest.fixture
def viewer_auth():
    return AuthorizationContext(
        tenant_id="tenant-1",
        project_id="project-1",
        user_id="user-2",
        roles=frozenset({"viewer"}),
    )


@pytest.fixture
def other_auth():
    return AuthorizationContext(
        tenant_id="tenant-2",
        project_id="project-1",
        user_id="user-9",
        roles=frozenset({"planner"}),
    )


@pytest.fixture
def activity_repo(connection):
    return SQLiteActivityMasterRepository(connection)


@pytest.fixture
def wbs_repo(connection, scope):
    repo = SQLiteWBSMasterRepository(connection)
    # Seed a root WBS so activities can be created.
    repo.save(
        WBSMaster(
            scope=scope,
            wbs_id="W-ROOT",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
            status=WBSStatus.ACTIVE,
        )
    )
    return repo


@pytest.fixture
def wbs_repo_for_other_tenant(connection, other_scope):
    SQLiteWBSMasterRepository(connection).save(
        WBSMaster(
            scope=other_scope,
            wbs_id="W-ROOT",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
            status=WBSStatus.ACTIVE,
        )
    )


@pytest.fixture
def activity_api(activity_repo, wbs_repo):
    # The activity_api needs to see the WBS that was seeded in wbs_repo.
    # Since both use the same connection, the WBS should be visible.
    return P6ActivityMasterAPI(activity_repo, default_project_policy(), wbs_repository=wbs_repo)


@pytest.fixture
def operation_store(connection):
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()
    return store


@pytest.fixture
def activity_operation_api(activity_repo, wbs_repo, operation_store, connection):
    return P6ActivityOperationAPI(
        activity_repository=activity_repo,
        wbs_repository=wbs_repo,
        store=operation_store,
        authorization_policy=default_project_policy(),
        transaction_manager=SQLiteTransactionManager(connection),
    )


@pytest.fixture
def fill_down_api(activity_api, activity_repo, connection):
    # The boundary is passed here, not left out: the route only mounts with one
    # (``build_fill_down_routes``), so the tests exercise the engine the door actually drives.
    return ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(connection),
    )


def _make_activity(scope, activity_id, name="Activity", wbs_id="W-ROOT"):
    """Helper to create an ActivityMaster with minimal required fields."""
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=name,
        duration_value=Decimal("1"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id=wbs_id,
    )


def _revisions(repo, scope, *activity_ids):
    """The revision each row actually carries - stated rather than assumed, because the whole point
    of the repair is that rows do not share a number."""

    return {activity_id: repo.get(scope, activity_id).record_revision for activity_id in activity_ids}


def test_fill_down_copies_field_to_targets(fill_down_api, activity_api, activity_repo, scope, auth):
    """Happy path: fill down copies source field to all targets."""
    # Create activities A (source), B, C (targets).
    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)

    # Fill down the "name" field from A to B and C.
    result = fill_down_api.fill_down(
        scope,
        "A",
        "name",
        _revisions(activity_repo, scope, "B", "C"),
        auth_context=auth,
    )

    assert result.source_activity_id == "A"
    assert result.target_activity_ids == ("B", "C")
    assert result.field_name == "name"
    # The revision the write ran at, not a number incremented for it. See the module header.
    assert result.project_revision == scope.project_revision

    # Verify the targets were updated.
    b = activity_repo.get(scope, "B")
    c = activity_repo.get(scope, "C")
    assert b.name == "Source Activity"
    assert c.name == "Source Activity"
    # The source is never rewritten by its own fill, and its row keeps its revision.
    assert activity_repo.get(scope, "A").name == "Source Activity"
    assert [(cell.activity_id, cell.record_revision) for cell in result.cells] == [
        ("B", b.record_revision),
        ("C", c.record_revision),
    ]


def test_fill_down_advances_each_written_row_once(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """Each target's ``record_revision`` moves by one, and nothing else about the row is disturbed."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    before = activity_repo.get(scope, "B")

    result = fill_down_api.fill_down(
        scope, "A", "name", {"B": before.record_revision}, auth_context=auth
    )

    after = activity_repo.get(scope, "B")
    assert after.record_revision == before.record_revision + 1
    assert result.cells[0].record_revision == after.record_revision
    # Only the filled column changed: duration, WBS, status and the scope revision all carry over.
    assert after.duration_value == before.duration_value
    assert after.duration_unit is before.duration_unit
    assert after.wbs_id == before.wbs_id
    assert after.status is before.status
    assert after.scope.project_revision == before.scope.project_revision


def test_fill_down_refuses_non_writable_field(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """Non-writable field raises ActivityFillDownFieldNotWritableError, and writes nothing."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    before = activity_repo.get(scope, "B")

    with pytest.raises(ActivityFillDownFieldNotWritableError) as exc_info:
        fill_down_api.fill_down(
            scope, "A", "activity_id", {"B": before.record_revision}, auth_context=auth
        )
    assert "not writable" in str(exc_info.value)
    assert exc_info.value.code == "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE"
    assert exc_info.value.detail == {"field": "activity_id"}
    assert activity_repo.get(scope, "B").record_revision == before.record_revision


def test_fill_down_refuses_missing_source(fill_down_api, activity_api, activity_repo, scope, auth):
    """Missing source activity raises ActivityFillDownSourceNotFoundError."""
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityFillDownSourceNotFoundError) as exc_info:
        fill_down_api.fill_down(
            scope,
            "MISSING",
            "name",
            _revisions(activity_repo, scope, "B"),
            auth_context=auth,
        )
    assert "not found" in str(exc_info.value)
    assert exc_info.value.detail == {"activity_id": "MISSING", "role": "source"}


def test_fill_down_refuses_a_missing_target_without_writing_the_others(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """A target that is not in the table stops the fill before the rows that do exist are touched."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    before_b = activity_repo.get(scope, "B")

    with pytest.raises(ActivityFillDownTargetNotFoundError):
        fill_down_api.fill_down(
            scope, "A", "name", {"B": before_b.record_revision, "GONE": 1}, auth_context=auth
        )

    assert activity_repo.get(scope, "B").name == before_b.name
    assert activity_repo.get(scope, "B").record_revision == before_b.record_revision


def test_fill_down_refuses_the_source_as_its_own_target(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """Help fills *down*, to the subsequent rows; the row that carries the value is not written."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)

    with pytest.raises(ActivityFillDownTargetsError) as exc_info:
        fill_down_api.fill_down(scope, "A", "name", {"A": 1, "B": 1}, auth_context=auth)
    assert exc_info.value.code == "P6_ACTIVITY_FILL_DOWN_SOURCE_IS_TARGET"


def test_fill_down_refuses_an_empty_target_list(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """One selected row is not a fill. A 200 over an empty set would report a write the store
    never ran, so the refusal is a code rather than a silent success."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)

    with pytest.raises(ActivityFillDownTargetsError) as exc_info:
        fill_down_api.fill_down(scope, "A", "name", {}, auth_context=auth)
    assert exc_info.value.code == "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED"


def test_stale_target_revision_refuses_the_whole_fill(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """The defect K033 carried: one revision for every row.

    The old engine passed a single ``expected_revision`` to each target's write while
    ``activity_master_repository.py:573`` compares it against that row's own ``record_revision``, so
    a fill over rows that had moved differently succeeded or collided by accident. Now every row
    states its own revision, and a row that moved since it was read refuses the command *before*
    another row is written.
    """

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)
    # B moves on its own, so the two targets no longer share a revision.
    b = activity_repo.get(scope, "B")
    activity_api.update(
        replace(b, name="B edited elsewhere"),
        expected_revision=b.record_revision,
        auth_context=auth,
    )
    before_c = activity_repo.get(scope, "C")
    stale = _revisions(activity_repo, scope, "C")  # C's own revision, read after B moved
    assert stale["C"] == before_c.record_revision

    # The client's view of B is the pre-edit number; C's number is correct.
    with pytest.raises(ActivityFillDownRevisionError) as exc_info:
        fill_down_api.fill_down(scope, "A", "name", {"B": b.record_revision, **stale}, auth_context=auth)

    assert exc_info.value.code == "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT"
    assert exc_info.value.detail["activity_id"] == "B"
    # C was listed with a current revision and still was not written: the fill decided first.
    assert activity_repo.get(scope, "C").name == before_c.name
    assert activity_repo.get(scope, "C").record_revision == before_c.record_revision
    # And B kept the other writer's value rather than the source's.
    assert activity_repo.get(scope, "B").name == "B edited elsewhere"


def test_per_target_revisions_let_moved_rows_fill_together(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """The same table read again with each row's true revision is accepted, and both rows fill."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)
    b = activity_repo.get(scope, "B")
    activity_api.update(
        replace(b, name="B edited elsewhere"),
        expected_revision=b.record_revision,
        auth_context=auth,
    )

    result = fill_down_api.fill_down(
        scope, "A", "name", _revisions(activity_repo, scope, "B", "C"), auth_context=auth
    )

    assert activity_repo.get(scope, "B").name == "Source Activity"
    assert activity_repo.get(scope, "C").name == "Source Activity"
    assert [cell.record_revision for cell in result.cells] == [
        activity_repo.get(scope, "B").record_revision,
        activity_repo.get(scope, "C").record_revision,
    ]


def test_a_repeated_fill_is_refused_by_the_revisions_it_carries(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """Replay protection with a mechanism behind it.

    The old engine accepted ``idempotency_key`` and never stored it, so a double-click wrote the
    rows twice and the key proved nothing. The per-row revision is the guard instead: the second
    request carries numbers the first request superseded, and the store refuses it.
    """

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    revisions = _revisions(activity_repo, scope, "B")

    fill_down_api.fill_down(scope, "A", "name", revisions, auth_context=auth)
    after_first = activity_repo.get(scope, "B").record_revision

    with pytest.raises(ActivityFillDownRevisionError):
        fill_down_api.fill_down(scope, "A", "name", revisions, auth_context=auth)
    assert activity_repo.get(scope, "B").record_revision == after_first


def test_fill_down_needs_the_write_permission(
    connection, activity_api, activity_repo, wbs_repo, scope, auth, viewer_auth
):
    """Fill Down goes through the door Activity Details uses, so it inherits the door's answers.

    A viewer may read row B and still not fill it, and the refusal arrives from
    ``p6_activity_master_api.py:164`` rather than from a check this engine wrote for itself.
    """

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    before = activity_repo.get(scope, "B")
    api = ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(connection),
    )

    with pytest.raises(AuthorizationError):
        api.fill_down(scope, "A", "name", {"B": before.record_revision}, auth_context=viewer_auth)

    assert activity_repo.get(scope, "B").record_revision == before.record_revision


def test_fill_down_cannot_reach_another_tenant(
    fill_down_api, activity_api, activity_repo, connection, scope, other_scope, auth, other_auth,
    wbs_repo_for_other_tenant,
):
    """A target id that exists only in another tenant's rows is not a target here."""

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    other_api = P6ActivityMasterAPI(
        SQLiteActivityMasterRepository(connection), default_project_policy()
    )
    other_api.create(_make_activity(other_scope, "B", "Other tenant B"), auth_context=other_auth)
    before_other = activity_repo.get(other_scope, "B")

    with pytest.raises(ActivityFillDownTargetNotFoundError):
        fill_down_api.fill_down(scope, "A", "name", {"B": before_other.record_revision}, auth_context=auth)

    assert activity_repo.get(other_scope, "B").name == "Other tenant B"
    assert activity_repo.get(other_scope, "B").record_revision == before_other.record_revision


def test_a_failed_write_leaves_no_partial_fill(
    activity_api, activity_repo, connection, scope, auth
):
    """Atomicity, proven by making the second of two writes fail.

    The door is wrapped rather than replaced so the first write is a real, committed-in-transaction
    write: only the boundary can undo it. Without the manager the same failure would leave B filled
    and C not - which is why ``build_fill_down_routes`` mounts nothing when it is missing.
    """

    class FailSecondWrite:
        def __init__(self, inner):
            self._inner = inner
            self.calls = 0

        def update(self, activity, *, expected_revision, auth_context):
            self.calls += 1
            if self.calls == 2:
                raise ActivityPersistenceError("REVISION_CONFLICT")
            return self._inner.update(
                activity, expected_revision=expected_revision, auth_context=auth_context
            )

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)
    before_b = activity_repo.get(scope, "B")
    before_c = activity_repo.get(scope, "C")
    api = ActivityFillDownAPI(
        activity_api=FailSecondWrite(activity_api),
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(connection),
    )

    with pytest.raises(ActivityPersistenceError):
        api.fill_down(
            scope,
            "A",
            "name",
            {"B": before_b.record_revision, "C": before_c.record_revision},
            auth_context=auth,
        )

    assert activity_repo.get(scope, "B").name == before_b.name
    assert activity_repo.get(scope, "B").record_revision == before_b.record_revision
    assert activity_repo.get(scope, "C").name == before_c.name


def test_fill_down_writes_through_the_activity_update_door(activity_api, activity_repo, connection, scope, auth):
    """The engine never goes straight at the repository.

    ``activity_repository.save()`` accepts a row that the master API would refuse, so a fill that
    called it directly would skip the scope check, ``Permission.PROJECT_WRITE``, the project
    checkout and the id-length guide. This counts the door's calls to keep that from regressing.
    """

    seen = []

    class SpyDoor:
        def update(self, activity, *, expected_revision, auth_context):
            seen.append((activity.activity_id, expected_revision))
            return activity_api.update(
                activity, expected_revision=expected_revision, auth_context=auth_context
            )

    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)
    api = ActivityFillDownAPI(
        activity_api=SpyDoor(),
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(connection),
    )

    api.fill_down(
        scope,
        "A",
        "name",
        _revisions(activity_repo, scope, "B", "C"),
        auth_context=auth,
    )

    assert seen == [("B", 1), ("C", 1)]


def test_fill_down_targets_helper_keeps_order_and_refuses_repeats():
    """The two rules the route and any later caller must agree on."""

    rows = [
        {"activity_id": "C", "expected_revision": 4},
        {"activity_id": "B", "expected_revision": 1},
    ]
    assert list(fill_down_targets(rows)) == ["C", "B"]
    assert fill_down_targets(rows) == {"C": 4, "B": 1}

    with pytest.raises(ActivityFillDownTargetsError) as dup:
        fill_down_targets([{"activity_id": "B", "expected_revision": 1},
                           {"activity_id": "B", "expected_revision": 2}])
    assert dup.value.code == "P6_ACTIVITY_FILL_DOWN_DUPLICATE_TARGET"

    with pytest.raises(ActivityFillDownTargetsError) as missing:
        fill_down_targets([{"expected_revision": 1}])
    assert missing.value.code == "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED"

    with pytest.raises(ActivityFillDownTargetsError) as not_a_row:
        fill_down_targets(["B"])
    assert not_a_row.value.code == "P6_ACTIVITY_FILL_DOWN_TARGETS_INVALID"


def test_fill_down_errors_carry_a_code_and_a_detail():
    """Every refusal in this family is an ``ActivityFillDownError`` with the code the route maps."""

    exc = ActivityFillDownError("P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT", "changed")
    assert exc.code == "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT"
    assert exc.detail == {}


def test_fill_down_writable_fields_are_documented():
    """FILLABLE_FIELDS is non-empty and contains expected fields."""
    assert len(FILLABLE_FIELDS) > 0
    assert "name" in FILLABLE_FIELDS
    assert "wbs_id" in FILLABLE_FIELDS
    assert "duration_value" in FILLABLE_FIELDS
    # Not fillable: the row's identity and the derived dates the store owns.
    assert "activity_id" not in FILLABLE_FIELDS
    assert "actual_start" not in FILLABLE_FIELDS
    assert "record_revision" not in FILLABLE_FIELDS
