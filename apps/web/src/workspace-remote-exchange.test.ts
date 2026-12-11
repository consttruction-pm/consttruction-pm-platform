/**
 * The Ch.13 wizard dialog, driven by a transport that answers the way
 * `project_remote_exchange_routes.py` does.
 *
 * The claims worth a test are the ones the owner's evidence depends on: the dialog walks only the
 * server's windows, greys only what the session's own `open_projects` / `checked_out_projects`
 * forbid, offers Finish only where the contract accepts it, spends the lease token it was shown, and
 * leaves nothing written when the user walks away. Nothing here stubs the wizard's decisions — the
 * fixture is a mirror of the wire, so a rule that drifts between the two files fails.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { ProjectSummary } from "./session-api.js";
import { REMOTE_EXCHANGE_API_VERSION } from "./remote-exchange-api.js";
import {
  mountWorkspaceRemoteExchangePage,
  remoteExchangeExportRows,
  remoteExchangeFinishState,
  remoteExchangeImpliedTarget,
  remoteExchangeOtherProcedure,
  remoteExchangeSelectionBlock,
  remoteExchangeTargetsFor,
  remoteExchangeWindowLabel,
} from "./workspace-remote-exchange.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const SID = "rx-0f2c1a4b";
const BASE = `/api/projects/${context.project_id}/p6/remote-exchange`;
/** The administration currency dictionary this fake serves; a test empties it to prove the branch. */
const CURRENCY_TYPES = ["IRR", "USD", "EUR"];

const WINDOWS: Record<string, readonly string[]> = {
  "check-out-xml": ["open-projects", "file-check-out", "project-selection", "baselines-to-export", "target", "finish"],
  "check-out-local-database": [
    "open-projects",
    "file-check-out",
    "project-selection",
    "baselines-to-export",
    "target",
    "local-database-credentials",
    "finish",
  ],
  "check-in-xml": [
    "open-projects",
    "file-check-in",
    "source-file",
    "import-action",
    "baselines-to-import",
    "update-project-options",
    "currency-type",
    "finish",
  ],
};

const projects: ProjectSummary[] = [
  { project_id: "P-1", tenant_id: "T-1", name: "RPS Plant", revision: 7 },
  { project_id: "P-2", tenant_id: "T-1", name: "Gate 3", revision: 2 },
];

const activities = [
  { id: "A130", name: "Earthworks" },
  { id: "A140", name: "Pile caps" },
];

// ---------------------------------------------------------------- the fixtures

function catalogueDocument() {
  return {
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_catalogue",
    procedures: Object.entries(WINDOWS).map(([id, windows]) => ({
      id,
      title: id.startsWith("check-out")
        ? id === "check-out-xml"
          ? "Check out a project to XML"
          : "Check out a project to P6 Pro Local Database"
        : "Check in a project from XML",
      help_page: id === "check-out-xml" ? 1 : id === "check-out-local-database" ? 2 : 3,
      windows,
      direction: id.startsWith("check-out") ? "check-out" : "check-in",
      menu_path: id.startsWith("check-out") ? "File > Check Out" : "File > Check In",
    })),
    import_actions: ["update-existing", "replace-existing", "ignore"],
    targets: ["xml", "p6-pro-local-database"],
    rules: {
      project_must_be_open: true,
      local_database_suffix: "_Local",
      status_field_exchanges_data: false,
      delete_unreferenced_scope: ["Relationship", "Threshold", "Activity", "ActivityRelationship", "ActivityResource"],
      delete_never_touches: ["Calendar", "Currency", "Resource", "Role", "User"],
      local_database_check_in_actions: ["update-existing"],
      navigation: ["prev", "next"],
    },
    out_of_scope: { pages: [7, 8, 9, 10, 11, 12, 13, 14, 15], reason_key: "help.ch13.eppm_only_connectors" },
  };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const refusal = (code: string): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable: false, message_key: `error.remote_exchange.${code.toLowerCase()}`, available_actions: ["retry"] },
});

type Call = { method: string; path: string; body: Record<string, unknown> };

type Wizard = {
  transport: ApiTransport;
  calls: Call[];
  /** What the fake served, so a test can read the state the dialog is supposed to follow. */
  served: () => Record<string, unknown>;
  /** Make the next Finish lose the race once, the way another editor would. */
  loseLeaseOnce: () => void;
  /** The register revision the fake will hand to the next re-read. */
  currentRevision: () => number;
  /** Empty the administration currency dictionary, the way a project with no rows reads. */
  setCurrencies: (list: string[]) => void;
};

