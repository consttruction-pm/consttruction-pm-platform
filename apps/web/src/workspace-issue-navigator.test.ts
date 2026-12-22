import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { ISSUE_API_VERSION, parseIssue } from "./workspace-issues.js";
import {
  ISSUE_NAVIGATOR_API_VERSION,
  ISSUE_NAVIGATOR_PATH,
  issueNavigatorQuery,
  loadIssueNavigator,
  mountWorkspaceIssueNavigatorDialog,
  navigatorProjectsSelectable,
  navigatorRowCommands,
  navigatorRowKey,
  parseNavigator,
  summarize,
  type NavigatorQuery,
  type NavigatorResult,
  type NavigatorRow,
} from "./workspace-issue-navigator.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "p1", revision: 2 };

/** Mirrors `_dto` in src/construction_pm/p6_issue_api.py, the payload the route forwards. */
function issueDto(issueId: string, projectId: string, revision: number, overrides: Record<string, unknown> = {}) {
  return {
    contract_version: ISSUE_API_VERSION,
    kind: "p6_issue",
    scope: { tenant_id: "t1", project_id: projectId, project_revision: revision },
    issue: {
      issue_id: issueId,
      title: "Late structural drawings",
      description: "Drawing package issued after the planned start.",
      issue_type: "schedule",
      status: "open",
      priority: "high",
      owner: "u-owner",
      responsible_manager: null,
      date_identified: "2026-11-01",
      due_date: "2026-11-20",
      wbs_id: "WBS-1",
      activity_id: "A100",
      document_refs: [],
      resolution_note: null,
      record_revision: 2,
      created_at: "2026-11-01T08:00:00+00:00",
      updated_at: "2026-11-02T08:00:00+00:00",
      ...overrides,
    },
  };
}

function navigatorPayload(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: ISSUE_NAVIGATOR_API_VERSION,
    kind: "p6_issue_navigator",
    state: "open",
    status: null,
    scanned_projects: 2,
    skipped: [],
    truncated: false,
    limit: null,
    listed_by_project: [
      { project_id: "p1", count: 1 },
      { project_id: "p2", count: 1 },
    ],
    issues: [
      issueDto("P1-1", "p1", 2),
      issueDto("P2-1", "p2", 5, { status: "in_progress", wbs_id: null, activity_id: null }),
    ],
    ...overrides,
  };
}

type Calls = {
  gets: string[];
  posts: Array<{ path: string; body: Record<string, unknown> }>;
};

function transportWith(
  result: ApiResult<unknown>,
  calls: Calls,
  notify?: ApiResult<unknown> | ((path: string, body: Record<string, unknown>) => Promise<ApiResult<unknown>>),
): ApiTransport {
  return {
    async get(path) {
      calls.gets.push(path);
      return result as ApiResult<never>;
    },
    async post(path, body) {
      if (!notify) throw new Error("the navigator reads only until Notify is clicked");
      calls.posts.push({ path, body: (body ?? {}) as Record<string, unknown> });
      if (typeof notify === "function") {
        return (await notify(path, (body ?? {}) as Record<string, unknown>)) as ApiResult<never>;
      }
      return notify as ApiResult<never>;
    },
    async put() {
      throw new Error("the navigator reads only");
    },
    async delete() {
      throw new Error("the navigator reads only");
    },
  };
}

function emptyCalls(): Calls {
  return { gets: [], posts: [] };
}

/** Mirrors the receipt in `P6IssueAPI.notify`, including the honest ``delivered: false``. */
function notifyReceiptDto(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: ISSUE_API_VERSION,
    kind: "p6_issue_notify",
    issue_id: "P1-1",
    subject: "Late structural drawings",
    contents: "Issue: Late structural drawings\nType/Status/Priority: schedule / open / high",
    recipients: [
      { user_id: "u-owner", name: "D. Patel", email: "d.patel@tower.example", responsibility: "Owner" },
      { user_id: "u-mgr", name: "M. Ito", email: "", responsibility: "Responsible Manager" },
    ],
    audience_source: "issue-owner-and-responsible-manager",
    unresolved: ["u-mgr"],
    delivered: false,
    reason: "NO_MAIL_TRANSPORT",
    event_sequence: 4,
    record_revision: 2,
    ...overrides,
  };
}

function query(overrides: Partial<NavigatorQuery> = {}): NavigatorQuery {
  return {
    state: "open",
    status: "",
    priority: "",
    owner: "",
    issueType: "",
    search: "",
    limit: null,
    projects: [],
    ...overrides,
  };
}

function resultOf(overrides: Partial<NavigatorResult> = {}): NavigatorResult {
  return {
    state: "open",
    status: null,
    scanned_projects: 2,
    skipped: [],
    truncated: false,
    limit: null,
    listed_by_project: [],
    rows: [],
    ...overrides,
  };
}

