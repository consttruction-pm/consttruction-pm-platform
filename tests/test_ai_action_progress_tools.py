"""``progress.read`` and ``tracking.read``: the assistant reads the two progress surfaces.

The roadmap's open-family list (``AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:853``) names
``progress.read``/``tracking.read`` as the bounded read pair after the knowledge corpus. Both
surfaces already answered in the browser -- the Update Progress dialog at
``/api/projects/<id>/p6/update-progress`` and the tracking projection at
``/api/projects/<id>/tracking/read`` -- and neither had a code path from the assistant.

What this suite holds the pair to:

* the objects are the deployment's own. Both services come from the composition helpers
  :func:`compose_update_progress_service` and :func:`compose_tracking_read_api` over real SQLite
  repositories, so a receipt written by the dialog's Apply is a row the assistant reports without
  either side knowing about the other;
* the page is bounded and the bound is *named*: ``count`` never outruns ``limit``, and the
  projection's own total sits beside it so ten rows cannot read as a hundred and eighty;
* what a text page leaves out is stated, not hidden, and a service refusal keeps the service's own
  code rather than being smoothed into a generic one;
* nothing writes. The register's row counts are measured before and after, with an Apply first so
  there is a row that a write could have moved.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_progress_tools import (
    DEFAULT_PROGRESS_RUNS,
    DEFAULT_TRACKING_ROWS,
    MAX_LIST_LIMIT,
    MAX_PROGRESS_RUNS,
    MAX_TRACKING_GROUPS,
    MAX_TRACKING_ROWS,
    MAX_TRACKING_WARNING_IDS,
    PROGRESS_TOOL_CONTRACT_VERSION,
    PROGRESS_TOOL_NAMES,
    TRACKING_OMITTED_SECTIONS,
    ProgressToolDependencies,
    build_progress_read_tool,
    build_progress_tools,
    build_tracking_read_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.production_composition import (
    compose_tracking_read_api,
    compose_update_progress_service,
)
from construction_pm.p6_general_settings import (
    GeneralSettings,
    P6GeneralSettingsPolicy,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
    PercentCompleteType,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import CalendarReference
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.tracking_read_model import (
    TRACKING_READ_MODEL_VERSION,
    TrackingReadAPI,
    TrackingReadModelError,
    TrackingRequest,
)
from construction_pm.update_progress import (
    P6_UPDATE_PROGRESS_CONTRACT,
    RECALCULATE_ALWAYS,
    UpdateProgressError,
)
from construction_pm.update_progress_persistence import (
    SUMMARY_COLUMNS,
    SQLiteUpdateProgressRunStore,
)
from construction_pm.wbs_master_repository import WBSMaster, WBSParentKind

TENANT_ID = "t-progress"
PROJECT_ID = "p-progress"
REVISION = "7"
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, 7)
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


class _Clock:
    """The deployment's ``Clock`` shape: an object the composition helpers read ``.now`` from."""

    def __init__(self, moment: datetime = NOW) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment

# The published projection Update Progress reads its early dates from, in the shape the fact
# adapter accepts: ``activities`` keyed by activity id with start/finish/early/late dates.
SCHEDULE_DATA = {
    "project_finish": "2026-03-31",
    "activities": {
        "A100": {
            "start": "2026-01-05",
            "finish": "2026-02-05",
            "early_start": "2026-01-05",
            "early_finish": "2026-02-05",
            "late_start": "2026-01-08",
            "late_finish": "2026-02-08",
        },
        "A200": {
            "start": "2026-01-10",
            "finish": "2026-01-20",
            "early_start": "2026-01-10",
            "early_finish": "2026-01-20",
            "late_start": "2026-01-10",
            "late_finish": "2026-01-20",
        },
        "A300": {
            "start": "2026-02-20",
            "finish": "2026-03-05",
            "early_start": "2026-02-20",
            "early_finish": "2026-03-05",
            "late_start": "2026-02-25",
            "late_finish": "2026-03-10",
        },
    },
}

# What the tracking window reads: the same three activities, with the fields a published CPM run
# carries (status, float, critical) that the fact adapter above does not need.
TRACK_FACTS = {
    "calculation_run_identity": "run-track-1",
    "project_finish": "2026-03-31",
    "diagnostics": [],
    "activities": {
        "A100": {
            "start": "2026-01-05",
            "finish": "2026-02-05",
            "early_start": "2026-01-05",
            "early_finish": "2026-02-05",
            "late_start": "2026-01-08",
            "late_finish": "2026-02-08",
            "total_float": 3,
            "free_float": 1,
            "critical": False,
            "status": "Completed",
            "duration": 20,
        },
        "A200": {
            "start": "2026-01-10",
            "finish": "2026-01-20",
            "early_start": "2026-01-10",
            "early_finish": "2026-01-20",
            "total_float": 0,
            "free_float": 0,
            "critical": True,
            "status": "In Progress",
            "duration": 8,
        },
        "A300": {
            "start": "2026-02-20",
            "finish": "2026-03-05",
            "early_start": "2026-02-20",
            "early_finish": "2026-03-05",
            "total_float": 12,
            "status": "Not Started",
            "duration": 11,
        },
    },
}


def _settings(data_date: date = date(2026, 1, 15)) -> ProjectScheduleSettings:
    return ProjectScheduleSettings(
        scope=SCOPE,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference(
            "CAL-PROJECT", "v3", "working-day", CalendarSystem.GREGORIAN
        ),
        project_start=date(2026, 1, 1),
        project_finish=date(2026, 3, 31),
        schedule_options=ScheduleOptions(data_date=data_date),
        project_leveling_priority=23,
    )


def _activity(activity_id: str, **kwargs) -> ActivityMaster:
    values: dict = dict(
        scope=SCOPE,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal("20"),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=ActivityDurationType.FIXED_UNITS,
        remaining_duration=10,
        original_duration=20,
        status=ActivityStatus.NOT_STARTED,
        status_code=ActivityStatusCode.PLANNED,
        percent_complete_type=PercentCompleteType.DURATION,
    )
    values.update(kwargs)
    return ActivityMaster(**values)


def _ladder(count: int) -> dict[str, dict[str, str]]:
    """Activities whose early finish keeps receding, so the dialog can be Applied repeatedly.

    Every Apply rewrites Remaining Duration as ``early_finish - new_data_date``. Once the three
    seeded early finishes are all in the past the plan holds no changed row and Apply answers
    UPDATE_PROGRESS_NOTHING_TO_APPLY, which is the service being correct, not the harness failing.
    A monthly ladder is therefore what lets the register hold more rows than the assistant's page
    bound, which is the only thing the bound can be measured against.
    """

    out: dict[str, dict[str, str]] = {}
    for index in range(count):
        start = (date(2026, 3, 1) + timedelta(days=31 * index)).isoformat()
        finish = (date(2026, 3, 1) + timedelta(days=31 * (index + 1))).isoformat()
        out[f"L{index:03d}"] = {
            "start": start,
            "finish": finish,
            "early_start": start,
            "early_finish": finish,
            "late_start": start,
            "late_finish": finish,
        }
    return out


def _auth() -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        user_id="progress-user",
        roles=frozenset({"project_admin"}),
    )


