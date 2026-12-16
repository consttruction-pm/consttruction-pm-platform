import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { EXTERNAL_APPLICATION_API_VERSION } from "./workspace-external-applications.js";
import {
  externalApplicationLaunchSelection,
  launchFailureMarkup,
  launchWindowMarkup,
  mountWorkspaceExternalApplicationLaunchDialog,
} from "./workspace-external-application-launch.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const RESOLVED = {
  contract_version: EXTERNAL_APPLICATION_API_VERSION,
  entry_name: "status-report",
  scope: "project",
  project_id: "project-1",
  menu_name: "Status Report",
  api_application: "N",
  application: "C:\\Program Files\\p6\\p6report.exe",
  working_dir: "C:\\p6",
  parameters: '/user="$USER" /db=$CURRENT_DBNAME /pw=$AESPASSWORD',
  resolved_parameters: '/user="u-1" /db=$CURRENT_DBNAME /pw=$AESPASSWORD',
  substituted: { $USER: "u-1" },
  withheld: ["$AESPASSWORD"],
  unresolved: ["$CURRENT_DBNAME"],
  revision: 3,
  execution: "not_performed",
  execution_reason: "EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1",
};

test("the selection sends the shell's own tabs and never a baseline it did not pick", () => {
  assert.deepEqual(
    externalApplicationLaunchSelection({
      openProjectIds: ["p1", "p2"],
      selectedProjectId: "p1",
      projectCodes: ["p1", "p2"],
      locale: "fa-IR",
    }),
    {
      openProjects: ["p1", "p2"],
      selectedProject: "p1",
      selectedBaseline: "",
      projectCodes: ["p1", "p2"],
      language: "fa-IR",
    },
  );
  assert.equal(
    externalApplicationLaunchSelection({
      openProjectIds: [],
      selectedProjectId: "p1",
      selectedBaselineId: "bl-9",
      locale: "en-US",
    }).selectedBaseline,
    "bl-9",
  );
  assert.deepEqual(
    externalApplicationLaunchSelection({ openProjectIds: ["p1"], selectedProjectId: "p1", locale: "en" })
      .projectCodes,
    [],
  );
});

test("the window shows the stored tags, the resolved line and what happened to each token", () => {
  const markup = launchWindowMarkup(parse(RESOLVED), "en-US");
  assert.match(markup, /p6report\.exe/);
  assert.match(markup, /C:\\p6/);
  assert.match(markup, /\/user=&quot;u-1&quot;/);
  assert.match(markup, /\$CURRENT_DBNAME/);
  assert.match(markup, /\$AESPASSWORD/);
  assert.match(markup, /This project/);
  assert.match(markup, /revision 3/);
  // D1: the sentence is the transport module's, and it says the line was not executed.
  assert.match(markup, /prepared, not executed/);
  assert.doesNotMatch(markup, /launched the application|has started|is running/i);
  // The withheld credential stays the token the dictionary stored; no value is ever filled in here.
  assert.match(markup, /\/pw=\$AESPASSWORD/);
  assert.doesNotMatch(markup, /\/pw=[^<\s$]/);
});

test("the window speaks the operator's language and escapes a dictionary that holds markup", () => {
  assert.match(launchWindowMarkup(parse(RESOLVED), "fa-IR"), /اجرا نشد/);
  const hostile = parse({
    ...RESOLVED,
    application: "<img src=x onerror=alert(1)>",
    menu_name: "<script>bad</script>",
  });
  const markup = launchWindowMarkup(hostile, "en-US");
  assert.ok(!markup.includes("<img"));
  assert.ok(!markup.includes("<script>"));
  assert.match(markup, /&lt;img src=x onerror=alert\(1\)&gt;/);
});

test("a refusal stays a refusal: the code is named, no empty command line is implied", () => {
  const markup = launchFailureMarkup("PRIVILEGE_DENIED", "en-US");
  assert.match(markup, /PRIVILEGE_DENIED/);
  assert.match(markup, /did not prepare/);
  assert.match(launchFailureMarkup("PRIVILEGE_DENIED", "fa-IR"), /سرور این خط فرمان را آماده نکرد/);
});

// ---------------------------------------------------------------- the mounted window
//
// The harness is the same minimal DOM the Issue Navigator test drives. The visual witness for the
// frame is apps/web/e2e/external-applications-v26.mjs; what is proved here is the wiring: the dialog
// opens on document.body inside the shared modal scope, the read is the server's, and an answered
// payload is never painted into a window the operator already closed.

type Attrs = Record<string, string>;

type FakeEvent = { type: string; target?: FakeElement };

type FakeElement = {
  tagName: string;
  className: string;
  dataset: Record<string, string>;
  attrs: Attrs;
  innerHTML: string;
  textContent: string;
  children: FakeElement[];
  parent: FakeElement | null;
  open: boolean;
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
  showModal: () => void;
  close: () => void;
  readonly isConnected: boolean;
};