const say = (en: string): string => en;

// ---------------------------------------------------------------- the query the window sends

test("a virgin navigator query sends nothing, so the server keeps its own defaults", () => {
  assert.equal(issueNavigatorQuery(query()), "");
});

test("the default open filter is not repeated on the wire", () => {
  // The route treats a missing ?state as open, so sending `state=open` would make the Display
  // Options override look like the only case the client can express.
  assert.doesNotMatch(issueNavigatorQuery(query({ state: "open" })), /state=/);
  assert.equal(issueNavigatorQuery(query({ state: "all" })), "?state=all");
});

test("every cleared control is absent rather than empty", () => {
  const path = issueNavigatorQuery(query({
    state: "all",
    status: "  ",
    priority: "",
    owner: "   ",
    issueType: "",
    search: "",
  }));
  assert.equal(path, "?state=all");
});

test("active filters are encoded, and each narrowing project repeats its own parameter", () => {
  const path = issueNavigatorQuery(query({
    state: "all",
    status: "resolved",
    priority: "critical",
    owner: "u-owner",
    issueType: "safety",
    search: "drawing & revisions",
    limit: 25,
    projects: ["p1", " p2 ", ""],
  }));
  const params = new URLSearchParams(path.slice(1));
  assert.equal(params.get("state"), "all");
  assert.equal(params.get("status"), "resolved");
  assert.equal(params.get("priority"), "critical");
  assert.equal(params.get("owner"), "u-owner");
  assert.equal(params.get("issue_type"), "safety");
  assert.equal(params.get("search"), "drawing & revisions");
  assert.equal(params.get("limit"), "25");
  assert.deepEqual(params.getAll("project"), ["p1", "p2"]);
});

// ---------------------------------------------------------------- reading the contract

test("parseNavigator keeps each row's own project and revision", () => {
  // The register's issue id is unique only inside its project, so a row without its scope cannot
  // be jumped to at all.
  const result = parseNavigator(navigatorPayload());
  assert.deepEqual(
    result.rows.map((row) => [row.project_id, row.project_revision, row.issue.issueId]),
    [["p1", 2, "P1-1"], ["p2", 5, "P2-1"]],
  );
  assert.equal(result.rows[0].issue.title, "Late structural drawings");
  assert.equal(result.rows[1].issue.activityId, null);
  assert.deepEqual(result.listed_by_project, [
    { project_id: "p1", count: 1 },
    { project_id: "p2", count: 1 },
  ]);
});

test("parseNavigator refuses a payload that is not this contract", () => {
  assert.throws(() => parseNavigator({ ...navigatorPayload(), contract_version: "p6-issue-api.v1" }),
    /INVALID_NAVIGATOR_RESPONSE/);
  assert.throws(() => parseNavigator({ ...navigatorPayload(), kind: "p6_issue" }),
    /INVALID_NAVIGATOR_RESPONSE/);
  assert.throws(() => parseNavigator({ ...navigatorPayload(), issues: "P1-1" }),
    /INVALID_NAVIGATOR_RESPONSE/);
  assert.throws(() => parseNavigator(null), /INVALID_NAVIGATOR_RESPONSE/);
});

test("parseNavigator refuses a row whose scope cannot address a project", () => {
  const missingProject = navigatorPayload({
    issues: [{ ...issueDto("P1-1", "p1", 2), scope: { tenant_id: "t1", project_revision: 2 } }],
  });
  assert.throws(() => parseNavigator(missingProject), /INVALID_NAVIGATOR_ROW/);
  const fractionalRevision = navigatorPayload({
    issues: [{ ...issueDto("P1-1", "p1", 2), scope: { tenant_id: "t1", project_id: "p1", project_revision: 1.5 } }],
  });
  assert.throws(() => parseNavigator(fractionalRevision), /INVALID_NAVIGATOR_ROW/);
  // The row's issue body is validated by the register's own parser, not by a looser copy.
  assert.throws(() => parseNavigator(navigatorPayload({
    issues: [{ ...issueDto("P1-1", "p1", 2), issue: { ...issueDto("P1-1", "p1", 2).issue, issue_id: "" } }],
  })), /INVALID_ISSUE_RECORD/);
});

test("parseNavigator reports what the scan could not do instead of hiding it", () => {
  const result = parseNavigator(navigatorPayload({
    scanned_projects: 3,
    truncated: true,
    limit: 200,
    skipped: [
      { project_id: "p3", error: "PROJECT_NOT_READABLE" },
      { project_id: "p4" }, // no code, so nothing is claimed about it
      "not a row",
    ],
    listed_by_project: [{ project_id: "p1", count: "two" }, { project_id: "p2", count: 1 }],
  }));
  assert.equal(result.scanned_projects, 3);
  assert.equal(result.truncated, true);
  assert.equal(result.limit, 200);
  assert.deepEqual(result.skipped, [{ project_id: "p3", error: "PROJECT_NOT_READABLE" }]);
  assert.deepEqual(result.listed_by_project, [
    { project_id: "p1", count: 0 },
    { project_id: "p2", count: 1 },
  ]);
});

