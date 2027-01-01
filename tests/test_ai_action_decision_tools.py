"""DECISION-TOOLS - the assistant's ``decision.*`` answers are the approvals page's own rows.

Why this file exists: the workbench serves an approval-decision plane over HTTP
(``enterprise_workbench_http.py:905-917`` registers ``GET``/``POST /approvals/<id>/decisions``) and
``MigrationStep(15, "reference-enterprise")`` deploys its tables, but no composition ever built a
store for the assistant. The capability therefore existed on the served page and nowhere else, which
is the gap this unit closes: the tools below answer from ``EnterpriseWorkbenchStore`` itself, the one
object the route writes through, so an assistant decision and an approvals-window decision are the
same row rather than two dialects of it.

Three shapes here are not inventions of this suite, and each is pinned to the line that forces it:

* two authority axes, not one. The plane gates on ``unified_roles(roles)`` against
  ``ENTERPRISE_WRITE_ROLES`` (:45/:46, applied at :991/:997) while the Gateway gates on the
  project-membership grant (``_LEVEL_PERMISSIONS``, application/authorization.py:189-205).
  ``test_a_role_the_plane_excludes...`` and ``test_a_project_grant_that_stops_at_read...`` each
  hold a context where one axis says yes and the other says no, so a mount that consults only the
  axis it was written against turns red.
* the write is not its own proof. ``record_decision`` issues its UPDATE with ``AND revision=?`` and
  throws the cursor away (:624-636), so a concurrent bump leaves a decision row, an idempotency row
  and an audit entry behind while the approval never moved. The tool re-reads and refuses;
  ``test_a_lost_update...`` plants exactly that store and demands the refusal, which is also the
  product gap this unit records rather than fixes.
* the store's one-shot key is per approval (:598-601), the AI-action key is per execution, so the
  tool namespaces the execution key. Replaying one execution is a duplicate; a second approved
  proposal is not, and both legs are here because those two sentences are the whole difference.

Help basis: the verbs are read off the archived *Approving or rejecting timesheets* and *Approving or
rejecting status updates* procedures in ``engineering-v26``, and the third verb the register admits is
printed by none of the six archived corpora. That is derived from ``pages.txt``/``outline.json``
below, not asserted from a table of numbers.
"""

from __future__ import annotations

