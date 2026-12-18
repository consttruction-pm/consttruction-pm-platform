/**
 * The Top Down Estimation window, driven through the same fake host the Apply Actuals dialog uses.
 *
 * These legs cover the wiring rather than the arithmetic: which reads one open performs, the exact
 * body a control change posts, that Apply answers a preview before it writes anything, that a
 * refusal is printed with the scopes it named, and that a blank weight box never becomes a zero.
 *
 * Every document the transport below answers has the shape tests/test_top_down_estimation_routes.py
 * measures; the figures are scaled to the estimate the dialog asked for, so an assertion about a
 * painted number is an assertion that the pane copied the server's own string — which is the
 * behaviour under test. The exact wire documents, unmodified, are pinned in
 * top-down-estimation-api.test.ts.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  TOP_DOWN_ESTIMATION_API_VERSION,
  mountWorkspaceTopDownEstimationPage,
  topDownEstimationPath,
} from "./workspace-top-down-estimation.js";

const CONTRACT = TOP_DOWN_ESTIMATION_API_VERSION;
const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = topDownEstimationPath(context);
const PRIVILEGE = "project.add_edit_activities_except_relationships";
const COST_HELP = "Ch.11: \"Top-down estimations do not affect project expenses.\" (printed \"Page 27 of 31\")";
const WEIGHT_HELP = "Ch.11: \"you must first assign estimation weights to WBS elements and activities\" (printed \"Page 27 of 31\")";

const WBS_ROWS = [
  {
    activities: 0, code: "1", is_root: true, name: "Project",
    parent_wbs_id: null, sequence_number: 1, wbs_id: "ROOT",
  },
  {
    activities: 3, code: "1.1", is_root: false, name: "Foundation",
    parent_wbs_id: "ROOT", sequence_number: 2, wbs_id: "W1",
  },
];

const RESOURCE_OPTIONS = [
  { name: "Concrete", resource_id: "conc", resource_type: "material", unit_of_measure: "m3" },
  { name: "Crew", resource_id: "crew", resource_type: "labor", unit_of_measure: null },
];

/** Ch.11's worked split: A1 takes 60 % of the adjusted units, A2 takes 40 %. */
const SHARES = [
  { activity_id: "A1", assignment_id: "RA1", status: "Not Started", weight: 60, before: 20 },
  { activity_id: "A2", assignment_id: "RA2", status: "In Progress", weight: 40, before: 10 },
];

const EXCLUDED_ROW = {
  activity_id: "A4",
  help: WEIGHT_HELP,
  reason: "zero_remaining_units",
  remaining_units: "0",
  status: "Not Started",
  wbs_id: "W1",
};

const CHARACTERISTICS = [
  "Data communications", "Distributed data processing", "Performance", "Heavy load configuration",
  "Transaction rate", "Expected volume of data", "Online data entry", "End-user efficiency",
  "Online update", "Complex processing", "Installation ease", "Operational ease", "Multiple sites",
  "Ease of maintenance",
];

const ELEMENT_TYPES: [string, string, Record<string, string>][] = [
  ["ILF", "Internal Logical File (ILF)", { average: "10", high: "15", low: "7" }],
  ["EIF", "External Interface File (EIF)", { average: "7", high: "10", low: "5" }],
  ["EI", "External Input (EI)", { average: "4", high: "6", low: "3" }],
  ["EO", "External Output (EO)", { average: "7", high: "15", low: "4" }],
  ["EQ", "External Inquiry (EQ)", { average: "4", high: "6", low: "3" }],
];

const catalogueDocument = {
  characteristics_basis: "Help v26 states the count and the 0-5 scale, printed \"Page 70 of 187\".",
  complexity_levels: ["low", "average", "high"],
  contract_version: CONTRACT,
  function_point_element_types: ELEMENT_TYPES.map(([key, label, weights]) => ({ key, label, weights })),
  locale: "en",
  methods: [
    { carries_details: false, key: "prior_experience", label_en: "Prior Experience", label_fa: "سابقه/تجربه پیشین" },
    { carries_details: true, key: "function_point", label_en: "Function Point", label_fa: "نقطه عملکرد" },
  ],
  resource_classes: [
    { key: "labor", label_en: "Estimate Labor", label_fa: "تخمین نیروی انسانی", resource_required: false },
    { key: "nonlabor", label_en: "Estimate Nonlabor", label_fa: "تخمین غیرنیروی انسانی", resource_required: false },
    { key: "material", label_en: "Material Resource", label_fa: "منبع مصالحه‌ای", resource_required: true },
  ],
  rules: {
    adjustment: "adjusted_units = estimated_units * (1 + adjustment_percent / 100)",
    distribution: "two-level proportional split (printed \"Page 29 of 31\")",
    expenses: "a top-down estimation writes no cost column (printed \"Page 27 of 31\")",
    privilege: PRIVILEGE,
  },
  system_characteristics: CHARACTERISTICS.map((characteristic) => ({
    characteristic,
    values: [0, 1, 2, 3, 4, 5].map((value) => ({ description: `Level ${value}.`, value })),
  })),
};

type WeightRow = { scope_id: string; scope_kind: string; weight: string };
type Call = { body?: Record<string, unknown>; method: string; path: string };

