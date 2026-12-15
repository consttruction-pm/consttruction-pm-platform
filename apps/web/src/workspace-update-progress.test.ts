/**
 * The Update Progress window, driven by the same documents the routes answer. What these tests
 * hold the dialog to is the wiring the owner asked for: the two scopes and the recalculate switch
 * come from the server's own row, a preview posts the identical body Apply will post, the first
 * click writes nothing, a run is followed by a re-read so the dialog never posts a revision it has
 * already spent, and a row the scope refused is drawn with its reason instead of arithmetic.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { UPDATE_PROGRESS_API_VERSION } from "./update-progress-api.js";
import {
  mountWorkspaceUpdateProgressPage,
  updateProgressChangedIds,
  updateProgressConfirmationLines,
  updateProgressPlanIsCurrent,
} from "./workspace-update-progress.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = "/api/projects/P-1/p6/update-progress";
const RUN_ID = "up-4c588fe095492106a5dc6630";
const PLAN_DIGEST = "695b910f9935d2a9cc2ccdf861f7e1a2a676ee9e8577a4c87933ad50a42159ba";
const RUN_DIGEST = "2b284ec2d6ba9a172ad2d6d769a364c68bfe2748978be2cb237d9fa6d798b3f8";

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const failure = (code: string, retryable = false): ApiResult<unknown> => ({
  ok: false,
  error: {
    code,
    retryable,
    message_key: `error.update_progress.${code.toLowerCase().replace(/^update_progress_/, "")}`,
    available_actions: [],
  },
});

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const scope = { tenant_id: "T-1", project_id: "P-1", project_revision: 7 };
const help = {
  dialog: 'Ch.14 "Update Progress dialog box", printed "Page 181 of 187" and "Page 182 of 187"',
  promise: 'Ch.6, printed "Page 18 of 18": "update the remaining units according to the new data date."',
  spotlight: 'Ch.6 Progress Spotlight, printed "Page 13 of 61"',
};
const totals = {
  changed: 2,
  days_moved: 16,
  actual_starts_written: 2,
  actual_finishes_written: 1,
  remaining_recomputed: 2,
  units_recomputed: 1,
  refused: 2,
};

/** Captured shape of an in-scope plan row, including the assignment the units line writes. */
const ROW_A100 = {
  activity_id: "A100",
  name: "activity A100",
  status: "Not Started",
  duration_type: "Fixed Units",
  percent_complete_type: "UNITS",
  in_scope: true,
  scope_reason: "requested",
  changed: true,
  treated_as_units: true,
  before: {
    actual_start: null,
    actual_finish: null,
    expected_finish: null,
    original_duration: 20,
    percent_complete: 40.0,
    planned_finish: null,
    remaining_duration: 10,
  },
  after: {
    actual_start: "2026-01-05",
    actual_finish: null,
    actual_duration: 15,
    expected_finish: null,
    original_duration: 20,
    percent_complete: 40.0,
    planned_finish: null,
    remaining_duration: 5,
  },
  formulas: [
    "actual_start_is_planned_start_when_earlier",
    "remaining_is_early_finish_minus_new_data_date",
    "actual_duration_is_original_minus_remaining",
  ],
  limitations: ["UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED"],
  ratio_basis: "RATIO_FROM_UNITS_PERCENT",
  ratio: "0.4",
  day_basis: "calendar_days",
  at_complete_units: "20",
  schedule_facts: {
    planned_start: "2026-01-05",
    early_finish: "2026-02-05",
    planned_finish: "2026-02-05",
    source: "published-schedule-facts",
  },
  assignments: [
    {
      assignment_id: "RA1",
      resource_id: "elec",
      actual_units: "0",
      remaining_units: "20",
      planned_units: "40",
      at_complete_units: "20",
      target_actual_units: "8",
      target_remaining_units: "12",
      formulas: ["actual_units_is_percent_complete_times_at_complete"],
    },
  ],
};

/** Captured shape of a refused row: `{}` where the arithmetic would have been. */
const ROW_A300 = {
  activity_id: "A300",
  name: "A300",
  status: "unknown",
  duration_type: "unknown",
  percent_complete_type: "unknown",
  in_scope: false,
  scope_reason: "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE",
  changed: false,
  treated_as_units: false,
  before: {},
  after: {},
  formulas: [],
  limitations: ["UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE"],
  ratio_basis: "RATIO_MISSING",
  ratio: null,
  day_basis: "not_applied",
  at_complete_units: null,
  schedule_facts: null,
  assignments: [],
};

