import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { ADMIN_API_VERSION } from "./workspace-administration.js";
import type { ContextMenuRequest } from "./workspace-context-menu.js";
import {
  bindWebsiteGestures,
  firstSiteToken,
  isSiteShaped,
  PRINTED_SITE_SCHEMES,
  readWebsiteVerdict,
  reportWebsiteNotice,
  runSiteCopy,
  runSiteLaunch,
  siteActionNotice,
  siteTokenAt,
  websiteMenuItems,
  websiteTargetAt,
  type SiteLaunchDecision,
  type WebsiteTarget,
} from "./workspace-website-launch.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };
const LAUNCHABLE_PATH = "/api/projects/project-1/administration/preferences/exception-sites/launchable";

function decision(url: string, launchable: boolean, decidedBy: string | null = null): SiteLaunchDecision {
  return { url, launchable, decidedBy, overrideOf: null };
}

function verdictOf(
  url: string,
  launchable: boolean,
  decidedBy: string | null = null,
): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    decisions: [{ url, launchable, decided_by: decidedBy, override_of: null }],
  };
}

function failure(code: string): ApiResult<never> {
  return { ok: false, error: { code, retryable: false, message_key: "x", available_actions: [] } };
}

type Call = { path: string; body: unknown };

function verdictTransport(result: ApiResult<unknown>, calls: Call[] = []): ApiTransport {
  return {
    async get() {
      return failure("UNUSED");
    },
    async post(path: string, body: unknown) {
      calls.push({ path, body });
      return result as ApiResult<never>;
    },
  } as unknown as ApiTransport;
}

function target(token: string, over: Partial<WebsiteTarget> = {}): WebsiteTarget {
  return { token, inEditField: false, gesture: "double-click", ...over };
}

test("the token under a caret is the whitespace-delimited run, %20 and all", () => {
  const line = "docs: https://www.magnacorp.com/my%20drive next";
  assert.equal(siteTokenAt(line, 0), "docs:");
  assert.equal(siteTokenAt(line, line.indexOf("https")), "https://www.magnacorp.com/my%20drive");
  assert.equal(siteTokenAt(line, line.length - 2), "next");
  // A path cannot hold a space (24747-24748), so a caret over the gap belongs to no token.
  assert.equal(siteTokenAt(line, line.indexOf(" next")), null);
  // A click on the last glyph reports the offset just past it, and still belongs to that token.
  assert.equal(siteTokenAt("https://x.example", 17), "https://x.example");
  assert.equal(siteTokenAt("", 3), null);
});

test("shape decides what is worth asking about, and only the six printed schemes qualify", () => {
  for (const scheme of PRINTED_SITE_SCHEMES) {
    assert.equal(isSiteShaped(`${scheme}magnacorp.com`), true, scheme);
  }
  // The scheme alone names no site, and a bare host is not one of the printed templates either.
  assert.equal(isSiteShaped("https://"), false);
  assert.equal(isSiteShaped("www.magnacorp.com"), false);
  assert.equal(isSiteShaped("HTTPS://WWW.MAGNACORP.COM"), true);
  assert.equal(isSiteShaped("gopher://magnacorp.com"), false);
  assert.equal(firstSiteToken("open apps.magnacorp.com please"), null);
  assert.equal(
    firstSiteToken("see http://server.magnacorp.com/user/942374/my-drive for the plan"),
    "http://server.magnacorp.com/user/942374/my-drive",
  );
});

test("the verdict is read from the batch route, and the address is sent exactly as written", async () => {
  const calls: Call[] = [];
  const verdict = await readWebsiteVerdict(
    verdictTransport({ ok: true, data: verdictOf("https://www.magnacorp.com/my%20drive", true, "https://*.magnacorp.com") }, calls),
    CONTEXT,
    "https://www.magnacorp.com/my%20drive",
  );
  // JSON, not a query string: a query would percent-decode the %20 the stored template needs.
  assert.deepEqual(calls, [{
    path: LAUNCHABLE_PATH,
    body: { urls: ["https://www.magnacorp.com/my%20drive"] },
  }]);
  assert.equal(verdict.failureCode, null);
  assert.equal(verdict.decision?.launchable, true);
  assert.equal(verdict.decision?.decidedBy, "https://*.magnacorp.com");
});