/**
 * The window's view of the routes: one mutable weight register, a plan that answers the estimate it
 * was given, and an apply that returns the receipt shape Ch.11's two procedures share.
 */
function fixtureServer(options: { planRefusal?: boolean } = {}): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  let weights: WeightRow[] = [
    { scope_id: "A1", scope_kind: "activity", weight: "60" },
    { scope_id: "A2", scope_kind: "activity", weight: "40" },
  ];
  const recorded = (kind: string): number => weights.filter((row) => row.scope_kind === kind).length;
  const listed = (kind: string, id: string): string | null =>
    weights.find((row) => row.scope_kind === kind && row.scope_id === id)?.weight ?? null;
  const stamped = (row: WeightRow) => ({
    ...row,
    scope_kind_label_en: row.scope_kind === "wbs" ? "WBS" : "Activity",
    scope_kind_label_fa: row.scope_kind === "wbs" ? "عنصر WBS" : "فعالیت",
    updated_at: "2026-12-18T18:53:19.897190+00:00",
  });

  const row = (query: string) => {
    const params = new URLSearchParams(query);
    const wbsId = params.get("wbs_id") ?? "W1";
    const resourceId = params.get("resource_id");
    const selected = WBS_ROWS.find((entry) => entry.wbs_id === wbsId) ?? WBS_ROWS[1];
    return {
      contract_version: CONTRACT,
      current_units: "30.00",
      eligible_activities: 2,
      methods: ["prior_experience", "function_point"],
      privilege: {
        key: PRIVILEGE,
        help: "Ch.11: \"you must have the \"Add/Edit Activities Except Relationships\" privilege\" (printed \"Page 29 of 31\")",
      },
      resource: resourceId === null ? null : RESOURCE_OPTIONS.find((e) => e.resource_id === resourceId) ?? null,
      resource_classes: ["labor", "nonlabor", "material"],
      resource_options: RESOURCE_OPTIONS,
      selected_wbs: {
        code: selected.code,
        elements_in_scope: 1,
        name: selected.name,
        total_activities: selected.activities,
        wbs_id: selected.wbs_id,
      },
      units_by_class: { labor: "30.00", material: "0.00", nonlabor: "0.00" },
      wbs_options: WBS_ROWS.map((entry) => ({ ...entry, weight: listed("wbs", entry.wbs_id) })),
      weights_recorded: { activity: recorded("activity"), wbs: recorded("wbs") },
    };
  };

  const quantize = (value: number): string => value.toFixed(2);

  /** The distribution the estimate describes, in the server's own formatting. */
  const distribution = (adjusted: string, stored: boolean) => {
    const total = Number(adjusted);
    const rows = SHARES.map((share) => ({
      activity_id: share.activity_id,
      assignment_id: share.assignment_id,
      assignment_split_basis: "remaining_units",
      cost_columns_unchanged: true,
      cost_written: false,
      estimated_weight: String(share.weight),
      planned_cost: "800",
      remaining_cost: "800",
      remaining_units_after: quantize((total * share.weight) / 100),
      remaining_units_before: String(share.before),
      remaining_units_source: "stored",
      remaining_units_stored: stored ? quantize((total * share.weight) / 100) : undefined,
      resource_class: "labor",
      resource_id: "crew",
      status: share.status,
      unit: null,
      wbs_estimated_weight: listed("wbs", "W1"),
      wbs_id: "W1",
    }));
    return {
      activities: 2,
      activity_totals: SHARES.map((share) => ({
        activity_id: share.activity_id,
        estimated_weight: String(share.weight),
        remaining_units_after: quantize((total * share.weight) / 100),
        remaining_units_before: String(share.before),
        wbs_id: "W1",
      })),
      contract_version: CONTRACT,
      cost_written: false,
      excluded: [EXCLUDED_ROW],
      rows,
      total_units: adjusted,
    };
  };

  /** The echo a plan or a receipt carries: the request read back, plus the adjusted figure. */
  const echo = (body: Record<string, unknown>) => {
    const percent = typeof body.adjustment_percent === "string" ? body.adjustment_percent : null;
    const units = String(body.units ?? "0");
    const adjusted = quantize(Number(units) * (percent === null ? 1 : 1 + Number(percent) / 100));
    return {
      adjusted_units: adjusted,
      adjustment_percent: percent,
      apply_adjustment: percent !== null,
      function_points: null,
      method: String(body.method ?? "prior_experience"),
      resource_class: String(body.resource_class ?? "labor"),
      resource_id: body.resource_id === undefined ? null : String(body.resource_id),
      units,
      wbs_id: String(body.wbs_id ?? ""),
    };
  };

  const refusal = (code: string, details: Record<string, unknown>): ApiResult<unknown> => ({
    ok: false,
    error: {
      code,
      details,
      message_key: `error.top_down_estimation.${code.toLowerCase()}`,
      retryable: false,
    },
  } as unknown as ApiResult<unknown>);

  const route = (method: "GET" | "POST" | "PUT" | "DELETE") =>
    async (path: string, body?: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ method, path, body: body as Record<string, unknown> });
      const suffix = path.slice(BASE.length);
      const head = suffix.split("?")[0];
      const query = suffix.includes("?") ? suffix.slice(suffix.indexOf("?") + 1) : "";
      const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
      if (method === "GET" && head === "") return ok(row(query));
      if (method === "GET" && head === "/catalogue") return ok(catalogueDocument);
      if (method === "GET" && head === "/weights") {
        return ok({
          contract_version: CONTRACT,
          help: WEIGHT_HELP,
          scope_kinds: ["wbs", "activity"],
          weights: weights.map((entry) => ({ ...stamped(entry), name: entry.scope_id })),
        });
      }
      if (method === "PUT" && head === "/weights") {
        const sent = ((body as { weights?: WeightRow[] }).weights ?? []).map((entry) => ({
          scope_id: entry.scope_id,
          scope_kind: entry.scope_kind,
          weight: entry.weight,
        }));
        weights = [...weights.filter((entry) => !sent.some((p) => p.scope_id === entry.scope_id)), ...sent];
        return ok({ contract_version: CONTRACT, updated: sent.length, weights: sent.map(stamped) });
      }
      if (method === "DELETE" && head === "/weights") {
        const params = new URLSearchParams(query);
        const scopeKind = params.get("scope_kind") ?? "";
        const scopeId = params.get("scope_id") ?? "";
        weights = weights.filter((entry) => !(entry.scope_kind === scopeKind && entry.scope_id === scopeId));
        return ok({ contract_version: CONTRACT, deleted: true, scope_id: scopeId, scope_kind: scopeKind });
      }
      if (method === "POST" && head === "/plan") {
        if (options.planRefusal === true) {
          return refusal("ESTIMATION_WEIGHT_MISSING", { help: WEIGHT_HELP, ids: ["A1", "A2"], level: "activity" });
        }
        const request = (body ?? {}) as Record<string, unknown>;
        const answer = echo(request);
        return ok({ contract_version: CONTRACT, estimate: answer, plan: distribution(answer.adjusted_units, false) });
      }
      if (method === "POST" && head === "/apply") {
        const request = (body ?? {}) as Record<string, unknown>;
        const answer = echo(request);
        return ok({
          ...distribution(answer.adjusted_units, true),
          activities_updated: SHARES.length,
          applied: true,
          applied_at: "2026-12-18T09:00:00+00:00",
          apply_count: 1,
          assignments_updated: SHARES.length,
          contract_version: CONTRACT,
          cost_help: COST_HELP,
          cost_written: false,
          estimate: answer,
          estimation_id: "td-70bec7a589f1e210b7418df7",
          from_history: false,
          name: "Top-down estimate",
        });
      }
      /** Ch.11's History row: the estimate the register stored, without its plan. */
      const stored = (id: string, name: string, applyCount: number) => ({
        adjusted_units: "100.00",
        adjustment: null,
        applied_at: applyCount > 0 ? "2026-12-18T09:30:00+00:00" : null,
        apply_count: applyCount,
        assumptions: applyCount > 0 ? "" : "Soil report only",
        cost_written: false,
        date: "2026-12-18T09:00:00+00:00",
        details: {},
        estimation_id: id,
        method: "prior_experience",
        method_label: "Prior Experience",
        name,
        notes: "",
        resource_class: "labor",
        resource_id: null,
        total_activities: 2,
        units: "100",
        wbs_id: "W1",
      });
      const savedId = "td-ad10a5b7d6a4fd580139b8df";
      const appliedId = "td-70bec7a589f1e210b7418df7";

      if (method === "GET" && head === "/history") {
        return ok({
          contract_version: CONTRACT,
          estimates: [stored(savedId, "Foundation estimate", 0), stored(appliedId, "Second", 1)],
          limit: 50,
          max_limit: 200,
        });
      }
      if (method === "GET" && /^\/td-[0-9a-f]+$/.test(head)) {
        return ok({
          ...stored(head.slice(1), head.slice(1) === appliedId ? "Second" : "Foundation estimate",
            head.slice(1) === appliedId ? 1 : 0),
          plan: distribution("100.00", false),
        });
      }
      if (method === "POST" && /^\/history\/td-[0-9a-f]+\/apply$/.test(head)) {
        const replayed = {
          adjusted_units: "100.00",
          adjustment_percent: null,
          apply_adjustment: false,
          function_points: null,
          method: "prior_experience",
          resource_class: "labor",
          resource_id: null,
          units: "100",
          wbs_id: "W1",
        };
        return ok({
          ...distribution("100.00", true),
          activities_updated: SHARES.length,
          applied: true,
          applied_at: "2026-12-18T10:00:00+00:00",
          apply_count: 1,
          assignments_updated: SHARES.length,
          contract_version: CONTRACT,
          cost_help: COST_HELP,
          cost_written: false,
          estimate: replayed,
          estimation_id: head.split("/")[2],
          from_history: true,
          name: "Foundation estimate",
        });
      }
      return refusal("METHOD_NOT_ALLOWED", { method });
    };

  return {
    calls,
    transport: {
      delete: route("DELETE"),
      get: route("GET"),
      post: route("POST"),
      put: route("PUT"),
    } as unknown as ApiTransport,
  };
}

