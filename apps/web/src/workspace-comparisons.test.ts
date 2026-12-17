import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  COMPARISONS_API_VERSION,
  COMPARISONS_ENGINE_API_VERSION,
  comparisonsGridLines,
  comparisonSource,
  loadComparisonHistory,
  loadComparisonRun,
  loadComparisonView,
  loadComparisonsCatalogue,
  loadLatestComparison,
  mergeSelectableActivities,
  mountWorkspaceComparisonsPage,
  parseComparisonsValue,
  recordComparison,
} from "./workspace-comparisons.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-R1", revision: 4 };
const BASE = "/api/projects/P-R1/p6/comparisons";
const RUN_ID = "diff-T-1-P-R1-b4db06d9a329db08";
const HASH = "b4db06d9a329db082fe99a54aa75fd885d4813918957466878d63446e748df1b";

type Call = { method: string; path: string; body?: unknown };

function transport(
  handler: (call: Call) => ApiResult<unknown>,
): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send =
    (method: string) =>
    async (path: string, body?: unknown, _context?: ProjectContext) => {
      const call = { method, path, body };
      calls.push(call);
      return handler(call);
    };
  return {
    calls,
    transport: {
      get: send("GET"),
      post: send("POST"),
    } as unknown as ApiTransport,
  };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });

const side = (role: "source" | "reflection", projectId: string, revision: number) => ({
  role,
  tenant_id: "T-1",
  project_id: projectId,
  name: role === "source" ? "RPS Plant" : "RPS Plant (what-if)",
  revision,
  settings_revision: 1,
  status: role === "source" ? "active" : "what_if",
});

/** A grid cell as `GET …/p6/comparisons` serves it: the typed value flattened by the JSON layer. */
const durationCell = {
  field: "duration_value",
  label: "Duration",
  before: "33",
  after: "27",
  value_before_merging: "33",
  value_after_merging: "27",
  classification: "changed",
  shown: true,
  note: "",
};

/** The same cell inside a stored run: the payload keeps Decimal identity as a typed object. */
const storedDurationCell = {
  ...durationCell,
  before: { type: "decimal", value: "33" },
  after: { type: "decimal", value: "27" },
};

const hiddenCell = {
  field: "planned_finish",
  label: "Planned Finish",
  before: "2026-09-24",
  after: "2026-09-26",
  value_before_merging: "2026-09-24",
  value_after_merging: "2026-09-26",
  classification: "changed",
  shown: false,
  note: "Help p.24: scheduling values are recorded but not displayed",
};

const rowA100 = {
  domain: "activities",
  subject_area: "Activities",
  entity_id: "A100",
  title: "Pour foundation",
  status: "updated",
  help_status: "Updated",
  classification: "changed",
  activity_id: "A100",
  wbs_id: "WBS-RPS-PM",
  wbs_code: "1.2",
  merge_selectable: true,
  note: "",
  fields: [durationCell, hiddenCell],
};

const rowAdded = {
  domain: "activities",
  subject_area: "Activities",
  entity_id: "CMPLIVE-1",
  title: "Witness activity",
  status: "added",
  help_status: "Added",
  classification: "added",
  activity_id: "CMPLIVE-1",
  wbs_id: "WBS-RPS-PM",
  wbs_code: "1.2",
  merge_selectable: true,
  note: "",
  fields: [
    { ...durationCell, before: null, after: "5", value_before_merging: "", value_after_merging: "5" },
  ],
};

const projectRow = {
  domain: "project",
  subject_area: "Project",
  entity_id: "P-R1",
  title: "Project information",
  status: "updated",
  help_status: "Updated",
  classification: "renamed",
  activity_id: null,
  wbs_id: null,
  wbs_code: "",
  merge_selectable: false,
  note: "",
  fields: [
    {
      field: "name",
      label: "Name",
      before: "RPS Plant",
      after: "RPS Plant (what-if)",
      value_before_merging: "RPS Plant",
      value_after_merging: "RPS Plant (what-if)",
      classification: "renamed",
      shown: true,
      note: "",
    },
  ],
};

