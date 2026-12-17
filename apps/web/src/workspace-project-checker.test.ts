/**
 * The Project Checker window, driven by the same documents the routes answer.
 *
 * What these tests hold the window to: Help's own verbs, the server's own status for a check whose
 * table is absent, one POST built from the row's defaults, and a report rendered from the stored
 * document rather than recomputed here.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { PROJECT_CHECKER_API_VERSION } from "./project-checker-api.js";
import {
  mountWorkspaceProjectCheckerPage,
  projectCheckerGroupLabel,
  projectCheckerSelection,
  projectCheckerStatusLabel,
} from "./workspace-project-checker.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const PC = "/api/projects/P-1/p6/project-checker";
const DIGEST = "50544991e0513d3f2a1a0d9d1a5d0c4e2f6a7b8c9d0e1f2a3b4c5d6e7f8091a2";
const RUN_ID = "pc-173989a85623";

const totals = {
  checks_selected: 22,
  checks_run: 10,
  checks_not_run: 12,
  checks_skipped: 0,
  violations: 1,
  activities_scanned: 3,
};

const rowDocument = {
  contract: PROJECT_CHECKER_API_VERSION,
  tenant_id: "T-1",
  project_id: "P-1",
  available_projects: [
    { project_id: "P-1", name: "RPS Plant" },
    { project_id: "P-2", name: "Gate 3" },
  ],
  defaults: {
    groups: ["business_rule", "foreign_key", "unique_key"],
    group_by_options: true,
    priority_only: false,
    errors_only: false,
    overwrite_existing: true,
  },
  last_run: null,
  runs_recorded: 0,
};

const runSummary = {
  run_id: RUN_ID,
  actor_user_id: "u-1",
  requested_at: "2026-12-10T09:30:42",
  contract: PROJECT_CHECKER_API_VERSION,
  groups: ["business_rule", "foreign_key", "unique_key"],
  options: { group_by_options: true, priority_only: false, errors_only: false, overwrite_existing: true },
  report_file_name: "ProjectCheckReport.html",
  projects: ["P-1"],
  totals,
  digest: DIGEST,
};

const ranCheck = {
  check_id: "BR-07",
  title: "An activity has assignments but no primary resource recorded",
  severity: 4,
  severity_label: "Low",
  status: "ran",
  sql: "SELECT ra.activity_id AS subject, COUNT(*) FROM p6_resource_assignment ra GROUP BY ra.activity_id",
  basis: "Help index 453: one of them must be assigned as the primary resource",
  violation_count: 1,
  per_project: { "P-1": 1 },
  findings: [{ subject: "A1", detail: "1 assignment(s), none marked primary", activity_id: "A1" }],
  number: 7,
};

const absentCheck = {
  check_id: "BR-01",
  title: "A baseline is associated with more than one project",
  severity: 1,
  severity_label: "Important",
  status: "table_absent",
  sql: "SELECT b.name FROM p6_baseline b",
  basis: "Help index 453: a baseline can only be associated with one project at a time",
  violation_count: 0,
  per_project: {},
  findings: [{ subject: "BR-01", detail: "the statement was not run: table p6_baseline is absent", activity_id: null }],
  number: 1,
};

const runDocument = {
  contract: PROJECT_CHECKER_API_VERSION,
  run_id: RUN_ID,
  generated_at: "2026-12-10T09:30:42",
  report_file_name: "ProjectCheckReport.html",
  overwrite_existing: true,
  tenant_id: "T-1",
  projects: ["P-1"],
  options: { groups: ["business_rule", "foreign_key", "unique_key"], group_by_options: true, priority_only: false, errors_only: false },
  overview: [
    { group: "business_rule", group_label: "Business Rules", severity: 1, severity_label: "Important", checks: 1, violations: 0 },
    { group: "business_rule", group_label: "Business Rules", severity: 4, severity_label: "Low", checks: 1, violations: 1 },
  ],
  sections: [{ group: "business_rule", group_label: "Business Rules", checks: [absentCheck, ranCheck] }],
  totals,
  digest: DIGEST,
  summary: "10/22 checks ran over 1 project(s) [business_rule+foreign_key+unique_key], 1 violation(s), digest 50544991e051",
  actor_user_id: "u-1",
  report_html_path: `${PC}/runs/${RUN_ID}/report.html`,
  stored: true,
};

const catalogueDocument = {
  contract: PROJECT_CHECKER_API_VERSION,
  groups: [{ group: "business_rule", label: "Business Rules", checks: 7 }],
  severities: [{ severity: 1, label: "Important" }],
  priority_threshold: 3,
  checks: [
    {
      check_id: "BR-07",
      group: "business_rule",
      group_label: "Business Rules",
      severity: 4,
      severity_label: "Low",
      title: "An activity has assignments but no primary resource recorded",
      basis: "Help index 453",
      sql: "SELECT 1",
      requires: ["p6_resource_assignment"],
    },
  ],
  report_file_default: "ProjectCheckReport.html",
  open_decisions: [
    {
      topic: "report medium",
      clause: "Help index 454 saves the report in Documents",
      implemented_today: "served from the register",
      option_a_implement: "add a Save Report To field",
      option_a_cost: "about 70 lines plus a path review",
      option_b_diverge: "keep serving the document",
      option_b_consequence: "no file appears in a Documents folder",
    },
  ],
};

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });

/** The page chains plain promises, but give it more than one tick so a re-render cannot hide. */
const settle = async (): Promise<void> => {
  for (let tick = 0; tick < 4; tick += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
};

function documents(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    "p6/project-checker/catalogue": catalogueDocument,
    "p6/project-checker/runs": {
      contract: PROJECT_CHECKER_API_VERSION,
      project_id: "P-1",
      runs: [runSummary],
      limit: 50,
      limit_max: 200,
    },
    "p6/project-checker/run": runDocument,
    // Reopening a stored run asks for it by id; the register answers the same document
    // the run button returned, which is the point of storing it.
    [`p6/project-checker/runs/${RUN_ID}`]: runDocument,
    "p6/project-checker": rowDocument,
    ...overrides,
  };
}

