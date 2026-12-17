#!/usr/bin/env node
/**
 * Static parity between the login harness's selectors and the ids the shipped pages define.
 *
 * `production-login-e2e.mjs` drove the sign-in field through `#cp-login-email` after
 * `d0c697c6f` (PR #2110, 2026-11-22) renamed that control to `#cp-login-username`, and the
 * harness stayed broken for weeks without a single red check, because nothing compiles or
 * runs the file: `web.yml` reaches `e2e/preview-e2e.mjs` and `e2e/form-builder-e2e.mjs`
 * through npm scripts, and this harness is named by no script at all. A `querySelector`
 * that matches nothing only shows up as a `TypeError: Cannot set properties of null` at
 * runtime, behind a live PostgreSQL plus headless Chrome, which is exactly why it went
 * unnoticed.
 *
 * This test closes the gap in the cheapest place that already runs in CI: `npm test` is the
 * `Test` step of `web.yml`, so a selector that no shipped page defines now fails the job in
 * seconds without a browser or a database. It compares against the tree the harness is
 * served from - `apps/web/*.html`, `apps/web/public/**`, and ids the TypeScript views write
 * into the DOM - so it also catches the opposite failure, a page that renames an id and
 * leaves the harness behind.
 *
 * The second test is the instrument's own negative control: the id the bug actually used
 * must still be absent from the live set, otherwise a scan that finds nothing would make
 * the first test pass vacuously.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const webRoot = fileURLToPath(new URL("..", import.meta.url));
const harnessPath = join(webRoot, "e2e", "production-login-e2e.mjs");

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else out.push(full);
  }
  return out;
}

const files = [];
for (const entry of readdirSync(webRoot)) {
  const full = join(webRoot, entry);
  if (entry.endsWith(".html")) files.push(full);
}
files.push(...walk(join(webRoot, "public")).filter((f) => f.endsWith(".html")));
files.push(...walk(join(webRoot, "src")).filter((f) => f.endsWith(".ts")));

/** Every id the served tree can produce: markup attributes and ids a view assigns itself. */
const liveIds = new Map();
for (const file of files) {
  const text = readFileSync(file, "utf8");
  const rel = relative(webRoot, file).replace(/\\/g, "/");
  for (const m of text.matchAll(/\bid="([^"$]{2,60})"/g)) {
    if (!liveIds.has(m[1])) liveIds.set(m[1], rel);
  }
  for (const m of text.matchAll(/setAttribute\(\s*"id"\s*,\s*"([^"]+)"/g)) {
    if (!liveIds.has(m[1])) liveIds.set(m[1], rel);
  }
}

