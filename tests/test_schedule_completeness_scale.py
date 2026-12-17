from __future__ import annotations

"""SCH-006 — the scale witness: 2,100 activities, five numbers, three layers.

Matrix §5 ("High-volume Activities and schedule inclusion tests") asks for the source
project revision, the persisted activity count, the input snapshot activity count, the
evaluator output activity count and the number of returned facts to be compared, and
forbids an arbitrary constant such as 180 or 200 from truncating the stored dataset, the
query scope, the snapshot or the exports. Line 1's activity-scale bundle measured the
persisted and snapshot populations at 254 activities in a browser and never named what
the evaluator returned; this file takes the same comparison above every threshold §5
names and reads all of the numbers off one calculation at three layers:

* **in-process** — the query adapter with its real repository seam;
* **socket** — the composed production WSGI app bound to a loopback port, answered by
  ``urllib`` over a real TCP connection;
* **web-client** — ``apps/web/src/schedule-cycle.ts`` executing in Node over the bytes
  the socket returned, which is the code a browser runs.

The layers agree on more than a shape. The served document carries a canonical digest of
its own numbers, so cross-layer equality is checked against that digest: a client that
recounted a truncated list, or a server that served a different population than it
calculated, could not reproduce it.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import atexit
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from types import SimpleNamespace
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIRequestHandler as _WsgiRequestHandler

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
    persisted_activity_count,
    persisted_activity_ids,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryApplicationService,
    AuthoritativeScheduleQueryProvider,
    _project_result,
)
from construction_pm.backend_p0.errors import BackendApplicationError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.control_intelligence.contracts import ControlScope
from construction_pm.control_intelligence.query import (
    ScheduleQueryKind,
    ScheduleQueryRequest,
)
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.preview.server import PreviewThreadingWSGIServer
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_completeness import (
    REFUSAL_UNEXPLAINED_SHORTFALL,
    require_explained,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity, ActivityType
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.relationships import Relationship
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit

TENANT = "T-1"
PROJECT = "P-1"
REVISION = 26
SNAPSHOT_ID = "S-SCALE-2100"

# §5 names 180 and 200 as the kind of constant that must not become a ceiling, so the
# population sits above both. The non-driving rows fall on every 20th and every 21st id
# (coprime, so the two sets never coincide) — a cap could not land on one group quietly.
TOTAL_ACTIVITIES = 2_100
SUMMARY_EVERY = 20
LOE_EVERY = 21

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "apps" / "web"
CLIENT_MODULE = WEB_DIR / "src" / "schedule-cycle.ts"
NOW = datetime(2026, 9, 30, tzinfo=timezone.utc)

# The socket leg writes the served bytes to disk so the Node leg can read the same
# response a browser would receive. That copy is scratch, and a suite that leaks one
# directory per run is how a host runs out of space.
_SCRATCH: list[Path] = []
atexit.register(lambda: [shutil.rmtree(p, ignore_errors=True) for p in _SCRATCH])


def activity_ids() -> tuple[str, ...]:
    return tuple(f"A-{index:04d}" for index in range(1, TOTAL_ACTIVITIES + 1))


def activity_type(index: int) -> ActivityType:
    """Row kinds fall on every 20th (WBS Summary) and every 21st id (LOE).

    The two strides are coprime, so they only coincide on multiples of 420, and those
    read as summaries. A ceiling of 180 or 200 applied anywhere in the chain would clip
    one group without visibly clipping the other.
    """
    if index % SUMMARY_EVERY == 0:
        return ActivityType.WBS_SUMMARY
    if index % LOE_EVERY == 0:
        return ActivityType.LEVEL_OF_EFFORT
    return ActivityType.TASK_DEPENDENT


def wbs_id(index: int) -> str:
    """Twenty stored rows per WBS element, the last of them its summary."""
    return f"WBS-{(index - 1) // SUMMARY_EVERY + 1:03d}"


def typed_activities() -> tuple[Activity, ...]:
    return tuple(
        Activity(
            activity_id,
            2,
            activity_type=activity_type(index),
            wbs_id=wbs_id(index),
        )
        for index, activity_id in enumerate(activity_ids(), start=1)
    )


def non_driving_ids() -> tuple[str, ...]:
    return tuple(
        activity.id
        for activity in typed_activities()
        if activity.activity_type in (ActivityType.WBS_SUMMARY, ActivityType.LEVEL_OF_EFFORT)
    )


def driving_ids() -> tuple[str, ...]:
    return tuple(
        activity.id
        for activity in typed_activities()
        if activity.activity_type is ActivityType.TASK_DEPENDENT
    )


def loe_links() -> tuple[Relationship, ...]:
    """Give every LOE row the linked neighbour the shared core requires.

    A relationship that touches a non-driving row is ignored for scheduling, so these
    links widen the population honestly without joining the LOEs into the CPM chain.
    """
    driving = list(driving_ids())
    by_index = {activity.id: position for position, activity in enumerate(typed_activities())}
    links: list[Relationship] = []
    for activity in typed_activities():
        if activity.activity_type is not ActivityType.LEVEL_OF_EFFORT:
            continue
        earlier = [id for id in driving if by_index[id] < by_index[activity.id]]
        later = [id for id in driving if by_index[id] > by_index[activity.id]]
        if earlier:
            links.append(Relationship(earlier[-1], activity.id))
        if later:
            links.append(Relationship(activity.id, later[0]))
    return tuple(links)


def driving_chain() -> tuple[Relationship, ...]:
    driving = driving_ids()
    return tuple(
        Relationship(driving[index - 1], driving[index])
        for index in range(1, len(driving))
    )


def relationships() -> tuple[Relationship, ...]:
    return driving_chain() + loe_links()


def registry() -> CalendarResolverRegistry:
    return CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )


def build_population() -> tuple[
    SQLiteScheduleInputSnapshotRepository,
    SQLiteCalculationContextRepository,
    SQLiteActivityMasterRepository,
    CalculationContext,
]:
    import sqlite3

    conn = sqlite3.connect(":memory:", check_same_thread=False)
    source = AuthoritativeScheduleInput(
        snapshot_id=SNAPSHOT_ID,
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=typed_activities(),
        relationships=relationships(),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id=PROJECT,
        project_version=REVISION,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp=NOW.isoformat(),
        input_snapshot_id=SNAPSHOT_ID,
        tenant_id=TENANT,
        actor_id="authoritative-actor",
    )
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    snapshot_repo.save(build_snapshot(source, context, NOW))
    context_repo = SQLiteCalculationContextRepository(conn)
    context_repo.save(
        build_persisted_context(BackendScope(TENANT, PROJECT, REVISION), context)
    )
    master = SQLiteActivityMasterRepository(conn)
    for index, activity_id in enumerate(activity_ids(), start=1):
        master.save(
            ActivityMaster(
                BackendScope(TENANT, PROJECT, REVISION),
                activity_id,
                Decimal("2"),
                DurationUnit.WORKING_DAY,
                date(2026, 9, 21),
                index % 7,
                None,
            )
        )
    return snapshot_repo, context_repo, master, context


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def __init__(self) -> None:
        self.items = {PROJECT: (PROJECT, "Scale Project", REVISION)}

    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        return tuple(
            ProjectSummary(project_id, tenant_id, name, revision)
            for project_id, (project_id, name, revision) in self.items.items()
        )

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        item = self.items.get(project_id)
        return None if item is None else ProjectSummary(item[0], tenant_id, item[1], item[2])

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        self.items[project_id] = (project_id, name, 0)
        return ProjectSummary(project_id, tenant_id, name, 0)


def _lifecycle_api() -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "scale-session",
        "user-1",
        TENANT,
        frozenset({"project_admin"}),
        NOW + timedelta(hours=1),
    )
    return ProjectLifecycleAPI(
        ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    )


def _query_payload(query_id: str) -> bytes:
    return json.dumps(
        {
            "contract_version": "schedule-query.v1",
            "query_id": query_id,
            "scope": {
                "tenant_id": TENANT,
                "project_id": PROJECT,
                "project_revision": REVISION,
            },
            "requested_by": "user-1",
            "query_text": "Show calculated schedule facts for this saved project snapshot.",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": SNAPSHOT_ID},
        }
    ).encode("utf-8")


def _in_process(snapshot_repo, master, context) -> dict[str, object]:
    """Layer 1: the adapter, with the stored side counted by the real repository."""
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repo,
        lambda: registry(),
        stored_activity_counter=lambda scope: persisted_activity_count(master, scope),
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider, default_project_policy()
    )
    request = ScheduleQueryRequest(
        "Q-SCALE-INPROCESS",
        ControlScope(TENANT, PROJECT, REVISION),
        "user-1",
        "show schedule",
        kind=ScheduleQueryKind.FACT,
        constraints={"snapshot_id": SNAPSHOT_ID},
    )
    answer = service.execute(
        request,
        auth_context=AuthorizationContext(
            TENANT, PROJECT, "user-1", frozenset({"project_admin"})
        ),
        calculation_context=context,
    )
    return dict(answer.data)


def _over_socket(snapshot_repo, context_repo, master) -> tuple[Path, dict[str, object]]:
    """Layer 2: the composed production app on a loopback port, over a real connection."""
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry(),
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=SimpleNamespace(now=lambda: NOW),
        activity_master_repository=master,
    )

    class QuietHandler(_WsgiRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            pass

    # Binding port 0 keeps this clear of the stale-listener trap a fixed port invites.
    server = PreviewThreadingWSGIServer(("127.0.0.1", 0), QuietHandler)
    server.set_app(app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/api/v1/schedule/query"
    body: bytes
    try:
        request = Request(
            url,
            data=_query_payload("Q-SCALE-SOCKET"),
            headers={
                "Content-Type": "application/json",
                "Cookie": "cp_session=scale-session",
            },
            method="POST",
        )
        with urlopen(request, timeout=180) as response:
            assert response.status == 200
            body = response.read()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
        assert not thread.is_alive()
    directory = Path(tempfile.mkdtemp(prefix="sch006-scale-"))
    _SCRATCH.append(directory)
    served_path = directory / "served.json"
    with served_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(body.decode("utf-8"))
    return served_path, json.loads(body)


def _through_client(served_path: Path) -> dict[str, object]:
    """Layer 3: the shipped client module, run in Node over the served bytes."""
    node = shutil.which("node")
    if node is None or not (WEB_DIR / "node_modules").exists():
        pytest.skip("node or the apps/web dependencies are unavailable here")
    script = served_path.with_name("population-witness.mts")
    with script.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(
            "import { readFileSync } from 'node:fs';\n"
            "import { pathToFileURL } from 'node:url';\n"
            f"const modulePath = {str(CLIENT_MODULE)!r};\n"
            "const mod = await import(pathToFileURL(modulePath).href);\n"
            "const body = JSON.parse(readFileSync(process.argv[2], 'utf8'));\n"
            "const data = body.answer?.data ?? body.data ?? body;\n"
            "const block = mod.extractScheduleCompleteness(data);\n"
            "const labelsEn = mod.schedulePopulationLabels('en');\n"
            "const labelsFa = mod.schedulePopulationLabels('fa');\n"
            "process.stdout.write(JSON.stringify({\n"
            "  ...block,\n"
            "  line: block ? mod.renderSchedulePopulation(block, labelsEn, 'en') : null,\n"
            "  faLine: block ? mod.renderSchedulePopulation(block, labelsFa, 'fa') : null,\n"
            "  rows: Object.keys(data.activities ?? {}).length,\n"
            "  servedCount: data.activity_count,\n"
            "}));\n"
        )
    result = subprocess.run(
        [node, "--import", "tsx", str(script), str(served_path)],
        cwd=WEB_DIR,
        capture_output=True,
        text=True,
        # The Persian line is part of the witness, so the pipe must be read as UTF-8
        # rather than whatever the Windows console codepage happens to be.
        encoding="utf-8",
        errors="replace",
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


@dataclass(frozen=True)
class Layers:
    """One population, reachable three ways."""

    snapshot_repo: SQLiteScheduleInputSnapshotRepository
    context_repo: SQLiteCalculationContextRepository
    master: SQLiteActivityMasterRepository
    context: CalculationContext
    in_process: dict[str, object]
    served_path: Path
    served: dict[str, object]
    client: dict[str, object]


_LAYERS: Layers | None = None


def layers() -> Layers:
    global _LAYERS
    if _LAYERS is None:
        snapshot_repo, context_repo, master, context = build_population()
        in_process = _in_process(snapshot_repo, master, context)
        served_path, served = _over_socket(snapshot_repo, context_repo, master)
        client = _through_client(served_path)
        _LAYERS = Layers(
            snapshot_repo=snapshot_repo,
            context_repo=context_repo,
            master=master,
            context=context,
            in_process=in_process,
            served_path=served_path,
            served=served,
            client=client,
        )
    return _LAYERS


def document_of(payload: dict[str, object]) -> dict[str, object]:
    data = payload.get("data") or payload
    block = data.get("schedule_completeness")  # type: ignore[union-attr]
    assert isinstance(block, dict), "the served answer carries no population block"
    return block


def data_of(payload: dict[str, object]) -> dict[str, object]:
    data = payload.get("data") or payload
    assert isinstance(data, dict)
    return data


# ---------------------------------------------------------------------------
# the population itself


def test_the_population_is_above_every_constant_the_matrix_forbids_as_a_ceiling():
    ids = activity_ids()
    assert len(ids) == TOTAL_ACTIVITIES
    assert TOTAL_ACTIVITIES > 200 and TOTAL_ACTIVITIES > 180
    # 105 WBS Summary rows (every 20th) and 100 LOE rows (every 21st), with the
    # overlapping multiples of 420 counted once — the group must be non-empty and named.
    assert len(non_driving_ids()) == sum(
        1
        for index in range(1, TOTAL_ACTIVITIES + 1)
        if index % SUMMARY_EVERY == 0 or index % LOE_EVERY == 0
    )
    assert len(driving_chain()) == TOTAL_ACTIVITIES - len(non_driving_ids()) - 1


def test_the_stored_population_is_counted_without_reading_rows():
    """§5's persisted number, taken from the same predicate the list path uses."""
    fixture = layers()
    scope = BackendScope(TENANT, PROJECT, REVISION)
    count, source = persisted_activity_count(fixture.master, scope)

    assert count == TOTAL_ACTIVITIES
    assert source == "activity_master_count"
    assert fixture.master.count(scope) == TOTAL_ACTIVITIES
    # Another revision is a different population, not more rows for this one.
    assert fixture.master.count(BackendScope(TENANT, PROJECT, REVISION + 1)) == 0
    # The counted size is the size of the rows the same repository actually returns, so
    # the aggregate is not being taken over a predicate a page size quietly narrows.
    listed = fixture.master.list(scope)
    assert len(listed) == count
    assert [item.activity_id for item in listed] == list(activity_ids())
    # And the id-carrying helper SCH-006 uses when it needs names, not just a size,
    # reaches the full population too.
    ids = persisted_activity_ids(fixture.master, scope)
    assert ids is not None and len(ids) == count and set(ids) == set(activity_ids())


