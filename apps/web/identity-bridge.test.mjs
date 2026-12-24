/* Connection tests for the identity bridge.
 *
 * The bridge is the only code the visual-identity environments gained. These
 * tests run it against a small DOM and assert the four connections it owns:
 * the environment deep link, the exit into the live Engineering workspace, the
 * return path to the Personal Workbench, and the carried-over context — with no
 * invented capability and no silent claim that the sample rows are real data.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

class El {
  constructor(tag, attrs = {}, children = []) {
    this.tagName = String(tag).toUpperCase();
    this.tag = tag;
    this.children = children;
    this.attributes = new Map();
    this.listeners = [];
    this.parentNode = null;
    this.className = "";
    this.textContent = "";
    for (const [key, value] of Object.entries(attrs)) {
      if (key === "class") this.className = value;
      else this.attributes.set(key, value);
      if (key === "href") this.href = value;
      if (key === "id") this.id = value;
    }
    for (const child of children) child.parentNode = this;
  }
  getAttribute(name) {
    return this.attributes.has(name) ? this.attributes.get(name) : null;
  }
  setAttribute(name, value) {
    this.attributes.set(name, String(value));
    if (name === "href") this.href = String(value);
  }
  removeAttribute(name) {
    this.attributes.delete(name);
  }
  get nextSibling() {
    if (!this.parentNode) return null;
    const index = this.parentNode.children.indexOf(this);
    return this.parentNode.children[index + 1] || null;
  }
  /* The document node in these scenarios is the tree root itself, so the root
     carries the two element factories the bridge is allowed to call. */
  createElement(tag) {
    return new El(tag);
  }
  createElementNS(namespace, tag) {
    const element = new El(tag);
    element.namespaceURI = namespace;
    return element;
  }
  append(...nodes) {
    for (const node of nodes) {
      node.parentNode = this;
      this.children.push(node);
    }
  }
  insertBefore(node, reference) {
    const index = this.children.indexOf(reference);
    node.parentNode = this;
    if (index < 0) this.children.push(node);
    else this.children.splice(index, 0, node);
  }
  addEventListener(type, handler, capture) {
    this.listeners.push({ type, handler, capture: Boolean(capture) });
  }
  matches(selector) {
    const match = /^([a-z]*)((?:[#.\[][^[]*)*)$/.exec(selector);
    if (!match) return false;
    const [, tag, rest] = match;
    if (tag && this.tag !== tag) return false;
    const parts = rest.match(/[#.][^#.\[]+|\[[^\]]+\]/g) || [];
    for (const part of parts) {
      if (part.startsWith("#")) {
        if (this.getAttribute("id") !== part.slice(1)) return false;
      } else if (part.startsWith(".")) {
        if (!this.className.split(/\s+/).includes(part.slice(1))) return false;
      } else {
        const inner = part.slice(1, -1);
        const attr = /^([A-Za-z0-9_-]+)(\^=|=)?(?:"([^"]*)"|'([^']*)'|([^\s'"]+))?$/.exec(inner);
        if (!attr) return false;
        const value = this.getAttribute(attr[1]);
        if (value === null) return false;
        if (!attr[2]) continue;
        const expected = attr[3] ?? attr[4] ?? attr[5] ?? "";
        if (attr[2] === "^=") {
          if (!value.startsWith(expected)) return false;
        } else if (value !== expected) {
          return false;
        }
      }
    }
    return true;
  }
  closest(selector) {
    let node = this;
    while (node) {
      if (node.matches(selector)) return node;
      node = node.parentNode;
    }
    return null;
  }
  querySelectorAll(selector) {
    const found = [];
    for (const child of this.children) {
      if (child.matches(selector)) found.push(child);
      found.push(...child.querySelectorAll(selector));
    }
    return found;
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }
  /* Capture-phase dispatch, the order the bridge relies on. */
  dispatch(type, event) {
    const path = [];
    for (let node = this; node; node = node.parentNode) path.push(node);
    let stopped = false;
    let stopImmediate = false;
    event.preventDefault = () => {
      event.defaultPrevented = true;
    };
    event.stopPropagation = () => {
      stopped = true;
    };
    event.stopImmediatePropagation = () => {
      stopped = true;
      stopImmediate = true;
    };
    event.target = this;
    for (const node of [...path].reverse()) {
      if (stopped) break;
      for (const listener of node.listeners) {
        if (listener.type !== type || !listener.capture) continue;
        listener.handler(event);
        if (stopImmediate) return event;
        if (stopped) break;
      }
    }
    return event;
  }
}