class _Stores:
    """One SQLite database, both canonical objects, composed the way the deployment composes them."""

    def __init__(self, *, track_facts: object = TRACK_FACTS, ladder: int = 0) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.activities = SQLiteActivityMasterRepository(self.connection)
        self.settings = SQLiteProjectScheduleSettingsRepository(self.connection)
        self.assignments = SQLiteP6ResourceAssignmentRepository(self.connection)
        self.settings.save(_settings())
        for activity_id in ("A100", "A200", "A300"):
            self.activities.save(_activity(activity_id))
        self._ladder = _ladder(ladder)
        for activity_id, fact in self._ladder.items():
            self.activities.save(
                _activity(
                    activity_id,
                    name=f"ladder {activity_id}",
                    planned_finish=date.fromisoformat(fact["early_finish"]),
                )
            )
        self.assignments.upsert(
            P6ResourceAssignment(
                scope=SCOPE,
                assignment_id="RA1",
                activity_id="A100",
                resource_id="crew",
                units=Decimal("40"),
                actual_units=Decimal("0"),
                remaining_units=Decimal("20"),
            )
        )
        # Seeding ends on a committed boundary: the service joins an ambient transaction, so an
        # uncommitted seed would make a rolled-back write readable and prove nothing.
        self.connection.commit()
        self.baseline = self.current_revision()
        self.clock = _Clock(NOW)
        self.facts_calls: list = []
        self.track_calls: list = []
        self.service = compose_update_progress_service(
            activities=self.activities,
            settings_repository=self.settings,
            assignments=self.assignments,
            # The assistant's instance. ``progress_api`` exists to append progress events, which a
            # read never does; the dialog's own instance, built by this same helper, keeps it.
            progress_api=None,
            schedule_facts_provider=self._facts,
            calendar_registry_factory=None,
            authorization_policy=default_project_policy(),
            # The helper takes a Clock *object* and reads ``.now`` off it, which is what the
            # deployment passes; the tool's own dependency takes the bound method.
            clock=self.clock,
        )
        self.tracking = compose_tracking_read_api(
            activity_master_repository=self.activities,
            schedule_facts_provider=self._track_facts,
            authorization_policy=default_project_policy(),
        )
        # What the assistant reaches for, as opposed to what the dialog reaches for. ``row`` and
        # ``list_runs`` are the only two service methods the read tool is allowed to call, so a
        # refusal that happens in ``validate_payload`` has to leave this list empty.
        self.service_reads: list[str] = []
        self.service_seen = _CountedService(self.service, self.service_reads)
        self.runs = SQLiteUpdateProgressRunStore(self.connection)
        self._track_seed = track_facts

    # The projection shape each family expects, served from one place so a test can break either.
    def _facts(self, scope, auth_context=None):
        self.facts_calls.append((scope, auth_context))
        activities = {
            activity_id: dict(fact)
            for activity_id, fact in SCHEDULE_DATA["activities"].items()
        }
        activities.update(
            {activity_id: dict(fact) for activity_id, fact in self._ladder.items()}
        )
        return {"project_finish": SCHEDULE_DATA["project_finish"], "activities": activities}

    def _track_facts(self, scope, auth_context=None):
        self.track_calls.append((scope, auth_context))
        if self._track_seed is None or isinstance(self._track_seed, Exception):
            return None
        return dict(self._track_seed)

    def break_tracking(self, error: object) -> None:
        self._track_seed = error

    def current_revision(self) -> int:
        return self.settings.get(SCOPE).record_revision

    def apply_progress(self, *, new_data_date: str = "2026-01-31") -> dict:
        """One Apply through the dialog's own service -- the register's only writer."""

        # The register's run id is derived from the service clock, so two Applies at one instant
        # collide on UPDATE_PROGRESS_RUN_DUPLICATE. Advancing it is what the real deployment gets
        # from wall time, and it is the only way a page of receipts can be seeded at all.
        self.clock.moment = self.clock.moment + timedelta(minutes=1)
        receipt = self.service.run(
            SCOPE,
            new_data_date=new_data_date,
            recalculate_mode=RECALCULATE_ALWAYS,
            expected_settings_revision=self.current_revision(),
            actor_user_id="progress-user",
        )
        self.baseline = self.current_revision()
        return receipt

    def table_counts(self) -> dict[str, int]:
        names = [
            row[0]
            for row in self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        ]
        return {
            name: self.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in names
            if not name.startswith("sqlite_")
        }

    def close(self) -> None:
        self.connection.close()


class _FakeRepo:
    """Activity Master and WBS rows for a projection with a chosen number of activities."""

    def __init__(self, count: int) -> None:
        self._activities = tuple(
            _activity(
                f"A{index:03d}",
                name=f"activity {index}",
                wbs_id=f"W{index:03d}",
                planned_finish=date(2026, 1, 8 + (index % 20)),
                status=ActivityStatus.COMPLETED if index == 0 else ActivityStatus.IN_PROGRESS,
            )
            for index in range(count)
        )
        self._nodes = tuple(
            WBSMaster(
                SCOPE,
                f"W{index:03d}",
                WBSParentKind.PROJECT,
                None,
                f"1.{index}",
                f"Step {index}",
                index,
            )
            for index in range(count)
        )

    def list(self, scope):  # used through two shims below
        raise AssertionError("the read model asks for one repository at a time")

    def activities(self):
        return self._activities

    def wbs(self):
        return self._nodes


class _Listing:
    def __init__(self, rows) -> None:
        self._rows = tuple(rows)

    def list(self, scope):
        return self._rows


def _projection(count: int, *, phantom: int = 0) -> dict:
    """A published projection over ``count`` known activities plus ``phantom`` unknown ids."""

    activities = {}
    for index in range(count):
        day = 3 + (index % 20)
        activities[f"A{index:03d}"] = {
            "start": f"2026-01-{day:02d}",
            "finish": f"2026-01-{min(day + 3, 28):02d}",
            "early_start": f"2026-01-{day:02d}",
            "early_finish": f"2026-01-{min(day + 3, 28):02d}",
            "late_start": f"2026-01-{day:02d}",
            "late_finish": f"2026-01-{min(day + 3, 28):02d}",
            "total_float": index,
            "free_float": 0,
            "critical": index == 0,
            "status": "Completed" if index == 0 else "In Progress",
            "duration": 3,
        }
    for index in range(phantom):
        activities[f"GHOST{index:03d}"] = {"start": "2026-02-01", "finish": "2026-02-04"}
    return {
        "calculation_run_identity": "run-fake-1",
        "project_finish": "2026-02-06",
        "diagnostics": [],
        "activities": activities,
    }


def _tracking_api(
    *,
    count: int = 3,
    phantom: int = 0,
    facts: object = "seed",
    general_settings: object = None,
) -> TrackingReadAPI:
    """A real tracking projection, composed through the deployment's own compose helper."""

    repo = _FakeRepo(count)
    seed = _projection(count, phantom=phantom) if facts == "seed" else facts

    def provider(scope, auth_context=None):
        if seed is None or isinstance(seed, Exception):
            return None
        return dict(seed)

    api = compose_tracking_read_api(
        activity_master_repository=_Listing(repo.activities()),
        schedule_facts_provider=provider,
        authorization_policy=default_project_policy(),
        wbs_master_repository=_Listing(repo.wbs()),
        general_settings=general_settings,
    )
    assert api is not None, "a SQLite composition with a projection must build the read model"
    return api