const attrName = (selector: string): { name: string; value: string | null } => {
  const match = /\[([\w-]+)(?:=['"]?([^'"\]]*)['"]?)?\]/.exec(selector);
  return match ? { name: match[1], value: match[2] ?? null } : { name: "", value: null };
};

/** `data-external-application-body` as the property this module writes it. */
function datasetKey(name: string): string {
  return name.slice(5).replace(/-([a-z])/g, (_m, letter: string) => letter.toUpperCase());
}

let bodyRoot: FakeElement | null = null;

function connected(el: FakeElement): boolean {
  let node: FakeElement | null = el;
  while (node) {
    if (node === bodyRoot) return true;
    node = node.parent;
  }
  return false;
}

function makeElement(tagName: string): FakeElement {
  const el = {
    tagName,
    className: "",
    dataset: {},
    attrs: {},
    innerHTML: "",
    textContent: "",
    children: [],
    parent: null,
    open: false,
    listeners: new Map(),
    setAttribute: (name: string, value: string) => { el.attrs[name] = value; },
    getAttribute: (name: string) => (name in el.attrs ? el.attrs[name] : null),
    append: (...kids: FakeElement[]) => {
      for (const kid of kids) {
        kid.parent = el;
        el.children.push(kid);
      }
    },
    remove: () => {
      if (el.parent) el.parent.children = el.parent.children.filter((kid) => kid !== el);
      el.parent = null;
    },
    addEventListener: (type: string, fn: (event: FakeEvent) => void) => {
      el.listeners.set(type, [...(el.listeners.get(type) ?? []), fn]);
    },
    dispatchEvent: (event: FakeEvent) => {
      for (const fn of el.listeners.get(event.type) ?? []) fn(event);
      return true;
    },
    closest: (selector: string) => {
      const { name, value } = attrName(selector);
      if (!name) return null;
      if (!(name in el.attrs)) return null;
      return value === null || el.attrs[name] === value ? el : null;
    },
    contains: (node: FakeElement) => node === el || el.children.some((kid) => kid.contains(node)),
    querySelectorAll: () => [],
    showModal: () => { el.open = true; },
    close: () => {
      el.open = false;
      el.dispatchEvent({ type: "close", target: el });
    },
  } as unknown as FakeElement;
  Object.defineProperty(el, "isConnected", { get: () => connected(el) });
  return el;
}

function withFakeDom(run: (body: FakeElement) => Promise<void> | void): Promise<void> {
  const body = makeElement("body");
  bodyRoot = body;
  const holder = globalThis as unknown as { document?: unknown };
  holder.document = {
    body,
    activeElement: null,
    createElement: (tag: string) => makeElement(tag),
    querySelectorAll: (selector: string) => body.children.filter((kid) => {
      const { name } = attrName(selector);
      return name !== "" && (datasetKey(name) in kid.dataset || name in kid.attrs);
    }),
  };
  return Promise.resolve()
    .then(() => run(body))
    .finally(() => {
      delete (holder as { document?: unknown }).document;
      bodyRoot = null;
    });
}

function transportReturning(result: ApiResult<unknown>, calls: string[] = []): ApiTransport {
  return {
    async get(path) {
      calls.push(path);
      return result as ApiResult<never>;
    },
    async post() {
      return { ok: false, error: { code: "UNUSED", retryable: false, message_key: "x", available_actions: [] } };
    },
  };
}

