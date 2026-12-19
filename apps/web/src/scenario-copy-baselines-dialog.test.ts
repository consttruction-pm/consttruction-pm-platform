import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { ScenarioClient, SCENARIO_COPY_BASELINES_CONTRACT_VERSION } from "./scenario-api.js";
import type { ScenarioCopyBaselinesAnswer } from "./scenario-api.js";
import {
  canMark,
  ceilingNotice,
  ceilingReached,
  copyBaselinesSelection,
  createCopyBaselinesDraft,
  dialogTitle,
  isMarked,
  projectBaselineNotice,
  renderCopyBaselinesDialog,
  remainingMarks,
  toggleCopyBaseline,
} from "./scenario-copy-baselines-dialog.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "source-1", revision: 7 };

const ANSWER: ScenarioCopyBaselinesAnswer = {
  contract_version: SCENARIO_COPY_BASELINES_CONTRACT_VERSION,
  kind: "scenario_copy_baselines",
  source: {
    tenant_id: "t1",
    project_id: "source-1",
    name: "Tower Block A",
    revision: 7,
    settings_revision: 2,
    status: "Not Started",
  },
  baselines: [
    {
      baseline_id: "BL-1",
      name: "Design Baseline",
      baseline_type: "PRIMARY",
      project_name: "Tower Block A",
      is_project_baseline: false,
    },
    {
      baseline_id: "BL-2",
      name: "Contract Baseline",
      baseline_type: "SECONDARY",
      project_name: "Tower Block A",
      is_project_baseline: true,
    },
    {
      baseline_id: "BL-3",
      name: "Look-ahead",
      baseline_type: "USER_SELECTED",
      project_name: "Tower Block A",
      is_project_baseline: false,
    },
  ],
  max_copy: 2,
};

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const response = this.responses.shift();
    if (!response) throw new Error("transport exhausted");
    return response as ApiResult<T>;
  }
}

const REFLECTION_BODY = {
  contract_version: "scenario-service.v1",
  kind: "scenario_reflection",
  scenario: {
    tenant_id: "t1",
    project_id: "source-1-R1",
    source_tenant_id: "t1",
    source_project_id: "source-1",
    source_revision: 7,
    created_by: "user-1",
    status: "open",
    created_at: "2026-12-19T09:00:00+00:00",
    merged_at: null,
    merge_run_id: null,
  },
  source: {
    tenant_id: "t1",
    project_id: "source-1",
    name: "Tower Block A",
    revision: 7,
    settings_revision: 2,
    status: "Not Started",
  },
  reflection: {
    tenant_id: "t1",
    project_id: "source-1-R1",
    name: "What-if North",
    revision: 1,
    settings_revision: 1,
    status: "What If",
  },
  copy: {
    wbs_elements: 3,
    milestones: 1,
    activities: 2,
    relationships: 1,
    source_root_mapped: true,
    baselines: 2,
    baseline_activities: 4,
  },
};

test("the draft opens with nothing marked", () => {
  const draft = createCopyBaselinesDraft(ANSWER);
  assert.deepEqual(draft.marked, []);
  assert.equal(draft.rows.length, 3);
  assert.equal(draft.maxCopy, 2);
  assert.equal(remainingMarks(draft), 2);
  assert.equal(ceilingReached(draft), false);
});

test("the Admin Preferences number bounds the Copy column", () => {
  let draft = createCopyBaselinesDraft(ANSWER);
  draft = toggleCopyBaseline(draft, "BL-1");
  draft = toggleCopyBaseline(draft, "BL-3");
  assert.equal(remainingMarks(draft), 0);
  assert.equal(ceilingReached(draft), true);
  // corpus 30103-30107: "up to the maximum number of baselines permitted".
  assert.equal(canMark(draft, "BL-2"), false);
  const blocked = toggleCopyBaseline(draft, "BL-2");
  assert.deepEqual(blocked.marked, ["BL-1", "BL-3"]);
});

