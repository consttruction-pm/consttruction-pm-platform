/**
 * WS-010 local gate: execute every `page.evaluate` body of a harness against a fake DOM that carries the
 * computed-style surface this particular harness reads, before any CI dispatch spends a serialised witness slot.
 *
 *   node ws010-run-eval-bodies.mjs apps/web/e2e/workspace-theme-contrast-v26.mjs
 *
 * This is a deliberate extension of WS-009's runner rather than an edit to it. The delivered WS-009 bundle is
 * hash-pinned in its own digests.txt, so changing that file would invalidate a settled evidence pack; and the
 * generic host there answers getComputedStyle with five properties, which is right for a locale walk and wrong for a
 * colour walk. Two things had to change for the theme harness to be measurable locally:
 *
 *  1. the style object has to expose backgroundColor, backgroundImage, outlineColor, fontSize, fontWeight, opacity,
 *     visibility and getPropertyValue(), because those are the calls the sweep and the token read make; and the
 *     element's *own* style has to be a declaration that stores, not a bag of empty strings, because scenario 06
 *     writes the Table Style variables off the root and puts them back; and
 *  2. the harness composes its ancestor walker out of a shared string (BACKDROP_CHAIN) that the extraction can only
 *     see as an interpolation. Stubbed, the body legitimately throws "chain is not defined" - the same class the
 *     compile gate documents for structural interpolations. So the prelude is read back out of the harness source and
 *     prepended, which makes the executed text the text the browser would really run; and
 *  3. scenario 07 pushes each signal token through a probe it appends to the shell, so the host needs element
 *     insertion (createElement/appendChild/remove) and a declaration that stores a dotted assignment
 *     (`probe.style.color = "var(--x)"`) and hands the same text back off getComputedStyle. What it deliberately does
 *     NOT model is substitution: this host has no cascade, so it cannot answer what a var() *becomes*. That is the
 *     exact thing the served browser answers, and the reason the read exists in the harness rather than here;
 *     locally the gate proves the body runs against a DOM that supports the insertion, nothing more.
 *
 * The negative control below proves the prelude is doing that work and is not a global that hides a missing helper.
 */
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { evalBodies, compileBody, compileEntry } from "../../line5-ws009-command-surface-locale-2026-12-21/scripts/ws009-check-eval-bodies.mjs";

const files = process.argv.slice(2);
if (!files.length) {
  console.log("USAGE node ws010-run-eval-bodies.mjs <harness.mjs>");
  process.exit(2);
}

/** The evaluated value of the harness's own BACKDROP_CHAIN template literal, or "" when the file has none. */
function preludeFor(file) {
  const text = readFileSync(file, "utf8");
  const match = /const BACKDROP_CHAIN = `([\s\S]*?)\n`;/.exec(text);
  if (!match) return "";
  return Function(`return \`${match[1]}\``)();
}

/** A CSSStyleDeclaration that actually stores what it is told, so a body that plants a token and puts it
 *  back is exercised rather than merely parsed: scenario 06 strips --cp-p6-bg-color/--cp-p6-text-color off
 *  the root to measure the branch an operator who never opened the Table Style dialog sees. Both call forms
 *  are stored - setProperty() for the token write above and the dotted form scenario 07 uses for its probe -
 *  because a real declaration keeps one cascade regardless of which door the value came in by. */
function declaration() {
  const store = new Map();
  const api = {
    getPropertyValue: (name) => store.get(String(name)) ?? "",
    setProperty: (name, value) => { store.set(String(name), String(value)); },
    removeProperty: (name) => { const had = store.get(String(name)) ?? ""; store.delete(String(name)); return had; },
    /** Read back by getComputedStyle below, so a body that writes a declaration on an element and reads the
     *  computed style of that same element sees what it wrote. No harness body calls it - a real declaration has
     *  no such method - and the value stays the authored text, because this host substitutes nothing. */
    _stored: (name) => store.get(String(name)) ?? "",
  };
  return new Proxy(api, {
    get: (target, key) => (key in target ? target[key] : store.get(String(key)) ?? ""),
    set: (target, key, value) => { store.set(String(key), String(value)); return true; },
    has: () => true,
  });
}

