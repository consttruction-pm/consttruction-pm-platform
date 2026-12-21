"""``activity.read``: the assistant reads the Activity Table the way the client displays it.

The roadmap's open-family list (``docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md``)
names ``activity.read`` as the bounded read after ``progress.read``/``tracking.read``: the
Activity Master already had ``activity.create``, ``activity.update`` and ``activity.delete`` on
the assistant surface, and no way to ask what the table currently holds. ``P6ActivityMasterAPI``
was already handed to :func:`build_ai_action_tools` for the writes, so the read reaches the same
authoritative rows through the same grant.

Help v26, Ch. 8 "Activity Table", printed page 4 of 37 of G57529-01: "Use the Activity Table to
view the open project's activity information in table format. … You can also filter, sort, and
group the Activity Table." This tool answers the filter-and-sort half of that sentence and states
that it does not group.

What this suite holds the read to:

* the rows are the deployment's own. Every answer comes from ``P6ActivityMasterAPI.get``/``.list``
  over a real SQLite Activity Master, so a row the browser's Activity Table shows is the row the
  assistant reports;
* the page is bounded and the bound is *named*: ``count`` never outruns ``limit``, and the filter's
  real population plus the project's row count sit beside the slice so two rows cannot read as the
  whole table;
* the order is the stored value's order and it is reproducible: blanks last in both directions,
  ties fall back to the activity id;
* a read cannot look like a write. A field that means "set this" is refused by name, the register's
  row counts are measured before and after an executed turn, and the audit trail shows the read;
* the Limited WBS Read grant is applied when the surface supplies the membership service, and the
  envelope states when it was not;
* the two repository statements disagree about a stale revision and this tool does not smooth that
  over: a single read reports the conflict, a page read reports an empty table, and both state the
  revision they asked for.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_activity_tools import (
    ACTIVITY_READ_DEFAULT_LIMIT,
    ACTIVITY_READ_MAX_LIMIT,
    ACTIVITY_READ_MAX_OFFSET,
    ACTIVITY_READ_SEARCH_MAX_CHARS,
    ACTIVITY_READ_SORTS,
    ACTIVITY_READ_STATUSES,
    ACTIVITY_READ_STATUS_CODES,
    ACTIVITY_READ_TOOL_CONTRACT_VERSION,
    SQLiteAIActionExecutionIdempotencyStore,
    _read_refusal,
    build_activity_read_runtime,
    build_activity_read_tool,
)
from construction_pm.ai_action_boundary import (
    AIActionBoundaryError,
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import AIActionRuntimeContext, AIActionRuntimeError
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import (
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_activity_master_api import (
    P6_ACTIVITY_MASTER_API_VERSION,
    P6ActivityMasterAPI,
)
from construction_pm.project_collaboration import ProjectAccessGrant
from construction_pm.scheduling.activity import (
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
NOW = datetime(2026, 12, 21, 9, 30, tzinfo=timezone.utc)
ALL_IDS = ["A-1000", "A-1010", "A-1020", "B-2000", "C-3000"]


def _seed_wbs(conn: sqlite3.Connection) -> None:
    repo = SQLiteWBSMasterRepository(conn)
    scope = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
    # Exactly one node may hang off the project itself, so the second branch is a sibling under
    # that root: a grant on ``WBS-1.1`` then hides both ``WBS-1`` above it and ``WBS-1.2`` beside
    # it, which is the narrowing ``visible_wbs_ids`` states (``project_collaboration.py:88``).
    for wbs_id, parent, code, name in (
        ("WBS-1", None, "1", "Substructure"),
        ("WBS-1.1", "WBS-1", "1.1", "Footings"),
        ("WBS-1.2", "WBS-1", "1.2", "Superstructure"),
    ):
        repo.save(
            WBSMaster(
                scope=scope,
                wbs_id=wbs_id,
                parent_kind=WBSParentKind.PROJECT if parent is None else WBSParentKind.WBS,
                parent_wbs_id=parent,
                code=code,
                name=name,
                sequence_number=int(code.replace(".", "")),
            ),
            expected_revision=0,
        )


def _seed_activity(
    conn: sqlite3.Connection,
    activity_id: str,
    *,
    name: str,
    short_name: str,
    wbs_id: str | None,
    status: ActivityStatus,
    status_code: ActivityStatusCode,
    duration: int,
    percent: float | None,
    planned_finish: date | None,
    remaining: int | None,
) -> None:
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=BackendScope(TENANT_ID, PROJECT_ID, REVISION),
            activity_id=activity_id,
            name=name,
            short_name=short_name,
            duration_value=Decimal(duration),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id=wbs_id,
            activity_type=ActivityType.TASK_DEPENDENT,
            status=status,
            status_code=status_code,
            percent_complete_type=PercentCompleteType.DURATION,
            percent_complete=percent,
            planned_finish=planned_finish,
            remaining_duration=remaining,
            leveling_priority=ActivityLevelingPriority.NORMAL,
        ),
        expected_revision=0,
    )


def _seed(conn: sqlite3.Connection) -> None:
    """Five rows chosen so every branch of the bound, sort and filter rules is reachable.

    ``A-1000`` has no planned finish, no percent and no remaining duration, so it is the blank
    that must sort last in either direction. ``A-1010`` and ``A-1020`` tie on branch and duration,
    which is what makes the activity-id fallback observable. ``B-2000`` sits on the sibling branch.
    ``C-3000`` hangs off no WBS at all, the case the API states stays visible to a scoped reader
    (``p6_activity_master_api.py:208``: "An activity with no WBS assignment belongs to no branch,
    so a scoped grant neither reveals nor hides it").

    ``C-3000`` is written *before* the WBS tree because the write path refuses an unassigned
    activity once the project has any WBS row (``activity_master_repository.py:499`` raises
    ``WBS_REQUIRED``) while the read path tolerates it (``require_assignment=False`` at 626/636).
    Seeding in that order is not a shortcut: it is the state the guard describes, a project whose
    legacy rows predate its canonical tree, which is what a migrated P6 project actually holds.
    """

    _seed_activity(
        conn,
        "C-3000",
        name="Unassigned milestone",
        short_name="MILE",
        wbs_id=None,
        status=ActivityStatus.COMPLETED,
        status_code=ActivityStatusCode.REQUESTED,
        duration=1,
        percent=100.0,
        planned_finish=date(2026, 10, 30),
        remaining=0,
    )
    _seed_wbs(conn)
    _seed_activity(
        conn,
        "A-1000",
        name="Erect slab forms",
        short_name="SLAB",
        wbs_id="WBS-1",
        status=ActivityStatus.NOT_STARTED,
        status_code=ActivityStatusCode.PLANNED,
        duration=8,
        percent=None,
        planned_finish=None,
        remaining=None,
    )
    _seed_activity(
        conn,
        "A-1010",
        name="Pour footing",
        short_name="FOOT",
        wbs_id="WBS-1.1",
        status=ActivityStatus.IN_PROGRESS,
        status_code=ActivityStatusCode.ACTIVE,
        duration=5,
        percent=40.0,
        planned_finish=date(2026, 11, 20),
        remaining=3,
    )
    _seed_activity(
        conn,
        "A-1020",
        name="Cure concrete",
        short_name="CURE",
        wbs_id="WBS-1.1",
        status=ActivityStatus.IN_PROGRESS,
        status_code=ActivityStatusCode.WHAT_IF,
        duration=5,
        percent=75.0,
        planned_finish=date(2026, 11, 12),
        remaining=1,
    )
    _seed_activity(
        conn,
        "B-2000",
        name="Deliver steel",
        short_name="STL",
        wbs_id="WBS-1.2",
        status=ActivityStatus.NOT_STARTED,
        status_code=ActivityStatusCode.INACTIVE,
        duration=3,
        percent=0.0,
        planned_finish=date(2026, 12, 2),
        remaining=3,
    )
    conn.commit()


class _Access:
    """The membership service, answering one fixed :class:`ProjectAccessGrant` per caller.

    The real ``ProjectAccessGrant`` is handed back rather than a stand-in, so a rename on either
    side of the duck-typed ``with_grant`` boundary shows up here instead of in production.
    """

    def __init__(self, grant: ProjectAccessGrant | None) -> None:
        self.grant = grant
        self.calls: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        self.calls.append((tenant_id, project_id, user_id))
        return self.grant


def _grant(
    *,
    level: str,
    wbs_scope_limited: bool = False,
    wbs_roots: tuple[str, ...] = (),
    is_owner: bool = False,
) -> ProjectAccessGrant:
    return ProjectAccessGrant(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        user_id="user-1",
        level=level,
        is_owner=is_owner,
        wbs_scope_limited=wbs_scope_limited,
        wbs_roots=wbs_roots,
    )


def _context(
    *,
    subject_id: str = "user-1",
    roles: frozenset[str] = frozenset({"project_admin"}),
    revision: object = str(REVISION),
    account_type: str = "",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id=subject_id,
        project_revision_id=revision,  # type: ignore[arg-type]
        roles=roles,
        account_type=account_type,
    )


def _proposal(tool: object, context: AIActionRuntimeContext, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-activity-read-1",
        tool_name=tool.tool_name,  # type: ignore[attr-defined]
        action=tool.action,  # type: ignore[attr-defined]
        requires_human_approval=tool.requires_human_approval,  # type: ignore[attr-defined]
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,  # type: ignore[attr-defined]
    )
    values.update(changes)
    proposal = AIActionProposal(**values)
    proposal.validate()
    return proposal


class _Unit:
    """One tool over the seeded Activity Master, its rows read through the canonical API."""

    def __init__(
        self,
        *,
        project_access: object | None = None,
        wbs_repository: bool = True,
        roles: frozenset[str] = frozenset({"project_admin"}),
        account_type: str = "",
    ) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys = ON")
        _seed(self.connection)
        self.repository = SQLiteActivityMasterRepository(self.connection)
        self.access = project_access
        self.api = P6ActivityMasterAPI(
            self.repository,
            default_project_policy(),
            wbs_repository=(
                SQLiteWBSMasterRepository(self.connection) if wbs_repository else None
            ),
        )
        self.tool = build_activity_read_tool(
            activity_api=self.api,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.connection),
            transaction_manager=SQLiteTransactionManager(self.connection),
            project_access=project_access,
            clock=lambda: NOW,
        )
        self.context = _context(roles=roles, account_type=account_type)

    def answer(
        self,
        payload: dict,
        *,
        context: AIActionRuntimeContext | None = None,
        proposal: AIActionProposal | None = None,
    ) -> dict:
        ctx = context or self.context
        validated = dict(self.tool.validate_payload(payload))
        self.tool.validate_scope(validated, ctx)
        return dict(
            self.tool.execute(validated, proposal or _proposal(self.tool, ctx), "idem-read", ctx)
        )

    def ids(self, result: dict) -> list[str]:
        return [row["activity"]["activity_id"] for row in result["rows"]]


# --------------------------------------------------------------------------- #
# Registration shape: what the discovery list promises about this tool.
# --------------------------------------------------------------------------- #


def test_the_read_is_registered_only_where_the_activity_api_reaches() -> None:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    _seed(connection)
    manager = SQLiteTransactionManager(connection)
    store = SQLiteAIActionExecutionIdempotencyStore(connection)
    api = P6ActivityMasterAPI(SQLiteActivityMasterRepository(connection), default_project_policy())

    # Nothing authoritative reaches the registry, so it refuses to build at all rather than
    # handing back an assistant with a silent hole where the activity family should be
    # (``ai_action_tool_registry.py:742``).
    with pytest.raises(AIActionRuntimeError) as empty:
        build_ai_action_tools(idempotency_store=store, transaction_manager=manager)
    assert str(empty.value) == "AI_ACTION_TOOL_REGISTRY_EMPTY"

    tools = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=manager,
        activity_api=api,
        project_access=_Access(_grant(level="read")),
    )
    names = {tool.tool_name for tool in tools}

    assert "activity.read" in names
    read = next(tool for tool in tools if tool.tool_name == "activity.read")
    assert read.requires_human_approval is False
    assert read.action == "read"
    assert read.resource_domain == "activities"
    # The read is registered ahead of the mutations it gates, and none of them disappeared.
    assert [n for n in ("activity.read", "activity.create", "activity.update", "activity.delete") if n in names] == [
        tool.tool_name for tool in tools if tool.tool_name.startswith("activity.")
    ]


def test_the_schema_offers_exactly_the_documented_selectors() -> None:
    tool = _Unit().tool
    schema = tool.input_schema

    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {
        "activity_id",
        "wbs_id",
        "status",
        "status_code",
        "search",
        "sort",
        "direction",
        "limit",
        "offset",
    }
    assert schema["properties"]["status"]["enum"] == list(ACTIVITY_READ_STATUSES)
    assert schema["properties"]["status_code"]["enum"] == list(ACTIVITY_READ_STATUS_CODES)
    assert schema["properties"]["sort"]["enum"] == list(ACTIVITY_READ_SORTS)
    # The schema and the validator refuse the same numbers: a caller that satisfies the
    # advertised ``minimum`` never meets a refusal for it.
    assert schema["properties"]["limit"]["minimum"] == 1
    assert schema["properties"]["limit"]["maximum"] == ACTIVITY_READ_MAX_LIMIT
    assert schema["properties"]["offset"]["minimum"] == 0
    assert schema["properties"]["offset"]["maximum"] == ACTIVITY_READ_MAX_OFFSET
    assert schema["properties"]["search"]["maxLength"] == ACTIVITY_READ_SEARCH_MAX_CHARS
    # The runtime refuses a description longer than 500 characters; the bound is stated here so
    # the Help vocabulary inside it cannot grow past it unnoticed.
    assert len(tool.description) <= 500
    assert "Activity Table" in tool.description


# --------------------------------------------------------------------------- #
# Single-activity mode: one named row, or the two reasons there is none.
# --------------------------------------------------------------------------- #


def test_one_activity_id_returns_that_row_and_nothing_else() -> None:
    unit = _Unit()

    result = unit.answer({"activity_id": "A-1010"})

    assert result["kind"] == "activity_row"
    assert result["mode"] == "single"
    assert result["found"] is True
    assert result["count"] == 1
    assert unit.ids(result) == ["A-1010"]
    assert result["requested_activity_id"] == "A-1010"
    assert result["not_found_reason"] is None
    assert result["refusal"] is None
    row = result["rows"][0]
    assert row["kind"] == "p6_activity_master"
    assert row["contract_version"] == P6_ACTIVITY_MASTER_API_VERSION
    assert row["activity"]["name"] == "Pour footing"
    assert row["activity"]["status"] == "In Progress"
    assert row["activity"]["planned_finish"] == "2026-11-20"
    assert result["contract_version"] == ACTIVITY_READ_TOOL_CONTRACT_VERSION
    assert result["status"] == "read"
    assert result["scope"] == {"tenant_id": TENANT_ID, "project_id": PROJECT_ID}
    assert result["stated_project_revision"] == REVISION
    assert result["provenance"]["service"] == "P6ActivityMasterAPI"
    assert result["provenance"]["service_contract"] == P6_ACTIVITY_MASTER_API_VERSION
    assert result["provenance"]["read_at"] == NOW.isoformat()


def test_an_unknown_activity_is_an_answer_and_not_an_error() -> None:
    unit = _Unit()

    result = unit.answer({"activity_id": "A-9999"})

    assert result["found"] is False
    assert result["count"] == 0
    assert result["rows"] == []
    assert result["not_found_reason"] == "no_such_activity_or_hidden_by_limited_wbs_read"
    assert result["refusal"] is None, "a miss is the table's own answer, not a refusal"


def test_a_page_knob_left_at_its_default_does_not_turn_a_lookup_into_a_clarification() -> None:
    # ``resolve_request`` hands a ``sort`` to every activity sentence it can reach, so the tool
    # forgives the values it would have applied anyway and refuses only a real second selector.
    unit = _Unit()

    plain = unit.answer(
        {
            "activity_id": "A-1000",
            "sort": "activity_id",
            "direction": "asc",
            "limit": ACTIVITY_READ_DEFAULT_LIMIT,
            "offset": 0,
        }
    )
    assert plain["mode"] == "single"
    assert plain["found"] is True

    for payload, offender in (
        ({"activity_id": "A-1000", "wbs_id": "WBS-1"}, "wbs_id"),
        ({"activity_id": "A-1000", "status": "in progress"}, "status"),
        ({"activity_id": "A-1000", "search": "pour"}, "search"),
        ({"activity_id": "A-1000", "sort": "percent_complete"}, "sort"),
        ({"activity_id": "A-1000", "limit": 5}, "limit"),
    ):
        with pytest.raises(AIActionRuntimeError) as excinfo:
            unit.answer(payload)
        assert str(excinfo.value) == (
            "AI_ACTION_ACTIVITY_READ_SINGLE_ACTIVITY_SELECTORS_CONFLICT:" + offender
        )


# --------------------------------------------------------------------------- #
# Page mode: bound, order, filters, and the population beside the slice.
# --------------------------------------------------------------------------- #


def test_the_default_page_names_every_row_and_is_not_marked_truncated() -> None:
    unit = _Unit()

    result = unit.answer({})

    assert result["kind"] == "activity_page"
    assert result["mode"] == "page"
    assert unit.ids(result) == ALL_IDS
    assert result["count"] == 5
    assert result["matched_activity_count"] == 5
    assert result["project_activity_count"] == 5
    assert result["truncated"] is False
    assert result["layout"] == {
        "sort": "activity_id",
        "direction": "asc",
        "offset": 0,
        "limit": ACTIVITY_READ_DEFAULT_LIMIT,
        "filters": {"wbs_id": None, "status": None, "status_code": None, "search": None},
    }


def test_a_bounded_page_carries_the_population_the_slice_hides() -> None:
    unit = _Unit()

    first = unit.answer({"limit": 2})
    second = unit.answer({"limit": 2, "offset": 2})
    tail = unit.answer({"limit": 2, "offset": 4})
    beyond = unit.answer({"offset": 90})

    assert unit.ids(first) == ["A-1000", "A-1010"]
    assert first["count"] == 2 <= first["layout"]["limit"]
    assert first["matched_activity_count"] == 5
    assert first["truncated"] is True
    assert unit.ids(second) == ["A-1020", "B-2000"]
    assert unit.ids(tail) == ["C-3000"]
    assert tail["truncated"] is False, "the last partial page is not a truncated one"
    assert beyond["rows"] == []
    assert beyond["count"] == 0
    assert beyond["matched_activity_count"] == 5, "an empty tail is not an empty table"
    assert beyond["truncated"] is False


@pytest.mark.parametrize(
    ("sort", "ascending", "descending"),
    [
        ("activity_id", ALL_IDS, ["C-3000", "B-2000", "A-1020", "A-1010", "A-1000"]),
        # ISO dates order as strings and ``A-1000`` has none at all, so it sits after the latest
        # in either direction: a reversed page is not a mirrored list.
        ("planned_finish",
         ["C-3000", "A-1020", "A-1010", "B-2000", "A-1000"],
         ["B-2000", "A-1010", "A-1020", "C-3000", "A-1000"]),
        ("percent_complete",
         ["B-2000", "A-1010", "A-1020", "C-3000", "A-1000"],
         ["C-3000", "A-1020", "A-1010", "B-2000", "A-1000"]),
        # Five days is held by two activities, and their id order survives the reversal: the tie
        # breaker is the id ascending, never the store's row order.
        ("duration_value",
         ["C-3000", "B-2000", "A-1010", "A-1020", "A-1000"],
         ["A-1000", "A-1010", "A-1020", "B-2000", "C-3000"]),
        ("name",
         ["A-1020", "B-2000", "A-1000", "A-1010", "C-3000"],
         ["C-3000", "A-1010", "A-1000", "B-2000", "A-1020"]),
        ("status",
         ["C-3000", "A-1010", "A-1020", "A-1000", "B-2000"],
         ["A-1000", "B-2000", "A-1010", "A-1020", "C-3000"]),
        # ``WBS-1``, then its child twice in id order, then ``WBS-2``; the unassigned row is blank.
        ("wbs_id",
         ["A-1000", "A-1010", "A-1020", "B-2000", "C-3000"],
         ["B-2000", "A-1010", "A-1020", "A-1000", "C-3000"]),
        ("remaining_duration",
         ["C-3000", "A-1020", "A-1010", "B-2000", "A-1000"],
         ["A-1010", "B-2000", "A-1020", "C-3000", "A-1000"]),
        # Nothing is stored on this field for any row, so both directions are the id order:
        # blanks never jump to the front when the caller reverses the sort.
        ("actual_start", ALL_IDS, ALL_IDS),
    ],
)
def test_the_order_is_the_stored_values_order_and_is_reproducible(
    sort: str, ascending: list[str], descending: list[str]
) -> None:
    unit = _Unit()

    up = unit.answer({"sort": sort, "direction": "asc"})
    down = unit.answer({"sort": sort, "direction": "desc"})

    assert unit.ids(up) == ascending
    assert unit.ids(down) == descending
    assert up["layout"] == {
        "sort": sort,
        "direction": "asc",
        "offset": 0,
        "limit": ACTIVITY_READ_DEFAULT_LIMIT,
        "filters": {"wbs_id": None, "status": None, "status_code": None, "search": None},
    }
    assert down["layout"]["direction"] == "desc"
    assert down["matched_activity_count"] == 5
    assert up["count"] == down["count"] == 5
    # Asking twice returns the same list; nothing about the store's row order leaks in.
    assert unit.ids(unit.answer({"sort": sort, "direction": "asc"})) == ascending


def test_the_sort_keys_and_choices_reach_the_enum_from_either_spelling() -> None:
    unit = _Unit()

    assert unit.answer({"sort": "percent complete"})["layout"]["sort"] == "percent_complete"
    assert unit.answer({"sort": "ACTIVITY_ID"})["layout"]["sort"] == "activity_id"
    assert unit.answer({"status_code": "What If"})["layout"]["filters"]["status_code"] == "what-if"
    assert unit.answer({"status": "COMPLETED"})["layout"]["filters"]["status"] == "completed"


def test_each_filter_selects_the_rows_the_activity_table_would_show() -> None:
    unit = _Unit()

    assert unit.ids(unit.answer({"wbs_id": "WBS-1.1"})) == ["A-1010", "A-1020"]
    assert unit.ids(unit.answer({"status": "not started"})) == ["A-1000", "B-2000"]
    assert unit.ids(unit.answer({"status": "In Progress"})) == ["A-1010", "A-1020"]
    # The stored spelling is ``What-If``; the table's filter offers "what if", and the folded
    # comparison has to bridge that separator rather than the caller's typing.
    assert unit.ids(unit.answer({"status_code": "what if"})) == ["A-1020"]
    assert unit.ids(unit.answer({"status_code": "planned"})) == ["A-1000"]
    assert unit.ids(unit.answer({"search": "pour"})) == ["A-1010"]
    assert unit.ids(unit.answer({"search": "STL"})) == ["B-2000"], "the short name is searchable"
    assert unit.ids(unit.answer({"search": "a-10"})) == ["A-1000", "A-1010", "A-1020"]
    assert unit.ids(unit.answer({"search": "forms"})) == ["A-1000"]
    combined = unit.answer({"wbs_id": "WBS-1.1", "status": "in progress", "limit": 1})
    assert unit.ids(combined) == ["A-1010"]
    assert combined["matched_activity_count"] == 2
    assert combined["project_activity_count"] == 5
    assert combined["truncated"] is True


def test_a_filter_that_matches_nothing_says_zero_rather_than_failing() -> None:
    unit = _Unit()

    result = unit.answer({"search": "demolition"})

    assert result["rows"] == []
    assert result["count"] == 0
    assert result["matched_activity_count"] == 0
    assert result["project_activity_count"] == 5
    assert result["truncated"] is False
    assert result["refusal"] is None


# --------------------------------------------------------------------------- #
# Refusals that must happen before any store is opened.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"sort": "cost"}, "AI_ACTION_ACTIVITY_READ_SORT_INVALID"),
        ({"sort": ""}, "AI_ACTION_ACTIVITY_READ_SORT_INVALID"),
        ({"direction": "sideways"}, "AI_ACTION_ACTIVITY_READ_DIRECTION_INVALID"),
        ({"status": "on hold"}, "AI_ACTION_ACTIVITY_READ_STATUS_INVALID"),
        # ``Completed`` is an Activity.Status value, never a Status Code; the closed set refuses
        # it instead of silently answering with every row.
        ({"status_code": "completed"}, "AI_ACTION_ACTIVITY_READ_STATUS_CODE_INVALID"),
        ({"limit": 0}, "AI_ACTION_ACTIVITY_READ_LIMIT_INVALID"),
        ({"limit": ACTIVITY_READ_MAX_LIMIT + 1}, "AI_ACTION_ACTIVITY_READ_LIMIT_INVALID"),
        ({"limit": "20"}, "AI_ACTION_ACTIVITY_READ_LIMIT_INVALID"),
        ({"limit": True}, "AI_ACTION_ACTIVITY_READ_LIMIT_INVALID"),
        ({"offset": -1}, "AI_ACTION_ACTIVITY_READ_OFFSET_INVALID"),
        ({"offset": ACTIVITY_READ_MAX_OFFSET + 1}, "AI_ACTION_ACTIVITY_READ_OFFSET_INVALID"),
        ({"search": "x" * (ACTIVITY_READ_SEARCH_MAX_CHARS + 1)}, "AI_ACTION_ACTIVITY_READ_SEARCH_INVALID"),
        ({"wbs_id": "   "}, "AI_ACTION_ACTIVITY_READ_WBS_ID_INVALID"),
        ({"activity_id": ""}, "AI_ACTION_ACTIVITY_READ_ACTIVITY_ID_INVALID"),
        ({"budget": "1000"}, "AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID:budget"),
        ({"group_by": "wbs"}, "AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID:group_by"),
        ({"limit": 5, "budget": 1}, "AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID:budget"),
        ({"duration_value": 5}, "AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED:duration_value"),
        (
            {"activity_id": "A-1000", "percent_complete": 50, "name": "Renamed"},
            "AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED:name,percent_complete",
        ),
        ({"status_code": "active", "actual_finish": "2026-12-01"}, "AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED:actual_finish"),
    ],
)
def test_a_request_outside_the_table_is_refused_by_name(payload: dict, code: str) -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer(payload)

    assert str(excinfo.value) == code


def test_a_grouped_answer_is_refused_because_the_service_returns_no_groups() -> None:
    # Help's sentence offers filter, sort *and* group. The first two reach the rows through
    # ``P6ActivityMasterAPI``; grouping would be this tool's own invention over an unbounded list,
    # so the capability states what it does not do rather than quietly doing something else.
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer({"group": "wbs"})

    assert "AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID:group" in str(excinfo.value)
    assert "it does not group by WBS" in unit.tool.description


def test_the_revision_the_runtime_states_has_to_be_the_revisions_own_token() -> None:
    unit = _Unit()

    # The boundary in front of the tool is the stricter of the two: a revision that is not a
    # non-empty string never reaches the read at all (``ai_action_boundary.py:42``), so
    # ``_read_revision``'s tolerance of an integer is unreachable through a real execution.
    for revision in ("", 1, 1.5, True):
        with pytest.raises(AIActionBoundaryError) as boundary:
            unit.answer({}, context=_context(revision=revision))
        assert str(boundary.value) == "INVALID_AI_ACTION_PROJECT_REVISION_ID"

    # What the boundary does let through, the tool still canonicalises. ``07`` and ``+7`` parse as
    # seven; the read selects rows *on* the revision, so a token that needs padding is not the
    # revision the runtime claims the caller holds. ``None`` is the one value the boundary skips.
    for revision in ("abc", "07", "+7", "-7", None):
        with pytest.raises(AIActionRuntimeError) as excinfo:
            unit.answer({}, context=_context(revision=revision))
        assert str(excinfo.value) == "AI_ACTION_ACTIVITY_READ_PROJECT_REVISION_INVALID"

    assert unit.answer({})["stated_project_revision"] == 1


def test_a_proposal_that_is_not_the_callers_own_is_refused_before_the_read() -> None:
    unit = _Unit()

    for changes in (
        {"project_id": "other-project"},
        {"tenant_id": "other-tenant"},
        {"requested_by": "user-2"},
        {"project_revision_id": "9"},
    ):
        with pytest.raises(AIActionRuntimeError) as excinfo:
            unit.answer(
                {"activity_id": "A-1000"},
                proposal=_proposal(unit.tool, unit.context, **changes),
            )
        assert str(excinfo.value) == "AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH"


def test_a_transaction_manager_pointing_elsewhere_is_refused_at_build_time() -> None:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    _seed(connection)
    api = P6ActivityMasterAPI(
        SQLiteActivityMasterRepository(connection), default_project_policy()
    )

    other = sqlite3.connect(":memory:")
    with pytest.raises(AIActionRuntimeError) as mismatched:
        build_activity_read_tool(
            activity_api=api,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
            transaction_manager=SQLiteTransactionManager(other),
        )
    assert str(mismatched.value) == "AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH"

    with pytest.raises(AIActionRuntimeError) as unshared:
        build_activity_read_tool(
            activity_api=api,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(other),
            transaction_manager=SQLiteTransactionManager(connection),
        )
    assert str(unshared.value) == "AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH"


# --------------------------------------------------------------------------- #
# What the store itself says back.
# --------------------------------------------------------------------------- #


def test_a_stale_revision_answers_differently_on_the_two_paths_and_says_which() -> None:
    # Measured, not assumed: ``SQLiteActivityMasterRepository.list`` selects on
    # ``project_revision`` (``activity_master_repository.py:632``) while ``get`` selects on the id
    # alone and then compares (same module, line 623). The envelope states the revision, so an
    # empty page is never mistaken for a conflict and a conflict is never smoothed into a page.
    unit = _Unit()
    stale = _context(revision="7")

    page = unit.answer({"limit": 3}, context=stale)
    single = unit.answer({"activity_id": "A-1000"}, context=stale)

    assert page["stated_project_revision"] == 7
    assert page["rows"] == []
    assert page["matched_activity_count"] == 0
    assert page["project_activity_count"] == 0
    assert page["refusal"] is None
    assert single["stated_project_revision"] == 7
    assert single["refusal"] == {
        "category": "activity_master",
        "code": "REVISION_CONFLICT",
        "retryable": False,
    }
    assert single["rows"] == []
    assert single["found"] is False
    assert single["kind"] == "activity_row"
    assert single["mode"] == "single"


def test_a_policy_that_refuses_the_caller_keeps_the_services_own_words() -> None:
    unit = _Unit(roles=frozenset())

    result = unit.answer({})

    assert result["refusal"] == {
        "category": "authorization",
        "code": "ACTIVITY_TOOL_NOT_AUTHORIZED_BY_SERVICE",
        "service_message": "authorization denied for permission=project.read",
        "retryable": False,
    }
    assert result["count"] == 0
    assert result["rows"] == []


def test_a_driver_failure_is_not_dressed_up_as_an_empty_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit = _Unit()

    def explode(self, scope, *, auth_context=None):  # noqa: ANN001
        raise sqlite3.OperationalError("no such table: activity_master")

    monkeypatch.setattr(P6ActivityMasterAPI, "list", explode)

    with pytest.raises(sqlite3.OperationalError):
        unit.answer({})


def test_the_refusal_classifier_covers_a_closed_set_only() -> None:
    # Anything the two excepted types do not cover is an infrastructure failure: it reaches the
    # runtime, which records the real cause, rather than this tool answering "no activities".
    assert _read_refusal(ActivityPersistenceError("REVISION_CONFLICT")) == {
        "category": "activity_master",
        "code": "REVISION_CONFLICT",
        "retryable": False,
    }
    assert _read_refusal(ActivityPersistenceError("")) == {
        "category": "activity_master",
        "code": "ACTIVITY_MASTER_READ_FAILED",
        "retryable": False,
    }
    assert _read_refusal(AuthorizationError("authorization denied for permission=project.read"))[
        "category"
    ] == "authorization"

    class Unexpected(RuntimeError):
        pass

    with pytest.raises(AssertionError) as excinfo:
        _read_refusal(Unexpected("driver said something else"))  # type: ignore[arg-type]
    assert "ACTIVITY_READ_REFUSAL_UNCLASSIFIED:Unexpected" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# The grant a runtime context cannot carry.
# --------------------------------------------------------------------------- #


def test_limited_wbs_read_narrows_the_assistant_when_the_membership_row_is_applied() -> None:
    hydrated = _Unit(
        project_access=_Access(
            _grant(level="limited_wbs_read", wbs_scope_limited=True, wbs_roots=("WBS-1.1",))
        )
    )
    bare = _Unit()

    # A grant on ``WBS-1.1`` walks *down* only: the parent ``WBS-1`` that owns it is not visible,
    # the sibling branch ``WBS-1.2`` is not, and the row on no branch at all stays visible
    # (``visible_wbs_ids``, ``project_collaboration.py:88``; ``p6_activity_master_api.py:208``).
    scoped = hydrated.answer({})
    unscoped = bare.answer({})

    assert hydrated.ids(scoped) == ["A-1010", "A-1020", "C-3000"]
    assert "A-1000" not in hydrated.ids(scoped), "an ancestor branch is not a descendant"
    assert "B-2000" not in hydrated.ids(scoped)
    assert scoped["project_activity_count"] == 3
    assert scoped["provenance"]["membership_grant_available"] is True
    assert scoped["provenance"]["wbs_scope_limited"] is True
    # A role-token session with no membership service sees the whole project, and the envelope
    # says the grant was never there rather than implying that it was.
    assert bare.ids(unscoped) == ALL_IDS
    assert unscoped["provenance"]["membership_grant_available"] is False
    assert unscoped["provenance"]["wbs_scope_limited"] is False
    assert hydrated.access.calls == [(TENANT_ID, PROJECT_ID, "user-1")]  # type: ignore[union-attr]
    assert bare.access is None


def test_a_grant_that_narrows_nothing_leaves_the_whole_table_visible() -> None:
    unit = _Unit(project_access=_Access(_grant(level="read")))

    result = unit.answer({})

    assert unit.ids(result) == ALL_IDS
    assert result["provenance"]["membership_grant_available"] is True
    assert result["provenance"]["wbs_scope_limited"] is False, "level read is not a branch grant"


def test_a_grant_on_the_root_branch_carries_every_branch_below_it() -> None:
    root = _Unit(
        project_access=_Access(
            _grant(level="limited_wbs_read", wbs_scope_limited=True, wbs_roots=("WBS-1",))
        )
    )

    result = root.answer({})

    # Narrowing is real here - ``wbs_scope_limited`` is True and the grant was consulted - and the
    # answer still covers the project, because both other branches hang below the granted root.
    assert root.ids(result) == ALL_IDS
    assert result["provenance"]["wbs_scope_limited"] is True
    assert result["project_activity_count"] == 5
    assert root.access.calls == [(TENANT_ID, PROJECT_ID, "user-1")]  # type: ignore[union-attr]


def test_an_api_without_the_wbs_repository_narrows_to_the_named_branch_alone() -> None:
    # ``p6_activity_master_api.py:123``: with no WBS repository the visibility set is exactly the
    # roots, so a grant on ``WBS-1`` no longer carries ``WBS-1.1`` or ``WBS-1.2`` down with it.
    # That is a surface-wiring difference in what the deployment handed the API, not a second rule
    # about who may read what; both real surfaces do wire it, so neither of them reads this way
    # (``production_runtime.py:1495``, ``preview/runtime.py:2574`` — the assistant's own preview
    # construction, inside ``if ai_actions_enabled:`` above the ``build_ai_action_tools`` call).
    exact = _Unit(
        wbs_repository=False,
        project_access=_Access(
            _grant(level="limited_wbs_read", wbs_scope_limited=True, wbs_roots=("WBS-1",))
        ),
    )

    result = exact.answer({})

    assert exact.ids(result) == ["A-1000", "C-3000"]
    assert result["project_activity_count"] == 2
    assert result["provenance"]["wbs_scope_limited"] is True


def test_a_hidden_activity_is_indistinguishable_from_a_missing_one_on_either_path() -> None:
    unit = _Unit(
        project_access=_Access(
            _grant(level="limited_wbs_read", wbs_scope_limited=True, wbs_roots=("WBS-1.1",))
        )
    )

    hidden = unit.answer({"activity_id": "B-2000"})
    absent = unit.answer({"activity_id": "A-9999"})

    assert hidden["found"] is False
    assert hidden["rows"] == []
    assert hidden["not_found_reason"] == absent["not_found_reason"]
    assert hidden["refusal"] == absent["refusal"] is None
    assert {k: v for k, v in hidden.items() if k != "requested_activity_id"} == {
        k: v for k, v in absent.items() if k != "requested_activity_id"
    }, "the answer differs only in the id the caller named"


def test_the_account_type_the_session_carries_is_the_one_the_service_decides_on() -> None:
    # ``application/authorization.py:473``: a migrated Pro User with no membership row holds
    # nothing in this project even while a stale ``project_admin`` token is still on the session.
    # Before this tool passed ``account_type`` at all, the role token alone decided the read.
    class _NoRow:
        def __init__(self) -> None:
            self.calls = 0

        def grant_for(self, tenant_id: str, project_id: str, user_id: str):
            self.calls += 1
            return None

    access = _NoRow()
    hydrated = _Unit(account_type="pro_user", project_access=access)
    bare = _Unit(account_type="pro_user")
    owner = _Unit(
        account_type="pro_user",
        project_access=_Access(_grant(level="write", is_owner=True)),
    )

    refused = hydrated.answer({})
    assert refused["refusal"] is not None
    assert refused["refusal"]["code"] == "ACTIVITY_TOOL_NOT_AUTHORIZED_BY_SERVICE"
    assert refused["count"] == 0
    assert access.calls == 1

    # The column is authoritative with or without a membership service here: a Pro User session
    # that states itself as such holds nothing in the project until a row says otherwise. Passing
    # ``account_type`` through is what makes the assistant agree with the browser.
    assert bare.answer({})["refusal"] is not None
    assert bare.answer({})["refusal"]["code"] == "ACTIVITY_TOOL_NOT_AUTHORIZED_BY_SERVICE"
    assert bare.answer({})["provenance"]["membership_grant_available"] is False
    # A session that predates the column - no account type at all - keeps its role tokens.
    legacy = _Unit()
    assert legacy.answer({})["count"] == 5
    # The same Pro User with its owner row reads its own project whole.
    assert owner.ids(owner.answer({})) == ALL_IDS


# --------------------------------------------------------------------------- #
# Through the runtime: one turn, JSON safety, the audit trail, and nothing written.
# --------------------------------------------------------------------------- #


def _runtime(*, grants=None, project_access: object | None = None) -> dict:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    _seed(connection)
    runtime = build_activity_read_runtime(
        activity_master_repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=default_project_policy(),
        permission_adapter=UserConfiguredAIActionPermissionAdapter(
            lambda: (
                (
                    AIActionPermissionGrant(
                        subject_id="user-1",
                        tenant_id=TENANT_ID,
                        project_id=PROJECT_ID,
                        project_revision_id=str(REVISION),
                        resource_domain="activities",
                        operation="read",
                        tool_name="activity.read",
                    ),
                )
                if grants is None
                else grants
            )
        ),
        transaction_manager=SQLiteTransactionManager(connection),
        wbs_repository=SQLiteWBSMasterRepository(connection),
        project_access=project_access,
    )
    return {"runtime": runtime, "conn": connection, "context": _context()}


def _counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {
        name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        for name in (
            "activity_master",
            "wbs_master",
            "ai_action_proposals",
            "ai_action_audit_events",
            "ai_action_tool_idempotency",
        )
    }


def test_the_assistant_answers_the_table_in_one_turn(setup: dict) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message='/activity.read {"limit": 2, "status": "not started"}',
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["kind"] == "activity_page"
    assert [row["activity"]["activity_id"] for row in result["rows"]] == ["A-1000", "B-2000"]
    assert result["count"] == 2
    assert result["matched_activity_count"] == 2
    assert result["project_activity_count"] == 5
    assert result["layout"]["filters"]["status"] == "not started"
    assert result["truncated"] is False


def test_the_answer_is_json_safe_over_the_rows_it_hands_back() -> None:
    unit = _Unit()

    page = unit.answer({"sort": "percent_complete", "limit": 3})
    round_tripped = json.loads(json.dumps(page))

    assert round_tripped == page, "the DTO needs no second conversion for the assistant"
    assert isinstance(round_tripped["rows"][0]["activity"]["duration_value"], str)
    assert [row["activity"]["activity_id"] for row in round_tripped["rows"]] == [
        "B-2000",
        "A-1010",
        "A-1020",
    ]


def test_a_read_is_audited_and_cannot_be_replayed(setup: dict) -> None:
    runtime, conn, context = setup["runtime"], setup["conn"], setup["context"]
    stored = runtime.propose(context=context, tool_name="activity.read", payload={"limit": 1})
    proposal_id = stored.proposal.proposal_id
    executed = runtime.execute(context, proposal_id)

    assert executed.status == "executed"
    assert executed.result is not None and executed.result["count"] == 1

    events = [
        row[0]
        for row in conn.execute(
            "SELECT event_type FROM ai_action_audit_events WHERE proposal_id = ? "
            "ORDER BY happened_at",
            (proposal_id,),
        ).fetchall()
    ]
    assert "proposal_created" in events
    assert "execution_succeeded" in events
    assert "decision" not in events, "an unattended read waits for nobody"
    with pytest.raises(AIActionRuntimeError) as replay:
        runtime.execute(context, proposal_id)
    assert "AI_ACTION_PROPOSAL_NOT_APPROVED" in str(replay.value)


def test_reading_the_table_writes_nothing_to_any_register(setup: dict) -> None:
    runtime, conn, context = setup["runtime"], setup["conn"], setup["context"]
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
    before = _counts(conn)

    for payload in (
        {},
        {"activity_id": "A-1010"},
        {"status": "in progress", "sort": "planned_finish", "direction": "desc"},
        {"search": "pour"},
    ):
        assert runtime.execute(
            context,
            runtime.propose(
                context=context, tool_name="activity.read", payload=payload
            ).proposal.proposal_id,
        ).status == "executed"
    assert orchestrator.turn(
        context, user_message="/activity.read", language="en"
    ).kind == "answer"

    after = _counts(conn)
    assert after["activity_master"] == before["activity_master"] == 5
    assert after["wbs_master"] == before["wbs_master"] == 3
    assert after["ai_action_proposals"] == before["ai_action_proposals"] + 5
    assert after["ai_action_audit_events"] > before["ai_action_audit_events"]
    # The rows are untouched, not merely equal in number: the same bytes come back.
    stored = SQLiteActivityMasterRepository(conn).list(
        BackendScope(TENANT_ID, PROJECT_ID, REVISION)
    )
    assert [item.activity_id for item in stored] == ALL_IDS
    assert [item.percent_complete for item in stored] == [None, 40.0, 75.0, 0.0, 100.0]


def test_a_subject_without_the_read_grant_never_reaches_the_store() -> None:
    setup = _runtime(grants=())
    runtime, conn, context = setup["runtime"], setup["conn"], setup["context"]

    with pytest.raises(AIActionRuntimeError) as excinfo:
        runtime.propose(context=context, tool_name="activity.read", payload={})

    assert "AI_TOOL_NOT_PERMITTED" in str(excinfo.value)
    assert conn.execute("SELECT count(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_the_runtime_refuses_a_repository_of_an_unknown_store_engine(tmp_path) -> None:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    _seed(connection)

    class _ForeignRepository:
        """Same connection identity, none of the SQLite repository's type.

        The read itself needs no DDL, which is why the deployed Postgres runtime can carry it;
        this composition still refuses to guess which idempotency and audit stores to build.
        """

        connection = None

        def list(self, scope):  # noqa: ANN001
            raise AssertionError("must not be reached")

    foreign = _ForeignRepository()
    foreign.connection = connection

    with pytest.raises(AIActionRuntimeError) as excinfo:
        build_activity_read_runtime(
            activity_master_repository=foreign,  # type: ignore[arg-type]
            authorization_policy=default_project_policy(),
            permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: ()),
            transaction_manager=SQLiteTransactionManager(connection),
        )

    assert str(excinfo.value) == "AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_UNSUPPORTED"


@pytest.fixture
def setup(request: pytest.FixtureRequest) -> dict:
    access = getattr(request, "param", None)
    return _runtime(project_access=access)
