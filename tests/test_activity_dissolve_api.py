"""
Targeted tests for ActivityDissolveAPI (Help v26 pages.txt:11283-11300).

Tests the atomic dissolve: rewire predecessors to successors, then delete the activity.
"""

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveError,
    ActivityDissolveRequiresLinksError,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import P6ActivityOperationAPI, ActivityOperationStore
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.activity_master_repository import SQLiteActivityMasterRepository, ActivityMaster
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSMaster, WBSParentKind, WBSStatus
from construction_pm.scheduling.time_duration import DurationUnit
from decimal import Decimal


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
def auth():
    return AuthorizationContext(
        tenant_id="tenant-1",
        project_id="project-1",
        user_id="user-1",
        roles=frozenset({"planner"}),
    )


@pytest.fixture
def relationship_repo(connection):
    return SQLiteRelationshipMasterRepository(connection)


@pytest.fixture
def relationship_api(relationship_repo):
    return P6RelationshipAPI(relationship_repo, default_project_policy())


@pytest.fixture
def activity_repo(connection):
    return SQLiteActivityMasterRepository(connection)


@pytest.fixture
def activity_api(activity_repo):
    return P6ActivityMasterAPI(activity_repo, default_project_policy())


@pytest.fixture
def wbs_repo(connection):
    repo = SQLiteWBSMasterRepository(connection)
    # Seed a root WBS so activities can be created.
    repo.save(
        WBSMaster(
            scope=BackendScope("tenant-1", "project-1", 1),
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
def operation_store(connection):
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()
    return store


@pytest.fixture
def transaction_manager(connection):
    """The one boundary a real composition hands to both halves of a dissolve.

    Both runtimes build the relationship repository, the operation store and the transaction
    manager on a single request connection (``deployment/production_runtime.py:1091,1126,1542-1549``
    and ``preview/runtime.py:675,3181-3188``), so the fixture mirrors that instead of giving each
    part its own manager. The atomicity legs below then measure the boundary the product actually
    runs on: two managers over one connection would still roll back here, and would not prove the
    mount-time same-connection check in ``http/dissolve_routes.py`` means anything.
    """

    return SQLiteTransactionManager(connection)


@pytest.fixture
def activity_operation_api(activity_repo, wbs_repo, operation_store, transaction_manager):
    return P6ActivityOperationAPI(
        activity_repository=activity_repo,
        wbs_repository=wbs_repo,
        store=operation_store,
        authorization_policy=default_project_policy(),
        transaction_manager=transaction_manager,
    )


@pytest.fixture
def dissolve_api(
    relationship_api, activity_operation_api, relationship_repo, transaction_manager
):
    return ActivityDissolveAPI(
        relationship_api=relationship_api,
        activity_operation_api=activity_operation_api,
        relationship_repository=relationship_repo,
        transaction_manager=transaction_manager,
    )


def _chain(activity_api, relationship_api, scope, auth, rows):
    """Create ``rows`` as ``(id, predecessor_id, lag)`` in order, with the links between them.

    A dissolve needs a row with a predecessor *and* a successor (Help 11287-11288), so every leg of
    these tests starts from a chain rather than from a hand-built pair; ``lag`` is ``(value, unit)``
    or ``None`` for the zero-lag default Help describes at 11328-11331.
    """

    for activity_id, _, _ in rows:
        activity_api.create(_make_activity(scope, activity_id, activity_id), auth_context=auth)
    for successor, predecessor, lag in rows:
        if predecessor is None:
            continue
        relationship_api.create(
            RelationshipMaster(
                scope=scope,
                relationship_id=f"REL-{predecessor}-{successor}",
                predecessor_id=predecessor,
                successor_id=successor,
                relationship_type=RelationshipType.FS,
                lag_value=Decimal("0") if lag is None else Decimal(str(lag[0])),
                lag_unit=DurationUnit.WORKING_DAY if lag is None else lag[1],
            ),
            auth_context=auth,
            expected_revision=0,
        )


def _stored(relationship_repo, scope, relationship_id):
    return relationship_repo.get(scope, relationship_id)


def _make_activity(scope, activity_id, name="Activity"):
    """Helper to create an ActivityMaster with minimal required fields."""
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=name,
        duration_value=Decimal("1"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id="W-ROOT",
    )


def test_dissolve_rewires_predecessors_to_successors(
    dissolve_api, relationship_api, relationship_repo, activity_api, scope, auth
):
    """Happy path: activity B has predecessor A and successor C; dissolve B creates A→C."""
    # Create activities A, B, C.
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Activity C"), auth_context=auth)

    # Create relationships A→B (FS) and B→C (FS).
    # For new relationships, expected_revision=0 (or None).
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-A-B",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-B-C",
            predecessor_id="B",
            successor_id="C",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )

    # Dissolve B.
    result = dissolve_api.dissolve(
        scope,
        "B",
        auth_context=auth,
        idempotency_key="dissolve-B",
        expected_revision=1,
    )

    assert result.activity_id == "B"
    assert len(result.created_relationships) == 1
    assert len(result.removed_relationships) == 2
    # The receipt names the partition the rows are actually in, read back from the store rather than
    # asserted as a constant. An earlier version of this line pinned ``== 2``, which was the engine
    # adding one to the revision it had been handed (``scope.project_revision + 1``) - a value no
    # row carries. ``project_revision`` is a column of ``relationship_master`` and
    # ``activity_master`` that a write stamps its rows with, not a counter an insert advances: the
    # delete the dissolve runs through reports the same number the scope came in with
    # (``p6_activity_operations.py:886-892``), and the only revision a dissolve advances is the
    # *activity's* ``record_revision``, which ``expected_revision`` is matched against
    # (``p6_activity_operations.py:974-976``). Returning the fiction would hand the client a number
    # it cannot use: the next command that sent it as ``expected_revision`` would be refused.
    stored_link = _stored(relationship_repo, scope, "REL-DISSOLVE-REL-A-B-REL-B-C")
    assert stored_link is not None, "the rejoined link is not in the master"
    assert result.project_revision == scope.project_revision == stored_link.scope.project_revision
    assert (stored_link.predecessor_id, stored_link.successor_id) == ("A", "C")
    assert relationship_repo.list(scope) and not [
        rel for rel in relationship_repo.list(scope) if "B" in (rel.predecessor_id, rel.successor_id)
    ], "the dissolved row still has a link"


def test_dissolve_refuses_without_predecessor(dissolve_api, activity_api, scope, auth):
    """Activity with no predecessor cannot be dissolved (Help 11287-11288)."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityDissolveRequiresLinksError) as exc_info:
        dissolve_api.dissolve(
            scope,
            "A",
            auth_context=auth,
            idempotency_key="dissolve-A",
            expected_revision=1,
        )
    assert "no predecessor" in str(exc_info.value)


def test_dissolve_refuses_without_successor(dissolve_api, activity_api, relationship_api, scope, auth):
    """Activity with no successor cannot be dissolved (Help 11287-11288)."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    # Create relationship A→B so B has a predecessor but no successor.
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-A-B",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )

    with pytest.raises(ActivityDissolveRequiresLinksError) as exc_info:
        dissolve_api.dissolve(
            scope,
            "B",
            auth_context=auth,
            idempotency_key="dissolve-B",
            expected_revision=1,
        )
    assert "no successor" in str(exc_info.value)


def _link(relationship_api, scope, auth, relationship_id, predecessor, successor,
          relationship_type=RelationshipType.FS, lag=None):
    """One stored link, built the way the relationship window builds it (``expected_revision=0``)."""

    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id=relationship_id,
            predecessor_id=predecessor,
            successor_id=successor,
            relationship_type=relationship_type,
            lag_value=Decimal("0") if lag is None else Decimal(str(lag[0])),
            lag_unit=DurationUnit.WORKING_DAY if lag is None else lag[1],
        ),
        auth_context=auth,
        expected_revision=0,
    )


