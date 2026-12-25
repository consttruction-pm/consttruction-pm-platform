/**
 * The Global Change register window, exercised against the bodies the deployed register
 * actually answered with.
 *
 * The payloads below are not invented: they are the responses recorded by
 * `docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-live-witness.py`
 * over a real WSGI round trip against `construction_pm.preview.runtime.open_preview_runtime`
 * (see `global-change-definition-live-witness.txt`, steps 0b-9). The catalogue is the served
 * one with the field list shortened to the fields these tests touch; every retained entry is
 * verbatim. `workspace-comparisons.test.ts` is the precedent for the hand-rolled host: the
 * window renders HTML strings and reads clicks back off `dataset`, so a host object with
 * `innerHTML` plus a listener map is enough to drive it.
 *
 * What these tests hold the window to:
 *   - the reads it is allowed to make, and only those (the list route has no search parameter);
 *   - the two revisions that share one field name (specification revision vs project revision);
 *   - the ordered drive: preview before apply, the plan's own token and idempotency key, and a
 *     sequence that stops dead at the first refusal (chunk 442 + GLOBAL_CHANGE_NO_MATCHES);
 *   - the `/run-record` report at the end, which is the register's link to the runs it caused.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  asciiReportText,
  GLOBAL_CHANGE_REPORT_FILE_SUFFIX,
  buildDefinitionInput,
  clampDefinitionLimit,
  cloneStatementDraft,
  driveStepApply,
  driveStepBody,
  enumValuesForField,
  filterDefinitions,
  filterableFields,
  mountWorkspaceGlobalChangesPage,
  operatorsForField,
  parseEditorValue,
  parseSpecificationFile,
  pasteStatementDraft,
  previewReportText,
  reportFileName,
  safeSpecFileName,
  selectionInPreviewOrder,
  specificationFile,
  suggestCopyName,
  validateDefinitionInput,
  assignableFields,
} from "./workspace-global-changes.js";
import type { GlobalChangeCatalogue, GlobalChangePlannedStep } from "./global-change-api.js";
import { definitionDocument as wireDocument, parseDefinition } from "./global-change-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "preview-rps-01", revision: 7 };
const REGISTER = "/api/projects/preview-rps-01/p6/global-change-definitions";
const ENGINE = "/api/projects/preview-rps-01/p6/global-changes";
const DEFINITION_ID = "gcd-64dc2e0ee6af23bf";
const PLAN_ID = "gcp-47d0283992e2fac7";
const DIGEST_ONE = "4930b5298d69e988dddea66c1ff189704207990a8dc95bb7ce52169eb805594e";
const DIGEST_TWO = "671e28ffc04a09cd00ac32095cc2311317b44b4ddd9b094d8001b38fd6137776";

/** Served catalogue, field list trimmed to the entries these tests read. */
const catalogue = {
  contract_version: "p6-global-change-definitions.v1",
  kind: "global_change_definitions_catalogue",
  subjects: ["activities"],
  subjects_named_in_help: ["activities", "activity-resource-assignments", "project-expenses"],
  default_available_to: "current-user",
  available_to: ["current-user", "all-users", "another-user"],
  max_statements: 20,
  max_name_chars: 64,
  assignment_fields: ["duration_value", "percent_complete", "short_name", "status"],
  enum_backed_fields: ["status"],
  not_supported: {
    text_concatenation: 'the "&" concatenation operator of chunk 443 has no v1 operator',
    else_assignments: "p6-global-change-api.v1 carries one action per statement",
    functions: ["SubString", "RightString", "LeftString", "DayOfWeek"],
    blank_field_search: 'chunk 442\'s " " operand; a literal empty string is expressible',
    // Served verbatim from the pre-CB-66c register and left here on purpose: CB-68 retired this
    // ceiling, and the window must not paint a claim an older register still sends.
    row_selection_in_apply: "chunk 443 selects preview rows; v1 apply is all-or-nothing",
  },
  fields: [
    {
      name: "activity_id", kind: "text", filterable: true, assignable: false,
      filter_operators: ["equals", "in", "not_equals", "not_in"], assignment_operators: ["set"], enum_values: null,
    },
    {
      name: "duration_value", kind: "decimal", filterable: true, assignable: true,
      filter_operators: ["equals", "greater_or_equal", "greater_than", "less_or_equal", "less_than", "not_equals"],
      assignment_operators: ["add", "set", "subtract"], enum_values: null,
    },
    {
      name: "percent_complete", kind: "decimal", filterable: true, assignable: true,
      filter_operators: ["equals", "greater_or_equal", "greater_than", "less_or_equal", "less_than", "not_equals"],
      assignment_operators: ["add", "set", "subtract"], enum_values: null,
    },
    {
      name: "record_revision", kind: "integer", filterable: true, assignable: false,
      filter_operators: ["equals", "greater_or_equal", "greater_than", "less_or_equal", "less_than", "not_equals"],
      assignment_operators: ["add", "set", "subtract"], enum_values: null,
    },
    {
      // CB-66c: the served text field the Replace row needs. Verbatim from the catalogue the
      // definitions route builds - src/construction_pm/global_change_definition_api.py:168-179 sorts the
      // operator sets, which is why `replace_text` comes FIRST for a text kind and why picking a text
      // field in the window lands the row on the pair operator.
      name: "short_name", kind: "text", filterable: true, assignable: true,
      filter_operators: ["contains", "equals", "in", "not_contains", "not_equals", "not_in"],
      assignment_operators: ["replace_text", "set"], enum_values: null,
    },
    {
      name: "status", kind: "enum", filterable: true, assignable: true,
      filter_operators: ["equals", "in", "not_equals", "not_in"], assignment_operators: ["set"],
      enum_values: ["Completed", "In Progress", "Not Started"],
    },
  ],
} as unknown as GlobalChangeCatalogue;

const definitionRow = {
  definition_id: DEFINITION_ID,
  name: "Witness drive",
  subject: "activities",
  revision: 1,
  available_to: "current-user",
  statement_count: 2,
  updated_at: "2026-12-08T12:48:41.465805+00:00",
  updated_by: "preview-admin",
  owned: true,
};

/** The document the register returned for the two-statement specification, verbatim. */
const definitionDocument = {
  available_to: "current-user",
  can_edit: true,
  contract_version: "p6-global-change-definitions.v1",
  created_at: "2026-12-08T12:48:41.465805+00:00",
  created_by: "preview-admin",
  definition_id: DEFINITION_ID,
  kind: "global_change_definition",
  name: "Witness drive",
  revision: 1,
  shared_with: null,
  statement_count: 2,
  statements: [
    {
      action: { assignments: [{ field: "duration_value", operator: "add", value: "2" }], kind: "assign" },
      digest: DIGEST_ONE,
      filter: { conditions: [{ field: "activity_id", operator: "equals", value: "A140" }], match: "all" },
      position: 0,
      subject: "activities",
    },
    {
      action: { assignments: [{ field: "percent_complete", operator: "set", value: "50" }], kind: "assign" },
      digest: DIGEST_TWO,
      filter: {
        conditions: [
          { field: "activity_id", operator: "equals", value: "A140" },
          { field: "duration_value", operator: "equals", value: "12" },
        ],
        match: "all",
      },
      position: 1,
      subject: "activities",
    },
  ],
  subject: "activities",
  updated_at: "2026-12-08T12:48:41.465805+00:00",
  updated_by: "preview-admin",
};

const runPlanDocument = {
  contract_version: "p6-global-change-definitions.v1",
  kind: "global_change_definition_run_plan",
  plan_id: PLAN_ID,
  project_id: "preview-rps-01",
  project_scoped: true,
  expected_revision: 7,
  preview_limit: 100,
  definition: {
    available_to: "current-user",
    definition_id: DEFINITION_ID,
    name: "Witness drive",
    owned: true,
    revision: 1,
    statement_count: 2,
    subject: "activities",
    updated_at: "2026-12-08T12:48:41.465805+00:00",
    updated_by: "preview-admin",
  },
  caveats: ["applies one statement at a time; the v1 contract has no whole-program transaction"],
  statements: [
    {
      position: 0,
      digest: DIGEST_ONE,
      preview: {
        method: "POST",
        path: `${ENGINE}/preview`,
        body: {
          contract_version: "p6-global-change-api.v1",
          subject: "activities",
          expected_revision: 7,
          preview_limit: 100,
          filter: { match: "all", conditions: [{ field: "activity_id", operator: "equals", value: "A140" }] },
          action: { kind: "assign", assignments: [{ field: "duration_value", operator: "add", value: "2" }] },
        },
      },
      apply: {
        method: "POST",
        path: ENGINE,
        body: {
          contract_version: "p6-global-change-api.v1",
          kind: "global_change_apply",
          preview_token: "<from the preview response>",
          idempotency_key: `${PLAN_ID}:0`,
        },
      },
    },
    {
      position: 1,
      digest: DIGEST_TWO,
      preview: {
        method: "POST",
        path: `${ENGINE}/preview`,
        body: {
          contract_version: "p6-global-change-api.v1",
          subject: "activities",
          expected_revision: 7,
          preview_limit: 100,
          filter: {
            match: "all",
            conditions: [
              { field: "activity_id", operator: "equals", value: "A140" },
              { field: "duration_value", operator: "equals", value: "12" },
            ],
          },
          action: { kind: "assign", assignments: [{ field: "percent_complete", operator: "set", value: "50" }] },
        },
      },
      apply: {
        method: "POST",
        path: ENGINE,
        body: {
          contract_version: "p6-global-change-api.v1",
          kind: "global_change_apply",
          preview_token: "<from the preview response>",
          idempotency_key: `${PLAN_ID}:1`,
        },
      },
    },
  ],
};