# ---------------------------------------------------------------------------
# layer 1: in-process


def test_in_process_every_activity_is_accounted_for_five_times_over():
    data = data_of(layers().in_process)
    document = document_of(layers().in_process)

    assert document["contract"] == "cubi-schedule-completeness.v1"
    assert document["counts"] == {
        "stored": TOTAL_ACTIVITIES,
        "snapshot": TOTAL_ACTIVITIES,
        "output": TOTAL_ACTIVITIES,
        "returned_facts": TOTAL_ACTIVITIES,
        "requested": None,
        "cpm_network": TOTAL_ACTIVITIES - len(non_driving_ids()),
        "cpm_network_excluded": len(non_driving_ids()),
    }
    assert document["equality"] == {
        "stored_equals_snapshot": True,
        "snapshot_equals_output": True,
        "output_equals_facts": True,
    }
    assert document["stored_count_source"] == "activity_master_count"
    assert document["returned_facts_measured"] is True
    assert document["excluded"] == []
    assert document["unexplained_activity_ids"] == []
    assert document["unnamed_stored_shortfall"] == 0
    assert document["consistent"] is True
    require_explained(document)
    # The count the rest of the answer is divided by is the same number, and the rows
    # actually in the payload are the population, not a page of it.
    assert data["activity_count"] == TOTAL_ACTIVITIES
    assert len(data["activities"]) == TOTAL_ACTIVITIES
    assert document["identity"]["project_revision"] == REVISION