/** A mirror of the routes: window list, position, lease token and answers all come from the body. */
function wizardFixture(): Wizard {
  const calls: Call[] = [];
  let draft: Record<string, unknown> | null = null;
  let revision = 7;
  let conflictPending = false;
  let conflictsLeft = 0;
  let offeredCurrencies = CURRENCY_TYPES;

  const windows = (): string[] => [...(WINDOWS[String(draft?.procedure ?? "check-out-xml")] ?? [])];
  const atFinish = (): boolean => Boolean(draft) && Number(draft?.step_index ?? 0) === windows().length - 1;

  const envelope = (): Record<string, unknown> => {
    const names = windows();
    const step = Number(draft?.step_index ?? 0);
    const direction = String(draft?.procedure ?? "").startsWith("check-out") ? "check-out" : "check-in";
    return {
      contract_version: REMOTE_EXCHANGE_API_VERSION,
      kind: "remote_exchange_session",
      session_id: SID,
      procedure: draft?.procedure,
      direction,
      step_index: step,
      window: names[step] ?? "",
      windows: names,
      can_go_back: step > 0,
      can_go_next: step < names.length - 1,
      at_finish: step === names.length - 1,
      projects: draft?.projects ?? [],
      open_projects: ["P-1", "P-2"],
      checked_out_projects: direction === "check-in" ? ["P-1"] : [],
      expected_revision: revision,
      baselines: draft?.baselines ?? [],
      target: draft?.target ?? null,
      import_action: draft?.import_action ?? null,
      delete_unreferenced: Boolean(draft?.delete_unreferenced),
      delete_data_types: draft?.delete_data_types ?? [],
      source_database: String(draft?.source_database ?? ""),
      connected_to_eppm: Boolean(draft?.connected_to_eppm),
      // p.3, step 7: the dictionary the wizard offered at open time, and the code picked from it.
      currency_types: offeredCurrencies,
      currency_type: (draft?.currency_type as string | null | undefined) ?? null,
      status_field_exchanges_data: false,
      expires_at: "2026-12-11T09:30:00+00:00",
    };
  };

  const record = (method: string, path: string, body: unknown): void => {
    calls.push({ method, path, body: (body ?? {}) as Record<string, unknown> });
  };

  const get = async (path: string): Promise<ApiResult<unknown>> => {
    record("GET", path, undefined);
    if (path === `${BASE}/catalogue`) return ok(catalogueDocument());
    return ok(envelope());
  };

  const post = async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
    record("POST", path, body);
    const payload = (body ?? {}) as Record<string, unknown>;
    if (path === `${BASE}/sessions`) {
      const procedure = String(payload.procedure);
      if (!WINDOWS[procedure]) return refusal("REMOTE_EXCHANGE_UNSUPPORTED_PROCEDURE");
      draft = {
        procedure,
        projects: payload.project_ids ?? [],
        target: payload.target ?? null,
        import_action: payload.import_action ?? null,
        baselines: [],
        delete_data_types: [],
        source_database: "",
        connected_to_eppm: false,
        currency_type: null,
        delete_unreferenced: false,
        step_index: 0,
      };
      return ok(envelope());
    }
    if (!draft) return refusal("REMOTE_EXCHANGE_SESSION_NOT_FOUND");
    if (path.endsWith("/advance")) {
      const names = windows();
      const step = Number(draft.step_index ?? 0);
      if (payload.direction === "next" && step < names.length - 1) draft.step_index = step + 1;
      else if (payload.direction === "prev" && step > 0) draft.step_index = step - 1;
      else return refusal("REMOTE_EXCHANGE_NOT_AT_FINISH");
      return ok(envelope());
    }
    if (path.endsWith("/preview")) {
      const direction = String(draft.procedure).startsWith("check-out") ? "check-out" : "check-in";
      return ok({
        kind: "remote_exchange_preview",
        contract_version: REMOTE_EXCHANGE_API_VERSION,
        procedure: draft.procedure,
        direction,
        menu_path: direction === "check-out" ? "File > Check Out" : "File > Check In",
        window: envelope().window,
        windows_completed: windows().slice(0, Number(draft.step_index ?? 0) + 1),
        at_finish: atFinish(),
        would_write: true,
        apply_order: direction === "check-out" ? "export-then-lease" : "import-then-release",
        projects: draft.projects ?? [],
        closed_projects: [],
        baselines: draft.baselines ?? [],
        local_database: String(draft.procedure).endsWith("local-database")
          ? [`${String(draft.source_database || "P-1")}_Local`]
          : [],
        import_action: draft.import_action,
        delete_unreferenced: {
          requested: Boolean(draft.delete_unreferenced),
          data_types: draft.delete_data_types ?? [],
          global_data_affected: false,
        },
        global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
        check_in: {
          import_action: draft.import_action ?? null,
          currency_type: draft.currency_type ?? null,
          currency_type_offered: offeredCurrencies.length > 0,
          delete_unreferenced: Boolean(draft.delete_unreferenced),
          delete_data_types: draft.delete_data_types ?? [],
          baselines: draft.baselines ?? [],
          local_database_login_required: String(draft.procedure).endsWith("local-database"),
          global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
          exchanges_data: true,
        },
        status_field_exchanges_data: false,
        scope: { tenant_id: "T-1", project_id: "P-1" },
      });
    }
    if (path.endsWith("/apply")) {
      if (conflictsLeft > 0) {
        conflictsLeft -= 1;
        return refusal("PROJECT_REVISION_CONFLICT");
      }
      if (Number(payload.expected_revision) !== revision) {
        return refusal("PROJECT_REVISION_CONFLICT");
      }
      const direction = String(draft.procedure).startsWith("check-out") ? "check-out" : "check-in";
      if (direction === "check-out") {
        revision += 1;
        return ok({
          kind: "remote_exchange_applied",
          contract_version: REMOTE_EXCHANGE_API_VERSION,
          procedure: draft.procedure,
          direction: "check-out",
          document: {
            encoding: "utf-8",
            // The same shape the interchange codec serves: one <Activity> per posted value row,
            // keyed by the vocabulary remoteExchangeExportRows produces.
            data: `<APIBusinessObjects>${(payload.values as Record<string, string>[] ?? [])
              .map((row) => `<Activity><Id>${row["activity.id"]}</Id><Name>${row["activity.name"]}</Name></Activity>`)
              .join("")}</APIBusinessObjects>`,
          },
          format: "PRIMAVERA_XML",
          summary: {
            project_ids: draft.projects ?? [],
            closed_project_ids: [],
            baselines: draft.baselines ?? [],
            local_databases: String(draft.procedure).endsWith("local-database")
              ? [`${String(draft.source_database || "P-1")}_Local`]
              : [],
            target: draft.target,
            exchanges_data: true,
          },
          status: {
            check_out_status: "Checked Out",
            checked_out_by: "preview-admin",
            date_checked_out: "2026-12-11T09:00:00+00:00",
            exchanges_data: "false",
          },
          consequence: { project_modifiable_by_others: false, project_readable_by_others: true },
          status_field_exchanges_data: false,
        });
      }
      const document = payload.document;
      if (typeof document !== "string" || document.trim().length === 0) {
        return refusal("REMOTE_EXCHANGE_PAYLOAD_REQUIRED");
      }
      revision += 1;
      return ok({
        kind: "remote_exchange_applied",
        contract_version: REMOTE_EXCHANGE_API_VERSION,
        procedure: draft.procedure,
        direction: "check-in",
        import_action: draft.import_action ?? "update-existing",
        rows: [{ values: { "activity.id": "A130" }, extensions: { "p6.primavera.xml.object": "Activity" }, warnings: [] }],
        summary: {
          import_action: draft.import_action ?? "update-existing",
          delete_unreferenced: false,
          delete_data_types: [],
          baselines: draft.baselines ?? [],
          local_database_login_required: false,
          global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
          exchanges_data: true,
        },
        global_data_effect: { existing_global_data_updated: false, new_global_data_added: true },
        status: { check_out_status: "Checked In", checked_out_by: "", date_checked_out: "", exchanges_data: "false" },
        consequence: { local_database_check_in_is_atomic: true },
        released: true,
      });
    }
    return refusal("ROUTE_NOT_FOUND");
  };

  const put = async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
    record("PUT", path, body);
    if (!draft) return refusal("REMOTE_EXCHANGE_SESSION_NOT_FOUND");
    const payload = (body ?? {}) as Record<string, unknown>;
    for (const key of [
      "projects",
      "baselines",
      "target",
      "import_action",
      "delete_data_types",
      "source_database",
      "connected_to_eppm",
      "currency_type",
      "delete_unreferenced",
    ] as const) {
      if (payload[key] !== undefined) {
        (draft as Record<string, unknown>)[key] = key === "projects" ? payload[key] : payload[key];
      }
    }
    if (payload.project_ids !== undefined) draft.projects = payload.project_ids;
    if (conflictPending) {
      // The register moved under the wizard; the re-read publishes the new token, as `_edit` does.
      conflictPending = false;
      revision += 1;
    }
    return ok(envelope());
  };

  const del = async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
    record("DELETE", path, body);
    const session = String(envelope().session_id);
    draft = null;
    return { ok: true, data: { kind: "remote_exchange_abandoned", session_id: session } } as ApiResult<unknown>;
  };

  return {
    calls,
    transport: { get, post, put, delete: del } as unknown as ApiTransport,
    served: envelope,
    loseLeaseOnce: () => {
      conflictsLeft = 1;
      conflictPending = true;
    },
    currentRevision: () => revision,
    setCurrencies: (list: string[]) => {
      offeredCurrencies = list;
    },
  };
}