const previewOne = {
  affected_count: 1,
  contract_version: "p6-global-change-api.v1",
  expires_at: "2026-12-08T13:03:41.488086+00:00",
  kind: "global_change_preview",
  matched_count: 1,
  preview_token: "saLFHsoJcqN0sg-MkTRRUgl_L6BBw8Nu",
  project_revision: 7,
  rows: [{
    activity_id: "A140",
    after: { duration_value: "12" },
    before: { duration_value: "10" },
    label: "Piling and foundations",
    record_revision: 1,
  }],
  run_id: null,
  truncated: false,
  unchanged_count: 0,
  unsupported: [],
};

const previewTwo = {
  ...previewOne,
  preview_token: "Ml96DiKJMxsT1ezY3Puz5bqVX62otbNa",
  expires_at: "2026-12-08T13:03:41.526283+00:00",
  rows: [{
    activity_id: "A140",
    after: { percent_complete: "50" },
    before: { percent_complete: null },
    label: "Piling and foundations",
    record_revision: 2,
  }],
};

const runOne = {
  actor: "preview-admin",
  affected_count: 1,
  applied_at: "2026-12-08T12:48:41.498127+00:00",
  contract_version: "p6-global-change-api.v1",
  entries: [{
    activity_id: "A140",
    after: { duration_value: "12" },
    before: { duration_value: "10" },
    new_record_revision: 2,
    previous_record_revision: 1,
  }],
  kind: "global_change_run",
  matched_count: 1,
  plan_sha256: "60cd6e5f02de8d3b2cbbfce28898004b09a4e2fd04b42b4a69b6eb4e2ff9917d",
  project_revision_after: 7,
  project_revision_before: 7,
  run_id: "GCH-1",
  status: "applied",
  unchanged_count: 0,
};

// `percent_complete` comes back as "50.0" because the store keeps it as a float -- the
// exact typing the live witness found and the engine fix in global_change_api.py settled.
const runTwo = {
  ...runOne,
  applied_at: "2026-12-08T12:48:41.536326+00:00",
  entries: [{
    activity_id: "A140",
    after: { percent_complete: "50.0" },
    before: { percent_complete: null },
    new_record_revision: 3,
    previous_record_revision: 2,
  }],
  plan_sha256: "73f144a293fbea79bfe366c55436e301fdbe66248ef99de0eb36984eaef7162d",
  run_id: "GCH-2",
};

const receiptDocument = {
  applied: 2,
  contract_version: "p6-global-change-definitions.v1",
  definition_id: DEFINITION_ID,
  failed: 0,
  kind: "global_change_definition_run_receipt",
  plan_id: PLAN_ID,
  project_id: "preview-rps-01",
  reported: 2,
  run_ids: ["GCH-1", "GCH-2"],
  skipped: 0,
};

const noMatches = {
  available_actions: [],
  code: "GLOBAL_CHANGE_NO_MATCHES",
  message_key: "error.global_change.no_matches",
  retryable: false,
};

type Call = { method: string; path: string; body?: unknown };

type Handlers = Partial<Record<string, (call: Call) => ApiResult<unknown>>>;

/** Routes by `METHOD path`, so a window that asks for an endpoint nobody serves fails loudly. */
function server(handlers: Handlers, fallback: ApiResult<unknown> = {
  ok: false,
  error: { code: "METHOD_NOT_ALLOWED", retryable: false, message_key: "error.global_change.unknown", available_actions: [] },
}): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send =
    (method: string) =>
    async (path: string, body?: unknown, _context?: ProjectContext) => {
      const call: Call = method === "GET" ? { method, path } : { method, path, body };
      calls.push(call);
      const handler = handlers[`${method} ${path}`];
      if (handler) return handler(call);
      const prefix = Object.keys(handlers).find((key) => key.startsWith(`${method} `) && path.startsWith(key.slice(method.length + 1)));
      return prefix ? handlers[prefix]!(call) : fallback;
    };
  return {
    calls,
    transport: { get: send("GET"), post: send("POST"), put: send("PUT"), delete: send("DELETE") } as unknown as ApiTransport,
  };
}

/** Reads the served list/catalogue pair, then whatever the drive is scripted to answer. */
function registerServer(extra: Handlers = {}) {
  return server({
    [`GET ${REGISTER}?limit=50`]: () => ({
      ok: true,
      data: {
        contract_version: "p6-global-change-definitions.v1",
        kind: "global_change_definition_list",
        limit: 50,
        definitions: [definitionRow],
      },
    }),
    [`GET ${REGISTER}/catalogue`]: () => ({ ok: true, data: catalogue }),
    [`GET ${REGISTER}/${DEFINITION_ID}`]: () => ({ ok: true, data: definitionDocument }),
    [`PUT ${REGISTER}/${DEFINITION_ID}`]: () => ({ ok: true, data: definitionDocument }),
    [`POST ${REGISTER}/${DEFINITION_ID}/run-plan`]: () => ({ ok: true, data: runPlanDocument }),
    [`POST ${ENGINE}/preview`]: (call) => {
      const conditions = (call.body as { filter: { conditions: { field: string }[] } }).filter.conditions;
      const second = conditions.some((condition) => condition.field === "duration_value");
      return second ? { ok: true, data: previewTwo } : { ok: true, data: previewOne };
    },
    [`POST ${ENGINE}`]: (call) => {
      const token = (call.body as { preview_token: string }).preview_token;
      return { ok: true, data: token === previewOne.preview_token ? runOne : runTwo };
    },
    [`POST ${REGISTER}/${DEFINITION_ID}/run-record`]: () => ({ ok: true, data: receiptDocument }),
    [`GET ${ENGINE}?limit=50`]: () => ({
      ok: true,
      data: {
        contract_version: "p6-global-change-api.v1",
        kind: "global_change_run_list",
        project_revision: 7,
        runs: [runTwo, runOne],
      },
    }),
    ...extra,
  });
}

/** Every attribute the window reads back off `dataset`, in the casing it reads it in. */
const DATASET_KEYS = [
  "gchangeTab", "gchangeAction", "definitionId", "index", "position", "runId",
  "gchangeStatement", "gchangeCell", "gchangeField", "gchangeLimit", "gchangeQuery",
  "gchangeImportFile",
];

/** `gchangeAction` → `data-gchange-action`, `definitionId` → `data-definition-id`. */
function attributeOf(key: string): string {
  return `data-${key.replace(/([A-Z])/g, "-$1").toLowerCase()}`;
}

/** The two selector shapes the window uses: `[attr]` and `[attr='value']`. */
function selectorHits(selector: string, dataset: Record<string, string>): boolean {
  for (const key of DATASET_KEYS) {
    const value = dataset[key];
    if (value === undefined) continue;
    const attribute = attributeOf(key);
    if (selector === `[${attribute}]` || selector === `[${attribute}='${value}']`) return true;
  }
  return false;
}

/**
 * `workspace-comparisons.test.ts`'s host, widened to the attributes this window reads. The
 * window writes HTML strings and reads its events off `dataset`, so an element here is the
 * pair (dataset, value) and selector matching follows `attributeOf`.
 */
function mountHost(): {
  host: HTMLElement;
  click: (dataset: Record<string, string>) => void;
  change: (dataset: Record<string, string>, value: string, extra?: Record<string, unknown>) => void;
  input: (dataset: Record<string, string>, value: string) => void;
  focusin: (dataset: Record<string, string>) => void;
  dispatched: string[];
} {
  const listeners = new Map<string, (event: Event) => void>();
  const dispatched: string[] = [];
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    dispatchEvent: (event: Event) => {
      dispatched.push(event.type);
      return true;
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, dataset: Record<string, string>, extra: Record<string, unknown> = {}): void => {
    const self: Record<string, unknown> = {
      dataset,
      value: "",
      multiple: false,
      options: [],
      ...extra,
      closest: (selector: string) => (selectorHits(selector, dataset) ? self : null),
      matches: (selector: string) => selectorHits(selector, dataset),
    };
    listeners.get(type)?.({ type, target: self } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    dispatched,
    click: (dataset) => fire("click", dataset),
    change: (dataset, value, extra = {}) => fire("change", dataset, { value, ...extra }),
    input: (dataset, value) => fire("input", dataset, { value }),
    focusin: (dataset) => fire("focusin", dataset),
  };
}

const settle = async (): Promise<void> => {
  // Two ticks: the request resolves, then the handler's `await` continuation renders.
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
};

async function open(opts: {
  canRecord?: boolean;
  extra?: Handlers;
  users?: () => Promise<readonly { userId: string; loginName: string; personalName?: string }[]>;
} = {}) {
  const stub = registerServer(opts.extra);
  const { host, click, change, input, focusin, dispatched } = mountHost();
  mountWorkspaceGlobalChangesPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canRecord: opts.canRecord ?? true,
    users: opts.users,
  });
  await settle();
  return { host, stub, click, change, input, focusin, dispatched, html: () => host.innerHTML };
}

/** The served register opened, which is the only way `state.editing` gets a definition id. */
async function openDefinition(opts: Parameters<typeof open>[0] = {}) {
  const view = await open(opts);
  view.click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  return view;
}

/** One drive button row, so `disabled` is read from the markup rather than inferred. */
function buttonTag(html: string, action: string, position?: number): string {
  const where = position === undefined ? "" : ` data-position="${position}"`;
  const match = new RegExp(`<button type="button" data-gchange-action="${action}"${where}[^>]*>`).exec(html);
  assert.ok(match, `no ${action} button rendered`);
  return match[0];
}

function stepRow(html: string, position: number): string {
  const match = new RegExp(`<tr data-gchange-step="${position}"[\\s\\S]*?</tr>`).exec(html);
  assert.ok(match, `no drive row ${position}`);
  return match[0];
}