const PLAN = {
  kind: "p6_update_progress_plan",
  contract: UPDATE_PROGRESS_API_VERSION,
  project_name: "Tower A",
  current_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  scope_basis: "activities whose planned start is on or before the new data date and whose early finish is on or after the current data date (CUBI has no spotlight curtain)",
  settings_revision: 1,
  counts: { considered: 4, in_scope: 2, changed: 2, refused: 2 },
  formula_names: ROW_A100.formulas,
  limitation_codes: ["UPDATE_PROGRESS_WORKING_DAY_CALENDAR_UNBOUND"],
  rows: [ROW_A100, ROW_A300],
  totals,
  writes: false,
  content_sha256: PLAN_DIGEST,
};

const RUN_SUMMARY = {
  run_id: RUN_ID,
  requested_at: "2026-02-01T09:00:00+00:00",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  previous_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  settings_revision: 2,
  considered_count: 4,
  changed_count: 2,
  refused_count: 2,
  content_sha256: RUN_DIGEST,
  actor_user_id: "u1",
};

const RECEIPT = {
  kind: "p6_update_progress_run",
  contract_version: UPDATE_PROGRESS_API_VERSION,
  run_id: RUN_ID,
  scope,
  actor_user_id: "u1",
  requested_at: "2026-02-01T09:00:00+00:00",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  previous_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  settings_revision: 2,
  updated_activity_ids: ["A100", "A200"],
  progress_event_ids: [],
  totals,
  plan: { ...PLAN, writes: undefined },
  content_sha256: RUN_DIGEST,
  help,
  applied: {
    activities_updated: 2,
    assignment_units_updated: 1,
    progress_events_recorded: 0,
    data_date_moved_to: "2026-01-31",
    settings_revision: 2,
  },
};

/** `GET …/runs/<id>`: the service's envelope stamped on the stored row, plus its re-derivation. */
const REGISTERED = {
  ...RECEIPT,
  applied: undefined,
  considered_count: 4,
  changed_count: 2,
  refused_count: 2,
  verified: true,
  recorded_at: "2026-02-01T09:00:00+00:00",
};

function rowDocument(overrides: Record<string, unknown> = {}) {
  return {
    kind: "p6_update_progress_row",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    scope,
    project_id: "P-1",
    project_name: "Tower A",
    current_data_date: "2026-01-15",
    settings_present: true,
    settings_revision: 1,
    activity_count: 4,
    last_run: null,
    scope_modes: [
      { value: "all_highlighted", label_en: "All of the highlighted activities" },
      { value: "selected", label_en: "Only the selected activities" },
    ],
    recalculate_modes: [
      { value: "by_duration_type", label_en: "Based on the activity duration type" },
      { value: "always", label_en: "Always recalculate (Fixed Units / Fixed Units & Time)" },
    ],
    help,
    ...overrides,
  };
}

const CATALOGUE = {
  kind: "p6_update_progress_catalogue",
  contract_version: UPDATE_PROGRESS_API_VERSION,
  scope_modes: ["all_highlighted", "selected"],
  recalculate_modes: ["by_duration_type", "always"],
  formulas: ROW_A100.formulas,
  limitations: PLAN.limitation_codes,
  duration_type_branches: {
    duration_driven: ["Fixed Duration & Units", "Fixed Duration & Units/Time"],
    units_driven: ["Fixed Units", "Fixed Units/Time"],
    always_recalculate: "every activity is treated as Fixed Units or Fixed Units/Time",
  },
  immutability: "update_progress_runs has no update and no delete; each Apply is its own row",
  not_implemented: ["Progress Spotlight curtain (CUBI has no spotlight display state"],
  help,
};

const COUNTS = { highlighted: 2, refused: 2, facts: 4, facts_source: "published-schedule-facts" };

type Call = { method: string; path: string; body?: Record<string, unknown> };

/**
 * A served preview of the window: a readable row, one plan, one run that spends the settings
 * revision, and a re-read that answers the moved data date afterwards.
 */