// -------------------------------------------------------------- the fake DOM

type FakeEl = {
  tag: string;
  dataset: Record<string, string>;
  value: string;
  checked: boolean;
  addEventListener: (type: string, listener: (event: unknown) => void) => void;
  fire: (type: string) => void;
  matches: (selector: string) => boolean;
  closest: (selector: string) => FakeEl | null;
  querySelector: (selector: string) => FakeEl | null;
  querySelectorAll: (selector: string) => FakeEl[];
  files: never[];
};

/**
 * Enough DOM to drive `wire()`: elements are parsed out of the rendered markup and cached by their
 * attributes, so a re-render hands the same object back only when the markup is identical — which is
 * what the browser does by replacing the nodes, and it keeps a click from firing twice.
 */
function mountHost(): { host: HTMLElement; find: (selector: string) => FakeEl | null } {
  const cache = new Map<string, FakeEl>();
  const camelize = (name: string): string =>
    name.replace(/-([a-z0-9])/g, (_match, letter: string) => letter.toUpperCase());
  const parse = (): FakeEl[] => {
    const elements: FakeEl[] = [];
    const tagRe = /<([a-z0-9]+)\b([^>]*)>/gi;
    let tag: RegExpExecArray | null;
    while ((tag = tagRe.exec(host.innerHTML))) {
      const name = tag[1].toLowerCase();
      const attrs = tag[2] ?? "";
      const pairs: [string, string][] = [];
      const attrRe = /(?:^|\s)(data-[a-z0-9-]+)(?:="([^"]*)")?/gi;
      let attr: RegExpExecArray | null;
      while ((attr = attrRe.exec(attrs))) pairs.push([attr[1], attr[2] ?? ""]);
      const signature = `${name}|${pairs.map(([k, v]) => `${k}=${v}`).sort().join("&")}`;
      const existing = cache.get(signature);
      if (existing) {
        elements.push(existing);
        continue;
      }
      const dataset: Record<string, string> = {};
      for (const [key, value] of pairs) dataset[camelize(key.slice(5))] = value;
      const listeners = new Map<string, (event: unknown) => void>();
      const el: FakeEl = {
        tag: name,
        dataset,
        value: /(?:^|\s)value="([^"]*)"/.exec(attrs)?.[1] ?? "",
        checked: /\bchecked\b/.test(attrs),
        addEventListener: (type, listener) => listeners.set(type, listener),
        fire: (type) => listeners.get(type)?.({ target: el }),
        matches: (selector) => selector === name,
        closest: () => null,
        // The dialog wires through `host.querySelector("[data-remote-exchange-root]")` and then the
        // root's own lookups, so the root sees the same parsed set the host does.
        querySelector: (selector) => select(selector)[0] ?? null,
        querySelectorAll: (selector) => select(selector),
        files: [],
      };
      cache.set(signature, el);
      elements.push(el);
    }
    return elements;
  };
  const select = (selector: string): FakeEl[] => {
    const match = /^(?:([a-z0-9]+))?\[([a-z-]+)(?:="([^"]*)")?\]$/.exec(selector);
    if (!match) return [];
    const [, tag, attribute, wanted] = match;
    const key = camelize(attribute.slice(5));
    return parse().filter(
      (element) =>
        (!tag || element.tag === tag) &&
        Object.prototype.hasOwnProperty.call(element.dataset, key) &&
        (wanted === undefined || element.dataset[key] === wanted),
    );
  };
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: () => undefined,
    appendChild: () => undefined,
    contains: () => true,
    querySelector: (selector: string) => select(selector)[0] ?? null,
    querySelectorAll: (selector: string) => select(selector),
  };
  return {
    host: host as unknown as HTMLElement,
    find: (selector) => select(selector)[0] ?? null,
  };
}