import inspect
import json
import os
import pathlib
import re
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_decision_tools import (
    DECISION_READ_FIELDS,
    DECISION_RECORD_FIELD_AUDIT,
    DECISION_RECORD_FIELDS,
    DECISION_STATUS_AFTER,
    DECISION_TOOL_BUILDERS,
    DECISION_UNDOCUMENTED,
    DECISION_VERBS,
    DECISIONS_CONTRACT_VERSION,
    DECISION_WRITE_CONTRACT_VERSION,
    build_decision_dependencies,
    build_decision_read_tool,
    build_decision_record_tool,
    build_decision_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import (
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    AuthorizationContext,
    ENGINEERING_WRITE_ROLES,
    Permission,
    default_project_policy,
    unified_roles,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.enterprise_workbench_http import (
    ENTERPRISE_READ_ROLES,
    ENTERPRISE_WRITE_ROLES,
    EnterpriseWorkbenchStore,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "T-1"
PROJECT_ID = "P-1"
OTHER_PROJECT = "P-2"
APPROVAL_ID = "apv-timesheet-1"
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"
ROOT = pathlib.Path(__file__).resolve().parents[1]
HELP = ROOT / "docs" / "reference" / "help"

#: The seven keys ``EnterpriseWorkbenchStore._decision`` publishes (:641-658). ``decision.read``
#: is a pass-through, so this set is the store's contract and not the tool's.
DECISION_ROW_KEYS = {
    "decision_id",
    "approval_id",
    "expected_revision",
    "decision",
    "comment",
    "actor_id",
    "occurred_at",
}


def _store(conn: sqlite3.Connection) -> EnterpriseWorkbenchStore:
    store = EnterpriseWorkbenchStore(conn)
    store.initialize()
    return store


def _seed_approval(
    store: EnterpriseWorkbenchStore,
    approval_id: str = APPROVAL_ID,
    **changes: object,
) -> dict[str, object]:
    """One pending timesheet approval, through the import path so the id is stable.

    ``ensure_record`` writes revision 1 with no ``updated_at``, the same shape the seeded reference
    approvals have; the route's ``_validate_payload`` is deliberately bypassed because this suite
    tests the tools against the store, not the middleware's form rules.
    """

    payload: dict[str, object] = {
        "title": "Week 50 timesheet",
        "project_id": PROJECT_ID,
        "status": "pending",
        "kind": "timesheet",
        "amount": 42.5,
    }
    payload.update(changes)
    store.ensure_record(
        TENANT_ID, "approvals", approval_id, payload, actor_id="u-owner"
    )
    return store.get(TENANT_ID, "approvals", approval_id)


class _Grants:
    """The project-membership axis only: which level the account holds in this project."""

    def __init__(self, level: str | None) -> None:
        self.level = level
        self.calls: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        self.calls.append((tenant_id, project_id, user_id))
        if self.level is None:
            return None
        return SimpleNamespace(level=self.level, is_owner=False)


def _dependencies(conn: sqlite3.Connection, **changes: object):
    values: dict[str, object] = {
        "enterprise_store": _store(conn),
        "authorization_policy": default_project_policy(),
        "clock": lambda: datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc),
    }
    values.update(changes)
    return build_decision_dependencies(**values)


def _tools(conn: sqlite3.Connection, **changes: object):
    """The pair plus their dependencies, composed as one bag over one connection."""

    dependencies = _dependencies(conn, **changes)
    tools = build_decision_tools(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    return {tool.tool_name: tool for tool in tools}, dependencies


def _context(
    roles: frozenset[str] = frozenset({"project_admin"}),
    project_id: str = PROJECT_ID,
    project_revision_id: str = "0",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=project_id,
        subject_id="u-owner",
        project_revision_id=project_revision_id,
        roles=roles,
    )


def _proposal(tool, context: AIActionRuntimeContext) -> AIActionProposal:
    proposal = AIActionProposal(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-decision-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    return proposal


def _answer(tool, payload, context=None, idempotency_key: str = "idem-1") -> dict:
    """Validate then execute, the order the Gateway executor uses.

    ``project_revision_id`` is pinned to ``"1"`` because the plane's sessions carry a real
    revision and ``_session`` refuses a non-canonical one; it is the project revision, never the
    approval revision, and the stale-revision legs below change only ``expected_revision``.
    """

    context = context or _context(project_revision_id="1")
    validated = dict(tool.validate_payload(payload))
    if tool.validate_scope is not None:
        tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), idempotency_key, context))


def _record(conn, payload=None, **changes):
    by_name, dependencies = _tools(conn, **changes)
    _seed_approval(dependencies.store)
    return by_name, dependencies, payload or {
        "approval_id": APPROVAL_ID,
        "decision": "approve",
        "expected_revision": 1,
    }


# -- the surface as the Gateway and the registry see it -------------------------------------


def test_both_ids_are_registered_with_the_axes_the_gateway_publishes() -> None:
    """The permission map entry is the project axis; the class is derived from ``tool.action``.

    ``side_effect`` is ``_SIDE_EFFECT_MAP[tool.action]`` (qoder_capability_registration.py:244), so
    ``decision.record`` lands in ``write`` because it was built with ``action="create"`` and not
    because anything here says so. That is why the census gains a write rather than a destructive.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert sorted(by_name) == ["decision.read", "decision.record"]
    contracts = {
        contract.capability_id: contract
        for contract in register_tools_as_capabilities(CapabilityRegistry(), tuple(by_name.values()))
    }
    read = contracts["decision.read"]
    assert (read.side_effect, read.approval_mode, read.revision_required) == ("none", "none", False)
    assert read.permission == "project.read" == canonical_permission_for("decision.read")
    assert read.service_binding == "ai_action_runtime.read:decision.read"
    assert read.supported_hosts == ("qoder", "internal")
    write = contracts["decision.record"]
    assert (write.side_effect, write.approval_mode, write.revision_required) == ("write", "human", True)
    assert write.permission == "project.write" == canonical_permission_for("decision.record")
    assert write.service_binding == "ai_action_runtime.propose:decision.record"


def test_the_definitions_pass_the_registrys_own_validation() -> None:
    """Descriptions are bounded by ``validate()``; the bound is measured, not quoted from a doc."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for name, tool in by_name.items():
        tool.validate()
        assert len(tool.description) < 500, (name, len(tool.description))
        assert tool.resource_domain == "decision", name
        assert tool.input_schema["additionalProperties"] is False, name
        assert tool.validate_scope is not None, name
    assert by_name["decision.read"].requires_human_approval is False
    assert by_name["decision.record"].requires_human_approval is True
    assert tuple(builder.__name__ for builder in DECISION_TOOL_BUILDERS) == (
        "build_decision_read_tool",
        "build_decision_record_tool",
    )


def test_the_read_answers_only_for_the_approval_it_names() -> None:
    conn = sqlite3.connect(":memory:")
    tool = _tools(conn)[0]["decision.read"]
    with pytest.raises(ValueError) as raised:
        tool.validate_payload({})
    assert str(raised.value) == "DECISION_READ_FIELD_REQUIRED"
    with pytest.raises(ValueError) as raised:
        tool.validate_payload({"approval_id": APPROVAL_ID, "status": "pending"})
    assert str(raised.value) == "DECISION_READ_FIELD_NOT_ALLOWED"
    assert tool.input_schema["required"] == ["approval_id"]
    assert set(tool.input_schema["properties"]) == set(DECISION_READ_FIELDS)


def test_the_record_refuses_every_input_that_could_restate_the_row() -> None:
    conn = sqlite3.connect(":memory:")
    tool = _tools(conn)[0]["decision.record"]
    cases = [
        ({"decision": "approve", "expected_revision": 1}, "DECISION_RECORD_FIELD_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "expected_revision": 1}, "DECISION_RECORD_FIELD_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "decision": "approve"}, "DECISION_RECORD_FIELD_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "decision": "delegate", "expected_revision": 1}, "DECISION_INVALID"),
        ({"approval_id": APPROVAL_ID, "decision": "approve"}, "DECISION_RECORD_FIELD_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": "1"}, "EXPECTED_REVISION_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": True}, "EXPECTED_REVISION_REQUIRED"),
        ({"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1, "status": "approved"}, "DECISION_RECORD_FIELD_NOT_ALLOWED"),
        ({"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1, "reason": 7}, "DECISION_RECORD_TEXT_FIELD_INVALID"),
    ]
    for payload, code in cases:
        with pytest.raises(ValueError) as raised:
            tool.validate_payload(payload)
        assert str(raised.value) == code, (payload, raised.value)
    assert tool.input_schema["required"] == ["approval_id", "decision", "expected_revision"]
    assert set(tool.input_schema["properties"]) == set(DECISION_RECORD_FIELDS)
    assert tool.input_schema["properties"]["decision"]["enum"] == list(DECISION_VERBS)
    # The store checks the type before it compares and does not coerce a digit string (:581), so the
    # tool's refusal must be the store's code, not a paraphrase of it.
    assert "EXPECTED_REVISION_REQUIRED" in {code for _, code in cases}


# -- the three verbs, read back from the register ------------------------------------------


@pytest.mark.parametrize(
    ("verb", "status"),
    [("approve", "approved"), ("reject", "rejected"), ("request_changes", "changes_requested")],
)
def test_each_verb_moves_the_approval_to_the_status_the_store_implies(verb, status) -> None:
    """The mapping is the store's own ``next_status`` literal (:615), so it is compared to that."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    payload["decision"] = verb
    answer = _answer(by_name["decision.record"], payload)
    assert answer["kind"] == "decision_recorded"
    assert answer["contract_version"] == DECISION_WRITE_CONTRACT_VERSION
    assert answer["decisions_contract"] == DECISIONS_CONTRACT_VERSION
    assert answer["approval"]["status"] == status
    assert answer["approval"]["revision"] == 2
    assert answer["read_back"] == {"verified": True, "status": status, "revision": 2}
    assert answer["decision"]["decision"] == verb
    assert answer["revision_before"] == 1
    assert answer["writes_performed"] == 1
    assert answer["scope"] == {"tenant_id": TENANT_ID, "project_id": PROJECT_ID}
    assert answer["provenance"]["actor_id"] == "u-owner"
    assert answer["provenance"]["idempotency_key"] == "idem-1"
    # The row the page would show: same store, same tenant, same approval.
    stored = dependencies.store.get(TENANT_ID, "approvals", APPROVAL_ID)
    assert stored["status"] == status and stored["revision"] == 2
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID)[0]["decision"] == verb
    # The published transition table is the module's, and the module's is the store's.
    assert answer["status_transitions"] == {
        key: DECISION_STATUS_AFTER[key] for key in sorted(DECISION_STATUS_AFTER)
    }
    assert DECISION_STATUS_AFTER[verb] == status


def test_the_recorded_decision_carries_the_comment_and_the_actor_of_the_execution() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    payload["reason"] = "  Overtime line entered twice.  "
    answer = _answer(by_name["decision.record"], payload)
    row = dependencies.store.decisions(TENANT_ID, APPROVAL_ID)[0]
    assert set(row) == DECISION_ROW_KEYS and len(row) == 7
    assert row["comment"] == "Overtime line entered twice."
    assert row["actor_id"] == "u-owner"
    assert row["expected_revision"] == 1
    assert answer["decision"] == dict(row)
    assert answer["reason"] == "Overtime line entered twice."
    assert answer["approval"]["approval_id"] == APPROVAL_ID
    assert answer["approval"]["title"] == "Week 50 timesheet"


def test_an_approval_with_no_decision_yet_answers_with_an_empty_table() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _seed_approval(dependencies.store)
    answer = _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID})
    assert answer["count"] == 0 and answer["items"] == []
    assert answer["contract_version"] == DECISIONS_CONTRACT_VERSION
    assert answer["approval_status"] == "pending"
    assert answer["approval_revision"] == 1
    # The read is the store's tuple, not a re-shaping of it.
    assert answer["items"] == list(dependencies.store.decisions(TENANT_ID, APPROVAL_ID))


# -- the store's guards, surfaced under the store's own codes ---------------------------------


def test_a_proposal_that_describes_an_old_revision_is_refused_before_any_write() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    dependencies.store.update(
        TENANT_ID, "approvals", APPROVAL_ID, {"comment": "edited in the window"},
        actor_id="u-other", expected_revision=1,
    )
    assert dependencies.store.get(TENANT_ID, "approvals", APPROVAL_ID)["revision"] == 2
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.record"], payload)
    assert str(raised.value) == "STALE_REVISION"
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID) == ()
    # A corrected proposal for the revision that now stands is still writable.
    again = _answer(by_name["decision.record"], {**payload, "expected_revision": 2}, idempotency_key="idem-2")
    assert again["approval"]["revision"] == 3


def test_a_revision_that_moves_inside_the_execution_is_refused_by_the_store() -> None:
    """``validate_scope`` is an early no; the guard is the store comparing again at :602."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    tool = by_name["decision.record"]
    context = _context(project_revision_id="1")
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, context)
    dependencies.store.update(
        TENANT_ID, "approvals", APPROVAL_ID, {"comment": "moved after the proposal"},
        actor_id="u-other", expected_revision=1,
    )
    with pytest.raises(AIActionRuntimeError) as raised:
        tool.execute(validated, _proposal(tool, context), "idem-inside", context)
    assert str(raised.value) == "STALE_REVISION"
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID) == ()


def test_replaying_one_approved_execution_writes_no_second_decision() -> None:
    """Two refusals, in the order the plane actually produces them, both leaving one row.

    Through the tool the replay is a ``STALE_REVISION``: recording a decision bumps the approval
    from 1 to 2, so the payload of the earlier execution can no longer describe the row it names.
    Reaching the store with that key instead -- the shape a proposal validated while the revision
    still matched takes -- answers ``DUPLICATE_DECISION``, because ``record_decision`` tests the
    idempotency row (:598-601) *before* it compares revisions (:602). Asserting only the second
    code would describe a guard the assistant never routes through; asserting only the first would
    hide that a replay is refused as a duplicate, not as a conflict.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    first = _answer(by_name["decision.record"], payload)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.record"], payload, idempotency_key="idem-1")
    assert str(raised.value) == "STALE_REVISION"
    tool = by_name["decision.record"]
    context = _context(project_revision_id="1")
    validated = tool.validate_payload(payload)
    with pytest.raises(AIActionRuntimeError) as raised:
        tool.execute(validated, _proposal(tool, context), "idem-1", context)
    assert str(raised.value) == "DUPLICATE_DECISION"
    rows = dependencies.store.decisions(TENANT_ID, APPROVAL_ID)
    assert len(rows) == 1
    assert rows[0]["decision_id"] == first["decision"]["decision_id"]
    assert dependencies.store.get(TENANT_ID, "approvals", APPROVAL_ID)["revision"] == 2


def test_a_second_approved_proposal_may_decide_the_same_approval_again() -> None:
    """The namespace is ``cubi-ai-action:<execution key>``, so a new execution is a new decision.

    Without that separation the plane would be unusable: rejecting after an approve is a legitimate
    act the served page allows, and the store's one-shot rule is per key, not per approval.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    _answer(by_name["decision.record"], payload, idempotency_key="exec-1")
    second = _answer(
        by_name["decision.record"],
        {**payload, "decision": "reject", "expected_revision": 2, "reason": "Reopened."},
        idempotency_key="exec-2",
    )
    rows = dependencies.store.decisions(TENANT_ID, APPROVAL_ID)
    assert [row["decision"] for row in rows] == ["reject", "approve"], rows
    assert second["approval"]["status"] == "rejected"
    assert second["approval"]["revision"] == 3


def test_a_lost_update_under_the_store_is_caught_by_the_read_back() -> None:
    """The product gap this unit records instead of papering over.

    ``record_decision`` discards the cursor of ``UPDATE ... AND revision=?`` (:624-636), so a
    concurrent bump leaves the decision row, the idempotency row and the audit entry behind while
    the approval never moved. A tool that reported the envelope it built from the payload would
    publish a status the register does not hold; the read-back turns it into a refusal, and the
    surviving decision row is what makes the gap a gap rather than a hypothesis.
    """

    class _LostUpdateStore(EnterpriseWorkbenchStore):
        def _execute(self, sql, params=()):
            if sql.strip().upper().startswith("UPDATE ENTERPRISE_RECORDS"):
                self.dropped = getattr(self, "dropped", 0) + 1
                return self.connection.execute("SELECT 1 WHERE 0")
            return super()._execute(sql, params)

    conn = sqlite3.connect(":memory:")
    store = _LostUpdateStore(conn)
    store.initialize()
    dependencies = _dependencies(conn, enterprise_store=store)
    _seed_approval(store)
    tool = build_decision_tools(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    by_name = {item.tool_name: item for item in tool}
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(
            by_name["decision.record"],
            {"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1},
        )
    assert str(raised.value) == "DECISION_STATUS_READ_BACK_FAILED"
    assert store.dropped == 1
    stuck = store.get(TENANT_ID, "approvals", APPROVAL_ID)
    assert stuck["status"] == "pending" and stuck["revision"] == 1
    # The orphan: a decision was journalled against an approval that never moved.
    rows = store.decisions(TENANT_ID, APPROVAL_ID)
    assert [row["decision"] for row in rows] == ["approve"], rows


# -- the two authority axes ------------------------------------------------------------------


def test_a_role_the_plane_excludes_is_refused_although_the_project_grant_admits_write() -> None:
    """Grant axis yes, role axis no.

    ``engineer`` holds ``project.write`` through the membership level
    (``_LEVEL_PERMISSIONS[ACCESS_LEVEL_WRITE]``) but is absent from
    ``ENTERPRISE_WRITE_ROLES`` (:46), which is what the served approvals window checks. A mount
    that only asked the Gateway would hand the assistant a write the page refuses.
    """

    conn = sqlite3.connect(":memory:")
    grants = _Grants(ACCESS_LEVEL_WRITE)
    by_name, dependencies = _tools(conn, project_access=grants)
    _seed_approval(dependencies.store)
    context = AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id="u-engineer",
        project_revision_id="1",
        roles=frozenset({"engineer"}),
    )
    auth = AuthorizationContext(
        TENANT_ID, PROJECT_ID, "u-engineer", frozenset({"engineer"})
    ).with_grant(SimpleNamespace(level=ACCESS_LEVEL_WRITE, is_owner=False))
    assert dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE) is True
    assert unified_roles(frozenset({"engineer"})) & ENGINEERING_WRITE_ROLES == frozenset()
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.record"], {
            "approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1
        }, context=context)
    assert str(raised.value) == "DECISION_WRITE_DENIED"
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID) == ()
    assert grants.calls == [(TENANT_ID, PROJECT_ID, "u-engineer")]