test("an unreadable answer is a code, not a guess about availability", async () => {
  const refused = await readWebsiteVerdict(verdictTransport(failure("ADMIN_PERMISSION_DENIED")), CONTEXT, "https://x.com");
  assert.deepEqual(refused, { decision: null, failureCode: "ADMIN_PERMISSION_DENIED" });

  const shifted = await readWebsiteVerdict(
    verdictTransport({ ok: true, data: verdictOf("https://other.example", true) }),
    CONTEXT,
    "https://x.com",
  );
  assert.deepEqual(shifted, { decision: null, failureCode: "SITE_DECISION_MISSING" });
});

test("a double-click over a shown website offers Launch alone (24735-24737)", () => {
  const items = websiteMenuItems(
    target("https://www.magnacorp.com/document"),
    { decision: decision("https://www.magnacorp.com/document", true), failureCode: null },
    "en-US",
  );
  assert.deepEqual(items.map((item) => [item.command, item.disabled]), [["site-launch", false]]);
});

test("a right-click in a field in edit mode adds Copy (24738-24739), and a shown row does not", () => {
  const editing = websiteMenuItems(
    target("https://www.magnacorp.com/document", { inEditField: true, gesture: "right-click" }),
    { decision: decision("https://www.magnacorp.com/document", true), failureCode: null },
    "en-US",
  );
  assert.deepEqual(editing.map((item) => item.command), ["site-launch", "site-copy"]);
  const shown = websiteMenuItems(
    target("https://www.magnacorp.com/document", { gesture: "right-click" }),
    { decision: decision("https://www.magnacorp.com/document", true), failureCode: null },
    "en-US",
  );
  assert.deepEqual(shown.map((item) => item.command), ["site-launch"]);
});

test("an unmarked row is refused with the checkbox's own sentence (31250)", () => {
  const items = websiteMenuItems(
    target("https://apps.magnacorp.com"),
    { decision: decision("https://apps.magnacorp.com", false, "https://apps.magnacorp.com"), failureCode: null },
    "en-US",
  );
  assert.equal(items[0]?.disabled, true);
  assert.match(items[0]?.reason ?? "", /its checkbox is not marked/);
  assert.match(items[0]?.reason ?? "", /marked websites are launchable by users/);
});

test("a website the list does not reach is refused with p. 4's own sentence (24745)", () => {
  const items = websiteMenuItems(
    target("https://unlisted.example"),
    { decision: decision("https://unlisted.example", false, null), failureCode: null },
    "en-US",
  );
  assert.equal(items[0]?.disabled, true);
  assert.match(items[0]?.reason ?? "", /No entry of the Exception Site List covers this website/);
});

test("when the server did not answer, Launch stays disabled and Copy is still offered", () => {
  const items = websiteMenuItems(
    target("https://x.example", { inEditField: true, gesture: "right-click" }),
    { decision: null, failureCode: "TRANSPORT_UNAVAILABLE" },
    "en-US",
  );
  assert.deepEqual(items.map((item) => [item.command, item.disabled]), [["site-launch", true], ["site-copy", false]]);
  assert.match(items[0]?.reason ?? "", /did not answer whether this website is launchable \(TRANSPORT_UNAVAILABLE\)/);
  // Persian says the same thing in full sentences, with the code intact.
  assert.match(
    websiteRefusalText(target("https://x.example"), { decision: null, failureCode: "HTTP_404" }, "fa-IR"),
    /سرور پاسخ نداده/,
  );
});

// Reached through the exported refusal so the Persian branch is asserted where the code states it.
function websiteRefusalText(
  item: WebsiteTarget,
  verdict: { decision: SiteLaunchDecision | null; failureCode: string | null },
  locale: string,
): string {
  const items = websiteMenuItems(item, verdict, locale);
  return items[0]?.reason ?? "";
}

test("launch hands the exact address to the browser, and nothing else", () => {
  const opened: string[] = [];
  const result = runSiteLaunch(
    target("https://www.magnacorp.com/my%20drive"),
    { decision: decision("https://www.magnacorp.com/my%20drive", true), failureCode: null },
    (url) => {
      opened.push(url);
      return {};
    },
  );
  assert.deepEqual(opened, ["https://www.magnacorp.com/my%20drive"]);
  assert.deepEqual(result, { ok: true, code: null });
});