def _context(
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    project_revision_id: str = REVISION,
    roles: frozenset[str] = frozenset({"project_admin"}),
    subject_id: str = "progress-user",
    account_type: str = "",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=project_revision_id,
        roles=roles,
        account_type=account_type,
    )


def _proposal(tool: object, context: AIActionRuntimeContext, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-progress-1",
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


class _LevelResolver:
    """A membership resolver that hands out one fixed access level."""

    def __init__(self, level: str) -> None:
        self.level = level

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        return type(
            "Grant", (), {"level": self.level, "is_owner": False, "project_id": project_id}
        )()


class _CountedService:
    """The canonical service, with its two register reads made observable.

    Every other attribute is the real one, so this is the same object the deployment hands the
    dialog -- only the calls the read tool is permitted to make are counted.
    """

    def __init__(self, target: object, calls: list[str]) -> None:
        self._target = target
        self._calls = calls

    def row(self, scope, *, project_name=None, auth_context=None):
        self._calls.append("row")
        return self._target.row(
            scope, project_name=project_name, auth_context=auth_context
        )

    def list_runs(self, scope, *, limit=None):
        self._calls.append("list_runs")
        if limit is None:
            return self._target.list_runs(scope)
        return self._target.list_runs(scope, limit=limit)

    def __getattr__(self, name):
        return getattr(self._target, name)


class _Unit:
    """The pair built over whatever canonical objects this composition actually has."""

    def __init__(
        self,
        *,
        stores: _Stores | None = None,
        update_progress_service: object = "stores",
        tracking_read_api: object = "stores",
        roles: frozenset[str] = frozenset({"project_admin"}),
        project_access: object = None,
        clock: object = None,
        account_type: str = "",
    ) -> None:
        self.stores = stores if stores is not None else _Stores()
        self.dependencies = ProgressToolDependencies(
            authorization_policy=default_project_policy(),
            update_progress_service=(
                self.stores.service if update_progress_service == "stores" else update_progress_service
            ),
            tracking_read_api=(
                self.stores.tracking if tracking_read_api == "stores" else tracking_read_api
            ),
            project_access=project_access,
            clock=clock if clock is not None else (lambda: NOW),
        )
        self.context = _context(roles=roles, account_type=account_type)
        self.tools = {
            tool.tool_name: tool
            for tool in build_progress_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.stores.connection),
                transaction_manager=object(),
            )
        }

    def answer(
        self,
        name: str,
        payload: dict,
        context: AIActionRuntimeContext | None = None,
        proposal: AIActionProposal | None = None,
    ) -> dict:
        ctx = context or self.context
        tool = self.tools[name]
        validated = dict(tool.validate_payload(payload))
        tool.validate_scope(validated, ctx)
        return dict(
            tool.execute(validated, proposal or _proposal(tool, ctx), "idem-progress", ctx)
        )

    def refuse(self, name: str, payload: dict, code: str) -> None:
        with pytest.raises(AIActionRuntimeError) as refused:
            self.tools[name].validate_payload(payload)
            self.answer(name, payload)
        assert code in str(refused.value), str(refused.value)

    def close(self) -> None:
        self.stores.close()


# --- the contract the registry checks --------------------------------------


def test_the_pair_are_reads_with_bounded_schemas() -> None:
    unit = _Unit()
    try:
        assert set(unit.tools) == set(PROGRESS_TOOL_NAMES)
        for name in PROGRESS_TOOL_NAMES:
            tool = unit.tools[name]
            assert tool.action == "read"
            assert tool.requires_human_approval is False
            assert tool.input_schema is not None
            assert tool.input_schema["type"] == "object"
            assert tool.input_schema["required"] == []
            assert tool.input_schema["additionalProperties"] is False
            # ``validate`` is what the runtime calls on boot, and it is the check that rejects a
            # description over 500 characters. Asserting it here is what keeps this family from
            # being the reason a preview runtime stops starting.
            tool.validate()
            assert len(tool.description) <= 500
        assert unit.tools["progress.read"].resource_domain == "progress"
        assert unit.tools["tracking.read"].resource_domain == "tracking"
        assert sorted(unit.tools["progress.read"].input_schema["properties"]) == ["runs"]
        assert sorted(unit.tools["tracking.read"].input_schema["properties"]) == [
            "direction",
            "group_by",
            "limit",
            "scale",
            "sort",
        ]
    finally:
        unit.close()


def test_an_absent_canonical_object_builds_no_tool_that_can_only_refuse() -> None:
    """The connector rule the schedule family already follows, measured on both halves."""

    progress_only = _Unit(tracking_read_api=None)
    tracking_only = _Unit(update_progress_service=None)
    try:
        assert set(progress_only.tools) == {"progress.read"}
        assert set(tracking_only.tools) == {"tracking.read"}
    finally:
        progress_only.close()
        tracking_only.close()

    empty = ProgressToolDependencies(authorization_policy=default_project_policy())
    assert (
        build_progress_tools(
            dependencies=empty, idempotency_store=object(), transaction_manager=object()
        )
        == ()
    )


def test_a_build_over_a_missing_object_names_the_service_that_is_absent() -> None:
    empty = ProgressToolDependencies(authorization_policy=default_project_policy())
    with pytest.raises(AIActionRuntimeError) as first:
        build_progress_read_tool(
            dependencies=empty, idempotency_store=object(), transaction_manager=object()
        )
    assert str(first.value) == "PROGRESS_TOOL_SERVICE_UNAVAILABLE"
    with pytest.raises(AIActionRuntimeError) as second:
        build_tracking_read_tool(
            dependencies=empty, idempotency_store=object(), transaction_manager=object()
        )
    assert str(second.value) == "TRACKING_TOOL_SERVICE_UNAVAILABLE"


def test_the_two_ids_answer_on_the_grant_the_services_check() -> None:
    from construction_pm.qoder_capability_registration import (
        CANONICAL_CAPABILITY_PERMISSIONS,
        canonical_permission_for,
    )

    for name in PROGRESS_TOOL_NAMES:
        assert CANONICAL_CAPABILITY_PERMISSIONS[name] == "project.read"
        assert canonical_permission_for(name) == "project.read"


# --- progress.read against the real register -------------------------------


