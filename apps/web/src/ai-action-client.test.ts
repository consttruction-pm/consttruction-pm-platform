import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { AIActionClient, AI_ACTION_CONTRACT_VERSION } from "./ai-action-client.js";

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I, context: ProjectContext, idempotencyKey?: string): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}
const context = { tenant_id: "tenant-1", project_id: "project-1", revision: 7 };
const validProposal = {
  proposal_id: "prop-1", tool_name: "activity.create", action: "create",
  status: "proposed", requires_human_approval: true, requested_by: "user-1",
  evidence_refs: [], project_revision_id: "7", resource_domain: "activities",
  payload: { activity_id: "A-17", name: "Excavation", duration_value: "2", duration_unit: "working-day" },
  result: null, created_at: "2026-10-25T00:00:00Z", updated_at: "2026-10-25T00:00:00Z",
  decided_by: null, is_stale: false,
};

test("lists proposals for current project", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { contract_version: AI_ACTION_CONTRACT_VERSION, proposals: [validProposal] } });
  const result = await new AIActionClient(transport).listProposals(context);
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/ai/actions/proposals");
  if (result.ok) assert.equal(result.data.proposals[0]?.proposal_id, "prop-1");
});

test("creates activity proposal with expected revision and registered tool", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: AI_ACTION_CONTRACT_VERSION, status: "proposed",
    proposal: { ...validProposal, status: undefined },
  }});
  const result = await new AIActionClient(transport).proposeActivity(context, {
    activity_id: "A-17", name: "Excavation", duration_value: "2", duration_unit: "working-day",
    wbs_id: "WBS-ROOT",
  });
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/ai/actions/proposals");
  assert.deepEqual(transport.calls[0]?.request, {
    expected_revision: 7, tool_name: "activity.create",
    payload: {
      activity_id: "A-17", name: "Excavation", duration_value: "2",
      duration_unit: "working-day", wbs_id: "WBS-ROOT",
    },
    evidence_refs: [],
  });
});

test("approval and execution use separate explicit requests", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { contract_version: AI_ACTION_CONTRACT_VERSION, proposal_id: "prop-1", status: "approved", decided_by: "user-1" } },
    { ok: true, data: { contract_version: AI_ACTION_CONTRACT_VERSION, proposal_id: "prop-1", status: "executed", result: { activity_id: "A-17" } } },
  );
  const client = new AIActionClient(transport);
  const approved = await client.decide(context, "prop-1", true);
  const executed = await client.execute(context, "prop-1");
  assert.equal(approved.ok && approved.data.status, "approved");
  assert.equal(executed.ok && executed.data.status, "executed");
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/ai/actions/proposals/prop-1/decision");
  assert.equal(transport.calls[1]?.path, "/api/projects/project-1/ai/actions/proposals/prop-1/execute");
});

test("invalid action contract is rejected", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { contract_version: "wrong", proposals: [] } });
  const result = await new AIActionClient(transport).listProposals(context);
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "INVALID_AI_ACTION_RESPONSE");
});


test("sends an assistant turn with bounded conversation history and current revision", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "clarification",
    message: "Please provide the missing duration.",
    proposal: null,
  }});
  const result = await new AIActionClient(transport).sendAssistantTurn(
    context,
    "Create an activity",
    "fa",
    [{ role: "user", content: "I need to add work" }, { role: "assistant", content: "What activity?" }],
  );
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/ai/assistant/turn");
  assert.deepEqual(transport.calls[0]?.request, {
    expected_revision: 7,
    message: "Create an activity",
    language: "fa",
    history: [
      { role: "user", content: "I need to add work" },
      { role: "assistant", content: "What activity?" },
    ],
  });
  if (result.ok) {
    assert.equal(result.data.kind, "clarification");
    assert.equal(result.data.proposal, null);
  }
});

test("parses a server-created approval-gated proposal returned by the assistant", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "action_proposal",
    message: "Review the proposed activity.",
    proposal: validProposal,
  }});
  const result = await new AIActionClient(transport).sendAssistantTurn(
    context, "Create excavation", "en",
  );
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.kind, "action_proposal");
    assert.equal(result.data.proposal?.requires_human_approval, true);
    assert.equal(result.data.proposal?.proposal_id, "prop-1");
  }
});

test("parses an executed read record returned as an assistant answer", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "answer",
    message: "evm.summary: earned value measured for BL-1.",
    proposal: {
      ...validProposal,
      tool_name: "evm.summary", action: "read", status: "executed",
      requires_human_approval: false, resource_domain: "earned_value",
      payload: { baseline_id: "BL-1", data_date: "2026-11-06", currency: "USD" },
      result: { earned_value: { cost_performance_index: "20" } },
      decided_by: null,
    },
  }});
  const result = await new AIActionClient(transport).sendAssistantTurn(
    context, "/evm.summary {}", "en",
  );
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.kind, "answer");
    assert.equal(result.data.proposal?.status, "executed");
    assert.deepEqual(result.data.proposal?.result, {
      earned_value: { cost_performance_index: "20" },
    });
  }
});

test("rejects mismatched assistant turn kind and proposal state", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "message",
    message: "The proposal exists.",
    proposal: validProposal,
  }});
  const result = await new AIActionClient(transport).sendAssistantTurn(context, "hello", "en");
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "INVALID_AI_ACTION_RESPONSE");
});


test("rejects assistant turn responses missing required proposal field or valid message", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "message",
    message: "Hello",
  }});
  const missingProposal = await new AIActionClient(transport).sendAssistantTurn(context, "hello", "en");
  assert.equal(missingProposal.ok, false);

  transport.responses.push({ ok: true, data: {
    contract_version: "ai-assistant-turn.v1",
    kind: "message",
    message: "   ",
    proposal: null,
  }});
  const emptyMessage = await new AIActionClient(transport).sendAssistantTurn(context, "hello", "en");
  assert.equal(emptyMessage.ok, false);
});