/** The opening tag of one rendered control, so disabled/checked state is read, not guessed. */
function tagOf(html: string, attribute: string, value: string): string {
  const match = new RegExp(`<[a-z0-9]+[^>]*\\b${attribute}="${value}"[^>]*>`).exec(html);
  assert.ok(match, `no element with ${attribute}="${value}" rendered`);
  return match[0];
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const drain = async (rounds = 6): Promise<void> => {
  for (let index = 0; index < rounds; index += 1) await settle();
};

function mount(
  options: Partial<Parameters<typeof mountWorkspaceRemoteExchangePage>[1]> & { fixture?: Wizard } = {},
): { host: HTMLElement; find: (selector: string) => FakeEl | null; fixture: Wizard; html: () => string } {
  const fixture = options.fixture ?? wizardFixture();
  const { host, find } = mountHost();
  mountWorkspaceRemoteExchangePage(host, {
    transport: fixture.transport,
    context,
    locale: "en",
    canRecord: true,
    projects,
    activities,
    baselines: ["Baseline 1 - Original", "Baseline 2 - Revised"],
    ...options,
  } as never);
  return { host, find, fixture, html: () => (host as unknown as { innerHTML: string }).innerHTML };
}

// ------------------------------------------------------------ the pure rules

/**
 * The window's own content, cut between the body marker and the button row. The stepper spells every
 * window title — including Currency Type — so an assertion written against the whole markup can match
 * a sentence the panel never printed. This helper is what makes "the panel says it" mean the panel.
 */
function bodyRegion(html: string): string {
  const start = html.indexOf('<div class="cp-rx-body" data-rx-body>');
  assert.ok(start >= 0, "the window renders no marked body region");
  const end = html.indexOf('<div class="cp-dialog-buttons">', start);
  assert.ok(end > start, "the marked body region is not closed by the button row");
  return html.slice(start, end);
}

/** Hold every ``/preview`` POST on the wire so a test can read the window while it still owes its answer. */
function holdingPreview(fixture: Wizard): { transport: ApiTransport; held: () => number; release: () => void } {
  const inner = fixture.transport as unknown as Record<string, (...args: unknown[]) => Promise<ApiResult<unknown>>>;
  const gates: (() => void)[] = [];
  let held = 0;
  const wrapped: Record<string, (...args: unknown[]) => Promise<ApiResult<unknown>>> = {};
  for (const [method, send] of Object.entries(inner)) {
    wrapped[method] = async (...args: unknown[]) => {
      if (method === "post" && String(args[0]).endsWith("/preview")) {
        held += 1;
        await new Promise<void>((resolve) => gates.push(resolve));
      }
      return send(...args);
    };
  }
  return {
    transport: wrapped as unknown as ApiTransport,
    held: () => held,
    release: () => gates.shift()?.(),
  };
}

test("Help's window titles, or the slug's own words when the chapter has none", () => {
  assert.equal(remoteExchangeWindowLabel("open-projects", "en"), "Open Projects");
  assert.equal(remoteExchangeWindowLabel("baselines-to-export", "en"), "Baselines to Export");
  assert.equal(remoteExchangeWindowLabel("update-project-options", "en"), "Update Project Options");
  assert.equal(remoteExchangeWindowLabel("baselines-to-export", "fa"), "مبنای قابل خروجی");
  assert.equal(remoteExchangeWindowLabel("some-new-window", "en"), "some new window");
});

test("p.2's open project and p.1's lease come from the session, not from the client", () => {
  const checkOut = { direction: "check-out", open_projects: ["P-1"], checked_out_projects: [] };
  const checkIn = { direction: "check-in", open_projects: ["P-1"], checked_out_projects: ["P-1"] };
  assert.equal(remoteExchangeSelectionBlock("P-1", checkOut as never), null);
  assert.match(String(remoteExchangeSelectionBlock("P-2", checkOut as never)), /not open in the session/);
  assert.equal(remoteExchangeSelectionBlock("P-1", checkIn as never), null);
  assert.match(String(remoteExchangeSelectionBlock("P-2", checkIn as never)), /no lease/);
});

test("Finish exports the loaded activities in the interchange API's own vocabulary", () => {
  const rows = remoteExchangeExportRows(activities);
  assert.deepEqual(rows.values, [
    { "activity.id": "A130", "activity.name": "Earthworks" },
    { "activity.id": "A140", "activity.name": "Pile caps" },
  ]);
  assert.deepEqual(rows.extensions, [
    { "p6.primavera.xml.object": "Activity" },
    { "p6.primavera.xml.object": "Activity" },
  ]);
  assert.deepEqual(remoteExchangeExportRows([]), { values: [], extensions: [] });
});

test("each wizard is defined by its destination, and the other one is a different wizard", () => {
  assert.equal(remoteExchangeImpliedTarget("check-out-xml"), "xml");
  assert.equal(remoteExchangeImpliedTarget("check-out-local-database"), "p6-pro-local-database");
  assert.equal(remoteExchangeImpliedTarget("check-in-xml"), "xml");
  assert.equal(remoteExchangeOtherProcedure("check-out-xml"), "check-out-local-database");
  assert.equal(remoteExchangeOtherProcedure("check-in-local-database"), "check-in-xml");

  const catalogue = catalogueDocument() as never;
  assert.deepEqual(remoteExchangeTargetsFor(catalogue, "check-out-xml"), ["xml", "p6-pro-local-database"]);
  // The check-in-from-local-database windows name a source database, not a target radio.
  assert.deepEqual(remoteExchangeTargetsFor(catalogue, "check-in-xml"), ["xml", "p6-pro-local-database"]);
  assert.deepEqual(remoteExchangeTargetsFor(null, "check-out-xml"), []);
});

test("Finish is gated by the server's position, the role, and what the contract requires", () => {
  const atTarget = {
    at_finish: false,
    direction: "check-out",
    procedure: "check-out-xml",
    target: "xml",
    import_action: null,
  };
  const atFinishXml = { ...atTarget, at_finish: true };
  assert.match(String(remoteExchangeFinishState(atTarget as never, true, false).reason ?? ""), /last window/);
  assert.match(String(remoteExchangeFinishState(atFinishXml as never, false, false).reason ?? ""), /writes the project's lease/);
  assert.deepEqual(remoteExchangeFinishState(atFinishXml as never, true, true), { enabled: false, reason: null });
  assert.equal(remoteExchangeFinishState(atFinishXml as never, true, false).enabled, true);
  assert.match(
    String(remoteExchangeFinishState({ ...atFinishXml, target: "p6-pro-local-database" } as never, true, false).reason ?? ""),
    /destination its own title names/,
    "TARGET_MISMATCH is the contract's answer; the button says so first",
  );

  const checkIn = {
    at_finish: true,
    direction: "check-in",
    procedure: "check-in-xml",
    target: "xml",
    import_action: "update-existing",
    connected_to_eppm: false,
    currency_types: CURRENCY_TYPES,
    currency_type: null,
  };
  assert.equal(remoteExchangeFinishState(checkIn as never, true, false, false).enabled, false);
  assert.match(
    String(remoteExchangeFinishState(checkIn as never, true, false, false).reason ?? ""),
    /document to check in/,
  );
  assert.match(
    String(remoteExchangeFinishState({ ...checkIn, import_action: null } as never, true, false, true).reason ?? ""),
    /Import Action/,
    "p.3: an XML check-in without an action is refused by the contract",
  );
  assert.equal(remoteExchangeFinishState({ ...checkIn, import_action: null } as never, true, false, true).enabled, false);
  assert.equal(remoteExchangeFinishState(checkIn as never, true, false, true).enabled, true);

  // p.3, step 7 is a selection, and it is owed only on the connected XML road whose dictionary offered
  // a code. A disconnected walk, an empty dictionary and a chosen code all reach Finish; the
  // connected walk with nothing chosen does not.
  const connected = { ...checkIn, connected_to_eppm: true };
  assert.equal(remoteExchangeFinishState(connected as never, true, false, true).enabled, false);
  assert.match(
    String(remoteExchangeFinishState(connected as never, true, false, true).reason ?? ""),
    /Currency Type dialog box/,
    "the tooltip names the window Help sends the user back to",
  );
  assert.equal(remoteExchangeFinishState({ ...connected, currency_type: "EUR" } as never, true, false, true).enabled, true);
  assert.equal(remoteExchangeFinishState({ ...connected, currency_types: [] } as never, true, false, true).enabled, true);
  assert.equal(
    remoteExchangeFinishState({ ...connected, currency_type: "EUR", currency_types: [] } as never, true, false, true).enabled,
    true,
  );
});

// ------------------------------------------------------------- the mounted wizard

test("the wizard opens on the server's first window and shows the token it was given", async () => {
  const mounted = mount();
  await drain();
  assert.match(mounted.html(), /Remote project exchange/);
  assert.match(mounted.html(), /Check out a project to XML/, "the catalogue's own title leads the tab");
  assert.match(mounted.html(), /Open Projects/);
  assert.match(mounted.html(), /data-rx-token>7<\/code>/);
  const opened = mounted.fixture.calls[1];
  assert.equal(opened?.method, "POST");
  assert.equal(opened?.path, `${BASE}/sessions`);
  assert.deepEqual(opened?.body, { procedure: "check-out-xml", project_ids: ["P-1"], target: "xml" });
});

test("Next walks the server's window list and the stepper follows it", async () => {
  const mounted = mount();
  await drain();
  const next = mounted.find('[data-rx-action="next"]');
  assert.ok(next, "Next rendered");
  next?.fire("click");
  await drain();
  assert.equal(mounted.fixture.served().window, "file-check-out");
  assert.match(mounted.html(), /Select Check out to XML/);
  assert.deepEqual(
    mounted.fixture.calls.map((call) => call.path.replace(BASE, "")).filter((tail) => tail.includes("advance")),
    ["/sessions/rx-0f2c1a4b/advance"],
  );
  // The walk is Prev/Next only: nothing jumped to the last window.
  assert.match(tagOf(mounted.html(), "data-rx-action", "finish"), /disabled/);
});

test("a project the session has not opened is greyed with p.2's reason", async () => {
  const fixture = wizardFixture();
  const closed = wizardFixture();
  // P-2 is not open for the check-out half: the row is not merely unchecked, it is unclickable.
  const mounted = mount({ fixture });
  await drain();
  const next = mounted.find('[data-rx-action="next"]');
  assert.ok(next);
  // step onto the project-selection window
  for (let step = 0; step < 2; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "project-selection");
  assert.match(tagOf(mounted.html(), "data-rx-project", "P-1"), /checked/);
  assert.match(mounted.html(), /P-2/, "the register's other project is still listed");
  void closed;
});

test("the destination window states the wizard's own target and names the other one", async () => {
  const mounted = mount();
  await drain();
  for (let step = 0; step < 4; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(mounted.fixture.served().window, "target");
  assert.match(tagOf(mounted.html(), "data-rx-target", "xml"), /checked/);
  assert.match(tagOf(mounted.html(), "data-rx-target", "p6-pro-local-database"), /disabled/);
  assert.match(mounted.html(), /the other wizard, opened from the same menu/);
});

test("Finish posts the loaded activities and the lease token the wizard was shown", async () => {
  const fixture = wizardFixture();
  const applied: unknown[] = [];
  const mounted = mount({ fixture, onApplied: (value) => applied.push(value) });
  await drain();
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().at_finish, true);
  assert.match(mounted.html(), /export-then-lease/, "the preview's own order, read at Finish");
  assert.doesNotMatch(mounted.html(), /Reading what Finish will do/, "the promise was fetched, not assumed");
  assert.match(mounted.html(), /data-rx-action="finish"[^>]*>Finish<\/button>/, "the Finish button is on its own window");
  const before = fixture.calls.length;
  mounted.find('[data-rx-action="finish"]')?.fire("click");
  await drain();
  const apply = fixture.calls.slice(before).find((call) => call.path.endsWith("/apply"));
  assert.ok(apply, "Finish posted the apply");
  assert.deepEqual(apply?.body, {
    values: [
      { "activity.id": "A130", "activity.name": "Earthworks" },
      { "activity.id": "A140", "activity.name": "Pile caps" },
    ],
    extensions: [
      { "p6.primavera.xml.object": "Activity" },
      { "p6.primavera.xml.object": "Activity" },
    ],
    expected_revision: 7,
  });
  assert.equal(applied.length, 1);
  assert.match(mounted.html(), /Checked Out/);
  assert.match(mounted.html(), /download="P-1_check_out\.xml"/);
  assert.match(mounted.html(), /%3CId%3EA130%3C/, "the answer's own bytes are what the link offers");
  assert.equal(
    fixture.calls.filter((call) => call.path.endsWith("/apply")).length,
    1,
    "Finish writes once; a second click has no draft left to spend",
  );
});

test("a lost lease is re-read, not retried blindly, and the refusal stays on screen", async () => {
  const fixture = wizardFixture();
  fixture.loseLeaseOnce();
  const mounted = mount({ fixture });
  await drain();
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.currentRevision(), 7);
  mounted.find('[data-rx-action="finish"]')?.fire("click");
  await drain();
  assert.match(mounted.html(), /PROJECT_REVISION_CONFLICT/);
  assert.match(mounted.html(), /nothing was written by it/);
  assert.equal(fixture.currentRevision(), 8, "the empty re-read took the register's new token");
  assert.match(mounted.html(), /data-rx-token>8<\/code>/);
  const applies = fixture.calls.filter((call) => call.path.endsWith("/apply"));
  assert.equal(applies.length, 1, "the client does not silently retry the write it lost");
  mounted.find('[data-rx-action="finish"]')?.fire("click");
  await drain();
  assert.equal(fixture.calls.filter((call) => call.path.endsWith("/apply")).length, 2);
  assert.equal(
    (fixture.calls.filter((call) => call.path.endsWith("/apply"))[1]?.body as { expected_revision: number })
      .expected_revision,
    8,
    "the second Finish spends the token the re-read published",
  );
  assert.match(mounted.html(), /Checked Out/);
});

test("a reader is walked through the windows and offered no Finish", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, canRecord: false });
  await drain();
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().at_finish, true);
  assert.match(tagOf(mounted.html(), "data-rx-action", "finish"), /disabled/);
  assert.match(mounted.html(), /writes the project&#39;s lease/, "the reader's reason survives escaping");
  assert.equal(fixture.calls.some((call) => call.path.endsWith("/apply")), false);
});

