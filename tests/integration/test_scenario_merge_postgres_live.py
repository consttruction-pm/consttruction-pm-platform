"""Scenario merge persistence on a real PostgreSQL (Line 2, P4 supplement).

These prove the three points the SQLite harness cannot: the merge's CAS plus journal
write is one PostgreSQL transaction, a second concurrent merge loses the CAS race
instead of re-applying, and a mid-transaction failure leaves the reflection open with
no journal row. They are *live* tests: without ``CONSTRUCTION_PM_POSTGRES_DSN`` they are
skipped, and a skip is not a pass — the unproven item stays open in the report.

This file exercises the store layer the merge service depends on
(:class:`~construction_pm.scenario_repository.PostgresScenarioRepository` through
:class:`~construction_pm.client_sync.postgres_transaction.PostgresTransactionManager`),
not a second merge implementation: the same three calls
(:meth:`insert_run`, :meth:`mark_merged`, :meth:`insert_merge`) run inside the same
transaction the service drives.
"""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier, Thread
from typing import Any

import pytest

from construction_pm.client_sync.postgres_transaction import PostgresTransactionManager
from construction_pm.scenario_repository import (
    SCENARIO_OPEN,
    PostgresScenarioRepository,
    ScenarioMergeJournal,
    ScenarioPersistenceError,
    ScenarioRecord,
    ScenarioRun,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

TENANT = "scenario-merge-pg-live"
REFLECTION = "project-scenario-pg-live"
SOURCE = "project-scenario-pg-live-src"
# The race test keeps its own reflection: the atomicity test above merges the
# shared REFLECTION row and a real database carries that committed state into
# this test, whose setup insert would then be refused as SCENARIO_ALREADY_EXISTS.
REFLECTION_RACE = REFLECTION + "-race"
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


def _record(project_id: str = REFLECTION) -> ScenarioRecord:
    return ScenarioRecord(
        tenant_id=TENANT,
        project_id=project_id,
        source_tenant_id=TENANT,
        source_project_id=SOURCE,
        source_revision=7,
        created_by="merge-pg-actor",
        created_at=NOW,
        status=SCENARIO_OPEN,
    )


def _run(run_id: str, scenario_project_id: str = REFLECTION) -> ScenarioRun:
    return ScenarioRun(
        run_id=run_id,
        tenant_id=TENANT,
        scenario_project_id=scenario_project_id,
        kind="merge",
        base_project_id=SOURCE,
        base_revision=7,
        target_revision=0,
        created_by="merge-pg-actor",
        created_at=NOW,
        payload={"grid": []},
    )


def _journal(
    merge_id: str,
    run_id: str,
    scenario_project_id: str = REFLECTION,
    actor_user_id: str = "merge-pg-actor",
) -> ScenarioMergeJournal:
    detail: dict[str, Any] = {"atomic": True, "records": []}
    return ScenarioMergeJournal(
        merge_id=merge_id,
        tenant_id=TENANT,
        scenario_project_id=scenario_project_id,
        source_project_id=SOURCE,
        source_revision_before=7,
        source_revision_after=8,
        reflection_revision=0,
        actor_user_id=actor_user_id,
        recorded_at=NOW,
        outcome="applied",
        run_id=run_id,
        detail=detail,
    )


class _DeliberateRollback(Exception):
    pass


def test_the_merge_write_commits_and_rolls_back_as_one_postgres_transaction():
    """Unproven #1: the CAS flip, the run and the journal are all-or-nothing.

    The service drives these three writes inside one ``TransactionManager.transaction()``;
    against SQLite the harness proves the sequence — here the same sequence must survive a
    real PostgreSQL commit and a real PostgreSQL rollback.
    """

    with connect() as conn:
        repo = PostgresScenarioRepository(conn)
        repo.initialize()
        conn.commit()

        with PostgresTransactionManager(conn).transaction():
            repo.insert(_record())
            repo.insert_run(_run("run-pg-commit"))
            repo.mark_merged(
                tenant_id=TENANT,
                project_id=REFLECTION,
                actor_user_id="merge-pg-actor",
                merged_at=NOW,
            )
            repo.insert_merge(_journal("merge-pg-commit", "run-pg-commit"))
        conn.commit()

        stored = repo.get(TENANT, REFLECTION)
        assert stored is not None and stored.status == "merged", stored
        merges = repo.list_merges(TENANT, REFLECTION)
        assert [item.outcome for item in merges] == ["applied"], merges
        assert repo.get_run(TENANT, "run-pg-commit") is not None

        # One failed write must leave *nothing*: the status flip, the run and the journal
        # vanish together, which is what "the merge was not attempted" has to mean.
        rollback_reflection = REFLECTION + "-rollback"
        with pytest.raises(_DeliberateRollback):
            with PostgresTransactionManager(conn).transaction():
                repo.insert(_record(rollback_reflection))
                repo.insert_run(_run("run-pg-rollback", rollback_reflection))
                repo.mark_merged(
                    tenant_id=TENANT,
                    project_id=rollback_reflection,
                    actor_user_id="merge-pg-actor",
                    merged_at=NOW,
                )
                repo.insert_merge(
                    _journal("merge-pg-rollback", "run-pg-rollback", rollback_reflection)
                )
                raise _DeliberateRollback()
        conn.commit()

        rolled = repo.get(TENANT, rollback_reflection)
        assert rolled is None or rolled.status == SCENARIO_OPEN, rolled
        assert repo.get_run(TENANT, "run-pg-rollback") is None
        assert repo.list_merges(TENANT, rollback_reflection) == ()


def test_a_second_concurrent_merge_loses_the_cas_race():
    """Unproven #2: two simultaneous merge transactions, exactly one wins.

    Both threads hold their own PostgreSQL session and read the reflection as ``open``;
    a barrier releases them together, so both drive ``mark_merged`` against the same row.
    PostgreSQL serialises the row updates: the loser's
    ``UPDATE ... WHERE status='open'`` re-evaluates against the winner's committed row,
    matches zero rows, and its whole transaction — journal entry included — is refused.
    """

    outcome: dict[str, str] = {}
    ready = Barrier(2)

    def _attempt(tag: str, conn, repo) -> None:
        ready.wait(timeout=30)
        try:
            with PostgresTransactionManager(conn).transaction():
                repo.insert_run(_run(f"run-{tag}", REFLECTION_RACE))
                repo.mark_merged(
                    tenant_id=TENANT,
                    project_id=REFLECTION_RACE,
                    actor_user_id=f"actor-{tag}",
                    merged_at=NOW,
                )
                repo.insert_merge(
                    _journal(f"merge-{tag}", f"run-{tag}", REFLECTION_RACE, f"actor-{tag}")
                )
            outcome[tag] = "applied"
        except ScenarioPersistenceError as exc:
            conn.rollback()
            outcome[tag] = str(exc)

    with connect() as conn_a, connect() as conn_b:
        winner_repo = PostgresScenarioRepository(conn_a)
        winner_repo.initialize()
        conn_a.commit()
        loser_repo = PostgresScenarioRepository(conn_b)
        loser_repo.initialize()
        conn_b.commit()

        winner_repo.insert(_record(REFLECTION_RACE))
        conn_a.commit()

        # Both sessions hold their own committed view of the same open row.
        assert winner_repo.get(TENANT, REFLECTION_RACE).status == SCENARIO_OPEN
        assert loser_repo.get(TENANT, REFLECTION_RACE).status == SCENARIO_OPEN

        threads = [
            Thread(target=_attempt, args=("a", conn_a, winner_repo)),
            Thread(target=_attempt, args=("b", conn_b, loser_repo)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert not any(thread.is_alive() for thread in threads), outcome

    applied = sorted(tag for tag, result in outcome.items() if result == "applied")
    refused = {tag: result for tag, result in outcome.items() if result != "applied"}
    assert len(applied) == 1, outcome
    assert refused and all(
        "SCENARIO_STATE_CONFLICT" in message for message in refused.values()
    ), outcome

    with connect() as conn:
        repo = PostgresScenarioRepository(conn)
        final = repo.get(TENANT, REFLECTION_RACE)
        assert final is not None and final.status == "merged", final
        assert final.merged_by == f"actor-{applied[0]}", final
        merges = repo.list_merges(TENANT, REFLECTION_RACE)
        # Unproven #3, store half: exactly one journal row, from the winner only.
        assert [item.outcome for item in merges] == ["applied"], merges
        assert merges[0].actor_user_id == f"actor-{applied[0]}", merges
        assert all(item.run_id == f"run-{applied[0]}" for item in merges), merges
        assert merges[0].source_revision_before == 7, merges
        assert merges[0].detail.get("atomic") is True, merges


def test_replace_helper_covers_the_record_identity():
    """The rollback branch builds its row from the same contract, not a hand tuple."""
    record = _record()
    assert replace(record, project_id=REFLECTION + "-other").project_id.endswith("-other")
    assert replace(record, project_id=REFLECTION + "-other").source_project_id == SOURCE