function permissive() {
  const self = new Proxy(function () {}, {
    get: (_t, prop) => {
      if (prop === "then") return undefined;
      return permissive();
    },
    apply: () => self,
    construct: () => self,
    set: () => true,
    has: () => true,
  });
  return self;
}

function storage() {
  const map = new Map();
  return {
    getItem: (key) => (map.has(key) ? map.get(key) : null),
    setItem: (key, value) => map.set(key, String(value)),
    removeItem: (key) => map.delete(key),
    clear: () => map.clear(),
    key: () => null,
    length: 0,
  };
}

/** A node that behaves like one element in a chain of elements, not like a self-parenting cycle. */
function fakeDocument() {
  const permissiveValue = permissive();
  // A factory, because scenario 07 builds a node and appends it: createElement has to hand back something with its
  // own declaration, not the shell it is being inserted into, or the write and the read cannot be told apart.
  let root;
  const makeNode = () => ({
    nodeType: 1,
    // The sweep names the element it graded, so the host has to be an element with a name to give: every real
    // element carries a tagName and an (empty unless set) id, and a node that cannot answer is a host gap, not
    // the harness's defect.
    tagName: "span",
    id: "",
    dataset: new Proxy({}, { get: () => "", has: () => true, set: () => true }),
    style: declaration(),
    classList: { contains: () => false, add: () => {}, remove: () => {}, toggle: () => false, length: 0 },
    childNodes: [{ nodeType: 3, textContent: "label text" }],
    children: [],
    options: [{ value: "classic", textContent: "CUBI Classic — Version 26 Reference", selected: true }],
    textContent: "label text",
    className: "cp-activity-grid tbody-row is-selected is-critical is-body-round is-pattern-stripe",
    value: "classic",
    selected: true,
    disabled: false,
    hidden: false,
    title: "A-100 · Task · 40% · Critical",
    getAttribute: (name) => {
      if (name === "aria-expanded") return "false";
      if (name === "data-cubi-theme") return "classic";
      if (name === "aria-checked") return "true";
      if (name === "title") return "A-100 · Task · 40% · Critical";
      return null;
    },
    setAttribute: () => {},
    removeAttribute: () => {},
    hasAttribute: () => false,
    click: () => {},
    focus: () => {},
    scrollIntoView: () => {},
    dispatchEvent: () => true,
    addEventListener: () => {},
    querySelector: () => root,
    querySelectorAll: () => [root, root],
    closest: () => root,
    matches: () => false,
    appendChild: (node) => node,
    append: () => {},
    prepend: () => {},
    insertBefore: (node) => node,
    removeChild: (node) => node,
    remove: () => {},
    getBoundingClientRect: () => ({ top: 40, left: 20, bottom: 64, right: 140, width: 120, height: 24 }),
    // An element that occupies space answers one client rect. openMenu() in the calendar-usage harness keeps the
    // buttons whose getClientRects() is non-empty, so a node that cannot answer it would look invisible here.
    getClientRects: () => [{ top: 40, left: 20, bottom: 64, right: 140, width: 120, height: 24 }],
  });
  root = makeNode();
  // parentElement terminates at documentElement instead of pointing at itself, so the ancestor walker runs a chain.
  const body = Object.assign({}, root, { parentElement: root, nodeType: 1 });
  const documentElement = Object.assign({}, root, { parentElement: null });
  body.parentElement = documentElement;
  const document = {
    documentElement,
    body,
    head: body,
    activeElement: body,
    querySelector: () => body,
    querySelectorAll: () => [body, body],
    getElementById: () => body,
    createElement: () => makeNode(),
    createTextNode: () => body,
    dispatchEvent: () => true,
    addEventListener: () => {},
  };
  const styles = (element) => ({
    direction: "ltr",
    // An element that was handed a declaration keeps it: the probe read in scenario 07 is a write followed by a
    // computed read, and answering the inherited colour every time would hide both the write and the removal.
    color: element?.style?._stored?.("color") || "rgb(23, 32, 45)",
    backgroundColor: "rgba(255, 255, 255, 0)",
    backgroundImage: "linear-gradient(180deg, rgb(53, 75, 96), rgb(23, 35, 49))",
    outlineColor: "rgb(76, 200, 216)",
    outlineWidth: "2px",
    borderColor: "rgb(226, 201, 138)",
    opacity: "1",
    display: "block",
    visibility: "visible",
    position: "relative",
    fontSize: "13px",
    fontWeight: "400",
    colorScheme: "light",
    getPropertyValue: (name) => (name.startsWith("--") ? "#1B6E45" : ""),
  });
  document.defaultView = {
    document,
    getComputedStyle: styles,
    localStorage: storage(),
    sessionStorage: storage(),
    setTimeout: (fn) => setTimeout(fn, 0),
    requestAnimationFrame: (fn) => setTimeout(() => fn(1), 0),
    matchMedia: () => ({ matches: false, addEventListener: () => {}, addListener: () => {} }),
    innerWidth: 1440,
    innerHeight: 900,
    devicePixelRatio: 1,
  };
  return document;
}