const result = {
  contract_version: COMPARISONS_ENGINE_API_VERSION,
  kind: "scenario_difference",
  sources: { reference: side("source", "P-1", 7), compared: side("reflection", "P-R1", 0) },
  provenance: {
    source_revision_at_creation: 5,
    source_moved_after_reflection: true,
    captured_at: "2026-12-08T10:11:22.472070+00:00",
    group_by_default: "activity",
    identity_matching: "copied ids (activity id, wbs id, relationship id)",
  },
  coverage: {
    compared_domains: ["project", "wbs", "wbs_milestones", "activities", "relationships"],
    not_compared: { resources: "resource assignments are owned by the resource surface" },
    incomparable: [],
  },
  summary: {
    rows: 3,
    by_status: { Updated: 2, Added: 1 },
    by_domain: { activities: 2, project: 1 },
    changed_activities: 2,
    hidden_scheduling_fields: 1,
    incomparable: 0,
  },
  selection: { mode: "activity", default_all_marked: true, marked_activity_ids: ["A100", "CMPLIVE-1"] },
  differences: [rowA100, rowAdded, projectRow],
  groups: [
    { group_by: "activity", band: "A100", band_label: "A100", merge_selectable: true, rows: [rowA100] },
    { group_by: "activity", band: "CMPLIVE-1", band_label: "CMPLIVE-1", merge_selectable: true, rows: [rowAdded] },
    {
      group_by: "activity",
      band: "project",
      band_label: "project",
      merge_selectable: false,
      rows: [projectRow],
    },
  ],
};

/** A Subject Area band has no `band_label` key at all and no Merge column (the engine's asymmetry). */
const subjectAreaResult = {
  ...result,
  groups: [
    { group_by: "subject_area", band: "Activities", merge_selectable: false, rows: [rowA100, rowAdded] },
  ],
};

const viewDocument = {
  contract_version: COMPARISONS_API_VERSION,
  kind: "comparisons_view",
  persisted: false,
  engine_contract_version: COMPARISONS_ENGINE_API_VERSION,
  project_id: "P-R1",
  run: { run_id: RUN_ID, result_hash: HASH },
  result,
};

const storedRunRow = {
  run_id: RUN_ID,
  tenant_id: "T-1",
  scenario_project_id: "P-R1",
  kind: "difference",
  base_project_id: "P-1",
  base_revision: 7,
  target_revision: 0,
  created_by: "preview-admin",
  created_at: "2026-12-08T10:11:22.560207+00:00",
  result_hash: HASH,
};

const storedRunDocument = {
  ...viewDocument,
  kind: "comparisons_run",
  persisted: true,
  run: storedRunRow,
  result: { ...result, differences: [{ ...rowA100, fields: [storedDurationCell, hiddenCell] }] },
};

const historyDocument = {
  contract_version: COMPARISONS_API_VERSION,
  kind: "comparisons_history",
  project_id: "P-R1",
  count: 1,
  total_recorded: 1,
  limit: 50,
  runs: [storedRunRow],
};

const catalogueDocument = {
  contract_version: COMPARISONS_API_VERSION,
  kind: "comparisons_catalogue",
  engine_contract_version: COMPARISONS_ENGINE_API_VERSION,
  group_by_modes: ["activity", "subject_area"],
  group_by_default: "activity",
  statuses: [
    { value: "added", label: "Added" },
    { value: "updated", label: "Updated" },
    { value: "not_in_reflection", label: "Not in Reflection" },
    { value: "duplicate_record", label: "Duplicate Record" },
  ],
  compared_domains: ["project", "wbs", "wbs_milestones", "activities", "relationships"],
  not_compared_domains: { resources: "resource assignments are owned by the resource surface" },
  history_limit_default: 50,
  history_limit_max: 200,
  record_writable: true,
  run_mutable: false,
  apply_available_here: false,
  apply_surface: "POST /api/projects/<source id>/scenario/merge (scenario line)",
};

