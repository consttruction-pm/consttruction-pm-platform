/**
 * The Apply Actuals window, driven by the same document shapes the routes answer. The point of
 * these tests is the wiring the owner asked for: the grid reads the server's dates, the arrows
 * walk only the server's period ends, a plan and its apply post the identical body, and a run
 * is followed by a re-read so the dialog never posts a revision it already spent.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { ProjectSummary } from "./session-api.js";
import { APPLY_ACTUALS_API_VERSION } from "./apply-actuals-api.js";
import {
  applyActualsConfirmationLines,
  applyActualsTargets,
  mountWorkspaceApplyActualsPage,
  stepNewDataDate,
} from "./workspace-apply-actuals.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const RUN_ID = "aa-4384974f52ebda344a98e53e";
const DIGEST = "6884bf78c103b610cd3b2158f7194cffafbb9a122b6ba63da8e2c16f1aa7bcc5";

const projects: ProjectSummary[] = [
  { project_id: "P-2", tenant_id: "T-1", name: "Gate 3", revision: 2 },
  { project_id: "P-1", tenant_id: "T-1", name: "RPS Plant", revision: 7 },
];

const ns = (projectId: string) => `/api/projects/${projectId}/p6/apply-actuals`;
const help = { dialog: "G57535-02 Ch.14 'Apply Actuals dialog box', printed 'Page 12 of 187'" };

function rowDocument(projectId: string, overrides: Record<string, unknown> = {}) {
  const stamp = { tenant_id: "T-1", project_id: projectId, project_revision: 7 };
  return {
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_row",
    project_id: projectId,
    project_name: projectId === "P-1" ? "RPS Plant" : "Gate 3",
    project_name_source: "project_settings",
    current_data_date: "2026-10-31",
    planned_start: "2026-10-01",
    schedule_mode: "DATE_BASED",
    settings_present: true,
    settings_revision: 1,
    period_count: 3,
    period_candidates: ["2026-11-30", "2026-12-31"],
    recalculate_modes: [
      { value: "by_duration_type", label_en: "Based on activity duration type" },
      { value: "always", label_en: "Always recalculate (Fixed Units / Fixed Units & Time)" },
    ],
    data_date_modes: [
      { value: "per_project", label_en: "Each project uses its own new data date" },
      { value: "shared", label_en: "The same new data date for all projects" },
    ],
    last_run: null,
    scope: stamp,
    help,
    ...overrides,
  };
}

const activity = {
  activity_id: "A1",
  name: "Pour foundation",
  duration_type: "Fixed Units",
  formula: "remaining_is_remaining_units_over_units_per_time",
  progress_basis: "BASIS_ASSIGNMENT_UNITS",
  progress_ratio: "0.6",
  actual_duration_days: 22,
  remaining_duration: 4,
  remaining_units: "16",
  units_per_time: "4",
  window_actual_units: "16",
  window_actual_cost: "160",
  prior_actual_units: "8",
  window_period_ids: ["2026-11-01"],
  started: true,
  finished: false,
  changed: true,
  before: {
    actual_start: null,
    actual_finish: null,
    remaining_duration: 10,
    remaining_start: null,
    percent_complete: null,
    percent_complete_type: "DURATION",
    status: "Not Started",
    status_code: "Planned",
    duration_type: "Fixed Units",
    duration_value: "10",
  },
  after: {
    actual_start: "2026-11-01",
    actual_finish: null,
    remaining_duration: 4,
    remaining_start: "2026-12-01",
    percent_complete: null,
    percent_complete_type: "DURATION",
    status: "In Progress",
    status_code: "Started",
    duration_type: "Fixed Units",
    duration_value: "10",
  },
  limitations: ["PERCENT_COMPLETE_LEFT_AS_ENTERED"],
};

const totals = {
  // Deliberately unequal: the preview measured a plan whose window membership (0) was not the count
  // of rows the arithmetic rewrote (11) — `apply-actuals-socket-witness.txt` step 18. The client has
  // to show both without letting one read as the other.
  activities_in_window: 0,
  activities_changed: 2,
  activities_started: 1,
  activities_finished: 0,
  applied_actual_units: "16",
  applied_actual_cost: "160",
};

function planDocument(projectId: string, body: Record<string, string>) {
  return {
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_plan",
    writes: false,
    new_data_date: body.new_data_date,
    recalculate_mode: body.recalculate_mode,
    data_date_mode: body.data_date_mode,
    project: {
      project_id: projectId,
      project_name: projectId === "P-1" ? "RPS Plant" : "Gate 3",
      current_data_date: "2026-10-31",
      planned_start: "2026-10-01",
    },
    scope: { tenant_id: "T-1", project_id: projectId, project_revision: 7 },
    window: {
      period_ids: ["2026-11-01"],
      period_ids_applied_to: ["2026-11-01"],
      periods: [
        { period_id: "2026-11-01", name: "period 2026-11-01", start_date: "2026-11-01", end_date: "2026-11-30", status: "CLOSED" },
      ],
    },
    totals,
    activities: [activity],
    period_candidates: ["2026-11-30", "2026-12-31"],
    limitations: ["APPLY_ACTUALS_TIMESHEET_ANCHORS_ARE_PERIOD_ENDS"],
    help,
  };
}

const runSummary = {
  run_id: RUN_ID,
  actor_user_id: "witness",
  requested_at: "2026-12-01T09:00:03+00:00",
  previous_data_date: "2026-10-31",
  new_data_date: "2026-11-30",
  recalculate_mode: "by_duration_type",
  data_date_mode: "per_project",
  settings_revision: 2,
  content_sha256: DIGEST,
  activities_changed: 2,
  applied_actual_units: "16",
  applied_actual_cost: "160",
};

function receiptDocument(projectId: string, body: Record<string, string>) {
  return {
    ...planDocument(projectId, body),
    kind: "p6_apply_actuals_run",
    writes: undefined,
    run_id: `${RUN_ID}-${projectId}`,
    actor_user_id: "witness",
    requested_at: "2026-12-01T09:00:03+00:00",
    previous_data_date: "2026-10-31",
    new_data_date: body.new_data_date,
    settings_revision: 2,
    content_sha256: DIGEST,
    applied_period_ids: ["2026-11-01"],
    updated_activity_ids: ["A1", "A2"],
    applied: { data_date_moved_to: body.new_data_date, settings_revision: 2, activities_updated: 2 },
    plan: { ...planDocument(projectId, body), writes: true },
  };
}

const catalogueDocument = {
  contract_version: APPLY_ACTUALS_API_VERSION,
  kind: "p6_apply_actuals_catalogue",
  recalculate_modes: ["by_duration_type", "always"],
  data_date_modes: ["per_project", "shared"],
  progress_bases: ["BASIS_ASSIGNMENT_UNITS", "BASIS_PERCENT_COMPLETE"],
  limitations: ["APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND"],
  duration_type_branches: {
    units_driven: ["Fixed Units", "Fixed Units/Time"],
    duration_driven: ["Fixed Duration & Units"],
    always_recalculate: "every activity uses the units-driven branch",
  },
  immutability: "apply_actuals_runs has no update and no delete; a period is applied once, and a corrected run is a new run",
  help,
};

type Call = { method: string; path: string; body?: Record<string, string> };

/**
 * A served preview of the window: two readable projects, a run that spends a settings revision,
 * and a re-read that answers the moved data date afterwards.
 */