test("parseNavigator falls back to the rows it holds when the scan count is absent", () => {
  const payload = navigatorPayload();
  delete (payload as Record<string, unknown>).scanned_projects;
  const result = parseNavigator(payload);
  assert.equal(result.scanned_projects, result.rows.length);
  assert.equal(result.state, "open");
  assert.equal(result.status, null);
});

// ---------------------------------------------------------------- the read itself

test("the navigator reads the aggregated path with the narrowed query", async () => {
  const calls = emptyCalls();
  const result = await loadIssueNavigator(
    transportWith({ ok: true, data: navigatorPayload() }, calls),
    CONTEXT,
    query({ state: "all", projects: ["p2"], status: "resolved" }),
  );
  // Parameter order is the builder's insertion order: the window is stable about what it sends,
  // and tests/test_p6_issue_navigator_routes.py pins the same request through WSGI by its meaning.
  assert.deepEqual(calls.gets, [`${ISSUE_NAVIGATOR_PATH}?state=all&status=resolved&project=p2`]);
  assert.ok(result.ok);
  assert.deepEqual(result.data.rows.map((row) => row.issue.issueId), ["P1-1", "P2-1"]);
});

test("a server refusal reaches the window with its own stable code", async () => {
  const calls = emptyCalls();
  const result = await loadIssueNavigator(
    transportWith({
      ok: false,
      error: { code: "INVALID_STATUS_FILTER", retryable: false, message_key: "error.request.invalid", available_actions: [] },
    }, calls),
    CONTEXT,
    query({ status: "done" }),
  );
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_STATUS_FILTER");
  assert.deepEqual(calls.gets, [`${ISSUE_NAVIGATOR_PATH}?status=done`]);
});

test("a payload on the right path but the wrong contract is a local error, not a blank table", async () => {
  const result = await loadIssueNavigator(
    transportWith({ ok: true, data: { contract_version: "p6-issue-navigator.v2", kind: "p6_issue_navigator", issues: [] } }, emptyCalls()),
    CONTEXT,
    query(),
  );
  assert.equal(result.ok, false);
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_NAVIGATOR_RESPONSE");
  assert.equal(result.error.message_key, "error.request.invalid");
  assert.equal(result.error.retryable, false);
});

// ---------------------------------------------------------------- what a row can honestly run

test("a row is addressed by its project and its own id together", () => {
  assert.equal(navigatorRowKey("p1", "P1-1"), "p1/P1-1");
  // The same issue id in two projects is two rows, which is why the register's id alone is not a key.
  assert.notEqual(navigatorRowKey("p1", "P1-1"), navigatorRowKey("p2", "P1-1"));
});

function rowOf(projectId: string, issueId: string, extra: Record<string, unknown> = {}): NavigatorRow {
  return { project_id: projectId, project_revision: 2, issue: parseIssue(issueDto(issueId, projectId, 2, extra)) };
}

test("each destination is offered only when the record carries its own link", () => {
  // Help, Issue Navigator dialog box (printed Page 92 of 187): Tracking names "its assigned tracking
  // layout", Resources "the selected issue's resource details", Activities and WBS their references.
  // A button whose link the record does not carry would open a blank window, so it is disarmed.
  assert.deepEqual(navigatorRowCommands(rowOf("p1", "P1-1")), {
    tracking: false, activities: true, wbs: true, resources: false, issues: true,
  });
  assert.deepEqual(
    navigatorRowCommands(rowOf("p1", "P1-4", { resource_id: "R-CIVIL", tracking_layout_id: "TL-WEEKLY" })),
    { tracking: true, activities: true, wbs: true, resources: true, issues: true },
  );
  assert.deepEqual(navigatorRowCommands(rowOf("p1", "P1-9", { activity_id: null, wbs_id: null })), {
    tracking: false, activities: false, wbs: false, resources: false, issues: true,
  });
  assert.deepEqual(navigatorRowCommands(null), {
    tracking: false, activities: false, wbs: false, resources: false, issues: false,
  });
  // An assignment stored as blank text is no assignment; the reference parser is what says so.
  assert.deepEqual(
    navigatorRowCommands(rowOf("p1", "P1-5", { resource_id: "   ", tracking_layout_id: "" })),
    { tracking: false, activities: true, wbs: true, resources: false, issues: true },
  );
});