def test_progress_read_answers_the_dialogs_own_row() -> None:
    unit = _Unit()
    try:
        row = unit.answer("progress.read", {})
        dialog = unit.stores.service.row(SCOPE, auth_context=_auth())
        assert row["status"] == "read"
        assert row["kind"] == "project_progress_state"
        assert row["contract_version"] == PROGRESS_TOOL_CONTRACT_VERSION
        assert row["refusal"] is None
        assert row["scope"] == {"tenant_id": TENANT_ID, "project_id": PROJECT_ID}
        assert row["data_date"] == dialog["current_data_date"] == "2026-01-15"
        assert row["settings_present"] is True
        assert row["settings_revision"] == dialog["settings_revision"] == unit.stores.baseline
        assert row["activity_count"] == dialog["activity_count"] == 3
        assert row["runs_limit"] == DEFAULT_PROGRESS_RUNS
        assert row["runs"] == [] and row["runs_count"] == 0
        assert row["never_applied"] is True
        assert row["omitted_sections"] == [
            "project_name_label",
            "scope_modes",
            "recalculate_modes",
            "help",
        ]
        # The dialog's own vocabulary lists stay in the dialog: the row the assistant returns
        # does not paste them in and does not pretend they were never there.
        assert "scope_modes" not in row and "help" not in row
    finally:
        unit.close()


def test_a_receipt_the_dialog_applied_is_a_row_the_assistant_reads() -> None:
    """One register, two surfaces: the assistant needs no knowledge of the write to report it."""

    stores = _Stores()
    unit = _Unit(stores=stores)
    try:
        assert unit.answer("progress.read", {})["never_applied"] is True
        receipt = stores.apply_progress()
        row = unit.answer("progress.read", {})
        assert row["never_applied"] is False
        assert row["runs_count"] == 1
        listed = row["runs"][0]
        assert listed["run_id"] == receipt["run_id"]
        assert listed["content_sha256"] == receipt["content_sha256"]
        assert listed["changed_count"] == receipt["plan"]["counts"]["changed"]
        assert listed["new_data_date"] == "2026-01-31"
        # The row follows the register: Apply moved the project's data date.
        assert row["data_date"] == "2026-01-31"
        assert row["settings_revision"] == stores.current_revision()
        # A page of receipts is the register's summary, never the plan document it stores.
        assert "plan_payload" not in listed
        assert set(listed) <= set(SUMMARY_COLUMNS.names)
    finally:
        unit.close()


def test_the_run_page_is_bounded_and_a_full_page_names_itself_truncated() -> None:
    stores = _Stores(ladder=2)
    unit = _Unit(stores=stores)
    try:
        for index in range(4):
            stores.apply_progress(new_data_date=f"2026-{2 + index:02d}-01")
        assert len(stores.runs.list_rows(SCOPE, limit=20)) == 4
        default = unit.answer("progress.read", {})
        assert default["runs_limit"] == DEFAULT_PROGRESS_RUNS == 3
        assert default["runs_count"] == 3
        assert default["runs_truncated"] is True
        whole = unit.answer("progress.read", {"runs": MAX_PROGRESS_RUNS})
        assert whole["runs_count"] == 4
        assert whole["runs_truncated"] is False
        # The page is a prefix of the full listing, so "truncated" cannot hide a reordering.
        assert [row["run_id"] for row in default["runs"]] == [
            row["run_id"] for row in whole["runs"]
        ][:3]
    finally:
        unit.close()


def test_the_page_bound_is_the_tools_own_and_stays_below_the_registers_limit() -> None:
    """The register would answer 200 rows; the assistant page stops at ten, and it asks the store
    for one row past the page so a full page can be named truncated rather than complete."""

    assert MAX_PROGRESS_RUNS < MAX_LIST_LIMIT
    stores = _Stores(ladder=14)
    applied = 0
    for index in range(MAX_PROGRESS_RUNS + 2):
        try:
            stores.apply_progress(
                new_data_date=(date(2026, 2, 1) + timedelta(days=31 * index)).isoformat()
            )
        except UpdateProgressError:
            # Every ladder row whose early finish has passed and every seeded activity is complete,
            # so Apply has nothing left to move. What the register holds at that point is still a
            # page larger than the assistant's bound, which is all the bound is measured against.
            break
        applied += 1
    listed = stores.runs.list_rows(SCOPE, limit=MAX_LIST_LIMIT)
    assert applied == len(listed) > MAX_PROGRESS_RUNS, (applied, len(listed))
    unit = _Unit(stores=stores)
    try:
        page = unit.answer("progress.read", {"runs": MAX_PROGRESS_RUNS})
        assert page["runs_count"] == MAX_PROGRESS_RUNS
        assert page["runs_truncated"] is True
        assert page["runs_limit"] == MAX_PROGRESS_RUNS
        # One receipt past the page is what the store was asked for -- never the register's cap.
        asked = stores.service.list_runs(SCOPE, limit=MAX_PROGRESS_RUNS + 1)
        assert len(asked["runs"]) == MAX_PROGRESS_RUNS + 1
    finally:
        unit.close()


@pytest.mark.parametrize(
    "payload,code",
    [
        ({"runs": 0}, "PROGRESS_TOOL_RUNS_INVALID"),
        ({"runs": MAX_PROGRESS_RUNS + 1}, "PROGRESS_TOOL_RUNS_INVALID"),
        ({"runs": -3}, "PROGRESS_TOOL_RUNS_INVALID"),
        ({"runs": True}, "PROGRESS_TOOL_RUNS_INVALID"),
        ({"runs": "3"}, "PROGRESS_TOOL_RUNS_INVALID"),
        ({"runs": 1.5}, "PROGRESS_TOOL_RUNS_INVALID"),
    ],
)
def test_an_out_of_range_run_count_is_refused_before_the_store_is_read(payload, code) -> None:
    stores = _Stores()
    unit = _Unit(stores=stores, update_progress_service=stores.service_seen)
    try:
        # A counter sitting at zero proves nothing on its own, so first show that the accepted
        # payload does reach the register -- then that a refused one leaves the list untouched.
        assert unit.answer("progress.read", {})["status"] == "read"
        reads = list(stores.service_reads)
        assert reads, "the accepted page reaches the register"
        unit.refuse("progress.read", payload, code)
        assert stores.service_reads == reads, "a refused payload never reaches the register"
    finally:
        unit.close()


def test_the_progress_service_contract_is_the_familys_own_version() -> None:
    unit = _Unit()
    try:
        provenance = unit.answer("progress.read", {})["provenance"]
        assert provenance["service"] == "update-progress-service"
        assert provenance["service_contract"] == P6_UPDATE_PROGRESS_CONTRACT
        assert provenance["tools_contract"] == PROGRESS_TOOL_CONTRACT_VERSION
    finally:
        unit.close()


# --- tracking.read against a real projection -------------------------------


def test_tracking_read_returns_a_bounded_page_beside_the_projections_total() -> None:
    unit = _Unit(tracking_read_api=_tracking_api(count=6))
    try:
        page = unit.answer("tracking.read", {"limit": 2})
        assert page["status"] == "read"
        assert page["kind"] == "project_tracking_view"
        assert page["count"] == 2 == len(page["rows"])
        assert page["limit"] == 2
        assert page["truncated"] is True
        # The projection's own total, so two rows are never read as the whole project.
        assert page["projection_activity_count"] == 6
        assert page["summary"]["activity_count"] == 6
        assert page["source"]["calculation_run_identity"] == "run-fake-1"
        assert page["source"]["authoritative"] is True
        assert page["refusal"] is None
        whole = unit.answer("tracking.read", {"limit": 6})
        assert whole["count"] == 6
        assert whole["truncated"] is False
        assert whole["projection_activity_count"] == page["projection_activity_count"]
    finally:
        unit.close()


