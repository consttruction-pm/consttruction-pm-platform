"""Readiness must say what the boot did, without letting that change whether it is ready.

The registry isolates a failing step and continues, which is what kept the 2026-12-10 instance
serving while one relation went missing. The part that was wrong is not the status rule but the
silence beside it: ``schema`` carried a version, a table count and a drift mapping, and the applied
and failed step lists lived only on the report object inside the process. A witness polling the
route could therefore not tell "this build applied five steps" from "this build could not apply
five steps" - both read as the same version number.

These tests pin the wiring: the report's own summary reaches the body verbatim on every path, the
``schema`` mapping is present even where the probe never ran, and a summary that cannot be built
degrades to a null instead of masking readiness.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from construction_pm.deployment.production_runtime import ProductionRuntime

SCHEMA_KEYS = {"version", "tables", "drift", "migration"}
# What a step failure's message really looked like in the #2439 window: the missing column, the
# table above it, and a DSN glued on the end. The first two are now reported; the last never is.
_LEAKY = (
    'column "idempotency_key" of relation "cubi_task_queue" does not exist '
    "while connecting to postgres://cubi:sekret@db.internal.supabase.co:5432/construction_pm"
)
SUMMARY = {
    "applied": 2,
    "applied_versions": [58, 59],
    "applied_more": False,
    "failed": 0,
    "failed_steps": [],
    "failed_more": False,
    "baseline": 0,
    "ledger_version": 59,
    "runtime_version": 59,
    "head_reached": True,
}


class _Report:
    ok = True
    ledger_version = 59
    table_count = 161
    drift: dict[str, Any] | None = None

    def outcomes(self, *, step_cap: int = 12) -> dict[str, object]:
        return dict(SUMMARY)


class _Legacy:
    """A report object from before the summary existed: no ``outcomes`` at all."""

    ok = True
    ledger_version = 41
    table_count = 156
    drift = None


class _Connection:
    def execute(self, sql: str) -> "_Connection":
        return self

    def fetchone(self) -> tuple[int]:
        return (1,)

    def rollback(self) -> None:
        ...


class _Pool:
    def __init__(self, *, acquire_error: Exception | None = None, probe_error: Exception | None = None):
        self.acquire_error = acquire_error
        self.probe_error = probe_error

    def stats(self) -> dict[str, int]:
        return {"max": 2, "pooled": 1, "live": 1, "idle": 1}

    def acquire(self) -> Any:
        if self.acquire_error is not None:
            raise self.acquire_error
        if self.probe_error is not None:
            connection = _Connection()
            connection.execute = lambda sql: (_ for _ in ()).throw(self.probe_error)  # type: ignore[assignment]
            return connection
        return _Connection()

    def release(self, connection: Any, *, healthy: bool) -> None:
        ...


def _runtime(
    *,
    pool: Any = None,
    report: Any = None,
    initialize_error: Exception | None = None,
    no_report_attribute: bool = False,
) -> ProductionRuntime:
    runtime = ProductionRuntime.__new__(ProductionRuntime)
    runtime.pool = _Pool() if pool is None else pool  # type: ignore[assignment]
    if not no_report_attribute:
        runtime.migration_report = _Report() if report is None else report  # type: ignore[attr-defined]

    def _initialize() -> None:
        if initialize_error is not None:
            raise initialize_error

    runtime._initialize = _initialize  # type: ignore[method-assign]
    return runtime


def test_the_boot_summary_reaches_the_ready_body_verbatim() -> None:
    payload = _runtime()._readiness()

    assert payload["status"] == "ready"
    assert payload["schema"]["migration"] == SUMMARY
    # The summary never replaces the numbers a witness already reads.
    assert payload["schema"]["version"] == 59
    assert payload["schema"]["tables"] == 161


def test_a_boot_that_lost_a_step_stays_ready_and_says_so() -> None:
    class _Damaged(_Report):
        def outcomes(self, *, step_cap: int = 12) -> dict[str, object]:
            damaged = dict(SUMMARY)
            damaged.update(
                {
                    "failed": 1,
                    "failed_steps": [
                        {"version": 12, "name": "task-queue", "signature": "UndefinedColumn:42703"}
                    ],
                }
            )
            return damaged

    payload = _runtime(report=_Damaged())._readiness()

    # Fail-isolation is the registry's documented rule: a step failure does not take readiness
    # down. What it must no longer do is stay invisible, which is what this mapping is for.
    assert payload["status"] == "ready"
    assert payload["schema"]["migration"]["failed"] == 1
    assert payload["schema"]["migration"]["failed_steps"][0]["signature"] == "UndefinedColumn:42703"


def test_every_readiness_path_answers_the_same_schema_mapping() -> None:
    paths = {
        "acquire": _runtime(pool=_Pool(acquire_error=RuntimeError("too many connections"))),
        "probe": _runtime(pool=_Pool(probe_error=RuntimeError("server closed the connection"))),
        "initialize": _runtime(initialize_error=RuntimeError("migration registry rejected")),
    }

    for name, runtime in paths.items():
        payload = runtime._readiness()
        assert payload["status"] == "not_ready", name
        assert set(payload["schema"]) == SCHEMA_KEYS, name

    assert set(_runtime()._readiness()["schema"]) == SCHEMA_KEYS


def test_a_failure_before_the_first_boot_reports_the_unknown_as_null() -> None:
    runtime = _runtime(
        pool=_Pool(acquire_error=RuntimeError("too many connections")),
        report=None,
        no_report_attribute=True,
    )

    payload = runtime._readiness()

    assert payload["schema"] == {
        "version": None,
        "tables": None,
        "drift": None,
        "migration": None,
    }


def test_a_report_that_cannot_summarize_itself_never_masks_readiness() -> None:
    payload = _runtime(report=_Legacy())._readiness()

    # A report from an older shape degrades to a null summary; the probe, the version and the
    # table count still answer, because diagnostics may not become an outage.
    assert payload["status"] == "ready"
    assert payload["schema"]["migration"] is None
    assert payload["schema"]["version"] == 41


def test_a_summary_that_raises_is_reported_as_absent(capsys: pytest.CaptureFixture[str]) -> None:
    class _Exploding(_Report):
        def outcomes(self, *, step_cap: int = 12) -> dict[str, object]:
            raise RuntimeError("summary construction failed")

    payload = _runtime(report=_Exploding())._readiness()

    assert payload["status"] == "ready"
    assert payload["schema"]["migration"] is None
    assert capsys.readouterr().err == ""


def test_the_object_verdicts_of_a_real_report_survive_the_readiness_path() -> None:
    """A hand-built summary proves the mapping; a real report proves nothing was filtered away.

    The readiness body is built from ``MigrationReport`` through ``outcomes()`` and
    ``_schema_facts()`` in this module, so the whitelist lives in the registry and the four schema
    keys live here. The object facts have to cross both.
    """

    from construction_pm.deployment.migrations import MigrationReport

    report = MigrationReport(
        ledger_version=59,
        runtime_version=60,
        table_count=161,
        failed=(
            {
                "version": 12,
                "name": "task-queue-idempotency",
                "duration_ms": 7,
                "signature": "UndefinedColumn:42703",
                "message": _LEAKY,
                "objects": [
                    {
                        "kind": "column",
                        "name": "idempotency_key",
                        "relation": "cubi_task_queue",
                        "present": False,
                        "recorded_by": 12,
                    },
                    {
                        "kind": "relation",
                        "name": "cubi_task_queue",
                        "relation": "cubi_task_queue",
                        "present": True,
                        "recorded_by": 8,
                    },
                ],
                "objects_more": False,
                "objects_status": "named",
                "manifest_rows": 41,
            },
        ),
    )

    payload = _runtime(report=report)._readiness()
    body = json.dumps(payload, sort_keys=True)
    step = payload["schema"]["migration"]["failed_steps"][0]

    assert step["objects_status"] == "named"
    assert [entry["present"] for entry in step["objects"]] == [False, True]
    assert [entry["recorded_by"] for entry in step["objects"]] == [12, 8]
    assert step["manifest_rows"] == 41
    # The step's own number and the message the report still carries for the log never cross.
    assert "duration_ms" not in step
    assert "sekret" not in body and "db.internal" not in body


def test_a_drift_block_with_object_names_crosses_the_readiness_path_untouched() -> None:
    """The runtime must not invent a second whitelist for the drift buckets.

    ``schema.migration`` is assembled field by field, so the failure-side keys had to be added there.
    ``schema.drift`` is handed over whole, which is the right shape for row 66: a step named by the
    registry arrives with the object names the ledger's own maps produced, and the only gate on those
    names is the one inside ``migrations.py``.
    """

    from construction_pm.deployment.migrations import MigrationReport

    entry = {
        "version": 5,
        "name": "project-lifecycle",
        "recorded_name": "project-lifecycle",
        "registry_name": "project-lifecycle",
        "recorded_checksum": "fd930754ba53",
        "registry_checksum": "31e9fec9fa71",
        "recorded_revision": 1,
        "registry_revision": 2,
        "objects_status": "named",
        "manifest_rows": 41,
        "manifest_tables": 166,
        "owned": ["cubi_change_claim"],
        "owned_more": False,
        "lost": ["cubi_task_queue"],
        "lost_more": True,
        "changed": ["cubi_activity"],
        "changed_more": False,
        "objects_withheld": 0,
    }
    drift = {
        "policy": "report",
        "checksum": [],
        "revision": [entry],
        "body": [],
        "structural": [],
        "recorded_hash": "e509da68c4f0dd7a",
        "current_hash": "d3eeeadf5585ed5d",
    }
    report = MigrationReport(
        ledger_version=62, runtime_version=62, table_count=167, drift=drift
    )

    payload = _runtime(report=report)._readiness()
    body = json.dumps(payload, sort_keys=True)

    assert payload["schema"]["drift"] is drift, "the readiness path rebuilt or filtered the drift block"
    served = payload["schema"]["drift"]["revision"][0]
    assert served["owned"] == ["cubi_change_claim"]
    assert served["lost"] == ["cubi_task_queue"] and served["lost_more"] is True
    assert served["objects_withheld"] == 0
    assert served["manifest_rows"] == 41
    # The two hashes that were the whole of the evidence before row 66 still answer.
    assert served["recorded_checksum"] != served["registry_checksum"]
    assert len(body) < 4096, len(body)