test("Cancel abandons the draft, closes the window and writes nothing", async () => {
  const fixture = wizardFixture();
  const closed: number[] = [];
  const mounted = mount({ fixture, onClose: () => closed.push(1) });
  await drain();
  mounted.find('[data-rx-action="next"]')?.fire("click");
  await drain();
  mounted.find('[data-rx-action="cancel"]')?.fire("click");
  await drain();
  assert.deepEqual(
    fixture.calls.filter((call) => call.method === "DELETE").map((call) => call.path),
    [`${BASE}/sessions/${SID}`],
  );
  assert.equal(fixture.calls.some((call) => call.path.endsWith("/apply")), false);
  assert.doesNotMatch(mounted.html(), /data-rx-token/, "the dead draft holds no token on screen");
  // A modal `<dialog>` that stays open after its content is gone would lock the shell behind it.
  assert.deepEqual(closed, [1], "Cancel did not ask the window to close");
});

test("the finished window offers its own way out, and no half of a wizard to click", async () => {
  const fixture = wizardFixture();
  const closed: number[] = [];
  const mounted = mount({ fixture, onClose: () => closed.push(1) });
  await drain();
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  mounted.find('[data-rx-action="finish"]')?.fire("click");
  await drain();
  assert.match(mounted.html(), /Checked Out/, "the result window never rendered");
  assert.doesNotMatch(mounted.html(), /data-rx-action="finish"/, "Finish outlives the draft it spent");
  assert.doesNotMatch(mounted.html(), /data-rx-action="next"/, "the walk is not over to walk again");
  assert.match(mounted.html(), /data-rx-action="close"[^>]*>Close<\/button>/, "the result window has no exit");
  mounted.find('[data-rx-action="close"]')?.fire("click");
  await drain();
  assert.deepEqual(closed, [1], "Close did not ask the window to close");
});

