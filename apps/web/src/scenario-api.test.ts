import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  SCENARIO_MERGE_CONTRACT_VERSION,
  SCENARIO_SERVICE_CONTRACT_VERSION,
  ScenarioClient,
} from "./scenario-api.js";

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}

const context: ProjectContext = { tenant_id: "tenant-1", project_id: "project-1", revision: 7 };

const record = {
  tenant_id: "tenant-1",
  project_id: "preview-rps-01-R1",
  source_tenant_id: "tenant-1",
  source_project_id: "preview-rps-01",
  source_revision: 7,
  created_by: "scenario-owner",
  created_at: "2026-12-08T00:00:00+00:00",
  status: "open",
};

const project = {
  tenant_id: "tenant-1",
  project_id: "preview-rps-01",
  name: "Seeded Schedule",
  revision: 7,
  settings_revision: 1,
  status: "open",
};

const created = {
  contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
  kind: "scenario_reflection",
  scenario: record,
  source: project,
  reflection: {
    ...project,
    project_id: "preview-rps-01-R1",
    name: "What-if North",
  },
  copy: {
    wbs_elements: 3,
    milestones: 1,
    activities: 12,
    relationships: 9,
    source_root_mapped: true,
    baselines: 0,
    baseline_activities: 0,
  },
};

const mergeResponse = {
  contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
  kind: "scenario_merge",
  merge_id: "M-1",
  outcome: "preview",
  dry_run: true,
  applied: false,
  run_id: "run-1",
  applied_run_id: "",
  scenario: record,
  source: { project_id: "preview-rps-01", revision: 7, status: "open" },
  reflection: { project_id: "preview-rps-01-R1", revision: 8, status: "open" },
  grid: [
    {
      domain: "activities",
      subject_area: "Activity",
      band: "Excavation",
      activity_id: "A-1",
      entity_id: "A-1",
      status: "Updated",
      classification: "schedule",
      field: "duration_value",
      label: "Duration",
      value_before_merging: "21",
      value_after_merging: "8",
      merge_selectable: true,
      marked: true,
      will_apply: true,
      operation: "activity.update",
      not_applied_reason: "",
    },
  ],
  counts: { operations: 1 },
  scheduling_fields_applied: [],
  baseline: {
    requested: true,
    created: false,
    would_create: true,
    baseline_id: "B1",
    name: "Seeded Schedule - B1",
    reason: "preview only",
    currency: "USD",
  },
  after_merging: { requested: "keep", applied: "keep" },
  warnings: [],
  warning_keys: [],
  next_actions: ["Open and schedule the source project after merging changes."],
  next_action_keys: ["open_and_schedule_source"],
};

function ok(data: unknown): ApiResult<unknown> {
  return { ok: true, data };
}