/** Answers every route the way the served preview does. */
function fixtureTransport(): { transport: ApiTransport; calls: Call[] } {
  return transport((call) => {
    if (call.path === BASE || call.path === `${BASE}?group_by=activity`) {
      return call.method === "POST"
        ? ok({ ...viewDocument, kind: "comparisons_recorded", persisted: true, run: storedRunRow })
        : ok(viewDocument);
    }
    if (call.path === `${BASE}?group_by=subject_area`) {
      return ok({ ...viewDocument, result: subjectAreaResult });
    }
    if (call.path === `${BASE}/catalogue`) return ok(catalogueDocument);
    if (call.path === `${BASE}/latest`) {
      return ok({ ...viewDocument, kind: "comparisons_latest", persisted: true, run: storedRunRow });
    }
    if (call.path.startsWith(`${BASE}/history`)) return ok(historyDocument);
    if (call.path.startsWith(`${BASE}/run/`)) return ok(storedRunDocument);
    return {
      ok: false,
      error: { code: "COMPARISONS_RUN_NOT_FOUND", retryable: false, message_key: "x", available_actions: [] },
    };
  });
}

test("the two served value forms normalize to one cell", () => {
  assert.deepEqual(parseComparisonsValue("33"), { kind: "text", text: "33" });
  assert.deepEqual(parseComparisonsValue({ type: "decimal", value: "33" }), { kind: "decimal", text: "33" });
  assert.deepEqual(parseComparisonsValue({ type: "date", value: "2026-09-24" }), { kind: "date", text: "2026-09-24" });
  assert.deepEqual(parseComparisonsValue(null), { kind: "empty", text: "" });
  assert.deepEqual(parseComparisonsValue(""), { kind: "empty", text: "" });
  assert.deepEqual(parseComparisonsValue(true), { kind: "boolean", text: "Yes" });
});

test("parsers fail closed on a drifted contract", async () => {
  const stub = fixtureTransport();
  const loaded = await loadComparisonView(stub.transport, context);
  assert.ok(loaded.ok);
  assert.equal(loaded.data.persisted, false);
  assert.equal(loaded.data.run.run_id, RUN_ID);
  assert.equal(loaded.data.run.created_at, null, "a view is an identity without a stored row");
  assert.equal(loaded.data.result.summary.rows, 3);
  assert.equal(loaded.data.result.groups.length, 3);

  for (const bad of [
    { ...viewDocument, contract_version: "p6-comparisons.v0" },
    { ...viewDocument, kind: "scenario_difference" },
    { ...viewDocument, persisted: "no" },
    { ...viewDocument, run: { run_id: "", result_hash: HASH } },
    { ...viewDocument, run: { result_hash: HASH } },
    { ...viewDocument, result: { ...result, groups: [{ ...result.groups[0], merge_selectable: null }] } },
    {
      ...viewDocument,
      result: { ...result, groups: [{ group_by: "subject-area", band: "A100", rows: [rowA100] }] },
    },
    { ...viewDocument, result: { ...result, sources: { ...result.sources, reference: null } } },
    { ...viewDocument, result: { ...result, summary: { ...result.summary, rows: "3" } } },
    {
      ...viewDocument,
      result: { ...result, differences: [{ ...rowA100, fields: [{ ...durationCell, label: "" }] }] },
    },
    { ...historyDocument, runs: [{ ...storedRunRow, base_revision: "7" }] },
    { ...catalogueDocument, run_mutable: true },
  ]) {
    const broken = transport(() => ok(bad));
    const outcome = await loadComparisonView(broken.transport, context);
    assert.equal(outcome.ok, false, JSON.stringify(bad).slice(0, 120));
  }

  const brokenHistory = transport(() => ok({ ...historyDocument, runs: [{ ...storedRunRow, run_id: "" }] }));
  assert.equal((await loadComparisonHistory(brokenHistory.transport, context)).ok, false);
  const brokenCatalogue = transport(() => ok({ ...catalogueDocument, statuses: [{ value: "added" }] }));
  assert.equal((await loadComparisonsCatalogue(brokenCatalogue.transport, context)).ok, false);
});