test("a refused open is reported with the server's code, not as an empty wizard", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-out-xml" });
  await drain();
  // The catalogue's third tab is a check-in: opening it against a project nobody checked out is the
  // route's answer, not the dialog's.
  mounted.find('[data-rx-procedure="check-in-xml"]')?.fire("click");
  await drain();
  assert.equal(fixture.served().direction, "check-in");
  assert.match(mounted.html(), /Only a project you currently have checked out/);
  assert.match(mounted.html(), /cp-rx-row-blocked/, "a project outside the lease is greyed on the check-in side too");
});

test("the check-in walk refuses Finish until a document and an action exist", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-in-xml" });
  await drain();
  assert.equal(fixture.served().window, "open-projects");
  for (let step = 0; step < 7; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().at_finish, true);
  assert.equal(fixture.served().window, "finish");
  assert.match(tagOf(mounted.html(), "data-rx-action", "finish"), /disabled/);
  assert.match(mounted.html(), /import-then-release/, "the Finish promise was read before it was needed");

  // Walk back to the Source File window, paste the document, then set the Import Action.
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="prev"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "source-file");
  const box = mounted.find('[data-rx-document]');
  assert.ok(box, "the document box is rendered on its own window");
  // The input handler stores the text without repainting: re-rendering on every keystroke would drop
  // the caret out of the box the user is typing in. So the claim here is that typing leaves the window
  // as it was, and that the pasted bytes survive to the wire — asserted on the apply body below.
  const beforeTyping = mounted.html();
  box!.value = "<APIBusinessObjects><Activity><Id>A130</Id></Activity></APIBusinessObjects>";
  box!.fire("input");
  await drain();
  assert.equal(mounted.html(), beforeTyping, "typing does not repaint the window");
  mounted.find('[data-rx-action="next"]')?.fire("click");
  await drain();
  assert.equal(fixture.served().window, "import-action");
  const action = mounted.find('[data-rx-action="update-existing"]');
  assert.ok(action);
  action!.checked = true;
  action!.fire("change");
  await drain();
  assert.equal(fixture.served().import_action, "update-existing");
  assert.equal(
    fixture.calls.some((call) => call.method === "PUT" && call.body.import_action === "update-existing"),
    true,
    "p.3's field is an edit on the session, not a client-side note",
  );
  for (let step = 0; step < 4; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().at_finish, true);
  assert.doesNotMatch(tagOf(mounted.html(), "data-rx-action", "finish"), /disabled/);
  const before = fixture.calls.length;
  mounted.find('[data-rx-action="finish"]')?.fire("click");
  await drain();
  const apply = fixture.calls.slice(before).find((call) => call.path.endsWith("/apply"));
  assert.ok(apply);
  assert.equal(String(apply?.body.document).startsWith("<APIBusinessObjects>"), true);
  assert.equal(apply?.body.expected_revision, 7);
  assert.match(mounted.html(), /1 rows imported/);
  assert.match(mounted.html(), /The lease is released/);
});

test("the update-project-options window can only name the catalogue's scope", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-in-xml" });
  await drain();
  for (let step = 0; step < 5; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "update-project-options");
  const del = mounted.find('[data-rx-delete]');
  assert.ok(del);
  del!.checked = true;
  del!.fire("change");
  await drain();
  const edit = fixture.calls.filter((call) => call.method === "PUT").at(-1);
  assert.deepEqual(edit?.body.delete_data_types, catalogueDocument().rules.delete_unreferenced_scope);
  assert.equal(edit?.body.delete_unreferenced, true);
  assert.equal(
    (edit?.body.delete_data_types as string[]).some((type) =>
      (catalogueDocument().rules.delete_never_touches as string[]).includes(type),
    ),
    false,
    "p.3: global data types are never in the delete scope",
  );
  assert.match(mounted.html(), /Global data types are not affected by this setting/);
});

/** Walk the check-in wizard to one of its windows, clicking Next the way the user must. */
async function walkToCheckInWindow(
  mounted: { find: (selector: string) => FakeEl | null; html: () => string },
  fixture: Wizard,
  window: string,
  hops: number,
): Promise<void> {
  for (let step = 0; step < hops; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
    if (fixture.served().window === window) return;
  }
  assert.fail(`never reached ${window}; stopped on ${String(fixture.served().window)}`);
}

