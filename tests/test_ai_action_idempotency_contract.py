"""§2.A — the idempotency claim is measured where it is actually decided.

Three layers decide whether a repeated CUBI tool call can be answered without a second write, and
each one has its own rules, so each is tested on its own:

1. :class:`SQLiteAIActionExecutionIdempotencyStore` - the durable register a tool handler shares
   with its mutation. This is the only layer that can turn a retry into a replay of the first
   answer, and it is what "store" means in the registry's tier column.
2. The gateway journal (``tests/test_gateway_audit_sqlite.py``, ``TestWriteJournal``) - claim,
   replay, ``GATEWAY_INVOCATION_IN_PROGRESS`` for a crashed claim. Already pinned there, so this
   module only checks that the connector cannot reach the replay branch.
3. The contract, and the transport that fills its key. A contract may not advertise
   ``idempotent=True`` for anything with a side effect while ``mcp_server.py`` mints a fresh
   ``mcp-<uuid>`` per ``tools/call``, and the mid-execution failure path (``AIActionRuntime.execute``
   marking an outcome ``uncertain`` instead of retrying) is pinned by
   ``test_execution_failure_is_marked_uncertain_and_cannot_be_replayed``.

What is added here is the store tier - replay, reuse, and a mutation that died halfway - plus the
census that no shipped contract makes a claim the transport cannot honour.
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.backend_p0.idempotency import fingerprint

REPO = Path(__file__).resolve().parents[1]
KEY = "key-activity-create-1"


def _load_instrument():
    """The instrument is a ``tools/`` script, not a package module."""

    path = REPO / "tools" / "assistant_contract_integrity.py"
    spec = importlib.util.spec_from_file_location("assistant_contract_integrity", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _request(operation: str = "activity.create", **extra) -> str:
    return fingerprint(
        {
            "operation": operation,
            "tenant_id": "tenant-1",
            "project_id": "project-1",
            "project_revision_id": "7",
            "payload": dict(extra),
        }
    )


def _store() -> tuple[SQLiteAIActionExecutionIdempotencyStore, sqlite3.Connection]:
    connection = sqlite3.connect(":memory:")
    return SQLiteAIActionExecutionIdempotencyStore(connection), connection


def _run(
    store,
    *,
    mutation,
    key: str = KEY,
    mark: str | None = None,
    tool_name: str = "activity.create",
    tenant_id: str = "tenant-1",
    project_id: str = "project-1",
):
    return store.execute(
        tenant_id=tenant_id,
        project_id=project_id,
        tool_name=tool_name,
        idempotency_key=key,
        request_fingerprint=_request(payload=mark or "dig"),
        mutation=mutation,
    )


class _Writes:
    """A stand-in for the authoritative use case: it counts how often the mutation ran."""

    def __init__(self, answer=None, raises: Exception | None = None) -> None:
        self.calls = 0
        self.answer = answer
        self.raises = raises

    def __call__(self) -> dict[str, object]:
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        return self.answer if self.answer is not None else {"activity_id": "A-100", "count": 1}


def _rows(connection) -> list[tuple]:
    return connection.execute(
        "SELECT tenant_id, project_id, tool_name, idempotency_key, result_json "
        "FROM ai_action_tool_idempotency ORDER BY rowid"
    ).fetchall()


# ---------------------------------------------------------------------------
# 1. The durable register: replay, reuse, and a mutation that died halfway
# ---------------------------------------------------------------------------


def test_a_repeated_key_replays_the_first_answer_and_never_writes_twice() -> None:
    store, connection = _store()
    mutation = _Writes()

    first = _run(store, mutation=mutation)
    replay = _run(store, mutation=mutation)

    assert first == {"activity_id": "A-100", "count": 1}
    assert replay == first, "a replay must answer with the stored bytes, not a fresh answer"
    assert mutation.calls == 1, "the authoritative use case ran twice for one key"
    assert len(_rows(connection)) == 1


def test_the_replayed_answer_survives_the_connection_being_reopened(tmp_path) -> None:
    path = tmp_path / "idempotency.sqlite3"
    connection = sqlite3.connect(str(path))
    store = SQLiteAIActionExecutionIdempotencyStore(connection)
    mutation = _Writes(answer={"activity_id": "A-100", "sequence": 1})
    _run(store, mutation=mutation)
    connection.commit()
    connection.close()

    reopened = sqlite3.connect(str(path))
    later = _Writes(answer={"activity_id": "A-100", "sequence": 2})
    answer = _run(SQLiteAIActionExecutionIdempotencyStore(reopened), mutation=later)

    assert answer == {"activity_id": "A-100", "sequence": 1}
    assert later.calls == 0, "a durable key must outlive the process that wrote it"
    reopened.close()


def test_one_key_cannot_carry_two_different_requests() -> None:
    store, connection = _store()
    mutation = _Writes()
    _run(store, mutation=mutation, mark="dig")

    with pytest.raises(AIActionRuntimeError) as refused:
        _run(store, mutation=mutation, mark="concrete")

    assert str(refused.value) == "AI_ACTION_IDEMPOTENCY_KEY_REUSE"
    assert mutation.calls == 1, "a mismatched replay must not reach the use case"
    assert _rows(connection)[0][4] is not None, "the first answer must stay recorded"


def test_a_mutation_that_dies_halfway_leaves_the_key_closed_not_reusable() -> None:
    """The mid-failure case: the write may have committed, so the register must refuse a retry.

    A handler cannot tell the store that nothing happened, and the store cannot know it either.
    Re-running the mutation on the next call would be a second write for one key; answering from
    the empty record would invent a result. It raises instead.
    """

    store, connection = _store()
    mutation = _Writes(raises=RuntimeError("response lost after the insert"))

    with pytest.raises(RuntimeError, match="response lost"):
        _run(store, mutation=mutation)

    rows = _rows(connection)
    assert len(rows) == 1, "the claim is durable even when the mutation died"
    assert rows[0][4] is None, "no answer was recorded, so none may be replayed"

    second = _Writes()
    with pytest.raises(AIActionRuntimeError) as refused:
        _run(store, mutation=second)
    assert str(refused.value) == "AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED"
    assert second.calls == 0, "an unfinished key must not silently run the write again"


def test_an_answer_that_is_not_a_mapping_is_not_recorded() -> None:
    store, connection = _store()
    mutation = _Writes()
    mutation.answer = ["not", "a", "mapping"]  # type: ignore[assignment]

    with pytest.raises(AIActionRuntimeError) as refused:
        _run(store, mutation=mutation)

    assert str(refused.value) == "AI_ACTION_IDEMPOTENCY_RESULT_INVALID"
    assert mutation.calls == 1


def test_a_key_belongs_to_one_tenant_one_project_and_one_tool() -> None:
    """Replay is scoped, so a shared uuid cannot answer for a different project."""

    store, connection = _store()
    first = _Writes(answer={"activity_id": "A-1"})
    _run(store, mutation=first)
    other_project = _Writes(answer={"activity_id": "A-2"})
    _run(store, mutation=other_project, project_id="project-2")
    other_tool = _Writes(answer={"template_id": "T-1"})
    _run(store, mutation=other_tool, tool_name="form_create")

    assert (first.calls, other_project.calls, other_tool.calls) == (1, 1, 1)
    assert {row[1] for row in _rows(connection)} == {"project-1", "project-2"}
    assert len(_rows(connection)) == 3


@pytest.mark.parametrize("blank", ["", "   ", None, 7])
def test_a_key_that_could_not_be_replayed_is_refused_before_the_claim(blank) -> None:
    store, connection = _store()
    mutation = _Writes()

    with pytest.raises(AIActionRuntimeError):
        _run(store, mutation=mutation, key=blank)

    assert mutation.calls == 0
    assert _rows(connection) == []


# ---------------------------------------------------------------------------
# 2. The contract, measured over the surfaces a host can actually reach
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def booted():
    """One boot for the whole tier: contracts from both surfaces, plus the instrument's rows."""

    instrument = _load_instrument()
    surface = instrument.boot()
    contracts = {**surface["preview"], **surface["connector"]}
    rows, _problems = instrument.analyse(surface)
    return instrument, contracts, rows