test("opening reads exactly the register's two collection routes", async () => {
  const { stub, html } = await open();
  assert.deepEqual(
    [...stub.calls.map((call) => `${call.method} ${call.path}`)].sort(),
    [`GET ${REGISTER}/catalogue`, `GET ${REGISTER}?limit=50`].sort(),
  );
  assert.match(html(), /data-gchange-tab="definitions"/);
  assert.match(html(), /data-gchange-action="open" data-definition-id="gcd-64dc2e0ee6af23bf"/);
  // The register's own bound is echoed, not restated by the window.
  assert.match(html(), /limit=50|Witness drive/);
});

test("a viewer reads the register without being handed a write control", async () => {
  const { stub, click, change, html } = await open({ canRecord: false });
  click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  // The editor is reachable for reading, and every write control in it is disabled.
  assert.match(buttonTag(html(), "plan"), /disabled/);
  assert.match(buttonTag(html(), "save"), /disabled/);
  assert.match(buttonTag(html(), "delete"), /disabled/);
  // Clicking a disabled-by-contract action still cannot leave the browser: the window refuses
  // in the handler, because the DOM's `disabled` is a hint the console can bypass.
  click({ gchangeAction: "plan" });
  await settle();
  assert.match(html(), /This session may read the register and its history, but planning a run writes/);
  click({ gchangeTab: "drive" });
  await settle();
  assert.match(html(), /Planning and applying a run are writes/);
  assert.doesNotMatch(html(), /data-gchange-action="report"/);
  // A subject chosen through the select is a write-shaped change too; the reader may not stage it.
  change({ gchangeField: "available_to" }, "all-users");
  await settle();
  assert.deepEqual(
    stub.calls.map((call) => call.method).filter((method) => method !== "GET"),
    [],
    "reading is allowed; no drive write ever left the browser",
  );
});

test("the plan request carries the project revision, not the specification revision", async () => {
  const { stub, click, html } = await open();
  click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  click({ gchangeAction: "plan" });
  await settle();
  const call = stub.calls.find((entry) => entry.path === `${REGISTER}/${DEFINITION_ID}/run-plan`);
  assert.ok(call, "no run-plan request was issued");
  assert.equal((call.body as { revision: number }).revision, 7, "context.revision is the project revision");
  assert.notEqual((call.body as { revision: number }).revision, 1, "the specification sits at revision 1");
  assert.equal((call.body as { kind: string }).kind, "global_change_definition_run_plan");
  // The plan tab opens itself; the user never hunts for the drive.
  assert.match(html(), /data-gchange-active-tab="drive"/);
  assert.match(html(), /data-gchange-plan-head/);
});

test("the drive walks the plan's own paths with its own token and key", async () => {
  const { stub, click } = await open();
  click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  click({ gchangeAction: "plan" });
  await settle();
  click({ gchangeAction: "preview-step", position: "0" });
  await settle();
  click({ gchangeAction: "apply-step", position: "0" });
  await settle();

  const preview = stub.calls.filter((call) => call.path === `${ENGINE}/preview`)[0];
  const apply = stub.calls.filter((call) => call.path === ENGINE)[0];
  assert.ok(preview && apply, "preview and apply both posted to the routes the plan named");
  assert.equal((preview.body as { expected_revision: number }).expected_revision, 7);
  assert.equal((apply.body as { preview_token: string }).preview_token, previewOne.preview_token);
  assert.equal((apply.body as { idempotency_key: string }).idempotency_key, `${PLAN_ID}:0`);
});

test("a refused preview stops the sequence before any apply", async () => {
  const { stub, click, html } = await open({
    extra: {
      [`POST ${ENGINE}/preview`]: () => ({
        ok: false,
        error: { ...noMatches, message_key: "error.global_change.no_matches" },
      }),
    },
  });
  click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  click({ gchangeAction: "plan" });
  await settle();
  click({ gchangeAction: "drive-next" });
  await settle();
  assert.match(stepRow(html(), 0), /data-state="refused"/);
  assert.match(html(), /No activity matched the If conditions/);
  assert.match(buttonTag(html(), "apply-step", 0), /disabled/);
  assert.match(buttonTag(html(), "drive-next"), /disabled/);
  assert.match(html(), /data-drive-stopped="true"/);
  assert.equal(stub.calls.filter((call) => call.path === ENGINE).length, 0, "a refusal never reaches apply");
});

test("a finished drive reports applied/applied and renders the receipt", async () => {
  const { stub, click, html } = await open();
  click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  click({ gchangeAction: "plan" });
  await settle();
  click({ gchangeAction: "drive-next" });
  await settle();
  click({ gchangeAction: "apply-step", position: "0" });
  await settle();
  click({ gchangeAction: "drive-next" });
  await settle();
  click({ gchangeAction: "apply-step", position: "1" });
  await settle();
  click({ gchangeAction: "report" });
  await settle();

  const report = stub.calls.find((call) => call.path === `${REGISTER}/${DEFINITION_ID}/run-record`);
  assert.ok(report, "the window never reported the drive to the register");
  assert.deepEqual(report.body, {
    contract_version: "p6-global-change-definitions.v1",
    kind: "global_change_definition_run_record",
    plan_id: PLAN_ID,
    statement_count: 2,
    results: [
      { position: 0, status: "applied", run_id: "GCH-1" },
      { position: 1, status: "applied", run_id: "GCH-2" },
    ],
  });
  assert.match(html(), /data-gchange-receipt/);
  assert.match(html(), /2 applied/);
  assert.match(html(), /<code>GCH-1<\/code>, <code>GCH-2<\/code>/);
  assert.match(stepRow(html(), 0), /data-state="applied"/);
  assert.match(stepRow(html(), 1), /data-state="applied"/);
});

test("a previewed step is the only one whose apply button opens, on the plan's revision", async () => {
  const { stub, click, html } = await openDefinition();
  click({ gchangeAction: "plan" });
  await settle();
  click({ gchangeAction: "preview-step", position: "1" });
  await settle();
  // Statement 2 filters on duration_value=12, which statement 1 is what produces.
  const previews = stub.calls.filter((call) => call.path === `${ENGINE}/preview`);
  assert.equal(previews.length, 1, "the window previews one statement at a time, the way the plan is issued");
  const conditions = (previews[0].body as { filter: { conditions: { field: string }[] } }).filter.conditions;
  assert.ok(conditions.some((condition) => condition.field === "duration_value"));
  assert.equal((previews[0].body as { expected_revision: number }).expected_revision, 7);
  // One preview token commits the statement that produced it, and only the rows its report
  // ticked: row 2's apply is live, row 1's stays shut.
  assert.match(stepRow(html(), 1), /data-state="previewed"/);
  assert.doesNotMatch(buttonTag(html(), "apply-step", 1), /disabled/);
  assert.match(buttonTag(html(), "apply-step", 0), /disabled/);
});