function settled(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

function dialogOf(body: FakeElement): FakeElement {
  const dialog = body.children[body.children.length - 1];
  assert.ok(dialog, "the window was never appended to document.body");
  return dialog;
}

function bodyOf(dialog: FakeElement): FakeElement {
  return dialog.children.find((kid) => "externalApplicationBody" in kid.dataset) as FakeElement;
}

test("the window opens on the body inside the shared modal scope and paints the server's answer", async () => {
  await withFakeDom(async (body) => {
    const calls: string[] = [];
    mountWorkspaceExternalApplicationLaunchDialog({
      transport: transportReturning({ ok: true, data: RESOLVED }, calls),
      context: CONTEXT,
      locale: "en-US",
      entry: { entryName: "status-report", scope: "project" },
      selection: externalApplicationLaunchSelection({
        openProjectIds: ["project-1", "project-2"],
        selectedProjectId: "project-1",
        selectedBaselineId: "bl-9",
        projectCodes: ["project-1"],
        locale: "en-US",
      }),
    });
    const dialog = dialogOf(body);
    assert.equal(dialog.tagName, "dialog");
    assert.deepEqual(dialog.className.split(" "), [
      "cp-desktop-dialog",
      "cp-external-application-dialog",
      "cp-modal-register",
    ]);
    assert.equal(dialog.open, true);
    assert.match(bodyOf(dialog).innerHTML, /Reading the dictionary entry/);
    // The read is the row's own resolve path, with the shell's tabs declared.
    await settled();
    assert.deepEqual(calls, [
      "/api/projects/project-1/external-applications/project/status-report/resolve"
        + "?open_projects=project-1%2Cproject-2&selected_project=project-1"
        + "&selected_baseline=bl-9&project_codes=project-1&language=en-US",
    ]);
    const painted = bodyOf(dialog).innerHTML;
    assert.match(painted, /\/user=&quot;u-1&quot;/);
    assert.match(painted, /prepared, not executed/);
  });
});

test("a payload that claims the application ran is refused, and the window says so", async () => {
  await withFakeDom(async (body) => {
    mountWorkspaceExternalApplicationLaunchDialog({
      transport: transportReturning({ ok: true, data: { ...RESOLVED, execution: "spawned" } }),
      context: CONTEXT,
      locale: "en-US",
      entry: { entryName: "status-report", scope: "global" },
      selection: { openProjects: ["project-1"] },
    });
    await settled();
    const painted = bodyOf(dialogOf(body)).innerHTML;
    assert.match(painted, /EXTERNAL_APPLICATION_UNEXPECTED_EXECUTION/);
    assert.ok(!painted.includes("/user="), "a refused payload must not show a command line");
  });
});

test("an answer that arrives after the operator closed the window is dropped, not queued", async () => {
  await withFakeDom(async (body) => {
    let release!: (value: ApiResult<unknown>) => void;
    const pending = new Promise<ApiResult<unknown>>((resolve) => {
      release = resolve;
    });
    const transport: ApiTransport = {
      async get() {
        return (await pending) as ApiResult<never>;
      },
      async post() {
        return { ok: false, error: { code: "UNUSED", retryable: false, message_key: "x", available_actions: [] } };
      },
    };
    let closed = 0;
    mountWorkspaceExternalApplicationLaunchDialog({
      transport,
      context: CONTEXT,
      locale: "en-US",
      entry: { entryName: "status-report", scope: "global" },
      selection: {},
      onClosed: () => { closed += 1; },
    });
    const dialog = dialogOf(body);
    dialog.close();
    assert.equal(closed, 1);
    assert.equal(body.children.length, 0);
    release({ ok: true, data: RESOLVED });
    await settled();
    // The detached window keeps its loading text and is not re-appended.
    assert.match(bodyOf(dialog).innerHTML, /Reading the dictionary entry/);
    assert.equal(body.children.length, 0);
    assert.equal(closed, 1);
  });
});

test("the close button dismisses the frame the press opened", async () => {
  await withFakeDom(async (body) => {
    let closed = 0;
    mountWorkspaceExternalApplicationLaunchDialog({
      transport: transportReturning({ ok: true, data: RESOLVED }),
      context: CONTEXT,
      locale: "fa-IR",
      entry: { entryName: "status-report", scope: "global" },
      selection: {},
      onClosed: () => { closed += 1; },
    });
    const dialog = dialogOf(body);
    assert.match(dialog.children[0].textContent ?? "", /راه‌اندازی برنامه‌های بیرونی/);
    const actions = dialog.children[2];
    assert.match(actions.innerHTML, /data-external-application-action="close"/);
    const button = makeElement("button");
    button.setAttribute("data-external-application-action", "close");
    dialog.dispatchEvent({ type: "click", target: button });
    assert.equal(closed, 1);
    assert.equal(body.children.length, 0);
  });
});

test("launching a second row replaces the first window instead of stacking two", async () => {
  await withFakeDom(async (body) => {
    const options = {
      transport: transportReturning({ ok: true, data: RESOLVED }),
      context: CONTEXT,
      locale: "en-US",
      entry: { entryName: "status-report", scope: "global" as const },
      selection: {},
    };
    mountWorkspaceExternalApplicationLaunchDialog(options);
    mountWorkspaceExternalApplicationLaunchDialog({ ...options, entry: { entryName: "other", scope: "project" } });
    assert.equal(body.children.length, 1);
    assert.equal(body.children[0].dataset.externalApplicationDialog, "");
  });
});

// Mirrors the transport module's parser without importing it, so the markup tests exercise the
// window with a value the client would only ever build from a served payload.
function parse(value: Record<string, unknown>) {
  return {
    entryName: String(value.entry_name),
    scope: value.scope === "project" ? ("project" as const) : ("global" as const),
    menuName: String(value.menu_name),
    application: String(value.application),
    workingDir: String(value.working_dir),
    parameters: String(value.parameters),
    resolvedParameters: String(value.resolved_parameters),
    substituted: value.substituted as Record<string, string>,
    withheld: value.withheld as string[],
    unresolved: value.unresolved as string[],
    revision: Number(value.revision),
    execution: "not_performed" as const,
    executionReason: String(value.execution_reason),
  };
}