def test_a_project_grant_that_stops_at_read_is_refused_although_the_plane_admits_write() -> None:
    """Role axis yes, grant axis no -- the opposite direction, and the opposite refusal code.

    ``planner`` is a writer to the workbench (:46) but a read-level member of this project, so the
    scoping check is what refuses. The two refusal codes are distinct on purpose: one tells the
    caller to ask for a membership change, the other tells them their account type is wrong.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn, project_access=_Grants(ACCESS_LEVEL_READ))
    _seed_approval(dependencies.store)
    assert unified_roles(frozenset({"planner"})) & ENTERPRISE_WRITE_ROLES == frozenset({"planner"})
    assert "planner" in ENGINEERING_WRITE_ROLES and "viewer" in ENTERPRISE_READ_ROLES
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(
            by_name["decision.record"],
            {"approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1},
            context=_context(roles=frozenset({"planner"}), project_revision_id="1"),
        )
    assert str(raised.value) == "DECISION_WRITE_NOT_AUTHORIZED"
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID) == ()


def test_a_read_refuses_a_role_the_window_itself_would_refuse() -> None:
    """``scheduler`` can write a schedule and holds the project grant; it is not an engineering reader."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn, project_access=_Grants(ACCESS_LEVEL_WRITE))
    _seed_approval(dependencies.store)
    assert unified_roles(frozenset({"scheduler"})) & ENTERPRISE_READ_ROLES == frozenset()
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID},
                 context=_context(roles=frozenset({"scheduler"}), project_revision_id="1"))
    assert str(raised.value) == "DECISION_READ_DENIED"
    # The same account as a viewer answers, because the page admits a viewer too.
    again = _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID},
                    context=_context(roles=frozenset({"viewer"}), project_revision_id="1"))
    assert again["count"] == 0