test("the six routes answer the paths the window calls, and only Record writes", async () => {
  const stub = fixtureTransport();
  await loadComparisonsCatalogue(stub.transport, context);
  await loadComparisonView(stub.transport, context, "activity");
  await loadComparisonView(stub.transport, context, "subject_area");
  await recordComparison(stub.transport, context, "activity");
  await loadLatestComparison(stub.transport, context);
  await loadComparisonHistory(stub.transport, context, 200);
  await loadComparisonRun(stub.transport, context, RUN_ID);

  assert.deepEqual(
    stub.calls.map((call) => `${call.method} ${call.path}`),
    [
      `GET ${BASE}/catalogue`,
      `GET ${BASE}?group_by=activity`,
      `GET ${BASE}?group_by=subject_area`,
      `POST ${BASE}?group_by=activity`,
      `GET ${BASE}/latest`,
      `GET ${BASE}/history?limit=200`,
      `GET ${BASE}/run/${RUN_ID}`,
    ],
  );
  assert.deepEqual(stub.calls[3].body, {});
});

test("the recorded run keeps its identity while the stored cell keeps its type", async () => {
  const stub = fixtureTransport();
  const loaded = await loadComparisonRun(stub.transport, context, RUN_ID);
  assert.ok(loaded.ok);
  assert.equal(loaded.data.persisted, true);
  assert.equal(loaded.data.run.base_revision, 7);
  assert.equal(loaded.data.run.target_revision, 0);
  assert.equal(loaded.data.run.created_by, "preview-admin");
  assert.equal(loaded.data.run.kind, "difference");
  const cell = loaded.data.result.differences[0].fields[0];
  assert.equal(cell.before.kind, "decimal");
  assert.equal(cell.before.text, "33");
  assert.equal(cell.value_before_merging, "33");
  assert.equal(comparisonSource(loaded.data.result).project_id, "P-1");
});

test("grouping decides the Merge column, exactly as the engine bands it", async () => {
  const stub = fixtureTransport();
  const view = await loadComparisonView(stub.transport, context, "activity");
  assert.ok(view.ok);
  const lines = comparisonsGridLines(view.data.result);
  assert.deepEqual(
    lines.map((line) => `${line.band_label}|${line.cell.field}|${line.merge_selectable}`),
    ["A100|duration_value|true", "CMPLIVE-1|duration_value|true", "project|name|false"],
  );
  assert.deepEqual(
    comparisonsGridLines(view.data.result, { includeHiddenFields: true })
      .filter((line) => line.band === "A100")
      .map((line) => line.cell.field),
    ["duration_value", "planned_finish"],
  );
  assert.deepEqual(mergeSelectableActivities(view.data.result), ["A100", "CMPLIVE-1"]);

  const subject = await loadComparisonView(stub.transport, context, "subject_area");
  assert.ok(subject.ok);
  const banded = comparisonsGridLines(subject.data.result);
  assert.equal(banded.length, 2);
  assert.equal(banded[0].band_label, "Activities");
  assert.equal(banded[0].group_by, "subject_area");
  assert.equal(banded[0].merge_selectable, false, "a Subject Area band carries no Merge column");
});