function buildContext() {
  const document = fakeDocument();
  const permissiveValue = permissive();
  const win = {
    ...document.defaultView,
    document,
    history: { pushState: () => {}, replaceState: () => {}, back: () => {}, length: 1 },
    location: { href: "http://preview/", pathname: "/", search: "", hash: "" },
    navigator: { userAgent: "node-fake-dom" },
    scrollTo: () => {},
    scrollBy: () => {},
    getSelection: () => permissiveValue,
    fetch: async () => ({ ok: true, status: 200, json: async () => ({}), text: async () => "html[data-cubi-theme=\"graphite\"] x" }),
    alert: () => {},
    confirm: () => true,
  };
  win.top = win;
  win.self = win;
  const ctx = {
    document,
    window: win,
    getComputedStyle: document.defaultView.getComputedStyle,
    localStorage: document.defaultView.localStorage,
    sessionStorage: document.defaultView.sessionStorage,
    requestAnimationFrame: document.defaultView.requestAnimationFrame,
    setTimeout: (fn) => setTimeout(fn, 0),
    clearTimeout: () => {},
    performance: { now: () => Date.now() },
    history: win.history,
    location: win.location,
    navigator: win.navigator,
    fetch: win.fetch,
    alert: win.alert,
    confirm: win.confirm,
    scrollTo: win.scrollTo,
    scrollBy: win.scrollBy,
    getSelection: win.getSelection,
    matchMedia: win.matchMedia,
    innerWidth: 1440,
    innerHeight: 900,
    devicePixelRatio: 1,
    console: { log: () => {}, warn: () => {}, error: () => {} },
    _ws009stub: permissiveValue,
    Event: function Event() { return permissiveValue; },
    CustomEvent: function CustomEvent() { return permissiveValue; },
    MouseEvent: function MouseEvent() { return permissiveValue; },
    KeyboardEvent: function KeyboardEvent() { return permissiveValue; },
  };
  ctx.window.top = ctx.window;
  ctx.window.self = ctx.window;
  ctx.globalThis = ctx.window;
  return ctx;
}