# ---------------------------------------------------------------------------
# Help's dissolve is one sentence with four rules in it (pages.txt:11283-11333):
# the pairing rule, the type rule, the lag rule and the precondition. Each leg
# below changes one of those and reads the master back, so a regression names
# the rule it broke rather than the count it changed.
# ---------------------------------------------------------------------------


def test_dissolve_zeroes_the_lag_by_default(
    dissolve_api, activity_api, relationship_api, relationship_repo, scope, auth
):
    """"By default, any lag applied to relationships with the dissolved activity is removed"
    (pages.txt:11328-11330, repeated on the User Preferences Calculations tab at 29499-29501).
    A→(2d)B→(3d)C therefore rejoins as a lag-less A→C: not 5, not 2, not the successor's 3."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None),
        ("B", "A", (2, DurationUnit.WORKING_DAY)),
        ("C", "B", (3, DurationUnit.WORKING_DAY)),
    ])
    result = dissolve_api.dissolve(
        scope, "B", auth_context=auth, idempotency_key="lag-zero", expected_revision=1
    )
    assert [(link.lag_value, link.lag_unit) for link in result.created_links] == [
        ("0", "working-day")
    ]
    stored = _stored(relationship_repo, scope, result.created_relationships[0])
    assert stored.lag_value == Decimal("0")
    assert result.retain_lag is False


def test_retain_lag_adds_the_predecessor_lag_to_the_successor_lag(
    dissolve_api, activity_api, relationship_api, relationship_repo, scope, auth
):
    """"If you choose to retain lag, the lag from the predecessor relationship is added to the lag
    from the successor relationship and applied to the new relationship" (pages.txt:11331-11333).
    2d + 3d = 5d on the rejoined link, and the switch is reported back so the row menu can say which
    rule it ran."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None),
        ("B", "A", (2, DurationUnit.WORKING_DAY)),
        ("C", "B", (3, DurationUnit.WORKING_DAY)),
    ])
    result = dissolve_api.dissolve(
        scope, "B", auth_context=auth, idempotency_key="lag-keep",
        expected_revision=1, retain_lag=True,
    )
    assert [(link.lag_value, link.lag_unit) for link in result.created_links] == [
        ("5", "working-day")
    ]
    stored = _stored(relationship_repo, scope, result.created_relationships[0])
    assert stored.lag_value == Decimal("5")
    assert result.retain_lag is True