test("the scope control only offers projects this scan actually listed", () => {
  const rows = parseNavigator(navigatorPayload()).rows;
  const options = [
    { project_id: "p1", name: "Tower A" },
    { project_id: "p2", name: "Tower B" },
    { project_id: "p9", name: "Never opened" },
  ];
  assert.deepEqual(navigatorProjectsSelectable(resultOf({ rows }), options), [
    { project_id: "p1", name: "Tower A" },
    { project_id: "p2", name: "Tower B" },
  ]);
  assert.deepEqual(navigatorProjectsSelectable(null, options), []);
  // A project that held the limit's last row is still addressable through listed_by_project.
  assert.deepEqual(
    navigatorProjectsSelectable(resultOf({ rows: [], listed_by_project: [{ project_id: "p2", count: 1 }] }), options),
    [{ project_id: "p2", name: "Tower B" }],
  );
});

// ---------------------------------------------------------------- the window's own words

test("the summary names the scan, the skipped project and the cut", () => {
  const result = resultOf({
    state: "all",
    scanned_projects: 3,
    rows: [rowOf("p1", "P1-1"), rowOf("p2", "P2-1")],
    skipped: [{ project_id: "p3", error: "PROJECT_NOT_READABLE" }],
    truncated: true,
  });
  const line = summarize(result, say, null);
  assert.match(line, /^2 issues · 3 projects scanned · /);
  assert.match(line, /1 project not readable \(PROJECT_NOT_READABLE\)/);
  assert.match(line, /list truncated by the read limit$/);
});

test("the open wording counts only the scoped project when the window is narrowed", () => {
  const result = resultOf({ rows: [rowOf("p1", "P1-1"), rowOf("p2", "P2-1")] });
  assert.equal(summarize(result, say, "p1"), "1 open issues · one project");
  assert.equal(summarize(resultOf({ rows: [] }), say, null), "0 open issues · 2 projects scanned");
  assert.equal(summarize(null, say, null), "Reading…");
});

// ---------------------------------------------------------------- the mounted window
//
// The harness is the same minimal DOM the Tracking Layouts register drives: `globalThis.document`
// with elements that store attributes, dispatch to their own listeners, and match the selectors this
// window asks about. It exists to prove the wiring between controls, the read and the jump callback;
// the visual witness for the frame is apps/web/e2e/issue-navigator-v26.mjs.

type Attrs = Record<string, string>;

type FakeEvent = { type: string; target?: FakeElement; key?: string };

type FakeElement = {
  tagName: string;
  className: string;
  dataset: Record<string, string>;
  attrs: Attrs;
  innerHTML: string;
  children: FakeElement[];
  parent: FakeElement | null;
  open: boolean;
  shownModal: boolean;
  value?: string;
  checked?: boolean;
  listeners: Map<string, Array<(event: FakeEvent) => void>>;
  setAttribute: (name: string, value: string) => void;
  getAttribute: (name: string) => string | null;
  append: (...kids: FakeElement[]) => void;
  remove: () => void;
  addEventListener: (type: string, fn: (event: FakeEvent) => void) => void;
  dispatchEvent: (event: FakeEvent) => boolean;
  closest: (selector: string) => FakeElement | null;
  contains: (node: FakeElement) => boolean;
  querySelectorAll: (selector: string) => FakeElement[];
  focus: () => void;
  showModal: () => void;
  close: () => void;
};

const attrName = (selector: string): { name: string; value: string | null } => {
  const match = /\[([\w-]+)(?:=['"]?([^'"\]]*)['"]?)?\]/.exec(selector);
  return match ? { name: match[1], value: match[2] ?? null } : { name: "", value: null };
};

function makeElement(tagName: string): FakeElement {
  const el: FakeElement = {
    tagName,
    className: "",
    dataset: {},
    attrs: {},
    innerHTML: "",
    children: [],
    parent: null,
    open: false,
    shownModal: false,
    listeners: new Map(),
    setAttribute: (name, value) => { el.attrs[name] = value; },
    getAttribute: (name) => (name in el.attrs ? el.attrs[name] : null),
    append: (...kids) => {
      for (const kid of kids) {
        kid.parent = el;
        el.children.push(kid);
      }
    },
    remove: () => {
      if (el.parent) el.parent.children = el.parent.children.filter((kid) => kid !== el);
      el.parent = null;
    },
    addEventListener: (type, fn) => { el.listeners.set(type, [...(el.listeners.get(type) ?? []), fn]); },
    dispatchEvent: (event) => {
      for (const fn of el.listeners.get(event.type) ?? []) fn(event);
      return true;
    },
    // The window only asks for its own row/action selectors, so the attribute it names is enough.
    closest: (selector) => {
      const { name, value } = attrName(selector);
      if (!name) return null;
      if (!(name in el.attrs)) return null;
      return value === null || el.attrs[name] === value ? el : null;
    },
    contains: (node) => node === el || el.children.some((kid) => kid.contains(node)),
    querySelectorAll: () => [],
    focus: () => undefined,
    showModal: () => { el.open = true; el.shownModal = true; },
    close: () => {
      el.open = false;
      el.dispatchEvent({ type: "close", target: el });
    },
  };
  return el;
}