async function runBody(body, prelude) {
  const context = buildContext();
  const script = vm.createContext(context);
  const code = prelude && /\bchain\(/.test(body) ? `${prelude}\n${body}` : body;
  let source;
  try {
    new Function(`return (${code});`);
    source = `(async () => { return (${code}); })()`;
  } catch {
    source = `(async () => { ${code} })()`;
  }
  try {
    await vm.runInContext(source, script, { timeout: 4000 });
    return null;
  } catch (error) {
    return `${error.name}: ${error.message}`.slice(0, 160);
  }
}

async function runEntry(entry, prelude) {
  const variants = entry.variants ?? [entry.body];
  const compileError = compileEntry(entry);
  if (compileError) return `SYNTAX ${compileError}`;
  const chosen = variants.find((body) => !compileBody(body));
  return runBody(chosen, prelude);
}

let ran = 0;
let failed = 0;
for (const file of files) {
  const prelude = preludeFor(file);
  const entries = evalBodies(file);
  let fileFailed = 0;
  let fileRan = 0;
  ran += entries.length;
  for (const entry of entries) {
    if (entry.skipped !== undefined) continue;
    fileRan += 1;
    const error = await runEntry(entry, prelude);
    if (!error) continue;
    failed += 1;
    fileFailed += 1;
    console.log(`${file} line ${entry.line}: ${error.startsWith("SYNTAX") ? "SYNTAX" : "RUNTIME"} ${error.replace(/^SYNTAX /, "")}`);
    console.log("   " + (entry.body.split("\n").map((line) => line.trim()).filter(Boolean)[0] ?? "").slice(0, 140));
  }
  console.log(`${file}: evaluate bodies=${fileRan} preludeLines=${prelude.split("\n").length} runtimeErrors=${fileFailed}`);
}

console.log("-- planted mutants (the gate must fire on every one) --");
const PLANTED = [
  ["object literal called", "({ theme: document.documentElement.getAttribute('data-cubi-theme') })()", true],
  ["missing global", "cubiNotDefinedAnywhere.read()", true],
  ["undefined property call", "document.querySelector('.nope').notAThing.oops()", true],
  ["style method missing", "getComputedStyle(document.body).notAStyleMethod('--x')", true],
  ["chain helper without its prelude", "(() => ({ back: chain(document.body) }))()", false],
  // The insertion door this host had to gain for scenario 07 is gated in both directions: an API that is not there
  // must throw, and the write-then-read the scenario depends on must actually return what it was given. A host that
  // swallowed every method would pass the first and fail the second, and a gate that only checks the first proves
  // nothing about the body it is guarding.
  ["insertion api missing", "document.body.appendChildNotReal(document.createElement('span'))", true],
];
let caught = 0;
for (const [tag, body, withPrelude] of PLANTED) {
  const error = await runBody(body, withPrelude ? "const chain = (el) => [];" : "");
  if (error) caught += 1;
  console.log(`CONTROL ${tag} caught=${Boolean(error)} first=${error || "none"}`);
}
console.log(`CONTROL PASS: ${caught}/${PLANTED.length} planted runtime defects were caught`);
if (caught !== PLANTED.length) process.exit(1);

const probeBody = "(() => { const shell = document.querySelector('.cp-app-shell'); const probe = document.createElement('span');"
  + " shell.appendChild(probe); probe.style.color = 'var(--cp-warning)';"
  + " const got = getComputedStyle(probe).color; const base = getComputedStyle(probe).backgroundColor;"
  + " probe.remove(); if (got !== 'var(--cp-warning)') throw new Error('the declaration was lost: ' + got);"
  + " if (!base) throw new Error('the computed read stopped answering'); return got; })()";
const probeError = await runBody(probeBody, "");
console.log(`CONTROL probe write/read caught=${Boolean(probeError)} first=${probeError || "none"} (must be none)`);
if (probeError) process.exit(1);

// The same one-sided gate for the descriptor the sweep now records: an element has to be nameable here, or the
// offender line the harness builds would read "on <undefined>" on a red run.
const nameError = await runBody("(() => { const el = document.querySelector('.cp-app-shell');"
  + " const sel = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + el.className.trim().split(' ')[0];"
  + " if (!/^span\\./.test(sel)) throw new Error('the host hands back no element identity: ' + sel); return sel; })()", "");
console.log(`CONTROL element identity caught=${Boolean(nameError)} first=${nameError || "none"} (must be none)`);
if (nameError) process.exit(1);

console.log(`TOTAL evaluate bodies=${ran} runtimeErrors=${failed}`);
process.exit(failed ? 1 : 0);