test("the runs tab reads the v1 history the drive produced, and one run's entries on demand", async () => {
  const { stub, click, html } = await open({
    extra: { [`GET ${ENGINE}/GCH-2`]: () => ({ ok: true, data: runTwo }) },
  });
  click({ gchangeTab: "runs" });
  await settle();
  assert.ok(stub.calls.some((call) => call.path === `${ENGINE}?limit=50`), "history was never read");
  assert.match(html(), /GCH-2/);
  assert.match(html(), /GCH-1/);
  // Entries belong to one run at a time; the list alone does not claim them.
  assert.doesNotMatch(html(), /data-gchange-run-detail/);
  click({ gchangeAction: "open-run", runId: "GCH-2" });
  await settle();
  assert.match(html(), /data-gchange-run-detail/);
  // The float the store keeps, shown as the server answered it rather than re-formatted.
  assert.match(html(), /percent_complete=50\.0/);
  // The measured engine semantics, stated on the row the window just read: applying moved the
  // activity's record revision (2 → 3) while the project stayed at 7.
  assert.match(html(), /Applying a statement moves each activity&#39;s record revision, not the project revision/);
  assert.match(html(), /7 → 7/);
  assert.match(html(), /2 → 3/);
});

test("an unmounted register reports its error instead of rendering an empty grid", async () => {
  const { html } = await open({
    extra: {
      [`GET ${REGISTER}?limit=50`]: () => ({
        ok: false,
        error: { code: "SESSION_REQUIRED", retryable: false, message_key: "error.global_change.session", available_actions: [] },
      }),
    },
  });
  assert.match(html(), /data-gchange-action="reload"/);
});

test("a subject the v1 engine does not evaluate never gets a plan", async () => {
  // The served register accepts `activities` only, so the second subject is offered through a
  // catalogue override: exactly the shape the register takes if it starts storing what Help
  // Ch.11 names. The window's gate is what is under test, not the fixture.
  const { stub, click, change, html } = await openDefinition({
    extra: {
      [`GET ${REGISTER}/catalogue`]: () => ({
        ok: true,
        data: { ...catalogue, subjects: ["activities", "project-expenses"] },
      }),
    },
  });
  assert.match(html(), /project-expenses — no evaluator in v1/);
  change({ gchangeField: "subject" }, "project-expenses");
  await settle();
  assert.match(buttonTag(html(), "plan"), /disabled/);
  assert.match(buttonTag(html(), "plan"), /The v1 engine evaluates activities only/);
  click({ gchangeAction: "plan" });
  await settle();
  assert.match(html(), /no plan is issued for this subject/);
  assert.equal(
    stub.calls.filter((call) => call.path === `${REGISTER}/${DEFINITION_ID}/run-plan`).length,
    0,
    "no plan is issued for a subject the engine cannot run",
  );
});

test("the catalogue's bounds are the window's bounds", () => {
  const draft = {
    match: "all" as const,
    conditions: [{ field: "activity_id", operator: "equals", value: "A140", values: [] }],
    assignments: [{ field: "duration_value", operator: "set", value: "12", replace: "" }],
  };
  const statements = Array.from({ length: 21 }, () => ({ ...draft }));
  assert.equal(
    validateDefinitionInput(buildDefinitionInput({ name: "Over", subject: "activities", available_to: "current-user", statements }), catalogue),
    "GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS",
  );
  assert.equal(
    validateDefinitionInput(buildDefinitionInput({
      name: "n".repeat(65), subject: "activities", available_to: "current-user", statements: [draft],
    }), catalogue),
    "GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG",
  );
  assert.equal(
    validateDefinitionInput(buildDefinitionInput({
      name: "Shared", subject: "activities", available_to: "another-user", statements: [draft],
    }), catalogue),
    "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED",
  );
  assert.equal(
    validateDefinitionInput(buildDefinitionInput({
      name: "Incomplete", subject: "activities", available_to: "current-user",
      statements: [{ ...draft, assignments: [{ field: "duration_value", operator: "set", value: "", replace: "" }] }],
    }), catalogue),
    "GLOBAL_CHANGE_ASSIGNMENT_INVALID@0",
  );
  assert.equal(suggestCopyName("Witness drive", 64), "Witness drive (copy)");
  assert.equal(suggestCopyName("x".repeat(64), 64).length, 64);
  assert.equal(clampDefinitionLimit(0), 50);
});

test("operators, enums and value domains all come from the served field spec", () => {
  assert.deepEqual(operatorsForField(catalogue, "duration_value", "filter"), [
    "equals", "greater_or_equal", "greater_than", "less_or_equal", "less_than", "not_equals",
  ]);
  assert.deepEqual(operatorsForField(catalogue, "duration_value", "action"), ["add", "set", "subtract"]);
  // The register serves `assignment_operators: ["set"]` even for `activity_id`, which it marks
  // `assignable: false` (verbatim from the served catalogue). So what keeps a read-only field
  // out of the Then clause is the field list below, not the operator list.
  assert.deepEqual(operatorsForField(catalogue, "activity_id", "action"), ["set"]);
  // CB-66c: the text kind's sorted set puts `replace_text` BEFORE `set`
  // (src/construction_pm/global_change_definition_api.py:175), which is why choosing a text field in the
  // window lands the row on the pair operator - the row therefore has to carry both operands.
  assert.deepEqual(operatorsForField(catalogue, "short_name", "action"), ["replace_text", "set"]);
  assert.deepEqual(enumValuesForField(catalogue, "status"), ["Completed", "In Progress", "Not Started"]);
  assert.equal(enumValuesForField(catalogue, "duration_value"), null);
  assert.deepEqual(filterableFields(catalogue).map((field) => field.name), [
    "activity_id", "duration_value", "percent_complete", "record_revision", "short_name", "status",
  ]);
  // `activity_id` is filterable but not assignable; `record_revision` likewise.
  assert.deepEqual(assignableFields(catalogue).map((field) => field.name),
    ["duration_value", "percent_complete", "short_name", "status"]);

  assert.deepEqual(parseEditorValue("12.5", { kind: "decimal", enum_values: null } as never), { value: 12.5, invalid: false });
  // An unparsable number is reported with the trimmed text kept, never coerced: a bare NaN in
  // the wire body would come back as a type mismatch that names no cell.
  assert.deepEqual(parseEditorValue(" twelve ", { kind: "decimal", enum_values: null } as never), { value: "twelve", invalid: true });
  // A blank decimal stays a blank string so `validateDefinitionInput` reports the row, rather
  // than the parser inventing a 0 the operator never typed.
  assert.deepEqual(parseEditorValue("   ", { kind: "decimal", enum_values: null } as never), { value: "", invalid: false });
  assert.deepEqual(parseEditorValue("Not Started", { kind: "enum", enum_values: ["Not Started"] } as never), { value: "Not Started", invalid: false });
  assert.deepEqual(parseEditorValue("", { kind: "text", enum_values: null } as never), { value: "", invalid: false });
});

test("the name filter runs on the page the route returned, because the route has no search", async () => {
  const { stub, input, html } = await open();
  const listReads = stub.calls.filter((call) => call.path === `${REGISTER}?limit=50`).length;
  input({ gchangeQuery: "" }, "monsoon");
  await settle();
  assert.match(html(), /No saved specification on this page carries that name/);
  assert.match(
    html(),
    /The list route serves only a page size; the name filter ran in this browser over the 1 rows the page returned/,
  );
  // `refreshList` re-reads the page (the window never knows whether the server has more rows);
  // what it must never do is invent a search parameter the route does not accept.
  assert.ok(
    stub.calls.filter((call) => call.path === `${REGISTER}?limit=50`).length > listReads,
    "the filtered page is re-read, not re-interpreted",
  );
  assert.equal(
    stub.calls.filter((call) => call.path.includes("q=") || call.path.includes("search=")).length,
    0,
    "the register's list route accepts only `limit`",
  );
});

test("the saved order is the on-screen order, the way chunk 442 runs it", async () => {
  const { stub, click, html } = await openDefinition();
  // Opening focuses the last statement, which is what the move buttons act on.
  click({ gchangeAction: "move-up" });
  await settle();
  click({ gchangeAction: "save" });
  await settle();
  const save = stub.calls.find((call) => call.method === "PUT");
  assert.ok(save, "the save never reached the register");
  const saved = (save.body as {
    statements: { position?: number; filter: { conditions: unknown[] }; action: { assignments: { field: string }[] } }[];
  }).statements;
  // Statement 2 of the served specification is the two-condition one; after the move it is first.
  assert.deepEqual(
    saved.map((statement) => statement.filter.conditions.length),
    [2, 1],
    "the wire order is the order the operator saw",
  );
  // The order *is* the contract: `statementDocument` sends no position field, so the register
  // numbers the statements from the array it is handed — which is chunk 442's run order.
  assert.deepEqual(saved.map((statement) => statement.position), [undefined, undefined]);
  assert.equal(saved[0].action.assignments[0].field, "percent_complete");
  assert.equal(saved[1].action.assignments[0].field, "duration_value");
  // The revision sent is the one the window read (1), never the project's (7).
  assert.equal((save.body as { revision: number }).revision, 1);
  assert.match(html(), /data-gchange-statement="0"/);
});

test("a driven step keeps the plan's digest so a moved statement cannot be applied blind", () => {
  const step = runPlanDocument.statements[1] as unknown as GlobalChangePlannedStep;
  const body = driveStepBody(step, 8);
  assert.equal(body.expected_revision, 8, "the live project revision wins over the one the plan was issued with");
  assert.equal(step.digest, DIGEST_TWO);
  const apply = driveStepApply(step, "tok-2");
  assert.equal(apply.preview_token, "tok-2");
  assert.equal(apply.idempotency_key, `${PLAN_ID}:1`);
});

test("filterDefinitions matches on the served names only", () => {
  const list = { contract_version: "x", kind: "global_change_definition_list", limit: 50, definitions: [definitionRow] } as never;
  assert.deepEqual(filterDefinitions(list, "witness").map((row) => row.definition_id), [DEFINITION_ID]);
  assert.deepEqual(filterDefinitions(list, "  "), [definitionRow]);
  assert.deepEqual(filterDefinitions(list, "absent"), []);
});

/* ------------------------------------------------------------------ *
 * CB-40 — Help's dialog-box controls (pages.txt:32196-32213, :33181-33231)
 * and Ch.11's procedures (:23890-23909, :23988-24016). Each test is the
 * behaviour Help names, not the presence of a button.
 * ------------------------------------------------------------------ */

type PastedStatement = ReturnType<typeof cloneStatementDraft>;

/** The served document, parsed the way the read side parses it. */
const storedDefinition = (() => {
  const parsed = parseDefinition(definitionDocument);
  assert.ok(parsed, "the fixture must be a definition the read side accepts");
  return parsed;
})();

test("CB-40 an exported specification round-trips into the same wire document", () => {
  const file = specificationFile(storedDefinition!, "2026-12-16T00:00:00.000Z");
  assert.equal(file.kind, "cubi_global_change_specification");
  assert.equal(file.exported_at, "2026-12-16T00:00:00.000Z");
  assert.equal((file.source as { definition_id: string }).definition_id, DEFINITION_ID);
  const read = parseSpecificationFile(JSON.stringify(file));
  assert.ok(read.ok, `round trip refused: ${read.ok ? "" : read.code}`);
  const rebuilt = wireDocument(read.ok ? read.input : (null as never));
  assert.deepEqual(rebuilt, file.specification, "re-emitting the read input must reproduce the file's own document");
  assert.equal(read.ok ? read.statement_count : 0, 2);
});

/** The refusal code of a file the importer rejected, or "" when it accepted it. */
function refusalCode(text: string): string {
  const read = parseSpecificationFile(text);
  return read.ok ? "" : read.code;
}

test("CB-40 import refuses a foreign contract, a foreign kind and a torn row by name", () => {
  const text = JSON.stringify(specificationFile(storedDefinition!));
  assert.equal(refusalCode("{ not json"), "GLOBAL_CHANGE_SPEC_UNPARSABLE");
  assert.equal(refusalCode(JSON.stringify({ kind: "something_else" })), "GLOBAL_CHANGE_SPEC_KIND");
  const foreign = JSON.parse(text) as { specification: { contract_version: string } };
  foreign.specification.contract_version = "p6-global-change-definitions.v0";
  const refused = parseSpecificationFile(JSON.stringify(foreign));
  assert.equal(refused.ok, false);
  assert.equal(refused.ok ? "" : refused.code, "GLOBAL_CHANGE_SPEC_CONTRACT");
  // The refusal names both halves, so the version this register reads is on screen too.
  assert.match(refused.ok ? "" : String(refused.detail), /v0/);
  assert.match(refused.ok ? "" : String(refused.detail), /p6-global-change-definitions\.v1/);
  const torn = JSON.parse(text) as { specification: { statements: Record<string, unknown>[] } };
  torn.specification.statements = [
    { filter: { match: "all", conditions: [{ field: "activity_id", operator: "equals", value: "A140" }] } },
  ];
  assert.equal(refusalCode(JSON.stringify(torn)), "GLOBAL_CHANGE_SPEC_STATEMENTS");
});

test("CB-40 an export file name stays recognisable and portable", () => {
  assert.equal(safeSpecFileName("Witness drive"), "Witness drive.cubi-gchange.json");
  assert.equal(safeSpecFileName("   "), "global-change.cubi-gchange.json");
  for (const nasty of ['low/probe "x"', "a:b*c?d|e<f>g", "trailing..."]) {
    const name = safeSpecFileName(nasty);
    assert.doesNotMatch(name, /[\\/:*?"<>|]/, `${name} still carries a character a download folder rejects`);
    assert.match(name, /\.cubi-gchange\.json$/);
  }
});

test("CB-40 paste appends at the bottom of the list and stops at the register's bound", () => {
  const first: PastedStatement = {
    match: "all",
    conditions: [{ field: "a", operator: "equals", value: "1", values: [] }],
    assignments: [{ field: "b", operator: "set", value: "2", replace: "" }],
  };
  const clip = cloneStatementDraft(first);
  clip.conditions[0].value = "mutated";
  // Copy holds a clone: mutating the clipboard afterwards must not reach the source (:33229).
  assert.equal(first.conditions[0].value, "1");
  const pasted = pasteStatementDraft([first], clip, 20);
  assert.equal(pasted.refused, "");
  assert.equal(pasted.position, 1, "Help places the pasted statement at the bottom (:23903)");
  assert.equal(pasted.statements.length, 2);
  const full = pasteStatementDraft([first, clip], clip, 2);
  assert.equal(full.refused, "limit");
  assert.equal(full.statements.length, 2, "a refused paste leaves the list untouched");
  assert.equal(pasteStatementDraft([first], null, 20).refused, "empty");
});

test("CB-40 the toolbar names Help's box captions and Modify keeps the harness selector", async () => {
  // The row action lives on the specifications tab, which `openDefinition` leaves behind.
  const listed = await open();
  // pages.txt:32209 calls the row action Modify; the action id stays `open`.
  assert.match(listed.html(), /data-gchange-action="open"[^>]*>Modify</);
  assert.doesNotMatch(listed.html(), /data-gchange-action="open"[^>]*>Open</);
  const view = await openDefinition();
  for (const caption of ["Apply Change", "Import", "Export", "New", "Refresh"]) {
    assert.ok(view.html().includes(`>${caption}</button>`), `the box is missing Help's caption ${caption}`);
  }
  // The Modify dialog's own captions (:33189, :33183) replace the window's earlier words.
  assert.match(view.html(), />Global Change Name</);
  assert.match(view.html(), />Select Subject Area</);
});

test("CB-40 Export is offered to a viewer and issues no request", async () => {
  const view = await openDefinition({ canRecord: false });
  assert.doesNotMatch(buttonTag(view.html(), "export"), /disabled/, "exporting a file is not a write");
  assert.match(buttonTag(view.html(), "apply-change"), /disabled/);
  assert.match(buttonTag(view.html(), "import"), /disabled/);
  view.click({ gchangeAction: "export" });
  await settle();
  assert.deepEqual(
    view.stub.calls.filter((call) => call.method !== "GET").map((call) => `${call.method} ${call.path}`),
    [],
    "the export path must not reach the register",
  );
  // Nothing left the browser, so no save branch is claimed either.
  assert.match(view.html(), /data-gchange-export-mode=""/);
});

test("CB-40 Export is refused before a specification is opened", async () => {
  const { html, click } = await open();
  assert.match(buttonTag(html(), "export"), /disabled/);
  click({ gchangeAction: "export" });
  await settle();
  assert.match(html(), /Export writes the specification this window has open/);
});

test("CB-40 Apply Change plans the saved specification and previews before applying", async () => {
  const view = await openDefinition();
  view.click({ gchangeAction: "apply-change" });
  await settle();
  assert.deepEqual(
    view.stub.calls.filter((call) => call.method === "POST").map((call) => call.path),
    [`${REGISTER}/${DEFINITION_ID}/run-plan`, `${ENGINE}/preview`],
  );
  assert.match(view.html(), /data-gchange-active-tab="drive"/);
  // Help's report comes first: the first statement's preview is on screen, and no apply yet.
  assert.match(view.html(), /data-gchange-preview-row/);
  assert.equal(view.stub.calls.filter((call) => call.path === ENGINE).length, 0, "Apply Change must not apply");
});

test("CB-40 Apply Change names the privilege to a reader instead of leaving the browser", async () => {
  const view = await openDefinition({ canRecord: false });
  view.click({ gchangeAction: "apply-change" });
  await settle();
  assert.match(view.html(), /but applying a change writes/);
  assert.deepEqual(view.stub.calls.filter((call) => call.method !== "GET"), []);
});

test("CB-40 a cut statement survives a repaint and pastes at the bottom of the saved order", async () => {
  const view = await openDefinition();
  view.click({ gchangeAction: "cut-statement", index: "0" });
  await settle();
  assert.match(view.html(), /data-gchange-clipboard="set"/);
  assert.match(view.html(), /Statement 1 cut — Paste adds it at the bottom of the list/);
  assert.equal((view.html().match(/data-gchange-statement="/g) ?? []).length, 1);
  // The defect class CB-35 and CB-37 were about: state kept in the markup is lost on repaint.
  view.click({ gchangeTab: "drive" });
  await settle();
  view.click({ gchangeTab: "change" });
  await settle();
  assert.match(view.html(), /data-gchange-clipboard="set"/, "the clipboard must not be repaint-scoped");
  view.click({ gchangeAction: "paste-statement" });
  await settle();
  assert.equal((view.html().match(/data-gchange-statement="/g) ?? []).length, 2);
  view.click({ gchangeAction: "save" });
  await settle();
  const saved = view.stub.calls.find((call) => call.method === "PUT");
  const statements = (saved?.body as { statements: { action: { assignments: { field: string }[] } }[] }).statements;
  // Statement 2 (percent_complete) was the survivor; the cut statement (duration_value) lands last.
  assert.deepEqual(statements.map((row) => row.action.assignments[0].field), ["percent_complete", "duration_value"]);
});

test("CB-40 the last statement cannot be cut, and a reader's cut changes nothing", async () => {
  const view = await openDefinition();
  view.click({ gchangeAction: "cut-statement", index: "0" });
  await settle();
  view.click({ gchangeAction: "cut-statement", index: "0" });
  await settle();
  assert.match(view.html(), /A specification needs at least one statement, so the last one cannot be cut/);
  assert.equal((view.html().match(/data-gchange-statement="/g) ?? []).length, 1);
  const reader = await openDefinition({ canRecord: false });
  reader.click({ gchangeAction: "cut-statement", index: "0" });
  await settle();
  assert.match(reader.html(), /but cutting a statement writes/);
  assert.equal((reader.html().match(/data-gchange-statement="/g) ?? []).length, 2);
});

test("CB-40 the If +/- hides rows without renumbering, and the choice survives a repaint", async () => {
  const view = await openDefinition();
  assert.match(view.html(), /data-gchange-collapsed="false"/);
  view.click({ gchangeAction: "collapse-statement", index: "0" });
  await settle();
  assert.match(view.html(), /data-gchange-statement="0" data-gchange-collapsed="true"/);
  assert.match(view.html(), /Rows hidden\. The statement keeps its position/);
  assert.doesNotMatch(view.html(), /data-gchange-condition-row data-index="0"/);
  // The legend and the other statement stay visible: hiding rows is not hiding the statement.
  assert.match(view.html(), /data-gchange-statement="1" data-gchange-collapsed="false"/);
  view.click({ gchangeTab: "runs" });
  await settle();
  view.click({ gchangeTab: "change" });
  await settle();
  assert.match(view.html(), /data-gchange-statement="0" data-gchange-collapsed="true"/, "collapse is state, not markup");
});

test("CB-40 the User cell reads the directory when it can and says why when it cannot", async () => {
  const asked: string[] = [];
  const withNames = await openDefinition({
    users: async () => {
      asked.push("directory");
      return [{ userId: "u-77", loginName: "preview-admin", personalName: "Preview Admin" }];
    },
  });
  withNames.change({ gchangeField: "available_to" }, "another-user");
  await settle();
  assert.equal(asked.length, 1, "the directory is read once, not on every repaint");
  assert.match(withNames.html(), /<option value="u-77"[^>]*>preview-admin · Preview Admin</);
  withNames.change({ gchangeField: "shared_with" }, "u-77");
  await settle();
  withNames.click({ gchangeAction: "save" });
  await settle();
  const body = withNames.stub.calls.find((call) => call.method === "PUT")?.body as {
    available_to: string;
    shared_with: string | null;
  };
  assert.equal(body.available_to, "another-user");
  assert.equal(body.shared_with, "u-77");
  // A directory this session may not read still leaves the typed id, with the reason on screen.
  const refused = await openDefinition({ users: async () => [] });
  refused.change({ gchangeField: "available_to" }, "another-user");
  await settle();
  assert.match(refused.html(), /<label>User<input type="text" data-gchange-field="shared_with"/);
  assert.match(refused.html(), /data-gchange-user-reason/);
  assert.match(refused.html(), /administration route this session may not read/);
  assert.doesNotMatch(refused.html(), /data-gchange-user-count/, "an empty directory must not paint a picker");
});

test("CB-40 restoring the audience to Only me saves without the hidden name", async () => {
  // The register answers a name beside any other audience with 400
  // GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED (src/construction_pm/global_change_definition.py:357-358),
  // and witness run 50214608477 lost Help's scenario to exactly that: sharing a specification, then setting
  // Available To back to "Only me" and pressing Save, left the window unable to save at all, because the name
  // cell is painted only for another-user (:985 of the view) so there was nothing left on screen to clear.
  const directory = async () => [{ userId: "u-77", loginName: "preview-admin", personalName: "Preview Admin" }];
  // The register answers with the row it stored, so the window adopts what it actually sent.
  const echo: Handlers = {
    [`PUT ${REGISTER}/${DEFINITION_ID}`]: (call) => {
      const sent = call.body as { available_to: string; shared_with?: string | null };
      // A self-only Save omits the key (global-change-contract.ts:340), which is what the register
      // stores as no name; the double has to answer the same way rather than echo `undefined`.
      return {
        ok: true,
        data: {
          ...definitionDocument,
          available_to: sent.available_to,
          shared_with: sent.shared_with ?? null,
        },
      };
    },
  };
  const view = await openDefinition({ users: directory, extra: echo });
  view.change({ gchangeField: "available_to" }, "another-user");
  await settle();
  view.change({ gchangeField: "shared_with" }, "u-77");
  await settle();
  view.click({ gchangeAction: "save" });
  await settle();
  const sends = () =>
    view.stub.calls
      .filter((call) => call.method === "PUT")
      .map((call) => call.body as { available_to: string; shared_with: string | null });
  assert.equal(sends().length, 1, "the Share is one Save");
  assert.equal(sends()[0].available_to, "another-user");
  assert.equal(sends()[0].shared_with, "u-77", "the audience that owns a name must still send it");
  view.change({ gchangeField: "available_to" }, "current-user");
  await settle();
  assert.doesNotMatch(view.html(), /data-gchange-field="shared_with"/, "the name cell is not painted for this audience");
  view.click({ gchangeAction: "save" });
  await settle();
  await settle(); // the Save adopts the register's row and refreshes the list before it renders the notice
  assert.equal(sends().length, 2, "the restore has to be a real Save, not a silent refusal");
  assert.equal(sends()[1].available_to, "current-user");
  // The contract already knows the register's rule and drops the key for a self-only audience
  // (src/global-change-contract.ts:340, asserted for a hand-built input at global-change-api.test.ts:283-284);
  // the editor was the caller that defeated it by forwarding the draft's leftover name.
  assert.equal("shared_with" in sends()[1], false, "a name no audience can carry must not reach the register");
  assert.match(view.html(), /Saved at revision/, "the window reports the save it was granted");
  assert.doesNotMatch(view.html(), /Save failed/, "the restore must not be refused by the register");
});

test("CB-40 toggling the audience keeps the typed name and costs no request", async () => {
  // Clearing the wire copy is not the same as clearing the reader's input: the value stays in the draft so a
  // second thought does not mean retyping, and a select alone never round-trips to the register.
  const view = await openDefinition({
    users: async () => [{ userId: "u-77", loginName: "preview-admin", personalName: "Preview Admin" }],
  });
  view.change({ gchangeField: "available_to" }, "another-user");
  await settle();
  view.change({ gchangeField: "shared_with" }, "u-77");
  await settle();
  view.change({ gchangeField: "available_to" }, "current-user");
  await settle();
  view.change({ gchangeField: "available_to" }, "another-user");
  await settle();
  assert.match(view.html(), /<option value="u-77"[^>]*selected/, "the hidden name survives a toggle");
  assert.deepEqual(
    view.stub.calls.filter((call) => call.method !== "GET").map((call) => `${call.method} ${call.path}`),
    [],
    "choosing an audience writes nothing until Save",
  );
});

test("CB-40 Import posts the file's specification on the picker's Open; a bad file costs no request", async () => {
  const text = JSON.stringify(specificationFile(storedDefinition!));
  const view = await open({ extra: { [`POST ${REGISTER}`]: () => ({ ok: true, data: definitionDocument }) } });
  view.change({ gchangeImportFile: "" }, "", { files: [{ text: async () => text }] });
  await settle();
  const created = view.stub.calls.find((call) => call.method === "POST" && call.path === REGISTER);
  assert.ok(created, "Help's step 3 is the picker's Open itself: the specification is added, not staged");
  const body = created?.body as { name: string; statements: unknown[] };
  assert.equal(body.name, "Witness drive");
  assert.equal(body.statements.length, 2);
  assert.match(view.html(), /Imported specification Witness drive · 2 statements/);
  const bad = await open({ extra: { [`POST ${REGISTER}`]: () => ({ ok: true, data: definitionDocument }) } });
  bad.change({ gchangeImportFile: "" }, "", { files: [{ text: async () => '{"kind":"other"}' }] });
  await settle();
  assert.equal(bad.stub.calls.filter((call) => call.method === "POST").length, 0, "a foreign file is refused in the browser");
  assert.match(bad.html(), /Import refused: not a Global Change specification file/);
});

test("CB-40 a reader's import is refused in the handler, not only by the disabled attribute", async () => {
  const view = await open({
    canRecord: false,
    extra: { [`POST ${REGISTER}`]: () => ({ ok: true, data: definitionDocument }) },
  });
  view.click({ gchangeAction: "import" });
  await settle();
  assert.match(view.html(), /but importing a specification writes/);
  view.change({ gchangeImportFile: "" }, "", {
    files: [{ text: async () => JSON.stringify(specificationFile(storedDefinition!)) }],
  });
  await settle();
  assert.deepEqual(view.stub.calls.filter((call) => call.method !== "GET"), []);
});
test("CB-40 New composes the subject the register accepts and posts what its select paints", async () => {
  const view = await open({ extra: { [`POST ${REGISTER}`]: () => ({ ok: true, data: definitionDocument }) } });
  view.click({ gchangeAction: "new" });
  await settle();
  // Help's cell is "Select Subject Area" (:33183) and the served catalogue offers exactly one subject, so
  // a draft that New starts has to hold a subject that select can paint. It read default_available_to
  // instead, which paints no selected option at all and leaves the user looking at "activities".
  assert.match(
    view.html(),
    /<select data-gchange-field="subject"><option value="activities" selected>activities<\/option>/,
    "the subject select painted no selected option, so the draft holds a subject the cell cannot show",
  );
  view.input({ gchangeField: "name" }, "From New");
  view.change({ gchangeCell: "condition-field", index: "0", position: "0" }, "activity_id");
  await settle();
  view.input({ gchangeCell: "condition-value", index: "0", position: "0" }, "A140");
  view.change({ gchangeCell: "assignment-field", index: "0", position: "0" }, "duration_value");
  await settle();
  view.input({ gchangeCell: "assignment-value", index: "0", position: "0" }, "2");
  await settle();
  view.click({ gchangeAction: "save" });
  await settle();
  const posted = view.stub.calls.find((call) => call.method === "POST" && call.path === REGISTER);
  assert.ok(
    posted,
    `Save after New issued no POST; the window called ${JSON.stringify(view.stub.calls.map((call) => `${call.method} ${call.path}`))}`,
  );
  const body = posted?.body as { name: string; subject: string; statements: unknown[] };
  assert.equal(
    body.subject,
    "activities",
    `the window posted subject ${JSON.stringify(body.subject)}; global_change_definition.py:347 refuses every other one with 400 GLOBAL_CHANGE_SUBJECT_UNSUPPORTED`,
  );
  assert.equal(body.name, "From New");
  assert.equal(body.statements.length, 1);
});

test("CB-40 the operator chosen in a Modify cell is the operator the specification stores", async () => {
  const view = await openDefinition();
  // duration_value sorts "equals" first among its filter operators, so a window that ignores the operator
  // select still looks right on screen. Picking a different one is what separates the two behaviours.
  view.change({ gchangeCell: "condition-field", index: "0", position: "0" }, "duration_value");
  await settle();
  assert.match(
    view.html(),
    /<select data-gchange-cell="condition-operator" data-index="0" data-position="0"><option value="equals" selected>/,
    "changing the field did not seed the operator cell either",
  );
  view.change({ gchangeCell: "condition-operator", index: "0", position: "0" }, "not_equals");
  await settle();
  view.input({ gchangeCell: "condition-value", index: "0", position: "0" }, "5");
  await settle();
  view.click({ gchangeAction: "save" });
  await settle();
  const saved = view.stub.calls.filter((call) => call.method === "PUT").pop();
  assert.ok(saved, "Save issued no PUT call");
  const conditions = (saved?.body as {
    statements: { filter: { conditions: { field: string; operator: string }[] } }[];
  }).statements[0].filter.conditions;
  assert.equal(conditions[0].field, "duration_value");
  assert.equal(
    conditions[0].operator,
    "not_equals",
    `the operator cell was set to "not_equals" but the saved statement carries ${JSON.stringify(conditions[0].operator)}`,
  );
});

// --- CB-66c: Help's pair row has to survive the definitions window -------------------------------
//
// Derived from `docs/reference/help/engineering-v26/pages.txt:33196-33199` (a Then/Else row is an operator with
// two Parameter/Value cells) and `:34505-34507` (the two cells are the text to find and the "Replace with text
// field"), against `src/construction_pm/global_change_api.py:351-364`, which is the engine's own statement of the
// same pair. The unit is the round trip: read a stored replace_text specification back into the window, edit it,
// save it, and still have a pair on the wire.

/** One stored specification whose single statement is the Replace Text the engine accepts. */
const pairDefinition = {
  ...definitionDocument,
  statement_count: 1,
  statements: [
    {
      action: {
        assignments: [{ field: "short_name", operator: "replace_text", value: { find: "TMP", replace: "OLD" } }],
        kind: "assign",
      },
      digest: DIGEST_ONE,
      filter: { conditions: [{ field: "activity_id", operator: "equals", value: "A140" }], match: "all" },
      position: 0,
      subject: "activities",
    },
  ],
};

const pairRoutes: Handlers = { [`GET ${REGISTER}/${DEFINITION_ID}`]: () => ({ ok: true, data: pairDefinition }) };

/** The operand cells a statement row paints, in the order the row sends them. */
function operandCells(html: string): { cell: string; value: string }[] {
  return [...html.matchAll(/<input type="text" data-gchange-cell="(assignment-[a-z]+)"[^>]*? value="([^"]*)"/g)]
    .map((found) => ({ cell: found[1], value: found[2] }));
}

/** The assignment the window actually put on the wire. */
function savedAssignment(view: { stub: { calls: Call[] } }): Record<string, unknown> {
  const save = view.stub.calls.filter((call) => call.method === "PUT").pop();
  assert.ok(save, "Save issued no PUT call at all");
  const body = save!.body as { statements: { action: { assignments: Record<string, unknown>[] } }[] };
  return body.statements[0].action.assignments[0];
}

test("CB-66c a stored replace_text statement reopens with both of Help's operand cells", async () => {
  const view = await openDefinition({ extra: pairRoutes });
  assert.deepEqual(
    operandCells(view.html()),
    [{ cell: "assignment-value", value: "TMP" }, { cell: "assignment-replace", value: "OLD" }],
    "the row does not paint the pair it read: Help's Then row is an operator with two Parameter/Value cells "
      + "(pages.txt:33196-33197), named at :34505-34507",
  );
});

test("CB-66c Save posts the pair where the engine reads its operand", async () => {
  const view = await openDefinition({ extra: pairRoutes });
  view.click({ gchangeAction: "save" });
  await settle();
  const assignment = savedAssignment(view);
  assert.equal(assignment.operator, "replace_text", JSON.stringify(assignment));
  assert.deepEqual(
    assignment.value,
    { find: "TMP", replace: "OLD" },
    `the wire carries ${JSON.stringify(assignment)}; src/construction_pm/global_change_api.py:254-257 reads `
      + "the operand pair from \"value\", which is what CB-66b established",
  );
});

test("CB-66c the second cell is an input the window reads back and repaints", async () => {
  const view = await openDefinition({ extra: pairRoutes });
  view.input({ gchangeCell: "assignment-replace", index: "0", position: "0" }, "NEW");
  await settle();
  // Typing does not repaint - a rerender on every keystroke would drop the caret - so the pair is read
  // back through a repaint the window does cause: re-asserting the row's own operator, which renders and
  // must not disturb the pair (workspace-global-changes.ts:2397 keeps `replace` for a pair operator). If
  // the cell were paint-only the row would come back with the pair it read, not the pair that was typed.
  view.change({ gchangeCell: "assignment-operator", index: "0", position: "0" }, "replace_text");
  await settle();
  assert.deepEqual(
    operandCells(view.html()),
    [{ cell: "assignment-value", value: "TMP" }, { cell: "assignment-replace", value: "NEW" }],
    "typing into the Replace with cell did not survive a repaint",
  );
  view.click({ gchangeAction: "save" });
  await settle();
  assert.deepEqual(savedAssignment(view).value, { find: "TMP", replace: "NEW" },
    "the typed replacement never reached the wire");
});

test("CB-66c switching the row off the pair operator leaves no second operand behind", async () => {
  const view = await openDefinition({ extra: pairRoutes });
  view.input({ gchangeCell: "assignment-replace", index: "0", position: "0" }, "NEW");
  await settle();
  view.change({ gchangeCell: "assignment-operator", index: "0", position: "0" }, "set");
  await settle();
  assert.deepEqual(operandCells(view.html()), [{ cell: "assignment-value", value: "TMP" }],
    "the row still paints a Replace with cell for an operator that takes one operand");
  view.click({ gchangeAction: "save" });
  await settle();
  const assignment = savedAssignment(view);
  assert.equal(assignment.value, "TMP", `a row that left replace_text still posts a pair: ${JSON.stringify(assignment)}`);
});

test("CB-66c an empty find is refused with the engine's own code, an empty replacement is not", () => {
  const statement = (assignments: { field: string; operator: string; value: string; replace: string }[]) => ({
    name: "Pair", subject: "activities", available_to: "current-user" as const,
    statements: [{
      match: "all" as const,
      conditions: [{ field: "activity_id", operator: "equals", value: "A140", values: [] }],
      assignments,
    }],
  });
  const empty = buildDefinitionInput(statement([{ field: "short_name", operator: "replace_text", value: "", replace: "X" }]));
  assert.equal(
    validateDefinitionInput(empty, catalogue),
    "GLOBAL_CHANGE_VALUE_INVALID@0",
    "a Replace with nothing to find cannot match a row; src/construction_pm/global_change_api.py:363-364 refuses it",
  );
  const deleting = buildDefinitionInput(statement([{ field: "short_name", operator: "replace_text", value: "TMP", replace: "" }]));
  assert.equal(validateDefinitionInput(deleting, catalogue), null,
    "an empty replacement is a deletion the engine supports (global_change_api.py:329-346)");
  assert.deepEqual((deleting.statements[0].assignments[0] as unknown as { value: unknown }).value,
    { find: "TMP", replace: "" }, "the draft's second cell never reached the assignment");
});

// -- CB-68: Help Ch.11, printed p.19, "Preview Global Change in a report", steps 4 to 7. Step 4
// shows the report, step 5 is "Select the rows to apply to your data.", step 6 saves it as an
// ASCII document, step 7 either commits the ticked rows or cancels. The payloads below keep
// `previewOne`'s served shape and add two matched rows; the Persian label is deliberate, because
// it is the only thing that makes step 6's "saves as an ASCII document" a claim worth testing
// rather than a sentence in a comment.
const previewWide = {
  ...previewOne,
  affected_count: 3,
  matched_count: 3,
  rows: [
    {
      activity_id: "A140",
      after: { duration_value: "12" },
      before: { duration_value: "10" },
      label: "Piling and foundations",
      record_revision: 1,
    },
    {
      activity_id: "A141",
      after: { duration_value: "14" },
      before: { duration_value: "12" },
      label: "کف‌سازی",
      record_revision: 4,
    },
    {
      activity_id: "A142",
      after: { duration_value: "9" },
      before: { duration_value: "7" },
      label: "Roof slab",
      record_revision: 2,
    },
  ],
};

const runWide = {
  ...runOne,
  affected_count: 2,
  entries: [
    runOne.entries[0],
    {
      activity_id: "A142",
      after: { duration_value: "9" },
      before: { duration_value: "7" },
      new_record_revision: 3,
      previous_record_revision: 2,
    },
  ],
};

/** A drive that reaches statement 1's report, which is where Help's steps 5-7 happen. */
async function driveToReport(opts: Parameters<typeof open>[0] = {}) {
  const view = await open({
    ...opts,
    extra: {
      [`POST ${ENGINE}/preview`]: () => ({ ok: true, data: previewWide }),
      [`POST ${ENGINE}`]: () => ({ ok: true, data: runWide }),
      ...(opts.extra ?? {}),
    },
  });
  view.click({ gchangeAction: "open", definitionId: DEFINITION_ID });
  await settle();
  view.click({ gchangeAction: "plan" });
  await settle();
  view.click({ gchangeAction: "preview-step", position: "0" });
  await settle();
  return view;
}

/** The apply bodies the window posted, so a selection is judged on the wire and not on screen. */
function applyBodies(view: { stub: { calls: { path: string; body?: unknown }[] } }): {
  preview_token: string;
  idempotency_key?: string;
  selected_activity_ids?: readonly string[];
}[] {
  return view.stub.calls
    .filter((call) => call.path === ENGINE)
    .map((call) => call.body as {
      preview_token: string;
      idempotency_key?: string;
      selected_activity_ids?: readonly string[];
    });
}

test("CB-68 step 4's report arrives fully ticked and the commit control wears Help's caption", async () => {
  const view = await driveToReport();
  assert.match(view.html(), /data-gchange-preview-shown="3" data-gchange-preview-rows="3"/);
  assert.match(view.html(), /3 selected/);
  assert.equal((view.html().match(/data-gchange-row-selected="yes"/g) ?? []).length, 3);
  assert.match(view.html(), /data-gchange-action="select-row" data-activity-id="A140" checked/);
  // The caption is Help's word for the accept half of step 7, not the module's older "Apply".
  assert.match(stepRow(view.html(), 0), /Commit Changes/);
  assert.match(view.html(), /data-gchange-report-toolbar/);
  assert.match(view.html(), /Save to File/);
  assert.match(view.html(), /Cancel Changes/);
});

test("CB-68 step 5 unticks a row and the commit posts only the rows still ticked", async () => {
  const view = await driveToReport();
  view.change({ gchangeAction: "select-row", activityId: "A141" }, "", { checked: false });
  await settle();
  assert.match(view.html(), /data-gchange-preview-shown="2"/);
  assert.match(view.html(), /2 selected/);
  assert.match(view.html(), /Rows selected: 2 \/ 3/);
  view.click({ gchangeAction: "apply-step", position: "0" });
  await settle();
  const bodies = applyBodies(view);
  assert.equal(bodies.length, 1, "the commit posted more than one run");
  assert.deepEqual([...(bodies[0].selected_activity_ids ?? [])], ["A140", "A142"]);
  assert.equal(bodies[0].preview_token, previewOne.preview_token, "the selection moved to another token");
  assert.equal(bodies[0].idempotency_key, `${PLAN_ID}:0`);
});

test("CB-68 an empty selection shuts the commit and a scripted click writes nothing", async () => {
  const view = await driveToReport();
  view.change({ gchangeAction: "select-all" }, "", { checked: false });
  await settle();
  assert.match(buttonTag(view.html(), "apply-step", 0), /disabled/);
  assert.match(view.html(), /data-gchange-preview-shown="0"/);
  view.click({ gchangeAction: "apply-step", position: "0" });
  await settle();
  assert.equal(applyBodies(view).length, 0, "an empty selection reached the engine");
  assert.match(view.html(), /No row of the report is ticked/);
  // The refusal spent nothing: the report is still on screen, and tick-all brings the commit back.
  assert.match(view.html(), /data-gchange-preview-rows="3"/);
  view.change({ gchangeAction: "select-all" }, "", { checked: true });
  await settle();
  view.click({ gchangeAction: "apply-step", position: "0" });
  await settle();
  assert.deepEqual([...(applyBodies(view)[0]?.selected_activity_ids ?? [])], ["A140", "A141", "A142"]);
});

test("CB-68 a fresh preview rebuilds the ticks, so one token's selection cannot travel", async () => {
  const view = await driveToReport();
  view.change({ gchangeAction: "select-row", activityId: "A140" }, "", { checked: false });
  view.change({ gchangeAction: "select-row", activityId: "A142" }, "", { checked: false });
  await settle();
  assert.match(view.html(), /data-gchange-preview-shown="1"/);
  view.click({ gchangeAction: "preview-step", position: "0" });
  await settle();
  assert.match(view.html(), /data-gchange-preview-shown="3"/, "the new preview inherited the old ticks");
});

test("CB-68 step 6's document is ASCII, marks the ticked rows, and names its file .txt", () => {
  const text = previewReportText({
    definitionName: "Witness drive",
    definitionRevision: 1,
    planId: PLAN_ID,
    statementPosition: 0,
    statementCount: 2,
    projectRevision: 7,
    preview: previewWide,
    selected: ["A140", "A142"],
    savedAt: "2026-12-25T09:00:00.000Z",
  });
  assert.ok(
    !/[^\x20-\x7e\n]/.test(text),
    `the report carries a character outside printable ASCII: ${JSON.stringify(text.slice(0, 160))}`,
  );
  const rows = text.split("\n").filter((line) => /^\[[X ]] A\d+ /.test(line));
  assert.equal(rows.length, 3, `the report painted ${rows.length} of 3 rows`);
  assert.deepEqual(rows.map((line) => line.slice(0, 3)), ["[X]", "[ ]", "[X]"]);
  // The column legend must sit over its columns and must never read as a row line: the served harness counts
  // the [X] and [ ] lines to prove step 5's tick state reached the file, and a legend that opened with a mark
  // would be counted as a fourth row. Measured on this document, not asserted in prose.
  const legend = text.split("\n").find((line) => line.includes("ACTIVITY"));
  assert.ok(legend !== undefined, "the report lost its column legend");
  assert.doesNotMatch(legend ?? "", /^\[(X| )\]/, "the legend opens like a row line");
  assert.equal(legend?.indexOf("ACTIVITY"), 4, "the legend does not sit over the activity column");
  assert.equal(
    text.split("\n").filter((line) => /^\[(X| )\] /.test(line)).length,
    3,
    "mark-shaped lines are not exactly the rows the report painted",
  );
  assert.ok(rows.every((line) => /duration_value=/.test(line) && /rev \d+$/.test(line)), JSON.stringify(rows));
  assert.match(text, /Selected: 2 of 3 rows/);
  assert.match(text, /3 matched, 0 unchanged, 3 rows shown/);
  // The Persian label is in the file, as escapes rather than as bytes a plain editor would eat.
  assert.match(text, /\\u06A9/);
  assert.equal(asciiReportText("A\r\nK\u{1F600}\t"), "A K\\uD83D\\uDE00 ", "asciiReportText reorders or drops characters");
  assert.equal(asciiReportText("A\r\nB").length, 3, "a CRLF run must collapse to one space, not two");
  assert.equal(reportFileName("Witness drive — statement 1"), "Witness-drive-statement-1.txt");
  assert.equal(reportFileName("کف‌سازی"), `global-change-report${GLOBAL_CHANGE_REPORT_FILE_SUFFIX}`);
  assert.deepEqual(
    [...selectionInPreviewOrder({ rows: [{ activity_id: "A142" }, { activity_id: "A140" }] } as never, new Set(["A140", "A142"]))],
    ["A142", "A140"],
    "the selection follows the report's order, not the order the boxes were ticked",
  );
});

test("CB-68 Save to File hands the report over and stamps which branch wrote it", async () => {
  const saved: { name?: string; types?: unknown; text?: string } = {};
  const holder = globalThis as unknown as { showSaveFilePicker?: (options: Record<string, unknown>) => Promise<unknown> };
  holder.showSaveFilePicker = async (options) => {
    saved.name = options.suggestedName as string;
    saved.types = options.types;
    let buffer = "";
    return {
      createWritable: async () => ({
        write: async (data: string) => { buffer += data; },
        close: async () => { saved.text = buffer; },
      }),
    };
  };
  try {
    const view = await driveToReport();
    assert.doesNotMatch(buttonTag(view.html(), "save-report"), /disabled/);
    assert.match(view.html(), /data-gchange-report-mode=""/);
    view.click({ gchangeAction: "save-report" });
    await settle();
    assert.ok(saved.text, "Save to File never reached a writable");
    assert.ok(saved.name?.endsWith(GLOBAL_CHANGE_REPORT_FILE_SUFFIX), `the report file is named ${JSON.stringify(saved.name)}`);
    assert.ok(!/[^\x20-\x7e\n]/.test(saved.text ?? ""), "the saved document is not ASCII");
    assert.match(saved.text ?? "", /\[X\] A140/);
    assert.deepEqual(saved.types, [{ description: "Global Change report", accept: { "text/plain": [".txt"] } }]);
    assert.match(view.html(), /data-gchange-report-mode="picker"/);
    assert.match(view.html(), /Report saved/);
    assert.equal(applyBodies(view).length, 0, "saving the report is not a write to the project");
  } finally {
    delete holder.showSaveFilePicker;
  }
});

test("CB-68 step 7's Cancel Changes drops the report and says nothing was written", async () => {
  const view = await driveToReport();
  view.change({ gchangeAction: "select-row", activityId: "A141" }, "", { checked: false });
  await settle();
  view.click({ gchangeAction: "cancel-preview" });
  await settle();
  assert.equal(applyBodies(view).length, 0, "cancel posted an apply");
  assert.doesNotMatch(view.html(), /data-gchange-preview-rows/);
  assert.match(view.html(), /data-gchange-preview-empty/);
  assert.match(view.html(), /were not committed/);
  assert.match(stepRow(view.html(), 0), /data-gchange-action="apply-step"[^>]*disabled/);
});

/**
 * CB-68f. The refusal at workspace-global-changes.ts:2253 has no pointer path in a served window:
 * renderReportToolbar is called from renderPreviewTable's preview branch (:1446), so Cancel Changes leaves
 * with the report and a second press cannot be aimed at it - witness run 51740376448 measured exactly that
 * and global-change-v26.mjs scenario 18 now asserts the structural guard instead. What the handler still
 * owes is the sentence for a click that arrives with no report, so it is witnessed here, where a click can
 * be dispatched against the state (the same technique "CB-68 an empty selection shuts the commit and a
 * scripted click writes nothing" uses).
 */
test("CB-68f a cancel with no report on screen refuses in words", async () => {
  const view = await driveToReport();
  view.click({ gchangeAction: "cancel-preview" });
  await settle();
  assert.doesNotMatch(view.html(), /data-gchange-action="cancel-preview"/, "the control survived its own cancel");
  view.click({ gchangeAction: "cancel-preview" });
  await settle();
  assert.match(view.html(), /There is no report to cancel\./);
  assert.doesNotMatch(view.html(), /were not committed/, "the refusal restated the report it just said was gone");
  assert.equal(applyBodies(view).length, 0, "a report-less cancel press reached the engine");
});

test("CB-68 the ceiling paragraph no longer claims a selection this build now makes", async () => {
  const view = await openDefinition();
  // The fixture's catalogue still serves the retired flag, exactly as an older register would.
  assert.match(view.html(), /This build does not offer:/);
  assert.match(view.html(), /no Else branch/);
  assert.match(view.html(), /no functions/);
  assert.doesNotMatch(view.html(), /all-or-nothing/, "the window re-learned a ceiling CB-68 closed");
});

test("CB-68 a selection the engine never painted is read back in the contract's own words", async () => {
  const view = await driveToReport({
    extra: {
      [`POST ${ENGINE}`]: () => ({
        ok: false,
        error: {
          available_actions: [], code: "GLOBAL_CHANGE_SELECTION_UNKNOWN",
          message_key: "error.global_change.selection_unknown", retryable: false,
        },
      }),
    },
  });
  view.click({ gchangeAction: "apply-step", position: "0" });
  await settle();
  assert.match(stepRow(view.html(), 0), /data-state="refused"/);
  assert.match(view.html(), /names a row this preview never showed/);
  assert.equal(applyBodies(view).length, 1, "the refusal retried on the spent token");
  assert.doesNotMatch(view.html(), /data-gchange-preview-rows/, "a spent token stayed on screen");
});


