import assert from "node:assert/strict";
import test from "node:test";

import type { AIActionProposal } from "./ai-action-client.js";
import { localeLabels, proposalLabel, recordStateText } from "./ai-action-panel.js";

function record(overrides: Partial<AIActionProposal>): AIActionProposal {
  return {
    proposal_id: "prop-1",
    tool_name: "risk.register_read",
    action: "read",
    status: "executed",
    requires_human_approval: false,
    requested_by: "preview-planner",
    evidence_refs: [],
    project_revision_id: "7",
    resource_domain: "risks",
    payload: {},
    result: {},
    created_at: "2026-12-17T00:00:00Z",
    updated_at: "2026-12-17T00:00:00Z",
    decided_by: null,
    is_stale: false,
    ...overrides,
  };
}

const en = localeLabels("en");

test("an executed read is described as a measurement, never as a created activity", () => {
  const state = recordStateText(record({ tool_name: "risk.register_read", action: "read" }), en);
  assert.equal(state, en.readExecuted);
  assert.match(state, /read-only measurement/);
  assert.doesNotMatch(state, /Activity created successfully/);
});

test("a mutation that really executed keeps its own wording", () => {
  const state = recordStateText(
    record({ tool_name: "activity.create", action: "create", payload: { activity_id: "A-1" } }),
    en,
  );
  assert.equal(state, en.executed);
  assert.match(state, /Activity created successfully/);
});

test("a record that still awaits a decision is not described as finished", () => {
  const state = recordStateText(
    record({ tool_name: "activity.create", action: "create", status: "proposed", requires_human_approval: true }),
    en,
  );
  assert.equal(state, en.proposalReady);
});

test("the card heading names what the user asked for", () => {
  assert.equal(proposalLabel(record({ action: "read", tool_name: "wbs.tree" }), en), "wbs.tree");
  assert.equal(
    proposalLabel(record({
      action: "create", tool_name: "activity.create",
      payload: { name: "Pour foundation", activity_id: "A-9" },
    }), en),
    "Pour foundation (A-9)",
  );
  // A record with neither a name nor a read tool is still identifiable by its id.
  assert.equal(
    proposalLabel(record({ action: "create", tool_name: "activity.create", payload: {} }), en),
    "prop-1",
  );
});

test("a read that returned no result is not reported as a measurement", () => {
  const state = recordStateText(record({ tool_name: "risk.register_read", action: "read", result: null }), en);
  assert.equal(state, en.readUnconfirmed);
  assert.match(state, /without returning a citable result/);
  assert.doesNotMatch(state, /read-only measurement/);
  // The same empty read must not be dressed up as a created activity either.
  assert.doesNotMatch(state, /Activity created successfully/);
  assert.notEqual(recordStateText(record({ action: "read", result: null }), localeLabels("fa")), state);
});

test("the Persian panel carries its own executed-read wording", () => {
  const fa = localeLabels("fa");
  const state = recordStateText(record({ action: "read" }), fa);
  assert.notEqual(state, en.readExecuted);
  assert.ok(/[^\x00-\x7F]/.test(state), state);
});