def test_no_capability_with_a_side_effect_advertises_idempotency(booted) -> None:
    _instrument, contracts, _rows = booted
    writes = sorted(
        (c for c in contracts.values() if c.side_effect != "none"), key=lambda c: c.capability_id
    )
    assert writes, "the surfaces must still carry writes for this to mean anything"
    lying = sorted(c.capability_id for c in writes if c.idempotent)
    assert lying == [], f"writes claiming replay safety: {lying}"
    for contract in writes:
        assert contract.approval_mode == "human", contract.capability_id
        assert contract.revision_required is True, contract.capability_id


def test_every_read_advertises_idempotency_and_no_approval(booted) -> None:
    _instrument, contracts, _rows = booted
    reads = sorted((c for c in contracts.values() if c.side_effect == "none"), key=lambda c: c.capability_id)
    assert reads
    assert all(c.idempotent and c.approval_mode == "none" for c in reads)


def test_every_write_id_is_declared_in_an_idempotency_tier(booted) -> None:
    """§2.A: the tools that are *not* idempotent are named, not implied.

    ``handler_guard`` is the tier the registry documentation carries: ``store`` (the durable
    register ran), ``threaded`` (the key reached a call but no register owns the answer) and
    ``none`` (the key is accepted and dropped). Every write id resolves to exactly one, so a host
    reading the catalog is told which recovery a retry can expect.
    """

    instrument, _contracts, rows = booted
    writes = [row for row in rows if row["side_effect"] != "none"]
    assert writes
    assert {row["handler_guard"] for row in writes} <= {"store", "threaded", "none"}
    for row in writes:
        assert row["advertised_idempotent"] is False, row["id"]
        # ``supported_idempotent`` is the instrument's verdict for one call path: the handler may
        # own a durable register, but the connector hands it a new key every time.
        assert row["supported_idempotent"] is False, row["id"]
        assert row["transport_evidence"], row["id"]
    unknown = sorted(row["id"] for row in writes if not row["origins"])
    assert unknown == [], f"write ids the static analysis cannot see: {unknown}"