test("clearing a mark is never bound by the ceiling", () => {
  let draft = createCopyBaselinesDraft(ANSWER);
  draft = toggleCopyBaseline(draft, "BL-1");
  draft = toggleCopyBaseline(draft, "BL-2");
  assert.equal(ceilingReached(draft), true);
  draft = toggleCopyBaseline(draft, "BL-1");
  assert.deepEqual(draft.marked, ["BL-2"]);
  assert.equal(canMark(draft, "BL-3"), true);
  assert.equal(isMarked(draft, "BL-1"), false);
});

test("an unbounded read lets every row be marked", () => {
  const unbounded: ScenarioCopyBaselinesAnswer = { ...ANSWER, max_copy: null };
  let draft = createCopyBaselinesDraft(unbounded);
  for (const row of unbounded.baselines) draft = toggleCopyBaseline(draft, row.baseline_id);
  assert.deepEqual(draft.marked, ["BL-1", "BL-2", "BL-3"]);
  assert.equal(remainingMarks(draft), null);
  assert.equal(ceilingReached(draft), false);
});

test("the selection sends only ids the read returned", () => {
  const draft = {
    ...createCopyBaselinesDraft(ANSWER),
    // Order is the operator's, not the register's: BL-2 before BL-1 stays BL-2 first.
    marked: ["BL-2", "BL-1", "GONE"],
  };
  assert.deepEqual(copyBaselinesSelection(draft), ["BL-2", "BL-1"]);
});

test("the table carries Help's three columns", () => {
  let draft = createCopyBaselinesDraft(ANSWER);
  draft = toggleCopyBaseline(draft, "BL-1");
  const html = renderCopyBaselinesDialog("en", draft);
  // The renderer emits the dialog itself, exactly one of it, so a mount that hosts this string cannot
  // bury the table inside a second, unopened dialog (which the browser paints as an empty box).
  assert.equal((html.match(/<dialog\b/g) ?? []).length, 1);
  assert.match(html, /<dialog class="cp-desktop-dialog cp-scenario-dialog cp-copy-baselines-dialog" data-copy-baselines-dialog=""/);
  // corpus 30099 prints the first column as one heading: "Project Name/Baseline Name".
  assert.match(html, /<th scope="col">Project Name \/ Baseline Name<\/th>/);
  assert.match(html, /<th scope="col">Project Baseline<\/th>/);
  assert.match(html, /<th scope="col">Copy<\/th>/);
  assert.match(html, /Tower Block A \/ Design Baseline/);
  // corpus 30100: the marker is read-only, so it is never an actionable control.
  assert.match(html, /data-project-baseline="" disabled checked/);
  assert.match(html, /data-project-baseline="" disabled aria-label/);
  // The sentence that says where the marker IS edited is reached through a data hook, the same way the
  // counter and the refusal are: the browser witness reads it there, so it is part of the product's contract.
  assert.match(html, /<p class="cp-copy-baselines-readonly" data-copy-baselines-readonly="">[^<]*Assign Baselines dialog box/);
  assert.match(html, /data-copy-baseline="BL-1" checked/);
  // BL-3 is unmarked with one mark left under a ceiling of 2, so it is still clickable.
  assert.match(html, /data-copy-baseline="BL-3" /);
  assert.doesNotMatch(html, /data-copy-baseline="BL-3" disabled/);
});

test("at the ceiling the unmarked rows are visibly disabled", () => {
  let draft = createCopyBaselinesDraft(ANSWER);
  draft = toggleCopyBaseline(draft, "BL-1");
  draft = toggleCopyBaseline(draft, "BL-2");
  const html = renderCopyBaselinesDialog("en", draft);
  assert.match(html, /data-copy-baseline="BL-3" disabled/);
  assert.match(html, /2 of 2 baselines marked/);
  assert.match(html, /Copy Baselines/);
});

test("the dialog's sentences are localized both ways", () => {
  const en = renderCopyBaselinesDialog("en", createCopyBaselinesDraft(ANSWER));
  const fa = renderCopyBaselinesDialog("fa", createCopyBaselinesDraft(ANSWER));
  assert.match(en, /mark checkbox\(s\) in the Copy column/);
  assert.match(fa, /کپی مبناها/);
  assert.match(fa, /ستون «مبنای پروژه» در اینجا فقط‌خواندنی است/);
  assert.equal(dialogTitle("fa"), "کپی مبناها");
  assert.match(ceilingNotice("en", 5), /up to 5 baselines/);
  assert.match(ceilingNotice("fa", 5), /تا 5 مبنرا کپی کنید/);
  assert.match(projectBaselineNotice("en"), /Assign Baselines dialog box/);
});