function fixtureTransport(overrides: { run?: ApiResult<unknown> } = {}): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  let applied = false;
  const send =
    (method: "GET" | "POST") =>
    async (path: string, body?: unknown) => {
      calls.push({ method, path, body: body as Record<string, unknown> });
      if (path.endsWith("/catalogue")) return ok(CATALOGUE);
      if (path.includes("/counts?")) {
        return ok(path.includes("2026-01-14")
          ? { error: "UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD", detail: {}, highlighted: 0, facts: 4 }
          : COUNTS);
      }
      if (path.endsWith("/plan")) return ok({ ...PLAN, ...(bodyAsPlanFields(body) ?? {}) });
      if (path.endsWith("/run")) {
        if (overrides.run !== undefined) return overrides.run;
        applied = true;
        return ok(RECEIPT);
      }
      if (/\/runs\?limit=/.test(path)) {
        return ok({
          kind: "p6_update_progress_run_list",
          contract_version: UPDATE_PROGRESS_API_VERSION,
          scope,
          count: 1,
          runs: [RUN_SUMMARY],
        });
      }
      const opened = /\/runs\/([^?]+)$/.exec(path);
      if (opened) return ok({ ...REGISTERED, run_id: opened[1] });
      return ok(applied
        ? rowDocument({ current_data_date: "2026-01-31", settings_revision: 2, last_run: RUN_SUMMARY })
        : rowDocument());
    };
  return {
    calls,
    transport: { get: send("GET"), post: send("POST") } as unknown as ApiTransport,
  };
}

/** The preview is answered for the controls it was asked about, so the body drives its own fields. */
function bodyAsPlanFields(body: unknown): Record<string, unknown> | null {
  if (typeof body !== "object" || body === null) return null;
  const sent = body as Record<string, unknown>;
  const fields: Record<string, unknown> = {};
  for (const key of ["new_data_date", "scope_mode", "recalculate_mode"]) {
    if (typeof sent[key] === "string") fields[key] = sent[key];
  }
  return fields;
}

type TargetSpec = {
  dataset?: Record<string, string | undefined>;
  matches?: string[];
  value?: string;
  checked?: boolean;
};

function mountHost(): { host: HTMLElement; click: (spec: TargetSpec) => void; change: (spec: TargetSpec) => void } {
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
        const key = selector === "[data-up-tab]" ? "upTab" : selector === "[data-up-action]" ? "upAction" : "";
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

/** The rendered opening tag of one toolbar button, so disabled state is read rather than guessed. */
function buttonTag(html: string, action: string): string {
  const match = new RegExp(`<button type="button" data-up-action="${action}"[^>]*>`).exec(html);
  assert.ok(match, `no ${action} button rendered`);
  return match[0];
}

function inputValue(html: string, attribute: string): string {
  const match = new RegExp(`<input[^>]*${attribute}[^>]*value="([^"]*)"`).exec(html)
    ?? new RegExp(`<input[^>]*value="([^"]*)"[^>]*${attribute}`).exec(html);
  assert.ok(match, `no input with ${attribute} rendered`);
  return match[1];
}

test("the confirmation names the date move, the four effects and the document being applied", () => {
  const lines = updateProgressConfirmationLines(PLAN as never, "Tower A");
  assert.equal(lines.length, 3);
  assert.match(lines[0], /^Tower A: 2026-01-15 -> 2026-01-31 \(2 of 4 activities, 16 days, revision 1\)$/);
  assert.match(lines[1], /actual starts 2 · actual finishes 1 · remaining recomputed 2 · units recomputed 1 · refused 2/);
  assert.equal(lines[2], `digest ${PLAN_DIGEST.slice(0, 16)}`);
});

test("a preview stops being applyable the moment the controls move away from it", () => {
  assert.equal(updateProgressPlanIsCurrent(PLAN as never, "2026-01-31", "all_highlighted", "by_duration_type"), true);
  assert.equal(updateProgressPlanIsCurrent(PLAN as never, "2026-02-28", "all_highlighted", "by_duration_type"), false);
  assert.equal(updateProgressPlanIsCurrent(PLAN as never, "2026-01-31", "selected", "by_duration_type"), false);
  assert.equal(updateProgressPlanIsCurrent(PLAN as never, "2026-01-31", "all_highlighted", "always"), false);
  assert.equal(updateProgressPlanIsCurrent(null, "2026-01-31", "all_highlighted", "by_duration_type"), false);
});

test("only a row the server said it changed counts as one the apply will touch", () => {
  assert.deepEqual(updateProgressChangedIds(PLAN as never), ["A100"]);
  assert.deepEqual(updateProgressChangedIds(null), []);
});

test("the window opens on the row the server read, with the labels the row carries", async () => {
  const stub = fixtureTransport();
  const { host } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: stub.transport, context, locale: "en", canRecord: true, projectName: "Tower A",
  });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/catalogue`), true);
  assert.equal(stub.calls[0].path, `${BASE}?project_name=Tower%20A`);
  assert.match(host.innerHTML, /Current Data Date: 2026-01-15 · 4 activities/);
  assert.match(host.innerHTML, /All of the highlighted activities/, "the radio label is the server's own");
  assert.match(host.innerHTML, /Based on the activity duration type/, "the switch label is the server's own");
  assert.equal(inputValue(host.innerHTML, "data-up-date"), "", "no New Data Date is invented for the user");
  assert.match(host.innerHTML, /data-can-apply="true"/);
  // Counts wait for a date: without one there is no window to count, and the field says so.
  assert.equal(host.innerHTML.includes("data-up-counts"), false);
});

test("typing a date reads the two counts and labels each radio with the number that owns it", async () => {
  const stub = fixtureTransport();
  const { host, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: stub.transport, context, locale: "en", canRecord: true, selectedActivityIds: ["A100", "A200"],
  });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/counts?new_data_date=2026-01-31`), true);
  assert.match(host.innerHTML, /2 in the window/, "the server's count belongs to Help's first radio");
  assert.match(host.innerHTML, /2 selected in the layout/, "the second radio counts the workspace selection");
  assert.match(buttonTag(host.innerHTML, "apply"), /disabled/, "a preview has to be open before Apply");
});