function fixtureTransport(): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const applied = new Set<string>();
  const send =
    (method: "GET" | "POST") =>
    async (path: string, body?: unknown) => {
      calls.push({ method, path, body: body as Record<string, string> });
      const projectId = /^\/api\/projects\/([^/]+)\/p6\/apply-actuals/.exec(path)?.[1] ?? "";
      if (path.endsWith("/catalogue")) return ok(catalogueDocument);
      if (path.endsWith("/plan")) return ok(planDocument(projectId, (body ?? {}) as Record<string, string>));
      if (path.endsWith("/run")) {
        applied.add(projectId);
        return ok(receiptDocument(projectId, (body ?? {}) as Record<string, string>));
      }
      if (/\/runs\?limit=/.test(path)) {
        return ok({
          contract_version: APPLY_ACTUALS_API_VERSION,
          kind: "p6_apply_actuals_run_list",
          count: 1,
          scope: { tenant_id: "T-1", project_id: projectId, project_revision: 7 },
          runs: [runSummary],
        });
      }
      const runMatch = /\/runs\/([^?]+)$/.exec(path);
      if (runMatch) {
        return ok({
          ...receiptDocument(projectId, {
            new_data_date: runSummary.new_data_date,
            recalculate_mode: "by_duration_type",
            data_date_mode: "per_project",
          }),
          run_id: runMatch[1],
        });
      }
      if (applied.has(projectId)) {
        // The run moved the data date and spent a revision; the row now says so.
        return ok(rowDocument(projectId, {
          current_data_date: runSummary.new_data_date,
          settings_revision: 2,
          period_candidates: ["2026-12-31"],
          last_run: runSummary,
        }));
      }
      return ok(rowDocument(projectId));
    };
  return {
    calls,
    transport: { get: send("GET"), post: send("POST") } as unknown as ApiTransport,
  };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