type TargetSpec = {
  checked?: boolean;
  dataset?: Record<string, string | undefined>;
  matches?: string[];
  value?: string;
};

/**
 * The Estimation History dialog is a `<dialog>` the module creates itself, so the string-only page
 * host cannot reach it. This is the same minimal DOM the Tracking Layouts register drives: an
 * element stores its own attributes, keeps what was appended to it, and dispatches to its own
 * listeners.
 */
type FakeNode = {
  tagName: string;
  className: string;
  dataset: Record<string, string>;
  attrs: Record<string, string>;
  innerHTML: string;
  children: FakeNode[];
  parent: FakeNode | null;
  open: boolean;
  append: (...kids: FakeNode[]) => void;
  remove: () => void;
  addEventListener: (type: string, fn: (event: { target: unknown }) => void) => void;
  dispatch: (type: string, target: unknown) => void;
  querySelectorAll: (selector: string) => FakeNode[];
  querySelector: (selector: string) => FakeNode | null;
  showModal: () => void;
  close: () => void;
  setAttribute: (name: string, value: string) => void;
  getAttribute: (name: string) => string | null;
};

const camel = (attribute: string): string =>
  attribute.replace(/-([a-z0-9])/g, (_all, letter: string) => letter.toUpperCase());

const selectorKey = (selector: string): string => {
  // A selector names the attribute, a dataset names it without the data- prefix.
  const match = /\[(data-)?([\w-]+)(?:=.*?)?\]/.exec(selector);
  return match ? camel(match[2]) : "";
};