def test_scope_comes_from_the_session_and_never_from_the_payload() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _seed_approval(dependencies.store)
    other = _seed_approval(dependencies.store, "apv-other-project", project_id=OTHER_PROJECT)
    assert other["project_id"] == OTHER_PROJECT
    answer = _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID})
    assert answer["scope"] == {"tenant_id": TENANT_ID, "project_id": PROJECT_ID}
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.read"], {"approval_id": "apv-other-project"})
    assert str(raised.value) == "DECISION_APPROVAL_SCOPE_MISMATCH"
    # A row of another tenant is not somebody else's answer either: it is simply not here.
    dependencies.store.ensure_record(
        "T-2", "approvals", "apv-other-tenant",
        {"title": "Other tenant", "project_id": PROJECT_ID, "status": "pending"},
        actor_id="u-owner",
    )
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.read"], {"approval_id": "apv-other-tenant"})
    assert str(raised.value) == "ENTERPRISE_RECORD_NOT_FOUND"
    # The write refuses the same row for the same reason, and the refusal is not a soft no.
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.record"], {
            "approval_id": "apv-other-project", "decision": "approve", "expected_revision": 1
        })
    assert str(raised.value) == "DECISION_APPROVAL_SCOPE_MISMATCH"
    assert dependencies.store.decisions(TENANT_ID, "apv-other-project") == ()
    assert dependencies.store.get(TENANT_ID, "approvals", "apv-other-project")["status"] == "pending"