function elementWithAttrs(tagName: string, attrs: Attrs, extra: Partial<FakeElement> = {}): FakeElement {
  const el = makeElement(tagName);
  el.attrs = { ...attrs };
  // A real element exposes `data-nav-key` as dataset.navKey, and the window reads rows that way.
  for (const [name, value] of Object.entries(attrs)) {
    if (!name.startsWith("data-")) continue;
    const key = name.slice(5).replace(/-([a-z])/g, (_m, letter: string) => letter.toUpperCase());
    el.dataset[key] = value;
  }
  return Object.assign(el, extra);
}

function withFakeDom(run: (body: FakeElement) => Promise<void> | void): Promise<void> {
  const body = makeElement("body");
  const holder = globalThis as unknown as { document?: unknown };
  holder.document = {
    body,
    activeElement: null,
    createElement: (tag: string) => makeElement(tag),
    querySelectorAll: (selector: string) => body.children.filter((kid) => {
      const { name } = attrName(selector);
      // dataset.issueNavigatorDialog is written as `= ""`, so presence of the key is the match.
      return name === "data-issue-navigator-dialog" ? "issueNavigatorDialog" in kid.dataset : false;
    }),
  };
  return Promise.resolve()
    .then(() => run(body))
    .then(undefined, (error) => {
      delete holder.document;
      throw error;
    })
    .then(() => {
      delete holder.document;
    });
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

test("the navigator frame is a body-appended modal that registers with the modal scope", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    const options = {
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }, { project_id: "p2", name: "Tower B" }],
    };
    mountWorkspaceIssueNavigatorDialog(options);
    const dialog = body.children[0];
    assert.ok(dialog, "the navigator opens on document.body, not inside the app shell");
    assert.equal(dialog.tagName, "dialog");
    assert.deepEqual(dialog.className.split(" "), [
      "cp-desktop-dialog",
      "cp-issue-navigator-dialog",
      "cp-modal-register",
    ]);
    assert.equal(dialog.attrs["aria-labelledby"], "cp-issue-navigator-heading");
    assert.ok(dialog.shownModal, "the window must be shown modally, not appended unshown");
    await settle();
    const host = dialog.children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host, "the page mounts into its own host so the frame survives a re-render");
    assert.match(host.innerHTML, /id="cp-issue-navigator-heading"/);
    assert.match(host.innerHTML, /<table class="cp-admin-table">/);
    assert.match(host.innerHTML, /data-issue-nav-row data-nav-key="p1\/P1-1"/);
    assert.equal(calls.gets.length, 1, "one read per mount, and none before the frame exists");

    let closes = 0;
    mountWorkspaceIssueNavigatorDialog({ ...options, onClosed: () => { closes += 1; } });
    assert.equal(body.children.length, 1, "a second open replaces the navigator instead of stacking it");
    body.children[0].close();
    assert.equal(closes, 1, "onClosed runs exactly once per close");
    assert.equal(body.children.length, 0, "a closed navigator must not stay on the body");
  }));

test("the window asks for open issues first and the frame names both projects", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }, { project_id: "p2", name: "Tower B" }],
    });
    await settle();
    assert.deepEqual(calls.gets, [ISSUE_NAVIGATOR_PATH]);
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    assert.match(host.innerHTML, />Tower A</);
    assert.match(host.innerHTML, />Tower B</);
    assert.match(host.innerHTML, /2 open issues · 2 projects scanned/);
    // Help's Issue Navigator names five destination buttons, and the window paints all five in the
    // order the reference gives them (printed Page 92 of 187: Tracking, Activities, WBS, Resources,
    // Issue Details). Notify is the sixth entry in Help's order; it is its own control, not a jump,
    // because it opens no window — it records a notification request against the selected issue.
    const jumps = [...host.innerHTML.matchAll(/data-nav-jump="([a-z]+)"/g)].map((match) => match[1]);
    assert.deepEqual(jumps, ["tracking", "activities", "wbs", "resources", "issues"]);
    assert.doesNotMatch(host.innerHTML, /data-nav-jump="notify"/);
    assert.match(host.innerHTML, /<button type="button" data-nav-notify disabled>Notify<\/button>/);
    // No row is selected yet, so every destination is disarmed rather than hidden: the buttons are
    // the window's shape, and the record decides which one a click may run.
    assert.equal(
      [...host.innerHTML.matchAll(/data-nav-jump="[a-z]+" disabled/g)].length,
      5,
      "an unselected row must leave all five destinations disarmed",
    );
  }));