function fakeElement(tagName: string): FakeNode {
  const listeners = new Map<string, Array<(event: { target: unknown }) => void>>();
  const el: FakeNode = {
    tagName,
    className: "",
    dataset: {},
    attrs: {},
    innerHTML: "",
    children: [],
    parent: null,
    open: false,
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = el;
      el.children.push(kid);
    }),
    remove: () => {
      const index = el.parent ? el.parent.children.indexOf(el) : -1;
      if (index >= 0 && el.parent) el.parent.children.splice(index, 1);
    },
    addEventListener: (type, fn) => {
      const list = listeners.get(type) ?? [];
      list.push(fn);
      listeners.set(type, list);
    },
    dispatch: (type, target) => listeners.get(type)?.forEach((fn) => fn({ target })),
    querySelectorAll: (selector) => {
      const key = selectorKey(selector);
      const found: FakeNode[] = [];
      const walk = (node: FakeNode): void => {
        node.children.forEach((child) => {
          if (key !== "" && child.dataset[key] !== undefined) found.push(child);
          walk(child);
        });
      };
      walk(el);
      return found;
    },
    querySelector: (selector) => el.querySelectorAll(selector)[0] ?? null,
    showModal: () => {
      el.open = true;
    },
    close: () => {
      el.open = false;
    },
    setAttribute: (name, value) => {
      el.attrs[name] = value;
    },
    getAttribute: (name) => el.attrs[name] ?? null,
  };
  return el;
}

/** A click target: `closest` answers the dataset the dialog reads, the way a real subtree would. */
function fakeTarget(dataset: Record<string, string>): unknown {
  const node: Record<string, unknown> = {
    checked: false,
    dataset,
    value: "",
    closest: (selector: string) => (dataset[selectorKey(selector)] !== undefined ? node : null),
    matches: (selector: string) => dataset[selectorKey(selector)] !== undefined,
  };
  return node;
}