/** Every `#id` the harness asks the document for, with the line it appears on. */
function selectors(source) {
  const found = [];
  source.split("\n").forEach((line, index) => {
    for (const m of line.matchAll(/querySelector(?:All)?\(\s*["'`]#([A-Za-z0-9_-]+)/g)) {
      found.push({ id: m[1], line: index + 1, text: line.trim().slice(0, 120) });
    }
  });
  return found;
}

const harness = readFileSync(harnessPath, "utf8");
const used = selectors(harness);

test("the login harness only selects ids the served tree defines", () => {
  // A scan that found no selector at all, or a tree that produced no ids, would make the loop below
  // pass without proving anything, so both sizes are asserted first.
  if (used.length < 10) throw new Error(`selector scan looks broken: ${used.length} ids extracted`);
  if (liveIds.size < 100) throw new Error(`id scan looks broken: ${liveIds.size} ids collected`);
  const dead = used.filter((sel) => !liveIds.has(sel.id));
  if (dead.length) {
    const detail = dead.map((d) => `  ${relative(webRoot, harnessPath)}:${d.line}  #${d.id}  ${d.text}`).join("\n");
    throw new Error(
      `${dead.length} selector(s) in the login harness match no id in the served tree:\n${detail}\n` +
        `The harness would crash with "Cannot set properties of null" or time out on a wait. ` +
        `Either fix the selector or ship the id; #${dead[0].id} is defined nowhere in apps/web.`,
    );
  }
});

test("the renamed sign-in control is really gone from the tree", () => {
  // d0c697c6f removed `cp-login-email` from login.html. If the id ever came back into the scan, or if
  // the scan silently collected nothing, the test above would be vacuous. Both are caught here.
  if (liveIds.has("cp-login-email")) {
    throw new Error(`cp-login-email is defined again in ${liveIds.get("cp-login-email")}; ` +
      `re-read the harness before trusting the parity test`);
  }
  if (!liveIds.has("cp-login-username")) {
    throw new Error("login.html no longer ships cp-login-username; the harness target moved");
  }
  if (selectors(harness).some((s) => s.id === "cp-login-email")) {
    throw new Error("the login harness still selects the dead #cp-login-email");
  }
});

// --- CB-41: the Apply Actuals harness (e2e/apply-actuals-v26.mjs) ------------------------------
//
// The same defect class, one window later. apply-actuals-v26.mjs is named by no npm script, so a hook
// it selects that the module never paints would fail only inside a live Chrome, behind the RAM gate -
// and a probe that silently returns null for every field still prints a green scenario unless something
// checks the instrument. This section compares the harness's `data-apply-*` vocabulary against the
// markup workspace-apply-actuals.ts actually writes, and keeps its own negative control.
const applyHarnessPath = join(webRoot, "e2e", "apply-actuals-v26.mjs");
const applyModulePath = join(webRoot, "src", "workspace-apply-actuals.ts");
const applyHarness = readFileSync(applyHarnessPath, "utf8");
const applyModule = readFileSync(applyModulePath, "utf8");

/** Every data-* hook the harness selects, and every name=value pair the window can actually paint. */
function applyHooks(source) {
  const names = new Set();
  const pairs = new Set();
  for (const m of source.matchAll(/\b(data-[a-z][a-z0-9-]*)/g)) names.add(m[1]);
  for (const m of source.matchAll(/attr\("(data-[a-z-]*)",\s*"([a-z-]+)"\)/g)) {
    names.add(m[1]);
    pairs.add(`${m[1]}=${m[2]}`);
  }
  for (const m of source.matchAll(/\b(data-[a-z-]*)="([a-z-]+)"/g)) {
    names.add(m[1]);
    pairs.add(`${m[1]}=${m[2]}`);
  }
  for (const m of source.matchAll(/press(?:At)?\(page,\s*"([a-z-]+)"/g)) pairs.add(`data-apply-action=${m[1]}`);
  return { names: [...names], pairs: [...pairs] };
}

/** Attribute names the served tree can paint, from the same file set the id scan walks. */
const liveAttrs = new Set();
for (const file of files) {
  for (const m of readFileSync(file, "utf8").matchAll(/\bdata-[a-z][a-z0-9-]*/g)) liveAttrs.add(m[0]);
}

test("the Apply Actuals harness only selects hooks the shipped window paints", () => {
  const used = applyHooks(applyHarness);
  const painted = new Set();
  const paintedPairs = new Set();
  // The module paints a hook two ways: a literal attribute inside its markup, or a dataset
  // assignment - dialog.dataset.applyActualsHost is the attribute data-apply-actuals-host, and the
  // first scan of this test could not see it, which is exactly the mistake this section exists to
  // catch. Both forms count.
  for (const m of applyModule.matchAll(/data-apply[a-z-]*/g)) painted.add(m[0]);
  for (const m of applyModule.matchAll(/\.dataset\.(apply[A-Za-z]+)\s*=/g)) {
    painted.add("data-" + m[1].replace(/[A-Z]/g, (ch) => "-" + ch.toLowerCase()));
  }
  for (const m of applyModule.matchAll(/data-apply-action="([a-z-]+)"/g)) paintedPairs.add(`data-apply-action=${m[1]}`);
  // The tab strip is a union type, so its values live in the declaration rather than in an attribute.
  const tabUnion = /export type ApplyActualsTab = ([^;]+);/.exec(applyModule);
  if (tabUnion) for (const value of tabUnion[1].matchAll(/"([a-z_]+)"/g)) paintedPairs.add(`data-apply-tab=${value[1]}`);
  // Vacuity controls, both sides: an instrument that extracted nothing would pass the comparison.
  if (used.names.length < 20) throw new Error(`apply harness scan looks broken: ${used.names.length} hooks extracted`);
  if (painted.size < 25) throw new Error(`module scan looks broken: ${painted.size} hooks painted`);
  if (liveAttrs.size < 400) throw new Error(`tree-wide hook scan looks broken: ${liveAttrs.size} attributes collected`);
  // Hooks outside the apply window's own namespace (login, grid, rail) still have to exist somewhere
  // in the served tree; hooks inside it have to come from this module, which is the pair under test.
  const dead = used.names.filter((name) => (name.startsWith("data-apply") ? !painted.has(name) : !liveAttrs.has(name)));
  if (dead.length) {
    throw new Error(
      `${dead.length} hook(s) apply-actuals-v26.mjs selects are written by no shipped markup: ${dead.join(", ")}\n` +
        `Those queries return null in the browser, and a probe built on them reports every field empty.`,
    );
  }
  const deadPairs = used.pairs.filter((pair) => !paintedPairs.has(pair) && !applyModule.includes(pair.replace("=", '="') + '"'));
  if (deadPairs.length) {
    throw new Error(`the harness presses/paints values the module never emits: ${deadPairs.join(", ")}`);
  }
  const ids = selectors(applyHarness).filter((entry) => !liveIds.has(entry.id));
  if (ids.length) throw new Error(`apply-actuals harness selects dead ids: ${ids.map((e) => `#${e.id}`).join(", ")}`);
});

test("the apply-actuals hook scan can fail, and the shipped vocabularies it depends on are the server's", () => {
  // Negative control: a hook that exists nowhere must be reported by the same function.
  const planted = 'const b = document.querySelector("[data-apply-action=\\"step-date\\"]"); const c = attr("data-apply-not-a-control", "x");';
  const found = applyHooks(planted);
  const paintedNames = new Set([...applyModule.matchAll(/data-apply[a-z-]*/g)].map((m) => m[0]));
  if (!found.names.includes("data-apply-not-a-control")) throw new Error("the hook extractor no longer sees a planted hook: the parity test is vacuous");
  if (paintedNames.has("data-apply-not-a-control") || liveAttrs.has("data-apply-not-a-control")) {
    throw new Error("data-apply-not-a-control is painted after all; re-read the module before trusting the scan");
  }
  // The same filter the parity test runs must call the planted hook dead, and stay quiet on a real one.
  const verdict = (name) => (name.startsWith("data-apply") ? !paintedNames.has(name) : !liveAttrs.has(name));
  if (!verdict("data-apply-not-a-control")) throw new Error("the dead-hook filter cannot fail: it accepts an invented hook");
  if (verdict("data-apply-action")) throw new Error("the dead-hook filter rejects a hook the module really paints");
  // The two option vocabularies the harness asserts against the catalogue must be the shipped pair.
  for (const value of ["by_duration_type", "always", "per_project", "shared"]) {
    if (!applyModule.includes(`"${value}"`)) throw new Error(`the module stopped offering ${value}: the harness's catalogue comparison is stale`);
  }
  // And the five declared divergences the harness names must still be the module's own captions.
  for (const caption of ["Use the following rules for recalculating progress", "Data date", "Planned Start"]) {
    if (!applyModule.includes(`"${caption}`)) throw new Error(`the caption "${caption}" moved out of the module; D1-D5 must be re-measured`);
  }
});
/**
 * The join class that CB-39's witness run 1 died on. `querySelector(prefix + "[data-x]")` asks one element to carry
 * both the dialog identity and the marker, so every marker read returns null and the harness reports a product
 * defect - "the source line is not a register count: null" - while the product is fine. A descendant needs a
 * combinator, and neither `tsx --test` nor a type check notices the difference; only a live witness does, and a
 * witness costs a RAM window. This scan costs a millisecond and covers every harness in e2e/.
 */
const joined = (text) => {
  const hits = [];
  const lines = text.split(/\r?\n/);
  lines.forEach((line, index) => {
    const selectorCall = /querySelector(?:All)?\(/.test(line);
    const joinedMarker = /\+\s*["'`][[#.]/.test(line);
    const spaceQuoted = /\+\s*["'`]\s+["'`]/.test(line);
    if (selectorCall && joinedMarker && !spaceQuoted) hits.push(`${index + 1}: ${line.trim().slice(0, 140)}`);
  });
  return hits;
};

test("no harness concatenates a marker onto a selector without a combinator", () => {
  const e2eDir = join(webRoot, "e2e");
  // The instrument is exempt from its own scan: this file quotes the bad shape in a comment and carries it as the
  // planted control, so scanning it would report the detector's own documentation as a defect.
  const harnesses = readdirSync(e2eDir).filter((f) => f.endsWith(".mjs") && f !== "harness-selectors.test.mjs");
  if (harnesses.length < 50) throw new Error(`harness scan looks broken: ${harnesses.length} files`);
  const offenders = [];
  for (const file of harnesses) {
    for (const hit of joined(readFileSync(join(e2eDir, file), "utf8"))) offenders.push(`${file} ${hit}`);
  }
  // Negative control first: the run-1 shape must fire and its fixed twin must stay quiet, otherwise a scan that
  // finds nothing would let the verdict above pass vacuously.
  const planted = 'const inDialog = (s) => document.querySelector(${JSON.stringify(selector())} + "[data-mt-source]");';
  const fixed = 'const inDialog = (s) => document.querySelector(${JSON.stringify(selector())} + " " + s);';
  if (joined(planted).length !== 1) throw new Error("the combinator detector does not fire on the run-1 shape");
  if (joined(fixed).length !== 0) throw new Error("the combinator detector fires on the fixed shape");
  if (offenders.length) {
    throw new Error(
      `${offenders.length} harness line(s) join a marker without a combinator, so the marker can only read null:\n` +
        offenders.map((o) => "  " + o).join("\n"),
    );
  }
});