function mountHost(): {
  host: HTMLElement;
  click: (spec: TargetSpec) => void;
  change: (spec: TargetSpec) => void;
} {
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
  const fire = (type: string, spec: TargetSpec): void => {
    const dataset = spec.dataset ?? {};
    const element: Record<string, unknown> = {
      dataset,
      value: spec.value ?? "",
      checked: spec.checked ?? false,
      matches: (selector: string) => (spec.matches ?? []).includes(selector),
      closest: (selector: string) => {
        const key =
          selector === "[data-apply-tab]" ? "applyTab" : selector === "[data-apply-action]" ? "applyAction" : "";
        return key && dataset[key] !== undefined ? element : null;
      },
    };
    listeners.get(type)?.({ target: element } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (spec) => fire("click", spec),
    change: (spec) => fire("change", spec),
  };
}

type TargetSpec = {
  dataset?: Record<string, string | undefined>;
  matches?: string[];
  value?: string;
  checked?: boolean;
};

/** The rendered opening tag of one toolbar button, so disabled state is read, not guessed. */
function buttonTag(html: string, action: string): string {
  const match = new RegExp(`<button type="button" data-apply-action="${action}"[^>]*>`).exec(html);
  assert.ok(match, `no ${action} button rendered`);
  return match[0];
}

function valueOf(html: string, attribute: string): string {
  const match = new RegExp(`<input[^>]*${attribute}[^>]*value="([^"]*)"`).exec(html)
    ?? new RegExp(`<input[^>]*value="([^"]*)"[^>]*${attribute}`).exec(html);
  assert.ok(match, `no input with ${attribute} rendered`);
  return match[1];
}

test("the open project leads the grid and no project is listed twice", () => {
  assert.deepEqual(
    applyActualsTargets(context, [...projects, projects[1]]).map((project) => project.project_id),
    ["P-1", "P-2"],
  );
  assert.deepEqual(
    applyActualsTargets({ ...context, project_id: "P-X" }, projects).map((project) => project.project_id),
    ["P-2", "P-1"],
  );
});

test("the arrows walk only the period ends the row offered, and only forward of the data date", () => {
  const candidates = ["2026-10-31", "2026-11-30", "2026-12-31"];
  assert.equal(stepNewDataDate(candidates, "2026-10-31", null, 1), "2026-11-30");
  assert.equal(stepNewDataDate(candidates, "2026-10-31", "2026-11-30", 1), "2026-12-31");
  assert.equal(stepNewDataDate(candidates, "2026-10-31", "2026-12-31", 1), "2026-12-31", "no date past the last period end");
  assert.equal(stepNewDataDate(candidates, "2026-10-31", "2026-11-30", -1), "2026-11-30", "the data date itself is not a target");
  assert.equal(stepNewDataDate(candidates, "2026-10-31", "2026-09-15", 1), "2026-11-30", "a date no longer offered snaps forward");
  assert.equal(stepNewDataDate([], "2026-10-31", "2026-11-30", 1), null, "no periods means no step");
});

test("the confirmation names both dates before anything is written", () => {
  const states = [
    { project_id: "P-1", name: "RPS Plant", row: rowDocument("P-1") as never, errorCode: null },
    { project_id: "P-2", name: "Gate 3", row: null, errorCode: "APPLY_ACTUALS_RUN_NOT_FOUND" },
  ];
  assert.deepEqual(
    applyActualsConfirmationLines(states, new Set(["P-1", "P-2"]), { "P-1": "2026-11-30", "P-2": null }),
    ["P-1: 2026-10-31 -> 2026-11-30 (3 periods, revision 1)"],
  );
});

test("a viewer reads the dates over HTTP and is offered no write", async () => {
  const stub = fixtureTransport();
  const { host, click } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: false,
  });
  await settle();

  assert.match(host.innerHTML, /Current Data Date/);
  assert.match(host.innerHTML, /data-apply-row="P-1" data-active="true" data-candidates="2"/);
  assert.match(host.innerHTML, /<td>2026-10-31<\/td>\s*<td>2026-10-01<\/td>/);
  assert.match(host.innerHTML, /data-apply-select="P-1"[^>]*checked/);
  assert.match(host.innerHTML, /Engineering scope only/);
  assert.match(buttonTag(host.innerHTML, "apply"), /disabled/);
  // The measured gate answers POST /plan with the same privilege box as POST /run, so a
  // profile that cannot apply is not offered a preview it would only be refused.
  assert.match(buttonTag(host.innerHTML, "plan"), /disabled/);
  assert.match(buttonTag(host.innerHTML, "plan"), /Apply Actuals/);
  assert.match(host.innerHTML, /data-can-apply="false"/);
  assert.equal(stub.calls.filter((call) => call.method === "POST").length, 0, "opening the window writes nothing");
  assert.deepEqual(
    stub.calls.filter((call) => call.method === "GET").map((call) => call.path).sort(),
    [
      `${ns("P-1")}/catalogue`,
      `${ns("P-1")}?project_name=RPS%20Plant`,
      `${ns("P-2")}?project_name=Gate%203`,
    ].sort(),
  );

  // Reads stay open: the register of past runs is a GET, not a write.
  click({ dataset: { applyTab: "runs" } });
  await settle();
  assert.match(host.innerHTML, /data-apply-run="/);
  assert.match(host.innerHTML, /data-apply-runs-count[^>]*>1 runs for P-1/);
  assert.match(host.innerHTML, /<code>6884bf78c103b610<\/code>/);
  assert.equal(stub.calls.filter((call) => call.method === "POST").length, 0);
});

