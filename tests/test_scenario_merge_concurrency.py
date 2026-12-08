"""Two simultaneous merges over one store: the CAS decides, the journal stays honest.

Unproven items #2 and #3 from the P4 supplement, proven in the environment this host
actually has (file-backed SQLite, two connections, one session store). The Postgres
counterparts live in ``tests/integration/test_scenario_merge_postgres_live.py`` and are
skipped until ``CONSTRUCTION_PM_POSTGRES_DSN`` exists — a skip is not a pass.

What makes this a race and not two sequential merges: two :class:`Harness` stacks, each
with its own SQLite connection to the same file, share one session store; a barrier
releases both merge calls together. Both therefore hold their own read of the reflection
as ``open`` and both drive :meth:`ScenarioMergeService.merge` to its
``mark_merged(..., expected_status='open')`` guard inside ``BEGIN IMMEDIATE``. SQLite
serialises the writers; the loser's guarded flip then refuses instead of re-applying,
and its attempt is recorded as a ``failed`` journal row — never as a second ``applied``.

The invariants under race, all asserted against the *store*, not against the winner's
own response: exactly one ``applied`` journal row, the loser's refusal is one of the
service's documented concurrency codes, the source holds the merged value exactly once
(no lost update and no double apply), and no duplicated activity row exists.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from threading import Barrier, Thread

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.backend_p0.models import BackendScope
from construction_pm.preview.storage import PREVIEW_TENANT_ID, PreviewSessionRepository
from construction_pm.scenario_merge import ScenarioMergeService
from construction_pm.scenario_api import ScenarioError

from test_scenario_diff import _service as _difference_service
from test_scenario_merge import _bump, _merge_service, _seed_source
from test_scenario_service import Harness

SOURCE = "CUBI-SRC"

# The loser of the CAS race is refused at one of these documented gates: it either
# sees the winner's committed status up front, its guarded flip loses inside the
# write transaction, or the winner's committed apply has already removed the
# difference before the loser's comparison reads — the last is exactly the Help's
# "no changes to merge" refusal (p.21), so it is an honest outcome, not a defect.
_LOSER_CODES = {
    "SCENARIO_ALREADY_MERGED",
    "SCENARIO_NOTHING_TO_MERGE",
    "SCENARIO_RUN_STALE",
    "SCENARIO_MERGE_APPLY_FAILED",
}


@pytest.fixture
def raced(tmp_path: pytest.TempPathFactory):
    """Two merge stacks over one file-backed store, sharing one session registry."""

    shared_sessions = PreviewSessionRepository()
    stacks = tuple(
        Harness(
            # Autocommit (isolation_level=None) so each stack's seeding is immediately
            # visible to the other connection, the way two browser sessions see one
            # database; the merge path itself still owns its BEGIN IMMEDIATE writes.
            sqlite3.connect(
                tmp_path / "race.sqlite3",
                check_same_thread=False,
                timeout=10.0,
                isolation_level=None,
            ),
            sessions=shared_sessions,
        )
        for _ in range(2)
    )
    for stack in stacks:
        stack.connection.execute("PRAGMA foreign_keys = ON")
        stack.connection.execute("PRAGMA busy_timeout = 5000")
    try:
        yield stacks
    finally:
        for stack in stacks:
            stack.connection.close()


def _merge_for(stack: Harness) -> ScenarioMergeService:
    """The same composition the merge suite uses, minus the baseline stub.

    ``transactions`` stays each stack's own ``SQLiteTransactionManager``, because the
    CAS race is between two *connections*; sharing one manager would serialise the
    threads in Python and prove nothing about the store.
    """

    return _merge_service(stack, differences=_difference_service(stack))


def test_two_simultaneous_merge_requests_exactly_one_applies(raced, tmp_path) -> None:
    stack_a, stack_b = raced
    session_id = stack_a.sign_in("racer-1", ("project_admin",))
    _seed_source(stack_a, session_id)
    created = stack_a.service.create_reflection(session_id, SOURCE, now=stack_a.clock())
    reflection_id = created["scenario"]["project_id"]
    _bump(stack_a, reflection_id, "A100", duration_value=Decimal("8"))

    # Both stacks see the same open reflection through their own connection.
    assert stack_b.scenarios.get(PREVIEW_TENANT_ID, reflection_id).status == "open"

    merge_a = _merge_for(stack_a)
    merge_b = _merge_for(stack_b)
    results: dict[str, tuple[str, object]] = {}
    ready = Barrier(2)

    def _attempt(tag: str, stack: Harness, service: ScenarioMergeService) -> None:
        ready.wait(timeout=30)
        try:
            body = service.merge(session_id, reflection_id, now=stack.clock())
            results[tag] = ("applied", body)
        except ScenarioError as exc:
            results[tag] = ("refused", exc.code)

    threads = (
        Thread(target=_attempt, args=("a", stack_a, merge_a)),
        Thread(target=_attempt, args=("b", stack_b, merge_b)),
    )
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), results

    winners = sorted(tag for tag, (state, _) in results.items() if state == "applied")
    refused = {
        tag: code
        for tag, (state, code) in results.items()
        if state == "refused"
    }
    assert len(winners) == 1, results
    assert refused, f"the loser must be refused, not silently re-apply: {results}"
    assert all(code in _LOSER_CODES for code in refused.values()), results

    winner_body = results[winners[0]][1]
    journal = stack_a.scenarios.list_merges(PREVIEW_TENANT_ID, reflection_id)
    applied = [item for item in journal if item.outcome == "applied"]
    failed = [item for item in journal if item.outcome == "failed"]
    assert len(applied) == 1, journal
    assert applied[0].run_id == winner_body["run_id"], journal
    assert applied[0].detail.get("atomic") is True, journal
    assert len(applied) + len(failed) == len(journal), journal

    # The source holds the merged value exactly once: no lost update, no double apply.
    scope = BackendScope(
        PREVIEW_TENANT_ID, SOURCE, stack_a.scope(SOURCE).project_revision
    )
    rows = SQLiteActivityMasterRepository(stack_a.connection).list(scope)
    durations = {
        row.activity_id: row.duration_value for row in rows if row.activity_id == "A100"
    }
    assert durations == {"A100": Decimal("8")}, durations
    duplicated = stack_a.connection.execute(
        "SELECT COUNT(*) FROM activity_master WHERE tenant_id=? AND project_id=?"
        " AND activity_id='A100'",
        (PREVIEW_TENANT_ID, SOURCE),
    ).fetchone()[0]
    assert duplicated == 1, duplicated

    # Durability: the same invariants must hold in the FILE, read through a fresh
    # connection. A race that leaked an open transaction would hide its writes
    # behind an uncommitted snapshot on one of the race connections and lose them
    # at process exit — the journal, the link status and the merged value all have
    # to be committed on disk, not merely visible to the winner's own connection.
    disk = sqlite3.connect(tmp_path / "race.sqlite3")
    try:
        applied_on_disk = disk.execute(
            "SELECT count(*) FROM scenario_merge WHERE outcome='applied'"
        ).fetchone()[0]
        status_on_disk = disk.execute(
            "SELECT status FROM scenario_reflection"
        ).fetchone()[0]
        duration_on_disk = disk.execute(
            "SELECT duration_value FROM activity_master"
            " WHERE tenant_id=? AND project_id=? AND activity_id='A100'",
            (PREVIEW_TENANT_ID, SOURCE),
        ).fetchone()[0]
    finally:
        disk.close()
    assert applied_on_disk == 1, (applied_on_disk, journal)
    assert status_on_disk == "merged", status_on_disk
    assert duration_on_disk == "8", duration_on_disk