test("Help's own refusal text is what a markup attempt shows", () => {
  const draft = { ...createCopyBaselinesDraft(ANSWER), marked: ["BL-1", "BL-2"] };
  const html = renderCopyBaselinesDialog("en", draft, {
    notice: ceilingNotice("en", draft.maxCopy ?? 0),
  });
  assert.match(html, /role="alert"/);
  assert.match(html, /maximum permitted at the Admin Preferences dialog box/);
});

test("the client reads the dialog's content from its own route", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: ANSWER });
  const client = new ScenarioClient(transport);
  const result = await client.copyBaselines(CONTEXT, "source-1");
  assert.equal(result.ok, true);
  assert.deepEqual(transport.calls, [
    { method: "GET", path: "/api/projects/source-1/scenario/copy-baselines" },
  ]);
  if (result.ok) assert.equal(result.data.max_copy, 2);
});

test("a malformed dialog read is refused rather than half-rendered", async () => {
  const cases: unknown[] = [
    // A different contract version is a different page, not the same one with new fields.
    { ...ANSWER, contract_version: "cubi-scenario-copy-baselines.v0" },
    // A missing bound would be guessed as "no limit" by a client reading undefined.
    Object.fromEntries(Object.entries(ANSWER).filter(([key]) => key !== "max_copy")),
    // Two rows for one baseline would count twice on screen and once in the copy.
    { ...ANSWER, baselines: [ANSWER.baselines[0], ANSWER.baselines[0]] },
    // A row whose read-only marker is missing cannot be painted as either state.
    {
      ...ANSWER,
      baselines: [Object.fromEntries(
        Object.entries(ANSWER.baselines[0]).filter(([key]) => key !== "is_project_baseline"),
      )],
    },
    // A source the dialog cannot label.
    { ...ANSWER, source: null },
    // A rows field that is not a list at all.
    { ...ANSWER, baselines: { "BL-1": ANSWER.baselines[0] } },
  ];
  for (const payload of cases) {
    const transport = new FakeTransport();
    transport.responses.push({ ok: true, data: payload });
    const result = await new ScenarioClient(transport).copyBaselines(CONTEXT, "source-1");
    assert.equal(result.ok, false, JSON.stringify(payload));
  }
});

test("an empty baseline list is a valid answer", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { ...ANSWER, baselines: [] } });
  const result = await new ScenarioClient(transport).copyBaselines(CONTEXT, "source-1");
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.deepEqual(result.data.baselines, []);
    // The caller's fork: no rows means create without a dialog (corpus 15420-15421).
    assert.equal(createCopyBaselinesDraft(result.data).rows.length, 0);
  }
});

test("the create sends the marked ids as the dialog's answer", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: REFLECTION_BODY });
  const client = new ScenarioClient(transport);
  let draft = createCopyBaselinesDraft(ANSWER);
  draft = toggleCopyBaseline(draft, "BL-2");
  draft = toggleCopyBaseline(draft, "BL-1");
  const result = await client.createReflection(CONTEXT, "source-1", {
    name: "What-if North",
    options: { copy_baselines: copyBaselinesSelection(draft) },
  });
  assert.equal(result.ok, true);
  assert.deepEqual(transport.calls, [
    {
      method: "POST",
      path: "/api/projects/source-1/scenario/reflections",
      request: { name: "What-if North", options: { copy_baselines: ["BL-2", "BL-1"] } },
    },
  ]);
});

test("the create still reports what the copy moved", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: REFLECTION_BODY });
  const result = await new ScenarioClient(transport).createReflection(CONTEXT, "source-1", {
    options: { copy_baselines: ["BL-1"] },
  });
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.copy?.baselines, 2);
    assert.equal(result.data.reflection.project_id, "source-1-R1");
  }
});