def test_the_layout_the_caller_asked_for_is_the_layout_that_was_read() -> None:
    unit = _Unit(tracking_read_api=_tracking_api(count=5))
    try:
        asked = unit.answer(
            "tracking.read",
            {"scale": "month", "sort": "total_float", "direction": "desc", "group_by": "wbs"},
        )
        assert asked["layout"] == {
            "scale": "month",
            "sort": "total_float",
            "direction": "desc",
            "group_by": "wbs",
        }
        floats = [row["total_float"] for row in asked["rows"]]
        assert floats == sorted(floats, reverse=True), "the page follows the model's own ordering"
        assert asked["groups"], "a grouping the caller asked for is a grouping that is answered"
        default = unit.answer("tracking.read", {})
        assert default["limit"] == DEFAULT_TRACKING_ROWS
        assert default["layout"] == {
            "scale": "week",
            "sort": "start",
            "direction": "asc",
            "group_by": None,
        }
        assert default["groups"] == []
        # A name that means "no grouping" is honoured rather than refused.
        assert unit.answer("tracking.read", {"group_by": "none"})["layout"]["group_by"] is None
        assert unit.answer("tracking.read", {"scale": " DAY "})["layout"]["scale"] == "day"
    finally:
        unit.close()


def test_a_validated_payload_is_the_plain_shape_the_assistant_publishes() -> None:
    """``/tracking.read {...}`` is JSON text, so a validated payload cannot hold a live object.

    This family's first version returned the canonical ``TrackingRequest`` instance inside the
    payload that ``validate_payload`` hands back. The language engine turns a resolved command's
    payload into the structured command text the deterministic parser understands, and
    ``json.dumps`` raised ``TypeError: Object of type TrackingRequest is not JSON serializable``:
    a Persian sentence about the tracking view ended its turn in an exception instead of an
    answer. The request is still built and validated here, because a bad choice has to be refused
    before any store opens -- what changed is that ``execute`` rebuilds it from the same
    normalised fields (``_tracking_request``), so no rule is applied twice in two ways.
    """

    unit = _Unit(tracking_read_api=_tracking_api(count=6))
    try:
        for name in PROGRESS_TOOL_NAMES:
            empty = dict(unit.tools[name].validate_payload({}))
            assert json.loads(json.dumps(empty, ensure_ascii=False)) == empty, name
            assert not any(isinstance(value, TrackingRequest) for value in empty.values()), name

        tool = unit.tools["tracking.read"]
        validated = dict(
            tool.validate_payload(
                {
                    "scale": "DAY",
                    "sort": "total_float",
                    "direction": "desc",
                    "group_by": "wbs",
                    "limit": 4,
                }
            )
        )
        published = json.loads(json.dumps(validated, ensure_ascii=False))
        assert published == validated, "the published form loses nothing the validator settled"
        ctx = unit.context
        tool.validate_scope(published, ctx)
        page = dict(tool.execute(published, _proposal(tool, ctx), "idem-json-roundtrip", ctx))
        assert page["layout"] == {
            "scale": "day",
            "group_by": "wbs",
            "sort": "total_float",
            "direction": "desc",
        }, page["layout"]
        assert page["limit"] == 4 and page["count"] == 4 and page["truncated"] is True
    finally:
        unit.close()


def test_chart_only_sections_are_named_as_omitted_rather_than_left_out_quietly() -> None:
    unit = _Unit(tracking_read_api=_tracking_api(count=4))
    try:
        page = unit.answer("tracking.read", {})
        assert page["omitted_sections"] == list(TRACKING_OMITTED_SECTIONS)
        for section in TRACKING_OMITTED_SECTIONS:
            assert section not in page, section
        # And the projection really does carry them: the page is a named subset, not the model.
        model = unit.dependencies.tracking_read_api.read(
            SCOPE, auth_context=_auth(), request=TrackingRequest()
        )
        assert set(TRACKING_OMITTED_SECTIONS) <= set(model)
    finally:
        unit.close()


def test_the_shared_projection_keeps_the_admin_preferences_week_boundary() -> None:
    """The General tab's Starting Day of Week must survive the object the two surfaces share.

    ``/tracking/read`` and ``tracking.read`` bind the very same ``TrackingReadAPI``, so the weekly
    buckets the bar chart and the resource profile carry are decided by whatever
    ``compose_tracking_read_api`` was handed. The week-start work added ``general_settings`` to the
    inline construction this slice replaced; a helper that dropped it would fail no assistant
    assertion -- the tool omits ``bar_chart`` -- and would silently give the tracking page Monday
    buckets again. That is the regression this test is for, so it reads the shared model, not a page.
    """

    def policy(day: str) -> P6GeneralSettingsPolicy:
        settings = GeneralSettings(week_start_day=day)
        return P6GeneralSettingsPolicy(read_settings=lambda tenant_id, project_id: settings)

    def buckets(api: TrackingReadAPI) -> list[str]:
        model = api.read(SCOPE, auth_context=_auth(), request=TrackingRequest(scale="week"))
        return [entry["bucket"] for entry in model["bar_chart"]]

    # Six activities finish 2026-01-06 .. 2026-01-11 (Tuesday .. Sunday).
    assert buckets(_tracking_api(count=6)) == ["2026-01-05"], "the unset tab keeps Monday buckets"
    assert buckets(_tracking_api(count=6, general_settings=policy("saturday"))) == [
        "2026-01-03",
        "2026-01-10",
    ]
    assert buckets(_tracking_api(count=6, general_settings=policy("sunday"))) == [
        "2026-01-04",
        "2026-01-11",
    ]
    # The tab is read per response, so a saved change reaches the next read without a restart --
    # and the assistant answers from that same object.
    holder = {"settings": GeneralSettings(week_start_day="monday")}
    live = _tracking_api(
        count=6, general_settings=P6GeneralSettingsPolicy(read_settings=lambda t, p: holder["settings"])
    )
    assert buckets(live) == ["2026-01-05"]
    holder["settings"] = GeneralSettings(week_start_day="wednesday")
    assert buckets(live) == ["2025-12-31", "2026-01-07"], (
        "a live tab read must not be cached into the buckets the response carries"
    )
    model = live.read(SCOPE, auth_context=_auth(), request=TrackingRequest(scale="week"))
    assert [entry["bucket"] for entry in model["bar_chart"]] == ["2025-12-31", "2026-01-07"]
    assert sum(entry["total"] for entry in model["bar_chart"]) == 6, (
        "rotating the boundary moves labels, never rows"
    )


def test_the_group_and_warning_lists_are_capped_and_the_caps_are_reported() -> None:
    unit = _Unit(
        tracking_read_api=_tracking_api(
            count=MAX_TRACKING_GROUPS + 3, phantom=MAX_TRACKING_WARNING_IDS + 2
        )
    )
    try:
        page = unit.answer("tracking.read", {"group_by": "wbs", "limit": 1})
        assert len(page["groups"]) == MAX_TRACKING_GROUPS
        assert page["groups_truncated"] is True
        warning = next(
            item
            for item in page["warnings"]
            if item["code"] == "TRACKING_ACTIVITY_METADATA_MISSING"
        )
        assert len(warning["activity_ids"]) == MAX_TRACKING_WARNING_IDS
        assert warning["activity_ids_truncated"] is True
        # The model's own count survives the capped id list, so a truncation is not a lost fact.
        assert warning["count"] == MAX_TRACKING_WARNING_IDS + 2
    finally:
        unit.close()