def test_an_approval_that_belongs_to_no_project_gets_its_own_refusal() -> None:
    """``approvals.ts:54`` writes ``newProject.value || null``, so the row can be unscoped.

    Only a mismatch is a scoping attack; a row nobody owns is a different no, and collapsing the
    two would describe an absent owner as a foreign one.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _seed_approval(dependencies.store, "apv-unscoped", project_id=None)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.read"], {"approval_id": "apv-unscoped"})
    assert str(raised.value) == "DECISION_APPROVAL_UNSCOPED"
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.record"], {
            "approval_id": "apv-unscoped", "decision": "approve", "expected_revision": 1
        })
    assert str(raised.value) == "DECISION_APPROVAL_UNSCOPED"
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["decision.read"], {"approval_id": "apv-never-seeded"})
    assert str(raised.value) == "ENTERPRISE_RECORD_NOT_FOUND"


def test_a_session_without_a_project_or_with_an_invented_revision_is_refused_first() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    tool = by_name["decision.read"]
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(tool, {"approval_id": APPROVAL_ID},
                context=_context(project_id="", project_revision_id="1"))
    assert str(raised.value) == "DECISION_PROJECT_SCOPE_REQUIRED"
    for revision in ("01", "-1", "x"):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(tool, {"approval_id": APPROVAL_ID},
                    context=_context(project_revision_id=revision))
        assert str(raised.value) == "DECISION_PROJECT_REVISION_INVALID", revision


def test_the_proposal_must_have_been_raised_by_the_session_that_executes_it() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _seed_approval(dependencies.store)
    tool = by_name["decision.record"]
    context = _context(project_revision_id="1")
    payload = tool.validate_payload({
        "approval_id": APPROVAL_ID, "decision": "approve", "expected_revision": 1
    })
    for change in (
        {"project_id": OTHER_PROJECT},
        {"project_revision_id": "2"},
        {"requested_by": "u-other"},
    ):
        drifted = replace(_proposal(tool, context), **change)
        with pytest.raises(AIActionRuntimeError) as raised:
            tool.execute(payload, drifted, "idem-drift", context)
        assert str(raised.value) == "DECISION_TOOL_SCOPE_MISMATCH", change
    assert dependencies.store.decisions(TENANT_ID, APPROVAL_ID) == ()


# -- reading the trail -----------------------------------------------------------------------


def test_the_read_reports_the_trail_newest_first() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    _answer(by_name["decision.record"], payload, idempotency_key="exec-1")
    _answer(by_name["decision.record"], {**payload, "decision": "reject", "expected_revision": 2},
            idempotency_key="exec-2")
    rows = dependencies.store.decisions(TENANT_ID, APPROVAL_ID)
    assert len(rows) == 2
    # ``ORDER BY occurred_at DESC`` cannot be trusted to separate two inserts a microsecond apart,
    # and an ordering test that passes on insertion order proves nothing. Stamp the older decision
    # with the later clock and the newer with the earlier one: a read that followed insertion order
    # answers reject, approve, and the store's own tuple is the control.
    dependencies.store._execute(
        "UPDATE enterprise_approval_decisions SET occurred_at=? WHERE decision_id=?",
        ("2026-12-23T09:00:00+00:00", rows[0]["decision_id"]),
    )
    dependencies.store._execute(
        "UPDATE enterprise_approval_decisions SET occurred_at=? WHERE decision_id=?",
        ("2026-12-23T10:00:00+00:00", rows[1]["decision_id"]),
    )
    answer = _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID})
    assert answer["count"] == 2
    assert [item["occurred_at"] for item in answer["items"]] == [
        "2026-12-23T10:00:00+00:00",
        "2026-12-23T09:00:00+00:00",
    ]
    assert [item["decision"] for item in answer["items"]] == ["approve", "reject"]
    assert answer["items"] == list(dependencies.store.decisions(TENANT_ID, APPROVAL_ID))
    assert answer["approval_status"] == "rejected"
    assert answer["approval_revision"] == 3
    for item in answer["items"]:
        assert set(item) == DECISION_ROW_KEYS, item


def test_the_read_publishes_the_help_basis_alongside_the_write() -> None:
    """The envelope names what Help prints and what CUBI adds, so the answer is auditable alone."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies, payload = _record(conn)
    answer = _answer(by_name["decision.record"], {**payload, "reason": "Confirmed with the foreman."})
    basis = answer["help_basis"]
    assert set(basis["fields"]) == set(DECISION_RECORD_FIELDS) - {"approval_id"}
    assert basis["cubi_extension"] == list(DECISION_UNDOCUMENTED) == ["expected_revision", "reason"]
    assert basis["fields"]["decision"]["verdict"] == "documented"
    for name, entry in DECISION_RECORD_FIELD_AUDIT.items():
        assert entry["verdict"] in {"documented", "extension"}, name
        assert entry["topic"] and entry["help_wording"], name
        assert isinstance(entry["reason"], str) and len(entry["reason"]) > 40, name
        assert entry["verdict"] == ("extension" if name in DECISION_UNDOCUMENTED else "documented")


# -- composition ------------------------------------------------------------------------------


def test_composing_the_dependencies_runs_no_statement() -> None:
    """The deployed builder runs while the WSGI app is assembled, outside any request.

    ``RequestConnection`` refuses everything there, so a builder that initialized the plane would
    take down the deployment instead of one capability. The count is both assertion and control:
    one call means the mount path initializes it, zero means the builder stayed inert.
    """

    class _CountingStore(EnterpriseWorkbenchStore):
        def __init__(self, connection: sqlite3.Connection) -> None:
            super().__init__(connection)
            self.initialize_calls = 0

        def initialize(self) -> None:
            self.initialize_calls += 1
            super().initialize()

    conn = sqlite3.connect(":memory:")
    store = _CountingStore(conn)
    store.initialize()
    assert store.initialize_calls == 1
    dependencies = build_decision_dependencies(
        enterprise_store=store,
        authorization_policy=default_project_policy(),
        project_access=None,
    )
    assert store.initialize_calls == 1
    build_decision_read_tool(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    assert store.initialize_calls == 1


def test_the_composition_refuses_a_store_on_another_connection() -> None:
    """The Postgres store never commits (:712), so the caller's transaction is the only commit.

    A decision on one connection and a journal on another are two facts, not one, so the identity
    check runs before either tool is built.
    """

    left = sqlite3.connect(":memory:")
    right = sqlite3.connect(":memory:")
    dependencies = _dependencies(right)
    with pytest.raises(AIActionRuntimeError) as raised:
        build_decision_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(left),
            transaction_manager=SQLiteTransactionManager(left),
        )
    assert str(raised.value) == "AI_ACTION_DECISION_TOOL_TRANSACTION_CONNECTION_MISMATCH"
    with pytest.raises(AIActionRuntimeError) as raised:
        build_decision_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(right),
            transaction_manager=SimpleNamespace(),
        )
    assert str(raised.value) == "AI_ACTION_DECISION_TOOL_TRANSACTION_CONNECTION_MISMATCH"