function mountHost(): {
  host: HTMLElement;
  click: (target: Record<string, unknown>) => void;
  change: (value: string) => void;
} {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) =>
      listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, target: Record<string, unknown>): void => {
    const withClosest = {
      ...target,
      closest: (selector: string) => {
        const dataset = (target.dataset ?? {}) as Record<string, string>;
        if (selector === "[data-comparisons-tab]" && dataset.comparisonsTab) return withClosest;
        if (selector === "[data-comparisons-action]" && dataset.comparisonsAction) return withClosest;
        return null;
      },
    };
    listeners.get(type)?.({ target: withClosest } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (target) => fire("click", target),
    change: (value) =>
      fire("change", { matches: (selector: string) => selector === "[data-comparisons-group-by]", value }),
  };
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

/** The rendered opening tag of one toolbar button, so disabled state is read, not guessed. */
function buttonTag(html: string, action: string): string {
  const match = new RegExp(`<button type="button" data-comparisons-action="${action}"[^>]*>`).exec(html);
  assert.ok(match, `no ${action} button rendered`);
  return match[0];
}

test("a viewer reads the grid over HTTP without banking anything", async () => {
  const stub = fixtureTransport();
  const { host, click } = mountHost();
  mountWorkspaceComparisonsPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canRecord: false,
  });
  await settle();

  assert.match(host.innerHTML, /data-comparisons-tab="grid"/);
  assert.match(host.innerHTML, /data-comparisons-row[^>]*data-status="updated"/);
  assert.match(host.innerHTML, /Value before merging/);
  assert.match(host.innerHTML, /<td>33<\/td><td>27<\/td>/);
  assert.match(host.innerHTML, /data-comparisons-band="A100"/);
  assert.match(host.innerHTML, /data-comparisons-sides[\s\S]*?RPS Plant \(what-if\)/);
  assert.match(host.innerHTML, /The source moved after this reflection/);
  assert.match(buttonTag(host.innerHTML, "record"), /disabled/);
  assert.match(buttonTag(host.innerHTML, "preview-changes"), /disabled/);
  assert.equal(
    stub.calls.filter((call) => call.method === "POST").length,
    0,
    "reading the window must not bank a run",
  );
  assert.equal(stub.calls.filter((call) => call.method === "GET").length, 3);

  click({ dataset: { comparisonsTab: "runs" } });
  assert.match(host.innerHTML, /data-comparisons-run-row[^>]*data-run-id="/);
  assert.match(host.innerHTML, /immutable/);

  click({ dataset: { comparisonsTab: "coverage" } });
  assert.match(host.innerHTML, /data-comparisons-not-compared/);
  assert.match(host.innerHTML, /owned by the resource surface/);
  assert.match(host.innerHTML, /Applying changes is not this window/);
});

test("recording banks an immutable run and hands its id to the merge dialog", async () => {
  const stub = fixtureTransport();
  const previews: Array<{ source: string; run: string }> = [];
  const { host, click, change } = mountHost();
  mountWorkspaceComparisonsPage(host, {
    transport: stub.transport,
    context,
    locale: "fa",
    canRecord: true,
    onPreviewChanges: (source, run) => previews.push({ source, run }),
  });
  await settle();

  assert.match(host.innerHTML, /مقایسه‌ها/);
  assert.match(host.innerHTML, /مقدار پیش از ادغام/);
  assert.equal(buttonTag(host.innerHTML, "record").includes("disabled"), false);

  click({ dataset: { comparisonsAction: "record" } });
  await settle();
  assert.equal(
    stub.calls.filter((call) => `${call.method} ${call.path}` === `POST ${BASE}?group_by=activity`).length,
    1,
  );
  assert.match(host.innerHTML, /data-comparisons-notice[^>]*data-state="ok"/);
  assert.match(host.innerHTML, /data-persisted="true"/);
  assert.equal(buttonTag(host.innerHTML, "preview-changes").includes("disabled"), false);

  click({ dataset: { comparisonsAction: "preview-changes" } });
  assert.deepEqual(previews, [{ source: "P-1", run: RUN_ID }]);

  click({ dataset: { comparisonsTab: "runs" } });
  click({ dataset: { comparisonsAction: "open-run", runId: RUN_ID } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/run/${RUN_ID}`), true);
  assert.match(host.innerHTML, /در حال نمایش اجرای ثبت‌شده/);

  change("subject_area");
  await settle();
  assert.equal(
    stub.calls.filter((call) => call.path === `${BASE}?group_by=subject_area`).length,
    1,
    "the switch re-reads the grouping instead of re-shading the old grid",
  );
});

test("an unreadable answer is reported as a failure, never as an empty comparison", async () => {
  const stub = transport(() => ok({ contract_version: COMPARISONS_API_VERSION, kind: "comparisons_view" }));
  const { host } = mountHost();
  mountWorkspaceComparisonsPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canRecord: true,
  });
  await settle();
  assert.match(host.innerHTML, /role="alert"/);
  assert.match(host.innerHTML, /INVALID_COMPARISONS_VIEW/);
});