# ---------------------------------------------------------------------------
# layer 2: socket


def test_the_socket_serves_the_document_the_adapter_built():
    fixture = layers()
    served = fixture.served
    served_document = document_of(served)

    assert served["contract_version"] == "schedule-query-result.v1"
    assert served["scope"] == {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "project_revision": REVISION,
    }
    assert served_document == document_of(fixture.in_process)
    # The digest is the load-bearing part: it hashes the counts, the equality triple, the
    # exclusions and the source, so a second server agreeing on it is agreeing on all of
    # them, not merely on a shape.
    assert (
        served_document["digest"] == document_of(fixture.in_process)["digest"]
    )
    assert len(data_of(served)["activities"]) == TOTAL_ACTIVITIES
    assert data_of(served)["activity_count"] == TOTAL_ACTIVITIES


# ---------------------------------------------------------------------------
# layer 3: the web client, over the bytes the socket returned


def test_the_browser_reads_the_same_numbers_the_server_measured():
    fixture = layers()
    served_document = document_of(fixture.served)
    client = fixture.client

    assert client["digest"] == served_document["digest"]
    assert client["stored"] == served_document["counts"]["stored"]
    assert client["snapshot"] == served_document["counts"]["snapshot"]
    assert client["calculated"] == served_document["counts"]["output"]
    assert client["returned"] == served_document["counts"]["returned_facts"]
    assert client["cpmNetworkExcluded"] == served_document["counts"]["cpm_network_excluded"]
    # The client's own row count is the population, so the panel is not drawing a page
    # and reporting its length as the total.
    assert client["rows"] == TOTAL_ACTIVITIES
    assert client["servedCount"] == TOTAL_ACTIVITIES