def test_the_registration_source_holds_no_literal_idempotency_claim(booted) -> None:
    instrument = booted[0]
    unconditional, where = instrument.registration_claims_idempotency_unconditionally()
    assert unconditional is False, f"idempotent is a literal again at {where}"


def test_the_connector_hands_every_call_a_fresh_key(booted) -> None:
    instrument = booted[0]
    fresh, where = instrument.transport_mints_a_fresh_key()
    assert fresh is True, where
    assert "mcp-" in where and "uuid" in where, where


class TestTheWriteGuardTieringIsPinned:
    """The tier is a write-safety decision, so its shape is a test, not a prose count.

    ``handler_guard`` says which recovery a retried write can expect: ``store`` (a durable register
    owns the answer), ``threaded`` (the proposal key reaches a durable call) and ``none`` (the key is
    accepted and dropped). :func:`test_every_write_id_is_declared_in_an_idempotency_tier` proves every
    write resolves to exactly one tier, but it only checks the tier *set* -- it does not pin *how many*
    ids land in each, nor *which* ids are the guard-less nine. That leaves a real drift open: a handler
    that silently gains or loses a durable store call moves its id between tiers while every existing
    assertion still passes, and ``ASSISTANT_TOOL_REGISTRY.md`` recorded the ``store 14 / threaded 14 /
    none 9`` split as a bare count with the nine ids never named. Here the split and the exact nine are
    pinned -- the same shape as pinning a surface's exact membership rather than only its size.
    """

    #: Measured with ``tools/assistant_contract_integrity.py`` on this tree: the nine write ids whose
    #: handler chain reaches neither a durable register nor a threaded key, so a retry that gets past
    #: the approval gate would run them again (the connector hands each call a fresh key).
    GUARD_NONE_IDS = frozenset(
        {
            "change.draft_request",
            "coaching.progress_record",
            "coaching.session_start",
            "compliance.run_checks",
            "field.log_event",
            "form_clone",
            "form_workflow",
            "global_change.execute",
            "report.run",
        }
    )

    def _writes(self, rows):
        return [row for row in rows if row["side_effect"] != "none"]

    def test_the_write_guard_tiers_split_14_14_9(self, booted) -> None:
        _instrument, _contracts, rows = booted
        writes = self._writes(rows)
        assert len(writes) == 37, sorted(row["id"] for row in writes)
        split: dict[str, int] = {}
        for row in writes:
            split[row["handler_guard"]] = split.get(row["handler_guard"], 0) + 1
        assert split == {"store": 14, "threaded": 14, "none": 9}, split

    def test_the_guard_less_writes_are_named_not_counted(self, booted) -> None:
        _instrument, _contracts, rows = booted
        none_ids = {
            row["id"] for row in self._writes(rows) if row["handler_guard"] == "none"
        }
        assert none_ids == self.GUARD_NONE_IDS, (
            f"a write gained a durable guard (left `none`): {sorted(self.GUARD_NONE_IDS - none_ids)}; "
            f"a write lost its guard (entered `none`): {sorted(none_ids - self.GUARD_NONE_IDS)}"
        )