def test_retain_lag_refuses_a_mixed_unit_pair_and_writes_nothing(
    dissolve_api, activity_api, activity_repo, relationship_api, relationship_repo, scope, auth
):
    """A working-day lag and a working-hour lag have no representable sum: ``LagQuantity`` states
    that "Unit conversion is intentionally not performed here because conversion requires the
    authoritative calendar resolver" (scheduling/time_duration.py:52-54). Inventing a number here
    would put a date on the successor that the calendar never agreed to, so the command refuses -
    before the rejoin, so the row keeps the two links it had."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None),
        ("B", "A", (2, DurationUnit.WORKING_DAY)),
        ("C", "B", (8, DurationUnit.WORKING_HOUR)),
    ])
    with pytest.raises(ActivityDissolveError) as raised:
        dissolve_api.dissolve(
            scope, "B", auth_context=auth, idempotency_key="lag-mixed",
            expected_revision=1, retain_lag=True,
        )
    assert raised.value.code == "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH"
    assert raised.value.detail == {
        "predecessor_lag_unit": "working-day", "successor_lag_unit": "working-hour"
    }
    assert [rel.relationship_id for rel in relationship_repo.list(scope)] == ["REL-A-B", "REL-B-C"]
    assert activity_repo.get(scope, "B") is not None, "the refused command deleted the row"


def test_retain_lag_must_be_a_boolean(
    dissolve_api, activity_api, relationship_api, scope, auth
):
    """The switch is a checkbox in the reference product (pages.txt:29500), and the operation
    engine's own rule for a preference is to refuse a value it cannot read rather than decide what
    ``"false"`` meant."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None), ("B", "A", None), ("C", "B", None),
    ])
    for not_a_flag in ("true", 1, 0, None, []):
        with pytest.raises(ActivityDissolveError) as raised:
            dissolve_api.dissolve(
                scope, "B", auth_context=auth, idempotency_key=f"lag-{not_a_flag!r}",
                expected_revision=1, retain_lag=not_a_flag,
            )
        assert raised.value.code == "P6_ACTIVITY_DISSOLVE_RETAIN_LAG_INVALID", not_a_flag