test("an unlaunchable verdict is refused locally, even if a caller reaches launch directly", () => {
  let opened = 0;
  const open = () => {
    opened += 1;
    return {};
  };
  assert.deepEqual(
    runSiteLaunch(target("https://x.example"), { decision: decision("https://x.example", false), failureCode: null }, open),
    { ok: false, code: "SITE_NOT_LAUNCHABLE" },
  );
  assert.deepEqual(
    runSiteLaunch(target("https://x.example"), { decision: null, failureCode: "HTTP_404" }, open),
    { ok: false, code: "HTTP_404" },
  );
  assert.equal(opened, 0);
});

test("an answer about a different string than the record holds opens neither of them", () => {
  const opened: string[] = [];
  assert.deepEqual(
    runSiteLaunch(
      target("https://apps.magnacorp.com"),
      { decision: decision("https://www.magnacorp.com", true), failureCode: null },
      (url) => {
        opened.push(url);
        return {};
      },
    ),
    { ok: false, code: "SITE_DECISION_URL_MISMATCH" },
  );
  assert.deepEqual(opened, []);
});

test("a blocked popup or a throwing opener is reported as no launch", () => {
  const verdict = { decision: decision("https://x.example", true), failureCode: null };
  assert.deepEqual(runSiteLaunch(target("https://x.example"), verdict, () => null), {
    ok: false,
    code: "SITE_LAUNCH_BLOCKED",
  });
  assert.deepEqual(runSiteLaunch(target("https://x.example"), verdict, () => {
    throw new Error("blocked");
  }), { ok: false, code: "SITE_LAUNCH_REFUSED" });
  assert.match(
    siteActionNotice("launch", { ok: false, code: "SITE_LAUNCH_BLOCKED" }, "https://x.example", "en-US"),
    /did not open a new tab/,
  );
  assert.doesNotMatch(
    siteActionNotice("launch", { ok: false, code: "SITE_LAUNCH_BLOCKED" }, "https://x.example", "en-US"),
    /was handed to the browser/,
  );
});

test("copy writes once, and says so only when the browser took the text", async () => {
  const writes: string[] = [];
  assert.deepEqual(await runSiteCopy("https://x.example", (value) => {
    writes.push(value);
  }), { ok: true, code: null });
  assert.deepEqual(writes, ["https://x.example"]);

  assert.deepEqual(await runSiteCopy("https://x.example", null), {
    ok: false,
    code: "SITE_CLIPBOARD_UNAVAILABLE",
  });
  assert.deepEqual(await runSiteCopy("https://x.example", () => Promise.reject(new Error("denied"))), {
    ok: false,
    code: "SITE_CLIPBOARD_REFUSED",
  });
  const notice = siteActionNotice("copy", { ok: false, code: "SITE_CLIPBOARD_REFUSED" }, "https://x.example", "en-US");
  assert.match(notice, /did not take the address/);
  assert.match(notice, /https:\/\/x\.example/);
  assert.doesNotMatch(notice, /is on the clipboard/);
  assert.match(
    siteActionNotice("copy", { ok: true, code: null }, "https://x.example", "fa-IR"),
    /کپی: نشانی وب‌گاه در حافظهٔ موقت گذاشته شد/,
  );
});

// --- the binder -----------------------------------------------------------------------------

type FakeEvent = {
  type: string;
  target: FakeNode;
  clientX?: number;
  clientY?: number;
  key?: string;
  shiftKey?: boolean;
  prevented: boolean;
  preventDefault: () => void;
};

type FakeDoc = {
  caretPositionFromPoint?: (x: number, y: number) => { offset: number } | null;
  createElement?: (tag: string) => FakeNode;
  querySelector?: (selector: string) => FakeNode | null;
};

type FakeNode = {
  dataset: Record<string, string>;
  textContent?: string;
  value?: string;
  selectionStart?: number;
  className?: string;
  hidden?: boolean;
  parentElement?: FakeNode | null;
  ownerDocument: FakeDoc;
  closest: (selector: string) => FakeNode | null;
  matches: (selector: string) => boolean;
  querySelector?: (selector: string) => FakeNode | null;
  append?: (node: FakeNode) => void;
  setAttribute?: (name: string, value: string) => void;
};

/** The binder only ever needs the members above; the cast keeps the fake honest at the call sites. */
function dom(node: FakeNode): FakeNode & HTMLElement {
  return node as unknown as FakeNode & HTMLElement;
}

function shownNode(text: string, caretOffset: number | null): FakeNode & HTMLElement {
  const node: FakeNode = {
    dataset: { websiteText: "" },
    textContent: text,
    ownerDocument: {
      caretPositionFromPoint: caretOffset === null
        ? undefined
        : () => ({ offset: caretOffset }),
    },
    closest: (selector) => (selector.includes("data-website-text") ? node : null),
    matches: () => false,
  };
  return dom(node);
}

