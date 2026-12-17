// CB-39 layer 1 unit tests. Same shape as workspace-thresholds.test.ts: a scripted ApiTransport, no DOM, no server.
// The point of the transport log is that it proves the *fan-out* rather than the aggregate number - one POST per
// active threshold, in register order, and zero POSTs when the window is refused.
import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { THRESHOLD_API_VERSION, type ThresholdRecord } from "./workspace-thresholds.js";
import {
  defaultMonitorThresholdsDraft,
  monitorAllThresholds,
  monitorThresholdsReadResult,
  monitorWindowIssues,
  readMonitorThresholdsForm,
  splitMonitorTargets,
  MONITOR_WINDOW_CHOICES,
  MONITOR_THRESHOLD_FORM_FIELDS,
  type MonitorThresholdsDialogState,
  type MonitorThresholdsDraft,
} from "./workspace-monitor-thresholds.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

function record(id: string, status: string, name = `Threshold ${id}`): ThresholdRecord {
  return {
    thresholdId: id,
    name,
    monitoringSubject: "cost",
    parameter: "expense_actual_total",
    currency: "USD",
    lowerThreshold: null,
    upperThreshold: "100",
    warningLevel: "10",
    issueLevel: "50",
    responsibleManager: "preview-planner",
    status,
    revision: 2,
  };
}

function runBody(id: string, level: string, sequence = 2) {
  return {
    contract_version: THRESHOLD_API_VERSION,
    threshold_id: id,
    run_sequence: sequence,
    observed_value: "900",
    level,
    currency: "USD",
    actor_id: "u-1",
    occurred_at: "2026-12-16T10:00:00+00:00",
    generated_issue_id: level === "issue" ? `THR-${id}-R${sequence}` : null,
  };
}

function thresholdBody(id: string) {
  return {
    contract_version: THRESHOLD_API_VERSION,
    threshold_id: id,
    name: `Threshold ${id}`,
    monitoring_subject: "cost",
    parameter: "expense_actual_total",
    currency: "USD",
    lower_threshold: null,
    upper_threshold: "100",
    warning_level: "10",
    issue_level: "50",
    responsible_manager: "preview-planner",
    status: "active",
    revision: 2,
  };
}

/** Every monitor path the batch posts to, in order, plus the request bodies so an accidental payload is visible. */
function scriptedTransport(byId: Record<string, ApiResult<unknown>>): { transport: ApiTransport; posts: { path: string; request: unknown }[] } {
  const posts: { path: string; request: unknown }[] = [];
  const transport: ApiTransport = {
    async get() { return { ok: false, error: { code: "UNUSED_GET", retryable: false, message_key: "error.request.invalid", available_actions: [] } } as ApiResult<never>; },
    async post(path, request) {
      posts.push({ path, request });
      const id = /thresholds\/([^/]+)\/monitor$/.exec(path)?.[1] ?? "";
      const answer = byId[id];
      if (!answer) throw new Error("unprogrammed monitor path: " + path);
      return answer as ApiResult<never>;
    },
    async patch() { return { ok: true, data: undefined } as ApiResult<never>; },
    async delete() { return { ok: true, data: undefined } as ApiResult<never>; },
  };
  return { transport, posts };
}

const okMonitor = (id: string, level = "normal") => ({
  ok: true as const,
  data: { contract_version: THRESHOLD_API_VERSION, threshold: thresholdBody(id), run: runBody(id, level) },
});

const errMonitor = (id: string, code: string) => ({
  ok: false as const,
  error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
});

const form = (fields: Record<string, string>): { get(name: string): string | null } => ({
  get: (name: string) => (name in fields ? fields[name]! : null),
});

test("Help's first choice is the default: original windows, no dates typed", () => {
  assert.deepEqual(defaultMonitorThresholdsDraft(), { windowChoice: "original", fromDate: "", toDate: "" });
  assert.deepEqual(MONITOR_WINDOW_CHOICES, ["original", "new"]);
});