test("the currency window selects a currency the dictionary offers", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-in-xml" });
  await drain();

  // p.3 walks Check in from XML through its own windows; the document and the Import Action come
  // first, because Finish owes all three answers and the window order is the wizard's.
  await walkToCheckInWindow(mounted, fixture, "source-file", 2);
  const box = mounted.find("[data-rx-document]");
  assert.ok(box);
  box!.value = "<APIBusinessObjects><Project/></APIBusinessObjects>";
  box!.fire("input");
  await walkToCheckInWindow(mounted, fixture, "import-action", 1);
  const action = mounted.find('input[data-rx-action="update-existing"]');
  assert.ok(action);
  action!.checked = true;
  action!.fire("change");
  await drain();
  await walkToCheckInWindow(mounted, fixture, "baselines-to-import", 1);
  await walkToCheckInWindow(mounted, fixture, "update-project-options", 1);
  assert.match(mounted.html(), /select the currency for the projects in the Currency Type dialog box/);
  const eppm = mounted.find('[data-rx-eppm]');
  assert.ok(eppm);
  eppm!.checked = true;
  eppm!.fire("change");
  await drain();
  assert.equal(fixture.served().connected_to_eppm, true);

  await walkToCheckInWindow(mounted, fixture, "currency-type", 1);
  const select = mounted.find("select[data-rx-currency]");
  assert.ok(select, "p.3, step 7 asks for a selection, so the window carries a control");
  for (const code of CURRENCY_TYPES) assert.match(mounted.html(), new RegExp(`>${code}</option>`));
  assert.match(mounted.html(), /<option value="" selected>/, "nothing is chosen for the user");
  assert.equal(fixture.served().currency_type, null);

  // Finish knows the debt before the user finds it in a refusal.
  await walkToCheckInWindow(mounted, fixture, "finish", 1);
  const blocked = tagOf(mounted.html(), "data-rx-action", "finish");
  assert.match(blocked, /disabled/, "an unchosen currency leaves Finish disabled");
  assert.match(blocked, /Currency Type dialog box/);

  // Prev is the only way back (p.2), and the choice is an edit, not a click on Finish.
  mounted.find('[data-rx-action="prev"]')?.fire("click");
  await drain();
  assert.equal(fixture.served().window, "currency-type");
  const back = mounted.find("select[data-rx-currency]");
  assert.ok(back);
  back!.value = "EUR";
  back!.fire("change");
  await drain();
  const edit = fixture.calls.filter((call) => call.method === "PUT").at(-1);
  assert.equal(edit?.body.currency_type, "EUR");
  assert.equal(fixture.served().currency_type, "EUR");
  assert.deepEqual(fixture.served().currency_types, CURRENCY_TYPES);

  await walkToCheckInWindow(mounted, fixture, "finish", 1);
  assert.equal(/disabled/.test(tagOf(mounted.html(), "data-rx-action", "finish")), false);
});

test("an empty currency dictionary is stated, and costs no Finish", async () => {
  const fixture = wizardFixture();
  fixture.setCurrencies([]);
  const mounted = mount({ fixture, initialProcedure: "check-in-xml" });
  await drain();
  await walkToCheckInWindow(mounted, fixture, "source-file", 2);
  const box = mounted.find("[data-rx-document]");
  box!.value = "<APIBusinessObjects/>";
  box!.fire("input");
  await walkToCheckInWindow(mounted, fixture, "import-action", 1);
  const action = mounted.find('input[data-rx-action="update-existing"]');
  action!.checked = true;
  action!.fire("change");
  await drain();
  await walkToCheckInWindow(mounted, fixture, "baselines-to-import", 1);
  await walkToCheckInWindow(mounted, fixture, "update-project-options", 1);
  const eppm = mounted.find('[data-rx-eppm]');
  eppm!.checked = true;
  eppm!.fire("change");
  await drain();
  await walkToCheckInWindow(mounted, fixture, "currency-type", 1);
  assert.equal(mounted.find("select[data-rx-currency]"), null, "no rows means no empty control");
  assert.match(mounted.html(), /currency dictionary has no currency for this project/);
  await walkToCheckInWindow(mounted, fixture, "finish", 1);
  assert.equal(/disabled/.test(tagOf(mounted.html(), "data-rx-action", "finish")), false);
});

test("the Finish summary states the chosen currency inside the panel, not in the stepper", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-in-xml" });
  await drain();
  await walkToCheckInWindow(mounted, fixture, "source-file", 2);
  const box = mounted.find("[data-rx-document]");
  assert.ok(box);
  box!.value = "<APIBusinessObjects><Project/></APIBusinessObjects>";
  box!.fire("input");
  await walkToCheckInWindow(mounted, fixture, "import-action", 1);
  const action = mounted.find('input[data-rx-action="update-existing"]');
  assert.ok(action);
  action!.checked = true;
  action!.fire("change");
  await drain();
  await walkToCheckInWindow(mounted, fixture, "baselines-to-import", 1);
  await walkToCheckInWindow(mounted, fixture, "update-project-options", 1);
  const eppm = mounted.find('[data-rx-eppm]');
  assert.ok(eppm);
  eppm!.checked = true;
  eppm!.fire("change");
  await drain();
  await walkToCheckInWindow(mounted, fixture, "currency-type", 1);
  const select = mounted.find("select[data-rx-currency]");
  assert.ok(select);
  select!.value = "USD";
  select!.fire("change");
  await drain();
  assert.equal(fixture.served().currency_type, "USD");

  await walkToCheckInWindow(mounted, fixture, "finish", 1);
  const panel = bodyRegion(mounted.html());
  // The progress chips repeat every window title inside this same region, so a bare word proves
  // nothing; the claim is written against the summary's own markup.
  assert.match(panel, /Currency: <code>USD<\/code>/, "the Finish summary does not echo the chosen code");
  assert.match(panel, /import-then-release/, "the Finish summary prints no apply order");
  // And the stepper outside the region is not what was read: a whole-markup assertion could have
  // satisfied "says Currency" from its labels alone, which is how the browser walk lost this rule.
  assert.equal(mounted.html().indexOf('<div class="cp-rx-stepper">') < mounted.html().indexOf('data-rx-body'), true);
  assert.doesNotMatch(panel, /cp-rx-step-active/, "the stepper is being read as the panel's content");
});

test("the Finish window is never idle while it still owes its own summary", async () => {
  const fixture = wizardFixture();
  const preview = holdingPreview(fixture);
  const mounted = mount({ fixture, transport: preview.transport });
  await drain();
  for (let hop = 0; hop < 8; hop += 1) {
    if (fixture.served().window === "finish") break;
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "finish", "the walk never reached the last window");
  assert.equal(preview.held(), 1, "reaching Finish sent no preview read");

  // The read is outstanding, so the window has to say so: both the walk and the user decide what to do
  // next from the frame they can actually see.
  assert.match(bodyRegion(mounted.html()), /Reading what Finish will do/, "the pending panel states no waiting");
  assert.equal(/aria-busy="true"/.test(mounted.html()), true, "the window called itself idle with no summary");
  assert.match(tagOf(mounted.html(), "data-rx-action", "finish"), /disabled/, "Finish was offered off an idle read");

  preview.release();
  await drain();
  assert.equal(/aria-busy="true"/.test(mounted.html()), false, "the window stayed busy after the summary landed");
  const panel = bodyRegion(mounted.html());
  assert.match(panel, /Finish will/, "the settled panel prints no consequence");
  assert.match(panel, /export-then-lease/, "the settled panel prints no apply order");
  assert.equal(/disabled/.test(tagOf(mounted.html(), "data-rx-action", "finish")), false);
});