function harness({
  pathname = "/identity/",
  search = "",
  hash = "",
  storage = {},
  sessionResponse = null,
  projectsResponse = null,
  documentNodes,
} = {}) {
  const assigned = [];
  const store = new Map(Object.entries(storage));
  const document = documentNodes;

  globalThis.document = document;
  globalThis.window = {
    location: {
      pathname,
      search,
      hash,
      assign: (target) => assigned.push(target),
    },
    localStorage: {
      getItem: (key) => (store.has(key) ? store.get(key) : null),
      setItem: (key, value) => store.set(key, value),
    },
    addEventListener: (type, handler) => document.listeners.push({ type, handler, capture: false }),
  };
  globalThis.fetch = async (url) => {
    if (String(url).endsWith("/api/session")) {
      if (sessionResponse === null) return { ok: false, status: 401 };
      return { ok: true, status: 200, json: async () => sessionResponse };
    }
    if (String(url).endsWith("/api/projects")) {
      if (projectsResponse === null) return { ok: false, status: 404 };
      return { ok: true, status: 200, json: async () => projectsResponse };
    }
    return { ok: false, status: 404 };
  };
  return { assigned, store, document };
}

function identityTree({ engineeringOption = true } = {}) {
  const engineeringLink = new El("a", {
    "data-nav": "engineering",
    href: "#/engineering/activities",
    title: "Engineering",
  });
  const spacer = new El("span", { class: "rail__spacer" });
  const systemLink = new El("a", { "data-nav": "system", href: "#/system" });
  const rail = new El("nav", { class: "rail" }, [engineeringLink, spacer, systemLink]);
  const select = new El("select", { id: "context-select" }, []);
  if (engineeringOption) select.append(new El("option", { value: "engineering" }));
  const topbar = new El("header", { class: "topbar" }, [select]);
  const statusbar = new El("footer", { class: "statusbar" }, [
    new El("span", { class: "statusbar__demo" }),
  ]);
  const screenLink = new El("a", { href: "#/engineering/gantt" });
  const view = new El("main", { id: "view" }, [screenLink]);
  const root = new El("body", {}, [topbar, rail, view, statusbar]);
  return { root, rail, select, engineeringLink, statusbar, screenLink };
}

async function loadBridge(options) {
  const context = harness(options);
  // Fresh import per scenario: the bridge installs itself at evaluation time.
  const url = new URL("./identity/bridge.js", import.meta.url);
  url.searchParams.set("t", String(Math.random()));
  await import(url.href);
  return context;
}

/* The bridge reads the session asynchronously; give the continuation its own
   task turn so a test never races the status line it asserts on. */