test("Plan posts the row's own revision and shows the server's rule, basis and gaps", async () => {
  const stub = fixtureTransport();
  const { host, click } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  click({ dataset: { applyAction: "plan" } });
  await settle();

  const posted = stub.calls.find((call) => call.path === `${ns("P-1")}/plan`);
  assert.deepEqual(posted?.body, {
    new_data_date: "2026-11-30",
    recalculate_mode: "by_duration_type",
    data_date_mode: "per_project",
    expected_settings_revision: 1,
  });
  assert.match(host.innerHTML, /data-apply-active-tab="plan"/);
  assert.match(host.innerHTML, /data-apply-plan-row="A1" data-changed="true"/);
  assert.match(host.innerHTML, /remaining_is_remaining_units_over_units_per_time/);
  assert.match(host.innerHTML, /BASIS_ASSIGNMENT_UNITS/);
  assert.match(host.innerHTML, /<code>PERCENT_COMPLETE_LEFT_AS_ENTERED<\/code>/);
  assert.match(host.innerHTML, /writes: no/);
  assert.match(host.innerHTML, /<td>10<\/td>\s*<td>4<\/td>/, "remaining before and after come from the plan");
  assert.match(host.innerHTML, /data-apply-plan-totals>rows with actuals in window: 0 · changed: 2/,
    "each count is labelled for what it measures, in the server's order");
  assert.doesNotMatch(host.innerHTML, /activities in window:/, "no bare label leaves the two counts interchangeable");
});