def test_the_migrations_that_deploy_the_plane_are_already_pinned_and_the_tail_did_not_move() -> None:
    """No new step: the relations arrived with ``reference-enterprise`` long before this unit.

    Step 15's run resolves through ``initialize_reference_enterprise_schema`` to this store's own
    ``initialize()``, and step 16 revokes the client roles off the schema, which is why the served
    store -- not a second connection -- is the only way in. The tail has moved five
    times since this unit was written (main took 75 for
    "identity-self-registered-account", pushing this branch's four steps to 76
    "ai-usage-ledger", 77 "ai-credit-pricing", 78 "ai-credit-settlement" and 79
    "ai-credit-sharing"), so the pin names the current tail rather than asserting the
    count never changes.
    """

    assert len(PRODUCTION_STEPS) == 80
    assert PRODUCTION_STEPS[-1].version == 80
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    by_name = {step.name: step for step in PRODUCTION_STEPS}
    assert by_name["reference-enterprise"].version == 15
    assert by_name["identity-self-registered-account"].version == 75
    assert by_name["ai-usage-ledger"].version == 76
    assert by_name["ai-credit-pricing"].version == 77
    assert by_name["ai-credit-settlement"].version == 78
    source = inspect.getsource(by_name["reference-enterprise"].run)
    assert "initialize_reference_enterprise_schema" in source
    from construction_pm.importing import reference_postgres

    deployed = inspect.getsource(reference_postgres.initialize_reference_enterprise_schema)
    assert "PostgresEnterpriseWorkbenchStore" in deployed and ".initialize()" in deployed
    hardening = inspect.getsource(by_name["post-reference-state-and-data-api-hardening"].run)
    assert "REVOKE" in hardening.upper() and "SCHEMA public" in hardening
    conn = sqlite3.connect(":memory:")
    _store(conn)
    tables = {
        str(row[0])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'enterprise_%'"
        )
    }
    assert {
        "enterprise_records",
        "enterprise_approval_decisions",
        "enterprise_idempotency",
        "enterprise_audit",
    } <= tables, sorted(tables)