def test_a_short_group_and_warning_list_is_not_marked_truncated() -> None:
    """A list nowhere near its cap is reported as whole; only the row page is actually cut."""

    unit = _Unit(tracking_read_api=_tracking_api(count=3, phantom=1))
    try:
        page = unit.answer("tracking.read", {"group_by": "wbs", "limit": 3})
        # Four groups from three known activities: the projection id with no Activity Master row
        # keeps its own group rather than being dropped. That is the model's rule, and the cap is
        # nowhere near it.
        assert len(page["groups"]) == 4
        assert page["groups_truncated"] is False
        assert page["count"] == 3 and page["truncated"] is True, "the row page is its own bound"
        warning = next(
            item
            for item in page["warnings"]
            if item["code"] == "TRACKING_ACTIVITY_METADATA_MISSING"
        )
        assert warning["activity_ids"] == ["GHOST000"]
        assert warning["count"] == 1
        assert "activity_ids_truncated" not in warning
    finally:
        unit.close()


@pytest.mark.parametrize(
    "facts,code",
    [
        (None, "TRACKING_SCHEDULE_NOT_PUBLISHED"),
        (
            {"activities": {}, "project_finish": "2026-02-06"},
            "TRACKING_SCHEDULE_HAS_NO_ACTIVITIES",
        ),
    ],
)
def test_a_projection_the_platform_cannot_answer_with_refuses_in_its_own_words(
    facts, code
) -> None:
    unit = _Unit(tracking_read_api=_tracking_api(count=3, facts=facts))
    try:
        refused = unit.answer("tracking.read", {})
        assert refused["status"] == "refused"
        assert refused["refusal"]["code"] == code
        assert refused["refusal"]["category"] == "tracking"
        assert refused["refusal"]["retryable"] is False
        assert refused["rows"] == []
        assert refused["summary"] is None
        assert refused["projection_activity_count"] is None
        assert refused["count"] == 0
        # A refusal still says what it did not show, in the same words as a success.
        assert refused["omitted_sections"] == list(TRACKING_OMITTED_SECTIONS)
        assert refused["contract_version"] == PROGRESS_TOOL_CONTRACT_VERSION
        assert refused["layout"] == {
            "scale": "week",
            "sort": "start",
            "direction": "asc",
            "group_by": None,
        }
    finally:
        unit.close()


@pytest.mark.parametrize(
    "payload,code",
    [
        ({"scale": "fortnight"}, "PROGRESS_TOOL_SCALE_INVALID"),
        ({"sort": "cost"}, "PROGRESS_TOOL_SORT_INVALID"),
        ({"direction": "sideways"}, "PROGRESS_TOOL_DIRECTION_INVALID"),
        ({"group_by": "resource"}, "PROGRESS_TOOL_GROUP_BY_INVALID"),
        ({"limit": 0}, "PROGRESS_TOOL_LIMIT_INVALID"),
        ({"limit": MAX_TRACKING_ROWS + 1}, "PROGRESS_TOOL_LIMIT_INVALID"),
        ({"scale": ""}, "PROGRESS_TOOL_SCALE_INVALID"),
        ({"scale": 2}, "PROGRESS_TOOL_SCALE_INVALID"),
        ({"limit": True}, "PROGRESS_TOOL_LIMIT_INVALID"),
    ],
)
def test_a_closed_enum_is_only_answerable_in_its_closed_values(payload, code) -> None:
    unit = _Unit(tracking_read_api=_tracking_api(count=3))
    try:
        unit.refuse("tracking.read", payload, code)
    finally:
        unit.close()


def test_the_tracking_refusal_keeps_a_models_error_that_is_not_a_known_code() -> None:
    """An unlabelled projection failure is reported as the model's own text, not renamed."""

    class _Broken:
        def read(self, scope, *, auth_context=None, request=None):
            raise TrackingReadModelError("INVALID_TRACKING_SCHEDULE_FACT")

    unit = _Unit(tracking_read_api=_Broken())
    try:
        refused = unit.answer("tracking.read", {})
        assert refused["refusal"]["code"] == "INVALID_TRACKING_SCHEDULE_FACT"
        assert refused["refusal"]["category"] == "tracking"
    finally:
        unit.close()


# --- payload and scope refusals -------------------------------------------


def test_a_field_this_family_does_not_take_is_refused_by_name() -> None:
    unit = _Unit()
    try:
        unit.refuse(
            "progress.read",
            {"project_id": "other"},
            "PROGRESS_TOOL_PAYLOAD_INVALID:project_id",
        )
        unit.refuse("tracking.read", {"query": "float"}, "PROGRESS_TOOL_PAYLOAD_INVALID:query")
        # Two unknown fields are named together, so the caller can fix both in one turn.
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.tools["tracking.read"].validate_payload({"alpha": 1, "beta": 2})
        assert str(refused.value) == "PROGRESS_TOOL_PAYLOAD_INVALID:alpha,beta", refused.value
    finally:
        unit.close()


@pytest.mark.parametrize(
    "name,payload",
    [
        ("progress.read", {"apply": True}),
        ("progress.read", {"run": True}),
        ("progress.read", {"recalculate": "always"}),
        ("progress.read", {"activity_ids_to_update": ["A100"]}),
        ("progress.read", {"save_settings": {}}),
        ("tracking.read", {"publish": True}),
        ("tracking.read", {"update_percent_complete": 50}),
        ("tracking.read", {"set_data_date": "2026-02-01"}),
    ],
)
def test_a_write_shaped_field_is_refused_as_a_write(name, payload) -> None:
    """The id says plainly that it does not mutate, instead of ignoring the field quietly."""

    unit = _Unit()
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.tools[name].validate_payload(payload)
        assert str(refused.value).startswith("PROGRESS_TOOL_WRITE_FIELD_UNSUPPORTED:"), refused.value
    finally:
        unit.close()


def test_a_date_field_is_not_mistaken_for_a_write_word() -> None:
    """``_at`` and ``_date`` names are facts of a row, not verbs. Refusing them as writes would
    teach the model that naming a date is an attempt to change one."""

    unit = _Unit()
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.tools["progress.read"].validate_payload({"data_date": "2026-01-31"})
        assert str(refused.value) == "PROGRESS_TOOL_PAYLOAD_INVALID:data_date", refused.value
    finally:
        unit.close()


@pytest.mark.parametrize("name", PROGRESS_TOOL_NAMES)
def test_a_session_without_the_project_read_grant_never_reaches_the_service(name) -> None:
    seen: list[str] = []

    class _NeverReads:
        def row(self, *args, **kwargs):
            seen.append("row")

        def list_runs(self, *args, **kwargs):
            seen.append("list_runs")

        def read(self, *args, **kwargs):
            seen.append("read")

    unit = _Unit(
        roles=frozenset(),
        update_progress_service=_NeverReads(),
        tracking_read_api=_NeverReads(),
    )
    try:
        assert set(unit.tools) == set(PROGRESS_TOOL_NAMES)
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.tools[name].validate_scope({}, _context(roles=frozenset()))
        assert str(refused.value) == "PROGRESS_TOOL_NOT_AUTHORIZED"
        with pytest.raises(AIActionRuntimeError):
            unit.answer(name, {})
        assert seen == [], "the grant is decided before the canonical object is touched"
    finally:
        unit.close()