test("Apply confirms first, then runs once per selected project, then re-reads the row", async () => {
  const stub = fixtureTransport();
  const applied: string[] = [];
  const { host, click } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: true,
    onApplied: () => applied.push("refresh"),
  });
  await settle();

  click({ dataset: { applyAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /data-confirming="true"/);
  assert.match(host.innerHTML, /Confirm apply actuals/);
  assert.equal(stub.calls.some((call) => call.path.endsWith("/run")), false, "the first click writes nothing");

  click({ dataset: { applyAction: "apply" } });
  await settle();
  const runs = stub.calls.filter((call) => call.path.endsWith("/run"));
  assert.deepEqual(runs.map((call) => call.path), [`${ns("P-1")}/run`]);
  assert.match(host.innerHTML, /data-apply-receipts[^>]*>P-1: <code>aa-4384974f52ebda344a98e53e-P-1/);
  assert.match(host.innerHTML, /data-state="ok"/);
  assert.deepEqual(applied, ["refresh"]);

  // The re-read is what keeps a second apply honest: the row now carries the spent revision.
  const rowReads = stub.calls.filter(
    (call) => call.method === "GET" && call.path === `${ns("P-1")}?project_name=RPS%20Plant`,
  );
  assert.equal(rowReads.length, 2, "the row is read once at mount and once after the run");
  assert.match(host.innerHTML, /data-candidates="1"/, "the closed period is no longer offered");
  assert.match(host.innerHTML, /data-apply-row="P-1"[^>]*data-active="true"/);

  click({ dataset: { applyAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /data-confirming="true"/);
  click({ dataset: { applyAction: "cancel-confirm" } });
  await settle();
  assert.match(host.innerHTML, /data-confirming="false"/);
});

test("shared mode sends one date to every project, each with its own revision", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: true,
  });
  await settle();

  change({ matches: ["[data-apply-date-mode]"], value: "shared" });
  await settle();
  assert.equal(host.innerHTML.includes("data-apply-row-date"), false, "one date is edited, not one per row");
  assert.equal(host.innerHTML.includes("data-apply-unoffered-date"), false, "the seeded shared date is a real period end");
  change({ matches: ["[data-apply-date]"], value: "2026-11-30" });
  await settle();
  assert.match(host.innerHTML, /data-apply-row="P-2"[\s\S]*<td>2026-11-30/, "the shared date is what every row will be applied to");

  change({ dataset: { applySelect: "P-2" }, checked: true });
  await settle();
  assert.match(host.innerHTML, /data-apply-select="P-2"[^>]*checked/);

  click({ dataset: { applyAction: "apply" } });
  await settle();
  click({ dataset: { applyAction: "apply" } });
  await settle();
  const runs = stub.calls.filter((call) => call.path.endsWith("/run"));
  assert.deepEqual(
    runs.map((call) => `${call.path} ${call.body?.new_data_date}/${call.body?.expected_settings_revision}`),
    [
      `${ns("P-1")}/run 2026-11-30/1`,
      `${ns("P-2")}/run 2026-11-30/1`,
    ],
  );

  // A date outside every project's period table is shown, but named as unoffered.
  click({ dataset: { applyAction: "reload" } });
  await settle();
  change({ matches: ["[data-apply-date]"], value: "2027-06-30" });
  await settle();
  assert.match(host.innerHTML, /data-apply-unoffered-date/);
  assert.match(host.innerHTML, /data-apply-row-unoffered="P-1"/);
  assert.match(host.innerHTML, /The date is not one of this project&#39;s period ends/);
});

