/**
 * The Project Web Site Publisher window, driven through a fake host over the shipped wire shapes.
 * Help Ch.10 procedures: General fields + Topics + Publish, Save As scheme, Delete scheme, and the
 * published site's Open/Edit/Delete rows; plus the read-only state for a profile without the box.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  PROJECT_WEBSITE_API_VERSION,
  WEBSITE_PRIVILEGE,
  websitesPath,
  type WebsiteGraphics,
  type WebsiteReportOption,
  type WebsiteReports,
  type WebsiteScheme,
  type WebsiteSchemeElementOption,
  type WebsiteSummary,
} from "./project-website-api.js";
import {
  mountWorkspaceProjectWebsiteDialog,
  mountWorkspaceProjectWebsitePage,
} from "./workspace-project-website.js";

const context: ProjectContext = { tenant_id: "T1", project_id: "P1", revision: 3 };
const BASE = websitesPath(context);
const CONTRACT = PROJECT_WEBSITE_API_VERSION;

const TOPICS = [
  { value: "general", label: "General Activity Information" },
  { value: "status", label: "Status" },
  { value: "dates", label: "Activity Dates" },
  { value: "codes", label: "Codes and WBS" },
  { value: "resources", label: "Resources" },
];
const FONTS = ["sans", "serif", "monospace"];
const LIMITS = { name_max: 120, description_max: 500, scheme_name_max: 60, splash_text_max: 200, directory_max: 64 };
/** The dialog's two tabs, in Help's printed order (printed p.186 of 187, ``pages.txt:37557-37559``). */
const SCHEME_TABS = [
  { value: "splash", label: "Splash" },
  { value: "main", label: "Main Form" },
];
const ELEMENT_FIELDS = ["color", "format_color", "x", "y", "font", "size", "bold", "italic"] as const;
/** ``GET /p6/project-websites`` answers the element inventory because its renderer is what paints the page
 * (PUB-001d): an item the publisher cannot show is never offered, so the panel must not invent one either.
 * ``tests/test_pub001d_scheme_elements.py`` pins this same list against the server's own catalogue. */
const SCHEME_ELEMENTS: WebsiteSchemeElementOption[] = [
  { value: "site-name", tab: "splash", label: "Web Site Name", fields: [...ELEMENT_FIELDS], selectors: ["header.splash h1"] },
  { value: "splash-text", tab: "splash", label: "Splash Text", fields: [...ELEMENT_FIELDS], selectors: ["header.splash p.splash-text"] },
  { value: "description", tab: "splash", label: "Web Site Description", fields: [...ELEMENT_FIELDS], selectors: ["header.splash p.description"] },
  { value: "navigation", tab: "main", label: "Navigation", fields: [...ELEMENT_FIELDS], selectors: ["nav.panes", "nav.panes a"] },
  { value: "page-heading", tab: "main", label: "Page Heading", fields: [...ELEMENT_FIELDS], selectors: ["main h2"] },
  { value: "table-heading", tab: "main", label: "Table Heading", fields: [...ELEMENT_FIELDS], selectors: ["main th"] },
  { value: "body-text", tab: "main", label: "Body Text", fields: [...ELEMENT_FIELDS], selectors: ["main td"] },
];
const ELEMENT_LIMITS = { size_min: 6, size_max: 96, x_min: -200, x_max: 1200, y_min: -200, y_max: 800 };
/** ``GET /p6/project-websites/graphics``: what the publisher can offer this caller, Help printed p.3 of 5. */
const GRAPHICS_READ: WebsiteGraphics = {
  contract_version: CONTRACT,
  privilege: WEBSITE_PRIVILEGE,
  families: ["activity", "tracking"],
  activity: [
    {
      layout_id: "act:default",
      name: "Activity Table (default)",
      family: "activity",
      columns: [
        { field_id: "activity.id", header: "Activity ID" },
        { field_id: "activity.name", header: "Activity Name" },
      ],
    },
    { layout_id: "act:mile", name: "Milestone List", family: "activity", columns: [{ field_id: "activity.id", header: "Activity ID" }] },
  ],
  tracking: [{ layout_id: "trk:late", name: "Late Activities", family: "tracking", columns: [{ field_id: "activity.name", header: "Activity Name" }] }],
};

/** ``GET /p6/project-websites/reports``: what the Reports tab may assign, Help printed p.3 of 5 step 10. */
const REPORTS_READ: WebsiteReports = {
  contract_version: CONTRACT,
  privilege: WEBSITE_PRIVILEGE,
  subjects: [
    { value: "activities", label: "Activities" },
    { value: "resources", label: "Resources" },
  ],
  reports: [
    {
      report_id: "rep-late",
      name: "Late Activities",
      subject: "activities",
      columns: [
        { field_id: "activity_id", header: "Activity ID" },
        { field_id: "name", header: "Activity Name" },
      ],
      run_id: "run-9",
      generated_at: "2026-12-25T10:00:00+00:00",
      stored_row_count: 4,
    },
    {
      report_id: "rep-resource",
      name: "Resource Register",
      subject: "resources",
      columns: [{ field_id: "resource_id", header: "Resource ID" }],
      run_id: "",
      generated_at: "",
      stored_row_count: 0,
    } as WebsiteReportOption,
  ],
};
const DEFAULT_SCHEME: WebsiteScheme = {
  contract_version: CONTRACT,
  scheme_id: "default",
  name: "Default",
  splash_text: "Project Web Site",
  accent_color: "#1f5f8b",
  background_color: "#ffffff",
  font_family: "sans",
  is_default: true,
  revision: 1,
  created_at: null,
  updated_at: null,
};

type Call = { body: unknown; method: string; path: string };