test("a date that does not move forward is shown, not swallowed by a blank table", async () => {
  const { host, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: fixtureTransport().transport, context, locale: "en", canRecord: true });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-14" });
  await settle();
  assert.match(host.innerHTML, /data-up-not-forward/, "Help Ch.6 step 2 asks for a later date");
  assert.match(host.innerHTML, /data-up-counts-error/, "and the counts read answers the same refusal");
  assert.match(host.innerHTML, /UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD/);
});

test("preview posts the row's revision and draws the plan it was answered with", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: stub.transport, context, locale: "en", canRecord: true, projectName: "Tower A",
  });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  const planned = stub.calls.find((call) => call.path.endsWith("/plan"));
  assert.ok(planned, "the preview is a POST");
  assert.deepEqual(planned.body, {
    new_data_date: "2026-01-31",
    scope_mode: "all_highlighted",
    recalculate_mode: "by_duration_type",
    expected_settings_revision: 1,
    project_name: "Tower A",
  });
  assert.match(host.innerHTML, /data-up-active-tab="plan"/);
  assert.match(host.innerHTML, /writes: no/, "the promise is shown as a promise");
  assert.match(host.innerHTML, /AS 2026-01-05 · AF — · rem 5 · act dur 15/, "after comes from the plan, not from here");
  assert.match(host.innerHTML, /rem 20 -> 12/, "the units line is the assignment the server named");
  assert.match(host.innerHTML, /<code>actual_start_is_planned_start_when_earlier<\/code>/);
  assert.match(host.innerHTML, /data-up-plan-row="A300" data-in-scope="false"/);
  assert.match(host.innerHTML, /UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE/, "the refused row is drawn with its reason");
  assert.match(host.innerHTML, /data-up-plan-digest>695b910f9935d2a9/);
});

test("the selected scope sends the layout's ids, and nothing selected never reaches the wire", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: stub.transport, context, locale: "en", canRecord: true, selectedActivityIds: ["A100"],
  });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  change({ matches: ["[data-up-scope-mode]"], value: "selected" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  const planned = stub.calls.find((call) => call.path.endsWith("/plan"));
  assert.deepEqual(planned?.body?.selected_activity_ids, ["A100"]);
  assert.equal(planned?.body?.scope_mode, "selected");

  const empty = mountHost();
  mountWorkspaceUpdateProgressPage(empty.host, {
    transport: fixtureTransport().transport, context, locale: "en", canRecord: true, selectedActivityIds: [],
  });
  await settle();
  empty.change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  empty.change({ matches: ["[data-up-scope-mode]"], value: "selected" });
  await settle();
  empty.click({ dataset: { upAction: "plan" } });
  await settle();
  assert.match(empty.host.innerHTML, /data-state="error"/);
  assert.match(empty.host.innerHTML, /No activities are selected in the layout/);
});

