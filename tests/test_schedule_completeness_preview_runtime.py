from __future__ import annotations

"""SCH-006 — the preview composition carries the whole stored population.

Matrix §5 ("High-volume Activities and schedule inclusion tests") names five quantities
that have to be compared and forbids an arbitrary constant — 180 or 200 — from truncating
the stored data, the query scope, the snapshot or the exports.
``tests/test_schedule_completeness_scale.py`` answers that at 2,100 activities over the
production composition (adapter, socket, browser-client). This file answers it over the
composition the preview server actually mounts, which is the one the Schedule run panel
talks to and the one whose wiring line 3 changed: the preview passes
``stored_activity_counter=lambda scope: persisted_activity_count(`` into the query service
in ``src/construction_pm/preview/runtime.py``. Line 1's activity-scale bundle measured 254
activities in a browser and never named what the evaluator returned, so demo-scale preview
numbers on their own left §5's ceiling question open.

The population is seeded through the preview's own repository — the same class over the same
connection the mounted routes use — and read back through the two HTTP routes the run panel
calls: publish a schedule snapshot, then ask the schedule query API for ``kind="fact"``.
Nothing here stubs the composer or the evaluator; the five numbers come out of one
calculation inside one process.
"""

import json
from decimal import Decimal
from io import BytesIO
import time

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
    persisted_activity_count,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID
from construction_pm.schedule_completeness import require_explained
from construction_pm.scheduling.activity import ActivityType
from construction_pm.scheduling.time_duration import DurationUnit

PROJECT = "preview-rps-01"
SNAPSHOT_CONTRACT = "p6-schedule-snapshot-api.v1"
QUERY_CONTRACT = "schedule-query.v1"

# Above both constants §5 calls out, and the non-driving stride is the same coprime spacing
# the scale witness uses, so a ceiling could not land quietly on one row kind. The preview
# seeds fourteen demo activities, so the seed below tops the project up to exactly this
# number rather than adding an untracked amount to it.
TARGET_POPULATION = 2_100
SUMMARY_EVERY = 20
_SEED_PREFIX = "Z"


def _request(app, method: str, path: str, *, body: bytes = b"", cookie: str | None = None):
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if body:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status
        captured["headers"] = response_headers

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, raw: bytes) -> dict[str, object]:
    assert status in (200, 201), (status, raw[:600])
    payload = json.loads(raw)
    assert isinstance(payload, dict), payload
    return payload


def _seeded_id(index: int) -> str:
    return f"{_SEED_PREFIX}{index:04d}"


def _activity(scope: BackendScope, activity_id: str, index: int, wbs_id: str) -> ActivityMaster:
    """Seed one row, alternating the two kinds the completeness contract separates.

    Every 20th row is a WBS Summary — out of the CPM network but still required to be
    counted, snapshotted and returned; the rest drive the network. The kinds come back off
    the persisted ``activity_type`` column, so a truncated projection loses a summary as
    visibly as it loses a task. The preview project has a canonical WBS tree, so each row
    carries a real ``wbs_id``: the repository refuses an unassigned activity there, which is
    the product's own rule rather than a fixture convenience.
    """
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        duration_value=Decimal("2"),
        duration_unit=DurationUnit.WORKING_DAY,
        name=f"Scale witness activity {activity_id}",
        activity_type=(
            ActivityType.WBS_SUMMARY if index % SUMMARY_EVERY == 0 else ActivityType.TASK_DEPENDENT
        ),
        wbs_id=wbs_id,
    )