test("a cleared filter re-reads without that parameter, and the override adds state=all", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "change",
      target: elementWithAttrs("select", { "data-nav-filter": "status" }, { value: "resolved" }),
    });
    await settle();
    assert.deepEqual(calls.gets, [ISSUE_NAVIGATOR_PATH, `${ISSUE_NAVIGATOR_PATH}?status=resolved`]);
    host.dispatchEvent({
      type: "change",
      target: elementWithAttrs("select", { "data-nav-filter": "status" }, { value: "" }),
    });
    await settle();
    assert.equal(calls.gets[2], ISSUE_NAVIGATOR_PATH, "clearing the field removes the filter");
    host.dispatchEvent({
      type: "change",
      target: elementWithAttrs("input", { "data-nav-action": "toggle-all-state" }, { checked: true }),
    });
    await settle();
    assert.equal(calls.gets[3], `${ISSUE_NAVIGATOR_PATH}?state=all`);
  }));

test("a filter changed while a read is in flight is applied when that read settles", () =>
  withFakeDom(async (body) => {
    const calls: string[] = [];
    let release!: (value: ApiResult<never>) => void;
    const held: Promise<ApiResult<never>> = new Promise((resolve) => { release = resolve; });
    const transport: ApiTransport = {
      async get(path) {
        calls.push(path);
        return calls.length === 1 ? held : ({ ok: true, data: navigatorPayload() } as ApiResult<never>);
      },
      async post() {
        throw new Error("the navigator reads only");
      },
      async put() {
        throw new Error("the navigator reads only");
      },
      async delete() {
        throw new Error("the navigator reads only");
      },
    };
    mountWorkspaceIssueNavigatorDialog({ transport, context: CONTEXT, locale: "en", projects: [] });
    await settle();
    assert.deepEqual(calls, [ISSUE_NAVIGATOR_PATH], "the first read is still open");
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "change",
      target: elementWithAttrs("input", { "data-nav-filter": "owner" }, { value: "u-owner" }),
    });
    await settle();
    assert.deepEqual(calls, [ISSUE_NAVIGATOR_PATH], "a second read must not overlap the first");
    release({ ok: true, data: navigatorPayload() } as ApiResult<never>);
    await settle();
    // The change survives the busy window instead of being dropped on the floor.
    assert.deepEqual(calls, [ISSUE_NAVIGATOR_PATH, `${ISSUE_NAVIGATOR_PATH}?owner=u-owner`]);
  }));

test("the scope switch narrows the scan to the open project", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "change",
      target: elementWithAttrs("select", { "data-nav-action": "change-scope" }, { value: "current" }),
    });
    await settle();
    assert.equal(calls.gets[1], `${ISSUE_NAVIGATOR_PATH}?project=p1`);
    assert.match(host.innerHTML, /1 open issues · one project/);
  }));

test("selecting a row arms its buttons and the jump carries the row's own project", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    const jumps: Array<{ target: string; projectId: string; issueId: string }> = [];
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }, { project_id: "p2", name: "Tower B" }],
      onJump: (target, row) => jumps.push({ target, projectId: row.project_id, issueId: row.issue.issueId }),
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    // Before a row is selected, no destination button may run.
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "issues" }),
    });
    assert.deepEqual(jumps, [], "an unselected row cannot be jumped to");

    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p2/P2-1" }),
    });
    assert.match(host.innerHTML, /data-nav-key="p2\/P2-1" [^>]*aria-selected="true"/);
    // This row has neither an activity nor a WBS link, so only Issue Details is armed.
    assert.match(host.innerHTML, /<button type="button" data-nav-jump="issues" title="Open this issue/);
    assert.match(host.innerHTML, /<button type="button" data-nav-jump="activities" disabled/);
    assert.match(host.innerHTML, /<button type="button" data-nav-jump="wbs" disabled/);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "issues" }),
    });
    assert.deepEqual(jumps, [{ target: "issues", projectId: "p2", issueId: "P2-1" }]);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "wbs" }),
    });
    assert.equal(jumps.length, 1, "a disabled destination must not run even when clicked");

    // A first-project row does carry both links, so both buttons arm.
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    assert.doesNotMatch(host.innerHTML, /data-nav-jump="activities" disabled/);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "activities" }),
    });
    assert.deepEqual(jumps[1], { target: "activities", projectId: "p1", issueId: "P1-1" });
  }));

test("an issue that names a resource and a layout can be jumped to both", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    const jumps: string[] = [];
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({
        ok: true,
        data: navigatorPayload({
          scanned_projects: 1,
          listed_by_project: [{ project_id: "p1", count: 1 }],
          issues: [issueDto("P1-3", "p1", 2, { resource_id: "R-CIVIL", tracking_layout_id: "TL-WEEKLY" })],
        }),
      }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }],
      onJump: (target, row) => jumps.push(`${target}:${row.issue.issueId}`),
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    // Help's two assignment buttons are painted disarmed until the selected row actually carries
    // the reference; this one carries both, so both become clickable.
    assert.match(host.innerHTML, /data-nav-jump="tracking" disabled/);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-3" }),
    });
    assert.doesNotMatch(host.innerHTML, /data-nav-jump="tracking" disabled/);
    assert.doesNotMatch(host.innerHTML, /data-nav-jump="resources" disabled/);
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-jump": "tracking" }) });
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-jump": "resources" }) });
    assert.deepEqual(jumps, ["tracking:P1-3", "resources:P1-3"]);
  }));

