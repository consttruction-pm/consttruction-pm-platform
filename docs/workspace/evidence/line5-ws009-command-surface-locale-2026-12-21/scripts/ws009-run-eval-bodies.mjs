// WS-009 instrument: execute every `page.evaluate` body of a harness against a fake DOM, locally.
//
//   node ws009-run-eval-bodies.mjs apps/web/e2e/<harness>.mjs [...]
//
// Why this exists next to ws009-check-eval-bodies.mjs: compiling a body catches a string that cannot parse, and the
// first WS-009 witness (run 50712871813) died on exactly that. The third one (run 50721724531) died on a body that
// parsed perfectly — `({...})()`, parentheses around an object literal, which is a TypeError and not a syntax error —
// so a parse gate is not enough for a harness whose only real execution environment is a CI runner.
//
// What the fake DOM is for, and what it is not: the check asks one question, "does this body throw the moment the
// browser runs it". Unknown element properties resolve to a permissive callable so that un-modelled DOM APIs are not
// reported as defects, which means a body can pass this gate and still assert the wrong thing. It is a crash gate,
// not a behaviour gate: the behaviour is what the CI witness is for. Non-vacuity is measured the same way as the
// compile gate — harnesses already witnessed green in CI are the controls, and a red line on one of those is this
// instrument's gap. The planted mutants below prove the gate fires on the class it was written for.
import { readFileSync } from "node:fs";
import vm from "node:vm";
import path from "node:path";

const { evalBodies, compileBody, compileEntry } = await import(new URL("./ws009-check-eval-bodies.mjs", import.meta.url).href);

const files = process.argv.slice(2);
if (!files.length) {
  console.log("usage: node ws009-run-eval-bodies.mjs <harness.mjs> [...]");
  process.exit(2);
}

/** A value that can be called, indexed, iterated, read from and coerced, so an un-modelled DOM API is not a defect. */
function permissive() {
  const self = new Proxy(function permissiveTarget() {}, {
    get(target, prop) {
      if (prop === "then") return undefined; // never mistaken for a thenable
      if (prop === Symbol.iterator) return () => [][Symbol.iterator]();
      if (prop === Symbol.toPrimitive) return () => "";
      if (prop === "length") return 0;
      if (prop === "name") return "permissive";
      return self;
    },
    apply: () => self,
    construct: () => self,
    set: () => true,
    has: () => true,
  });
  return self;
}

function fakeDocument() {
  const permissiveValue = permissive();
  const node = {
    get dataset() { return new Proxy({}, { get: () => "", has: () => true }); },
    get style() { return new Proxy({}, { get: () => "", has: () => true, set: () => true }); },
    classList: { contains: () => false, add: () => {}, remove: () => {}, toggle: () => false, length: 0 },
    get children() { return []; },
    get childNodes() { return []; },
    get firstChild() { return node; },
    get lastChild() { return node; },
    get parentNode() { return node; },
    get parentElement() { return node; },
    get nextElementSibling() { return node; },
    get options() { return []; },
    get textContent() { return "label"; },
    get innerText() { return "label"; },
    get innerHTML() { return ""; },
    get value() { return "value"; },
    get checked() { return false; },
    get disabled() { return false; },
    get hidden() { return false; },
    get id() { return "id"; },
    get title() { return "title"; },
    get className() { return "class"; },
    get tagName() { return "DIV"; },
    get role() { return null; },
    get offsetWidth() { return 120; },
    get offsetHeight() { return 24; },
    get offsetTop() { return 40; },
    get offsetLeft() { return 20; },
    get scrollWidth() { return 400; },
    get scrollHeight() { return 900; },
    get scrollLeft() { return 0; },
    get scrollTop() { return 0; },
    get clientWidth() { return 380; },
    get clientHeight() { return 860; },
    getAttribute: (name) => (name === "aria-expanded" ? "false" : null),
    setAttribute: () => {},
    removeAttribute: () => {},
    hasAttribute: () => false,
    click: () => {},
    focus: () => {},
    blur: () => {},
    select: () => {},
    submit: () => {},
    remove: () => {},
    appendChild: (child) => child,
    insertBefore: (child) => child,
    scrollIntoView: () => {},
    dispatchEvent: () => true,
    addEventListener: () => {},
    removeEventListener: () => {},
    closest: () => node,
    matches: () => false,
    contains: () => false,
    querySelector: () => node,
    querySelectorAll: () => [node, node],
    getClientRects: () => [],
    cloneNode: () => node,
    get form() { return node; },
    requestSubmit: () => {},
    setSelectionRange: () => {},
    scroll: () => {},
    setCustomValidity: () => {},
  };
  const rect = { top: 40, left: 20, bottom: 64, right: 140, width: 120, height: 24, x: 20, y: 40 };
  node.rect = rect;
  node.getBoundingClientRect = () => rect;
  const document = {
    documentElement: node,
    body: node,
    head: node,
    activeElement: node,
    defaultView: null,
    visibilityState: "visible",
    readyState: "complete",
    title: "CUBI",
    querySelector: () => node,
    querySelectorAll: () => [node, node],
    elementFromPoint: () => node,
    elementsFromPoint: () => [node, node],
    getElementById: () => node,
    getElementsByClassName: () => [node],
    createElement: () => node,
    createTextNode: () => node,
    createEvent: () => permissiveValue,
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => true,
    getRootNode: () => node,
  };
  document.defaultView = {
    document,
    getComputedStyle: () => ({ direction: "ltr", textAlign: "left", color: "rgb(0, 0, 0)", display: "flex", position: "relative" }),
    localStorage: storage(),
    sessionStorage: storage(),
    setTimeout: (fn) => setTimeout(fn, 0),
    setInterval: () => 0,
    clearTimeout: () => {},
    requestAnimationFrame: (fn) => setTimeout(() => fn(1), 0),
    innerWidth: 1440,
    innerHeight: 900,
    devicePixelRatio: 1,
    matchMedia: () => ({ matches: false, addEventListener: () => {}, addListener: () => {} }),
  };
  return document;
}