test("Apply confirms first, then writes once, then re-reads the row it spent a revision on", async () => {
  const stub = fixtureTransport();
  const applied: string[] = [];
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: stub.transport, context, locale: "en", canRecord: true, projectName: "Tower A", onApplied: () => applied.push("refresh"),
  });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  click({ dataset: { upAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /data-confirming="true"/);
  assert.match(host.innerHTML, /Confirm update progress/);
  assert.match(host.innerHTML, /Tower A: 2026-01-15 -&gt; 2026-01-31/);
  assert.equal(stub.calls.some((call) => call.path.endsWith("/run")), false, "the first click writes nothing");

  click({ dataset: { upAction: "apply" } });
  await settle();
  assert.deepEqual(stub.calls.filter((call) => call.path.endsWith("/run")).map((call) => call.path), [`${BASE}/run`]);
  assert.match(host.innerHTML, /data-up-receipt-id/, "the receipt the register banked is named");
  assert.match(host.innerHTML, /Progress applied: 2026-01-15 -&gt; 2026-01-31 \(2 activities, 1 unit rows\)/);
  assert.match(host.innerHTML, /data-state="ok"/);
  assert.deepEqual(applied, ["refresh"]);

  // The re-read is what keeps a second apply honest: the row now carries the spent revision.
  const rowReads = stub.calls.filter((call) => call.method === "GET" && call.path === `${BASE}?project_name=Tower%20A`);
  assert.equal(rowReads.length, 2, "the row is read at mount and again after the run");
  assert.match(host.innerHTML, /Current Data Date: 2026-01-31/, "the window shows the date the run moved it to");
  click({ dataset: { upAction: "cancel-confirm" } });
  await settle();
  assert.match(host.innerHTML, /data-confirming="false"/);
});

test("an apply without a current preview writes nothing and asks for a new preview", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: stub.transport, context, locale: "en", canRecord: true });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  change({ matches: ["[data-up-recalculate]"], value: "always" });
  await settle();
  click({ dataset: { upAction: "apply" } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path.endsWith("/run")), false, "the switch moved after the preview");
  assert.match(host.innerHTML, /preview it again|No preview is open/, "and the window says what it needs");
});

test("the switch and the scope control post the values the register answers, never a name of their own", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: stub.transport, context, locale: "en", canRecord: true });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  change({ matches: ["[data-up-recalculate]"], value: "always" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  const plans = stub.calls.filter((call) => call.path.endsWith("/plan"));
  assert.equal(plans.length, 2);
  assert.equal(plans[1]?.body?.recalculate_mode, "always", "Help's second switch reaches the wire as the value the row advertises");
  assert.equal(plans[1]?.body?.scope_mode, "all_highlighted");

  // The catalogue's sentence key is not a mode; the live register refused it with
  // UPDATE_PROGRESS_RECALCULATE_MODE_INVALID, so the window must never send it.
  change({ matches: ["[data-up-recalculate]"], value: "always_recalculate" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  const third = stub.calls.filter((call) => call.path.endsWith("/plan"))[2];
  assert.equal(third?.body?.recalculate_mode, "always", "an unknown value leaves the mode the register answered alone");
  assert.match(host.innerHTML, /data-up-recalculate/, "and the control is still on the page");
});

test("a refused write keeps its code and re-reads the row a stale revision was refused for", async () => {
  const stub = fixtureTransport({ run: failure("UPDATE_PROGRESS_SETTINGS_STALE") });
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: stub.transport, context, locale: "en", canRecord: true });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  click({ dataset: { upAction: "apply" } });
  await settle();
  click({ dataset: { upAction: "apply" } });
  await settle();
  assert.match(host.innerHTML, /Nothing was applied \(UPDATE_PROGRESS_SETTINGS_STALE\)/);
  assert.match(host.innerHTML, /data-state="error"/);
  assert.equal(stub.calls.filter((call) => call.method === "GET" && call.path === BASE).length, 2,
    "one at mount, one after the refusal the revision caused");
});