test("the reader keeps the user's choice and clears dates the disabled pair cannot own", () => {
  const typed = form({
    [MONITOR_THRESHOLD_FORM_FIELDS.windowChoice]: "new",
    [MONITOR_THRESHOLD_FORM_FIELDS.fromDate]: "  2026-01-04 ",
    [MONITOR_THRESHOLD_FORM_FIELDS.toDate]: "2026-02-04",
  });
  assert.deepEqual(readMonitorThresholdsForm(typed), { windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" });

  // The CB-37 class: the shell folds the form into the draft on repaint, and an input keeps its DOM value when the
  // radio moves back to the original-windows choice. Switching must clear the pair, because a readout that names a
  // range the user deselected is a false claim about what was monitored. (A mutant that drops this clearing must go
  // red here - the first draft of this test only carried the stale pair in `previous`, so it could not see the
  // defect, and the mutation control caught that.)
  const switched = form({
    [MONITOR_THRESHOLD_FORM_FIELDS.windowChoice]: "original",
    [MONITOR_THRESHOLD_FORM_FIELDS.fromDate]: "2026-01-04",
    [MONITOR_THRESHOLD_FORM_FIELDS.toDate]: "2026-02-04",
  });
  const previous: MonitorThresholdsDraft = { windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" };
  assert.deepEqual(readMonitorThresholdsForm(switched, previous), { windowChoice: "original", fromDate: "", toDate: "" });

  // An unrecognised radio value keeps the previous choice instead of flipping the user's selection.
  assert.equal(readMonitorThresholdsForm(form({ [MONITOR_THRESHOLD_FORM_FIELDS.windowChoice]: "yesterday" }), { windowChoice: "new", fromDate: "", toDate: "" }).windowChoice, "new");
  assert.equal(readMonitorThresholdsForm(form({}), defaultMonitorThresholdsDraft()).windowChoice, "original");
});

test("the original-windows choice is valid with both fields empty; the new-window choice is not", () => {
  assert.deepEqual(monitorWindowIssues({ windowChoice: "original", fromDate: "", toDate: "" }), []);
  assert.deepEqual(monitorWindowIssues({ windowChoice: "new", fromDate: "", toDate: "" }), ["MT_FROM_REQUIRED", "MT_TO_REQUIRED"]);
  assert.deepEqual(monitorWindowIssues({ windowChoice: "new", fromDate: "2026-1-4", toDate: "2026-02-04" }), ["MT_FROM_SHAPE"]);
  assert.deepEqual(monitorWindowIssues({ windowChoice: "new", fromDate: "2026-01-04", toDate: "04-02-2026" }), ["MT_TO_SHAPE"]);
  assert.deepEqual(monitorWindowIssues({ windowChoice: "new", fromDate: "2026-02-04", toDate: "2026-01-04" }), ["MT_WINDOW_ORDER"]);
  // Equal bounds are a single-day window, which Help's wording permits; only a reversed range is refused.
  assert.deepEqual(monitorWindowIssues({ windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-01-04" }), []);
  // A date carried while the original choice is active is ignored rather than invented into a window.
  assert.deepEqual(monitorWindowIssues({ windowChoice: "original", fromDate: "2026-01-04", toDate: "2026-01-02" }), []);
});

test("inactive thresholds are counted as refused, not monitored", () => {
  const split = splitMonitorTargets([record("TH-1", "active"), record("TH-2", "inactive"), record("TH-3", "active")]);
  assert.deepEqual(split.active.map((r) => r.thresholdId), ["TH-1", "TH-3"]);
  assert.deepEqual(split.inactive.map((r) => r.thresholdId), ["TH-2"]);
});

test("Monitor runs every active threshold once, in register order, and reports the window it was given", async () => {
  const { transport, posts } = scriptedTransport({
    "TH-1": okMonitor("TH-1", "normal"),
    "TH-3": okMonitor("TH-3", "issue"),
  });
  const progress: string[] = [];
  const result = await monitorAllThresholds(
    transport,
    CONTEXT,
    [record("TH-1", "active"), record("TH-2", "inactive"), record("TH-3", "active")],
    { windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" },
    (done, total) => progress.push(`${done}/${total}`),
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(posts.map((p) => p.path), [
    "/api/projects/project-1/thresholds/TH-1/monitor",
    "/api/projects/project-1/thresholds/TH-3/monitor",
  ]);
  assert.equal(posts.length, 2, "one write per active threshold and none for the inactive one");
  assert.deepEqual(posts[0]!.request, {}, "the shipped contract takes no body; a client-invented window would appear here");
  assert.equal(result.data.monitored, 2);
  assert.equal(result.data.failed, 0);
  assert.equal(result.data.refusedInactive, 1);
  assert.deepEqual(result.data.window, { from: "2026-01-04", to: "2026-02-04" });
  assert.deepEqual(result.data.levels, { normal: 1, warning: 0, issue: 1, unknown: 0 });
  assert.deepEqual(progress, ["1/2", "2/2"]);
  // The PARTIAL ceiling, stated as data: the window is the user's choice echoed back, not a server argument.
  assert.equal(result.data.windowCarriedToServer, false);
  assert.equal(result.data.outcomes[1]!.run?.generatedIssueId, "THR-TH-3-R2");
});

test("a refused threshold does not abort the batch and is named in the outcome list", async () => {
  const { transport, posts } = scriptedTransport({
    "TH-1": okMonitor("TH-1", "warning"),
    "TH-2": errMonitor("TH-2", "THRESHOLD_INACTIVE"),
    "TH-3": okMonitor("TH-3", "normal"),
  });
  const result = await monitorAllThresholds(
    transport,
    CONTEXT,
    [record("TH-1", "active"), record("TH-2", "active"), record("TH-3", "active")],
    { windowChoice: "original", fromDate: "", toDate: "" },
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(posts.length, 3, "the batch continued past the failure");
  assert.deepEqual(result.data.outcomes.map((o) => [o.thresholdId, o.ok, o.code]), [
    ["TH-1", true, null],
    ["TH-2", false, "THRESHOLD_INACTIVE"],
    ["TH-3", true, null],
  ]);
  assert.equal(result.data.monitored, 2);
  assert.equal(result.data.failed, 1);
  assert.equal(result.data.window, null, "the original-windows choice must not echo a range");
  assert.deepEqual(result.data.levels, { normal: 1, warning: 1, issue: 0, unknown: 1 });
});

test("an invalid window is refused before any write reaches the server", async () => {
  const { transport, posts } = scriptedTransport({ "TH-1": okMonitor("TH-1") });
  const result = await monitorAllThresholds(
    transport,
    CONTEXT,
    [record("TH-1", "active")],
    { windowChoice: "new", fromDate: "2026-05-01", toDate: "2026-04-01" },
  );
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "MT_WINDOW_ORDER");
  assert.deepEqual(posts, [], "the refusal must not have posted");
});

test("negative control: a planted empty active set monitors nothing rather than claiming a pass", async () => {
  const { transport, posts } = scriptedTransport({});
  const result = await monitorAllThresholds(
    transport,
    CONTEXT,
    [record("TH-9", "inactive")],
    { windowChoice: "original", fromDate: "", toDate: "" },
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(posts, []);
  assert.equal(result.data.monitored, 0);
  assert.equal(result.data.refusedInactive, 1);
  // Without this line a vacuous "0 monitored, 0 failed" would read like success.
  assert.equal(result.data.outcomes.length, 0);
});

test("a landed read replaces the listing; a failed read refuses to restate it", () => {
  const open: MonitorThresholdsDialogState = {
    records: [record("TH-1", "active")],
    draft: { windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" },
    busy: true,
    error: "MT_FROM_REQUIRED",
    result: null,
    progress: { done: 1, total: 2 },
  };
  const landed = monitorThresholdsReadResult(open, { ok: true, records: [record("TH-1", "active"), record("TH-2", "inactive")] });
  assert.equal(landed.busy, false);
  assert.equal(landed.error, null);
  assert.equal(landed.progress, null, "the in-flight counter ends with the batch it counted");
  assert.deepEqual(landed.records?.map((r) => r.thresholdId), ["TH-1", "TH-2"]);
  // The operator's choice is leveling-prefrence state (Help's wording for the sibling dialog), so the
  // read keeps it; the listing is what the read owns.
  assert.deepEqual(landed.draft, { windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" });

  // The caller hands over the listing it still holds; only the rule may decide it disappears. A
  // mutant that trusts the caller passes this line and fails nothing else, which is why it is here.
  const failed = monitorThresholdsReadResult(open, { ok: false, error: "THRESHOLD_API_UNAVAILABLE" });
  assert.equal(failed.records, null, "a read that did not land must not leave the old listing countable");
  assert.equal(failed.error, "THRESHOLD_API_UNAVAILABLE");
  // Monitor is rendered disabled while records is null, so a stale count can never be acted on.
});

test("a completed batch's outcome survives a later failed register read", () => {
  const afterRun: MonitorThresholdsDialogState = {
    records: [record("TH-1", "active")],
    draft: defaultMonitorThresholdsDraft(),
    busy: false,
    error: null,
    result: {
      outcomes: [{ thresholdId: "TH-1", name: "Threshold TH-1", ok: true, code: null, run: null }],
      monitored: 1,
      failed: 0,
      refusedInactive: 0,
      window: null,
      windowCarriedToServer: false,
      levels: { normal: 0, warning: 0, issue: 0, unknown: 1 },
    },
    progress: null,
  };
  const later = monitorThresholdsReadResult(afterRun, { ok: false, error: "THRESHOLD_API_UNAVAILABLE" });
  assert.equal(later.result, afterRun.result, "runs that happened are not undone by a read that failed afterwards");
  assert.equal(later.records, null);
  const untouched = monitorThresholdsReadResult(afterRun, { ok: true, records: [] });
  assert.equal(untouched.result, afterRun.result, "a read that names no result keeps the stored one");
});