test("a refused project is named with its code instead of disappearing", async () => {
  const calls: Call[] = [];
  const transportStub = (() => {
    const send =
      (method: "GET" | "POST") =>
      async (path: string, body?: unknown) => {
        calls.push({ method, path, body: body as Record<string, string> });
        const projectId = /^\/api\/projects\/([^/]+)\/p6\/apply-actuals/.exec(path)?.[1] ?? "";
        if (path.endsWith("/catalogue")) return ok(catalogueDocument);
        if (path.endsWith("/run")) {
          return projectId === "P-2"
            ? {
              ok: false as const,
              error: {
                code: "APPLY_ACTUALS_PERIOD_ALREADY_APPLIED",
                retryable: false,
                message_key: "error.apply_actuals.period_already_applied",
                available_actions: [],
              },
            }
            : ok(receiptDocument(projectId, body as Record<string, string>));
        }
        if (path.endsWith("/plan")) return ok(planDocument(projectId, body as Record<string, string>));
        return ok(rowDocument(projectId, projectId === "P-2" ? { current_data_date: "2026-11-30" } : {}));
      };
    return { get: send("GET"), post: send("POST") } as unknown as ApiTransport;
  })();
  const { host, click, change } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: transportStub, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  change({ matches: ["[data-apply-date-mode]"], value: "shared" });
  change({ matches: ["[data-apply-date]"], value: "2026-11-30" });
  change({ dataset: { applySelect: "P-2" }, checked: true });
  await settle();
  click({ dataset: { applyAction: "apply" } });
  click({ dataset: { applyAction: "apply" } });
  await settle();

  assert.match(host.innerHTML, /data-state="warn"/);
  assert.match(host.innerHTML, /data-apply-receipts[^>]*>P-1: <code>/, "the applied project still reports its receipt");
  assert.match(host.innerHTML, /data-apply-row-refusal="P-2"[^>]*>last attempt refused: APPLY_ACTUALS_PERIOD_ALREADY_APPLIED/);
  assert.match(host.innerHTML, /Applied with refusals: P-1: 2026-10-31 -&gt; 2026-11-30; P-2 APPLY_ACTUALS_PERIOD_ALREADY_APPLIED/);
  // P-2 was refused, so its row was never re-read; P-1 was.
  assert.equal(
    calls.filter((call) => call.method === "POST" && call.path.endsWith("/run")).length,
    2,
    "both projects were asked, and the answer differs",
  );
});

test("the runs tab reads the register and opens a receipt by id", async () => {
  const stub = fixtureTransport();
  const { host, click } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "fa", canRecord: true,
  });
  await settle();

  assert.match(host.innerHTML, /ثبت عملکرد/);
  click({ dataset: { applyTab: "runs" } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${ns("P-1")}/runs?limit=50`), true);
  assert.match(host.innerHTML, /data-apply-run="/);
  assert.match(host.innerHTML, /<code>6884bf78c103b610<\/code>/, "the digest is shown short in the register");
  assert.match(host.innerHTML, /no update and no delete/, "the catalogue's own immutability sentence, not a paraphrase");

  click({ dataset: { applyAction: "open-run", runId: RUN_ID } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${ns("P-1")}/runs/${RUN_ID}`), true);
  assert.match(host.innerHTML, new RegExp(`data-apply-receipt="${RUN_ID}"`));
  assert.match(host.innerHTML, new RegExp(`data-apply-active-tab="runs"[^>]*data-apply-active="P-1"`));
});