@pytest.mark.parametrize("name", PROGRESS_TOOL_NAMES)
def test_membership_is_what_opens_the_project(name) -> None:
    """A role token is not membership: on an authoritative Pro User account the grant row decides.

    This is the policy's own rule, quoted at authorization.py:473 -- a Pro User with no membership
    row in this project holds nothing in it even while the session carries a legacy role token --
    and the pair inherits it because it asks the policy rather than a payload field.
    """

    outsider = _Unit(
        project_access=_LevelResolver(""),
        roles=frozenset({"project_admin"}),
        account_type="pro_user",
    )
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            outsider.answer(name, {})
        assert str(refused.value) == "PROGRESS_TOOL_NOT_AUTHORIZED", refused.value
    finally:
        outsider.close()

    member = _Unit(
        project_access=_LevelResolver("read"),
        roles=frozenset({"project_admin"}),
        account_type="pro_user",
    )
    try:
        assert member.answer(name, {})["status"] == "read"
    finally:
        member.close()


@pytest.mark.parametrize("name", PROGRESS_TOOL_NAMES)
def test_a_proposal_for_another_project_tenant_revision_or_subject_is_refused(name) -> None:
    unit = _Unit()
    try:
        tool = unit.tools[name]
        for changes in (
            {"project_id": "p-other"},
            {"tenant_id": "t-other"},
            {"project_revision_id": "8"},
            {"requested_by": "someone-else"},
        ):
            forged = _proposal(tool, unit.context, **changes)
            with pytest.raises(AIActionRuntimeError) as refused:
                unit.answer(name, {}, proposal=forged)
            assert str(refused.value) == "PROGRESS_TOOL_SCOPE_MISMATCH", changes
    finally:
        unit.close()


@pytest.mark.parametrize(
    "revision,code",
    [
        ("", "AI_ACTION_CONTEXT_PROJECT_REVISION_ID_REQUIRED"),
        ("07", "PROGRESS_TOOL_PROJECT_REVISION_INVALID"),
        ("seven", "PROGRESS_TOOL_PROJECT_REVISION_INVALID"),
        ("-1", "PROGRESS_TOOL_PROJECT_REVISION_INVALID"),
        ("7 ", "PROGRESS_TOOL_PROJECT_REVISION_INVALID"),
        ("+7", "PROGRESS_TOOL_PROJECT_REVISION_INVALID"),
    ],
)
def test_a_revision_that_is_not_a_canonical_number_is_refused(revision, code) -> None:
    """An absent token is refused by the session context itself; a present-but-odd one by this
    family, in its own code, before either store is opened."""

    unit = _Unit()
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.answer("progress.read", {}, context=_context(project_revision_id=revision))
        assert str(refused.value) == code, refused.value
    finally:
        unit.close()


def test_the_revision_is_reported_and_the_stores_keyed_on_it_are_named() -> None:
    """The page says which of its sources select on the session's revision, and a revision the
    project does not hold is refused by the store rather than answered from another one."""

    unit = _Unit()
    try:
        provenance = unit.answer("progress.read", {})["provenance"]
        assert provenance["caller_project_revision_id"] == REVISION
        assert provenance["revision_scoped_stores"] == (
            ["schedule_settings", "activity_master"]
        )
        assert provenance["revision_agnostic_stores"] == ["update_progress_runs"]
        refused = unit.answer(
            "progress.read", {}, context=_context(project_revision_id="9")
        )
        # The settings repository keys its row on the scope's revision, so a caller that claims a
        # revision the project does not hold gets its own conflict code -- not page 9 of nothing.
        assert refused["status"] == "refused"
        assert refused["refusal"]["code"] == "REVISION_CONFLICT"
        assert refused["refusal"]["category"] == "schedule_settings"
        assert refused["never_applied"] is True
        assert refused["data_date"] is None
    finally:
        unit.close()


# --- refusals that come from the services ---------------------------------


def test_a_service_refusal_is_passed_through_with_the_services_own_code() -> None:
    class _StaleRegister:
        def row(self, scope, *, auth_context=None):
            raise UpdateProgressError("UPDATE_PROGRESS_SETTINGS_STALE", {"record_revision": 4})

        def list_runs(self, scope, *, limit=50):
            raise AssertionError("the row refused first, so the register is never listed")

    unit = _Unit(update_progress_service=_StaleRegister())
    try:
        refused = unit.answer("progress.read", {})
        assert refused["status"] == "refused"
        assert refused["refusal"]["code"] == "UPDATE_PROGRESS_SETTINGS_STALE"
        assert refused["refusal"]["detail"] == {"record_revision": 4}
        assert refused["refusal"]["category"] == "update_progress"
        assert refused["refusal"]["retryable"] is False
        # A refusal is still a complete document: no invented data date, no half a page.
        assert refused["data_date"] is None
        assert refused["settings_present"] is False
        assert refused["activity_count"] == 0
        assert refused["never_applied"] is True
        assert refused["runs_truncated"] is False
        assert refused["provenance"]["service_contract"] == P6_UPDATE_PROGRESS_CONTRACT
    finally:
        unit.close()


def test_a_service_denial_is_named_as_the_services_refusal_not_the_tools_grant_check() -> None:
    class _Denying:
        def row(self, scope, *, auth_context=None):
            raise AuthorizationError("TRACKING_READ_NOT_AUTHORIZED")

        def list_runs(self, scope, *, limit=50):
            raise AuthorizationError("TRACKING_READ_NOT_AUTHORIZED")

    unit = _Unit(update_progress_service=_Denying())
    try:
        refused = unit.answer("progress.read", {})
        assert refused["refusal"]["category"] == "authorization"
        assert refused["refusal"]["code"] == "PROGRESS_TOOL_NOT_AUTHORIZED_BY_SERVICE"
        assert refused["refusal"]["service_message"] == "TRACKING_READ_NOT_AUTHORIZED"
        assert refused["refusal"]["retryable"] is False
    finally:
        unit.close()


def test_an_unexpected_store_failure_reaches_the_runtime_instead_of_becoming_a_page() -> None:
    class _Broken:
        def row(self, scope, *, auth_context=None):
            raise sqlite3.OperationalError("database is locked")

        def list_runs(self, scope, *, limit=50):
            raise AssertionError("the row refused first, so the register is never listed")

    unit = _Unit(update_progress_service=_Broken())
    try:
        # A lock is not a fact about the project's progress, and a payload that says "no runs"
        # under one would read as an answer. The exception goes up to the runtime, which records
        # the failure against the proposal; the family invents nothing on the way.
        with pytest.raises(sqlite3.OperationalError):
            unit.answer("progress.read", {})
    finally:
        unit.close()


# --- clock and provenance --------------------------------------------------