function fieldNode(value: string, caret: number): FakeNode & HTMLElement {
  const node: FakeNode = {
    dataset: { websiteField: "" },
    value,
    selectionStart: caret,
    ownerDocument: {},
    closest: (selector) => (selector.includes("data-website-field") ? node : null),
    matches: (selector) => selector.includes("data-website-field"),
  };
  return dom(node);
}

type Harness = {
  bound: string[];
  dispatch: (type: string, event: Partial<FakeEvent> & { target: FakeNode }) => FakeEvent;
  menus: ContextMenuRequest[];
  notices: Array<{ message: string; tone: string }>;
  opened: string[];
  copied: string[];
  calls: Call[];
};

function bindHarness(options: {
  result: ApiResult<unknown>;
  context?: ProjectContext | null;
  locale?: string;
}): Harness {
  const handlers = new Map<string, (event: FakeEvent) => void>();
  const harness: Harness = {
    bound: [],
    dispatch: (type, event) => {
      const full = { type, prevented: false, clientX: 12, clientY: 20, ...event } as FakeEvent;
      full.preventDefault = () => {
        (full as { prevented: boolean }).prevented = true;
      };
      handlers.get(type)?.(full);
      return full;
    },
    menus: [],
    notices: [],
    opened: [],
    copied: [],
    calls: [],
  };
  const host = {
    dataset: {} as Record<string, string>,
    addEventListener: (type: string, fn: (event: FakeEvent) => void) => {
      harness.bound.push(type);
      handlers.set(type, fn);
    },
  } as unknown as HTMLElement;
  bindWebsiteGestures(host, {
    transport: verdictTransport(options.result, harness.calls),
    context: () => (options.context === undefined ? CONTEXT : options.context),
    locale: () => options.locale ?? "en-US",
    notify: (message, tone) => harness.notices.push({ message, tone }),
    showMenu: (request) => {
      harness.menus.push(request);
      return null;
    },
    open: (url) => {
      harness.opened.push(url);
      return {};
    },
    writeClipboard: (value) => {
      harness.copied.push(value);
    },
  });
  return harness;
}