function refused(code: string): ApiResult<unknown> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.${code.toLowerCase()}`,
      available_actions: [],
      details: {},
    },
  };
}

test("the create reflection call posts to the source's reflections route", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok(created));
  const client = new ScenarioClient(transport);

  const result = await client.createReflection(context, "preview-rps-01", {
    name: "What-if North",
    options: { copy_baselines: true },
  });

  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.scenario.source_project_id, "preview-rps-01");
  assert.equal(result.data.reflection.name, "What-if North");
  assert.equal(result.data.copy?.activities, 12);
  assert.deepEqual(transport.calls, [
    {
      method: "POST",
      path: "/api/projects/preview-rps-01/scenario/reflections",
      request: { name: "What-if North", options: { copy_baselines: true } },
    },
  ]);
});

test("the list reflections call reads the source's reflections route", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
    kind: "scenario_reflection_list",
    source: project,
    reflections: [record],
  }));
  const client = new ScenarioClient(transport);

  const result = await client.listReflections(context, "preview-rps-01");

  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.source.project_id, "preview-rps-01");
  assert.equal(result.data.reflections.length, 1);
  assert.equal(result.data.reflections[0]?.status, "open");
  assert.deepEqual(transport.calls, [
    { method: "GET", path: "/api/projects/preview-rps-01/scenario/reflections" },
  ]);
});

test("the reflection read and merge calls use the reflection's own path", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
    kind: "scenario_reflection",
    scenario: record,
    source: project,
    reflection: { ...project, project_id: "preview-rps-01-R1" },
  }));
  transport.responses.push(ok(mergeResponse));
  transport.responses.push(ok(mergeResponse));
  transport.responses.push(ok({
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    kind: "scenario_merge_history",
    merges: [{
      merge_id: "M-1",
      tenant_id: "tenant-1",
      scenario_project_id: "preview-rps-01-R1",
      source_project_id: "preview-rps-01",
      source_revision_before: 7,
      source_revision_after: 8,
      reflection_revision: 8,
      actor_user_id: "scenario-owner",
      recorded_at: "2026-12-08T00:00:00+00:00",
      outcome: "applied",
      run_id: "run-1",
      detail: { atomic: true },
    }],
  }));
  const client = new ScenarioClient(transport);
  const mergeContext = { ...context, project_id: "preview-rps-01-R1" };

  const read = await client.getReflection(mergeContext, "preview-rps-01-R1");
  const preview = await client.previewMerge(mergeContext, "preview-rps-01-R1", {
    options: { baseline_copy: true },
  });
  const apply = await client.merge(mergeContext, "preview-rps-01-R1", {
    selection: { activity_ids: ["A-1"] },
    options: { baseline_copy: true },
    run_id: "run-1",
  });
  const history = await client.mergeHistory(mergeContext, "preview-rps-01-R1");

  assert.equal(read.ok, true);
  assert.equal(preview.ok, true);
  assert.equal(apply.ok, true);
  assert.equal(history.ok, true);
  if (preview.ok && preview.data.outcome !== "preview") throw new Error("OUTCOME");
  if (history.ok) assert.equal(history.data.merges[0]?.detail.atomic, true);
  assert.deepEqual(
    transport.calls.map((call) => `${call.method} ${call.path}`),
    [
      "GET /api/projects/preview-rps-01-R1/scenario",
      "POST /api/projects/preview-rps-01-R1/scenario/merge/preview",
      "POST /api/projects/preview-rps-01-R1/scenario/merge",
      "GET /api/projects/preview-rps-01-R1/scenario/merge/history",
    ],
  );
  assert.deepEqual(transport.calls[2]?.request, {
    selection: { activity_ids: ["A-1"] },
    options: { baseline_copy: true },
    run_id: "run-1",
  });
});

test("a server refusal passes through with its stable code", async () => {
  const transport = new FakeTransport();
  transport.responses.push(refused("SCENARIO_REFLECTION_ALREADY_EXISTS"));
  const client = new ScenarioClient(transport);

  const result = await client.createReflection(context, "preview-rps-01", {
    reflection_project_id: "preview-rps-01-R1",
  });

  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "SCENARIO_REFLECTION_ALREADY_EXISTS");
  assert.deepEqual(transport.calls, [
    {
      method: "POST",
      path: "/api/projects/preview-rps-01/scenario/reflections",
      request: { reflection_project_id: "preview-rps-01-R1" },
    },
  ]);
});

test("a malformed reflection answer is refused, not partially trusted", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    contract_version: SCENARIO_SERVICE_CONTRACT_VERSION,
    kind: "scenario_reflection",
    scenario: { ...record, project_id: "" },
    source: project,
    reflection: project,
  }));
  const client = new ScenarioClient(transport);

  const result = await client.createReflection(context, "preview-rps-01");

  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_SCENARIO_RESPONSE");
});

test("a malformed merge answer is refused, not partially trusted", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    dry_run: false,
  }));
  const client = new ScenarioClient(transport);

  const result = await client.previewMerge(context, "preview-rps-01-R1");

  // dry_run false with outcome "preview" contradicts itself; that is not a grid
  // the dialog may show.
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_SCENARIO_RESPONSE");
});

test("the apply answer without the preview-only would_create field parses", async () => {
  // scenario_merge._capture_baseline omits would_create on the apply path (it
  // only exists in the preview's prediction), so the strict parser must not
  // refuse the real apply answer for its absence. Observed over the live
  // preview runtime on 2026-12-08 (the browser probe's merge step refused the
  // apply with INVALID_SCENARIO_RESPONSE before this fix).
  const transport = new FakeTransport();
  transport.responses.push(ok({
    ...mergeResponse,
    outcome: "applied",
    dry_run: false,
    applied: true,
    baseline: { requested: false, created: false, reason: "the Prior to merging baseline check box was not marked" },
  }));
  const client = new ScenarioClient(transport);

  const result = await client.merge(context, "preview-rps-01-R1", { run_id: "run-1" });

  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.outcome, "applied");
  assert.equal(result.data.baseline.would_create, false);
  assert.equal(result.data.baseline.requested, false);
});

test("the xer backup block parses, and a malformed one is refused", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    ...mergeResponse,
    outcome: "applied",
    dry_run: false,
    applied: true,
    xer_backup: {
      requested: true,
      created: true,
      would_create: false,
      name: "preview-rps-01-backup-20261220T000000Z.xer",
      format: "XER_PROJECT",
      encoding: "utf-8",
      bytes: 18,
      sha256: "a".repeat(64),
      tables: { PROJECT: 1, TASK: 1 },
      content: "%T\tPROJECT\n%E\n",
    },
  }));
  const parsed = await new ScenarioClient(transport).merge(context, "preview-rps-01-R1", {
    options: { xer_backup: true },
  });
  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.equal(parsed.data.xer_backup?.name, "preview-rps-01-backup-20261220T000000Z.xer");
  assert.equal(parsed.data.xer_backup?.content, "%T\tPROJECT\n%E\n");
  assert.equal(parsed.data.xer_backup?.tables?.TASK, 1);

  const malformed = new FakeTransport();
  malformed.responses.push(ok({ ...mergeResponse, xer_backup: { requested: "yes", created: true } }));
  const refused = await new ScenarioClient(malformed).previewMerge(context, "preview-rps-01-R1");
  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "INVALID_SCENARIO_RESPONSE");
});

test("post-merge instruction ids parse, and a payload without them still parses", async () => {
  // SC-18 adds `next_action_keys` to the v1 answer (G57535-02 printed p.23 of 61). It is
  // additive: the client localizes from the ids and falls back to the sentence the service
  // paired with them, so a missing list means "no ids yet" instead of a refused contract --
  // while a list that is present and is not a list is still a shape the client will not
  // guess past.
  const withKeys = new FakeTransport();
  withKeys.responses.push(ok({ ...mergeResponse, contract_version: SCENARIO_MERGE_CONTRACT_VERSION }));

  const parsed = await new ScenarioClient(withKeys).previewMerge(context, "preview-rps-01-R1");

  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.deepEqual(parsed.data.next_action_keys, ["open_and_schedule_source"]);
  assert.deepEqual(parsed.data.next_actions, [
    "Open and schedule the source project after merging changes.",
  ]);

  const before = { ...mergeResponse, contract_version: SCENARIO_MERGE_CONTRACT_VERSION } as {
    next_action_keys?: unknown;
  };
  delete before.next_action_keys;
  const legacy = new FakeTransport();
  legacy.responses.push(ok(before));

  const legacyResult = await new ScenarioClient(legacy).previewMerge(context, "preview-rps-01-R1");

  assert.equal(legacyResult.ok, true);
  if (!legacyResult.ok) return;
  assert.deepEqual(legacyResult.data.next_action_keys, []);

  const malformed = new FakeTransport();
  malformed.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    next_action_keys: "open_and_schedule_source",
  }));

  const refused = await new ScenarioClient(malformed).previewMerge(context, "preview-rps-01-R1");

  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "INVALID_SCENARIO_RESPONSE");
});

test("the record list the hand-work instruction points at survives into the model", async () => {
  const transport = new FakeTransport();
  transport.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    manual_deletion_required: [
      {
        domain: "activities", entity_id: "10021", activity_id: "A-9", status: "not_in_reflection",
        help_status: "Not in Reflection", title: "Pour foundation", reason: "deleted from the source by hand",
      },
      {
        domain: "wbs", entity_id: "20014", status: "not_in_reflection",
        help_status: "Not in Reflection", reason: "deleted from the source by hand",
      },
    ],
  }));

  const result = await new ScenarioClient(transport).previewMerge(context, "preview-rps-01-R1");

  assert.equal(result.ok, true);
  if (!result.ok) return;
  const records = result.data.manual_deletion_required;
  assert.equal(records.length, 2, "one entry per record the plan refused");
  assert.equal(records[0].title, "Pour foundation", "the name an operator searches the source project by");
  assert.equal(records[1].activity_id, "", "a record the answer gives no activity for is no activity, not a broken answer");
  assert.equal(Object.isFrozen(records), true, "the list is frozen like the rest of the parsed answer");
});

test("an answer without the record list is older, and a list that is not one is refused", async () => {
  const legacy = { ...mergeResponse, contract_version: SCENARIO_MERGE_CONTRACT_VERSION } as Record<string, unknown>;
  delete legacy.manual_deletion_required;
  const old = new FakeTransport();
  old.responses.push(ok(legacy));

  const legacyResult = await new ScenarioClient(old).previewMerge(context, "preview-rps-01-R1");

  assert.equal(legacyResult.ok, true);
  if (!legacyResult.ok) return;
  assert.deepEqual(legacyResult.data.manual_deletion_required, [], "no list in the answer, none in the model");

  // The negative control for the line above: absence is tolerated, a half-record is not. A parser
  // that quietly kept an entry with no domain would drop a record off the work order in silence.
  const notAList = new FakeTransport();
  notAList.responses.push(ok({ ...mergeResponse, contract_version: SCENARIO_MERGE_CONTRACT_VERSION, manual_deletion_required: "10021" }));
  const refusedShape = await new ScenarioClient(notAList).previewMerge(context, "preview-rps-01-R1");
  assert.equal(refusedShape.ok, false);
  if (refusedShape.ok) return;
  assert.equal(refusedShape.error.code, "INVALID_SCENARIO_RESPONSE");

  const halfRecord = new FakeTransport();
  halfRecord.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    manual_deletion_required: [{ entity_id: "10021", status: "not_in_reflection", reason: "deleted from the source by hand" }],
  }));
  const refusedRecord = await new ScenarioClient(halfRecord).previewMerge(context, "preview-rps-01-R1");
  assert.equal(refusedRecord.ok, false);
  if (refusedRecord.ok) return;
  assert.equal(refusedRecord.error.code, "INVALID_SCENARIO_RESPONSE");
});

test("warning ids parse beside their sentences, and a payload without them still parses", async () => {
  // SC-33 adds `warning_keys` to the same v1 answer. Like `next_action_keys` it is additive, and
  // for the same reason: an old server or an old client has to keep working, so an absent list
  // reads as "no ids yet" and the dialog prints the service's sentences. A value that is present
  // and is not a list is a shape the client will not guess past.
  const sentences = [
    "2 source relationship(s) would be removed by this merge (DEC-001).",
    // The address inside the payload is the service's own sentence, reproduced byte for byte because the test asserts
    // the client passes it through unchanged. So the band that proves it is written beside the line, not in the string.
    "No prior-to-merge baseline is marked, so this merge would have no rollback copy in the source project (G57535-02 p.22).", // printed page 22 of 61, corpus 15534-15536
  ];
  const withKeys = new FakeTransport();
  withKeys.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    warnings: sentences,
    warning_keys: ["relationship_removal_needs_baseline", "no_prior_merge_baseline"],
  }));

  const parsed = await new ScenarioClient(withKeys).previewMerge(context, "preview-rps-01-R1");

  assert.equal(parsed.ok, true);
  if (!parsed.ok) return;
  assert.deepEqual(parsed.data.warnings, sentences);
  assert.deepEqual(parsed.data.warning_keys, ["relationship_removal_needs_baseline", "no_prior_merge_baseline"]);
  // The pairing is positional, so the two lists have to arrive the same length and the same order.
  assert.equal(parsed.data.warning_keys.length, parsed.data.warnings.length);

  const before = { ...mergeResponse, contract_version: SCENARIO_MERGE_CONTRACT_VERSION } as {
    warning_keys?: unknown;
  };
  delete before.warning_keys;
  const legacy = new FakeTransport();
  legacy.responses.push(ok({ ...before, warnings: sentences }));

  const legacyResult = await new ScenarioClient(legacy).previewMerge(context, "preview-rps-01-R1");

  assert.equal(legacyResult.ok, true);
  if (!legacyResult.ok) return;
  assert.deepEqual(legacyResult.data.warning_keys, []);
  assert.deepEqual(legacyResult.data.warnings, sentences, "the sentences an old server sends are not discarded with the ids");

  const malformed = new FakeTransport();
  malformed.responses.push(ok({
    ...mergeResponse,
    contract_version: SCENARIO_MERGE_CONTRACT_VERSION,
    warning_keys: "no_prior_merge_baseline",
  }));

  const refused = await new ScenarioClient(malformed).previewMerge(context, "preview-rps-01-R1");

  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "INVALID_SCENARIO_RESPONSE");
});


/**
 * One register row as the service answers for it (Help v26 pp.24-25, corpus 15656-15687, SC-12):
 * the merge entry visible but disabled, with the same code the write refuses with.
 */
const menuState = {
  contract_version: "cubi-scenario-menu-state.v1",
  kind: "scenario_menu_state",
  tenant_id: "tenant-1",
  project_id: "preview-rps-01-R1",
  what_if_status: true,
  has_source_link: true,
  source_project_id: "preview-rps-01",
  link_status: "open",
  create_reflection: { visible: true, enabled: true, reason_code: "" },
  merge_reflection: {
    visible: true,
    enabled: false,
    hidden_reason: "",
    blockers: [{ code: "SCENARIO_SOURCE_CHECKED_OUT", on: ["source"], detail: { holders: { source: "u-2" } } }],
    source: { project_id: "preview-rps-01", name: "Seeded Schedule", status: "active", checkout_state: "checked_out" },
  },
  divergences: [{
    code: "MENU_DISABLE_EXCLUSIVE_OPEN",
    clause: "G57535-02 p.25: disabled when the source is opened in Exclusive mode by another user",
    note: "DEC-006: the lease holder is reported in its place.",
  }],
};

test("the menu-state read is checked against its contract before a menu is painted", async () => {
  const transport = new FakeTransport();
  transport.responses = [
    { ok: true, data: menuState },
    // A different contract version is not the same answer; the register must not read it.
    { ok: true, data: { ...menuState, contract_version: "cubi-scenario-menu-state.v0" } },
    // A blocker list that arrived as prose cannot be trusted to be empty-or-authoritative.
    { ok: true, data: { ...menuState, merge_reflection: { ...menuState.merge_reflection, blockers: "checked out" } } },
    // A create entry with no reason code would leave a disabled item that says nothing.
    { ok: true, data: { ...menuState, create_reflection: { visible: true, enabled: false } } },
  ];
  const client = new ScenarioClient(transport);

  const answered = await client.getMenuState(context, "preview-rps-01-R1");
  assert.equal(answered.ok, true);
  if (answered.ok) {
    assert.equal(answered.data.merge_reflection.visible, true);
    assert.equal(answered.data.merge_reflection.enabled, false);
    assert.deepEqual(answered.data.merge_reflection.blockers.map((item) => item.code), ["SCENARIO_SOURCE_CHECKED_OUT"]);
    assert.deepEqual(answered.data.merge_reflection.blockers[0]?.on, ["source"]);
    assert.equal(answered.data.merge_reflection.source.status, "active");
    assert.deepEqual(answered.data.divergences[0]?.code, "MENU_DISABLE_EXCLUSIVE_OPEN");
    assert.equal(Object.isFrozen(answered.data), true);
  }
  assert.deepEqual(transport.calls[0], {
    method: "GET",
    path: "/api/projects/preview-rps-01-R1/scenario/menu-state",
  });

  for (const label of ["contract version", "blocker shape", "create reason"]) {
    const refused = await client.getMenuState(context, "preview-rps-01-R1");
    assert.equal(refused.ok, false, `${label} must not reach the register as a menu answer`);
    if (!refused.ok) assert.equal(refused.error.code, "INVALID_SCENARIO_RESPONSE");
  }
});


/**
 * One page of register rows as the service answers them (Help v26 p.24, SC-13): the
 * sheet answers “Can I have multiple reflections pointing to the same source project?”
 * with yes, so several rows can name one source, and the Source Project field is a
 * read-only label of the source's Project ID, so the batch has to arrive whole or not at
 * all.
 */
const sourceLinks = {
  contract_version: "cubi-scenario-source-links.v1",
  kind: "scenario_source_links",
  requested: 3,
  unlinked: ["preview-rps-01"],
  orphaned: [] as string[],
  links: {
    "preview-rps-01-R1": {
      project_id: "preview-rps-01-R1",
      source_project_id: "preview-rps-01",
      source_revision: 7,
      status: "open",
      created_at: "2026-12-08T00:00:00+00:00",
    },
    "preview-rps-01-R2": {
      project_id: "preview-rps-01-R2",
      source_project_id: "preview-rps-01",
      source_revision: 7,
      status: "merged",
      created_at: "2026-12-08T00:05:00+00:00",
    },
  },
};

test("the Source Project column is one contract-checked batch read, not a row lookup", async () => {
  const transport = new FakeTransport();
  transport.responses = [
    { ok: true, data: sourceLinks },
    // Another contract version is another answer; the column must not be painted from it.
    { ok: true, data: { ...sourceLinks, contract_version: "cubi-scenario-source-links.v0" } },
    // A link filed under one row while naming another would put a source on the wrong
    // project, which is exactly the failure the read-only field must not inherit.
    { ok: true, data: { ...sourceLinks, links: { ...sourceLinks.links, "preview-rps-01-R1": { ...sourceLinks.links["preview-rps-01-R1"], project_id: "preview-rps-01-R9" } } } },
    // The buckets are part of the answer: a field that cannot tell "not a reflection" from
    // "no answer read" would be a guess.
    { ok: true, data: { ...sourceLinks, unlinked: "preview-rps-01" } },
    // A revision the client cannot compare against is not the stored link.
    { ok: true, data: { ...sourceLinks, links: { ...sourceLinks.links, "preview-rps-01-R1": { project_id: "preview-rps-01-R1", source_project_id: "preview-rps-01", status: "open", created_at: "2026-12-08T00:00:00+00:00" } } } },
  ];
  const client = new ScenarioClient(transport);

  const answered = await client.getSourceLinks(context, [
    "preview-rps-01",
    "preview-rps-01-R1",
    "preview-rps-01-R2",
  ]);
  assert.equal(answered.ok, true);
  if (answered.ok) {
    assert.deepEqual(Object.keys(answered.data.links).sort(), ["preview-rps-01-R1", "preview-rps-01-R2"]);
    assert.equal(answered.data.links["preview-rps-01-R1"]?.source_project_id, "preview-rps-01");
    assert.equal(answered.data.links["preview-rps-01-R2"]?.status, "merged");
    assert.deepEqual(answered.data.unlinked, ["preview-rps-01"]);
    assert.equal(Object.isFrozen(answered.data), true);
  }
  assert.deepEqual(transport.calls[0], {
    method: "GET",
    path: "/api/scenario/source-links?projects=preview-rps-01%2Cpreview-rps-01-R1%2Cpreview-rps-01-R2",
  });

  for (const label of ["contract version", "link keyed to another row", "unlinked shape", "missing revision"]) {
    const refused = await client.getSourceLinks(context, ["preview-rps-01", "preview-rps-01-R1"]);
    assert.equal(refused.ok, false, `${label} must not reach the register as a column answer`);
    if (!refused.ok) assert.equal(refused.error.code, "INVALID_SCENARIO_RESPONSE");
  }
});

test("an empty register page asks the server nothing and still paints empty fields", async () => {
  const transport = new FakeTransport();
  const client = new ScenarioClient(transport);

  const empty = await client.getSourceLinks(context, ["", "  ", ""]);

  assert.equal(empty.ok, true);
  if (empty.ok) {
    assert.equal(empty.data.requested, 0);
    assert.deepEqual(empty.data.links, {});
    assert.equal(empty.data.contract_version, "cubi-scenario-source-links.v1");
  }
  assert.deepEqual(transport.calls, []);
});