function site(overrides: Partial<WebsiteSummary> = {}): WebsiteSummary {
  return {
    contract_version: CONTRACT,
    website_id: "ws-1",
    directory: "riverside",
    name: "Riverside Web Site",
    description: "Snapshot",
    scheme_id: "default",
    scheme_name: "Default",
    topics: ["general"],
    auto_launch_preview: false,
    revision: 1,
    page_count: 8,
    published_by: "u1",
    published_at: "2026-12-20T09:00:00+00:00",
    created_at: null,
    updated_at: null,
    entry_path: "index.html",
    file_count: 8,
    ...overrides,
  };
}

function fixtureServer(
  options: {
    conflict?: boolean;
    existing?: WebsiteSummary[];
    noGraphics?: boolean;
    noReports?: boolean;
    noElements?: boolean;
    storedElements?: WebsiteScheme["elements"];
  } = {},
) {
  const calls: Call[] = [];
  let sites: WebsiteSummary[] = options.existing ? [...options.existing] : [];
  let schemes: WebsiteScheme[] = [{ ...DEFAULT_SCHEME, elements: options.storedElements ?? {} }];
  const error = (code: string): ApiResult<never> => ({
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.project_website.${code.toLowerCase()}`,
      available_actions: [],
    } as ClientError,
  });
  const transport = {
    get: async (path: string): Promise<ApiResult<unknown>> => {
      calls.push({ body: undefined, method: "GET", path });
      return {
        ok: true,
        data: {
          contract_version: CONTRACT,
          privilege: WEBSITE_PRIVILEGE,
          websites: sites,
          schemes,
          topics: TOPICS,
          fonts: FONTS,
          limits: LIMITS,
          graphics: options.noGraphics ? undefined : GRAPHICS_READ,
          reports: options.noReports ? undefined : REPORTS_READ,
          // PUB-001d: the Display Properties inventory rides the listing so the dialog opens without a
          // second round trip. Absent stands for a deployment predating migration step 74.
          scheme_tabs: options.noElements ? undefined : SCHEME_TABS,
          scheme_elements: options.noElements ? undefined : SCHEME_ELEMENTS,
          element_limits: options.noElements ? undefined : ELEMENT_LIMITS,
        },
      };
    },
    post: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "POST", path });
      if (path === `${BASE}/schemes`) {
        const input = body as {
          accent_color: string;
          background_color: string;
          elements?: WebsiteScheme["elements"];
          font_family: string;
          name: string;
          splash_text: string;
        };
        const existing = schemes.find((row) => row.name.toLowerCase() === input.name.toLowerCase());
        const created = !existing;
        const saved: WebsiteScheme = {
          ...DEFAULT_SCHEME,
          scheme_id: existing?.scheme_id ?? input.name.toLowerCase(),
          name: input.name,
          splash_text: input.splash_text,
          accent_color: input.accent_color,
          background_color: input.background_color,
          font_family: input.font_family,
          // The real route replaces the whole element map, which is why the panel carries every stored
          // element it never showed rather than only the one on screen.
          elements: input.elements ?? {},
          is_default: existing?.is_default ?? false,
          revision: (existing?.revision ?? 0) + 1,
        };
        schemes = existing ? schemes.map((row) => (row.scheme_id === existing.scheme_id ? saved : row)) : [...schemes, saved];
        return { ok: true, data: { contract_version: CONTRACT, created, scheme: saved } };
      }
      if (options.conflict) return error("WEBSITE_DIRECTORY_NOT_EMPTY");
      const input = body as Record<string, unknown>;
      const existing = sites.find((row) => row.directory === input.directory);
      if (existing && input.overwrite !== true) return error("WEBSITE_DIRECTORY_NOT_EMPTY");
      const created: WebsiteSummary = site({
        website_id: existing?.website_id ?? `ws-${sites.length + 1}`,
        name: String(input.name),
        description: String(input.description),
        directory: String(input.directory),
        scheme_id: String(input.scheme_id),
        scheme_name: schemes.find((row) => row.scheme_id === input.scheme_id)?.name ?? "Default",
        topics: input.topics as string[],
        include_graphics: Boolean(input.include_graphics),
        activity_layouts: (input.activity_layouts as string[]) ?? [],
        tracking_layouts: (input.tracking_layouts as string[]) ?? [],
        include_reports: Boolean(input.include_reports),
        report_ids: (input.report_ids as string[]) ?? [],
        auto_launch_preview: Boolean(input.auto_launch_preview),
        revision: (existing?.revision ?? 0) + 1,
      });
      sites = existing ? sites.map((row) => (row.website_id === created.website_id ? created : row)) : [...sites, created];
      return { ok: true, data: { contract_version: CONTRACT, replaced: Boolean(existing), website: created } };
    },
    patch: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "PATCH", path });
      const input = body as Record<string, unknown>;
      const id = path.split("/").pop() ?? "";
      const existing = sites.find((row) => row.website_id === id);
      if (!existing) return error("WEBSITE_NOT_FOUND");
      if (input.revision !== existing.revision) return error("WEBSITE_STALE_REVISION");
      const updated: WebsiteSummary = {
        ...existing,
        name: String(input.name),
        description: String(input.description),
        scheme_id: String(input.scheme_id),
        topics: input.topics as string[],
        include_graphics: input.include_graphics === undefined ? existing.include_graphics : Boolean(input.include_graphics),
        activity_layouts: (input.activity_layouts as string[]) ?? existing.activity_layouts ?? [],
        tracking_layouts: (input.tracking_layouts as string[]) ?? existing.tracking_layouts ?? [],
        include_reports:
          input.include_reports === undefined ? existing.include_reports : Boolean(input.include_reports),
        report_ids: (input.report_ids as string[]) ?? existing.report_ids ?? [],
        auto_launch_preview: Boolean(input.auto_launch_preview),
        revision: existing.revision + 1,
      };
      sites = sites.map((row) => (row.website_id === id ? updated : row));
      return { ok: true, data: { contract_version: CONTRACT, website: updated } };
    },
    delete: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "DELETE", path });
      if (path.includes("/schemes/")) {
        const id = path.split("/").pop() ?? "";
        if (id === "default") return error("WEBSITE_SCHEME_DEFAULT_REQUIRED");
        schemes = schemes.filter((row) => row.scheme_id !== id);
        return { ok: true, data: { contract_version: CONTRACT, deleted: id } };
      }
      const id = path.split("/").pop() ?? "";
      sites = sites.filter((row) => row.website_id !== id);
      return { ok: true, data: { contract_version: CONTRACT, deleted: id } };
    },
  } as unknown as ApiTransport;
  return { calls, schemes: () => schemes, sites: () => sites, transport };
}

// --------------------------------------------------------------------------- the fake host (same shape as the Job Services window test)

type FakeNode = {
  attrs: Record<string, string>;
  children: FakeNode[];
  className: string;
  dataset: Record<string, string>;
  dispatch: (type: string, target: unknown) => void;
  innerHTML: string;
  open: boolean;
  parent: FakeNode | null;
  tagName: string;
  addEventListener: (type: string, fn: (event: { target: unknown }) => void) => void;
  append: (...kids: FakeNode[]) => void;
  close: () => void;
  contains: () => boolean;
  getAttribute: (name: string) => string | null;
  querySelector: (selector: string) => FakeNode | null;
  querySelectorAll: (selector: string) => FakeNode[];
  remove: () => void;
  setAttribute: (name: string, value: string) => void;
  showModal: () => void;
};

const camel = (attribute: string): string =>
  attribute.replace(/-([a-z0-9])/g, (_all, letter: string) => letter.toUpperCase());
const selectorKey = (selector: string): string => {
  const match = /\[(data-)?([\w-]+)(?:=.*?)?\]/.exec(selector);
  return match ? camel(match[2]) : "";
};
function painted(node: { children: FakeNode[] }): { get: () => string; set: (value: string) => void } {
  let html = "";
  return {
    get: () => html,
    set: (value: string) => {
      html = value;
      node.children.length = 0;
    },
  };
}
const walk = (node: FakeNode, key: string, found: FakeNode[]): void => {
  node.children.forEach((child) => {
    if (child.dataset[key] !== undefined) found.push(child);
    walk(child, key, found);
  });
};
function fakeElement(tagName: string): FakeNode {
  const listeners = new Map<string, Array<(event: { target: unknown }) => void>>();
  const el: FakeNode = {
    addEventListener: (type, fn) => {
      const list = listeners.get(type) ?? [];
      list.push(fn);
      listeners.set(type, list);
    },
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = el;
      el.children.push(kid);
    }),
    attrs: {},
    children: [],
    className: "",
    close: () => {
      el.open = false;
      el.dispatch("close", el);
    },
    contains: () => true,
    dataset: {},
    dispatch: (type, target) => listeners.get(type)?.slice().forEach((fn) => fn({ target })),
    getAttribute: (name) => el.attrs[name] ?? null,
    innerHTML: "",
    open: false,
    parent: null,
    querySelector: (selector) => el.querySelectorAll(selector)[0] ?? null,
    querySelectorAll: (selector) => {
      const key = selectorKey(selector);
      const found: FakeNode[] = [];
      if (key !== "") walk(el, key, found);
      return found;
    },
    remove: () => {
      const index = el.parent ? el.parent.children.indexOf(el) : -1;
      if (el.parent !== null && index >= 0) el.parent.children.splice(index, 1);
    },
    setAttribute: (name, value) => {
      el.attrs[name] = value;
    },
    showModal: () => {
      el.open = true;
    },
    tagName,
  };
  const paint = painted(el);
  Object.defineProperty(el, "innerHTML", { configurable: true, get: paint.get, set: paint.set });
  return el;
}

type Spec = { checked?: boolean; dataset?: Record<string, string>; value?: string };

function fakeTarget(spec: Spec): Record<string, unknown> {
  const dataset = spec.dataset ?? {};
  const node: Record<string, unknown> = {
    checked: spec.checked ?? false,
    dataset,
    value: spec.value ?? "",
    closest: (selector: string) => (dataset[selectorKey(selector)] !== undefined ? node : null),
    matches: (selector: string) => dataset[selectorKey(selector)] !== undefined,
  };
  return node;
}

function mountHost(): {
  change: (spec: Spec) => void;
  click: (spec: Spec) => void;
  dialogs: () => FakeNode[];
  host: HTMLElement;
  paintedHost: () => string;
} {
  const listeners = new Map<string, (event: { target: unknown }) => void>();
  const body = fakeElement("body");
  const host: Record<string, unknown> = {
    addEventListener: (type: string, listener: (event: { target: unknown }) => void) => {
      listeners.set(type, listener);
    },
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = host as unknown as FakeNode;
      (host.children as FakeNode[]).push(kid);
    }),
    children: [] as FakeNode[],
    contains: () => true,
    dataset: {} as Record<string, string>,
    innerHTML: "",
    querySelector: (selector: string) => (host.querySelectorAll as (s: string) => FakeNode[])(selector)[0] ?? null,
    querySelectorAll: (selector: string) => {
      const key = selectorKey(selector);
      return (host.children as FakeNode[]).filter((child) => child.dataset[key] !== undefined);
    },
  };
  const paint = painted(host as unknown as { children: FakeNode[] });
  Object.defineProperty(host, "innerHTML", { configurable: true, get: paint.get, set: paint.set });
  (globalThis as { document?: unknown }).document = {
    body,
    createElement: (tag: string) => fakeElement(tag),
    querySelectorAll: (selector: string) => {
      const key = selectorKey(selector);
      const found: FakeNode[] = [];
      if (key !== "") walk(body, key, found);
      return found;
    },
  };
  const fire = (type: string, spec: Spec): void => {
    listeners.get(type)?.({ target: fakeTarget(spec) });
  };
  return {
    change: (spec) => fire("change", spec),
    click: (spec) => fire("click", spec),
    dialogs: () => {
      const found: FakeNode[] = [];
      walk(body, "projectWebsiteDialog", found);
      return found;
    },
    host: host as unknown as HTMLElement,
    paintedHost: () => paint.get(),
  };
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const settleTwice = async (): Promise<void> => {
  await settle();
  await settle();
};

async function openWindow(
  options: {
    canPublish?: boolean;
    conflict?: boolean;
    existing?: WebsiteSummary[];
    locale?: string;
    noGraphics?: boolean;
    noReports?: boolean;
    noElements?: boolean;
    storedElements?: WebsiteScheme["elements"];
  } = {},
) {
  const server = fixtureServer({
    conflict: options.conflict,
    existing: options.existing,
    noGraphics: options.noGraphics,
    noReports: options.noReports,
    noElements: options.noElements,
    storedElements: options.storedElements,
  });
  const mounted = mountHost();
  const opened: string[] = [];
  mountWorkspaceProjectWebsitePage(mounted.host, {
    transport: server.transport,
    context,
    locale: options.locale ?? "en-US",
    canPublish: options.canPublish ?? true,
    openWebsite: (url) => opened.push(url),
  });
  await settleTwice();
  return {
    calls: server.calls,
    change: mounted.change,
    click: mounted.click,
    html: mounted.paintedHost,
    opened,
    sites: server.sites,
    schemes: server.schemes,
    tap: async (spec: Spec) => {
      mounted.click(spec);
      await settleTwice();
    },
    type: async (spec: Spec) => {
      mounted.change(spec);
      await settleTwice();
    },
  };
}

const writes = (calls: Call[]): Call[] => calls.filter((call) => call.method !== "GET");
const bodyOf = (call: Call): Record<string, unknown> => (call.body ?? {}) as Record<string, unknown>;

// --------------------------------------------------------------------------- legs

test("opening reads the listing and paints the vocabulary, empty sites and Default scheme", async () => {
  const view = await openWindow();
  const html = view.html();
  assert.match(html, /data-pw-empty/);
  assert.match(html, /data-pw-sites-section/);
  assert.match(html, /data-pw-scheme-row="default"/);
  assert.match(html, /data-pw-topic="general" checked/);
  assert.match(html, /data-pw-topics-note/);
  assert.match(html, /data-pw-divergence/);
  assert.match(html, /value="default" selected/);
  assert.deepEqual(view.calls.map((call) => call.method), ["GET"]);
  assert.match(html, /project\.publish_project_website/);
});

test("publishing posts Help's General and Topics fields and auto-launches the preview when ticked", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "Riverside Web Site" });
  await view.type({ dataset: { pwField: "description" }, value: "Public snapshot" });
  await view.type({ dataset: { pwField: "directory" }, value: "riverside" });
  await view.type({ dataset: { pwTopic: "dates" }, checked: true });
  await view.type({ dataset: { pwFlag: "auto_launch_preview" }, checked: true });
  await view.tap({ dataset: { pwAction: "publish" } });

  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.deepEqual(bodyOf(post), {
    name: "Riverside Web Site",
    description: "Public snapshot",
    directory: "riverside",
    scheme_id: "default",
    topics: ["general", "dates"],
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
    include_reports: false,
    report_ids: [],
    auto_launch_preview: true,
    overwrite: false,
  });
  const html = view.html();
  assert.match(html, /data-pw-site-row="ws-1"/);
  assert.match(html, /Riverside Web Site/);
  assert.match(html, /data-pw-notice data-state="ok"/);
  assert.deepEqual(view.opened, [`${BASE}/ws-1/files/index.html`]);
  assert.match(html, new RegExp(`data-pw-open="ws-1"[^>]*href="${BASE}/ws-1/files/index\\.html"`));
});

test("clearing every topic still publishes General activity information", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.type({ dataset: { pwTopic: "general" }, checked: false });
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST");
  if (post === undefined) throw new Error("no publish POST was made");
  assert.deepEqual(bodyOf(post).topics, ["general"]);
});

test("a directory conflict paints the refusal and keeps the draft", async () => {
  const view = await openWindow({ conflict: true });
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const html = view.html();
  assert.match(html, /data-pw-notice data-state="error"/);
  assert.match(html, /Overwrite/);
  assert.match(html, /data-pw-field="directory" value="site"/);
});

test("a viewer without the box sees the register read-only", async () => {
  const view = await openWindow({ canPublish: false });
  const html = view.html();
  assert.match(html, /data-pw-read-only/);
  assert.match(html, /data-pw-action="publish" disabled/);
  assert.match(html, /data-pw-topic="general" checked[^>]*\/>|data-pw-topic="general" checked/);
});

test("Save Scheme posts the editor draft; same name replaces, new name creates", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { pwAction: "new-scheme" } });
  await view.type({ dataset: { pwSchemeField: "name" }, value: "Ocean" });
  await view.type({ dataset: { pwSchemeField: "splash_text" }, value: "Welcome" });
  await view.type({ dataset: { pwSchemeField: "accent_color" }, value: "#004466" });
  await view.type({ dataset: { pwSchemeField: "background_color" }, value: "#ffffff" });
  await view.type({ dataset: { pwSchemeField: "font_family" }, value: "serif" });
  await view.tap({ dataset: { pwAction: "save-scheme" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === `${BASE}/schemes`);
  assert.ok(post, "scheme POST was made");
  assert.deepEqual(bodyOf(post), {
    name: "Ocean",
    splash_text: "Welcome",
    accent_color: "#004466",
    background_color: "#ffffff",
    font_family: "serif",
    // Nothing was typed in the element half, and an untouched half sends an empty map rather than eight
    // blank lines: a blank line means "inherit", which is not the same claim as "no element was set".
    elements: {},
  });
  assert.match(view.html(), /data-pw-scheme-row="ocean"/);
  assert.deepEqual(view.schemes().map((row) => row.scheme_id), ["default", "ocean"]);

  // Saving the same name again replaces it at the store.
  await view.tap({ dataset: { pwAction: "save-scheme" } });
  assert.equal(view.schemes().find((row) => row.scheme_id === "ocean")?.revision, 2);
});

test("deleting a custom scheme calls the scheme route; the default control is disabled", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { pwAction: "new-scheme" } });
  await view.type({ dataset: { pwSchemeField: "name" }, value: "Ocean" });
  await view.tap({ dataset: { pwAction: "save-scheme" } });
  assert.match(view.html(), /data-pw-delete-scheme="default" disabled/);
  await view.tap({ dataset: { pwDeleteScheme: "ocean" } });
  assert.ok(writes(view.calls).some((call) => call.method === "DELETE" && call.path === `${BASE}/schemes/ocean`));
  assert.deepEqual(view.schemes().map((row) => row.scheme_id), ["default"]);
});

test("Edit a published site loads it and Save changes PATCHes with the stored revision", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "Riverside Web Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "riverside" });
  await view.tap({ dataset: { pwAction: "publish" } });
  await view.tap({ dataset: { pwEditSite: "ws-1" } });
  let html = view.html();
  assert.match(html, /data-pw-editing="ws-1"/);
  assert.match(html, /data-pw-action="save-edit"/);
  await view.type({ dataset: { pwField: "name" }, value: "Renamed Site" });
  await view.type({ dataset: { pwTopic: "status" }, checked: true });
  await view.tap({ dataset: { pwAction: "save-edit" } });
  const patch = writes(view.calls).find((call) => call.method === "PATCH" && call.path === `${BASE}/ws-1`);
  assert.ok(patch, "PATCH was made");
  assert.deepEqual(bodyOf(patch), {
    name: "Renamed Site",
    description: "",
    scheme_id: "default",
    topics: ["general", "status"],
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
    include_reports: false,
    report_ids: [],
    auto_launch_preview: false,
    revision: 1,
  });
  html = view.html();
  assert.doesNotMatch(html, /data-pw-editing="ws-1"/);
  assert.match(html, /Renamed Site/);
  assert.equal(view.sites()[0]?.revision, 2);
});

test("Delete removes only the chosen published site", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "One" });
  await view.type({ dataset: { pwField: "directory" }, value: "one" });
  await view.tap({ dataset: { pwAction: "publish" } });
  // second site: publish again with another directory
  await view.type({ dataset: { pwField: "name" }, value: "Two" });
  await view.type({ dataset: { pwField: "directory" }, value: "two" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const ids = view.sites().map((row) => row.website_id);
  assert.equal(ids.length, 2);
  assert.deepEqual(ids, ["ws-1", "ws-2"]);
  await view.tap({ dataset: { pwDeleteSite: "ws-1" } });
  assert.ok(writes(view.calls).some((call) => call.method === "DELETE" && call.path === `${BASE}/ws-1`));
  assert.deepEqual(view.sites().map((row) => row.website_id), ["ws-2"]);
  await view.tap({ dataset: { pwDeleteSite: "ws-2" } });
  assert.equal(view.sites().length, 0);
  assert.match(view.html(), /data-pw-empty/);
});

test("the modal wrapper mounts on body and closes through its own button", async () => {
  const mounted = mountHost();
  mountWorkspaceProjectWebsiteDialog({
    transport: fixtureServer().transport,
    context,
    locale: "fa-IR",
    canPublish: true,
  });
  await settleTwice();
  const dialogs = mounted.dialogs();
  assert.equal(dialogs.length, 1);
  assert.equal(dialogs[0]?.open, true);
  assert.equal(dialogs[0]?.getAttribute("aria-labelledby"), "cp-project-website-heading");
  assert.ok((dialogs[0]?.children.length ?? 0) >= 3, "heading, host and footer were appended");
  dialogs[0]?.dispatch("click", fakeTarget({ dataset: { pwAction: "close-dialog" } }));
  assert.equal(mounted.dialogs().length, 0);
});


// ------------------------------------------------------------------- Graphics tab (PUB-001b)

test("the dialog paints Help's Graphics tab from the publisher's own layout read", async () => {
  const view = await openWindow();
  const html = view.html();
  // The browser witness is accused of reading this legend short, so the text is pinned where the panel
  // makes the markup, not only where the browser paints it.
  assert.match(html, /<fieldset data-pw-graphics>\s*<legend>Graphics<\/legend>/);
  assert.match(html, /data-pw-flag="include_graphics"/);
  assert.match(html, /data-pw-layout="act:default"/);
  assert.match(html, /data-pw-layout="act:mile"/);
  assert.match(html, /data-pw-layout="trk:late"/);
  // Until the tab is switched on the boxes are visibly unavailable, not silently ignored.
  assert.match(html, /data-pw-layout="act:default"[^>]*disabled/);
  assert.doesNotMatch(html, /data-pw-graphics-empty/);
  assert.match(html, /Activity Table \(default\)/);
  assert.deepEqual(view.calls.map((call) => call.method), ["GET"]);
});

test("ticking the tab opens the boxes and the chosen layouts ride the publish", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "Riverside Web Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "riverside" });
  await view.type({ dataset: { pwFlag: "include_graphics" }, checked: true });
  assert.doesNotMatch(view.html(), /data-pw-layout="act:default"[^>]*disabled/);
  await view.type({ dataset: { pwLayout: "act:default" }, checked: true });
  await view.type({ dataset: { pwLayout: "trk:late" }, checked: true });
  assert.match(view.html(), /data-pw-layout="act:default"[^>]*checked/);
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.equal(bodyOf(post).include_graphics, true);
  assert.deepEqual(bodyOf(post).activity_layouts, ["act:default"]);
  assert.deepEqual(bodyOf(post).tracking_layouts, ["trk:late"]);
});

test("clearing the tick drops the assignment instead of sending what the publisher refuses", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwFlag: "include_graphics" }, checked: true });
  await view.type({ dataset: { pwLayout: "act:mile" }, checked: true });
  await view.type({ dataset: { pwFlag: "include_graphics" }, checked: false });
  assert.match(view.html(), /data-pw-layout="act:mile"[^>]*disabled/);
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.deepEqual(bodyOf(post), {
    name: "Site",
    description: "",
    directory: "site",
    scheme_id: "default",
    topics: ["general"],
    include_graphics: false,
    activity_layouts: [],
    tracking_layouts: [],
    include_reports: false,
    report_ids: [],
    auto_launch_preview: false,
    overwrite: false,
  });
});

test("a layout the read did not offer cannot be smuggled into a publish", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwFlag: "include_graphics" }, checked: true });
  await view.type({ dataset: { pwLayout: "act:hidden" }, checked: true });
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.deepEqual(bodyOf(post).activity_layouts, []);
  assert.deepEqual(bodyOf(post).tracking_layouts, []);
  assert.equal(bodyOf(post).include_graphics, true);
});

test("a deployment with no layout register says so instead of painting dead boxes", async () => {
  const view = await openWindow({ noGraphics: true });
  const html = view.html();
  assert.match(html, /data-pw-graphics-empty="activity"/);
  assert.match(html, /data-pw-graphics-empty="tracking"/);
  assert.doesNotMatch(html, /data-pw-layout="/);
  assert.match(html, /data-pw-flag="include_graphics"/);
});

test("editing a published site restores the assignment its own row carries", async () => {
  const view = await openWindow({
    existing: [
      site({
        website_id: "ws-9",
        directory: "riverside",
        name: "Riverside Web Site",
        include_graphics: true,
        activity_layouts: ["act:mile"],
        tracking_layouts: ["trk:late"],
      }),
    ],
  });
  await view.tap({ dataset: { pwEditSite: "ws-9" } });
  const html = view.html();
  assert.match(html, /data-pw-editing="ws-9"/);
  assert.match(html, /data-pw-flag="include_graphics"[^>]*checked/);
  assert.match(html, /data-pw-layout="act:mile"[^>]*checked/);
  assert.match(html, /data-pw-layout="trk:late"[^>]*checked/);
  await view.tap({ dataset: { pwAction: "save-edit" } });
  const patch = writes(view.calls).find((call) => call.method === "PATCH");
  assert.ok(patch, "PATCH was made");
  assert.deepEqual(bodyOf(patch).activity_layouts, ["act:mile"]);
  assert.equal(bodyOf(patch).include_graphics, true);
});

test("the divergence note stops claiming a gap the product now closes, in both locales", async () => {
  // PUB-001b closed the Graphics gap, PUB-001c closed the Reports one and PUB-001d built the per-element
  // dialog, so the note may keep none of those three promises. What stays true, and what it must still say,
  // is that a Location offsets the item's own box rather than dropping a graphic onto a canvas.
  const view = await openWindow();
  const html = view.html();
  assert.doesNotMatch(html, /Graphics and Reports/);
  assert.doesNotMatch(html, /Reports tab and per-element scheme editing are not built/);
  assert.doesNotMatch(html, /per-element scheme editing is not built/);
  assert.doesNotMatch(html, /زبانهٔ Reports راهنما/);
  assert.match(html, /Reports tab publishes the assigned reports/);
  assert.match(html, /edits a scheme element by element/);
  assert.match(html, /rather than dropping a graphic onto a canvas/);
  const fa = await openWindow({ locale: "fa-IR" });
  assert.match(fa.html(), /نمودارها/);
  assert.match(fa.html(), /گزارش‌های انتخاب‌شده/);
  assert.doesNotMatch(fa.html(), /ویرایش عنصربه‌عنصرِ طرح در این نسخه ساخته نشده است/);
  assert.match(fa.html(), /بخش Display Properties هر عنصر طرح را جدا ویرایش می‌کند/);
});


// ------------------------------------------------------------------- Reports tab (PUB-001c)

test("the dialog paints Help's Reports tab from the publisher's own report read", async () => {
  const view = await openWindow();
  const html = view.html();
  assert.match(html, /<fieldset data-pw-reports>\s*<legend>Reports<\/legend>/);
  assert.match(html, /data-pw-flag="include_reports"/);
  assert.match(html, /data-pw-report="rep-late"/);
  assert.match(html, /data-pw-report="rep-resource"/);
  assert.match(html, /data-pw-report="rep-late"[^>]*disabled/);
  assert.doesNotMatch(html, /data-pw-reports-empty/);
  // The run state is said, not painted as a number that could read as a true zero.
  assert.match(html, /4 row\(s\)/);
  assert.match(html, /never run/);
});

test("ticking the Reports tab opens the boxes and the chosen reports ride the publish", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwField: "name" }, value: "Riverside Web Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "riverside" });
  await view.type({ dataset: { pwFlag: "include_reports" }, checked: true });
  assert.doesNotMatch(view.html(), /data-pw-report="rep-late"[^>]*disabled/);
  await view.type({ dataset: { pwReport: "rep-late" }, checked: true });
  assert.match(view.html(), /data-pw-report="rep-late"[^>]*checked/);
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.equal(bodyOf(post).include_reports, true);
  assert.deepEqual(bodyOf(post).report_ids, ["rep-late"]);
  assert.equal(bodyOf(post).include_graphics, false);
});

test("clearing the Reports tick drops the assignment instead of sending what the publisher refuses", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwFlag: "include_reports" }, checked: true });
  await view.type({ dataset: { pwReport: "rep-resource" }, checked: true });
  await view.type({ dataset: { pwFlag: "include_reports" }, checked: false });
  assert.match(view.html(), /data-pw-report="rep-resource"[^>]*disabled/);
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.equal(bodyOf(post).include_reports, false);
  assert.deepEqual(bodyOf(post).report_ids, []);
});

test("a report the read did not offer cannot be smuggled into a publish", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwFlag: "include_reports" }, checked: true });
  await view.type({ dataset: { pwReport: "rep:hidden" }, checked: true });
  await view.type({ dataset: { pwField: "name" }, value: "Site" });
  await view.type({ dataset: { pwField: "directory" }, value: "site" });
  await view.tap({ dataset: { pwAction: "publish" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === BASE);
  assert.ok(post, "publish POST was made");
  assert.deepEqual(bodyOf(post).report_ids, []);
  assert.equal(bodyOf(post).include_reports, true);
});

test("a deployment with no report store says so instead of painting dead boxes", async () => {
  const view = await openWindow({ noReports: true });
  const html = view.html();
  assert.match(html, /data-pw-reports-empty/);
  assert.doesNotMatch(html, /data-pw-report="/);
  assert.match(html, /data-pw-flag="include_reports"/);
});

test("editing a published site restores the report assignment its own row carries", async () => {
  const view = await openWindow({
    existing: [
      site({
        website_id: "ws-9",
        directory: "riverside",
        name: "Riverside Web Site",
        include_reports: true,
        report_ids: ["rep-resource"],
      }),
    ],
  });
  await view.tap({ dataset: { pwEditSite: "ws-9" } });
  const html = view.html();
  assert.match(html, /data-pw-editing="ws-9"/);
  assert.match(html, /data-pw-flag="include_reports"[^>]*checked/);
  assert.match(html, /data-pw-report="rep-resource"[^>]*checked/);
  assert.doesNotMatch(html, /data-pw-report="rep-late"[^>]*checked/);
  await view.tap({ dataset: { pwAction: "save-edit" } });
  const patch = writes(view.calls).find((call) => call.method === "PATCH");
  assert.ok(patch, "PATCH was made");
  assert.deepEqual(bodyOf(patch).report_ids, ["rep-resource"]);
  assert.equal(bodyOf(patch).include_reports, true);
});

// ------------------------------------------------------------------- Display Properties (PUB-001d)

test("the dialog paints Help's Item field and eight lines from the publisher's own inventory", async () => {
  // Item, Color, Location, Font, Size, Color, B, I is the printed order of the Splash tab
  // (pages.txt:36582-36589) and of the Main Form tab (pages.txt:33041-33049). The panel may reorder nothing
  // and invent nothing: the seven items are the ones the renderer can actually paint.
  const view = await openWindow();
  const html = view.html();
  assert.match(
    html,
    /<fieldset data-pw-elements data-state="ready" data-pw-selected-element="site-name">\s*<legend>Display Properties<\/legend>/,
  );
  const order = ["item", "color", "location", "font", "size", "format_color", "bold", "italic"];
  const marks = order.map((line) => html.indexOf(`data-pw-element-line="${line}"`));
  assert.deepEqual(marks.filter((at) => at < 0), [], "every Help line is painted");
  assert.deepEqual([...marks].sort((a, b) => a - b), marks, "the lines appear in Help's order");
  assert.deepEqual(
    [...html.matchAll(/data-pw-sample-item="([\w-]+)"/g)].map((match) => match[1]),
    ["site-name", "splash-text", "description"],
    "the sample area holds the items of the selected item's tab",
  );
  assert.match(html, /<optgroup label="Splash"><option value="site-name" selected>/);
  assert.match(html, /<optgroup label="Main Form">/);
  const offered = [
    "site-name",
    "splash-text",
    "description",
    "navigation",
    "page-heading",
    "table-heading",
    "body-text",
  ];
  assert.deepEqual(
    [...html.matchAll(/<option value="([\w:-]+)"/g)]
      .map((match) => match[1])
      .filter((value) => offered.includes(value)),
    offered,
    "the Item select keeps the read's order, splash tab first",
  );
  assert.match(html, /data-pw-element-limits>[^<]*Size 6–96[^<]*-200–1200 \/ -200–800/);
  assert.match(html, /data-pw-element-rule>[^<]*Help prints the two Color lines in this order/);
});

test("choosing an Item moves the eight lines and the sample area to that item's tab", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwElementItem: "page-heading" }, value: "page-heading" });
  const html = view.html();
  assert.match(html, /data-pw-selected-element="page-heading"/);
  assert.match(html, /data-pw-sample data-tab="main"/);
  assert.deepEqual(
    [...html.matchAll(/data-pw-sample-item="([\w-]+)"/g)].map((match) => match[1]),
    ["navigation", "page-heading", "table-heading", "body-text"],
  );
  assert.doesNotMatch(html, /data-pw-sample-item="site-name"/);
  // The lines are blank because the item was never customized, which is the dialog's inherit state.
  assert.match(html, /data-pw-element-field="color" value=""/);
  assert.match(html, /data-pw-element-field="size" value=""/);
  // Font is the one line a select paints, and a select with no blank option answers its first family: an
  // untouched item would show "sans" for a scheme that never chose a font, and the operator would save that.
  assert.match(html, /data-pw-element-field="font"><option value="" selected>/);
  assert.doesNotMatch(html, /data-pw-element-field="font"><option value="sans" selected>/);
});

test("clicking the sample area selects the item, Help's second way to choose it", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { pwSampleItem: "table-heading" } });
  assert.match(view.html(), /data-pw-selected-element="table-heading"/);
  // An item the publisher never offered cannot be selected through the sample either.
  await view.tap({ dataset: { pwSampleItem: "logo" } });
  assert.match(view.html(), /data-pw-selected-element="table-heading"/);
});

test("typing one line sends that element alone, blanks as inherit and flags as booleans", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwElementItem: "page-heading" }, value: "page-heading" });
  await view.type({ dataset: { pwElementField: "color" }, value: "#ffcc00" });
  await view.type({ dataset: { pwElementField: "size" }, value: "30" });
  await view.type({ dataset: { pwElementField: "bold" }, value: "", checked: true });
  await view.tap({ dataset: { pwAction: "save-scheme" } });
  const post = writes(view.calls).find((call) => call.method === "POST" && call.path === `${BASE}/schemes`);
  assert.ok(post, "scheme POST was made");
  assert.deepEqual(bodyOf(post).elements, {
    "page-heading": {
      color: "#ffcc00",
      format_color: null,
      x: null,
      y: null,
      font: null,
      size: 30,
      bold: true,
      // The flag nobody toggled stays unset: a scheme that never said bold is not one that said not-bold.
      italic: null,
    },
  });
});

test("the scheme keeps the elements the panel never showed", async () => {
  // The route replaces the whole map, so an untouched-but-stored item has to ride out again or editing the
  // heading would silently wipe a splash the operator came to look at.
  const view = await openWindow({
    storedElements: {
      "site-name": { color: "#123456", format_color: null, x: 8, y: -2, font: null, size: null, bold: null, italic: null },
      "body-text": { color: null, format_color: null, x: null, y: null, font: "serif", size: 12, bold: false, italic: true },
    },
  });
  await view.type({ dataset: { pwElementItem: "page-heading" }, value: "page-heading" });
  await view.type({ dataset: { pwElementField: "color" }, value: "#aa0000" });
  await view.tap({ dataset: { pwAction: "save-scheme" } });
  const post = writes(view.calls).filter((call) => call.path === `${BASE}/schemes`).pop();
  assert.ok(post, "scheme POST was made");
  const sent = bodyOf(post).elements as Record<string, Record<string, unknown>>;
  assert.deepEqual(Object.keys(sent).sort(), ["body-text", "page-heading", "site-name"]);
  assert.deepEqual(sent["site-name"], {
    color: "#123456",
    format_color: null,
    x: 8,
    y: -2,
    font: null,
    size: null,
    bold: null,
    italic: null,
  });
  assert.equal(sent["body-text"]?.size, 12);
});

test("loading a stored scheme shows what the server kept, line for line", async () => {
  const view = await openWindow({
    storedElements: {
      "page-heading": { color: null, format_color: "#ffcc00", x: null, y: null, font: "monospace", size: 30, bold: true, italic: false },
    },
  });
  await view.type({ dataset: { pwElementItem: "page-heading" }, value: "page-heading" });
  const html = view.html();
  assert.match(html, /data-pw-element-field="format_color" value="#ffcc00"/);
  assert.match(html, /data-pw-element-field="size" value="30"/);
  assert.match(html, /data-pw-element-field="bold"[^>]*checked/);
  assert.match(html, /<option value="monospace" selected>/);
  // A stored family takes the line over: the blank answer is gone, so nothing can be read as "unset" here.
  assert.doesNotMatch(html, /data-pw-element-field="font"><option value="" selected>/);
});

test("the sample area paints a usable line and ignores one the server would refuse", async () => {
  const view = await openWindow();
  await view.type({ dataset: { pwElementField: "format_color" }, value: "#ffcc00" });
  await view.type({ dataset: { pwElementField: "size" }, value: "40" });
  await view.type({ dataset: { pwElementField: "y" }, value: "-4" });
  const painted = /data-pw-sample-item="site-name"[^>]*style="([^"]*)"/.exec(view.html())?.[1] ?? "";
  // The same declarations, in the same order, that _scheme_element_rules writes into the page's style block:
  // Help's first Color is the item's background and its second its text, so the preview cannot promise a
  // change the published site never makes.
  assert.equal(painted, "color:#ffcc00;position:relative;left:0px;top:-4px;font-size:40px");
  await view.type({ dataset: { pwElementField: "color" }, value: "#102030" });
  assert.match(
    /data-pw-sample-item="site-name"[^>]*style="([^"]*)"/.exec(view.html())?.[1] ?? "",
    /^background:#102030;/,
  );
  // Garbage contributes nothing rather than a state the server would refuse: no colour, no out-of-range size.
  await view.type({ dataset: { pwElementField: "format_color" }, value: 'red";position:fixed' });
  await view.type({ dataset: { pwElementField: "size" }, value: "9999" });
  const sample = /data-pw-sample-item="site-name"[^>]*style="([^"]*)"/.exec(view.html())?.[1] ?? "";
  assert.doesNotMatch(sample, /red/);
  assert.doesNotMatch(sample, /fixed/);
  assert.doesNotMatch(sample, /font-size:9999px/);
  assert.match(sample, /background:#102030/);
  assert.equal(
    /data-pw-sample-item="splash-text"[^>]*style="([^"]*)"/.exec(view.html())?.[1],
    "",
    "an item nobody typed previews with no declarations of its own",
  );
});

test("a publisher without the inventory is disclosed, not painted as dead controls", async () => {
  const view = await openWindow({ noElements: true });
  const html = view.html();
  assert.match(html, /<fieldset data-pw-elements data-state="absent">/);
  assert.match(html, /data-pw-elements-unavailable/);
  assert.doesNotMatch(html, /data-pw-element-field=/);
  assert.doesNotMatch(html, /data-pw-sample-item=/);
});

test("a profile without the box sees the element dialog disabled", async () => {
  const view = await openWindow({ canPublish: false });
  const html = view.html();
  assert.match(html, /<select data-pw-element-item disabled>/);
  assert.match(html, /data-pw-element-field="color" value="" disabled/);
  assert.match(html, /disabled data-pw-sample-item="site-name"/);
});

test("the element dialog speaks Persian where the window does", async () => {
  const view = await openWindow({ locale: "fa-IR" });
  const html = view.html();
  assert.match(html, /<legend>ویژگی‌های نمایش<\/legend>/);
  assert.match(html, /ناحیهٔ نمونه — برای ویرایش روی یک عنصر کلیک کنید/);
  assert.match(html, />عنصر\s*</);
});