function settled(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

async function flush(): Promise<void> {
  for (let round = 0; round < 4; round += 1) await settled();
}

test("the host is bound once, for the two printed gestures and the keyboard invocation", () => {
  const harness = bindHarness({ result: { ok: true, data: verdictOf("https://x.example", true) } });
  assert.deepEqual(harness.bound, ["dblclick", "contextmenu", "keydown"]);
  // A second bind over the same host must not stack listeners on it.
  assert.doesNotThrow(() => bindWebsiteGestures({
    dataset: { websiteGestures: "bound" },
    addEventListener: () => {
      throw new Error("rebound");
    },
  } as unknown as HTMLElement, {
    transport: verdictTransport(failure("UNUSED")),
    context: () => CONTEXT,
    locale: () => "en",
    notify: () => undefined,
  }));
});

test("a double-click over a shown website asks the server, then opens the menu with the answer", async () => {
  const url = "https://www.magnacorp.com/document";
  const harness = bindHarness({ result: { ok: true, data: verdictOf(url, true, url) } });
  harness.dispatch("dblclick", { target: shownNode(`notes say ${url} today`, 11) });
  await flush();
  assert.deepEqual(harness.calls, [{ path: LAUNCHABLE_PATH, body: { urls: [url] } }]);
  assert.equal(harness.menus.length, 1);
  const menu = harness.menus[0] as ContextMenuRequest;
  assert.equal(menu.kind, "website");
  assert.deepEqual(menu.items.map((item) => [item.command, item.disabled]), [["site-launch", false]]);
  menu.onCommand("site-launch");
  assert.deepEqual(harness.opened, [url]);
  assert.deepEqual(harness.notices, [{
    message: `Launch: the address was handed to the browser as a new tab — ${url}`,
    tone: "ok",
  }]);
});

test("an unmarked row keeps Launch disabled and never opens a tab", async () => {
  const url = "https://apps.magnacorp.com";
  const harness = bindHarness({ result: { ok: true, data: verdictOf(url, false, url) } });
  harness.dispatch("dblclick", { target: shownNode(url, 0) });
  await flush();
  const menu = harness.menus[0] as ContextMenuRequest;
  assert.equal(menu.items[0]?.disabled, true);
  menu.onCommand("site-launch");
  assert.deepEqual(harness.opened, []);
  assert.match(harness.notices[0]?.message ?? "", /SITE_NOT_LAUNCHABLE/);
});

test("a right-click inside a field in edit mode answers with both printed commands", async () => {
  const url = "https://server.magnacorp.com/user/942374/my-drive";
  const harness = bindHarness({ result: { ok: true, data: verdictOf(url, true, "https://*.magnacorp.com") } });
  const field = fieldNode(`open ${url} for the drive`, 6);
  harness.dispatch("contextmenu", { target: field });
  await flush();
  assert.deepEqual(harness.calls, [{ path: LAUNCHABLE_PATH, body: { urls: [url] } }]);
  const menu = harness.menus[0] as ContextMenuRequest;
  assert.deepEqual(menu.items.map((item) => item.command), ["site-launch", "site-copy"]);
  menu.onCommand("site-copy");
  await flush();
  assert.deepEqual(harness.copied, [url]);
  assert.match((harness.notices[0]?.message ?? ""), /is on the clipboard/);
});

test("the double-click stays out of a field in edit mode, where the page puts right-click", async () => {
  const harness = bindHarness({ result: { ok: true, data: verdictOf("https://x.example", true) } });
  harness.dispatch("dblclick", { target: fieldNode("https://x.example", 4) });
  await flush();
  assert.deepEqual(harness.calls, []);
  assert.deepEqual(harness.menus, []);
});

test("text that is not a website address reaches the server not at all", async () => {
  const harness = bindHarness({ result: { ok: true, data: verdictOf("https://x.example", true) } });
  const plain = shownNode("no address here", 3);
  const event = harness.dispatch("contextmenu", { target: plain });
  await flush();
  assert.deepEqual(harness.calls, []);
  assert.deepEqual(harness.menus, []);
  // The browser keeps its own menu when there is nothing of ours to show.
  assert.equal(event.prevented, false);
});

test("the keyboard invocation opens the same menu over the focused field", async () => {
  const url = "https://www.magnacorp.com/document";
  const harness = bindHarness({ result: { ok: true, data: verdictOf(url, true, url) } });
  harness.dispatch("keydown", { target: fieldNode(url, 0), key: "ContextMenu", clientX: 0, clientY: 0 });
  await flush();
  assert.equal(harness.menus.length, 1);
  assert.equal(harness.menus[0]?.focusFirst, true);
});

test("with no project open the gesture says so instead of inventing a verdict", async () => {
  const harness = bindHarness({
    result: { ok: true, data: verdictOf("https://x.example", true) },
    context: null,
  });
  harness.dispatch("dblclick", { target: shownNode("https://x.example", 0) });
  await flush();
  assert.deepEqual(harness.calls, []);
  assert.deepEqual(harness.menus, []);
  assert.equal(harness.notices[0]?.tone, "warn");
  assert.match(harness.notices[0]?.message ?? "", /No project is open/);
});

test("a refusal to answer is shown as a refusal, and Copy is still reachable", async () => {
  const harness = bindHarness({ result: failure("ADMIN_PERMISSION_DENIED") });
  harness.dispatch("contextmenu", { target: fieldNode("https://x.example", 4) });
  await flush();
  const menu = harness.menus[0] as ContextMenuRequest;
  assert.equal(menu.items[0]?.disabled, true);
  assert.match(menu.items[0]?.reason ?? "", /ADMIN_PERMISSION_DENIED/);
  menu.onCommand("site-launch");
  assert.deepEqual(harness.opened, []);
});

test("the website a gesture resolves is the string the record holds, marker by marker", () => {
  assert.deepEqual(
    websiteTargetAt(shownNode("see https://x.example/a%20b here", 12), { x: 0, y: 0 }, "double-click")?.token,
    "https://x.example/a%20b",
  );
  // Without a caret report, the first shaped run stands.
  assert.deepEqual(
    websiteTargetAt(shownNode("see https://x.example/a here", null), { x: 0, y: 0 }, "double-click")?.token,
    "https://x.example/a",
  );
  assert.equal(websiteTargetAt(shownNode("https://x.example", 5), { x: 0, y: 0 }, "double-click") && true, true);
  // An element carrying neither marker is not a website surface at all.
  const unrelated: FakeNode = {
    dataset: {},
    ownerDocument: {},
    textContent: "https://x.example",
    closest: () => null,
    matches: () => false,
  };
  assert.equal(websiteTargetAt(dom(unrelated), { x: 0, y: 0 }, "right-click"), null);
});

test("the result sentence goes on the status line the panel already owns", () => {
  const line: FakeNode = {
    dataset: {},
    ownerDocument: {},
    textContent: "",
    closest: () => null,
    matches: (selector) => selector.includes("data-details-form-message"),
  };
  const cell: FakeNode = {
    dataset: {},
    ownerDocument: {},
    parentElement: null,
    closest: () => null,
    matches: () => false,
    querySelector: (selector) => (selector.includes("data-details-form-message") ? line : null),
  };
  reportWebsiteNotice(dom(cell), "Launch: the address was handed to the browser as a new tab", "ok");
  assert.equal(line.textContent, "Launch: the address was handed to the browser as a new tab");
  assert.deepEqual(line.dataset, { state: "ok" });
  reportWebsiteNotice(dom(cell), "The website was not opened (SITE_NOT_LAUNCHABLE).", "warn");
  assert.equal(line.dataset.state, "error");
});

test("with no status line in scope, a live one is written beside the record", () => {  const appended: FakeNode[] = [];
  const panel: FakeNode = {
    dataset: {},
    ownerDocument: {},
    parentElement: null,
    closest: () => null,
    matches: () => false,
    querySelector: () => null,
    append: (node) => appended.push(node),
  };
  const made: FakeNode = {
    dataset: {},
    ownerDocument: {},
    textContent: "",
    closest: () => null,
    matches: () => false,
    setAttribute: () => undefined,
  };
  const node: FakeNode = {
    dataset: {},
    ownerDocument: { createElement: () => made },
    parentElement: panel,
    closest: () => null,
    matches: () => false,
  };
  reportWebsiteNotice(dom(node), "Copy: the website address is on the clipboard", "ok");
  assert.deepEqual(appended, [made]);
  assert.equal(made.className, "cp-detail-form-message");
  assert.equal(made.textContent, "Copy: the website address is on the clipboard");
  assert.deepEqual(made.dataset, { websiteNotice: "", state: "ok" });
});

// The three record surfaces ch. 12 printed p. 4 names (UDFs, project websites, Notebook topics) live
// in files that render outside this module. These assertions are static: they prove the markers and
// the single app-root bind are present in the shipped source, which is what the gesture binder reads
// at run time. The behaviour they switch on is proved by the tests above.
test("every record surface Help names carries a marker, and the shell binds the gestures once", () => {
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  const details = readFileSync(new URL("./workspace-activity-details.ts", import.meta.url), "utf8");
  const comments = readFileSync(new URL("./workspace-comments.ts", import.meta.url), "utf8");

  // The project website field, marked in edit mode for the right-click pair (24738-24739).
  assert.match(main, /websiteInput\.dataset\.websiteField = "true";/);
  assert.equal(main.split("bindWebsiteGestures(").length - 1, 1, "the shell binds the gestures once");
  assert.match(main, /bindWebsiteGestures\(container, \{[\s\S]{0,200}transport: getDetailsTransport\(\)/);
  assert.match(main, /context: \(\) => currentWorkspaceState\?\.context \?\? null/);

  // A text UDF in edit mode, and the same value read-only, both reach the binder (24735-24737).
  assert.match(details, /const website = type === "text" \? " data-website-field" : "";/);
  assert.match(details, /<span data-website-text>\$\{esc\(udfDisplayValue\(valueOf\(udf\)\)\)/);
  // Notebook entries: ADM-005b stores them, so the read-only row carries the marker, and the
  // browser-local rail notes listed underneath it keep theirs.
  assert.match(details, /<span data-website-text>\$\{esc\(note\.body\)\}<\/span>/);
  // ADM-005c: the same notebook row while it is edited. The binder's edit half (websiteTargetAt
  // :387-395) reads only this attribute, so a marker-free input is a dead gesture no matter what the
  // saved record carries.
  assert.match(
    details,
    /<input name="\$\{esc\(`body:\$\{note\.noteId\}`\)\}"[^>]*data-website-field/,
  );
  assert.match(details, /<p data-website-text>\$\{esc\(entry\.body\)\}<\/p>/);
  assert.match(comments, /<p data-website-text>\$\{esc\(entry\.body\)\}<\/p>/);
  assert.match(comments, /<textarea name="body"[^>]*data-website-field/);
});