function fixtureTransport(docs: Record<string, unknown>) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const answer = (path: string): ApiResult<unknown> => {
    // Longest matching suffix wins, so /runs does not swallow /runs/<id>, and the
    // query string is dropped first because the client asks for `…/runs?limit=50`.
    const route = path.split("?")[0];
    const key = Object.keys(docs)
      .filter((candidate) => route.endsWith(candidate))
      .sort((a, b) => b.length - a.length)[0];
    return key === undefined ? refuse("PROJECT_CHECKER_RUN_NOT_FOUND") : ok(docs[key]);
  };
  const transport = {
    get: async (path: string) => {
      calls.push({ method: "GET", path });
      return answer(path);
    },
    post: async (path: string, body: unknown) => {
      calls.push({ method: "POST", path, body });
      return answer(path);
    },
  } as unknown as ApiTransport;
  return { transport, calls };
}

const refuse = (code: string): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable: false, message_key: `error.project_checker.${code.toLowerCase()}`, available_actions: [] },
});

type TargetSpec = { dataset?: Record<string, string | undefined>; matches?: string[]; value?: string; checked?: boolean };

function mountHost(options: { docs?: Record<string, unknown>; locale?: string; failure?: string } = {}) {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const stub = fixtureTransport(documents(options.docs));
  if (options.failure) {
    const failing = {
      get: async (path: string) => {
        stub.calls.push({ method: "GET", path });
        return refuse(options.failure as string);
      },
      post: (path: string, body: unknown) => stub.transport.post!(path, body, context),
    } as unknown as ApiTransport;
    mountWorkspaceProjectCheckerPage(host as unknown as HTMLElement, {
      transport: failing,
      context,
      locale: options.locale ?? "en",
    });
  } else {
    mountWorkspaceProjectCheckerPage(host as unknown as HTMLElement, {
      transport: stub.transport,
      context,
      locale: options.locale ?? "en",
    });
  }
  const fire = (type: string, spec: TargetSpec): void => {
    const dataset = spec.dataset ?? {};
    const element: Record<string, unknown> = {
      dataset,
      value: spec.value ?? "",
      checked: spec.checked ?? false,
      matches: (selector: string) => (spec.matches ?? []).includes(selector),
      // The window only asks "which data-pc-* attribute is this click inside of", so the fake
      // answers from the dataset it was handed rather than from a parsed selector.
      closest: (selector: string) => {
        const [attribute, wanted] = selector.replace(/^\[|\]$/g, "").split("=");
        const key = attribute
          .replace(/^data-/, "")
          .replace(/-([a-z])/g, (_m, char: string) => char.toUpperCase());
        const value = dataset[key];
        if (value === undefined) return null;
        if (wanted !== undefined && wanted.replace(/['"]/g, "") !== value) return null;
        return element;
      },
    };
    listeners.get(type)?.({ target: element } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    calls: stub.calls,
    html: () => host.innerHTML,
    click: (spec: TargetSpec) => fire("click", spec),
    change: (spec: TargetSpec) => fire("change", spec),
  };
}

test("the picker offers Help's two verbs and nothing is selected twice", async () => {
  const page = mountHost();
  await settle();
  assert.match(page.html(), /data-pc-role="picker"/);
  assert.match(page.html(), /data-pc-available="P-2"/);
  assert.match(page.html(), /Add to list<\/button><\/li>/);
  assert.match(page.html(), /data-pc-selected="P-1"/);
  assert.match(page.html(), /Remove from list/);
  // The open project is pre-selected (Help step 2 needs at least one), so it is not offered again.
  assert.doesNotMatch(page.html(), /data-pc-available="P-1"/);

  page.click({ dataset: { pcAdd: "P-2" } });
  await settle();
  assert.match(page.html(), /data-pc-selected="P-2"/);
  assert.doesNotMatch(page.html(), /data-pc-available="P-2"/);

  page.click({ dataset: { pcRemove: "P-1" } });
  await settle();
  assert.match(page.html(), /data-pc-available="P-1"/);
  assert.match(page.html(), /data-pc-selected="P-2"/);
});

test("run posts one body built from the row's defaults and shows the stored document", async () => {
  const page = mountHost();
  await settle();
  page.click({ dataset: { pcAction: "run" } });
  await settle();

  const posted = page.calls.find((call) => call.method === "POST");
  assert.equal(posted?.path, `${PC}/run`);
  assert.deepEqual(posted?.body, {
    project_ids: ["P-1"],
    groups: ["business_rule", "foreign_key", "unique_key"],
    group_by_options: true,
    priority_only: false,
    errors_only: false,
    overwrite_existing: true,
  });
  // The window switched to the report tab from the answer it received.
  assert.match(page.html(), /<div role="tablist" class="cp-pc-tabs">/);
  assert.match(page.html(), /data-pc-tab="report" aria-selected="true"/);
  assert.match(page.html(), /data-pc-role="summary-line">10\/22 checks ran/);
  assert.match(page.html(), /data-pc-check="BR-07"/);
  assert.match(page.html(), /<strong>A1<\/strong> — 1 assignment\(s\), none marked primary/);
  assert.match(page.html(), /<pre class="cp-pc-sql">SELECT ra.activity_id/);
  assert.match(page.html(), /#7/);
  assert.match(page.html(), /ProjectCheckReport.html<\/code>/);
  assert.match(page.html(), /href="[^"]*runs\/pc-173989a85623\/report.html"/);
});

test("a check whose tables are absent reads as not run, never as clean", async () => {
  const page = mountHost();
  await settle();
  page.click({ dataset: { pcAction: "run" } });
  await settle();
  const block = /<details class="cp-pc-check"[^>]*data-pc-check="BR-01"[^>]*>/.exec(page.html());
  assert.ok(block, "the absent check is rendered");
  assert.match(page.html(), /data-pc-status="table_absent"/);
  assert.match(page.html(), /Not run \(table absent\) · 0/);
  assert.equal(projectCheckerStatusLabel("table_absent", "en"), "Not run (table absent)");
  assert.equal(projectCheckerStatusLabel("skipped_priority", "en"), "Not run (priority)");
  assert.equal(projectCheckerStatusLabel("ran", "en"), "Ran");
});

test("the option checkboxes travel to the wire", async () => {
  const page = mountHost();
  await settle();
  page.change({ dataset: { pcOption: "errorsOnly" } });
  page.change({ dataset: { pcOption: "priorityOnly" } });
  page.change({ dataset: { pcGroupOption: "unique_key" } });
  await settle();
  assert.match(page.html(), /data-pc-option="errorsOnly" checked/);
  assert.doesNotMatch(page.html(), /data-pc-group-option="unique_key" checked/);

  page.click({ dataset: { pcAction: "run" } });
  await settle();
  const posted = page.calls.find((call) => call.method === "POST");
  assert.deepEqual(posted?.body, {
    project_ids: ["P-1"],
    groups: ["business_rule", "foreign_key"],
    group_by_options: true,
    priority_only: true,
    errors_only: true,
    overwrite_existing: true,
  });
});

test("with no group or no project the run verb is not offered", async () => {
  const page = mountHost();
  await settle();
  page.change({ dataset: { pcGroupOption: "business_rule" } });
  page.change({ dataset: { pcGroupOption: "foreign_key" } });
  page.change({ dataset: { pcGroupOption: "unique_key" } });
  await settle();
  assert.match(/<button type="button" data-pc-action="run"[^>]*>/.exec(page.html())?.[0] ?? "", /disabled/);

  page.change({ dataset: { pcGroupOption: "business_rule" } });
  page.click({ dataset: { pcRemove: "P-1" } });
  await settle();
  assert.match(/<button type="button" data-pc-action="run"[^>]*>/.exec(page.html())?.[0] ?? "", /disabled/);
  assert.match(page.html(), /Select at least one project/);
});

test("the register tab lists stored runs and links the served document", async () => {
  const page = mountHost();
  await settle();
  page.click({ dataset: { pcTab: "runs" } });
  await settle();
  assert.match(page.html(), /data-pc-role="runs"/);
  assert.match(page.html(), /data-pc-open="pc-173989a85623"/);
  assert.match(page.html(), /<td>P-1<\/td>/);
  assert.match(page.html(), /href="\/api\/projects\/P-1\/p6\/project-checker\/runs\/pc-173989a85623\/report.html"/);
  assert.match(page.html(), /<code>50544991e051<\/code>/);

  page.click({ dataset: { pcOpen: RUN_ID } });
  await settle();
  assert.match(page.html(), /data-pc-tab="report" aria-selected="true"/);
  assert.match(page.html(), /data-pc-check="BR-07"/);
});

test("the open decisions are shown with both options and their costs", async () => {
  const page = mountHost();
  await settle();
  assert.match(page.html(), /data-pc-role="decisions"/);
  assert.match(page.html(), /report medium/);
  assert.match(page.html(), /about 70 lines plus a path review/);
  assert.match(page.html(), /no file appears in a Documents folder/);
  // The window states the Save Report To gap where a reader would look for the field.
  assert.match(page.html(), /Save Report To is an open decision/);
});

test("a refusal the router answers is named, not swallowed", async () => {
  const page = mountHost({ failure: "PROJECT_CHECKER_NOT_AUTHORIZED" });
  await settle();
  assert.match(page.html(), /data-pc-role="error">PROJECT_CHECKER_NOT_AUTHORIZED/);
  assert.doesNotMatch(page.html(), /data-pc-role="picker"/);
});

test("the Persian locale carries the window's own words and direction", async () => {
  const page = mountHost({ locale: "fa" });
  await settle();
  assert.match(page.html(), /dir="rtl"/);
  assert.match(page.html(), /بررسی پروژه/);
  assert.match(page.html(), /افزودن به فهرست/);
  assert.match(page.html(), /حذف از فهرست/);
  assert.match(page.html(), /گروه‌بندی بر پایهٔ گزینه‌ها/);
  assert.equal(projectCheckerGroupLabel("foreign_key", "fa"), "بررسی کلیدهای خارجی");
});

test("the selection follows the row's order and marks only what is chosen", () => {
  const parsed = {
    contract: PROJECT_CHECKER_API_VERSION,
    tenant_id: "T-1",
    project_id: "P-1",
    available_projects: [
      { project_id: "P-2", name: "Gate 3" },
      { project_id: "P-1", name: "RPS Plant" },
    ],
    defaults: rowDocument.defaults,
    last_run: null,
    runs_recorded: 0,
  } as never;
  assert.deepEqual(
    projectCheckerSelection(parsed, new Set(["P-1"])).map((project) => [project.project_id, project.selected]),
    [
      ["P-2", false],
      ["P-1", true],
    ]
  );
});