def test_dissolve_of_a_row_that_is_not_there_is_not_found(
    dissolve_api, activity_api, relationship_api, relationship_repo, scope, auth
):
    """A ghost id is a missing record, not a missing link: the row is looked up before the network
    is read, so the answer is 404 and no relationship of the project is touched."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None), ("B", "A", None), ("C", "B", None),
    ])
    before = [rel.relationship_id for rel in relationship_repo.list(scope)]
    with pytest.raises(ActivityDissolveError) as raised:
        dissolve_api.dissolve(
            scope, "GHOST", auth_context=auth, idempotency_key="ghost", expected_revision=1
        )
    assert raised.value.code == "P6_ACTIVITY_NOT_FOUND"
    assert [rel.relationship_id for rel in relationship_repo.list(scope)] == before


def test_a_refused_delete_takes_the_rejoined_link_back_with_it(
    dissolve_api, activity_api, activity_repo, relationship_api, relationship_repo, scope, auth
):
    """The atomicity claim, measured rather than asserted.

    A stale ``expected_revision`` lets the whole rejoin run and refuses only the delete, which is
    exactly the moment a non-transactional dissolve would leave the project holding a link nobody
    asked for: A→C beside A→B and B→C, with B still in the network. The outer boundary in
    ``dissolve()`` is what prevents that, so this leg neutering it (see the paired falsification in
    the commit note) must go red rather than quietly keep passing.
    """

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None), ("B", "A", None), ("C", "B", None),
    ])
    with pytest.raises(ActivityDissolveError) as raised:
        dissolve_api.dissolve(
            scope, "B", auth_context=auth, idempotency_key="stale", expected_revision=7
        )
    assert raised.value.code == "P6_REVISION_CONFLICT"
    assert [rel.relationship_id for rel in relationship_repo.list(scope)] == ["REL-A-B", "REL-B-C"]
    assert not [
        rel for rel in relationship_repo.list(scope) if rel.relationship_id.startswith("REL-DISSOLVE")
    ], "the rejoin survived a refused delete"
    assert activity_repo.get(scope, "B") is not None


def test_every_predecessor_is_joined_to_every_successor(
    dissolve_api, activity_api, relationship_api, relationship_repo, scope, auth
):
    """Help's worked example has one row on each side, but its sentence is plural: "joins its
    predecessor and successor activities" (pages.txt:2922-2926), and the rejoin rule at 11289-11303
    pairs them. Dissolving a merge point therefore rebuilds the fan-in and the fan-out, and the
    two links that crossed the dissolved row are the ones removed."""

    for activity_id in ("P1", "P2", "M", "S1", "S2"):
        activity_api.create(_make_activity(scope, activity_id, activity_id), auth_context=auth)
    for predecessor in ("P1", "P2"):
        _link(relationship_api, scope, auth, f"REL-{predecessor}-M", predecessor, "M")
    for successor in ("S1", "S2"):
        _link(relationship_api, scope, auth, f"REL-M-{successor}", "M", successor)

    result = dissolve_api.dissolve(
        scope, "M", auth_context=auth, idempotency_key="fan", expected_revision=1
    )
    assert sorted(
        (link.predecessor_id, link.successor_id) for link in result.created_links
    ) == [("P1", "S1"), ("P1", "S2"), ("P2", "S1"), ("P2", "S2")]
    assert len(result.created_relationships) == 4
    assert sorted(result.removed_relationships) == ["REL-M-S1", "REL-M-S2", "REL-P1-M", "REL-P2-M"]
    assert sorted(rel.relationship_id for rel in relationship_repo.list(scope)) == [
        "REL-DISSOLVE-REL-P1-M-REL-M-S1",
        "REL-DISSOLVE-REL-P1-M-REL-M-S2",
        "REL-DISSOLVE-REL-P2-M-REL-M-S1",
        "REL-DISSOLVE-REL-P2-M-REL-M-S2",
    ]


def test_the_rejoined_type_takes_the_predecessors_half_and_the_successors_half(
    dissolve_api, activity_api, relationship_api, relationship_repo, scope, auth
):
    """The new link's type is the dissolved row's own constraint seen end to end: Help's rule at
    pages.txt:11289-11303 keeps the first activity's side of the predecessor link and the second
    activity's side of the successor link, so a Start-to-Start in and a Finish-to-Finish out rejoin
    as Start-to-Finish."""

    for activity_id in ("A", "B", "C"):
        activity_api.create(_make_activity(scope, activity_id, activity_id), auth_context=auth)
    _link(relationship_api, scope, auth, "REL-A-B", "A", "B", RelationshipType.SS)
    _link(relationship_api, scope, auth, "REL-B-C", "B", "C", RelationshipType.FF)

    result = dissolve_api.dissolve(
        scope, "B", auth_context=auth, idempotency_key="types", expected_revision=1
    )
    assert [link.relationship_type for link in result.created_links] == ["SF"]
    assert [rel.relationship_type.value for rel in relationship_repo.list(scope)] == ["SF"]


def test_a_dissolved_row_is_not_dissolvable_twice(
    dissolve_api, activity_api, activity_repo, relationship_api, relationship_repo, scope, auth
):
    """The second click arrives after the row is gone - the honest answer is the same 404 the ghost
    id gets, and the rejoined link the first click made stays exactly where it was."""

    _chain(activity_api, relationship_api, scope, auth, [
        ("A", None, None), ("B", "A", None), ("C", "B", None),
    ])
    first = dissolve_api.dissolve(
        scope, "B", auth_context=auth, idempotency_key="once", expected_revision=1
    )
    assert activity_repo.get(scope, "B") is None
    with pytest.raises(ActivityDissolveError) as raised:
        dissolve_api.dissolve(
            scope, "B", auth_context=auth, idempotency_key="twice", expected_revision=1
        )
    assert raised.value.code == "P6_ACTIVITY_NOT_FOUND"
    assert [rel.relationship_id for rel in relationship_repo.list(scope)] == list(
        first.created_relationships
    )