async function settle() {
  for (let turn = 0; turn < 5; turn += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
}

test("a path-shaped environment link becomes the document's own environment route", async () => {
  const { document } = await loadBridge({
    pathname: "/identity/enterprise",
    documentNodes: identityTree().root,
  });
  assert.equal(globalThis.window.location.hash, "#/enterprise");
  assert.equal(globalThis.window.__CUBI_IDENTITY__.environment, "enterprise");
  assert.ok(document.querySelector("[data-cubi-return]"), "return entry is present");
  // The name follows the address even when the document's own router moves the
  // route without raising a hashchange event.
  globalThis.window.location.hash = "#/reports";
  assert.equal(globalThis.window.__CUBI_IDENTITY__.environment, "reports");
});

test("an asset-shaped path leaves the document route alone", async () => {
  await loadBridge({
    pathname: "/identity/assets/css/app.css",
    hash: "#/reports",
    documentNodes: identityTree().root,
  });
  assert.equal(globalThis.window.location.hash, "#/reports");
});

test("the Engineering entry exits to the live workspace and carries the project", async () => {
  const nodes = identityTree().root;
  const { assigned, document } = await loadBridge({
    pathname: "/identity/",
    search: "?project=north-1",
    documentNodes: nodes,
  });
  const link = document.querySelector('a[data-nav="engineering"]');
  assert.equal(link.getAttribute("href"), "/app?view=live&project=north-1");
  assert.equal(link.getAttribute("data-cubi-exit"), "engineering");
  assert.match(link.getAttribute("title"), /live CUBI workspace/);

  // A deep link to the prototype Engineering screen also exits, and the
  // identity router never renders it.
  const screen = document.querySelector('a[href^="#/engineering"]');
  screen.dispatch("click", {});
  assert.deepEqual(assigned, ["/app?view=live&project=north-1"]);
});

test("choosing Engineering in the environment switcher leaves the document", async () => {
  const nodes = identityTree().root;
  const { assigned, document } = await loadBridge({
    pathname: "/identity/workbench",
    documentNodes: nodes,
  });
  const select = document.querySelector("#context-select");
  select.value = "engineering";
  const event = select.dispatch("change", {});
  assert.equal(event.defaultPrevented, true);
  assert.deepEqual(assigned, ["/app?view=live"]);
});

test("the return entry points at the Personal Workbench", async () => {
  const nodes = identityTree().root;
  const { document } = await loadBridge({ pathname: "/identity/", documentNodes: nodes });
  const entry = document.querySelector("[data-cubi-return]");
  assert.equal(entry.href, "/workbench/");
  assert.equal(entry.className, "rail__item");
});

test("appearance and language carry over without overwriting a stored choice", async () => {
  const nodes = identityTree().root;
  const { store } = await loadBridge({
    pathname: "/identity/",
    documentNodes: nodes,
    storage: {
      "cubi:workspace-theme": "graphite",
      "cubi:workspace-locale": "fa-IR",
      "cubi:workspace-project": "north-1",
    },
  });
  const prefs = JSON.parse(store.get("cubi-design-proto:v1"));
  assert.equal(prefs.theme, "dark");
  assert.equal(prefs.lang, "fa");

  const kept = await loadBridge({
    pathname: "/identity/",
    documentNodes: identityTree().root,
    storage: {
      "cubi:workspace-theme": "graphite",
      "cubi-design-proto:v1": JSON.stringify({ theme: "light", lang: "en" }),
    },
  });
  assert.deepEqual(
    JSON.parse(kept.store.get("cubi-design-proto:v1")),
    { theme: "light", lang: "en" },
    "a choice made inside the document is never overwritten",
  );
});

test("the printed context states the project and that the rows are the sample set", async () => {
  const nodes = identityTree().root;
  const { document } = await loadBridge({
    pathname: "/identity/reports",
    search: "?project=north-1",
    documentNodes: nodes,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
  });
  await settle();
  const line = document.querySelector("[data-cubi-context]");
  assert.match(line.textContent, /Tenant tenant-a/);
  assert.match(line.textContent, /Project north-1/);
  assert.match(line.textContent, /identity sample set/);
});

test("an unreadable session is reported as absent, never assumed", async () => {
  const nodes = identityTree().root;
  await loadBridge({ pathname: "/identity/", documentNodes: nodes, sessionResponse: null });
  await settle();
  assert.equal(globalThis.window.__CUBI_IDENTITY__ === undefined, false);
  assert.equal(globalThis.window.__CUBI_IDENTITY__.session, null);
  assert.equal(globalThis.window.__CUBI_IDENTITY__.dataMode, "identity-sample-set");
});

test("the carried project is read from the real register, and a missing one is stated", async () => {
  const listed = await loadBridge({
    pathname: "/identity/reports",
    search: "?project=north-1",
    documentNodes: identityTree().root,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
    projectsResponse: { projects: [{ project_id: "north-1" }, { project_id: "south-2" }] },
  });
  await settle();
  assert.equal(globalThis.window.__CUBI_IDENTITY__.projectState, "verified");
  assert.doesNotMatch(
    listed.document.querySelector("[data-cubi-context]").textContent,
    /not in your project register/,
  );

  const missing = await loadBridge({
    pathname: "/identity/reports",
    search: "?project=north-1",
    documentNodes: identityTree().root,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
    projectsResponse: { projects: [{ project_id: "south-2" }] },
  });
  await settle();
  assert.equal(globalThis.window.__CUBI_IDENTITY__.projectState, "absent");
  assert.match(
    missing.document.querySelector("[data-cubi-context]").textContent,
    /Project north-1 is not in your project register/,
  );
});

test("the context line follows the resolver's dataset statement", async () => {
  const nodes = identityTree().root;
  const { document } = await loadBridge({
    pathname: "/identity/enterprise",
    search: "?project=CUBI-REF-003",
    documentNodes: nodes,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
    projectsResponse: { projects: [{ project_id: "CUBI-REF-003" }] },
  });
  await settle();
  const ctx = globalThis.window.__CUBI_IDENTITY__;
  const line = document.querySelector("[data-cubi-context]");
  /* The publisher is the resolver's only route to the printed line, so the line can
     never lag behind what the screen started showing. */
  const publish = () => {
    for (const listener of document.listeners.filter((l) => l.type === "cubi-identity:data")) {
      listener.handler({});
    }
  };
  assert.equal(ctx.dataMode, "identity-sample-set", "published before any read");
  assert.match(line.textContent, /identity sample set/);

  ctx.dataMode = "live-cubi";
  ctx.environmentDataMode = "live-cubi";
  ctx.dataDate = "2026-11-22";
  publish();
  assert.match(line.textContent, /Environment reads live CUBI data/);
  assert.match(line.textContent, /Data date 2026-11-22/);
  assert.equal(line.getAttribute("data-cubi-data-mode"), "live-cubi");
  assert.doesNotMatch(line.textContent, /sample set/, "a live read is never labelled sample");

  ctx.dataDate = null;
  ctx.dataCode = "EVM_CURRENCY_REQUIRED";
  publish();
  assert.match(line.textContent, /Live read blocked: EVM_CURRENCY_REQUIRED/);
  assert.doesNotMatch(line.textContent, /Data date/);
});

test("the workspace exit carries a chosen register row without writing a preference", async () => {
  const harness = await loadBridge({
    pathname: "/identity/enterprise",
    search: "?project=CUBI-REF-003",
    documentNodes: identityTree().root,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
    projectsResponse: { projects: [{ project_id: "CUBI-REF-003" }] },
  });
  await settle();
  const ctx = globalThis.window.__CUBI_IDENTITY__;
  assert.equal(
    ctx.projectHref("preview-rps-01"),
    "/app?view=live&project=preview-rps-01",
    "the project travels in the address the workspace reads at bootstrap",
  );
  assert.equal(
    ctx.projectHref(""),
    "/app?view=live&project=CUBI-REF-003",
    "with no row given, the carried project is kept",
  );
  assert.equal(ctx.engineeringHref, "/app?view=live&project=CUBI-REF-003");
  assert.equal(
    harness.store.get("cubi:workspace-project"),
    undefined,
    "opening another project never writes the product's own selection",
  );
  assert.deepEqual(harness.assigned, [], "the exit is offered, not taken");
});

test("an unreadable project register is unknown, never a denial", async () => {
  const { document } = await loadBridge({
    pathname: "/identity/reports",
    search: "?project=north-1",
    documentNodes: identityTree().root,
    sessionResponse: { session_id: "s1", user_id: "u1", tenant_id: "tenant-a", roles: ["planner"] },
    projectsResponse: null,
  });
  await settle();
  assert.equal(globalThis.window.__CUBI_IDENTITY__.projectState, "unknown");
  const line = document.querySelector("[data-cubi-context]").textContent;
  assert.match(line, /Project north-1/);
  assert.doesNotMatch(line, /not in your project register/);
});