def _source(rel: str) -> str:
    return (ROOT / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")


def test_every_served_composition_mounts_the_pair() -> None:
    """Three compositions, three mounts, all proved against the committed text.

    The deployed builder and the stdio connector each compose their own bag, and the connector is
    the process Qoder launches: a mount that reached only the first two would answer nothing to the
    one host the family exists for. ``production_runtime`` is read rather than imported because
    composing it needs a live Postgres.
    """

    production = _source("src/construction_pm/deployment/production_runtime.py")
    assert "from ..enterprise_workbench_http import PostgresEnterpriseWorkbenchStore" in production
    assert "enterprise_store = PostgresEnterpriseWorkbenchStore(connection)" in production
    assert "ai_decision_dependencies = build_decision_dependencies(" in production
    assert "decisions=ai_decision_dependencies," in production
    preview = _source("src/construction_pm/preview/runtime.py")
    assert "ai_decision_dependencies = build_decision_dependencies(" in preview
    assert "decisions=ai_decision_dependencies," in preview
    assert "enterprise_store=EnterpriseWorkbenchStore(connection)," in preview
    connector = _source("src/construction_pm/mcp_server_cli.py")
    assert "connector_enterprise.initialize()" in connector
    assert "decisions=connector_decisions," in connector
    registry = _source("src/construction_pm/ai_action_tool_registry.py")
    assert "if decisions is not None:" in registry
    gateway_map = _source("src/construction_pm/qoder_capability_registration.py")
    assert '"decision.read": "project.read",' in gateway_map
    assert '"decision.record": "project.write",' in gateway_map


def test_the_route_and_the_assistant_answer_with_the_same_contract(tmp_path) -> None:
    """The contract string the served page returns is the one this family publishes.

    Scraped from the middleware rather than restated: a page that bumps its contract while the
    assistant keeps answering with the old one is exactly the drift a constant in a test would hide.
    """

    served = re.findall(
        r'"contract_version": "([^"]+)"',
        _source("src/construction_pm/enterprise_workbench_http.py"),
    )
    assert DECISIONS_CONTRACT_VERSION in served, served
    route = _source("src/construction_pm/enterprise_workbench_http.py")
    assert 'if kind == "approvals" and action == "decisions":' in route
    conn = sqlite3.connect(":memory:")
    store = _store(conn)
    _seed_approval(store)
    store.record_decision(
        TENANT_ID, APPROVAL_ID,
        {"decision": "approve", "expected_revision": 1, "comment": "from the page"},
        actor_id="u-window", idempotency_key="page-key-1",
    )
    by_name, _ = _tools(conn)
    answer = _answer(by_name["decision.read"], {"approval_id": APPROVAL_ID})
    assert answer["items"][0]["actor_id"] == "u-window"
    assert answer["items"][0]["comment"] == "from the page"
    assert answer["contract_version"] == DECISIONS_CONTRACT_VERSION
    assert answer["provenance"] == {
        "service": "enterprise-workbench-store",
        "actor_id": "u-owner",
        "idempotency_key": "idem-1",
    }


# -- the assistant's own doors -----------------------------------------------------------------


def test_the_connector_qoder_launches_discovers_the_decision_family(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A decision capability the connector cannot list is one the engineer never sees, and this mount
    is the second half of the unit: the first census re-run still printed 58 because the connector
    composes its own bag.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    contracts = {
        contract.capability_id: contract for contract in captured["gateway"].registry.snapshot()
    }
    assert {"decision.read", "decision.record"} <= set(contracts), sorted(contracts)
    # The total is a snapshot of the whole catalog rather than of this family, so it moves when a
    # later family mounts over the same entry point: the decision pair took it from 58 to 60 and the
    # three expense writes took it to 63, because ``mcp_server_cli`` composes that family over the
    # same CostAPI the /cost routes serve. The seven ``issue.*`` ids took it to 70 on the same call,
    # because the connector composes its own ``P6IssueAPI`` over its own ``conn`` and
    # ``transaction_manager`` and hands that bag to the builder as ``issues=``. The family's own claim
    # stays the presence assertion above, which no later family can satisfy by accident.
    assert len(contracts) == 70, len(contracts)
    assert contracts["decision.read"].side_effect == "none"
    assert contracts["decision.record"].side_effect == "write"


def test_the_preview_composition_carries_the_pair_to_the_orchestrator(tmp_path) -> None:
    """Read the trail the window wrote, over the composition the preview app actually serves."""

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    try:
        runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
        try:
            names = {tool.tool_name for tool in runtime.ai_action_tools}
            assert {"decision.read", "decision.record"} <= names, sorted(names)
            admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
            revision = str(
                runtime.store.get_for_tenant(PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID).revision
            )
            action_store = SQLiteAIActionRuntimeStore(runtime.connection)
            action_runtime = AIActionRuntime(
                store=action_store,
                permission_adapter=UserConfiguredAIActionPermissionAdapter(
                    lambda: tuple(
                        AIActionPermissionGrant(
                            subject_id="admin-1",
                            tenant_id=PREVIEW_TENANT_ID,
                            project_id=PREVIEW_PROJECT_ID,
                            project_revision_id=revision,
                            resource_domain="decision",
                            operation=operation,
                            tool_name=name,
                        )
                        for name, operation in (
                            ("decision.read", "read"),
                            ("decision.record", "write"),
                        )
                    )
                ),
                audit_sink=action_store,
                tools=list(runtime.ai_action_tools),
                transaction_manager=SQLiteTransactionManager(runtime.connection),
            )
            from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

            orchestrator = AIAssistantTurnOrchestrator(action_runtime=action_runtime)
            context = AIActionRuntimeContext(
                tenant_id=PREVIEW_TENANT_ID,
                project_id=PREVIEW_PROJECT_ID,
                subject_id="admin-1",
                project_revision_id=revision,
                roles=frozenset({"project_admin"}),
                session_id=admin.session_id,
            )
            # The preview seeds identity only (enterprise_workbench_http.py:235-240), so the
            # approval is created the way an operator's would be: through the served store.
            enterprise = EnterpriseWorkbenchStore(runtime.connection)
            enterprise.ensure_record(
                PREVIEW_TENANT_ID, "approvals", "apv-preview-1",
                {"title": "Week 50 timesheet", "project_id": PREVIEW_PROJECT_ID, "status": "pending"},
                actor_id="admin-1",
            )
            enterprise.record_decision(
                PREVIEW_TENANT_ID, "apv-preview-1",
                {"decision": "approve", "expected_revision": 1, "comment": "window"},
                actor_id="admin-1", idempotency_key="preview-page-key",
            )
            turn = orchestrator.turn(
                context,
                user_message='/decision.read {"approval_id": "apv-preview-1"}',
                language="en",
            )
            assert turn.kind == "answer", turn
            assert turn.proposal is not None, turn
            result = dict(turn.proposal.result or {})
            assert result["contract_version"] == DECISIONS_CONTRACT_VERSION
            assert [item["comment"] for item in result["items"]] == ["window"], result
            assert result["approval_status"] == "approved"
            assert result["count"] == 1
        finally:
            runtime.close()
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def test_the_family_is_reachable_from_the_lexicon_it_already_ships(tmp_path) -> None:
    """No ``TOOL_HINTS`` row was added, and this leg is the measurement that decided it.

    The four-arm experiment over seven languages -- ``decision.read`` as ``read``, ``decision.record``
    as ``create``, ``update`` and ``analyze``, plus both -- moved no winner in any arm: the family
    reaches the engine through the ``approval`` and ``decision`` concepts the table already carries.
    A row that changes no routing outcome is dead weight in a table whose length is pinned, so the
    decision mount added no row and the reachability below is what has to keep being true instead.
    (The pin reads 53, not the 50 of the original measurement: three expense-write rows were mounted
    2026-12-30; no ``decision.`` row is among them, and the line below keeps that provable.)

    The write verb is the honest gap this leaves: ``approve this timesheet`` resolves to another
    tool's missing parameters in every arm, so routing the archived *Approve* button onto
    ``decision.record`` needs a verb-table entry, not a hint row. Recorded as a gap rather than
    guessed at here.
    """

    from construction_pm.intelligence.language import resolve_request
    from construction_pm.intelligence.language import lexicon

    assert len(lexicon.TOOL_HINTS) == 53, sorted(lexicon.TOOL_HINTS)
    assert not [name for name in lexicon.TOOL_HINTS if name.startswith("decision.")], (
        sorted(name for name in lexicon.TOOL_HINTS if name.startswith("decision."))
    )
    assert "approval" in {c.concept_id for c in lexicon_concepts()}
    assert "decision" in {c.concept_id for c in lexicon_concepts()}

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    try:
        runtime = open_preview_runtime(str(tmp_path / "lexicon.sqlite3"), reset=True)
        try:
            tools = {tool.tool_name: tool for tool in runtime.ai_action_tools}
            won = resolve_request(
                "show the approval decision trail for apv-1",
                tools=tools,
                language="en",
                today="2026-12-22",
            )
            # A single winner, and the parameter it asks for is the one the store keys on.
            assert won.code == "MISSING_PARAMETERS", won.code
            assert "decision.read" in won.message, won.message
            assert won.missing == ("approval_id",), won.missing
            ambiguous = resolve_request(
                "سوابق تصمیم این درخواست تأیید را نشان بده",
                tools=tools,
                language="fa",
                today="2026-12-22",
            )
            assert ambiguous.command is None, ambiguous.command
            # Re-pinned 2026-12-30 by the write-verb lean: this read-cue sentence used to answer with
            # an option list naming both ids, because ``decision.record``'s own description lent it the
            # verb the sentence carried. With approval-gated tools no longer lending prose verbs, the
            # tie is gone and the sentence gets the single answer it asked for — a clarification of
            # ``decision.read`` for the one slot the store keys on, and no durable write is offered.
            # Same rule as the expense family's mixed-cue pin in
            # ``tests/test_intelligence_language_engine.py``.
            assert "decision.read" in ambiguous.message, ambiguous.message
            assert ambiguous.missing == ("approval_id",), ambiguous.missing
            assert not re.findall(r"/decision\.[a-z_]+", ambiguous.reply), ambiguous.reply
            english = resolve_request(
                "what decisions were recorded on this approval?",
                tools=tools,
                language="en",
                today="2026-12-22",
            )
            assert "decision.read" in english.reply, english.reply
            # The recorded gap, printed rather than described: the archived Approve button lands on
            # another tool's clarification in every arm, and since the 2026-12-30 write-verb lean not
            # even the read-cue ambiguity above offers the write any more — ``decision.record`` is
            # reachable only through ``/decision.record``, never from the verb alone.
            for sentence, language in (
                ("approve this timesheet", "en"),
                ("این کارت ساعت را تأیید کن", "fa"),
                ("diese Stundenzettel genehmigen", "de"),
            ):
                write = resolve_request(
                    sentence, tools=tools, language=language, today="2026-12-22"
                )
                assert "decision.record" not in (write.message or ""), (
                    language,
                    write.message,
                )
        finally:
            runtime.close()
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def lexicon_concepts():
    from construction_pm.intelligence.concepts import ENGINEERING_CONCEPTS

    return ENGINEERING_CONCEPTS


# -- Help basis, derived from the archived corpora ------------------------------------------

PRINTED = re.compile(r"Page \d+ of \d+")


def _printed(pages: list[str], index: int) -> int:
    """The page number the archive's own footer prints for a chunk, derived not tabulated.

    ``engineering-v26/pages.txt`` is one file of 816 chunks whose pagination restarts per archived
    sub-document: chunks 372 and 424 each print ``Page 1 of 31``, so the approvals procedures sit at
    chunks 428 and 430 while their footers read ``Page 5 of 31`` and ``Page 7 of 31``. Anchoring on
    the nearest preceding ``Page 1 of 31`` chunk reproduces the printed number from the archive,
    which means a cite that points at the wrong chunk fails on its footer rather than on a constant
    kept here -- the failure shape ``tools/help_pdf_lookup.py`` exists to prevent.
    """

    origins = [
        position
        for position, chunk in enumerate(pages, 1)
        if position <= index and "Page 1 of 31" in chunk and "G57535-02" in chunk
    ]
    assert origins, "no %r sub-document starts before chunk %d" % ("Page 1 of 31", index)
    printed = index - origins[-1] + 1
    assert 1 <= printed <= 31, (index, printed, origins[-1])
    return printed


def _pages(slug: str) -> list[str]:
    return [
        " ".join(chunk.split())
        for chunk in (HELP / slug / "pages.txt").read_bytes()
        .decode("utf-8", errors="replace")
        .split("\f")
    ]


def _outline(slug: str) -> list[dict]:
    return json.loads((HELP / slug / "outline.json").read_text(encoding="utf-8"))["entries"]


def _normalized(title: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(title).lower()).strip("_")


def test_the_quoted_procedures_are_in_the_archive_under_the_topics_the_audit_names() -> None:
    """Each ``help_wording`` quote sits on the page the outline gives its topic.

    The corpus slug is fixed to ``engineering-v26`` because that is the archived document whose
    footers print ``of 31`` for these procedures, and the document is named in the footer of the
    cited chunk itself -- a cite that moved pages, or borrowed another corpus's page number, fails
    on the footer rather than on a number kept here.
    """

    slug = "engineering-v26"
    pages = _pages(slug)
    titles = {_normalized(item.get("title")): int(item.get("page", 0)) for item in _outline(slug)}
    quoted = 0
    for name, entry in DECISION_RECORD_FIELD_AUDIT.items():
        topic = str(entry["topic"])
        assert topic in titles, "%s names a topic %s does not print: %r" % (name, slug, topic)
        index = titles[topic]
        assert 1 <= index < len(pages), "%s cites chunk %d of a %d-page archive" % (
            name, index, len(pages)
        )
        chunk = pages[index - 1]
        for quoted_topic, wording in entry["help_wording"]:
            assert quoted_topic == topic, (name, quoted_topic)
            assert wording in chunk, "%s quotes %r, absent from chunk %d" % (name, wording, index)
            quoted += 1
        footers = PRINTED.findall(chunk)
        expected = "Page %d of 31" % _printed(pages, index)
        assert footers == [expected], "%s chunk %d footers %r, expected %r" % (
            name, index, footers, expected
        )
        assert "G57535-02" in chunk, "%s cites %s, which prints no document code" % (name, slug)
    assert quoted == 3, quoted


def test_the_third_verb_is_an_extension_over_every_archived_procedure() -> None:
    """Two verbs are buttons the corpora print; the third is the register's own vocabulary.

    ``request_changes`` is accepted by ``record_decision`` (:584) and by the store's transition
    table, and appears in none of the six archived corpora, so it is declared here as the plane's
    extension rather than presented as documented behaviour.
    """

    slugs = sorted(p.name for p in HELP.iterdir() if (p / "pages.txt").exists())
    assert len(slugs) == 6, slugs
    for slug in slugs:
        joined = "\n".join(_pages(slug)).casefold()
        for phrase in ("request changes", "changes requested", "request_changes"):
            assert phrase not in joined, "%s prints %r" % (slug, phrase)
    printed_verbs = set()
    for slug in slugs:
        for chunk in _pages(slug):
            for verb in ("Approve", "Reject"):
                if "click %s" % verb in chunk or "%s to " % verb in chunk:
                    printed_verbs.add(verb.lower())
    assert printed_verbs == {"approve", "reject"}, printed_verbs
    assert set(DECISION_VERBS) == {"approve", "reject", "request_changes"}
    assert sorted(set(DECISION_STATUS_AFTER)) == sorted(DECISION_VERBS)
    assert set(DECISION_UNDOCUMENTED) == {"expected_revision", "reason"}


def test_the_approvals_plane_is_documented_only_for_the_served_product() -> None:
    """The outline calls the section *Approvals (P6 EPPM Only)*, which is the owner's gap, printed.

    That is why the absence of an EPPM corpus gates nothing here: the vocabulary is earned from the
    six archived corpora and the served store, and the EPPM-only label is recorded as the gap the
    unit inherits rather than a reason to stop.
    """

    entries = _outline("engineering-v26")
    approvals = [item for item in entries if _normalized(item.get("title")).startswith("approvals")]
    assert approvals, entries[:1]
    assert "p6 eppm only" in str(approvals[0]["title"]).lower()
    page = int(approvals[0]["page"])
    children = [
        _normalized(item.get("title"))
        for item in entries
        if int(item.get("page", 0)) > page
        and _normalized(item.get("title")).startswith("approving_or_rejecting")
    ]
    assert children[:2] == [
        "approving_or_rejecting_timesheets",
        "approving_or_rejecting_status_updates",
    ], children