test("a project whose row cannot be read is reported, not drawn as an empty grid", async () => {
  const { host } = mountHost();
  const broken = {
    get: async () => ({
      ok: false,
      error: {
        code: "PRIVILEGE_DENIED", retryable: false,
        message_key: "error.apply_actuals.privilege_denied", available_actions: [],
      },
    }),
    post: async () => ({ ok: true, data: catalogueDocument }),
  } as unknown as ApiTransport;
  mountWorkspaceApplyActualsPage(host, {
    transport: broken, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  assert.match(host.innerHTML, /role="alert"/);
  assert.match(host.innerHTML, /Apply Actuals could not be read \(PRIVILEGE_DENIED\)/);
});

test("a row that survives beside a broken one still shows its own dates", async () => {
  const { host } = mountHost();
  const mixed = {
    get: async (path: string) => {
      if (path.endsWith("/catalogue")) return ok(catalogueDocument);
      if (path.includes("/P-2/")) {
        return ok({ ...rowDocument("P-2"), contract_version: "p6-apply-actuals.v0" });
      }
      return ok(rowDocument("P-1"));
    },
    post: async () => ok(planDocument("P-1", { new_data_date: "2026-11-30", recalculate_mode: "always", data_date_mode: "per_project" })),
  } as unknown as ApiTransport;
  mountWorkspaceApplyActualsPage(host, {
    transport: mixed, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  assert.match(host.innerHTML, /data-apply-row="P-2" data-unreadable="true"/);
  assert.match(host.innerHTML, /P-2 · Gate 3: INVALID_APPLY_ACTUALS_RESPONSE/);
  assert.match(host.innerHTML, /data-apply-row="P-1" data-active="true"/);
});

test("a project with no period end forward of its data date is told so instead of getting a date input", async () => {
  const { host } = mountHost();
  const empty = {
    get: async (path: string) => {
      if (path.endsWith("/catalogue")) return ok(catalogueDocument);
      return ok(rowDocument("P-1", { current_data_date: "2026-12-31", period_candidates: [], period_count: 0 }));
    },
    post: async () => ok(planDocument("P-1", { new_data_date: "2026-11-30", recalculate_mode: "always", data_date_mode: "per_project" })),
  } as unknown as ApiTransport;
  mountWorkspaceApplyActualsPage(host, {
    transport: empty, context, projects: [projects[1]], locale: "en", canRecord: true,
  });
  await settle();
  assert.match(host.innerHTML, /data-apply-no-periods/);
  assert.match(
    host.innerHTML,
    /<button type="button" data-apply-action="step-date" data-step="-1" disabled/,
    "an arrow with nowhere to go is not offered",
  );
  // With no candidate there is no date to apply to, so the first click is refused locally.
  assert.match(host.innerHTML, /data-apply-date value=""/);
});

test("an apply with no date anywhere is refused before it reaches the wire", async () => {
  const calls: Call[] = [];
  const emptyTransport = {
    get: async (path: string) =>
      path.endsWith("/catalogue")
        ? ok(catalogueDocument)
        : ok(rowDocument("P-1", { current_data_date: "2026-12-31", period_candidates: [], period_count: 0 })),
    post: async (path: string, body?: unknown) => {
      calls.push({ method: "POST", path, body: body as Record<string, string> });
      return ok(receiptDocument("P-1", body as Record<string, string>));
    },
  } as unknown as ApiTransport;
  const { host, click } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: emptyTransport, context, projects: [projects[1]], locale: "en", canRecord: true,
  });
  await settle();
  click({ dataset: { applyAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /data-apply-notice[^>]*data-state="error"/);
  assert.match(host.innerHTML, /Nothing is selected with a new data date/);
  assert.match(host.innerHTML, /data-confirming="false"/);
  assert.deepEqual(calls, [], "no write is attempted with a date the server never offered");
});

/**
 * Witness run 50340718720 could not reach this shape: scenario 9 clears the selected project's own New Data Date
 * cell, which is Help's per-project column (G57535-02 Ch.14 "New Data Date", printed "Page 12 of 187"), and then
 * presses Apply. The test above refuses with nothing selected at all; the case the browser exercises is a project
 * that *is* selected and has deliberately lost its date. The module must still answer in words rather than arm the
 * confirmation, because an armed confirmation would post a date the operator erased.
 */
test("a selected project whose own date cell is cleared is refused in words, not armed", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  assert.match(host.innerHTML, /data-apply-row-date="P-1" value="2026-11-30"/, "the row starts with its own date");

  change({ dataset: { applyRowDate: "P-1" }, value: "" });
  await settle();
  assert.match(host.innerHTML, /data-apply-row-date="P-1" value=""/, "the cleared cell stays cleared, not repainted");
  assert.match(host.innerHTML, /data-confirming="false"/);

  click({ dataset: { applyAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /data-apply-notice[^>]*data-state="error"/);
  assert.match(host.innerHTML, /Nothing is selected with a new data date/);
  assert.match(host.innerHTML, /data-confirming="false"/, "a dateless selection must not arm the confirmation");
  assert.deepEqual(
    stub.calls.filter((call) => call.method === "POST"),
    [],
    "no write is attempted for a project whose date the operator cleared",
  );
});

/**
 * This unit's audit declares five places where CUBI's control is not Help's control, each cited to G57535-02
 * Ch.14 (printed "Page 12 of 187"). A declaration that only lives in a tsv row can drift away in silence, so the
 * same five ids are asserted here against real rendered markup, in both directions: every token a divergence says
 * *is* shipped must be painted, and every Help caption a divergence says is *not* shipped must be absent. D1's
 * behaviour half (arrows over the row's own period ends, and the no-periods ceiling) is already covered above by
 * "the arrows walk only the period ends the row offered" and "a project with no period end forward of its data
 * date is told so"; what nothing guarded was the caption set, which is what this test is for.
 */
test("the five declared Help divergences hold in both directions on the painted window", async () => {
  const declared: Array<{ id: string; requires: string[]; forbid: string[] }> = [
    {
      // Help: "click the arrows to browse for a new date according to timesheet end dates". CUBI steps over the
      // row's own period ends - timesheet end dates are timekeeper scope - and opens no Browse dialog.
      id: "D1",
      requires: [
        'data-apply-action="step-date"',
        'aria-label="Previous period end"',
        'aria-label="Next period end"',
        "data-apply-date",
      ],
      forbid: ["Browse"],
    },
    {
      // Help's column is "Project Planned Start date"; the header ships width-bounded as "Planned Start".
      id: "D2",
      requires: ["<th>Planned Start</th>", "<th>Project ID</th>", "<th>Current Data Date</th>"],
      forbid: ["Project Planned Start date"],
    },
    {
      // Help: "Project(s) to be updated" is a section of the dialog; here it is the Projects tab holding
      // data-apply-rows over the open-project list.
      id: "D3",
      requires: ['data-apply-tab="projects"', ">Projects<", "data-apply-projects", "data-apply-row="],
      forbid: ["Project(s) to be updated"],
    },
    {
      // Help: two choices for whose date is used; here a two-option select captioned "Data date", both of
      // Help's wordings kept as the option labels.
      id: "D4",
      requires: [
        ">Data date<",
        "data-apply-date-mode",
        "Each project uses its own new data date",
        "The same new data date for all projects",
      ],
      forbid: [],
    },
    {
      // Help: the two rules stand alone; here they sit under CUBI's group caption, both labels preserved.
      id: "D5",
      requires: [
        ">Use the following rules for recalculating progress<",
        "data-apply-mode",
        "Based on activity duration type",
        "Always recalculate",
      ],
      forbid: [],
    },
  ];
  assert.deepEqual(
    declared.map((entry) => entry.id),
    ["D1", "D2", "D3", "D4", "D5"],
    "the divergence census itself moved - a sixth control or a renamed id belongs in the audit before this test",
  );

  const stub = fixtureTransport();
  const { host } = mountHost();
  mountWorkspaceApplyActualsPage(host, {
    transport: stub.transport, context, projects, locale: "en", canRecord: true,
  });
  await settle();
  const html: string = host.innerHTML;

  const scan = (haystack: string, needles: string[]): string[] => needles.filter((needle) => !haystack.includes(needle));
  const missing: string[] = [];
  const violated: string[] = [];
  for (const entry of declared) {
    for (const needle of entry.requires) if (!html.includes(needle)) missing.push(`${entry.id}: ${needle}`);
    for (const needle of entry.forbid) if (html.includes(needle)) violated.push(`${entry.id}: ${needle}`);
  }

  // A scan that cannot fail certifies nothing (the CB-39 run-2 lesson, applied to a census instead of a counter).
  assert.deepEqual(
    scan(html, ['data-apply-action="not-a-real-control"']),
    ['data-apply-action="not-a-real-control"'],
    "the scan reports no missing token even for one that cannot exist, so it is not reading the markup",
  );
  assert.equal(scan(html, ["data-apply-toolbar"]).length, 0, "the scan calls a painted token missing, so the census would fail spuriously");
  assert.ok(
    declared.reduce((sum, entry) => sum + entry.requires.length, 0) >= 17,
    "the census carries too few required tokens to mean anything",
  );
  assert.ok(
    declared.reduce((sum, entry) => sum + entry.forbid.length, 0) >= 3,
    "the census carries no forbidden captions, so drift toward Help's wording would pass",
  );

  assert.deepEqual(missing, [], `declared divergences are not painted: ${missing.join(" | ")}`);
  assert.deepEqual(
    violated,
    [],
    `a caption this unit declares unshipped appeared in the markup, so the audit row and the module now disagree: ${violated.join(" | ")}`,
  );
});