test("a profile without the box sees the plan and the register, never an apply", async () => {
  const stub = fixtureTransport();
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: stub.transport, context, locale: "en", canRecord: false });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  assert.match(buttonTag(host.innerHTML, "apply"), /disabled/);
  assert.match(host.innerHTML, /data-can-apply="false"/);
  assert.match(buttonTag(host.innerHTML, "apply"), /title="This profile cannot move the data date/);
  click({ dataset: { upAction: "apply" } });
  await settle();
  click({ dataset: { upAction: "apply" } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path.endsWith("/run")), false);
});

test("the register lists its own columns and opens a receipt as the document it stored", async () => {
  const stub = fixtureTransport();
  const { host, click } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: stub.transport, context, locale: "en", canRecord: true });
  await settle();
  click({ dataset: { upTab: "runs" } });
  await settle();
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/runs?limit=50`), true);
  assert.match(host.innerHTML, /1 runs for P-1/);
  assert.match(host.innerHTML, /data-up-run="up-4c588fe095492106a5dc6630"/);
  assert.match(host.innerHTML, /<td>4<\/td>\s*<td>2<\/td>\s*<td>2<\/td>/, "considered, changed and refused are the register's columns");
  assert.match(host.innerHTML, /update_progress_runs has no update and no delete/, "the immutability note is the catalogue's");
  click({ dataset: { upAction: "open-run", runId: RUN_ID } });
  await settle();
  assert.match(host.innerHTML, /data-up-receipt="up-4c588fe095492106a5dc6630" data-verified="true"/);
  assert.match(host.innerHTML, /Verified against its own digest: yes/);
  assert.match(host.innerHTML, /activities updated: A100, A200/);
  assert.match(host.innerHTML, /The counters the write answered are not stored/, "and the dialog says what it cannot show");
});

test("a row the transport refuses is named by its code instead of drawn empty", async () => {
  const calls: Call[] = [];
  const transport = {
    get: async (path: string) => {
      calls.push({ method: "GET", path });
      return path.endsWith("/catalogue") ? ok(CATALOGUE) : failure("MODULE_ACCESS_DENIED");
    },
    post: async () => ok(PLAN),
  } as unknown as ApiTransport;
  const { host } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport, context, locale: "en", canRecord: true });
  await settle();
  assert.match(host.innerHTML, /Update Progress could not be read \(MODULE_ACCESS_DENIED\)/);
  assert.match(host.innerHTML, /data-up-action="reload"/);
  assert.equal(host.innerHTML.includes("data-up-action=\"apply\""), false, "a window that cannot read cannot write");
});

test("the scope tab keeps Help's window sentence and CUBI's own limits visible", async () => {
  const { host, click, change } = mountHost();
  mountWorkspaceUpdateProgressPage(host, {
    transport: fixtureTransport().transport, context, locale: "en", canRecord: true,
  });
  await settle();
  change({ matches: ["[data-up-date]"], value: "2026-01-31" });
  await settle();
  click({ dataset: { upAction: "plan" } });
  await settle();
  click({ dataset: { upTab: "activities" } });
  await settle();
  assert.match(host.innerHTML, /data-up-scope-basis>activities whose planned start is on or before the new data date/);
  assert.match(host.innerHTML, /data-up-not-implemented>.*Progress Spotlight curtain/s);
  assert.match(host.innerHTML, /data-up-branches.*Fixed Duration &amp; Units/s, "the switch's branches are the catalogue's words");
  assert.match(host.innerHTML, /data-up-counts>Considered: 4 · In the window: 2 · Refused: 2 · Facts: 4 \(published-schedule-facts\)/);
});

test("a Persian locale translates the window's own chrome, not the server's codes", async () => {
  const { host } = mountHost();
  mountWorkspaceUpdateProgressPage(host, { transport: fixtureTransport().transport, context, locale: "fa", canRecord: true });
  await settle();
  assert.match(host.innerHTML, /به‌روزرسانی پیشرفت/);
  assert.match(host.innerHTML, /تاریخ دادهٔ کنونی: 2026-01-15/);
  assert.match(host.innerHTML, /UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE|Preview the plan|پیش‌نمایش/,
    "the empty-state hint is translated, so only server codes stay in English");
});