class PreviewPopulation:
    """One preview runtime, seeded once, asked once, over the routes the UI calls."""

    def __init__(
        self, runtime, revision: int, seeded_ids: tuple[str, ...], seed_start: int
    ) -> None:
        self.runtime = runtime
        self.revision = revision
        self.seeded_ids = seeded_ids
        self.seed_start = seed_start
        self.scope = BackendScope(PREVIEW_TENANT_ID, PROJECT, revision)
        self.master = SQLiteActivityMasterRepository(runtime.connection)
        self.stored_count, self.stored_source = persisted_activity_count(
            self.master, self.scope
        )
        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = session.session_id
        snapshot = _json(
            *_request(
                runtime.app,
                "POST",
                f"/api/projects/{PROJECT}/p6/schedule/snapshots",
                body=json.dumps({"contract_version": SNAPSHOT_CONTRACT, "timezone": "UTC"}).encode(
                    "utf-8"
                ),
                cookie=cookie,
            )
        )
        self.snapshot_id = str(snapshot["snapshot_id"])
        self.answer = _json(
            *_request(
                runtime.app,
                "POST",
                "/api/v1/schedule/query",
                body=json.dumps(
                    {
                        "contract_version": QUERY_CONTRACT,
                        "query_id": "sch-006-preview-runtime-population",
                        "scope": {
                            "tenant_id": PREVIEW_TENANT_ID,
                            "project_id": PROJECT,
                            "project_revision": revision,
                        },
                        "requested_by": getattr(session, "user_id", "preview-admin"),
                        "query_text": "Show calculated schedule facts for this saved snapshot.",
                        "kind": "fact",
                        "language": "en",
                        "constraints": {"snapshot_id": self.snapshot_id},
                    }
                ).encode("utf-8"),
                cookie=cookie,
            )
        )
        self.data: dict[str, object] = self.answer["data"]
        self.document: dict[str, object] = self.data["schedule_completeness"]

    @property
    def served_ids(self) -> set[str]:
        rows = self.data["activities"]
        if isinstance(rows, dict):
            return {str(key) for key in rows}
        return {
            str(row.get("activity_id") if isinstance(row, dict) else row)
            for row in rows  # type: ignore[union-attr]
        }

    @property
    def summary_ids(self) -> set[str]:
        return {
            item.activity_id
            for item in self.master.list(self.scope)
            if item.activity_type is ActivityType.WBS_SUMMARY
        }


@pytest.fixture(scope="module")
def population(tmp_path_factory: pytest.TempPathFactory) -> PreviewPopulation:
    database = tmp_path_factory.mktemp("sch-006-preview-population") / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        revision = next(
            int(row["revision"])
            for row in runtime.store.project_rows()
            if row["project_id"] == PROJECT
        )
        scope = BackendScope(PREVIEW_TENANT_ID, PROJECT, revision)
        master = SQLiteActivityMasterRepository(runtime.connection)
        wbs_ids = tuple(
            str(row[0])
            for row in runtime.connection.execute(
                "SELECT wbs_id FROM wbs_master WHERE tenant_id=? AND project_id=? "
                "AND project_revision=? ORDER BY wbs_id",
                (PREVIEW_TENANT_ID, PROJECT, revision),
            ).fetchall()
        )
        assert wbs_ids, "the preview project is expected to carry a canonical WBS tree"
        stored = {item.activity_id for item in master.list(scope)}
        start = len(stored) + 1
        seeded = tuple(_seeded_id(index) for index in range(start, TARGET_POPULATION + 1))
        assert not stored & set(seeded), "seeded ids must not overwrite demo activities"
        # Written inside one transaction the repository recognises as the caller's, so the
        # population costs one commit rather than one fsync per row.
        if not runtime.connection.in_transaction:
            runtime.connection.execute("BEGIN IMMEDIATE")
        began = time.monotonic()
        try:
            for offset, activity_id in enumerate(seeded, start=start):
                master.save(_activity(scope, activity_id, offset, wbs_ids[(offset - 1) % len(wbs_ids)]))
            runtime.connection.commit()
        except BaseException:
            runtime.connection.rollback()
            raise
        seeding = time.monotonic() - began
        assert seeding < 180, f"seeding took {seeding:.1f}s"
        yield PreviewPopulation(runtime, revision, seeded, start)
    finally:
        runtime.close()


def test_the_preview_repository_holds_the_whole_population_before_any_query(
    population: PreviewPopulation,
) -> None:
    assert population.stored_count == TARGET_POPULATION
    assert population.stored_source == "activity_master_count"
    assert len(population.master.list(population.scope)) == TARGET_POPULATION
    # The forbidden ceilings sit inside the stored data, not outside it.
    assert TARGET_POPULATION > 200 > 180