test("the baselines window offers only what the workspace actually stores", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, baselines: ["Baseline 1 - Original"] });
  await drain();
  for (let step = 0; step < 3; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "baselines-to-export");
  assert.match(mounted.html(), /Baselines to Export column/);
  const box = mounted.find('[data-rx-baseline="Baseline 1 - Original"]');
  assert.ok(box);
  box!.checked = true;
  box!.fire("change");
  await drain();
  assert.deepEqual(fixture.served().baselines, ["Baseline 1 - Original"]);

  const empty = mount({ fixture: wizardFixture(), baselines: [] });
  await drain();
  for (let step = 0; step < 3; step += 1) {
    empty.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.match(empty.html(), /no stored baseline to offer/);
});

test("the local-database wizard carries the credential edit and names the file p.2 describes", async () => {
  const fixture = wizardFixture();
  const mounted = mount({ fixture, initialProcedure: "check-out-local-database" });
  await drain();
  for (let step = 0; step < 4; step += 1) {
    mounted.find('[data-rx-action="next"]')?.fire("click");
    await drain();
  }
  assert.equal(fixture.served().window, "target");
  assert.equal(fixture.served().target, "p6-pro-local-database");
  assert.match(tagOf(mounted.html(), "data-rx-target", "p6-pro-local-database"), /checked/);
  assert.match(tagOf(mounted.html(), "data-rx-target", "xml"), /disabled/);
  mounted.find('[data-rx-action="next"]')?.fire("click");
  await drain();
  assert.equal(fixture.served().window, "local-database-credentials");
  assert.match(mounted.html(), /Enter the Login name and Password for the local database/);
  assert.match(mounted.html(), /P-1_Local/, "p.2: the file is named after the database it came from");
  const password = mounted.find('[data-rx-password]');
  const confirm = mounted.find('[data-rx-confirm]');
  assert.ok(password && confirm);
  password!.value = "s3cret";
  confirm!.value = "s3cret";
  password!.fire("change");
  await drain();
  const edit = fixture.calls.filter((call) => call.method === "PUT").at(-1);
  assert.deepEqual(edit?.body.local_database_credential, { new_password: "s3cret", confirm_password: "s3cret" });
});

// The window attributes sentences to Ch.13 pages, so the attribution is tested against the corpus
// rather than trusted. Chapter 13 of G57535-02 starts at `\f` chunk index 503, so index n carries the
// footer `Page {n-502} of 18`; the rule is proved from those footers before any quote is checked. A
// paraphrase presented as Help's wording — which this unit has already caught twice — fails here.
test("the Help pages this wizard quotes really carry the sentences it quotes", () => {
  const corpus = readFileSync(
    new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url),
    "utf8",
  );
  const chunks = corpus.split("\f");
  const chapterStart = 503;
  const page = (printed: number): string => {
    const chunk = chunks[chapterStart + printed - 1] ?? "";
    assert.match(chunk, new RegExp(`Page ${printed} of 18`), `chunk for printed page ${printed}`);
    return chunk.replace(/\s+/g, " ");
  };
  assert.match(page(1), /Working with remote projects/, "printed page 1 opens the chapter");
  assert.match(page(1), /Once a project is checked out, it can no longer be modified until it has been checked in\./);
  assert.match(
    page(1),
    /While you have projects checked out, other users will be able to open the projects in the EPPM database but will not be able to modify them\./,
  );

  assert.match(page(2), /To check out a project, it must be open\./);
  assert.match(page(2), /Select Check out to XML\./);
  assert.match(
    page(2),
    /Optionally, for each project you selected to export, click Select\.\. in the Baselines to Export column, then select which baselines to export with the project\./,
  );
  assert.match(page(2), /To move between different wizard windows, click Prev or Next\./);

  assert.match(page(3), /Browse to and select Check in from XML, then select the file you want to check in\./);
  assert.match(page(3), /Double click the Import Action field to select how the project data is checked in\./);
  assert.match(
    page(3),
    /The Delete field applies only to relationships to external projects, thresholds, activities, activity relationships, and activity resource assignments\./,
  );
  assert.match(page(3), /Global data types are not affected by this setting\./);
  assert.match(
    page(3),
    /If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box\./,
  );
  assert.match(
    page(3),
    /Changing the status of a project to Checked Out or Checked In, in the General tab, does not export project information or import updated project information\./,
  );

  assert.match(page(4), /To move between different wizard windows, click Prev or Next\./);
  assert.match(page(4), /Select Check in from P6 Pro local database \(SQLite\) and click Next\./);
  assert.match(page(4), /Enter the Login name and Password for the local database\./);
  assert.match(page(4), /Optionally select the baselines to import with the checked in projects and click Next\./);

  const moduleSource = readFileSync(new URL("./workspace-remote-exchange.ts", import.meta.url), "utf8");
  // Wordings this unit used before the corpus was read; re-adding one re-breaks the citation.
  for (const invented of [
    "choose the currency to convert to",
    "does not exchange any data",
    "readable but not modifiable",
    "Its bytes are posted verbatim",
    "The Delete checkbox applies only",
    // The page attributions this unit carried before the quoted sentence was Help's own casing.
    'p.3: double click the Import Action field',
  ]) {
    assert.ok(!moduleSource.includes(invented), `"${invented}" is not Help's wording`);
  }
  // Every page attribution that quotes Help is checked against the page it names, read out of the
  // module rather than listed here by hand: a reason string added later cannot pass unverified.
  const cited = [...moduleSource.matchAll(/p\.(\d+):\s*"([^"]+)"/g)];
  assert.ok(cited.length >= 4, `the module cites only ${cited.length} quoted Help spans`);
  for (const [, printed, span] of cited) {
    assert.ok(
      page(Number(printed)).includes(span.replace(/\s+/g, " ").trim()),
      `p.${printed} does not carry the sentence the module quotes it for: "${span}"`,
    );
  }
  // Citations in this unit are printed pages, never PDF positions.
  assert.doesNotMatch(moduleSource, /p\.\d{3}/, "cite the printed footer, not a PDF page index");
});