def test_the_read_is_stampable_to_the_minute_the_deployment_clock_said() -> None:
    unit = _Unit(clock=lambda: NOW)
    try:
        provenance = unit.answer("progress.read", {})["provenance"]
        assert provenance["read_at"] == NOW.isoformat()
        assert provenance["idempotency_key"] == "idem-progress"
        assert provenance["actor_id"] == "progress-user"
        assert provenance["tenant_id"] == TENANT_ID
        assert provenance["project_id"] == PROJECT_ID
    finally:
        unit.close()


def test_a_clock_without_a_time_zone_is_still_stamped_in_utc() -> None:
    unit = _Unit(clock=lambda: datetime(2026, 12, 21, 9, 0))
    try:
        assert unit.answer("tracking.read", {})["provenance"]["read_at"].endswith("+00:00")
    finally:
        unit.close()


def test_a_clock_that_answers_with_something_that_is_not_a_moment_is_refused() -> None:
    unit = _Unit(clock=lambda: "yesterday")
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.answer("progress.read", {})
        assert str(refused.value) == "PROGRESS_TOOL_CLOCK_INVALID"
    finally:
        unit.close()


# --- the no-write guarantee -----------------------------------------------


def test_two_reads_leave_the_project_exactly_as_they_found_it() -> None:
    """The control this family needs: Apply first so there is a row a write could move, then two
    reads, then every table's row count compared against itself."""

    stores = _Stores()
    unit = _Unit(stores=stores)
    try:
        stores.apply_progress()
        before = stores.table_counts()
        assert before["update_progress_runs"] == 1, "the register really has a row at stake"
        assert unit.answer("progress.read", {"runs": 5})["runs_count"] == 1
        assert unit.answer("tracking.read", {"group_by": "wbs", "limit": 2})["status"] == "read"
        after = stores.table_counts()
        assert after == before, (sorted(before.items()), sorted(after.items()))
        assert after["update_progress_runs"] == 1
        # An appended actual is not merely absent from this composition, it is unreachable: the
        # assistant's service instance is composed with ``progress_api=None``, so the register's
        # tables are the only progress-bearing ones the connection owns.
        assert not [name for name in after if "progress_event" in name], sorted(after)
        assert stores.current_revision() == stores.baseline, "the settings row did not move"
    finally:
        unit.close()


def test_a_read_reaches_two_service_methods_and_no_write_entry_point() -> None:
    stores = _Stores()
    unit = _Unit(stores=stores, update_progress_service=stores.service_seen)
    try:
        facts_before = len(stores.facts_calls)
        tracks_before = len(stores.track_calls)
        unit.answer("progress.read", {})
        # The dialog's row is the settings revision and the Activity Master counts; it does not run
        # a CPM projection, and neither does the assistant. That is measured here rather than
        # claimed, because the two facts providers are separate and only one of them should move.
        assert len(stores.facts_calls) - facts_before == 0
        assert len(stores.track_calls) - tracks_before == 0
        unit.answer("tracking.read", {})
        assert len(stores.track_calls) - tracks_before == 1
        assert len(stores.facts_calls) - facts_before == 0, "the tracking read used its own source"
        unit.answer("progress.read", {"runs": 8})
        assert len(stores.facts_calls) - facts_before == 0
        # The no-write claim, observed rather than asserted: of the service's methods -- ``run``,
        # ``submit``, ``plan``, ``open_run`` among them -- the pair ever reached two, and both are
        # the reads the dialog's own GET handlers call.
        assert stores.service_reads == ["row", "list_runs", "row", "list_runs"]
    finally:
        unit.close()


def test_an_unpublished_projection_is_refused_now_and_answered_after_it_is_published() -> None:
    """A projection the platform cannot answer with is refused, and the same call after the
    projection returns is answered -- the refusal is not a cached verdict."""

    stores = _Stores()
    stores.break_tracking(None)
    unit = _Unit(stores=stores)
    try:
        assert unit.answer("tracking.read", {})["refusal"]["code"] == (
            "TRACKING_SCHEDULE_NOT_PUBLISHED"
        )
        stores._track_seed = TRACK_FACTS  # noqa: SLF001 - the seed is the deployment's own state
        assert unit.answer("tracking.read", {})["status"] == "read"
    finally:
        unit.close()


# --- registry composition --------------------------------------------------


def test_the_registry_carries_the_ids_only_over_the_objects_it_was_given() -> None:
    from construction_pm.ai_action_tool_registry import build_ai_action_tools

    stores = _Stores()
    try:
        both = build_ai_action_tools(
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(stores.connection),
            transaction_manager=object(),
            progress=ProgressToolDependencies(
                authorization_policy=default_project_policy(),
                update_progress_service=stores.service,
                tracking_read_api=stores.tracking,
                clock=lambda: NOW,
            ),
        )
        assert PROGRESS_TOOL_NAMES == tuple(
            name for name in (tool.tool_name for tool in both) if name in PROGRESS_TOOL_NAMES
        )
        without_progress = build_ai_action_tools(
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(stores.connection),
            transaction_manager=object(),
            progress=ProgressToolDependencies(
                authorization_policy=default_project_policy(),
                update_progress_service=None,
                tracking_read_api=stores.tracking,
                clock=lambda: NOW,
            ),
        )
        assert "progress.read" not in [tool.tool_name for tool in without_progress]
        assert "tracking.read" in [tool.tool_name for tool in without_progress]
        # No bag at all: the registry refuses to boot rather than advertise a name it cannot back.
        # That doubles as the proof that no *other* family carries these two ids -- they reach a
        # tools/list only through the bag this unit composes.
        with pytest.raises(AIActionRuntimeError) as empty:
            build_ai_action_tools(
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(stores.connection),
                transaction_manager=SQLiteTransactionManager(stores.connection),
            )
        assert "AI_ACTION_TOOL_REGISTRY_EMPTY" in str(empty.value), empty.value
    finally:
        stores.close()


def test_the_pair_register_as_capabilities_on_the_read_grant() -> None:
    from construction_pm.ai_gateway import CapabilityRegistry
    from construction_pm.qoder_capability_registration import (
        CANONICAL_CAPABILITY_PERMISSIONS,
        register_tools_as_capabilities,
    )

    stores = _Stores()
    unit = _Unit(stores=stores)
    try:
        registered = register_tools_as_capabilities(
            CapabilityRegistry(), tuple(unit.tools.values())
        )
        assert [contract.capability_id for contract in registered] == list(
            PROGRESS_TOOL_NAMES
        )
        for contract in registered:
            assert contract.permission == "project.read", contract.capability_id
            assert contract.side_effect == "none", contract.capability_id
            assert contract.approval_mode == "none", contract.capability_id
            assert contract.revision_required is False, contract.capability_id
            assert (
                contract.service_binding
                == f"ai_action_runtime.read:{contract.capability_id}"
            ), contract.capability_id
            # The grant the map hands out is the one this suite proves at the service, so an
            # unmapped id cannot slip through as, say, a default write grant.
            assert CANONICAL_CAPABILITY_PERMISSIONS[contract.capability_id] == (
                contract.permission
            )
    finally:
        unit.close()