def test_the_english_population_line_carries_the_scale_numbers():
    client = layers().client
    line = client["line"]

    assert "Population of this calculation" in line
    assert 'data-schedule-population="consistent"' in line
    assert 'stored: <bdi dir="ltr">2,100</bdi>' in line
    assert 'in the snapshot: <bdi dir="ltr">2,100</bdi>' in line
    assert 'calculated: <bdi dir="ltr">2,100</bdi>' in line
    assert 'returned: <bdi dir="ltr">2,100</bdi>' in line
    assert "of them are Level of Effort or WBS Summary rows" in line
    assert "Activities left a population without a stated reason" not in line


def test_the_persian_population_line_carries_the_same_numbers():
    line = layers().client["faLine"]

    assert "جامعهٔ این محاسبه" in line
    assert "<bdi dir=\"ltr\">۲٬۱۰۰</bdi>" in line
    assert line.count("<bdi dir=\"ltr\">۲٬۱۰۰</bdi>") == 4
    assert "سطح تلاش یا خلاصهٔ WBS" in line


# ---------------------------------------------------------------------------
# the read boundary refuses a projection that loses a row


def test_a_projection_that_returns_one_row_fewer_is_not_servable(monkeypatch):
    """The failure SCH-006 exists for, injected at the projection seam.

    A real projection does not drop rows today, so the truncation is supplied where the
    answer is built. What is under test is the boundary's reaction: the served document
    is re-checked after projection, so a shorter answer is refused with the missing id
    named instead of served as a smaller population.
    """
    fixture = layers()
    real = _project_result
    dropped = activity_ids()[-1]

    def truncating_projection(*args, **kwargs):
        projected = dict(real(*args, **kwargs))
        activities = dict(projected.get("activities") or {})
        activities.pop(dropped, None)
        projected["activities"] = activities
        return projected

    monkeypatch.setattr(
        "construction_pm.backend_p0.authoritative_schedule_query._project_result",
        truncating_projection,
    )
    provider = AuthoritativeScheduleQueryProvider(
        fixture.snapshot_repo,
        lambda: registry(),
        stored_activity_counter=lambda scope: persisted_activity_count(
            fixture.master, scope
        ),
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider, default_project_policy()
    )
    request = ScheduleQueryRequest(
        "Q-SCALE-TRUNCATED",
        ControlScope(TENANT, PROJECT, REVISION),
        "user-1",
        "show schedule",
        kind=ScheduleQueryKind.FACT,
        constraints={"snapshot_id": SNAPSHOT_ID},
    )

    with pytest.raises(BackendApplicationError) as refused:
        service.execute(
            request,
            auth_context=AuthorizationContext(
                TENANT, PROJECT, "user-1", frozenset({"project_admin"})
            ),
            calculation_context=fixture.context,
        )

    assert refused.value.code.startswith(REFUSAL_UNEXPLAINED_SHORTFALL)
    assert dropped in refused.value.code