function storage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    clear: () => map.clear(),
    key: () => null,
    length: 0,
  };
}

function buildContext() {
  const document = fakeDocument();
  const permissiveValue = permissive();
  const win = {
    ...document.defaultView,
    document,
    history: { pushState: () => {}, replaceState: () => {}, back: () => {}, length: 1 },
    location: { href: "http://preview/", pathname: "/", search: "", hash: "" },
    navigator: { userAgent: "node-fake-dom", clipboard: { writeText: async () => {}, readText: async () => "" } },
    scrollTo: () => {},
    scrollBy: () => {},
    getSelection: () => permissiveValue,
    alert: () => {},
    confirm: () => true,
    fetch: async () => ({ ok: true, status: 200, json: async () => ({}), text: async () => "" }),
    CubiWorkspace: permissiveValue,
    __cubi: permissiveValue,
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
    cancelAnimationFrame: () => {},
    setTimeout: (fn) => setTimeout(fn, 0),
    clearTimeout: () => {},
    setInterval: () => 0,
    clearInterval: () => {},
    performance: { now: () => Date.now() },
    // A browser exposes these as globals as well as window properties, and a body that calls bare `fetch(…)` is
    // correct. Aliasing them is what keeps the gate's failures honest instead of listing the fake DOM's gaps.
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
    // Not a browser global: the extraction in the compile gate stands an interpolation in for a value, and one of its
    // stub shapes is this identifier. Binding it keeps a structural interpolation from reading as a missing global.
    _ws009stub: permissiveValue,
    Event: function Event() { return permissiveValue; },
    CustomEvent: function CustomEvent() { return permissiveValue; },
    MouseEvent: function MouseEvent() { return permissiveValue; },
    KeyboardEvent: function KeyboardEvent() { return permissiveValue; },
    PointerEvent: function PointerEvent() { return permissiveValue; },
    DataTransfer: function DataTransfer() { return permissiveValue; },
    DragEvent: function DragEvent() { return permissiveValue; },
    InputEvent: function InputEvent() { return permissiveValue; },
  };
  ctx.window.top = ctx.window;
  ctx.window.self = ctx.window;
  ctx.globalThis = ctx.window;
  return ctx;
}

/** Run one stubbed body as an expression, or as a statement list when it is not one. Returns null or the thrown message. */
async function runBody(body) {
  const context = buildContext();
  const script = vm.createContext(context);
  let source;
  try {
    new Function(`return (${body});`);
    source = `(async () => { return (${body}); })()`;
  } catch {
    source = `(async () => { ${body} })()`;
  }
  try {
    // Awaited on purpose: the wrapper is an async function, so a body that throws rejects a promise rather than
    // throwing back through runInContext. Not awaiting it makes the gate blind, which the first version of this
    // file was - every planted mutant read "caught=false" until the control said so.
    await vm.runInContext(source, script, { timeout: 4000 });
    return null;
  } catch (error) {
    return `${error.name}: ${error.message}`.slice(0, 160);
  }
}

/** Run the stub shape the compile gate accepted, so both gates ask about the same text. */
async function runEntry(entry) {
  const variants = entry.variants ?? [entry.body];
  const compileError = compileEntry(entry);
  if (compileError) return `SYNTAX ${compileError}`;
  const chosen = variants.find((body) => !compileBody(body));
  return runBody(chosen);
}

const PLANTED = [
  ["object literal called", "({ lang: document.documentElement.getAttribute('lang') })()"],
  ["missing global", "cubiNotDefinedAnywhere.read()"],
  ["undefined property call", "document.querySelector('.nope').notAThing.oops()"],
];

let ran = 0;
let executed = 0;
let failed = 0;
for (const file of files) {
  const entries = evalBodies(file);
  let fileFailed = 0;
  let fileRan = 0;
  ran += entries.length;
  for (const entry of entries) {
    if (entry.skipped !== undefined) continue;
    fileRan += 1;
    const error = await runEntry(entry);
    if (!error) continue;
    failed += 1;
    fileFailed += 1;
    console.log(`${file} line ${entry.line}: ${error.startsWith("SYNTAX") ? "SYNTAX" : "RUNTIME"} ${error.replace(/^SYNTAX /, "")}`);
    console.log("   " + entry.body.split("\n").map((l) => l.trim()).filter(Boolean)[0]?.slice(0, 140));
  }
  executed += fileRan;
  console.log(`${file}: evaluate bodies=${fileRan} nonLiteralArgs=${entries.length - fileRan} runtimeErrors=${fileFailed}`);
}

if (files.length === 1 && !process.env.SKIP_PLANTED) {
  console.log("-- planted mutants (the gate must fire on all three) --");
  let caught = 0;
  for (const [tag, body] of PLANTED) {
    const error = await runBody(body);
    if (error) caught += 1;
    console.log(`CONTROL ${tag} caught=${Boolean(error)} first=${error || "none"}`);
  }
  console.log(`CONTROL PASS: ${caught}/${PLANTED.length} planted runtime defects were caught`);
  if (caught !== PLANTED.length) process.exit(1);
}

console.log(`TOTAL evaluate bodies=${executed} nonLiteralArgs=${ran - executed} runtimeErrors=${failed}`);
process.exit(failed ? 1 : 0);