// ---- ISSUE-002 D4 stage 3: Help's Notify entry on the Issue Navigator
//
// "Notify: Sends email about the selected issue." (printed Page 92 of 187). This product has no mail
// transport, so the control records the request and the window has to say so; the tests below pin
// both halves — that the write is addressed to the row's own project, and that no wording in the
// receipt is allowed to read as a delivered message.

test("Notify records the request against the selected row's own project", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith(
        { ok: true, data: navigatorPayload() },
        calls,
        { ok: true, data: notifyReceiptDto({ issue_id: "P2-1" }) },
      ),
      context: CONTEXT,
      locale: "en",
      projects: [{ project_id: "p1", name: "Tower A" }, { project_id: "p2", name: "Tower B" }],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    // An unselected row cannot be notified about, and the control must not post behind the table.
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-notify": "" }) });
    assert.deepEqual(calls.posts, [], "Notify is the record's action, not the window's");

    // P2-1 belongs to p2, so the receipt has to be written there rather than to the context project.
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p2/P2-1" }),
    });
    assert.doesNotMatch(host.innerHTML, /data-nav-notify disabled/);
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-notify": "" }) });
    assert.match(
      host.innerHTML,
      /<button type="button" data-nav-notify disabled>Recording…<\/button>/,
      "a recording request must show as in flight, and the control must be disarmed while it is",
    );
    // A second click during the same request must not queue a second notification.
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-notify": "" }) });
    await settle();
    assert.equal(calls.posts.length, 1, "one click while Recording… must not double-record");
    assert.deepEqual(calls.posts[0], {
      path: "/api/projects/p2/p6/issues/P2-1/notify",
      // No recipients and no addition: the audience comes from the record, not from this window.
      body: {},
    });
    assert.doesNotMatch(host.innerHTML, /data-nav-notice="error"/);
    assert.match(host.innerHTML, /data-nav-notice="ok" role="status"/);
    const notice = /data-nav-notice="ok"[^>]*>([^<]*)</.exec(host.innerHTML);
    assert.ok(notice, "the receipt must be readable text, not an attribute");
    assert.equal(
      notice[1],
      "Recorded a notification request for P2-1 to the issue&#39;s owner and responsible manager: "
      + "D. Patel (Owner), M. Ito (Responsible Manager). No email address for u-mgr in the Users "
      + "window. No mail was sent (NO_MAIL_TRANSPORT).",
    );
    // Nothing in the frame may read as a delivered message; only "recorded" is true here.
    assert.doesNotMatch(host.innerHTML, /(mail|message|email) (has been |was )?sent\b(?!\s*\()/i);
    assert.match(host.innerHTML, /<button type="button" data-nav-notify>Notify<\/button>/);

    // The receipt belongs to the row that asked for it, so it cannot follow a new selection around.
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    assert.doesNotMatch(host.innerHTML, /data-nav-notice/);
    assert.equal(calls.posts.length, 1);
  }));

test("a refused Notify says which code refused it", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls, {
        ok: false,
        error: {
          code: "ISSUE_NOT_FOUND",
          retryable: false,
          message_key: "issue.not_found",
          available_actions: [],
        },
      }),
      context: CONTEXT,
      locale: "en",
      projects: [],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-notify": "" }) });
    await settle();
    assert.equal(calls.posts.length, 1);
    assert.match(host.innerHTML, /data-nav-notice="error" role="alert"/);
    assert.match(host.innerHTML, /Notify refused for P1-1 \(ISSUE_NOT_FOUND\)\./);
    // The button returns to its armed label, so the operator can act again after a refusal.
    assert.match(host.innerHTML, /<button type="button" data-nav-notify>Notify<\/button>/);
  }));

test("a receipt that claims a delivered mail is refused, not displayed", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith(
        { ok: true, data: navigatorPayload() },
        calls,
        { ok: true, data: notifyReceiptDto({ delivered: true }) },
      ),
      context: CONTEXT,
      locale: "en",
      projects: [],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-notify": "" }) });
    await settle();
    assert.equal(calls.posts.length, 1);
    assert.match(host.innerHTML, /data-nav-notice="error"/);
    assert.match(host.innerHTML, /Notify refused for P1-1 \(INVALID_ISSUE_NOTIFY_RESPONSE\)\./);
    assert.doesNotMatch(host.innerHTML, /Recorded a notification request/);
  }));