def test_the_preview_accounts_for_the_five_quantities_over_the_whole_population(
    population: PreviewPopulation,
) -> None:
    document = population.document
    assert document["contract"] == "cubi-schedule-completeness.v1"
    counts = document["counts"]
    assert counts["stored"] == TARGET_POPULATION
    assert counts["snapshot"] == TARGET_POPULATION
    assert counts["output"] == TARGET_POPULATION
    assert counts["returned_facts"] == TARGET_POPULATION
    assert document["equality"] == {
        "stored_equals_snapshot": True,
        "snapshot_equals_output": True,
        "output_equals_facts": True,
    }
    assert document["stored_count_source"] == "activity_master_count"
    assert document["returned_facts_scope"] == "calculated_output"
    assert document["returned_facts_measured"] is True
    assert document["unexplained_activity_ids"] == []
    assert document["unnamed_stored_shortfall"] == 0
    assert document["consistent"] is True
    # The refusal that fires when a stored activity disappears without being named.
    require_explained(document)
    # The fifth §5 quantity: the source revision the numbers were measured against.
    assert document["identity"]["project_revision"] == population.revision
    assert population.answer["contract_version"] == "schedule-query-result.v1"
    assert population.answer["scope"] == {
        "tenant_id": PREVIEW_TENANT_ID,
        "project_id": PROJECT,
        "project_revision": population.revision,
    }


def test_the_seeded_row_kinds_reach_the_document_as_the_contract_reports_them(
    population: PreviewPopulation,
) -> None:
    """Non-driving rows are counted and returned while staying out of the CPM network."""
    expected_summaries = {
        activity_id
        for activity_id, index in zip(
            population.seeded_ids, range(population.seed_start, TARGET_POPULATION + 1)
        )
        if index % SUMMARY_EVERY == 0
    }
    assert expected_summaries, "the seed must include the non-driving kind §5 asks about"
    assert expected_summaries == population.summary_ids, (
        "every 20th seeded row must persist and read back as a summary"
    )
    document = population.document
    assert document["counts"]["cpm_network_excluded"] == len(expected_summaries)
    assert document["counts"]["cpm_network"] == TARGET_POPULATION - len(expected_summaries)
    assert sorted(document["cpm_network_excluded_activity_ids"]) == sorted(expected_summaries)
    # Being non-driving is not being dropped: ``excluded`` is the list of populations that
    # lost activities with a reason code, and at this scale nothing is lost at all.
    assert document["excluded"] == []
    # The kind survives into the served fact row, not only into the counters.
    rows = population.data["activities"]
    target = sorted(expected_summaries)[0]
    row = (
        rows[target]
        if isinstance(rows, dict)
        else next(
            item
            for item in rows
            if (item.get("activity_id") if isinstance(item, dict) else item) == target
        )
    )
    # The fact row for a non-driving id is a real calculated row, not a placeholder. The
    # row itself carries dates and float rather than the row kind, which is why §5's
    # comparison rests on the four counters plus ``cpm_network_excluded_activity_ids``.
    assert isinstance(row, dict), row
    assert {"start", "finish", "duration"} <= set(row)


def test_the_preview_returns_every_stored_activity_as_a_fact_row(
    population: PreviewPopulation,
) -> None:
    assert population.data["activity_count"] == TARGET_POPULATION
    assert len(population.data["activities"]) == TARGET_POPULATION
    served = population.served_ids
    assert set(population.seeded_ids) <= served
    assert {item.activity_id for item in population.master.list(population.scope)} == served


def test_the_document_digest_covers_the_population_it_claims(
    population: PreviewPopulation,
) -> None:
    from construction_pm.schedule_completeness import _digest

    digest = population.document["digest"]
    assert isinstance(digest, str) and len(digest) == 64
    assert digest == _digest(population.document)
    # Truncating a stored count to a §5 constant changes the digest, so a served number and
    # a served digest cannot both be a page of something larger.
    tampered = json.loads(json.dumps(population.document))
    tampered["counts"]["stored"] = 200
    assert _digest(tampered) != digest