function mountHost(): {
  host: HTMLElement;
  click: (spec: TargetSpec) => void;
  change: (spec: TargetSpec) => void;
  dialogs: () => FakeNode[];
} {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    children: [] as FakeNode[],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: (selector: string) => {
      const key = selectorKey(selector);
      return host.children.filter((child) => child.dataset[key] !== undefined);
    },
    querySelector: (selector: string) => host.querySelectorAll(selector)[0] ?? null,
    contains: () => true,
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = host as unknown as FakeNode;
      host.children.push(kid);
    }),
    appendChild: () => undefined,
    remove: () => undefined,
  };
  (globalThis as { document?: unknown }).document = {
    createElement: (tag: string) => fakeElement(tag),
    body: fakeElement("body"),
  };
  const fire = (type: string, spec: TargetSpec): void => {
    const dataset = spec.dataset ?? {};
    const element: Record<string, unknown> = {
      checked: spec.checked ?? false,
      dataset,
      value: spec.value ?? "",
      matches: (selector: string) => (spec.matches ?? []).includes(selector),
      closest: (selector: string) => {
        const key = selector === "[data-td-tab]" ? "tdTab" : selector === "[data-td-action]" ? "tdAction" : "";
        return key !== "" && dataset[key] !== undefined ? element : null;
      },
    };
    listeners.get(type)?.({ target: element } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (spec) => fire("click", spec),
    change: (spec) => fire("change", spec),
    dialogs: () => host.children.filter((child) => child.dataset.tdHistoryDialog !== undefined),
  };
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

async function open(options: {
  canRecord?: boolean;
  planRefusal?: boolean;
  projectName?: string;
  onApplied?: () => void;
} = {}): Promise<{
  html: () => string;
  calls: Call[];
  click: (spec: TargetSpec) => void;
  change: (spec: TargetSpec) => void;
  history: {
    shown: () => boolean;
    paint: () => string;
    tap: (dataset: Record<string, string>) => Promise<void>;
  };
}> {
  const { transport, calls } = fixtureServer({ planRefusal: options.planRefusal });
  const mounted = mountHost();
  mountWorkspaceTopDownEstimationPage(mounted.host, {
    canRecord: options.canRecord ?? true,
    context,
    locale: "en-US",
    onApplied: options.onApplied,
    projectName: options.projectName ?? "RPS Plant",
    transport,
  });
  await settle();
  const dialog = (): FakeNode => {
    const found = mounted.dialogs()[0];
    assert.ok(found, "no Estimation History dialog was appended");
    return found;
  };
  return {
    calls,
    change: mounted.change,
    click: mounted.click,
    history: {
      paint: () => {
        const body = dialog().children[0];
        assert.ok(body, "the History dialog has no body");
        return body.innerHTML;
      },
      shown: () => mounted.dialogs().length > 0,
      tap: async (dataset) => {
        dialog().dispatch("click", fakeTarget(dataset));
        await settle();
      },
    },
    html: () => (mounted.host as unknown as { innerHTML: string }).innerHTML,
  };
}

/** The rendered opening tag of one footer button, so disabled state is read rather than guessed. */
function buttonTag(html: string, action: string): string {
  const match = new RegExp(`<button type="button" data-td-action="${action}"[^>]*>`).exec(html);
  assert.ok(match, `no ${action} button rendered`);
  return match[0];
}

function attribute(html: string, pattern: RegExp, name: string, label: string): string {
  const match = pattern.exec(html);
  assert.ok(match, `no ${label} painted`);
  const found = new RegExp(`${name}="([^"]*)"`).exec(match[0]);
  assert.ok(found, `${label} has no ${name}`);
  return found[1];
}

function textInside(html: string, pattern: RegExp, label: string): string {
  const match = pattern.exec(html);
  assert.ok(match, `no ${label} painted`);
  return match[1];
}

const notice = (html: string): { message: string; state: string } => {
  const match = /<p class="cp-calendar-notice" data-td-notice data-state="([a-z]+)" role="status">([\s\S]*?)<\/p>/.exec(html);
  assert.ok(match, "no notice painted");
  return { state: match[1], message: match[2].replace(/<[^>]*>/g, "") };
};

/** Types a value into one control the way a user leaves it, and lets the reads settle. */
async function typeInto(
  view: { html: () => string; change: (spec: TargetSpec) => void },
  spec: TargetSpec,
): Promise<void> {
  view.change(spec);
  await settle();
}

const UNITS = (value: string): TargetSpec => ({ matches: ["[data-td-units]"], value });
const ADJUSTMENT = (value: string): TargetSpec => ({ matches: ["[data-td-adjustment]"], value });
const WEIGHT = (kind: string, id: string, value: string): TargetSpec => ({
  dataset: { tdWeightId: id, tdWeightKind: kind },
  matches: ["[data-td-weight-input]"],
  value,
});

test("a reader sees the estimate and is offered no way to write it", async () => {
  const view = await open({ canRecord: false });
  const html = view.html();
  assert.equal(textInside(html, /<strong id="cp-top-down-heading"[^>]*>([^<]*)</, "heading"), "Top Down Estimation");
  assert.match(html, /<span data-td-contract>p6-top-down-estimation\.v1</);
  assert.equal(
    attribute(html, /<span data-td-privilege="[^"]*">/, "data-td-privilege", "privilege span"),
    PRIVILEGE,
  );
  assert.match(html, /data-td-methods>prior_experience, function_point</);
  assert.match(buttonTag(html, "apply"), /disabled/);
  assert.match(buttonTag(html, "save-as"), /disabled/);
  assert.match(buttonTag(html, "apply"), /title="Requires the privilege project\.add_edit_activities_except_relationships"/);
  assert.equal(view.calls.filter((call) => call.method === "POST" || call.method === "PUT" || call.method === "DELETE").length, 0);
});

test("opening reads the row and the catalogue, and plans nothing while a number is missing", async () => {
  const view = await open();
  assert.deepEqual(
    view.calls.map((call) => `${call.method} ${call.path}`),
    [`GET ${BASE}`, `GET ${BASE}/catalogue`],
  );
  const html = view.html();
  assert.match(html, /<input[^>]*data-td-units[^>]*value=""/);
  assert.match(buttonTag(html, "apply"), /disabled/);
  assert.equal(html.includes("data-td-plan-totals>"), false);
  assert.match(html, /<div class="cp-calendar-empty" data-td-plan>Finish the WBS/);
});

test("typing Estimated Units posts the body the controls describe and paints the plan", async () => {
  const view = await open();
  await typeInto(view, UNITS("100"));
  const planned = view.calls.filter((call) => call.path === `${BASE}/plan`);
  assert.deepEqual(planned.map((call) => call.body), [
    { method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1" },
  ]);
  const html = view.html();
  assert.equal(
    attribute(html, /<div class="cp-admin-body"[^>]*>/, "data-method", "body"),
    "prior_experience",
  );
  assert.equal(textInside(html, /data-td-adjusted>[^<]*<strong>([^<]*)</, "adjusted units"), "100.00");
  assert.match(html, /data-td-plan-totals>Total Units: 100\.00 · activities: 2 · assignments: 2 · not affected: 1 · cost written: no</);
  assert.equal(
    attribute(html, /<tr data-td-plan-row="RA1"[^>]*>/, "data-td-activity", "plan row"),
    "A1",
  );
  assert.match(html, /<tr data-td-plan-row="RA1"[\s\S]*?<td>20<\/td>\s*<td>60\.00<\/td>/);
  assert.match(html, /<tr data-td-excluded-row="A4" data-td-reason="zero_remaining_units">/);
  assert.match(html, /data-td-rule-expenses>a top-down estimation writes no cost column/);
  assert.match(buttonTag(html, "apply"), /^(?!.*disabled)/);
});

test("the adjustment is sent trimmed, so the pane answers its own preview", async () => {
  const view = await open();
  await typeInto(view, UNITS("100"));
  view.change({ checked: true, matches: ["[data-td-adjust]"] });
  await settle();
  assert.deepEqual(
    view.calls.filter((call) => call.path === `${BASE}/plan`).map((call) => call.body),
    [
      { method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1" },
      { method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1" },
    ],
    "unchecking clears the percent, so the second read is the unadjusted one",
  );
  await typeInto(view, ADJUSTMENT(" 50 "));
  const second = view.calls.filter((call) => call.path === `${BASE}/plan`).at(-1)?.body;
  assert.deepEqual(second, {
    adjustment_percent: "50",
    method: "prior_experience",
    resource_class: "labor",
    units: "100",
    wbs_id: "W1",
  });
  const html = view.html();
  assert.match(html, /data-td-adjusted>[^<]*<strong>150\.00</);
  assert.match(buttonTag(html, "apply"), /^(?!.*disabled)/);
});

test("moving a control retires the preview it answered before the next read finishes", async () => {
  const view = await open();
  await typeInto(view, UNITS("100"));
  assert.match(view.html(), /data-td-plan-totals>/);
  view.change(UNITS("200"));
  const stale = view.html();
  assert.equal(stale.includes("data-td-plan-totals>"), false, "the old distribution is still on screen");
  assert.match(stale, /data-td-planning>/);
  assert.match(buttonTag(stale, "apply"), /disabled/);
  await settle();
  assert.match(view.html(), /data-td-plan-totals>Total Units: 200\.00/);
});

test("the first Apply click only names what will be written", async () => {
  const view = await open();
  await typeInto(view, UNITS("100"));
  view.change({ checked: true, matches: ["[data-td-adjust]"] });
  await typeInto(view, ADJUSTMENT("50"));
  view.click({ dataset: { tdAction: "apply" } });
  await settle();
  const html = view.html();
  assert.equal(view.calls.filter((call) => call.path === `${BASE}/apply`).length, 0);
  const confirm = textInside(html, /<p class="cp-register-notice" data-td-confirm>([\s\S]*?)<\/p>/, "confirmation");
  assert.match(confirm, /RPS Plant: 1\.1 Foundation \(Prior Experience · labor\)/);
  assert.match(confirm, /Adjusted Units: 150\.00 · activities: 2 · assignments: 2 · not affected: 1/);
  assert.match(confirm, /Remaining units are rewritten for not-started and in-progress activities only/);
  assert.match(html, /data-td-action="apply"[^>]*>Apply — confirm Yes</);
  assert.match(html, /<button type="button" data-td-action="cancel-confirm">Cancel</);
});

test("the second click posts confirm=yes, paints the receipt, and tells the workspace once", async () => {
  let applied = 0;
  const view = await open({ onApplied: () => { applied += 1; } });
  await typeInto(view, UNITS("100"));
  view.click({ dataset: { tdAction: "apply" } });
  await settle();
  view.click({ dataset: { tdAction: "apply" } });
  await settle();
  const write = view.calls.filter((call) => call.path === `${BASE}/apply`);
  assert.deepEqual(write.map((call) => call.body), [
    { confirm: "yes", method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1" },
  ]);
  const html = view.html();
  assert.equal(notice(html).state, "ok", notice(html).message);
  assert.equal(
    attribute(html, /<div data-td-receipt="[^"]*"[^>]*>/, "data-td-receipt", "receipt"),
    "td-70bec7a589f1e210b7418df7",
  );
  assert.equal(
    attribute(html, /<div data-td-receipt="[^"]*"[^>]*>/, "data-from-history", "receipt"),
    "false",
    "a plain Apply says which procedure wrote",
  );
  assert.equal(textInside(html, /data-td-receipt-ids>([^<]*)</, "written ids"), "RA1, RA2");
  assert.match(html, /data-td-receipt-counts>Activities updated: 2 · Assignments updated: 2 · Total Units: 100\.00 · applied 1×</);
  assert.match(html, new RegExp(`data-td-notice data-state="ok"[^>]*>Applied: 2`));
  assert.equal(applied, 1);
  const after = view.calls.slice(view.calls.findIndex((call) => call.path === `${BASE}/apply`) + 1);
  assert.deepEqual(after.map((call) => `${call.method} ${call.path}`), [
    `GET ${BASE}?wbs_id=W1`,
    `POST ${BASE}/plan`,
  ], "an apply re-reads the row it just rewrote");
});

test("the Weights tab seeds from the register and never sends a blank box as zero", async () => {
  const view = await open();
  view.click({ dataset: { tdTab: "weights" } });
  await settle();
  const read = view.calls.at(-1);
  assert.deepEqual(
    { method: read?.method, path: read?.path },
    { method: "GET", path: `${BASE}/weights` },
  );
  let html = view.html();
  assert.match(html, /data-td-weights-counted>Recorded weights: WBS 0 · activities 2</);
  assert.match(html, /<tr data-td-weight-row="activity:A1">[\s\S]*?<input[^>]*value="60"/);
  assert.match(html, /data-td-weights-help>/);
  await typeInto(view, WEIGHT("activity", "A1", "  "));
  await typeInto(view, WEIGHT("wbs", "ROOT", "30"));
  view.click({ dataset: { tdAction: "store-weights" } });
  await settle();
  const written = view.calls.filter((call) => call.method === "PUT");
  assert.deepEqual(written.map((call) => (call.body ?? {}).weights), [
    [
      { scope_kind: "activity", scope_id: "A2", weight: "40" },
      { scope_kind: "wbs", scope_id: "ROOT", weight: "30" },
    ],
  ], "A1's cleared box is absent rather than zero, and the typed WBS weight is trimmed");
  assert.equal(JSON.stringify(written.map((call) => call.body)).includes("A1"), false);
  const putIndex = view.calls.findIndex((call) => call.method === "PUT");
  const followed = view.calls.slice(putIndex + 1).map((call) => `${call.method} ${call.path}`);
  assert.deepEqual(followed, [
    `GET ${BASE}/weights`,
    `GET ${BASE}?wbs_id=W1`,
  ], "storing weights re-reads the register and the row that counts it, and plans nothing while units are blank");
  html = view.html();
  assert.match(html, /data-td-weights-counted>Recorded weights: WBS 1 · activities 2</);
  assert.match(html, /<tr data-td-weight-row="activity:A1">[\s\S]*?<input[^>]*value="60"/);
  assert.match(html, /data-td-weight-row="wbs:ROOT">[\s\S]*?<input[^>]*value="30"/);
  assert.match(html, /data-td-notice data-state="ok"[^>]*>Stored: 2/);
});

test("a weight refusal names the scopes it refused instead of only its code", async () => {
  const view = await open({ planRefusal: true });
  await typeInto(view, UNITS("100"));
  const shown = notice(view.html());
  assert.equal(shown.state, "warn");
  assert.match(shown.message, /ESTIMATION_WEIGHT_MISSING/);
  assert.match(shown.message, /unweighted: A1, A2/);
  assert.match(shown.message, /activity/);
  assert.match(shown.message, /you must first assign estimation weights to WBS elements and activities/);
  assert.equal(view.html().includes("data-td-plan-totals>"), false);
  assert.match(buttonTag(view.html(), "apply"), /disabled/);
});

test("Remove deletes exactly the weight it was clicked on and re-reads the register", async () => {
  const view = await open();
  view.click({ dataset: { tdTab: "weights" } });
  await settle();
  const offered = (html: string): string[] =>
    [...html.matchAll(/data-td-action="forget-weight" data-td-weight-kind="([a-z]+)" data-td-weight-id="([^"]+)"/g)]
      .map((match) => `${match[1]} ${match[2]}`);
  assert.deepEqual(offered(view.html()), ["activity A1", "activity A2"]);
  view.click({ dataset: { tdAction: "forget-weight", tdWeightId: "A2", tdWeightKind: "activity" } });
  await settle();
  const deleted = view.calls.filter((call) => call.method === "DELETE");
  assert.deepEqual(deleted.map((call) => `${call.path} ${JSON.stringify(call.body)}`), [
    `${BASE}/weights?scope_kind=activity&scope_id=A2 {}`,
  ]);
  assert.deepEqual(offered(view.html()), ["activity A1"], "the removed row offers no second Remove");
  assert.match(view.html(), /data-td-notice data-state="ok"[^>]*>Removed weight: A2/);
  assert.match(view.html(), /data-td-weights-counted>Recorded weights: WBS 0 · activities 1</);
});

test("choosing a resource follows its class and re-reads the row scoped to it", async () => {
  const view = await open();
  view.click({ dataset: { tdAction: "browse-resource" } });
  await settle();
  assert.match(view.html(), /<table class="cp-admin-table" data-td-resource-browse>/);
  view.click({ dataset: { tdAction: "select-resource", tdResourceId: "conc" } });
  await settle();
  const reads = view.calls.filter((call) => call.method === "GET" && !call.path.includes("catalogue"));
  assert.deepEqual(reads.map((call) => call.path), [
    BASE,
    `${BASE}?wbs_id=W1&resource_id=conc`,
  ]);
  const html = view.html();
  assert.equal(
    attribute(html, /<div[^>]*data-td-body[^>]*data-resource="[^"]*"/, "data-class", "body"),
    "material",
  );
  assert.match(html, /data-td-material-note>/);
  assert.match(html, /<input[^>]*data-td-resource[^>]*value="Concrete"/);
});

// ---------------------------------------------------------------- Ch.11 ▸ Applying Saved Top-Down Estimations
//
// Help's fourth top-down procedure is three steps: "Choose Tools, Top Down Estimation",
// "Click History", "In the Estimation History dialog box, select the estimate you want to apply,
// then click Apply" (printed "Page 29 of 31"), with the same
// "Add/Edit Activities Except Relationships" privilege note. These legs drive that flow through the
// dialog the window mounts for it, so the entrance, the list, the selection and the two-click Apply
// are measured in the client rather than only in the loader and the route layers.

const SAVED = "td-ad10a5b7d6a4fd580139b8df";
const REPLAYED = "td-70bec7a589f1e210b7418df7";

const historyReads = (calls: Call[]): string[] =>
  calls.filter((call) => call.method === "GET" && /\/history(\?|\/)/.test(call.path))
    .map((call) => call.path.replace(BASE, ""));

test("History opens from the window and lists the stored estimates, newest selected", async () => {
  const view = await open();
  view.click({ dataset: { tdAction: "history" } });
  await settle();
  assert.equal(view.history.shown(), true, "Tools > Top Down Estimation does not reach History");
  const painted = view.history.paint();
  assert.match(painted, /data-td-history-heading>Estimation History</);
  assert.match(painted, /data-td-history-count>2 \/ 50</);
  assert.deepEqual(
    [...painted.matchAll(/<tr data-td-history-row="([^"]+)" data-td-selected="(true|false)"/g)]
      .map((match) => `${match[1]} ${match[2]}`),
    [`${SAVED} true`, `${REPLAYED} false`],
  );
  assert.deepEqual(historyReads(view.calls), ["/history?limit=50&wbs_id=W1"]);
  assert.deepEqual(
    view.calls.filter((call) => call.method !== "GET").map((call) => `${call.method} ${call.path}`),
    [],
    "opening the history list writes nothing",
  );
  assert.match(painted, /<dt>Total Activities<\/dt><dd>2</);
});

test("selecting an estimate in History re-reads that estimate and answers its own tabs", async () => {
  const view = await open();
  view.click({ dataset: { tdAction: "history" } });
  await settle();
  await view.history.tap({ tdHistoryAction: "open", tdEstimationId: REPLAYED });
  const painted = view.history.paint();
  assert.deepEqual(
    view.calls.filter((call) => call.path.includes(REPLAYED)).map((call) => `${call.method} ${call.path.replace(BASE, "")}`),
    [`GET /${REPLAYED}`],
  );
  assert.deepEqual(
    [...painted.matchAll(/<tr data-td-history-row="([^"]+)" data-td-selected="(true|false)"/g)]
      .map((match) => `${match[1]} ${match[2]}`),
    [`${SAVED} false`, `${REPLAYED} true`],
    "the row the user picked is the row Apply will replay",
  );
  assert.match(painted, /data-td-history-general>[\s\S]*?<dt>Applied<\/dt><dd>1× · 2026-12-18T09:30:00\+00:00<\/dd>/);
  await view.history.tap({ tdHistoryTab: "detail" });
  assert.match(
    view.history.paint(),
    /data-td-history-detail>[\s\S]*?<dt>Adjusted Units<\/dt><dd>100\.00<\/dd>[\s\S]*?<\/dl>[\s\S]*data-td-history-fp-empty/,
    "a Prior Experience estimate says the function-point section is blank for it",
  );
});

test("History Apply asks once, then replays the stored estimate and tells the workspace", async () => {
  let applied = 0;
  const view = await open({ onApplied: () => { applied += 1; } });
  view.click({ dataset: { tdAction: "history" } });
  await settle();
  await view.history.tap({ tdHistoryAction: "apply" });
  let painted = view.history.paint();
  assert.match(painted, /data-td-history-confirm>Apply rewrites the remaining units/);
  assert.match(painted, /data-td-history-apply[^>]*>Apply — confirm Yes</);
  assert.deepEqual(
    view.calls.filter((call) => call.method === "POST").map((call) => call.path),
    [],
    "the first click names the write instead of performing it",
  );
  await view.history.tap({ tdHistoryAction: "apply" });
  await settle();
  painted = view.history.paint();
  assert.deepEqual(
    view.calls.filter((call) => call.method === "POST").map((call) => `${call.path} ${JSON.stringify(call.body)}`),
    [`${BASE}/history/${SAVED}/apply {"confirm":"yes"}`],
  );
  assert.match(painted, /data-td-history-receipt">Assignments updated: 2 · Total Units: 100\.00</);
  assert.match(painted, /data-td-history-notice data-state="ok">Applied: 2</);
  assert.equal(applied, 1, "the workspace is told about the write exactly once");
  // The window answers the write by clearing itself: the receipt it painted belongs to the dialog,
  // so the pane must not keep a plan alive that could be applied a second time by accident.
  const page = view.html();
  assert.equal(page.includes("data-td-receipt="), false, "the window kept a stale receipt after History wrote");
  assert.match(page, /<button type="button" data-td-action="apply"[^>]*disabled/);
  assert.deepEqual(
    view.calls.filter((call) => call.path.includes("/history"))
      .map((call) => `${call.method} ${call.path.replace(BASE, "")}`),
    ["GET /history?limit=50&wbs_id=W1", `POST /history/${SAVED}/apply`, "GET /history?limit=50&wbs_id=W1"],
    "the list is re-read after the write, so the Applied column is the server's count",
  );
});

test("a reader opens History but is offered no Apply", async () => {
  const view = await open({ canRecord: false });
  view.click({ dataset: { tdAction: "history" } });
  await settle();
  const painted = view.history.paint();
  assert.match(painted, /data-td-history-list/);
  const tag = /<button type="button" data-td-history-action="apply"[^>]*>/.exec(painted);
  assert.ok(tag, "no Apply rendered in the History dialog");
  assert.match(tag[0], /disabled/);
  assert.deepEqual(
    view.calls.filter((call) => call.method !== "GET").map((call) => call.path),
    [],
  );
});