test("a jump dismisses the modal before it hands the record to the shell", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    // The order is the behaviour: closing a modal returns focus to whatever opened it, so a close
    // that ran after the handoff would take focus back off the row the destination window selected.
    const seen: Array<{ target: string; onBody: boolean; open: boolean }> = [];
    let closes = 0;
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [],
      onClosed: () => { closes += 1; },
      onJump: (target) => seen.push({
        target,
        onBody: body.children.length > 0,
        open: Boolean(body.children[0]?.open),
      }),
    });
    await settle();
    const dialog = body.children[0];
    const host = dialog.children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "activities" }),
    });
    assert.deepEqual(seen, [{ target: "activities", onBody: false, open: false }]);
    assert.equal(body.children.length, 0, "the navigator still covers the window it jumped to");
    assert.equal(dialog.open, false, "the modal was left shown");
    assert.equal(closes, 1, "a jump bypasses the register's own close path");

    // The handoff is only for a button the row actually arms: an unarmed destination must leave
    // the window where it is, because the user is still choosing.
    mountWorkspaceIssueNavigatorDialog({      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [],
      onClosed: () => { closes += 1; },
      onJump: (target) => seen.push({ target, onBody: true, open: true }),
    });
    await settle();
    const second = body.children[0];
    const secondHost = second.children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(secondHost);
    secondHost.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p2/P2-1" }),
    });
    secondHost.dispatchEvent({
      type: "click",
      target: elementWithAttrs("button", { "data-nav-jump": "activities" }),
    });
    assert.equal(seen.length, 1, "an unarmed destination ran the handoff");
    assert.equal(body.children.length, 1, "a refused click closed the window");
    assert.equal(second.open, true, "a refused click closed the modal");
    assert.equal(closes, 1, `close paths ran ${closes} times for one jump`);
  }));

test("double-clicking a row goes straight to its Issue Details", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    const jumps: string[] = [];
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({ ok: true, data: navigatorPayload() }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [],
      onJump: (target, row) => jumps.push(`${target}:${row.project_id}/${row.issue.issueId}`),
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "dblclick",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    assert.deepEqual(jumps, ["issues:p1/P1-1"]);
  }));

test("a failed read says which code refused instead of showing an empty table", () =>
  withFakeDom(async (body) => {
    const calls = emptyCalls();
    mountWorkspaceIssueNavigatorDialog({
      transport: transportWith({
        ok: false,
        error: { code: "INVALID_STATE_FILTER", retryable: false, message_key: "error.request.invalid", available_actions: [] },
      }, calls),
      context: CONTEXT,
      locale: "en",
      projects: [],
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    assert.match(host.innerHTML, /could not be read \(INVALID_STATE_FILTER\)/);
    assert.doesNotMatch(host.innerHTML, /<table/, "a refusal is not presented as an empty register");
  }));

test("a reload that loses the selected row drops the selection too", () =>
  withFakeDom(async (body) => {
    let payload: unknown = navigatorPayload();
    const calls: Calls = { gets: [], posts: [] };
    const transport: ApiTransport = {
      async get(path) {
        calls.gets.push(path);
        return { ok: true, data: payload } as ApiResult<never>;
      },
      async post() { throw new Error("unused"); },
      async put() { throw new Error("unused"); },
      async delete() { throw new Error("unused"); },
    };
    mountWorkspaceIssueNavigatorDialog({
      transport, context: CONTEXT, locale: "en", projects: [],
      onJump: () => { throw new Error("no jump expected once the row is gone"); },
    });
    await settle();
    const host = body.children[0].children.find((kid) => "issueNavigatorHost" in kid.dataset);
    assert.ok(host);
    host.dispatchEvent({
      type: "click",
      target: elementWithAttrs("td", { "data-issue-nav-row": "", "data-nav-key": "p1/P1-1" }),
    });
    assert.match(host.innerHTML, /aria-selected="true"/);
    payload = navigatorPayload({ issues: [issueDto("P2-9", "p2", 5)], listed_by_project: [] });
    host.dispatchEvent({ type: "click", target: elementWithAttrs("button", { "data-nav-action": "reload" }) });
    await settle();
    assert.doesNotMatch(host.innerHTML, /aria-selected="true"/, "a row the read no longer returns cannot stay selected");
  }));

// ---------------------------------------------------------------- the contract the window claims

test("the navigator is its own contract on its own top-level path", () => {
  // Help opens the window from Tools rather than from a project, so the path carries no project id;
  // pinning both together keeps a rename from quietly turning it back into a per-project register.
  assert.equal(ISSUE_NAVIGATOR_API_VERSION, "p6-issue-navigator.v1");
  assert.equal(ISSUE_NAVIGATOR_PATH, "/api/p6/issue-navigator");
});
