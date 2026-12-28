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
import { gunzipSync } from "node:zlib";
import { commandContractError, driverCommands, sourceToolContract } from "./assistant-contract.mjs";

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
  // Views built in code, such as the assistant panels, assign the id after construction.
  for (const m of text.matchAll(/\.id\s*=\s*"([^"$]{2,60})"/g)) {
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

/**
 * The assistant witness drives a live browser, so a wrong selector or a wrong command costs a RAM
 * window and minutes of Chrome instead of a red line here. Its contract is therefore read off the
 * source that publishes it: ids the shipped views define, and the `input_schema` each assistant
 * tool declares in `src/construction_pm/ai_action_*.py`.
 *
 * The command half is not theoretical. The Persian scenario of
 * `assistant-native-witness.mjs` typed `/team.briefing_prepare {"audience": "standup"}`; the tool
 * declares `additionalProperties: false` with `required: ["mode"]`, so the server answered HTTP 400
 * `TEAM_BRIEF_PAYLOAD_INVALID:audience` and the whole enabled phase aborted. The server was right
 * and the driver was wrong, and nothing checked the driver before it ran.
 */
const witnessPath = join(webRoot, "e2e", "assistant-native-witness.mjs");
const repoRoot = join(webRoot, "..", "..");
const witness = readFileSync(witnessPath, "utf8");

test("the assistant witness only selects ids the served tree defines", () => {
  const used = selectors(witness);
  if (used.length < 5) throw new Error(`assistant witness scan looks broken: ${used.length} ids`);
  // The panels assign their id in code, so a scan limited to markup attributes would collect them
  // as missing and pass. Their presence here is what makes the parity below mean anything.
  for (const live of ["cp-ai-assistant-chat", "cp-ai-action-panel", "cubi-assistant-launcher"]) {
    if (!liveIds.has(live)) throw new Error(`the id scan lost ${live}, which the shipped views assign`);
  }
  const dead = used.filter((sel) => !liveIds.has(sel.id));
  if (dead.length) {
    throw new Error(
      `${dead.length} assistant-witness selector(s) match no id in the served tree:\n` +
        dead.map((d) => `  e2e/assistant-native-witness.mjs:${d.line}  #${d.id}  ${d.text}`).join("\n"),
    );
  }
});

test("the assistant witness id scan goes red on a renamed panel", () => {
  // Mutation control, run against the real file text in memory: the witness must be scanned by the
  // same code path as above, or a scan that silently collected nothing would pass vacuously.
  const mutated = witness.replace('"#cp-ai-action-panel"', '"#cp-ai-action-list-old"');
  if (mutated === witness) throw new Error("the id mutation control no longer matches the witness");
  const dead = selectors(mutated).filter((sel) => !liveIds.has(sel.id));
  if (!dead.some((sel) => sel.id === "cp-ai-action-list-old")) {
    throw new Error("the id scan did not notice a selector the tree has never defined");
  }
});

test("every command the assistant witness types is one the shipped schema accepts", () => {
  const contract = sourceToolContract(repoRoot);
  // A scan that collected nothing would pass the loop below vacuously, so both sides are sized.
  if (contract.size < 40) throw new Error(`tool contract scan looks broken: ${contract.size} tools`);
  const commands = driverCommands(witness);
  if (commands.length < 6) throw new Error(`command scan looks broken: ${commands.length} commands`);
  const refused = commands
    .map((item) => ({ ...item, reason: commandContractError(contract, item.text) }))
    .filter((item) => item.reason);
  // One command exists precisely to be refused by the server: the unknown tool. It is exempt by
  // name, and the exemption is only as good as the scan still finding it.
  const intended = ["no.such.tool"];
  const real = refused.filter((item) => !intended.some((name) => item.reason.includes(name)));
  if (real.length) {
    throw new Error(
      `${real.length} assistant-witness command(s) are refused by their own published schema:\n` +
        real.map((d) => `  line ${d.line}: ${d.text} -> ${d.reason}`).join("\n"),
    );
  }
  if (refused.length !== intended.length) {
    throw new Error(
      `the witness must still send exactly the refusals it tests: found ${JSON.stringify(refused.map((r) => r.text))}`,
    );
  }
});

test("the command scan reads driver lines, not the prose that describes them", () => {
  // Negative control for the comment filter: prose that quotes the command shape must not reach the
  // schema (it was never typed), while a command the driver builds inside a template literal must
  // still be collected. A filter that dropped every backtick line would pass the first half and
  // silently lose the second.
  const prose = " * The driver sends `/tool.name {json}` lines and nothing else.\n";
  if (driverCommands(prose).length !== 0) {
    throw new Error("the command scan treats a documentation example as a typed command");
  }
  const built = "  const command = `/activity.create ${json({ wbs_id: 'W1' })}`;\n";
  const kept = driverCommands(built);
  if (kept.length !== 1 || !kept[0].text.includes("wbs_id")) {
    throw new Error(`the command scan lost a command the driver builds: ${JSON.stringify(kept)}`);
  }
});

test("the command contract scan fires on the payload mistake it exists to catch", () => {
  // Negative control: an empty contract or a broken extractor would make the parity test above
  // pass for any command at all, so the exact historical mistake is replayed here.
  const contract = sourceToolContract(repoRoot);
  const bad = commandContractError(contract, '/team.briefing_prepare {"audience": "standup"}');
  if (!bad || !bad.includes("audience")) {
    throw new Error(`the schema scan missed the field the server rejected: ${String(bad)}`);
  }
  // And replayed through the file scan itself, because a per-line extractor missed a payload that
  // spans several lines while a single-command check stayed green.
  const mutated = witness.replace('{"mode": "standup"}', '{"audience": "standup"}');
  if (mutated === witness) throw new Error("the command mutation control no longer matches the witness");
  const caught = driverCommands(mutated)
    .map((item) => commandContractError(contract, item.text))
    .filter((reason) => reason && reason.includes("audience"));
  if (caught.length !== 1) {
    throw new Error(`the file scan does not catch the rejected payload: ${JSON.stringify(caught)}`);
  }
  const missing = commandContractError(contract, "/team.briefing_prepare {}");
  if (!missing || !missing.includes("mode")) {
    throw new Error(`the schema scan does not report a missing required field: ${String(missing)}`);
  }
  if (commandContractError(contract, '/team.briefing_prepare {"mode": "standup"}') !== null) {
    throw new Error("the schema scan rejects the command the server accepts");
  }
  const unknown = commandContractError(contract, "/risk.nonexistent {}");
  if (!unknown || !unknown.includes("no such tool")) {
    throw new Error(`the schema scan accepts an unregistered tool name: ${String(unknown)}`);
  }
});


/**
 * A template that opens an immediately-invoked arrow has to close it. `Runtime.evaluate` with
 * `returnByValue: true` hands an un-invoked arrow back as a function object: it is truthy, it interpolates as
 * "[object Object]", and the query the harness meant to ask never runs. Witness run 50348532749 found this in
 * `apply-actuals-v26.mjs`'s `tickRow`, where every row read came back as `[object Object]` against `wanted
 * false`, and the same census turned up one more in `publish-layouts-v26.mjs`. Both are fixed; this test is what
 * keeps the class from coming back silently, because nothing else in CI ever parses these files.
 *
 * Only single-expression calls are judged: the scan walks the template literal with `${}` nesting, nested
 * backticks and escapes honoured, and skips an expression it cannot read to the end.
 *
 * `page.waitFor` is judged by the same rule and was added here once its six sites were repaired, because the
 * failure mode there is worse than a wrong read: `Page.waitFor` returns as soon as the evaluated value is
 * truthy, and a function object is truthy, so every one of those waits returned on its first poll without ever
 * looking at the page. The keys allow whitespace between the parenthesis and the backtick: the call in
 * `activity-columns-v26.mjs` breaks its argument onto its own line, which a literal `.evaluate(`-style key
 * cannot see, and that is how a sixth site survived a census that reported five.
 */
function readTemplateLiteral(source, at) {
  let out = "";
  let depth = 0;
  let i = at;
  while (i < source.length) {
    const c = source[i];
    if (c === "\\") { out += source[i] + source[i + 1]; i += 2; continue; }
    if (depth === 0 && c === "`") return { text: out, end: i };
    if (c === "$" && source[i + 1] === "{") { depth += 1; out += c; i += 1; continue; }
    if (depth > 0) {
      if (c === "}") depth -= 1;
      else if (c === "`") {
        const inner = readTemplateLiteral(source, i + 1);
        if (inner.text === null) return { text: null, end: i };
        out += "`" + inner.text + "`";
        i = inner.end + 1;
        continue;
      }
    }
    out += c;
    i += 1;
  }
  return { text: null, end: i };
}

/**
 * Every page-script entry point that takes a template as its first argument. `whitespace` is allowed between
 * the parenthesis and the opening backtick because harnesses break long waits across lines.
 */
function uninvokedPageScripts(source, method) {
  const found = [];
  const re = new RegExp(`\\.${method}\\(\\s*\``, "g");
  let hit;
  while ((hit = re.exec(source))) {
    const read = readTemplateLiteral(source, hit.index + hit[0].length);
    if (read.text === null) continue;
    const expression = read.text.trim();
    if ((expression.startsWith("(() =>") || expression.startsWith("(()=>")) && !expression.endsWith(")()")) {
      found.push({ line: source.slice(0, hit.index + hit[0].length).split("\n").length, expression });
    }
    re.lastIndex = read.end + 1;
  }
  return found;
}

function uninvokedEvaluateIifes(source) {
  return uninvokedPageScripts(source, "evaluate");
}

function uninvokedWaitForIifes(source) {
  return uninvokedPageScripts(source, "waitFor");
}

/** The harness files the witness runs; *.test.mjs is skipped because this file carries the bug shape on purpose. */
function harnessSources() {
  const e2e = join(webRoot, "e2e");
  return readdirSync(e2e)
    .filter((name) => name.endsWith(".mjs") && !name.endsWith(".test.mjs"))
    .sort()
    .map((name) => [name, readFileSync(join(e2e, name), "utf8").replace(/\r\n/g, "\n")]);
}

test("no witness harness asks page.evaluate for an arrow it never calls", () => {
  const offenders = [];
  for (const [name, source] of harnessSources()) {
    offenders.push(...uninvokedEvaluateIifes(source).map((hit) => `${name}:${hit.line}`));
  }
  if (offenders.length !== 0) {
    throw new Error(`un-invoked IIFE passed to page.evaluate: ${offenders.join(", ")}`);
  }
});

test("no witness harness hands page.waitFor an arrow it never calls", () => {
  const offenders = [];
  for (const [name, source] of harnessSources()) {
    offenders.push(...uninvokedWaitForIifes(source).map((hit) => `${name}:${hit.line}`));
  }
  if (offenders.length !== 0) {
    throw new Error(`un-invoked IIFE passed to page.waitFor, so the wait returns on its first poll: ${offenders.join(", ")}`);
  }
});

test("the un-invoked scan is not vacuous: it reads the bug it was written for", () => {
  const broken = 'const after = await page.evaluate(`(() => document.querySelector(sel)?.checked ?? null)`);\n';
  const fixed = 'const after = await page.evaluate(`(() => document.querySelector(sel)?.checked ?? null)()`);\n';
  // Copied from edit-find-v26.mjs:305, the real nesting case: an interpolated backtick string sitting inside the
  // ${} of the outer template. A scanner that treats the first backtick after querySelector( as the end of the
  // call reads a truncated expression here and reports a bug that is not there.
  const nested = 'await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`${DIALOG} [data-find-action="close"]`)})?.click(); })()`);\n';
  const nestedBroken = 'await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`${TRACKING_DIALOG} [data-publish-sort-direction]`)})?.textContent.trim() ?? null)`);\n';
  if (uninvokedEvaluateIifes(broken).length !== 1) {
    throw new Error("the bug shape must be found by the scan");
  }
  if (uninvokedEvaluateIifes(fixed).length !== 0) {
    throw new Error("the invoked shape must read clean");
  }
  if (uninvokedEvaluateIifes(nested).length !== 0) {
    throw new Error("a nested template inside the call must not be mistaken for an un-invoked IIFE");
  }
  if (uninvokedEvaluateIifes(nestedBroken).length !== 1) {
    throw new Error("nesting must not hide the bug either");
  }
  // The waitFor shapes this unit repaired. The broken one is written the way `activity-columns-v26.mjs` had
  // it - the argument on its own line - because that whitespace is exactly what a literal key cannot see.
  const waitBroken = 'await page.waitFor(\n  `(() => !document.querySelector("[data-p6-columns-dialog][open]"))`,\n  "Columns dialog closed",\n  5000,\n);\n';
  const waitInlineBroken = 'await page.waitFor(`(() => !document.querySelector(\'[data-desktop-dialog="shortcuts"][open]\'))`, "shortcuts closed", 6000);\n';
  const waitFixed = 'await page.waitFor(`!document.querySelector("[data-p6-columns-dialog][open]")`, "Columns dialog closed", 5000);\n';
  const waitInvoked = 'await page.waitFor(`(() => { const d = document.querySelector(sel); return !d || !d.hasAttribute("open"); })()`, "closed", 5000);\n';
  if (uninvokedWaitForIifes(waitBroken).length !== 1) {
    throw new Error("the multi-line waitFor bug shape must be found by the scan");
  }
  if (uninvokedWaitForIifes(waitInlineBroken).length !== 1) {
    throw new Error("the inline waitFor bug shape must be found by the scan");
  }
  if (uninvokedWaitForIifes(waitFixed).length !== 0) {
    throw new Error("a plain expression must read clean for waitFor too");
  }
  if (uninvokedWaitForIifes(waitInvoked).length !== 0) {
    throw new Error("an invoked waitFor arrow is a legitimate shape and must not be reported");
  }
});

// --- Row 88: the assistant document/audit witness (e2e/assistant-document-audit-v26.mjs) ---------
//
// Same defect class as the two assistant sections above, on a second driver. This harness opens Chrome
// against a served preview, so every wrong id, wrong command and stale constant costs a RAM window and a
// CI witness run rather than a red line here - and the fourth kind of rot, an assertion that quietly
// stops meaning anything because the product moved its wording, costs a green run that proves nothing.
// The three tests below pin the driver to the source that publishes its contract: the ids the shipped
// views assign, the `input_schema` each tool declares in `src/construction_pm/ai_action_*.py`, and the
// two literals the harness quotes (the reply ceiling and the recorded-read notice).
const docsWitnessPath = join(webRoot, "e2e", "assistant-document-audit-v26.mjs");
const docsWitness = readFileSync(docsWitnessPath, "utf8");
const orchestrationPath = join(repoRoot, "src", "construction_pm", "ai_assistant_orchestration.py");
const chatClientPath = join(webRoot, "src", "ai-assistant-chat.ts");

/** Every `#id` this driver names, including the ones held in a constant it interpolates later. */
function quotedIds(source) {
  const found = [];
  source.split("\n").forEach((line, index) => {
    for (const m of line.matchAll(/["'`]#([A-Za-z0-9_-]{3,60})["'`]/g)) {
      found.push({ id: m[1], line: index + 1, text: line.trim().slice(0, 120) });
    }
  });
  return found;
}

test("the document/audit witness only selects ids the served tree defines", () => {
  const used = quotedIds(docsWitness);
  if (used.length < 2) throw new Error(`document-witness id scan looks broken: ${used.length} ids`);
  const live = ["cp-ai-assistant-chat", "cp-ai-action-panel"];
  for (const id of live) {
    if (!used.some((sel) => sel.id === id)) {
      throw new Error(`the document witness no longer names #${id}, so this test would pass on nothing`);
    }
    if (!liveIds.has(id)) throw new Error(`#${id} is not assigned anywhere in apps/web any more`);
  }
  const dead = used.filter((sel) => !liveIds.has(sel.id));
  if (dead.length) {
    throw new Error(
      `${dead.length} document-witness selector(s) match no id in the served tree:\n` +
        dead.map((d) => `  e2e/assistant-document-audit-v26.mjs:${d.line}  #${d.id}  ${d.text}`).join("\n"),
    );
  }
  // Mutation control: a renamed panel must be caught by this same code path, not assumed.
  const mutated = docsWitness.replace('"#cp-ai-assistant-chat"', '"#cp-ai-chat-panel-old"');
  if (mutated === docsWitness) throw new Error("the id mutation control no longer matches the witness");
  if (!quotedIds(mutated).filter((sel) => !liveIds.has(sel.id)).some((sel) => sel.id === "cp-ai-chat-panel-old")) {
    throw new Error("the document-witness id scan does not notice a selector the tree has never defined");
  }
});

test("every command the document/audit witness types is one the shipped schema accepts", () => {
  const contract = sourceToolContract(repoRoot);
  if (contract.size < 40) throw new Error(`tool contract scan looks broken: ${contract.size} tools`);
  const commands = driverCommands(docsWitness);
  if (commands.length < 15) throw new Error(`document-witness command scan looks broken: ${commands.length} commands`);
  const refused = commands
    .map((item) => ({ ...item, reason: commandContractError(contract, item.text) }))
    .filter((item) => item.reason);
  // Four commands exist to be refused, and scenario 07 asserts the server's own code for each: an unknown
  // tool, two payloads the published schema rejects, and the unknown command the driver posts twice
  // (once to the page, once to the contract scan it cross-checks against). Anything else the scan refuses
  // is a driver bug, and the exemption list is only as good as the exact count below.
  const intended = [
    "document.create: no such tool in src/construction_pm/ai_action_*.py",
    "document.read: refuses unknown field(s) title (schema allows document_id)",
    "document.search: refuses unknown field(s) title (schema allows search,resource_type,status,deliverable,limit)",
  ];
  const unexpected = refused.filter((item) => !intended.includes(item.reason));
  if (unexpected.length) {
    throw new Error(
      `${unexpected.length} document-witness command(s) are refused by their own published schema:\n` +
        unexpected.map((d) => `  line ${d.line}: ${d.text} -> ${d.reason}`).join("\n"),
    );
  }
  const seenReasons = [...new Set(refused.map((item) => item.reason))].sort();
  if (JSON.stringify(seenReasons) !== JSON.stringify([...intended].sort())) {
    throw new Error(
      `the witness must still send exactly the refusals it tests: found ${JSON.stringify(seenReasons, null, 1)}`,
    );
  }
  if (refused.length !== intended.length + 1) {
    throw new Error(
      `the witness posts the refused commands ${refused.length - 1} times over, expected ${intended.length} `
      + `(one is repeated so the contract scan and the server are compared on the same string): ${JSON.stringify(refused.map((r) => r.text))}`,
    );
  }
});

test("the document/audit witness quotes constants the shipped source still publishes", () => {
  const orchestration = readFileSync(orchestrationPath, "utf8");
  const client = readFileSync(chatClientPath, "utf8");
  // The reply ceiling the clipping oracle is written against.
  const limit = /MAX_ASSISTANT_REPLY_CHARS\s*=\s*([0-9_]+)/.exec(orchestration);
  if (!limit) throw new Error("MAX_ASSISTANT_REPLY_CHARS has left ai_assistant_orchestration.py");
  const shipped = Number(limit[1].replace(/_/g, ""));
  const harnessLimit = /const REPLY_LIMIT = ([0-9]+);/.exec(docsWitness);
  if (!harnessLimit) throw new Error("the witness no longer declares REPLY_LIMIT, so the clip rule is unasserted");
  if (Number(harnessLimit[1]) !== shipped) {
    throw new Error(`the witness clips at ${harnessLimit[1]} but the server clips at ${shipped}`);
  }
  // The recorded-read sentence the panel paints, asserted character for character in scenario 02-06.
  const notice = /readNotice:\s*"([^"]+)"/.exec(client);
  if (!notice) throw new Error("the assistant panel no longer declares a readNotice label");
  if (!docsWitness.includes(`"${notice[1]}"`)) {
    throw new Error(
      `the witness pins a different read notice than the panel ships:\n  server: ${notice[1]}\n  witness: ${/const READ_NOTICE = "([^"]+)"/.exec(docsWitness)?.[1]}`,
    );
  }
  // The two fields the search is allowed to match, which scenario 02/03 assert by name.
  const fields = /DOCUMENT_SEARCH_FIELDS\s*=\s*\(([^)]*)\)/.exec(
    readFileSync(join(repoRoot, "src", "construction_pm", "ai_action_document_tools.py"), "utf8"));
  if (!fields) throw new Error("DOCUMENT_SEARCH_FIELDS has left the document tools");
  const shippedFields = [...fields[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  if (JSON.stringify(shippedFields) !== JSON.stringify(["document_id", "title"])) {
    throw new Error(`the library filter now matches ${JSON.stringify(shippedFields)}; the witness oracle is stale`);
  }
  // And the schema the witness compares the served registry against, field for field.
  const contract = sourceToolContract(repoRoot);
  const search = contract.get("document.search");
  if (JSON.stringify(search?.properties) !== JSON.stringify(["search", "resource_type", "status", "deliverable", "limit"])) {
    throw new Error(`document.search's schema reads ${JSON.stringify(search?.properties)}; scenario 01 asserts the old list`);
  }
  if (JSON.stringify(contract.get("document.read")?.required) !== JSON.stringify(["document_id"])) {
    throw new Error("document.read no longer requires document_id; scenario 01's required-field claim is stale");
  }
});


// --- Row 89: the Projects register's Delete witness (e2e/project-delete-v26.mjs) ------------------
//
// This driver witnesses a write the repository had only ever unit tested, so it can rot in four ways a
// browser run would pay for instead of catching: a selector the served tree no longer assigns, a verb the
// lifecycle dispatcher no longer answers, a refusal code the services renamed, and a claim key the window
// stopped emitting. Each test below pins the driver to the source that owns that fact, with its own
// negative control, because a scan that finds nothing passes vacuously. The last test also pins a limit:
// the shared-reference refusal this row cannot reach in a preview is named here so that its absence from
// the walk stays a recorded fact rather than an untested assumption.
const deleteWitnessPath = join(webRoot, "e2e", "project-delete-v26.mjs");
const deleteWitness = readFileSync(deleteWitnessPath, "utf8");
const lifecycleRoutesPath = join(repoRoot, "src", "construction_pm", "http", "project_lifecycle_routes.py");
const lifecycleServicePath = join(repoRoot, "src", "construction_pm", "application", "project_lifecycle.py");
const scenarioMergePath = join(repoRoot, "src", "construction_pm", "scenario_merge.py");
const deleteDialogPath = join(webRoot, "src", "project-delete-dialog.ts");
const sessionApiPath = join(webRoot, "src", "session-api.ts");

/** Every `data-…` attribute the served tree can produce, from a template or from a dataset write. */
function liveAttributes() {
  const names = new Map();
  for (const file of files) {
    const text = readFileSync(file, "utf8");
    const rel = relative(webRoot, file).replace(/\\/g, "/");
    for (const m of text.matchAll(/\bdata-([a-z][a-z0-9-]+)/g)) {
      if (!names.has(m[1])) names.set(m[1], rel);
    }
    for (const m of text.matchAll(/\.dataset\.([A-Za-z][A-Za-z0-9]*)\s*=/g)) {
      // `el.dataset.projectDeleteDialog = x` publishes `data-project-delete-dialog`, so the camelCase
      // form has to be kebab-cased here or a live attribute would read as dead to the test below.
      const kebab = m[1].replace(/[A-Z]/g, (ch) => `-${ch.toLowerCase()}`).replace(/^-/, "");
      if (!names.has(kebab)) names.set(kebab, rel);
    }
  }
  return names;
}

/** Every `[data-…` the delete driver asks the document for, with the line it appears on. */
function witnessAttributes(source) {
  const found = [];
  source.split("\n").forEach((line, index) => {
    for (const m of line.matchAll(/\[data-([a-z][a-z0-9-]+)/g)) {
      found.push({ attr: m[1], line: index + 1, text: line.trim().slice(0, 120) });
    }
  });
  return found;
}

const deleteLiveAttrs = liveAttributes();

test("the delete witness only selects attributes the served tree assigns", () => {
  const used = witnessAttributes(deleteWitness);
  if (used.length < 8) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} delete-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/project-delete-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // The three attributes this row's own window publishes, so a rename cannot pass unnoticed.
  for (const attr of ["project-delete-dialog", "project-delete-claim", "project-delete-action"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the delete witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // Negative control: a renamed window must be refused by this same code path, not assumed.
  const mutated = deleteWitness.replace('"[data-project-delete-dialog]"', '"[data-project-delete-window]"');
  if (mutated === deleteWitness) throw new Error("the attribute mutation control no longer matches the witness");
  if (!witnessAttributes(mutated).some((item) => item.attr === "project-delete-window" && !deleteLiveAttrs.has(item.attr))) {
    throw new Error("the attribute scan does not notice a selector the tree has never defined");
  }
});

test("the one attr=value pair the pre-flight cannot resolve is resolved here", () => {
  // `preflight-witness-hooks.mjs` scans literal `attr="value"` text, so it reads the harness's
  // `[data-context-menu-kind="project-row"]` as stale: the kind never appears as a literal pair because
  // `workspace-context-menu.ts` paints it through `menu.dataset.contextMenuKind = request.kind`. The value
  // still has to exist in the tree, or the selector matches nothing and scenarios 01 and 05 spend a browser
  // window discovering it. So the pair is pinned here, where a rename turns red in seconds.
  const pair = /\[data-context-menu-kind="([^"]+)"\]/.exec(deleteWitness);
  if (!pair) throw new Error("the delete witness no longer selects a context menu by kind, so this pin is vacuous");
  const painted = readFileSync(join(webRoot, "src", "workspace-context-menu.ts"), "utf8");
  if (!/\.dataset\.contextMenuKind\s*=\s*request\.kind/.test(painted)) {
    throw new Error(`[data-context-menu-kind="${pair[1]}"] is no longer painted through dataset.contextMenuKind`);
  }
  const kinds = new Set();
  for (const file of files) {
    for (const m of readFileSync(file, "utf8").matchAll(/\bkind:\s*"([a-z][a-z0-9-]*)"/g)) kinds.add(m[1]);
  }
  if (kinds.size < 3) throw new Error(`context-menu kind scan looks broken: ${JSON.stringify([...kinds])}`);
  if (!kinds.has(pair[1])) {
    throw new Error(`no caller passes kind: "${pair[1]}" anymore; the witness selects a menu the shell never opens`);
  }
  // Negative control, so the pass is not the scan finding nothing: drop the witness's kind from the set and
  // this same code path must refuse it.
  const without = new Set(kinds);
  without.delete(pair[1]);
  if (without.has(pair[1])) throw new Error("the kind set does not really carry the witness's kind");
  if (kinds.has("project-row-renamed")) throw new Error("the kind scan is inventing names the tree never uses");
});

test("the delete witness stands on a verb the lifecycle dispatcher answers", () => {
  const routes = readFileSync(lifecycleRoutesPath, "utf8");
  // The branch this row adds, in the dispatcher's own shape: a method/path test that hands the write to
  // the service. Without it the harness's DELETE is a request that answers ROUTE_NOT_FOUND.
  const branch = /if method == "DELETE" and path\.startswith\("\/api\/projects\/"\) and path\.count\("\/"\) == 3:/;
  if (!branch.test(routes)) throw new Error("the DELETE /api/projects/<id> branch has left project_lifecycle_routes.py");
  if (!/self\._api\.delete_project\(session_id, project_id, now=now\)/.test(routes)) {
    throw new Error("the DELETE branch no longer hands the write to ProjectLifecycleService.delete_project");
  }
  // The client seam has to name the same verb and path shape that branch matches, and the register's own
  // command has to travel through that seam rather than a private copy of the path.
  const client = readFileSync(sessionApiPath, "utf8");
  if (!/`\/api\/projects\/\$\{encodeURIComponent\(projectId\)\}`, "DELETE"/.test(client)) {
    throw new Error("session-api.ts no longer issues DELETE /api/projects/<id>");
  }
  const shell = readFileSync(join(webRoot, "src", "main.ts"), "utf8");
  if (!/deleteProject\(projectId: string\)/.test(client) || !/api\.deleteProject\?\.\(projectId\)/.test(shell)) {
    throw new Error("the register's delete no longer travels through the session-api seam");
  }
  if (!/rest\(page, "DELETE", `\/api\/projects\/\$\{[A-Z]+\}`/.test(deleteWitness)) {
    throw new Error("scenario 06 no longer deletes by path, so the route claim above is unasserted in the walk");
  }
});

test("the delete witness asserts only codes the shipped Python still raises", () => {
  const corpus = [
    readFileSync(lifecycleRoutesPath, "utf8"),
    readFileSync(lifecycleServicePath, "utf8"),
    readFileSync(scenarioMergePath, "utf8"),
  ].join("\n");
  // Only strings the driver quotes outright: those are the ones it compares a response against.
  const codes = [...new Set(
    [...deleteWitness.matchAll(/["'`]([A-Z][A-Z0-9]{2,}(?:_[A-Z0-9]{2,})+)["'`]/g)].map((m) => m[1]),
  )];
  if (codes.length < 3) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the witness compares codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in project_lifecycle_routes.py, application/project_lifecycle.py, scenario_merge.py)",
    );
  }
});

test("the row-89 window still says the three p.24 claims the witness reads", () => {
  const dialog = readFileSync(deleteDialogPath, "utf8");
  const shipped = [...new Set([...dialog.matchAll(/data-project-delete-claim="([\w-]+)"/g)].map((m) => m[1]))].sort();
  if (JSON.stringify(shipped) !== JSON.stringify(["read-only", "reflections", "removes"])) {
    throw new Error(`the window now emits ${JSON.stringify(shipped)}; this row's p.24 claim list is stale`);
  }
  // The driver's own set-equality assertion must name the joined list, so a fifth claim or a renamed key
  // turns this suite red rather than leaving the witness reading a smaller set in silence.
  if (!deleteWitness.includes(`"${shipped.join(",")}"`)) {
    throw new Error(`the witness no longer asserts the claim set "${shipped.join(",")}" that the window ships`);
  }
  for (const key of shipped) {
    if (!new RegExp(`claims\\["${key}"\\]|claims\\.${key}\\b`).test(deleteWitness)) {
      throw new Error(`the witness stopped reading the "${key}" claim, so the window can drop it unnoticed`);
    }
  }
  // And the command id the register dispatches, which the driver clicks by that exact name.
  const view = readFileSync(join(webRoot, "src", "workspace-view.ts"), "utf8");
  if (!view.includes('"project.delete"') || !deleteWitness.includes('"project.delete"')) {
    throw new Error("project.delete is no longer shared between the register menu and the witness");
  }
});

test("the one refusal this preview cannot reach is still named where it is decided", () => {
  // No preview persona holds a shared reference project, so scenario 06 cannot walk the read-only refusal in
  // a browser; it is measured by tests/test_project_delete_http_route.py instead. This test keeps that limit
  // honest: the code, the service that raises it, and the client sentence that would carry it must all still
  // exist, and the witness must still NOT claim to have seen it.
  const code = "PROJECT_SHARED_REFERENCE_READ_ONLY";
  const routes = readFileSync(lifecycleRoutesPath, "utf8");
  const service = readFileSync(lifecycleServicePath, "utf8");
  if (!service.includes(code) || !routes.includes(code)) throw new Error(`${code} has left the lifecycle sources`);
  const shell = readFileSync(join(webRoot, "src", "main.ts"), "utf8");
  if (!shell.includes(code)) throw new Error("main.ts no longer maps the shared-reference refusal to its own sentence");
  if (deleteWitness.includes(code)) {
    throw new Error(`the witness now compares ${code}; update row 89's limits instead of leaving them stale`);
  }
});

/* ------------------------------------------------------------------ *
 * Row 90 - the delete-refusal witness, which is the row that makes the refusal reachable.
 * Row 89's witness still never stages a shared build, so its limits stay true; the tests below cover the
 * new driver with the same three guards the row-89 driver lives under: live selectors, published codes,
 * and a mutation control that proves each guard would actually fire.
 * ------------------------------------------------------------------ */

const refusalWitnessPath = join(webRoot, "e2e", "project-delete-refusal-v26.mjs");
const refusalWitness = readFileSync(refusalWitnessPath, "utf8");
const stagerPath = join(webRoot, "e2e", "stage-shared-reference.py");

test("the refusal witness only selects attributes the served tree assigns", () => {
  const used = witnessAttributes(refusalWitness);
  if (used.length < 6) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} refusal-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/project-delete-refusal-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // The register row and the window are the two shapes this row reads; without both the walk is nothing.
  for (const attr of ["project-row", "project-delete-dialog"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the refusal witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  const mutated = refusalWitness.replace('"tr[data-project-row]"', '"tr[data-project-tile]"');
  if (mutated === refusalWitness) throw new Error("the row-selector mutation control no longer matches the witness");
  if (!witnessAttributes(mutated).some((item) => item.attr === "project-tile" && !deleteLiveAttrs.has(item.attr))) {
    throw new Error("the attribute scan does not notice a selector the tree has never defined");
  }
});

test("the refusal witness asserts only codes the shipped Python still raises", () => {
  const corpus = [
    readFileSync(lifecycleRoutesPath, "utf8"),
    readFileSync(lifecycleServicePath, "utf8"),
    readFileSync(scenarioMergePath, "utf8"),
    // Row 91's scenario 07 walks the Security Profiles dialog, whose refusal comes from the
    // administration API rather than the lifecycle route, so that source joins the corpus. The
    // check itself is unchanged: every quoted code must still be raised somewhere in it.
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8"),
  ].join("\n");
  const codes = [...new Set(
    [...refusalWitness.matchAll(/["'`]([A-Z][A-Z0-9]{2,}(?:_[A-Z0-9]{2,})+)["'`]/g)].map((m) => m[1]),
  )];
  if (codes.length < 3) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the refusal witness compares codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in project_lifecycle_routes.py, application/project_lifecycle.py, scenario_merge.py)",
    );
  }
  if (!codes.includes("PROJECT_SHARED_REFERENCE_READ_ONLY")) {
    throw new Error("the refusal witness no longer asserts the read-only refusal it exists to witness");
  }
});

test("the refusal witness stages the shared build with the instrument that already exists", () => {
  const stager = readFileSync(stagerPath, "utf8");
  const declared = stager.match(/SHARED_PROJECT_ID = "([^"]+)"/);
  if (!declared) throw new Error("stage-shared-reference.py no longer declares the id it stages");
  const staged = new Set([...stager.matchAll(/"([A-Z0-9-]+)"/g)].map((m) => m[1]));
  const id = declared[1];
  const driverWalks = (source) => (source.match(/const SHARED = "([^"]+)"/) ?? [])[1] ?? "";
  if (driverWalks(refusalWitness) !== id) {
    throw new Error(`the driver walks ${driverWalks(refusalWitness) || "nothing"}, not ${id}`);
  }
  if (!staged.has(id)) throw new Error(`the instrument no longer registers ${id}`);
  if (!refusalWitness.includes("stage-shared-reference.py")) {
    throw new Error("the driver invents its own seeding path instead of the product's journal instrument");
  }
  if (!refusalWitness.includes("STAGING_TARGET_UNKNOWN")) {
    throw new Error("the driver no longer refuses to stage a preview it does not own");
  }
  // Negative control: an id the instrument never registers must be refused by this same guard.
  const drifted = refusalWitness.replace(`const SHARED = "${id}"`, `const SHARED = "CUBI-REF-001"`);
  if (drifted === refusalWitness) throw new Error("the id mutation control no longer matches the driver");
  if (staged.has("CUBI-REF-001")) throw new Error("the control id is staged after all, so this guard proves nothing");
  if (driverWalks(drifted) === id || staged.has(driverWalks(drifted))) {
    throw new Error("the id guard does not notice a driver pointed at an unstaged project");
  }
});

test("row 89's limit still belongs to row 89", () => {
  // The older witness must stay unstaged, otherwise its booked "cannot reach" limit goes stale silently.
  if (deleteWitness.includes("stage-shared-reference")) {
    throw new Error("the row-89 witness now stages; its limits and the unreachability test must move together");
  }
  if (deleteWitness.includes("PROJECT_SHARED_REFERENCE_READ_ONLY")) {
    throw new Error("the row-89 witness compares the read-only refusal, which its own limits say it cannot reach");
  }
});

/* ------------------------------------------------------------------ *
 * Row 91 - the seventh scenario, which walks Admin > Security Profiles rather than reading the same
 * facts off the wire. Its claim is narrow and disposable: the served dialog lists Chapter 8's box and
 * applies none of it to the signed-in persona. Two edits retire that claim without touching the driver,
 * so the guards below pin all four of its parts - the attribute the dialog paints, the catalogue entry
 * it renders, the seeded profiles the scenario clicks, and the administration code the grant answers.
 * ------------------------------------------------------------------ */

const privilegesSource = readFileSync(join(repoRoot, "src", "construction_pm", "security_privileges.py"), "utf8");
const profilesSource = readFileSync(join(repoRoot, "src", "construction_pm", "security_profiles.py"), "utf8");
const adminPanelSource = readFileSync(join(webRoot, "src", "workspace-administration.ts"), "utf8");
const mainShellSource = readFileSync(join(webRoot, "src", "main.ts"), "utf8");

test("row 91's scenario still selects the box the dialog actually paints", () => {
  for (const attr of ["admin-privilege", "admin-priv-row", "admin-security-scope", "admin-security-profile", "admin-security-applied"]) {
    if (!refusalWitness.includes(`[data-${attr}`)) {
      throw new Error(`the refusal witness no longer selects [data-${attr}], so scenario 07 reads a different dialog`);
    }
    if (!adminPanelSource.includes(`data-${attr}`)) {
      throw new Error(`[data-${attr}] is no longer painted by workspace-administration.ts`);
    }
  }
  // The command the menu dispatches and the tab it lands on, both named by the driver's own strings.
  if (!refusalWitness.includes('data-desktop-command="admin.security"')) {
    throw new Error("the refusal witness opens the security dialog through a command other than admin.security");
  }
  if (!mainShellSource.includes('case "admin.security"') || !mainShellSource.includes('pendingAdminTab = "security"')) {
    throw new Error("main.ts no longer maps admin.security onto the security tab this scenario reads");
  }
  // Negative control: a renamed attribute in the driver must read as dead to the scan above.
  const mutated = refusalWitness.replace('[data-admin-privilege="', '[data-admin-privilege-box="');
  if (mutated === refusalWitness) throw new Error("the box-selector mutation control no longer matches the driver");
  if (witnessAttributes(mutated).some((item) => item.attr === "admin-privilege-box" && deleteLiveAttrs.has(item.attr))) {
    throw new Error("the attribute scan calls a name the tree never defined live, so the guard above is vacuous");
  }
});

test("the box scenario 07 reads is still the project-scope row Chapter 8 prints on p.68", () => {
  const entry = /_p\(\s*"project\.delete_projects",\s*"([^"]+)",\s*"([^"]+)",\s*(\d+),\s*"([^"]+)"/.exec(privilegesSource);
  if (!entry) throw new Error("project.delete_projects is no longer a _p(...) entry of the privilege catalogue");
  const [key, group, page, summary] = [entry[1], entry[2], Number(entry[3]), entry[4]];
  if (key !== "Delete Projects" || group !== "Projects" || page !== 68) {
    throw new Error(`the catalogue moved the box: ${key} / ${group} / p.${page}`);
  }
  if (!/cut and paste/.test(summary)) throw new Error(`p.68's own sentence changed: ${summary}`);
  // The driver quotes the citation and the page, because that is what makes the walk Guide-basis rather than a pixel.
  if (!refusalWitness.includes("p\\. 68")) throw new Error("the refusal witness no longer reads the p.68 citation off the box title");
  if (!refusalWitness.includes('const BOX = "project.delete_projects"')) {
    throw new Error("the refusal witness boxes a different privilege than the catalogue row pinned above");
  }
  // The route that makes the box matter: the gate still maps the verb onto this key and onto p.488.
  const gates = readFileSync(join(repoRoot, "src", "construction_pm", "privilege_gates.py"), "utf8");
  if (!gates.includes('"project.delete_projects": 488')) {
    throw new Error("privilege_gates.py no longer cites the Delete Projects box at G57535-02 p.488");
  }
  // And it must stay a *project* privilege, which is the half scenario 07's global leg asserts.
  if (!refusalWitness.includes("global.present === false")) {
    throw new Error("the refusal witness stopped asserting that the Global Privileges list omits the box");
  }
  if (!/key="project\.delete_projects",\s*route="DELETE \/api\/projects\/<id>"/.test(gates)) {
    throw new Error("the delete verb no longer stands on this box, so the dialog scenario 07 reads decides nothing");
  }
});

test("the two profiles scenario 07 clicks are still the seeded pair that answers for the box", () => {
  if (!profilesSource.includes('SUPERUSER_PROJECT_PROFILE_ID = "sp-project-superuser"')) {
    throw new Error("the seeded project superuser id changed, so the driver's holder is stale");
  }
  if (!/sp-project-read-only",\s*"Read Only"/.test(profilesSource)) {
    throw new Error("the seeded project Read Only profile changed, so the driver's control row is stale");
  }
  for (const id of ["sp-project-superuser", "sp-project-read-only"]) {
    if (!refusalWitness.includes(`"${id}"`)) throw new Error(`the refusal witness no longer clicks ${id}`);
  }
  // The box is ticked on the superuser because the superuser rule holds every project privilege, not
  // because a seed tuple lists it. No seed in security_profiles.py names the key at all, and the seeded
  // Read Only tuple is exactly the one privilege the scenario reads as unchecked; if a seed ever starts
  // naming the box, sp-project-read-only stops being a control row and this guard says so first.
  if (profilesSource.includes('"project.delete_projects"')) {
    throw new Error("a seed now names the box outright, so the driver's control row is no longer a control");
  }
  if (!/"sp-project-read-only", "Read Only", True, \("project\.view_project_costs",\)/.test(profilesSource)) {
    throw new Error("the seeded project Read Only profile no longer holds only the privilege the control reads");
  }
});

test("the grant the browser cannot make is still refused where the driver says it is", () => {
  // Scenario 07's last leg is the served refusal that keeps the enforcement half out of Chromium. If the
  // administration API ever mints a session for a persona, the booked limit and this driver move together.
  const api = readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8");
  if (!api.includes("USER_NOT_FOUND")) throw new Error("USER_NOT_FOUND has left the administration API");
  if (!refusalWitness.includes('grant.code === "USER_NOT_FOUND"')) {
    throw new Error("the refusal witness no longer asserts the served grant refusal it exists to record");
  }
  if (!refusalWitness.includes("Applied to your session: 0 privilege")) {
    throw new Error("the refusal witness stopped reading the dialog's own count of applied privileges");
  }
  if (!adminPanelSource.includes("Applied to your session: ")) {
    throw new Error("the Security Profiles dialog no longer prints the applied-privilege sentence the driver matches");
  }
});

/**
 * CB-61's CI witness (Actions run 51110371827) died with "Cannot read properties of undefined (reading
 * 'evaluate')" at toolbar-rails-v26.mjs:1212, and no local gate saw it: `node --check` parses a call with a
 * missing argument, and the unit suites never load the harness. The harness had added four calls to the
 * module-scope helper `railOrder(page)` with the page left out. The same file also carries legitimate bare
 * calls - railName, railPaint, lockRow, affordances and openViewMenu are closures over `page` - so the rule
 * keys on the declaration, not on the call: a name bound at module scope with `page` as its first parameter
 * may never be invoked empty.
 */
function barePageHelperCalls(source) {
  const lines = source.split("\n");
  const helpers = new Map();
  const decl = /^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(\s*page\b/gm;
  let hit;
  while ((hit = decl.exec(source))) helpers.set(hit[1], true);
  // A name a harness also binds locally is not provably the module-scope helper, so it is left alone.
  for (const name of [...helpers.keys()]) {
    if (new RegExp(`(?:const|let|var)\\s+${name}\\b|\\b${name}\\s*[:=]\\s*(?:async\\s*)?(?:\\(|function)`, "m").test(source)) helpers.delete(name);
  }
  const found = [];
  for (const name of helpers.keys()) {
    const call = new RegExp(`(^|[^.\\w$])${name}\\s*\\(\\s*\\)`, "g");
    let c;
    while ((c = call.exec(source))) {
      const line = source.slice(0, c.index + c[1].length).split("\n").length;
      const text = (lines[line - 1] || "").trim();
      if (/^(?:\/\/|\*|\/\*)/.test(text)) continue;
      if (new RegExp(`^\\s*(?:export\\s+)?(?:async\\s+)?function\\s+${name}\\b`).test(text)) continue;
      found.push({ name, line, text: text.slice(0, 90) });
    }
  }
  return found;
}

test("no witness harness calls a page-taking helper without its page", () => {
  const offenders = [];
  for (const [name, source] of harnessSources()) {
    offenders.push(...barePageHelperCalls(source).map((h) => `${name}:${h.line} ${h.name}()`));
  }
  if (offenders.length !== 0) {
    throw new Error(`page-taking helper invoked without its page: ${offenders.join(", ")}`);
  }
});

test("the bare-page-helper scan reads the shape it was written for", () => {
  const broken = "async function railOrder(page) { return page.evaluate(`x`); }\nconst frozen = await railOrder();\n";
  const fixed = "async function railOrder(page) { return page.evaluate(`x`); }\nconst frozen = await railOrder(page);\n";
  if (barePageHelperCalls(broken).length !== 1) throw new Error("the missing-argument shape must be found");
  if (barePageHelperCalls(fixed).length !== 0) throw new Error("the repaired shape must read clean");
  // A DOM method call reads as `name()` to a careless scan; only the free call of a module helper is a bug.
  const domMethod = "async function realDrag(page, a, b) { return a; }\ntrigger.click();\nrow.click();\n";
  if (barePageHelperCalls(domMethod).length !== 0) throw new Error("a DOM .click() must not read as a bare helper call");
  // The harness prose names helpers constantly (CB-54 comments say "capture() writes ...").
  const prose = "async function capture(page, name) { return name; }\n// capture() writes the shot\nconst shot = await capture(page, 'a');\n";
  if (barePageHelperCalls(prose).length !== 0) throw new Error("a comment must not be scored as a call site");
  // The legitimate bare calls in toolbar-rails-v26.mjs: closures that already hold the page.
  const closure = "async function main() {\nconst page = {};\nconst railName = () => page.evaluate(`x`);\nconst now = await railName();\n}\n";
  if (barePageHelperCalls(closure).length !== 0) throw new Error("a local closure over page must stay clean");
  // Self-check: the scan must not be vacuous on the real file it exists for.
  const rails = readFileSync(join(webRoot, "e2e", "toolbar-rails-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  if (!rails.includes("async function railOrder(page)")) throw new Error("the rails helper no longer declares page");
  if (rails.includes("await railOrder()")) throw new Error("the rails harness calls railOrder bare again");
  if (barePageHelperCalls(rails).length !== 0) throw new Error("the shipped rails harness must read clean");
});

/* ------------------------------------------------------------------ *
 * Row 92 - the write surface of that same dialog: Add, tick, Save, Delete walked in Chromium by
 * `e2e/security-profile-write-v26.mjs`, and the same two administration routes driven one layer lower by
 * `tests/test_security_profile_write_surface_v26.py`. Neither file is compiled by the build or imported by
 * the suite, so four things could move underneath them without a red check: the attributes the driver
 * selects, the codes it compares, the sentences it matches, and the single asymmetry the row rests on - the
 * client closes `implies`, the server refuses a missing `requires`. The guards below pin all four, each with
 * its own negative control, because a scan that finds nothing passes vacuously.
 * ------------------------------------------------------------------ */

const writeWitnessPath = join(webRoot, "e2e", "security-profile-write-v26.mjs");
const writeWitness = readFileSync(writeWitnessPath, "utf8");
const writeSurfacePath = join(repoRoot, "tests", "test_security_profile_write_surface_v26.py");
const writeSurface = readFileSync(writeSurfacePath, "utf8");
// The dialog source is checked out with CRLF line endings, so a multi-line extraction needs one shape.
const adminPanelLines = adminPanelSource.replace(/\r\n/g, "\n");
const privilegesLines = privilegesSource.replace(/\r\n/g, "\n");

/** Every upper-snake result code the row-92 instruments compare a response against, in either syntax. */
function assertedCodes(...sources) {
  const shapes = [
    /\["code"\]\s*==\s*"([A-Z][A-Z0-9_]+)"/g,
    /\(\s*\d+,\s*"([A-Z][A-Z0-9_]+)"\s*\)/g,
    /\bcode\s*===\s*"([A-Z][A-Z0-9_]+)"/g,
  ];
  const found = new Set();
  for (const source of sources) {
    for (const shape of shapes) {
      for (const m of source.matchAll(shape)) found.add(m[1]);
    }
  }
  return [...found].sort();
}

test("row 92's write witness only selects attributes the served tree assigns", () => {
  const used = witnessAttributes(writeWitness);
  if (used.length < 12) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} write-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  ${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // The five shapes that make this a write surface rather than a read; without one, a scenario asserts nothing.
  for (const attr of ["admin-profile-form", "admin-privilege-count", "admin-privilege-blocked",
    "admin-security-delete", "admin-security-applied"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the write witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // Negative control: the same scan must notice a renamed row the tree has never defined.
  const mutated = writeWitness.replace('"[data-admin-security-profile]"', '"[data-admin-security-card]"');
  if (mutated === writeWitness) throw new Error("the profile-row mutation control no longer matches the driver");
  const invented = witnessAttributes(mutated)
    .some((item) => item.attr === "admin-security-card" && !deleteLiveAttrs.has(item.attr));
  if (!invented) throw new Error("the attribute scan does not notice a selector the tree has never defined");
});

test("row 92's instruments compare only codes the shipped sources still publish", () => {
  const corpus = [
    profilesSource,
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8"),
    readFileSync(lifecycleRoutesPath, "utf8"),
    readFileSync(join(repoRoot, "src", "construction_pm", "privilege_gates.py"), "utf8"),
  ].join("\n");
  const codes = assertedCodes(writeWitness, writeSurface);
  if (codes.length < 8) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the row-92 instruments compare codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in security_profiles.py, administration_api.py, http/project_lifecycle_routes.py)",
    );
  }
  // Each of these is a booked limit of the row, not an incidental assertion.
  for (const must of ["PROFILE_IS_BUILTIN", "PROFILE_IS_DEFAULT", "PROFILE_IN_USE", "REVISION_CONFLICT",
    "PRIVILEGE_PREREQUISITE_MISSING"]) {
    if (!codes.includes(must)) throw new Error(`row 92 stopped asserting ${must}, which its limits depend on`);
  }
});

test("the sentences and the payload row 92's driver depends on are still the dialog's own", () => {
  // Notices the scenarios match as prose. A reworded sentence fails a scenario in CI; failing here instead of
  // inside a headless Chrome is the whole reason this file exists.
  for (const sentence of ["Security profile added", "Someone saved this profile first",
    "Clear the Default checkbox", "requires a privilege that is not selected"]) {
    if (!adminPanelSource.includes(sentence)) {
      throw new Error(`the Security Profiles dialog no longer prints ${JSON.stringify(sentence)}`);
    }
    if (!writeWitness.includes(sentence)) {
      throw new Error(`the write witness no longer matches ${JSON.stringify(sentence)}, so the pin is decorative`);
    }
  }
  // The name field caps itself in the DOM, and nothing above it does: row 92's python witness drives exactly
  // the lengths that cap cannot describe, so a change to either half has to move both.
  const field = /name="admin-profile-name"[^>]*maxlength="(\d+)"/.exec(adminPanelLines);
  if (!field) throw new Error("the profile name field no longer declares its own maxlength");
  if (field[1] !== "80") throw new Error(`the name cap moved to ${field[1]}, which row 92 books as client-only`);
  if (!writeSurface.includes('"x" * (length - 6)')) {
    throw new Error("the python witness no longer drives the lengths this cap is the only guard against");
  }
  // Scenario 06 races the server with a hand-written PUT, which only means something while it is the body the
  // dialog itself sends.
  const update = /export async function updateSecurityProfile\([\s\S]*?\n}\n/.exec(adminPanelLines);
  if (!update) throw new Error("updateSecurityProfile has left the dialog source");
  for (const field of ["expected_revision", "privileges", "is_default"]) {
    if (!update[0].includes(field)) throw new Error(`the served save no longer sends ${field}`);
    if (!writeWitness.includes(field)) throw new Error(`the write witness no longer sends ${field} in its race`);
  }
  // The two buttons the walk clicks by name rather than by position.
  for (const action of ["new-profile", "cancel-profile"]) {
    if (!adminPanelSource.includes(`data-admin-action="${action}"`)) {
      throw new Error(`the profile form no longer emits data-admin-action="${action}"`);
    }
    if (!writeWitness.includes(action)) throw new Error(`the write witness stopped clicking ${action}`);
  }
});

test("the client still closes implies and the server still refuses requires", () => {
  // Row 92's fifth scenario exists because of one asymmetry: the form answers a tick by adding what it implies,
  // and never adds what another box requires, so a dependent-only save reaches p.69 on the server. If either
  // half moves, the scenario and the row's Guide basis move with it.
  const closer = /export function autoSelectedPrivileges\([\s\S]*?\n}\n/.exec(adminPanelLines);
  if (!closer) throw new Error("autoSelectedPrivileges has left the dialog source");
  if (!/implies/.test(closer[0])) throw new Error("the client no longer closes the implies edge itself");
  if (/\brequires\b/.test(closer[0])) {
    throw new Error("the client now closes requires too, so the dialog cannot be driven into p.69's refusal");
  }
  if (!profilesSource.includes("PRIVILEGE_PREREQUISITE_MISSING")) {
    throw new Error("the profile service stopped refusing a save that carries a dependent privilege alone");
  }
  // The keys the walk ticks, each still the catalogue row or seeded profile the scenario reads it as.
  const ids = {};
  for (const name of ["BOX", "DEPENDENT", "PREREQUISITE", "IMPLIER", "IMPLIED", "BUILTIN", "DEFAULT", "SEALED"]) {
    const declared = new RegExp(`const ${name} = "([^"]+)"`).exec(writeWitness);
    if (!declared) throw new Error(`the write witness no longer declares ${name}`);
    ids[name] = declared[1];
  }
  for (const key of [ids.BOX, ids.DEPENDENT, ids.PREREQUISITE, ids.IMPLIER, ids.IMPLIED]) {
    if (!privilegesSource.includes(`"${key}"`)) throw new Error(`${key} is no longer a privilege catalogue key`);
  }
  const edge = new RegExp(
    `"${ids.DEPENDENT}",[\\s\\S]{0,240}?requires=\\("${ids.PREREQUISITE}",\\)`,
  );
  if (!edge.test(privilegesLines)) {
    throw new Error(`p.69's edge no longer runs from ${ids.DEPENDENT} to ${ids.PREREQUISITE}`);
  }
  for (const id of [ids.BUILTIN, ids.DEFAULT]) {
    if (!profilesSource.includes(`"${id}"`)) throw new Error(`${id} is no longer a seeded profile row`);
  }
  const fixtures = readFileSync(join(repoRoot, "src", "construction_pm", "preview", "fixtures.py"), "utf8");
  if (!fixtures.includes(`"${ids.SEALED}"`)) {
    throw new Error(`${ids.SEALED} is no longer the sealed reference project the dialog opens on`);
  }
  // Negative control: a key measured off the catalogue (row 92's probe was answered PRIVILEGE_NOT_IN_CATALOGUE
  // for exactly this one) must be refused by this same guard rather than pass through it.
  if (privilegesSource.includes('"project.edit_project"')) {
    throw new Error("project.edit_project joined the catalogue, so the control key below proves nothing");
  }
  const drifted = writeWitness.replace(
    `const PREREQUISITE = "${ids.PREREQUISITE}"`,
    'const PREREQUISITE = "project.edit_project"',
  );
  if (drifted === writeWitness) throw new Error("the prerequisite mutation control no longer matches the driver");
  const driftedKey = /const PREREQUISITE = "([^"]+)"/.exec(drifted)[1];
  if (privilegesSource.includes(`"${driftedKey}"`)) {
    throw new Error("the key guard does not notice a driver pointed at a catalogue key that does not exist");
  }
});

/**
 * CB-62b's CI witness (Actions run 51179823034) died at toolbar-rails-v26.mjs:650 with
 * "ReferenceError: painted is not defined". The harness wrote
 * `page.evaluate(`... [data-tool-family]').length === painted`)` where `painted` is a Node-side const, so the
 * identifier reached the browser uninterpolated: the assert never measured the rail, and the whole leg went red.
 * `node --check` parses that template as valid text, the unit suites never load the harness, and the driver
 * cannot see either side of the boundary, so nothing but a scan could have caught it.
 *
 * The rule is deliberately narrow, because the general version of it is unanswerable: a page script legitimately
 * contains thousands of identifiers that are not Node-side. It fires only on a const whose value exists solely in
 * the Node process - one read from `.length` or built by arithmetic, with no string in its initializer - that a
 * page script then *compares* without an interpolation hole, and it lets the script off when the script declares
 * that name itself.
 */
const PAGE_SCRIPT_KEYS = [
  /\.(?:evaluate|evaluateAsync|waitFor|waitForFunction)\(\s*`/g,
  // the four harnesses that wrap the call still hand the template to the browser
  /pageEval\(\s*[A-Za-z_$][\w$]*\s*,\s*`/g,
];

function pageScripts(source) {
  const out = [];
  for (const re of PAGE_SCRIPT_KEYS) {
    re.lastIndex = 0;
    let hit;
    while ((hit = re.exec(source))) {
      const read = readTemplateLiteral(source, hit.index + hit[0].length);
      if (read.text === null) continue;
      out.push({ start: hit.index + hit[0].length - 1, end: read.end, text: read.text,
        line: source.slice(0, hit.index).split("\n").length });
      re.lastIndex = read.end + 1;
    }
  }
  return out;
}

function nodeSideCounts(source, scripts) {
  const names = new Set();
  const decl = /^[ \t]*(?:const|let)[ \t]+([A-Za-z_$][\w$]*)[ \t]*=[ \t]*([^;\n]*)/gm;
  let hit;
  while ((hit = decl.exec(source))) {
    if (scripts.some((script) => hit.index > script.start && hit.index < script.end)) continue;
    const init = hit[2];
    if (/["'`]/.test(init)) continue; // a selector or a message is not a count
    if (!/\.\s*length\b/.test(init) && !/[A-Za-z_$0-9]\s*[-+*]\s*[A-Za-z_$0-9]/.test(init)) continue;
    names.add(hit[1]);
  }
  return names;
}

function leakedNodeCounts(source) {
  const scripts = pageScripts(source);
  const names = nodeSideCounts(source, scripts);
  const found = [];
  const compared = new Map();
  for (const script of scripts) {
    const declared = new Set();
    for (const d of script.text.matchAll(/(?:const|let|var)\s+([A-Za-z_$][\w$]*)/g)) declared.add(d[1]);
    for (const name of names) {
      if (declared.has(name)) continue; // the page script holds its own value under that name
      if (script.text.includes("${" + name)) continue; // interpolated, so the browser receives the number
      if (!script.text.includes(name)) continue;
      let cmp = compared.get(name);
      if (!cmp) {
        // Only a bare identifier crosses the process boundary: `lineRect.right <= bodyRect.right`
        // is the DOM's own `right`, and the old `\\b` treated a property read as a reference to a
        // Node-side const of the same name.
        cmp = new RegExp(`(?:===|!==|==|!=|<=|>=|<|>)[ \\t]*${name}\\b|(?:^|[^.\\w$])${name}[ \\t]*(?:===|!==|==|!=|<=|>=)`);
        compared.set(name, cmp);
      }
      if (cmp.test(script.text)) found.push({ name, line: script.line });
    }
  }
  return found;
}

test("no witness harness compares a Node-side count inside a page script", () => {
  const offenders = [];
  for (const [name, source] of harnessSources()) {
    offenders.push(...leakedNodeCounts(source).map((h) => `${name}:${h.line} ${h.name}`));
  }
  if (offenders.length !== 0) {
    throw new Error(`page script compares a Node-side const the browser never receives: ${offenders.join(", ")}`);
  }
});

test("the leaked-const scan reads the shape it was written for", () => {
  const broken = "const painted = FAMILIES.length - HIDDEN.length;\n"
    + "assert(await page.evaluate(`document.querySelectorAll('[data-tool-rail]').length === painted`), \"x\");\n";
  const fixed = broken.replace("=== painted`", "=== ${painted}`");
  if (leakedNodeCounts(broken).length !== 1) throw new Error("the uninterpolated shape must be found");
  if (leakedNodeCounts(fixed).length !== 0) throw new Error("the interpolated shape must read clean");
  // A page script that declares the name itself is the browser's business, not a leak.
  const shadowed = "const painted = FAMILIES.length;\n"
    + "await page.evaluate(`(() => { const painted = 2; return painted === 1; })()`);\n";
  if (leakedNodeCounts(shadowed).length !== 0) throw new Error("a page-side const of the same name must stay clean");
  // A selector string built with arithmetic reads as numeric to a careless initializer test.
  const selector = "const row = `[data-tool-family=\"${family}\"] .cp-tool-customize-check`;\n"
    + "await page.evaluate(`document.querySelector(row) === null`);\n";
  if (leakedNodeCounts(selector).length !== 0) throw new Error("an interpolated selector must not be scored");
  // The template can close on a later line; the region still has to be judged.
  const multi = "const want = rows.length;\nawait page.evaluate(`\n  (() => document.querySelectorAll('[data-x]').length === want)()\n`);\n";
  if (leakedNodeCounts(multi).length !== 1) throw new Error("a multi-line page script must be scanned too");
  // The shape the rule must *not* read: a page script that compares a DOM property whose name
  // happens to be a Node-side const. The name never crosses the boundary, so nothing is uninterpolated.
  const property = "const right = ROWS.length - HIDDEN.length;\n"
    + "await page.evaluate(`(() => lineRect.right <= bodyRect.right + 2)()`);\n";
  if (leakedNodeCounts(property).length !== 0) throw new Error("a rect.right read is not a leak");
  const bareName = property.replace("lineRect.right <= ", "right <= ");
  if (leakedNodeCounts(bareName).length !== 1) throw new Error("the same name compared bare must still be found");
  // Self-check against the file that shipped the bug.
  const rails = readFileSync(join(webRoot, "e2e", "toolbar-rails-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  if (!rails.includes("length === ${painted}")) throw new Error("the Reset All assert no longer interpolates its count");
  if (leakedNodeCounts(rails).length !== 0) throw new Error("the shipped rails harness must read clean");
});

/* ------------------------------------------------------------------ *
 * Row 93 - the Users window's assignment surface: Add, the Global Profile select, the Project Access
 * Assign panel and its Remove buttons, walked in Chromium by `e2e/users-profile-assign-v26.mjs` and driven one
 * layer lower by `tests/test_users_profile_assign_v26.py`. The same four things can move underneath those two
 * files without a red check, and here they matter more than in row 92 because the browser half depends on
 * notices written as prose: the attributes the driver selects, the codes it compares, the sentences it matches,
 * and the two structural facts the row books as findings - that the panel arms a project profile by itself, and
 * that the tab's element rows come back ordered by obs_id rather than in assignment order.
 * ------------------------------------------------------------------ */

const assignWitnessPath = join(webRoot, "e2e", "users-profile-assign-v26.mjs");
const assignWitness = readFileSync(assignWitnessPath, "utf8");
const assignPythonPath = join(repoRoot, "tests", "test_users_profile_assign_v26.py");
const assignPython = readFileSync(assignPythonPath, "utf8");
const userDirectoryPath = join(repoRoot, "src", "construction_pm", "user_directory.py");
const userDirectorySource = readFileSync(userDirectoryPath, "utf8");

/** Row 93 states a refusal three ways: `body["code"] == X`, an `_error(x) == {"code": X, ...}` literal, and
 *  the driver's `answer.code === X`. The shared row-92 helper covers two of them and this one the third. */
function assignedCodes(...sources) {
  const shapes = [
    /\["code"\]\s*==\s*"([A-Z][A-Z0-9_]+)"/g,
    /"code":\s*"([A-Z][A-Z0-9_]+)"/g,
    /\bcode\s*===\s*"([A-Z][A-Z0-9_]+)"/g,
  ];
  const found = new Set();
  for (const source of sources) {
    for (const shape of shapes) for (const match of source.matchAll(shape)) found.add(match[1]);
  }
  return [...found].sort();
}

test("row 93's assign witness only selects attributes the served Users tab assigns", () => {
  const used = witnessAttributes(assignWitness);
  if (used.length < 14) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} assign-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/users-profile-assign-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // The shapes that make this an assignment surface. Lose one and a scenario silently asserts nothing.
  for (const attr of ["admin-user-list", "admin-user-form", "admin-access-assign-panel",
    "admin-access-element", "admin-access-remove", "admin-access-summary", "admin-user-delete"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the assign witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // Negative control, run against the real text in memory: the scan must notice a selector the tab has never
  // defined, or the parity above is a list that can never fail.
  const mutated = assignWitness.replace('"[data-admin-access-assign]"', '"[data-admin-access-grant]"');
  if (mutated === assignWitness) throw new Error("the assign-button mutation control no longer matches the driver");
  const invented = witnessAttributes(mutated)
    .some((item) => item.attr === "admin-access-grant" && !deleteLiveAttrs.has(item.attr));
  if (!invented) throw new Error("the attribute scan does not notice a selector the tab has never defined");
});

test("row 93's instruments compare only codes the shipped directory services still publish", () => {
  const corpus = [
    profilesSource,
    userDirectorySource,
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8"),
  ].join("\n");
  const codes = assignedCodes(assignWitness, assignPython);
  if (codes.length < 6) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the row-93 instruments compare codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in security_profiles.py, user_directory.py, administration_api.py)",
    );
  }
  // Each of these carries a booked finding or limit of the row, not an incidental assertion.
  for (const must of ["SUPERUSER_PROFILE_REQUIRES_OWNER", "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED",
    "PROFILE_SCOPE_MISMATCH", "OBS_ELEMENT_NOT_FOUND", "USER_RESOURCE_NODES_LIMIT", "USER_NOT_FOUND"]) {
    if (!codes.includes(must)) throw new Error(`row 93 stopped asserting ${must}, which its limits depend on`);
  }
});

test("the sentences and selects row 93's driver depends on are still the Users tab's own", () => {
  // Each entry is the sentence the tab prints and the words the walk waits for. A reworded notice fails a
  // scenario inside headless Chrome; failing here is the whole reason this file exists.
  const pins = [
    ["Project profile assigned to the OBS element (p. 77).", "Project profile assigned"],
    ["Project access for that OBS element was removed (p. 75).", "was removed"],
    ["No project access row is assigned (p. 78).", "p. 78"],
    ["Only an Admin Superuser can apply the Admin Superuser profile (p. 60).", "Only an Admin Superuser can apply"],
    ["Select up to five resource nodes for this user (p. 59).", "up to five resource nodes"],
    ["Assign this OBS element with the selected profile (p. 59, step 5).", "p. 59, step 5"],
    ["A login name is 1-255 characters and cannot contain spaces (p. 59).", "login name is 1-255 characters"],
    ["The two passwords do not match (p. 73).", "do not match"],
  ];
  for (const [sentence, stem] of pins) {
    if (!adminPanelSource.includes(sentence)) {
      throw new Error(`the Users tab no longer prints ${JSON.stringify(sentence)}`);
    }
    if (!assignWitness.includes(stem)) {
      throw new Error(`the assign witness no longer matches ${JSON.stringify(stem)}, so the pin is decorative`);
    }
  }
  // The two selects the walk drives by name, and the field lengths the client refuses inside them.
  for (const select of ["admin-project-access-profile", "admin-user-profile", "admin-user-nodes",
    "admin-user-resource-mode"]) {
    if (!adminPanelSource.includes(`name="${select}"`)) {
      throw new Error(`the Users tab no longer renders a control named ${select}`);
    }
    if (!assignWitness.includes(select)) {
      throw new Error(`the assign witness stopped driving ${select}, which the pin above cannot see for it`);
    }
  }
  const login = /name="admin-user-login"[^>]*maxlength="(\d+)"/.exec(adminPanelSource.replace(/\r\n/g, "\n"));
  if (!login) throw new Error("the login field no longer declares its own maxlength");
  if (login[1] !== "255") throw new Error(`the login cap moved to ${login[1]}, which row 93 books as client-only`);
  if (!assignWitness.includes("admin-user-login")) {
    throw new Error("the assign witness no longer types the login field this cap belongs to");
  }
  // The element name scenario 05 reads off the painted row, still the seeded element's own words.
  const elementName = /ELEMENT_NAME = "([^"]+)"/.exec(assignPython);
  if (!elementName) throw new Error("the python witness no longer names the seeded element it asserts");
  if (!assignWitness.includes(elementName[1])) {
    throw new Error("the assign witness stopped matching the element name the python half booked");
  }
});

test("row 93's two measured findings still belong to the sources that decide them", () => {
  // Finding one: the Assign panel is armed before the operator names a profile. workspace-administration.ts
  // fills assignProfileId from the default project profile when the access read resolves, so scenario 04 reads
  // one selected option and 24 clickable elements. Remove the fill and the walk's opening claim is a lie.
  const fill = /if \(!state\.assignProfileId\) \{[\s\S]{0,220}?\bprofileId\b/.exec(adminPanelSource.replace(/\r\n/g, "\n"));
  if (!fill) throw new Error("the Assign panel no longer arms a project profile by itself");
  if (!/isDefault/.test(fill[0])) {
    throw new Error("the pre-selected profile is no longer the default one, so scenario 04 measures a different rule");
  }
  // Finding two: element rows come back ordered by obs_id, not in assignment order, which is why the panel
  // paints CONST before ENG although ENG was assigned first (scenario 06).
  if (!/ORDER BY obs_id/.test(profilesSource)) {
    throw new Error("the assignment query no longer orders by obs_id, so row 93's alphabetical finding is stale");
  }
  if (!assignPython.includes("ORDER BY obs_id") && !assignPython.includes("alphabetical")) {
    throw new Error("the python witness stopped naming the order its row assertions depend on");
  }
  // The ids the whole row is keyed on, each still the built-in or seeded row the instruments read it as.
  const ids = {};
  for (const name of ["SUPERUSER", "PROJECT_READ_ONLY", "GLOBAL_DEFAULT", "ENG", "CONST", "SEALED"]) {
    const declared = new RegExp(`const ${name} = "([^"]+)"`).exec(assignWitness);
    if (!declared) throw new Error(`the assign witness no longer declares ${name}`);
    ids[name] = declared[1];
  }
  for (const name of ["PROJECT_SUPERUSER", "PORTFOLIO", "PROJECT"]) {
    const declared = new RegExp(`^${name} = "([^"]+)"`, "m").exec(assignPython);
    if (!declared) throw new Error(`the python witness no longer declares ${name}`);
    ids[name] = declared[1];
  }
  if (ids.SEALED !== ids.PROJECT) throw new Error("the two instruments open different projects");
  if (!profilesSource.includes(`SUPERUSER_GLOBAL_PROFILE_ID = "${ids.SUPERUSER}"`)) {
    throw new Error(`${ids.SUPERUSER} is no longer the built-in Admin Superuser profile the guard matches`);
  }
  if (!profilesSource.includes(`"${ids.PROJECT_SUPERUSER}"`)) {
    throw new Error(`${ids.PROJECT_SUPERUSER} left the seeded profiles, so D-48 has nothing to decide`);
  }
  if (!profilesSource.includes(`"${ids.PORTFOLIO}"`)) {
    throw new Error(`${ids.PORTFOLIO} is no longer a seeded profile, so the scope-mismatch leg proves nothing`);
  }
  // The 24 elements the Assign panel lists are not written anywhere in the sources as text: they arrive with
  // the gzipped reference bundle. Both instruments count them, so the bundle is decompressed and read here.
  const bundle = gunzipSync(
    readFileSync(join(repoRoot, "src", "construction_pm", "importing", "data", "cubi_reference_projects.v1.json.gz")),
  ).toString("utf8");
  const seededElements = new Set(bundle.match(/CUBI-REF-00[0-9]-OBS-[A-Z]+/g) ?? []);
  if (seededElements.size !== 24) {
    throw new Error(`the reference bundle now carries ${seededElements.size} OBS elements, not the 24 both instruments count`);
  }
  for (const element of [ids.ENG, ids.CONST]) {
    if (!seededElements.has(element)) throw new Error(`${element} is no longer a seeded OBS element`);
  }
  // The cap scenario 09 types past, published by the directory rather than by the page.
  if (!userDirectorySource.includes("RESOURCE_NODE_MAX = 5")) {
    throw new Error("the served five-node cap is no longer five, which scenario 09's refusal asserts");
  }
  // Negative control: a driver pointed at an element the seed never had must fail here, not in CI.
  const drifted = assignWitness.replace(`const ENG = "${ids.ENG}"`, 'const ENG = "CUBI-REF-999-OBS-NOPE"');
  if (drifted === assignWitness) throw new Error("the element mutation control no longer matches the driver");
  const driftedId = /const ENG = "([^"]+)"/.exec(drifted)[1];
  if (seededElements.has(driftedId)) {
    throw new Error("the element guard does not notice a driver pointed at an element the seed does not have");
  }
});


/* ------------------------------------------------------------------ *
 * Row 94 - the Users window's Edit half: one Save that can become three writes (account, modules, profile), the
 * Password button behind its own route, and the Delete that empties the directory. Walked in Chromium by
 * `e2e/users-edit-save-v26.mjs` and driven one layer lower by `tests/test_users_edit_save_v26.py`. What makes
 * this row different from row 93 is that its evidence is a count - which halves a given Save reached - so the
 * guards below pin the seam that count is read off (the wire), the codes both instruments compare, the
 * sentences the walk waits for, and the four asymmetries the row books as findings.
 * ------------------------------------------------------------------ */

const editWitnessPath = join(webRoot, "e2e", "users-edit-save-v26.mjs");
const editWitness = readFileSync(editWitnessPath, "utf8");
const editPythonPath = join(repoRoot, "tests", "test_users_edit_save_v26.py");
const editPython = readFileSync(editPythonPath, "utf8");
const applicationSourcePath = join(repoRoot, "src", "construction_pm", "administration_application.py");
const applicationSource = readFileSync(applicationSourcePath, "utf8");

/** The three shapes row 94 states a refusal in: a literal in the driver, one in the python dict, one compared. */
function editCodes(...sources) {
  const shapes = [
    /\["code"\]\s*==\s*"([A-Z][A-Z0-9_]+)"/g,
    /"code":\s*"([A-Z][A-Z0-9_]+)"/g,
    /\bcode\s*===\s*"([A-Z][A-Z0-9_]+)"/g,
  ];
  const found = new Set();
  for (const source of sources) {
    for (const shape of shapes) for (const match of source.matchAll(shape)) found.add(match[1]);
  }
  return [...found].sort();
}

test("row 94's edit witness only selects attributes the served Users tab paints", () => {
  const used = witnessAttributes(editWitness);
  if (used.length < 14) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} edit-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/users-edit-save-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // The shapes that make this an Edit half. Lose one and the scenario that reads it asserts nothing at all.
  for (const attr of ["admin-user-form", "admin-user-list", "admin-user", "admin-user-meta",
    "admin-user-delete", "admin-user-password", "admin-user-module", "admin-user-count",
    "admin-resource-count", "admin-user-protected", "admin-notice"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the edit witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // Negative control: the scan has to notice a stamp the tab never renders.
  const mutated = editWitness.replace('"[data-admin-user-meta]"', '"[data-admin-user-stamp]"');
  if (mutated === editWitness) throw new Error("the meta-stamp mutation control no longer matches the driver");
  const invented = witnessAttributes(mutated)
    .some((item) => item.attr === "admin-user-stamp" && !deleteLiveAttrs.has(item.attr));
  if (!invented) throw new Error("the attribute scan does not notice a selector the tab has never defined");
});

test("row 94's instruments compare only codes the shipped directory services still publish", () => {
  const corpus = [
    profilesSource,
    userDirectorySource,
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8"),
    applicationSource,
  ].join("\n");
  const codes = editCodes(editWitness, editPython);
  if (codes.length < 8) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the row-94 instruments compare codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in security_profiles.py, user_directory.py, administration_api.py, administration_application.py)",
    );
  }
  // Each of these is a half of the Save, a booked finding, or the route layer beneath the panel's own guard.
  for (const must of ["USER_NO_UPDATES", "USER_REVISION_CONFLICT", "USER_RESOURCE_NODES_LIMIT",
    "SUPERUSER_PROFILE_REQUIRES_OWNER", "MODULE_UNKNOWN", "USER_PASSWORD_REJECTED",
    "USER_PASSWORD_CONFIRM_MISMATCH", "USER_EMAIL_TAKEN", "USER_NOT_FOUND"]) {
    if (!codes.includes(must)) throw new Error(`row 94 stopped asserting ${must}, which its halves depend on`);
  }
});

test("the sentences and fields row 94's driver depends on are still the Users tab's own", () => {
  const pins = [
    ["User saved.", "User saved"],
    ["Account saved, but ", "Account saved, but"],
    ["Someone saved this account first; the list was reloaded.", "saved this account first"],
    ["The two passwords do not match (p. 73).", "do not match"],
    ["Password changed.", "Password changed"],
    ["Select up to five resource nodes for this user (p. 59).", "up to five resource nodes"],
    ["nodes (p. 59: select up to five resource nodes).", "/ 5"],
    ["User ${result.data.loginName} removed.", "removed"],
  ];
  for (const [sentence, stem] of pins) {
    if (!adminPanelSource.includes(sentence)) {
      throw new Error(`the Users tab no longer prints ${JSON.stringify(sentence)}`);
    }
    if (!editWitness.includes(stem)) {
      throw new Error(`the edit witness no longer matches ${JSON.stringify(stem)}, so the pin is decorative`);
    }
  }
  // Every control the walk types into, selects on, or reads back - each still rendered by the Edit half.
  for (const field of ["admin-user-login", "admin-user-name", "admin-user-phone", "admin-user-email",
    "admin-user-state", "admin-user-profile", "admin-user-nodes", "admin-user-resource-mode",
    "admin-user-password", "admin-user-password-confirm"]) {
    if (!adminPanelSource.includes(`name="${field}"`)) {
      throw new Error(`the Users tab no longer renders a control named ${field}`);
    }
    if (!editWitness.includes(field)) {
      throw new Error(`the edit witness stopped driving ${field}, which the pin above cannot see for it`);
    }
  }
  // The login lock (p. 59) is a rendered attribute, not a rule the harness assumes.
  const readonly = /name="admin-user-login"[^>]*\$\{([^}]*)\}\s*readonly/.exec(adminPanelSource.replace(/\r\n/g, "\n"))
    ?? /name="admin-user-login"[^>]*readonly/.exec(adminPanelSource.replace(/\r\n/g, "\n"));
  if (!readonly) throw new Error("the login field is no longer rendered readonly in the Edit half");
  if (!editWitness.includes("loginReadonly")) {
    throw new Error("the edit witness stopped reading the readonly attribute it claims to prove");
  }
});

// CB-66: a navigation to the guarded route is only a wait if something can satisfy it.
test("no witness harness waits on the guarded /app route before it authenticates", () => {
  // `Page.navigate` resolves by waiting for `location.href` to start with the URL it was handed, defaulting
  // that expectation to its own first argument (apps/web/e2e/preview-e2e.mjs:2229-2232 on this head). The preview guards
  // `/app` with a redirect to the sign-in page, so a navigation there before a session exists waits for a
  // route the browser was bounced off. `edit-replace-v26.mjs` did exactly that and witnessed nothing:
  // Actions run 51301455792 on 4ad3dc99a answered `/preview/health`, logged "GET /app?view=live 302" then
  // "GET /login?next=%2Fapp%3Fview%3Dlive 200", and its artifact carried one scenario,
  // `edit-replace-aborted / WAIT_TIMEOUT: first load document`, with zero screenshots.
  //
  // Three shapes are legitimate and the scan allows all three, because the repository already ships them.
  // A pre-login load can be opportunistic - `edit-find-v26.mjs:515` takes `.catch(() => {})` because the
  // redirect is expected and the login on the next line establishes the session. It can state the bounce as
  // its own expectation - `workspace-shell-v26.mjs:149` passes `${baseUrl}/login` as the expectedUrl to prove
  // an unauthenticated deep link is refused. Or authentication can come from a helper - `main()` in
  // `launcher-open-recovery-v26.mjs` calls `enterLauncher(page)`, which signs in at :139, before it reloads
  // `/app` at :312; the scan therefore resolves the helpers called ahead of each navigation and accepts a
  // boot whose session is established one function away. What no harness may do is wait on `/app` with no
  // session in reach and no escape on the call.
  const NAV = /page\.navigate\(\s*[^;]*?\)\s*;/g;
  const CALL = /await\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(/g;
  // Scan code, not prose. The CB-66 comment in the repaired harness quotes the very navigation this guard
  // refuses, and a scan that reads commentary would take the quotation for the boot. Whole-line comments are
  // what these files use for narration, and dropping them by line - rather than by `//` - leaves a URL that
  // sits inside a string literal alone.
  const code = (source) => source.split("\n").filter((line) => !line.trim().startsWith("//")).join("\n");
  const signsIn = (source, name) => {
    const stripped = code(source);
    const at = stripped.search(new RegExp("function\\s+" + name + "\\s*\\("));
    if (at < 0) return false;
    return /\/preview\/login|\/login\?/.test(stripped.slice(at, at + 2000));
  };

  const offenders = [];
  for (const full of walk(join(webRoot, "e2e"))) {
    if (!full.endsWith("-v26.mjs")) continue;
    const source = readFileSync(full, "utf8");
    const at = code(source).indexOf("async function main(");
    if (at < 0) continue;
    const boot = code(source).slice(at);
    for (const match of boot.matchAll(NAV)) {
      const call = match[0];
      if (!call.includes("${baseUrl}/app")) continue;
      if (call.includes("/login") || call.includes(".catch(")) continue;
      const before = boot.slice(0, match.index);
      const authenticated = /\blogin[A-Za-z]*\s*\(|\/preview\/login/.test(before)
        || [...before.matchAll(CALL)].some((entry) => signsIn(source, entry[1]));
      if (authenticated) continue;
      offenders.push(relative(webRoot, full).replace(/\\/g, "/") + " -> " + call.replace(/\s+/g, " ").slice(0, 72));
    }
  }
  if (offenders.length) {
    throw new Error("these harnesses wait on /app with no session and no escape: " + offenders.join("; "));
  }

  // Negative control, the shape this suite refuses to be without. Two of them: the broken boot must be
  // caught, and the opportunistic escape must be what saves a harness that keeps the navigation - if the
  // scan passed both mutations, the empty offender list above would be vacuous.
  const repaired = readFileSync(join(webRoot, "e2e", "edit-replace-v26.mjs"), "utf8");
  // Anchored on the statement, not on a line ending: this checkout stores the harness with CRLF, and a
  // control that silently matches nothing is a control that passes.
  const ANCHOR = "await loginAsPlanner(page);";
  if (repaired.split(ANCHOR).length !== 2) {
    throw new Error("the boot no longer calls loginAsPlanner from exactly one place in main, so the "
      + "mutation target moved");
  }
  const reintroduced = repaired.replace(
    ANCHOR,
    'await page.navigate(`${baseUrl}/app?view=live`, null, "first load");\n    ' + ANCHOR,
  );
  if (reintroduced === repaired) {
    throw new Error("the CB-66 boot fix no longer has the shape the control mutates");
  }

  const runs = (source) => {
    const stripped = code(source);
    const boot = stripped.slice(stripped.indexOf("async function main("));
    for (const match of boot.matchAll(NAV)) {
      const call = match[0];
      if (!call.includes("${baseUrl}/app")) continue;
      if (call.includes("/login") || call.includes(".catch(")) continue;
      const before = boot.slice(0, match.index);
      if (/\blogin[A-Za-z]*\s*\(|\/preview\/login/.test(before)) continue;
      return true;
    }
    return false;
  };
  if (!runs(reintroduced)) {
    throw new Error("the pre-login /app wait slips past the scan, so the guard is decorative");
  }
  if (runs(reintroduced.replace('`, null, "first load");', '`, null, "first load").catch(() => {});'))) {
    throw new Error("the scan ignores the opportunistic escape, so it cannot tell a boot from a probe");
  }
});

test("row 94's four measured findings still belong to the sources that decide them", () => {
  const panel = adminPanelSource.replace(/\r\n/g, "\n");
  const directory = userDirectorySource.replace(/\r\n/g, "\n");
  // Finding one: a Save sends the account object whatever the draft holds, so an untouched Save still writes
  // it - and still costs a revision (scenarios 02/03).
  if (!/await updateUser\(\s*transport,\s*context,\s*draft,?\s*\)/.test(panel)) {
    throw new Error("the Save path no longer sends the whole account draft, which scenarios 02 and 03 count");
  }
  // Finding two: expected_revision is optional, so the panel's guard protects a row only against writers that
  // agree to name one (test_a_writer_that_declines_to_name_a_revision_overwrites_the_row).
  if (!/if expected_revision is not None and current and revision != expected_revision/.test(directory)) {
    throw new Error("the revision guard is no longer conditional, so the unnamed-writer finding is stale");
  }
  // Finding three: the identity UPDATE is issued before the guarded extras write, which is why a refused Save
  // keeps its new name (the python leg and scenario 07 both read this ordering).
  const identity = directory.indexOf("self.store.update_account(actor.tenant_id, user_id, account_fields)");
  const extras = directory.indexOf("expected_revision=expected_revision,");
  if (identity < 0 || extras < 0) {
    throw new Error("the account/extras ordering the row books is no longer readable in update()");
  }
  if (identity > extras) {
    throw new Error("the extras write now precedes the identity write, so the partial-write finding is stale");
  }
  if (!editPython.includes("personal_name=\"Row 94 second writer\"") || !editPython.includes("row[\"revision\"] == 2")) {
    throw new Error("the python witness stopped booking the half that lands on a revision conflict");
  }
  if (!editWitness.includes("typedValueKept") || !editWitness.includes("otherWriterLost")) {
    throw new Error("the edit witness stopped naming the conflict half it proves from the browser");
  }
  // Finding four: the p. 60 guard splits one Save, and the panel reports the refused code inside the ok
  // sentence it paints for the half that landed.
  if (!/partial\.push\(profile\.error\.code\)/.test(panel)) {
    throw new Error("the profile refusal is no longer collected into the partial sentence scenario 06 reads");
  }
  // The seam the counts are read off: a wire capture that excludes the harness's own tagged probes. If either
  // half of that disappears, every "exactly one write" claim in the row silently asserts nothing.
  if (!editWitness.includes("netWrites.push")) {
    throw new Error("the edit witness no longer counts writes off the wire");
  }
  if (!editWitness.includes("x-cubi-witness")) {
    throw new Error("the edit witness no longer tags its own probes, so its write counts include the harness");
  }
  if (!editWitness.includes("return netSince(since).filter")) {
    throw new Error("wroteTo no longer reads the wire capture, which every half-count in row 94 depends on");
  }
  // The delete leg's claim is an absence - p. 76's "Click Yes" never arrives - and an absence needs a listener.
  if (!editWitness.includes("Page.javascriptDialogOpening") || !editWitness.includes("await page.cdp.send(\"Page.enable\", {})")) {
    throw new Error("the edit witness stopped listening for the confirmation dialog p. 76 step 3 promises");
  }
  if (!editWitness.includes("assert(dialogs.length === 0")) {
    throw new Error("the delete leg no longer reads the dialog capture it books the missing Yes step from");
  }
  // The ids both instruments key on, each still the built-in row the sources publish it as.
  const ids = {};
  for (const name of ["SUPERUSER", "SUPERUSER_CODE", "GLOBAL_DEFAULT", "OTHER_GLOBAL", "SEALED"]) {
    const declared = new RegExp(`const ${name} = "([^"]+)"`).exec(editWitness);
    if (!declared) throw new Error(`the edit witness no longer declares ${name}`);
    ids[name] = declared[1];
  }
  for (const name of ["SUPERUSER", "GLOBAL_DEFAULT", "PORTFOLIO", "RESOURCE_MANAGER"]) {
    const declared = new RegExp(`^${name} = "([^"]+)"`, "m").exec(editPython);
    if (!declared) throw new Error(`the python witness no longer declares ${name}`);
    if (name !== "PORTFOLIO" && ids[name] && ids[name] !== declared[1]) {
      throw new Error(`${name} differs between the two instruments: ${ids[name]} vs ${declared[1]}`);
    }
  }
  if (ids.SEALED !== "preview-rps-01") {
    throw new Error(`the edit witness opens ${ids.SEALED}, not the sealed project this line witnesses`);
  }
  if (!profilesSource.includes(`"${ids.SUPERUSER}"`)) {
    throw new Error(`${ids.SUPERUSER} is no longer the built-in Admin Superuser profile the guard matches`);
  }
  if (!profilesSource.includes(`"${ids.OTHER_GLOBAL}"`)) {
    throw new Error(`${ids.OTHER_GLOBAL} left the seeded profiles, so scenario 05's switch proves nothing`);
  }
  if (!profilesSource.includes(`"${ids.GLOBAL_DEFAULT}"`)) {
    throw new Error(`${ids.GLOBAL_DEFAULT} is no longer a seeded profile, so the fresh-account claim is stale`);
  }
  // The cap both halves cite, published by the directory rather than assumed from p. 59.
  if (!directory.includes("RESOURCE_NODE_MAX = 5")) {
    throw new Error("the served five-node cap is no longer five, which scenario 09's refusal asserts");
  }
  // Negative control: a driver pointed at a profile id the seed never had must fail here, not in CI.
  const drifted = editWitness.replace(`const OTHER_GLOBAL = "${ids.OTHER_GLOBAL}"`, 'const OTHER_GLOBAL = "sp-nope-94"');
  if (drifted === editWitness) throw new Error("the profile mutation control no longer matches the driver");
  if (profilesSource.includes('"sp-nope-94"')) {
    throw new Error("the profile guard does not notice a driver pointed at a profile the seed does not have");
  }
});

/* ------------------------------------------------------------------ *
 * Row 95 - the Admin Categories dialog of G57530-01 §5 (printed pp. 43-51): the
 * ten-tab strip, the value form, Shift Up/Down and Shift Right/Left, the notebook
 * view columns, the WBS rename that is really a preferences write, and the two
 * deletes that p. 49 and p. 51 say must stop and ask. Walked in Chromium by
 * `e2e/admin-categories-v26.mjs` and one layer lower by
 * `tests/test_admin_categories_v26_wire.py`. The row's claims are of three kinds -
 * a selector the painted grid owns, a sentence the walk waits for, and a code the
 * route answers with - so the four guards below pin one seam of each kind plus the
 * asymmetries the row books as findings. A drift in any of them turns the browser
 * walk into a test of nothing, which is the failure this file exists to catch.
 * ------------------------------------------------------------------ */

const categoryWitnessPath = join(webRoot, "e2e", "admin-categories-v26.mjs");
const categoryWitness = readFileSync(categoryWitnessPath, "utf8");
const categoryWirePath = join(repoRoot, "tests", "test_admin_categories_v26_wire.py");
const categoryWire = readFileSync(categoryWirePath, "utf8");
const persistencePath = join(repoRoot, "src", "construction_pm", "administration_persistence.py");
const persistenceSource = readFileSync(persistencePath, "utf8").replace(/\r\n/g, "\n");
const routesPath = join(repoRoot, "src", "construction_pm", "http", "project_lifecycle_routes.py");
const routesSource = readFileSync(routesPath, "utf8").replace(/\r\n/g, "\n");
const shellSource = readFileSync(join(webRoot, "src", "main.ts"), "utf8");
const transportSource = readFileSync(join(webRoot, "src", "client.ts"), "utf8");

/** Every ADMIN-shaped code either instrument names inside a double-quoted string. */
function categoryCodes(...sources) {
  const found = new Set();
  for (const source of sources) {
    for (const match of source.matchAll(/"((?:INVALID_)?ADMIN[A-Z0-9_]*)"/g)) found.add(match[1]);
  }
  return [...found].sort();
}

test("row 95's categories witness only selects attributes the served dialog paints", () => {
  const used = witnessAttributes(categoryWitness);
  if (used.length < 14) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} categories-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/admin-categories-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // Each of these is a shape a scenario reads rather than clicks. Lose one and that
  // scenario's assertion runs against `undefined` and still passes.
  for (const attr of ["admin-cat-tab", "admin-cat-row", "admin-cat-move", "admin-cat-edit",
    "admin-cat-delete", "admin-cat-attr", "admin-cat-confirm", "admin-cat-count", "admin-cat-entry",
    "admin-category-tabs", "admin-category-grid", "admin-category-empty", "admin-cat-form",
    "admin-wbs-form", "draft-attr", "admin-notice", "admin-body", "admin-tab"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the categories witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // Negative control: the scan has to notice a stamp the dialog never renders.
  const mutated = categoryWitness.replace('"[data-admin-cat-count]"', '"[data-admin-cat-tally]"');
  if (mutated === categoryWitness) throw new Error("the count-strip mutation control no longer matches the driver");
  const invented = witnessAttributes(mutated)
    .some((item) => item.attr === "admin-cat-tally" && !deleteLiveAttrs.has(item.attr));
  if (!invented) throw new Error("the attribute scan does not notice a selector the dialog has never defined");
});

test("row 95's instruments compare only codes the shipped administration services still publish", () => {
  const corpus = [
    persistenceSource,
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_api.py"), "utf8"),
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_application.py"), "utf8"),
    routesSource,
    adminPanelSource,
  ].join("\n");
  const codes = categoryCodes(categoryWitness, categoryWire);
  if (codes.length < 8) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(code));
  if (absent.length) {
    throw new Error(
      `the row-95 instruments compare codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in administration_persistence.py, administration_api.py, administration_application.py," +
        " project_lifecycle_routes.py, workspace-administration.ts)",
    );
  }
  // The refusal each half of the row turns on: the header key, the unnamed revision,
  // the two race answers, and the four move/hierarchy refusals p. 49 leans on.
  for (const must of ["ADMIN_IDEMPOTENCY_KEY_REQUIRED", "ADMIN_IDEMPOTENCY_KEY_REUSE",
    "ADMIN_REQUEST_INVALID", "INVALID_ADMIN_REVISION", "ADMIN_DICTIONARY_REVISION_CONFLICT",
    "ADMIN_DICTIONARY_NOT_FOUND", "ADMIN_DICTIONARY_NOT_HIERARCHICAL", "ADMIN_DICTIONARY_TOO_DEEP",
    "INVALID_ADMIN_MOVE_DIRECTION", "INVALID_ADMIN_DICTIONARY_CODE"]) {
    if (!codes.includes(must)) {
      throw new Error(`row 95 stopped asserting ${must}, which its register text and wire legs depend on`);
    }
  }
  // The codes travel to the browser inside the refusal sentence, not as an envelope
  // field, so a panel that stopped printing them would silently drop scenario 08.
  if (!categoryWitness.includes("waitNoticeWritten(page, \"error\", \"ADMIN_DICTIONARY_REVISION_CONFLICT\"")) {
    throw new Error("the categories witness no longer waits for the conflict code inside the painted sentence");
  }
});

test("the sentences and fields row 95's driver depends on are still the Categories tab's own", () => {
  const pins = [
    ["Category value saved.", "Category value saved"],
    ["Value moved ${moveDirection}.", "Value moved up"],
    ["Category value deleted.", "Category value deleted"],
    ["children removed", "children removed"],
    ["${say(`${label} detached`", "detached"],
    ["Notebook columns saved.", "Notebook columns saved"],
    ["WBS category renamed; its values keep their assignments.", "WBS category renamed"],
    ["The value was not saved", "The value was not saved"],
    ["deletes all its children and their assignments", "deletes all its children"],
    ["is still in use. The value is removed from the records that use it", "still in use"],
    ["This category has no values yet.", "no values yet"],
    ["Values keep their identity when they are renamed", "Values keep their identity"],
  ];
  for (const [sentence, stem] of pins) {
    if (!adminPanelSource.includes(sentence)) {
      throw new Error(`the Categories tab no longer prints ${JSON.stringify(sentence)}`);
    }
    if (!categoryWitness.includes(stem)) {
      throw new Error(`the categories witness no longer matches ${JSON.stringify(stem)}, so the pin is decorative`);
    }
  }
  // Every control the walk types into, ticks, or reads back - each still rendered by the dialog.
  for (const field of ["admin-cat-entry-id", "admin-cat-label", "admin-cat-search", "admin-wbs-name"]) {
    if (!adminPanelSource.includes(`name="${field}"`)) {
      throw new Error(`the Categories tab no longer renders a control named ${field}`);
    }
    if (!categoryWitness.includes(field)) {
      throw new Error(`the categories witness stopped driving ${field}, which the pin above cannot see for it`);
    }
  }
  // The locked identity field is a rendered attribute, not a rule the harness assumes.
  if (!/name="admin-cat-entry-id"[^\n]*\$\{editing \? "readonly" : ""\}/.test(adminPanelSource)) {
    throw new Error("the value field is no longer rendered readonly during a rename, which scenario 08 proves");
  }
  if (!categoryWitness.includes("entryIdReadonly")) {
    throw new Error("the categories witness stopped reading the readonly attribute it claims to prove");
  }
  // The four notebook columns p. 50 names, published by the catalogue rather than assumed.
  if (!/("attributes": \("eps", "project", "wbs", "activity"\))/.test(persistenceSource)) {
    throw new Error("the notebook topic columns are no longer eps/project/wbs/activity");
  }
  if (!categoryWitness.includes('"eps,project,wbs,activity"')) {
    throw new Error("the categories witness stopped asserting the four view columns by name");
  }
});

test("row 95's measured findings still belong to the sources that decide them", () => {
  const panel = adminPanelSource.replace(/\r\n/g, "\n");
  // Finding one: the Admin, Categories command opens the window on Dictionaries while
  // the Categories tab exists, so the operator clicks once past the menu's own name.
  if (!/command === "admin\.categories"\s*\?\s*"dictionaries"/.test(shellSource)) {
    throw new Error("the menu no longer selects Dictionaries, so the landing finding is stale");
  }
  if (!panel.includes('["categories", "Admin Categories"') || !panel.includes('["dictionaries", "Dictionaries"')) {
    throw new Error("one of the two tabs the finding contrasts is no longer offered by the window");
  }
  if (!categoryWitness.includes('[data-administration-page] [data-admin-tab="categories"]')) {
    throw new Error("the categories witness no longer makes the second click the finding describes");
  }
  // Finding two: the Yes step is painted from the grid the panel already holds, so the
  // server never sees a refused delete - and no native dialog exists to answer.
  if (!/const inUse = \(row\.referenceCount \?\? 0\) > 0 && tabFlags\?\.inUseConfirm;/.test(panel)) {
    throw new Error("the in-use prompt is no longer decided client-side, which scenario 05 asserts");
  }
  if (!/const hasChildren = row\.childCount > 0 && tabFlags\?\.cascadeDelete;/.test(panel)) {
    throw new Error("the children prompt is no longer decided client-side, which scenario 04 asserts");
  }
  if (!categoryWitness.includes("Page.javascriptDialogOpening") || !categoryWitness.includes('await page.cdp.send("Page.enable", {})')) {
    throw new Error("the categories witness stopped listening for the modal pp. 44-51 promise seven times");
  }
  if (!categoryWitness.includes("assert(dialogs.length === 0")) {
    throw new Error("the categories witness no longer reads the dialog capture the missing-Yes finding needs");
  }
  // Finding three: a rename re-sends the whole entry because the server rebuilds the row,
  // so a label edit carries the hierarchy and the view columns with it.
  if (!/parent_entry_id: input\.parentEntryId \?\? null,/.test(panel)) {
    throw new Error("the rename no longer resends the parent, which scenario 08 reads off the wire");
  }
  // Finding four: the create's idempotency key is a header the client mints per submit,
  // while the refusal lives in the persistence layer that reads it.
  if (!/`cat-\$\{Date\.now\(\)\.toString\(36\)\}/.test(panel)) {
    throw new Error("the Categories form no longer mints a per-submit key, so scenario 02's claim is stale");
  }
  if (!transportSource.includes('"Idempotency-Key": idempotencyKey')) {
    throw new Error("the transport no longer publishes the minted key as a header");
  }
  if (!persistenceSource.includes("ADMIN_IDEMPOTENCY_KEY_REQUIRED")) {
    throw new Error("the store stopped demanding the header the panel sends, so the wire leg proves nothing");
  }
  // The seam every count in the row is read off: a wire capture that excludes the
  // harness's own tagged probes. Without both halves, "the dialog issued one write" is vacuous.
  if (!categoryWitness.includes("netWrites.push")) {
    throw new Error("the categories witness no longer counts writes off the wire");
  }
  if (!categoryWitness.includes('"x-cubi-witness"')) {
    throw new Error("the categories witness no longer tags its own probes, so its write counts include the harness");
  }
  if (!categoryWitness.includes("return netWrites.slice(since).filter")) {
    throw new Error("wroteTo no longer reads the wire capture, which every verb claim in row 95 depends on");
  }
  // The ten tabs are the row's headline count, so the strip order is pinned against the
  // catalogue that publishes it rather than kept as a copy the walk can drift from.
  const declared = /const TAB_CODES = \[([\s\S]*?)\];/.exec(categoryWitness);
  if (!declared) throw new Error("the categories witness no longer declares TAB_CODES");
  const claimed = [...declared[1].matchAll(/"([a-z_]+)"/g)].map((match) => match[1]);
  const published = [...persistenceSource
    .slice(persistenceSource.indexOf("ADMIN_CATEGORY_TABS"), persistenceSource.indexOf("CATEGORY_TAB_CODES"))
    .matchAll(/^ {8}"code": "([a-z_]+)",$/gm)].map((match) => match[1]);
  if (published.length !== 10) throw new Error(`the catalogue publishes ${published.length} category tabs: ${published.join(",")}`);
  if (claimed.join(",") !== published.join(",")) {
    throw new Error(`the witness strip order differs from ADMIN_CATEGORY_TABS:\n  witness   ${claimed.join(",")}\n  published ${published.join(",")}`);
  }
  // The project both instruments write to, and the WBS default p. 45 names as the example.
  for (const source of [categoryWitness, categoryWire]) {
    if (!source.includes("preview-rps-01")) {
      throw new Error("a row-95 instrument no longer points at the sealed preview project");
    }
  }
  if (!categoryWitness.includes('const WBS_DEFAULT = "Project Phase"')) {
    throw new Error("the categories witness stopped using p. 45's own example name for the WBS category");
  }
  if (!/WBS_CATEGORY_DEFAULT_NAME = "Project Phase"/.test(panel)) {
    throw new Error("the panel no longer defaults the WBS category to the name p. 45 gives as the example");
  }
  // The depth cap both halves cite is published by the store, not measured off a guess.
  if (!/MAX_CATEGORY_DEPTH = 8/.test(persistenceSource)) {
    throw new Error("MAX_CATEGORY_DEPTH is no longer eight, which the wire leg's chain asserts");
  }
  if (!categoryWire.includes("MAX_CATEGORY_DEPTH")) {
    throw new Error("the wire witness stopped importing the depth cap it claims to reach");
  }
  // Negative control: a driver pointed at a tab the catalogue never had must fail here, not in CI.
  const drifted = categoryWitness.replace('"cost_category"', '"cost_group"');
  if (drifted === categoryWitness) throw new Error("the tab-order mutation control no longer matches the driver");
  const driftedCodes = [.../const TAB_CODES = \[([\s\S]*?)\];/.exec(drifted)[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
  if (driftedCodes.join(",") === published.join(",")) {
    throw new Error("the tab-order scan does not notice a strip the catalogue never publishes");
  }
});

/* ------------------------------------------------------------------ *
 * Row 96 - §5 p. 43's second half, walked as the served Viewer: the identity that
 * can view the Administration values and may not edit them. Certified in Chromium by
 * `e2e/admin-privilege-v26.mjs` and one layer lower by
 * `tests/test_admin_privilege_v26_wire.py`, and it ships two things this file has to
 * keep honest: a four-line source fix (the read-only tab now states the privilege it
 * withheld) and a served defect fixed under it (the Categories grid reload was ordered
 * by arrival rather than by issue). Like row 95, its claims are of three kinds - a
 * selector the painted page owns, a sentence the walk waits for, and a code the route
 * answers with - plus four findings this row books rather than smooths over. Any of
 * them drifting turns the eleven-scenario walk into a test of nothing.
 * ------------------------------------------------------------------ */

const privilegeWitnessPath = join(webRoot, "e2e", "admin-privilege-v26.mjs");
const privilegeWitness = readFileSync(privilegeWitnessPath, "utf8");
const privilegeWirePath = join(repoRoot, "tests", "test_admin_privilege_v26_wire.py");
const privilegeWire = readFileSync(privilegeWirePath, "utf8");
const menuSourcePath = join(webRoot, "src", "workspace-desktop-shell.ts");
const menuSource = readFileSync(menuSourcePath, "utf8").replace(/\r\n/g, "\n");
const permissionsSource = readFileSync(join(webRoot, "src", "workspace-permissions.ts"), "utf8");
const apiSourcePath = join(repoRoot, "src", "construction_pm", "administration_api.py");
const apiSource = readFileSync(apiSourcePath, "utf8").replace(/\r\n/g, "\n");
const previewServerPath = join(repoRoot, "src", "construction_pm", "preview", "server.py");
const previewServerSource = readFileSync(previewServerPath, "utf8").replace(/\r\n/g, "\n");

/** Every refusal-shaped code either row-96 instrument compares, by name. */
function privilegeCodes(...sources) {
  const found = new Set();
  for (const source of sources) {
    for (const match of source.matchAll(/"((?:INVALID_|ADMIN_|SESSION_)[A-Z0-9_]+)"/g)) found.add(match[1]);
  }
  return [...found].sort();
}

test("row 96's privilege witness only selects attributes the served page paints", () => {
  const used = witnessAttributes(privilegeWitness);
  if (used.length < 20) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} privilege-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/admin-privilege-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text}`).join("\n"),
    );
  }
  // Menubar, window, tab strip, grid, notice, and the two shell controls the identity switch
  // turns on. Lose any one and the scenario that reads it asserts against `undefined`.
  for (const attr of ["desktop-menu", "desktop-item", "desktop-submenu-trigger", "desktop-submenu-popup",
    "administration-page", "admin-body", "admin-tab", "admin-notice", "admin-cat-tab", "admin-cat-row",
    "admin-cat-count", "admin-cat-form", "admin-category-grid", "admin-category-empty",
    "admin-category-error", "admin-category-readonly", "window-tab", "window-close"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the privilege witness no longer names [data-${attr}], so this test would pass on nothing`);
    }
  }
  // The two read-only shapes are the row's subject: the notice it ships and the strip it reads
  // while the write controls are gone. Both must be selected, not merely mentioned in a comment.
  for (const attr of ["admin-category-readonly", "admin-cat-row"]) {
    const hits = used.filter((item) => item.attr === attr);
    if (hits.length === 0) throw new Error(`[data-${attr}] is no longer selected anywhere in the driver`);
    if (!hits.some((item) => item.text.includes("querySelector"))) {
      throw new Error(`[data-${attr}] appears only in prose at e2e/admin-privilege-v26.mjs:${hits[0].line}`);
    }
  }
  // Negative control: the scan has to notice a stamp the page never renders.
  const mutated = privilegeWitness.replace('"[data-admin-category-readonly]"', '"[data-admin-category-locked]"');
  if (mutated === privilegeWitness) throw new Error("the readonly-notice mutation control no longer matches the driver");
  const invented = witnessAttributes(mutated)
    .some((item) => item.attr === "admin-category-locked" && !deleteLiveAttrs.has(item.attr));
  if (!invented) throw new Error("the attribute scan does not notice a selector the page has never defined");
});

test("row 96's instruments compare only refusals the shipped services still publish, each at its own layer", () => {
  const corpus = [
    apiSource,
    persistenceSource,
    readFileSync(join(repoRoot, "src", "construction_pm", "administration_application.py"), "utf8"),
    routesSource,
    previewServerSource,
    adminPanelSource,
  ].join("\n");
  const codes = privilegeCodes(privilegeWitness, privilegeWire);
  if (codes.length < 5) throw new Error(`code scan looks broken: ${JSON.stringify(codes)}`);
  const absent = codes.filter((code) => !corpus.includes(`"${code}"`));
  if (absent.length) {
    throw new Error(
      `the row-96 instruments compare codes the shipped sources do not publish: ${JSON.stringify(absent)}\n` +
        "  (checked in administration_api.py, administration_persistence.py, administration_application.py," +
        " project_lifecycle_routes.py, preview/server.py, workspace-administration.ts)",
    );
  }
  for (const must of ["ADMIN_PERMISSION_DENIED", "ADMIN_IDEMPOTENCY_KEY_REQUIRED",
    "ADMIN_REQUEST_INVALID", "INVALID_ADMIN_CURRENCY", "SESSION_REQUIRED"]) {
    if (!codes.includes(must)) {
      throw new Error(`row 96 stopped asserting ${must}, which its register text and ordering claims depend on`);
    }
  }
  // The ordering this row certifies is a fact about which layer answers, so the layers are pinned
  // here rather than inferred from a status. The privilege is published by the API layer that owns
  // the catalogue boxes; the store beneath it knows the key, the revision and the currency, and
  // answers none of them to an identity the privilege gate has already refused. If the store ever
  // learns the privilege code, scenario 04's 400-versus-403 contrast stops meaning anything.
  if (!apiSource.includes('"ADMIN_PERMISSION_DENIED"')) {
    throw new Error("the privilege layer no longer answers ADMIN_PERMISSION_DENIED itself");
  }
  if (persistenceSource.includes('"ADMIN_PERMISSION_DENIED"')) {
    throw new Error("ADMIN_PERMISSION_DENIED moved into the store, so the row's layer claim is stale");
  }
  if (!persistenceSource.includes("ADMIN_IDEMPOTENCY_KEY_REQUIRED")) {
    throw new Error("the store stopped demanding the idempotency key below the privilege gate");
  }
  // 401 is the preview server's own answer, and no persona is required to reach it.
  if (!previewServerSource.includes('"SESSION_REQUIRED"')) {
    throw new Error("the preview server no longer publishes SESSION_REQUIRED, which the wire leg's anonymous call asserts");
  }
});

test("the sentences, fields and two authorities row 96 depends on are still the shipped ones", () => {
  const panel = adminPanelSource.replace(/\r\n/g, "\n");
  // p. 43's sentence is taken from the driver rather than copied here, so the guard compares the
  // words the walk actually matches against the words the tab actually prints.
  const declared = /const PRIVILEGE_SENTENCE = "([^"]+)";/.exec(privilegeWitness.replace(/\s+/g, " "));
  if (!declared) throw new Error("the privilege witness no longer declares the p. 43 sentence it asserts");
  if (!panel.includes(declared[1])) {
    throw new Error(`the Categories tab no longer prints the sentence the witness compares: ${JSON.stringify(declared[1])}`);
  }
  if (!panel.includes("سطح‌اختیار سراسری Add/Edit/Delete Categories")) {
    throw new Error("the privilege notice lost its Persian half, so the walk only certifies one locale");
  }
  // Painted for the identity that lost the controls, and only for it (scenario 03 and 08).
  if (!/const privilegeNotice = canAdmin\s*\?\s*""/.test(panel)) {
    throw new Error("the privilege notice is no longer decided by canAdmin, so it can lie to a writer");
  }
  // The shell's own reason, which the disabled row must keep saying.
  if (!/admin: \{ en: "Requires the project administrator role"/.test(menuSource)) {
    throw new Error("REASONS.admin no longer reads as the witness expects, so scenario 06's title pin is stale");
  }
  if (!menuSource.includes('id: "org.dictionaries"') || !/id: "org\.dictionaries"[^\n]*unavailable\(REASONS\.admin, locale\)/.test(menuSource)) {
    throw new Error("Organization > Dictionaries… is no longer gated by the coarse role in the menu itself");
  }
  if (!privilegeWitness.includes("const ADMIN_REASON = \"Requires the project administrator role\"")) {
    throw new Error("the privilege witness stopped naming the shell's reason string in full");
  }
  // Every control the walk types into or reads back, still rendered by the tab.
  for (const field of ["admin-cat-entry-id", "admin-cat-label", "admin-cat-search"]) {
    if (!panel.includes(`name="${field}"`)) {
      throw new Error(`the Categories tab no longer renders a control named ${field}`);
    }
    if (!privilegeWitness.includes(field)) {
      throw new Error(`the privilege witness stopped driving ${field}, which the pin above cannot see for it`);
    }
  }
  // The filter's own seam, measured the hard way: the search is answered by the tab's `change`
  // listener, so a driver that only dispatches `input` watches a grid that never moves and books a
  // Viewer defect that does not exist. Both events go in the walk; this pin says why.
  if (!/host\.addEventListener\("change"[\s\S]*?case "admin-cat-search":\s*state\.categorySearch = target\.value\.trim\(\);\s*void loadCategoryGrid\(\);/.test(panel)) {
    throw new Error("admin-cat-search is no longer answered by the change listener, so scenario 08's dispatch shape is stale");
  }
  if ((privilegeWitness.match(/for \(const kind of \["input", "change"\]\)/g) || []).length < 2) {
    throw new Error("scenario 08 no longer dispatches both events twice, so its filter claim is unmeasured");
  }
  /* Two authorities, both halves. The client gates the surface on the coarse role, the server gates
   * each write on the named privilege; the row certifies that both reach the served page, so each
   * seam is pinned at its own definition rather than at the driver's reading of it. */
  if (!/export function canAdministerProject\(roles: readonly string\[\]\): boolean/.test(permissionsSource)) {
    throw new Error("the client's coarse authority is no longer canAdministerProject(roles)");
  }
  if (!/canAdmin: canAdministerProject\(activeWorkspaceRoles\)/.test(shellSource)) {
    throw new Error("main.ts no longer hands the Administration panel the coarse role answer");
  }
  if (!/canAdmin: boolean;/.test(panel)) {
    throw new Error("the panel no longer takes canAdmin as an option, so the client gate has moved somewhere unseen");
  }
  for (const seam of [/DICTIONARY_WRITE_PRIVILEGE = "global\.add_edit_delete_categories"/,
    /PREFERENCE_WRITE_PRIVILEGE = "global\.edit_admin_preferences"/,
    /LEGACY_ADMIN_ROLE = "project_admin"/,
    /def security_write_allowed\(self, actor: Actor, privilege_key: str\) -> bool:/,
    /def _require_category_write\(self, context: AuthorizationContext\) -> None:/,
    /def _authorize_admin_write\(/]) {
    if (!seam.test(apiSource)) {
      throw new Error(`the server's authority seam ${seam} is no longer where row 96 says it is (administration_api.py)`);
    }
  }
  if (!privilegeWire.includes("global.add_edit_delete_categories") || !privilegeWire.includes("global.edit_admin_preferences")) {
    throw new Error("the wire leg no longer grants the two boxes by catalogue key, so it witnesses a different rule");
  }
  // Row 97 moved the Viewer's window reading out of the door scenario and onto the inherited holding
  // at the head of scenario 08, so the two identities are comparable through the one helper both
  // wait on, not through a strip poll in the door. A drift back to a bare presence poll reopens the
  // race the probes measured (the host paints while the page still reads "Reading project
  // administration"), which is why the shared helper is the thing pinned here. Row 97 pins the poll
  // count at two: the administrator's reference paint, and the Viewer's read of the window it
  // inherited and had to activate - the second leg is the one that makes scenario 08's paint
  // comparable to scenario 05's rather than merely present.
  if ((privilegeWitness.match(/poll\(page, STRIP_EXPR/g) || []).length !== 2) {
    throw new Error("the two strip readings are no longer both STRIP_EXPR polls, so the Viewer's inherited paint is not comparable to the administrator's reference paint");
  }
  if ((privilegeWitness.match(/await openCategoriesTab\(page\)/g) || []).length !== 3) {
    throw new Error("the identities no longer reach the categories tab through the same helper, so the reference paint and the Viewer paint are not comparable");
  }
  if (!privilegeWitness.includes("the administration window carried across the persona switch")) {
    throw new Error("scenario 08 no longer rebuilds the inherited holding it reads, so the Viewer's paint has no witness seam left");
  }
  // The lazy mount is product behaviour, not a flake, and the repair depends on it: with the door
  // rebound, activating the inherited window is the served Viewer's only way back into the tab. A
  // main that made the open-window list persona-local would strand this scenario, so the leg that
  // walks it is pinned rather than trusted.
  if (!privilegeWitness.includes("the shell's own strip never offered the inherited administration window to activate")) {
    throw new Error("scenario 08 no longer activates the window it inherits, so it reads a tab strip that never painted");
  }
});

test("row 96's measured findings still belong to the sources that decide them", () => {
  const panel = adminPanelSource.replace(/\r\n/g, "\n");
  // Finding one, and the shipped fix under it: the Categories grid reload was ordered by arrival,
  // not by issue, so two Adds in a row painted the second value and then lost it to the first
  // Add's late answer. The panel now numbers its reads and drops a superseded answer; the driver
  // can only claim two painted rows while that holds, and it waits on the wire before the paint.
  if (!/let categoryRead = 0;/.test(panel)) {
    throw new Error("the Categories tab no longer numbers its grid reads, which scenario 04's two rows depend on");
  }
  const guardCount = (panel.match(/token !== categoryRead/g) || []).length;
  if (guardCount !== 1) throw new Error(`the stale-answer guard appears ${guardCount} times, expected exactly one`);
  if (!privilegeWitness.includes("awaitWrite(")) {
    throw new Error("the privilege witness no longer waits for the create on the wire before it reads the grid");
  }
  const unitSource = readFileSync(join(webRoot, "src", "workspace-administration.test.ts"), "utf8");
  if (!unitSource.includes("a second Add survives the first Add's reload answering last")) {
    throw new Error("the arrival-order race lost the unit test that pins it without a browser");
  }
  // Negative control on the product fix itself: a panel that forgets the token must fail here.
  const unguarded = panel.replace("token !== categoryRead", "token === categoryRead");
  if (unguarded === panel) throw new Error("the arrival-order mutation control no longer matches the panel");
  if ((unguarded.match(/token !== categoryRead/g) || []).length !== 0) {
    throw new Error("the mutation control does not actually remove the guard");
  }
  // Finding two: open Windows is per-project browser storage, so a persona switch inherits the
  // window the previous identity left, and the shell withholds a close control from a single
  // window. The walk books the inheritance and closes the window through the shell's own control.
  if (!/function getOpenWindows\(\)/.test(shellSource) || !shellSource.includes("rememberProjectWorkspaceWindows(activeWorkspaceProjectId, openWindowKeys)")) {
    throw new Error("the open-window list is no longer stored per project, so the inheritance finding is stale");
  }
  if (!/const closable = state\.openWindows\.length > 1;/.test(menuSource)) {
    throw new Error("the shell no longer withholds the close control from a single window, so the driver's fallback is dead code");
  }
  for (const claim of ["closeAdministrationWindow", "inheritedWindow", "no close control"]) {
    if (!privilegeWitness.includes(claim)) {
      throw new Error(`the privilege witness stopped recording ${claim}, which scenarios 05 and 06 assert`);
    }
  }
  // Finding three, closed by row 97. The fourth door to the administration window was a mis-binding:
  // Edit > Assign > Activity Codes ran `admin.dictionaries`, which is Help's Enterprise ▸ Activity
  // Codes surface (printed p. 50) that the Organization menu gates on the role, while the guide's row
  // for this door is the Activities-window assign command (printed p. 48). The guard now certifies
  // the repaired shape, and refuses the old one, so a later edit cannot reopen the leak quietly.
  const door = /id: "edit\.assign\.activity-codes",([\s\S]*?)\n {12}\}/.exec(menuSource);
  if (!door) {
    throw new Error("Edit > Assign > Activity Codes is no longer a single-row object, so this guard reads nothing");
  }
  if (!/command: "tools\.activity-codes"/.test(door[1])) {
    throw new Error(`the Assign door no longer runs Help p.48's twin: ${door[1].trim().slice(0, 160)}`);
  }
  if (door[1].includes("admin.dictionaries")) {
    throw new Error("the Assign door runs admin.dictionaries again, which reopens the administration window to any identity");
  }
  if (!/disabledReason: caps\.hasSelectedActivity \? undefined : unavailable\(REASONS\.noSelection, locale\)/.test(door[1])) {
    throw new Error("the Assign door lost the selection reason its siblings carry, so it is an unexplained live row again");
  }
  if (!/id: "org\.dictionaries",[^\n]*command: "admin\.dictionaries",[^\n]*disabledReason: caps\.canAdminister/.test(menuSource)) {
    throw new Error("the Organization door no longer carries the role gate on its own line, so the asymmetry's shape changed");
  }
  if (!privilegeWitness.includes("the door is live with no row addressed")) {
    throw new Error("the privilege witness no longer reads the repaired door's own disabled state");
  }
  if (!privilegeWitness.includes('data-detail-tab="codes"')) {
    throw new Error("the privilege witness no longer asserts the repaired door lands on the Codes tab");
  }
  if (!privilegeWitness.includes("the administrator's window did not survive the switch")) {
    throw new Error("the privilege witness no longer rebuilds the Viewer's paint through the inherited holding, which is the only path row 97 leaves it");
  }
  // Finding four: no persona on /preview/login holds the role-plus-privilege combination that the
  // scope check refuses, which is why that half lives in the wire leg. The login page is still a
  // closed table of demo roles, so the browser walk cannot be blamed for not reaching it.
  if (!previewServerSource.includes("DEMO_USERS_BY_ROLE")) {
    throw new Error("the preview login no longer accepts a closed demo-role table, so the split between the legs needs restating");
  }
  // The seam every count in the row is read off: a wire capture whose harness probes are tagged out.
  if (!privilegeWitness.includes("netWrites.push")) {
    throw new Error("the privilege witness no longer counts writes off the wire");
  }
  if (!privilegeWitness.includes('"X-CUBI-Witness"') || !privilegeWitness.includes("x-cubi-witness")) {
    throw new Error("the privilege witness no longer tags its own probes, so its write counts include the harness");
  }
  // The project both instruments write to, and the identity p. 43 is about.
  for (const source of [privilegeWitness, privilegeWire]) {
    if (!source.includes("preview-rps-01")) {
      throw new Error("a row-96 instrument no longer points at the sealed preview project");
    }
  }
  if (!privilegeWitness.includes('const VIEWER = "Viewer"') || !privilegeWitness.includes("preview-viewer")) {
    throw new Error("the privilege witness no longer signs in as the served Viewer persona by name and id");
  }
  // Negative control: a driver pointed at a menu item the shell never defined must fail here, not in CI.
  const drifted = privilegeWitness.replace('"org.dictionaries"', '"org.dictionaryPanel"');
  if (drifted === privilegeWitness) throw new Error("the door mutation control no longer matches the driver");
  const driftedDead = witnessAttributes(drifted).some((item) => item.attr === "org.dictionarypanel" && !deleteLiveAttrs.has(item.attr));
  const driftedNamed = drifted.includes('"org.dictionaryPanel"');
  if (!driftedNamed || driftedDead) {
    throw new Error("the scan cannot tell a renamed menu key from a selector, so this control proves nothing");
  }
});

test("row 96's press seam and the tab-mirror scoping are still the shipped ones", () => {
  const panel = adminPanelSource.replace(/\r\n/g, "\n");
  // The mirror this row's finding is about has to still exist: without it there is nothing to
  // scope, and the walk's claim that the click used to be swallowed would be a story.
  if (!/host\.dataset\.adminTab = state\.tab;/.test(panel)) {
    throw new Error("the panel no longer mirrors the open tab on its host, so the scoping below needs restating");
  }
  const carrierReads = (panel.match(/const carrier = target\.closest<HTMLElement>\("\[data-admin-tab\]"\);/g) || []).length;
  if (carrierReads !== 1) throw new Error(`the host-scoped tab read appears ${carrierReads} times, expected exactly one`);
  const scoped = (panel.match(/carrier && carrier !== host \? carrier : undefined/g) || []).length;
  if (scoped !== 1) throw new Error(`the host exclusion is written ${scoped} times, expected exactly one`);
  // Scoping only means something while the strip itself still answers the same selector.
  if (!/role="tab" data-admin-tab="\$\{key\}"/.test(panel)) {
    throw new Error("the tab strip no longer carries data-admin-tab, so the click handler reads a selector nothing paints");
  }
  // Negative control: an unscoped read is the regression, and this must be able to see it.
  const unscoped = panel.replace("carrier && carrier !== host ? carrier : undefined", "carrier");
  if (unscoped === panel) throw new Error("the scoping mutation control no longer matches the panel");
  if (/carrier && carrier !== host/.test(unscoped)) throw new Error("the mutation control does not remove the scoping");
  // The unit leg that holds the same contract without a browser, named the way it fails.
  const unitSource = readFileSync(join(webRoot, "src", "workspace-administration.test.ts"), "utf8");
  if (!unitSource.includes("a body control's click still answers while the host mirrors the open tab")) {
    throw new Error("the mirror swallow lost the unit test that pins it without a browser");
  }
  if (!unitSource.includes('selector === "[data-admin-tab]" ? host : null')) {
    throw new Error("the unit harness no longer models the served host as the carrier the walk measured");
  }
  // The press: a real click first, the recorder's answer as the referee, and the fallback booked.
  for (const seam of ['return rebuilt ? "pressed:button:rebuilt" : "pressed:button"', 'return rebuilt ? "pressed:form:rebuilt" : "pressed:form"', "addNotes.push({ entryId, typed })"]) {
    if (!privilegeWitness.includes(seam)) {
      throw new Error(`the privilege witness no longer books the press seam ${seam}, so a silent Add reads as a product answer`);
    }
  }
  if (!privilegeWitness.includes("if ((window.__row96Submits || []).length > before)")) {
    throw new Error("the walk no longer asks the recorder whether the click answered, so the fallback would be silent");
  }
  // The cleanup is a wire claim, not a paint claim: a repaint can empty a grid the store never lost.
  if (!privilegeWitness.includes('the delete for ${entryId} on the wire')) {
    throw new Error("the walk's Delete no longer waits for its own request, which is how the swallow passed unseen once");
  }
  if (!privilegeWitness.includes("busy: form ? form.querySelector(\"button[type=submit]\")?.disabled === true : null")) {
    throw new Error("the delete diagnosis no longer reads the panel's busy flag off the painted Add button");
  }
});

// ADM-004o's own driver contract. The walk burns a CI dispatch on any leg that throws before it decides,
// so these shapes are checked on the tree rather than in a browser.
const adm004oPath = join(webRoot, "e2e", "adm004o-user-prefs-email-wizard-startup-v26.mjs");
const adm004oWitness = readFileSync(adm004oPath, "utf8").replace(/\r\n/g, "\n");
const userPrefsSource = readFileSync(join(webRoot, "src", "workspace-user-preferences.ts"), "utf8").replace(/\r\n/g, "\n");

test("ADM-004o's walk calls the assert it defines, on the lists it derives", () => {
  // The harness ships its own two-argument predicate. A node:assert member call on it does not fail an
  // assertion - it throws TypeError inside the leg, which the report then books against the product.
  if (!/^function assert\(condition, message\) \{$/m.test(adm004oWitness)) {
    throw new Error("the walk no longer defines assert(condition, message), so the member-call census below proves nothing");
  }
  const census = (text) => [...new Set(text.match(/[^A-Za-z0-9_$.]assert\.[A-Za-z]+/g) || [])];
  const memberCalls = census(adm004oWitness);
  if (memberCalls.length) {
    throw new Error(`${memberCalls.join(", ")} is a node:assert call on a two-argument predicate, so the leg throws`
      + " TypeError instead of deciding - which is how run 51697010928 lost scenario 03");
  }
  // Negative control: the census has to see the very call that failed, not just claim to forbid it.
  const planted = adm004oWitness.replace("assert(!nameDiff(onForm, declared),", "assert.deepEqual(onForm, declared,");
  if (planted === adm004oWitness) throw new Error("the mutation control no longer matches a line the walk asserts on");
  if (!census(planted).length) throw new Error("the planted node:assert call slipped past the census");
  // The payload claim is derived from two live sources, so both seams must still be there to derive from.
  const marker = "USER_PREFERENCE_FIELD_NAMES: readonly string[] = [";
  if (!userPrefsSource.includes(marker)) {
    throw new Error("workspace-user-preferences.ts no longer declares the name list the walk compares the form against");
  }
  if (!(userPrefsSource.split(marker)[1] || "").includes("];")) {
    throw new Error("the declared name list is not a closed bracketed literal, so the harness's own reader would throw");
  }
  // The harness names the list inside a regex, so the seam asked for here is the identifier alone. Requiring the
  // product's plain spelling would test the product file twice and never prove the walk still reads it.
  for (const seam of ["const DECLARED_PREF_NAMES = (() => {", "USER_PREFERENCE_FIELD_NAMES",
                      "async function formControls(page)", "submittable: !control.disabled"]) {
    if (!adm004oWitness.includes(seam)) {
      throw new Error(`the walk lost the derivation seam ${seam}, so scenario 03 is back to asserting a remembered count`);
    }
  }
  // The submission rule the leg leans on is the product's own, stated where the product states it.
  if (!userPrefsSource.includes("An unchecked HTML checkbox sends nothing at all")) {
    throw new Error("the register no longer documents the submission rule the payload comparison is built on");
  }
});

// The second dispatch's finding. The walk had a careful rule about the register and a careless one about the
// wire: `/activit/i` matches the presentation publish `/p6/layouts/project/activity` as happily as it matches
// the created activity, so scenario 05 read the layout writes as creates and threw `the guide created 6 times`
// on a walk that had created exactly one row (run 51702908198). The header then compounded it by promising a
// census that the served tree contradicts - an accepted OK falls through to the layout patch and publishes.
// So two rules: a write is classified by its whole path, and a census is a comparison over counts taken where
// the event was observed, never a zero typed in ahead of the measurement it claims to record.
test("ADM-004o classifies a write by its path and derives its census", () => {
  for (const seam of ["const CREATE_PATH = ", "const LAYOUT_PATH = ", "function pathOf(entry)", "function postsTo(path)"]) {
    if (!adm004oWitness.includes(seam)) {
      throw new Error(`the walk lost ${seam}, so a route count is back to being a substring guess`);
    }
  }
  if (/\/activit\/i\.test\(entry\.url\)/.test(adm004oWitness)) {
    throw new Error("the walk counts creates with a substring again, and /p6/layouts/project/activity contains it");
  }
  if ((adm004oWitness.match(/postsTo\(CREATE_PATH\)\.length/g) || []).length < 2) {
    throw new Error("scenario 05 and scenario 06 no longer both ask the activities collection for its create count");
  }
  // The census is an equality between two independently taken counts.
  if (!adm004oWitness.includes("assert(publishedWalked === acceptedPresses")) {
    throw new Error("the walk no longer compares the publishes it counted with the accepted presses it proved");
  }
  if (!/^let acceptedPresses = 0;$/m.test(adm004oWitness)) {
    throw new Error("acceptedPresses is not one mutable counter, so the census cannot be summed across scenarios");
  }
  // Every press the walk makes belongs to exactly one census outcome. This is structural rather than a remembered
  // count: a press that is booked twice inflates the publish total the last scenario compares against, and a press
  // that is booked nowhere quietly drops out of it.
  const lines = adm004oWitness.split("\n");
  const pressLines = [];
  const incrementLines = [];
  lines.forEach((line, index) => {
    if (line.includes("await pressOk(page);")) pressLines.push(index);
    if (line.includes("acceptedPresses += 1;")) incrementLines.push(index);
  });
  if (!pressLines.length) throw new Error("the walk presses OK nowhere, so the census counts nothing");
  for (const increment of incrementLines) {
    const owner = pressLines.filter((index) => index < increment).pop();
    if (owner === undefined) throw new Error(`the accepted-press booking at line ${increment + 1} follows no OK press`);
    if (increment - owner > 40) {
      throw new Error(`the OK press at line ${owner + 1} is booked accepted ${increment - owner} lines later, which is not that press's own outcome`);
    }
    if (incrementLines.filter((index) => index > owner && index < (pressLines[pressLines.indexOf(owner) + 1] ?? lines.length)).length > 1) {
      throw new Error(`the OK press at line ${owner + 1} is booked as accepted more than once`);
    }
  }
  pressLines.forEach((owner, position) => {
    const next = pressLines[position + 1] ?? lines.length;
    const region = lines.slice(owner, next).join("\n");
    if (!region.includes("acceptedPresses += 1;") && !/refus/i.test(region)) {
      throw new Error(`the OK press at line ${owner + 1} is neither booked accepted nor shown refused, so it drops out of the census`);
    }
  });
  // A refusal has to be proven inert by a real wait, not by a glance at a counter that had no time to move.
  if (!adm004oWitness.includes("await awaitPublishes(publishesBeforeRefusal + 1, 1500)")) {
    throw new Error("the planted-field refusal is no longer followed by a wait on the publish it must not cause");
  }
  // And no census field may be the constant it is supposed to record: the assert above it is the evidence, and a
  // field that cannot disagree with its own claim witnesses nothing.
  const remembered = [...adm004oWitness.matchAll(/^\s+([A-Za-z]+): 0,$/gm)].map((match) => match[1]);
  if (remembered.length) {
    throw new Error(`the artifact states ${remembered.join(", ")} as a literal zero instead of reading it back from the instrument`);
  }
  // Negative controls: both mutants are the shapes that cost the dispatch, and each has to trip its own rule.
  const substringMutant = adm004oWitness.replace("const creates = postsTo(CREATE_PATH);",
    'const creates = otherWrites.filter((entry) => /activit/i.test(entry.url) && entry.method === "POST");');
  if (substringMutant === adm004oWitness) throw new Error("the planted filter no longer matches a line the walk has");
  if (!/\/activit\/i\.test\(entry\.url\)/.test(substringMutant)) throw new Error("the planted substring filter slipped past the path rule");
  const zeroMutant = adm004oWitness.replace("writesOnPreferenceRoutes: prefWrites.length,", "writesOnPreferenceRoutes: 0,");
  if (zeroMutant === adm004oWitness) throw new Error("the planted constant no longer matches a line the walk has");
  if (!/^\s+writesOnPreferenceRoutes: 0,$/m.test(zeroMutant)) throw new Error("the planted constant slipped past the remembered-zero rule");
  // Third and fourth mutants: the two census crimes of dropping a press and booking one twice.
  const dropped = adm004oWitness.replace("      acceptedPresses += 1;\n      assert(settledBootPress", "      assert(settledBootPress");
  if (dropped === adm004oWitness) throw new Error("the planted dropped booking no longer matches a line the walk has");
  const droppedLines = dropped.split("\n");
  const droppedPresses = [];
  droppedLines.forEach((line, index) => { if (line.includes("await pressOk(page);")) droppedPresses.push(index); });
  const orphan = droppedPresses.some((owner, position) => {
    const region = droppedLines.slice(owner, droppedPresses[position + 1] ?? droppedLines.length).join("\n");
    return !region.includes("acceptedPresses += 1;") && !/refus/i.test(region);
  });
  if (!orphan) throw new Error("a press that books nothing slipped past the census-completeness rule");
  const doubled = adm004oWitness.replace("      acceptedPresses += 1;\n      assert(settledBootPress",
    "      acceptedPresses += 1;\n      acceptedPresses += 1;\n      assert(settledBootPress");
  if (doubled === adm004oWitness) throw new Error("the planted double booking no longer matches a line the walk has");
  const doubleLines = doubled.split("\n");
  const doublePresses = [];
  doubleLines.forEach((line, index) => { if (line.includes("await pressOk(page);")) doublePresses.push(index); });
  const doubleBooked = doublePresses.some((owner, position) => doubleLines.slice(owner, doublePresses[position + 1] ?? doubleLines.length)
    .filter((line) => line.includes("acceptedPresses += 1;")).length > 1);
  if (!doubleBooked) throw new Error("a press booked twice slipped past the ownership rule, so the census total means nothing");
});

// The third dispatch's finding, on the same walk. Scenario 05 reached the tab strip and asked it for Resources
// with `page.click('[data-window-tab="resources"]')`, and the strip answered nothing: a tab is painted per window
// the persisted set already holds, and no leg of this walk had opened one (run 51710082632, `click target not
// found: [data-window-tab="resources"]`). Reaching for a tab is a claim about state; opening a window is an act.
// So the walk gets the act, by whichever route the served shell offers, and ends on the shell's own marker.
test("ADM-004o opens a window instead of reaching for that window's tab", () => {
  if (!/^async function openResourcesWindow\(page\) \{$/m.test(adm004oWitness)) {
    throw new Error("the walk no longer has a route to the resources window, so scenario 05 is back to assuming one");
  }
  if (/await page\.click\(['"`]\[data-window-tab=/.test(adm004oWitness)) {
    throw new Error("the walk clicks a window tab it never opened - the strip paints a tab only for a window already in the set");
  }
  if (!/^      await openResourcesWindow\(page\);$/m.test(adm004oWitness)) {
    throw new Error("scenario 05 no longer travels the route to the resources window");
  }
  const helper = adm004oWitness.split("async function openResourcesWindow(page) {")[1] ?? "";
  const body = helper.slice(0, helper.indexOf("\n}\n"));
  if (!body) throw new Error("the resources route is not the block-shaped function this rule reads");
  // Two routes, because the shell offers two: the rail tab when the window is open, the menu row when it is not.
  for (const seam of ['[data-window-open="resources"]', '[data-desktop-item="org.resources"]',
                      '[data-desktop-menu="organization"]']) {
    if (!body.includes(seam)) {
      throw new Error(`the resources route lost ${seam}, so a boot without the window has no way to open it`);
    }
  }
  // And the route ends on the product's statement rather than on elapsed time.
  if (!body.includes('document.querySelector(".cp-workspace")?.dataset.activeMenu === "resources"')) {
    throw new Error("the resources route stops at a sleep instead of waiting for the shell to name the active window");
  }
  // Both readings of the strip stay reads: the walk may report which tabs are painted, it may not lean on them.
  if ((adm004oWitness.match(/document\.querySelector\('\[data-window-tab="resources"\]'\)/g) || []).length !== 1) {
    throw new Error("the scenario 06 boot probe no longer reads the tab it claims to read, so the startup-window claim is unanchored");
  }
  // Negative controls: the two shapes that cost the dispatch, each tripping its own rule.
  const bareClick = adm004oWitness.replace("      await openResourcesWindow(page);",
    "      await page.click('[data-window-tab=\"resources\"]');");
  if (bareClick === adm004oWitness) throw new Error("the planted bare click no longer matches a line the walk has");
  if (!/await page\.click\(['"`]\[data-window-tab=/.test(bareClick)) {
    throw new Error("the planted bare click slipped past the route rule");
  }
  const menuless = adm004oWitness.replace('const items = [...document.querySelectorAll(\'[data-desktop-item="org.resources"]\')];',
    "const items = [];");
  if (menuless === adm004oWitness) throw new Error("the planted menuless route no longer matches a line the walk has");
  const mutantBody = (menuless.split("async function openResourcesWindow(page) {")[1] ?? "").slice(0,
    (menuless.split("async function openResourcesWindow(page) {")[1] ?? "").indexOf("\n}\n"));
  if (mutantBody.includes('[data-desktop-item="org.resources"]')) {
    throw new Error("the planted menuless route still names the menu row, so it falsifies nothing");
  }
});

const summaryPeriodsWitnessPath = join(webRoot, "e2e", "tools005-summary-periods-v26.mjs");
const summaryPeriodsWitness = readFileSync(summaryPeriodsWitnessPath, "utf8");

/**
 * Row 98's guard. The E2E ledger carried this harness as PARTIAL with
 * needs-review:options-save-click-sends-no-request and a first failure of bare
 * "WAIT_TIMEOUT: preference save past revision 0", which is a message that cannot distinguish a
 * click the panel swallowed from a request the server refused from an answer that never painted.
 * The walk now referees its own press, and this test is what keeps that referee from rotting back
 * into a bare timeout: every string the register cites has to still be in the file, and the file
 * with the referee blinded has to fail the same census.
 */
test("row 98's Save press is referee'd, and a blinded referee is visible to this test", () => {
  // The product half of the claim: the plant this row reproduces the swallow with is ADM-004n's
  // host mirror. Row 96's test above pins the scoping that cured it; this asks only that the mirror
  // is still painted, because without it the reproduction models nothing.
  if (!adminPanelSource.includes("host.dataset.adminTab = state.tab;")) {
    throw new Error("the panel no longer mirrors the open tab on its host, so row 98's plant names no mechanism");
  }
  const refereeLine = "const submitted = (window.__row98Submits || []).length > submitsBefore;";
  const required = [
    // The recorder, installed above the panel's own listeners so a prevented or repaint-swallowed
    // click is measurable rather than inferred.
    "window.__row98Submits = [];",
    'document.addEventListener("submit", (event) => {',
    'document.addEventListener("click", (event) => {',
    refereeLine,
    // The four press outcomes the register cites by name.
    'return { seam: "pressed:button", submitted, prevented, detached, clicks: taken.length }',
    'seam: "swallowed", submitted, prevented, detached, clicks: taken',
    'return { seam: "silent", submitted, prevented, detached, clicks: taken }',
    'if (press.seam !== "pressed:button" && press.seam !== "silent") {',
    // The three claims a save is measured on: the press, its request, its painted answer.
    '"preference save on the wire"',
    'WAIT_TIMEOUT: preference save past revision',
    "SWALLOWED: the Options tab's Save press never reached its form",
    // The negative control scenario, and the absence it books.
    "const planted = await page.evaluate(",
    'assert(press.seam === "swallowed"',
    "planted save stays off the wire",
    "host.removeEventListener(\"click\", window.__row98Plant, true)",
    // The ledger the artifact carries so a future reader can count the seams without re-running.
    "savePresses.push({ scenario: current, revisionBefore: before, ...press });",
    "report.writeLedger = wireLedger();",
  ];
  const missingIn = (source) => required.filter((entry) => !source.includes(entry));
  const missing = missingIn(summaryPeriodsWitness);
  if (missing.length) {
    throw new Error(
      `the summary-periods walk no longer carries the instruments row 98 books it with:\n${missing.join("\n")}`,
    );
  }
  // Negative control: blind the referee - a walk that assumes its click submitted - and the same
  // census has to fail. Without this the loop above could pass on a file that measures nothing.
  const blinded = summaryPeriodsWitness.replace(refereeLine, "const submitted = true;");
  if (blinded === summaryPeriodsWitness) {
    throw new Error("the referee mutation control no longer matches the walk, so this guard proves nothing");
  }
  if (!missingIn(blinded).length) {
    throw new Error("a walk whose press referee always reports a submit still passes this guard");
  }
  // Second control: the plant taken out of the scenario, so a walk that no longer reproduces the
  // mechanism cannot keep its VERIFIED verdict by asserting a seam nothing plants any more.
  const unplanted = summaryPeriodsWitness.replace('assert(press.seam === "swallowed"', 'assert(true === "swallowed"');
  if (unplanted === summaryPeriodsWitness) {
    throw new Error("the planted-swallow control no longer matches the walk");
  }
  if (!missingIn(unplanted).length) {
    throw new Error("a walk that never reads the planted press's seam still passes this guard");
  }
});

const detailsWitnessPath = join(webRoot, "e2e", "activity-details-behavior-v26.mjs");
const detailsWitness = readFileSync(detailsWitnessPath, "utf8").replace(/\r\n/g, "\n");
const detailsPaneSource = readFileSync(join(webRoot, "src", "workspace-activity-details.ts"), "utf8").replace(/\r\n/g, "\n");
const suiteRegisterSource = readFileSync(join(repoRoot, "docs", "qa", "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"), "utf8").replace(/\r\n/g, "\n");

/**
 * Row 99's guard. The E2E register carried `activity-details-behavior-v26` as VERIFIED on a "0+0-0"
 * scenario triple for three weeks: an attestation copied by hand out of a 2026-12-02 worktree re-run
 * that printed no aggregate line, at a head (`c6a2098`, 222 files dirty) no reader can check out,
 * while the harness itself declared ten scenarios and sat in the CI boot contract. The row is now
 * scored from a downloaded artifact - run 51720339914 on `424adfa55`, 10 pass / 0 fail, and the local
 * walk on the same bytes agreeing - and this test is what keeps the booking from drifting back into
 * prose: the seventeen tabs the walk asserts are the shipped constant's in the shipped order, the legs
 * the file declares are the legs the ledger books, every selector the walk types is one the pane
 * paints, and the arrow-key gap stays a gap with the referee that notices a focus move.
 */
test("row 99's details witness keeps the shipped seventeen tabs, its own leg count, and its booked gap", () => {
  // The product half. `ACTIVITY_DETAILS_TABS` is the list the Customize Activity Details dialog paints
  // (G57535-02 ch. 4 "Customize Activity Details", pages.txt:17891), so the walk's list has to stay a
  // copy of a shipped constant rather than become a typed preference.
  const tabsAt = detailsPaneSource.indexOf("export const ACTIVITY_DETAILS_TABS:");
  if (tabsAt < 0) throw new Error("the shipped tab constant is gone from workspace-activity-details.ts");
  const productTabs = [...detailsPaneSource.slice(tabsAt, detailsPaneSource.indexOf("];", tabsAt)).matchAll(/\{ id: "([a-z][a-z-]*)"/g)].map((m) => m[1]);
  const expectedAt = detailsWitness.indexOf("const EXPECTED_TABS = [");
  if (expectedAt < 0) throw new Error("the details walk no longer declares the canonical tab list it asserts");
  const harnessTabs = [...detailsWitness.slice(expectedAt, detailsWitness.indexOf("];", expectedAt)).matchAll(/"([a-z][a-z-]*)"/g)].map((m) => m[1]);
  if (productTabs.length !== 17 || harnessTabs.length !== 17) {
    throw new Error(`the seventeen-tab census reads product=${productTabs.length} witness=${harnessTabs.length}`);
  }
  if (productTabs.join(",") !== harnessTabs.join(",")) {
    throw new Error(`the walk's tab order is no longer the shipped one:\n  product ${productTabs.join(",")}\n  witness ${harnessTabs.join(",")}`);
  }
  // The pane's own roving tabindex, which is what the accessibility leg focuses.
  if (!detailsPaneSource.includes("button.tabIndex = selected ? 0 : -1;")) {
    throw new Error("the tab strip no longer publishes a roving tabindex, so scenario 08 asserts against nothing");
  }
  const legs = (detailsWitness.match(/await scenario\("/g) || []).length;
  if (legs !== 10) throw new Error(`the harness declares ${legs} scenarios; this row's pins were written against ten`);
  const required = [
    'const EXPECTED_TABS = [',
    'await scenario("08", "the tab strip is roving-focus accessible and arrow keys are recorded as a known gap"',
    'id: "details-tab-arrow-keys"',
    'owner: "#2048"',
    'assert(afterArrow.focused === focused, "the arrow key moved DOM focus in an unhandled way");',
    "knownGaps,",
    "stampWitnessReport(report, scenarios)",
    "const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();",
    // The three noise ceilings the artifact is scored against, so a silent pass cannot be booked from a
    // run that merely stopped listening.
    "assert(report.exceptions.length === 0",
    "assert(report.consoleErrors.length === 0",
    "assert(report.apiFailures.length === 0",
  ];
  const missingIn = (source) => required.filter((entry) => !source.includes(entry));
  const missing = missingIn(detailsWitness);
  if (missing.length) {
    throw new Error(`the details walk no longer carries the instruments row 99 books it with:\n${missing.join("\n")}`);
  }
  // The register half, read from the ledger rather than trusted from this file's own comment: the row's
  // scenario triple and its counters have to agree with the legs the harness declares, on the CI path
  // the census pins. This is the check that reddens the day a 0+0-0 booking comes back.
  const row = (suiteRegisterSource.split("\n").find((line) => line.startsWith("activity-details-behavior-v26\t")) || "").split("\t");
  if (row.length !== 11) throw new Error(`the register row this witness books is missing or malformed (${row.length} columns)`);
  if (row[1] !== "VERIFIED") throw new Error(`the register calls this row ${row[1]}, not VERIFIED`);
  if (row[4] !== `${legs}+0-${legs}`) {
    throw new Error(`the ledger books "${row[4]}" while the harness declares ${legs} legs - a zero-scenario triple is exactly what row 99 retired`);
  }
  if (row[2] !== String(legs) || row[3] !== "0") {
    throw new Error(`the ledger counters ${row[2]}/${row[3]} disagree with the harness's own ${legs} declared legs`);
  }
  if (!/^github-actions run \d+ \(line5-browser-witness\)$/.test(row[5])) {
    throw new Error(`the row's evidence '${row[5]}' is not a CI witness artifact`);
  }
  // Every selector the walk types must exist in the served tree.
  const used = witnessAttributes(detailsWitness);
  if (used.length < 40) throw new Error(`attribute scan looks broken: ${used.length} attributes`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} details-witness selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/activity-details-behavior-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text.slice(0, 90)}`).join("\n"),
    );
  }
  // Negative control one: a walk that never reads back where the arrow key put DOM focus. The failure
  // this row measured locally (one loaded-host run died on exactly this assertion) has to stay visible.
  const unrefereed = detailsWitness.replace('assert(afterArrow.focused === focused, "the arrow key moved DOM focus in an unhandled way");', "void afterArrow;");
  if (unrefereed === detailsWitness) throw new Error("the focus-referee mutation control no longer matches the walk, so this guard proves nothing");
  if (!missingIn(unrefereed).length) throw new Error("a walk that dropped its focus referee still passes this guard");
  // Negative control two: a selector the pane has never painted must read as dead, not as a passing scan.
  const invented = detailsWitness.replace('"#cp-details [data-details-customize-open]"', '"#cp-details [data-details-customize-sheet]"');
  if (invented === detailsWitness) throw new Error("the selector mutation control no longer matches the walk");
  if (!witnessAttributes(invented).some((item) => item.attr === "details-customize-sheet" && !deleteLiveAttrs.has(item.attr))) {
    throw new Error("the attribute scan cannot see a selector the served tree never defines");
  }
});

const visualWitnessPath = join(webRoot, "e2e", "workspace-visual-acceptance-v26.mjs");
const visualWitness = readFileSync(visualWitnessPath, "utf8").replace(/\r\n/g, "\n");
const visualBootSource = readFileSync(join(repoRoot, "tests", "test_witness_ci_boot_contract.py"), "utf8").replace(/\r\n/g, "\n");
const visualCensusSource = readFileSync(join(repoRoot, "docs", "qa", "tools", "v26-help-parity-audit", "line5-closure-census.mjs"), "utf8").replace(/\r\n/g, "\n");

/**
 * A retired claim may survive in a note only as the sync tool's own provenance carry - `Previously: <old
 * prose>` - and never as something the ledger asserts. Anything before the phrase that is not that marker
 * means the row is being described by prose the scoring instrument did not retire.
 */
const staleClaimAsserted = (note, phrase) => {
  const at = note.indexOf(phrase);
  return at >= 0 && !note.slice(0, at).endsWith("Previously: ");
};

/**
 * Row 100's guard. The ledger's last `0+0-0` booking was `workspace-visual-acceptance-v26`: VERIFIED,
 * counters 0/0, evidence `isolated-log`, note "single-scenario spec, isolated exit code 0 on a fresh
 * --reset database" - prose describing a different harness than the one in the tree, whose walk is six
 * viewport/locale cells of 20 layout assertions each. Row 100 scores the row from a CI artifact and
 * repairs the reason the artifact could never have said anything: a failing cell used to unwind the whole
 * walk, so a red run reported fewer scenarios - every remaining cell carrying an unconditional "pass" -
 * instead of one failed scenario with a message. This test is what keeps that contract from rotting: the
 * cell grid is the scenario count, the ledger books that count, the harness is still under the four boot
 * rules, the census has no zero-scenario row left to excuse, and the walk's selectors still exist.
 */
test("row 100's visual walk keeps six stamped cells, its boot-contract membership, and its booked triple", () => {
  // The grid half. Three viewports times the en/fa pair is the only honest scenario count for this file,
  // because a cell - not an assertion - is what the artifact stamps.
  const viewports = [...visualWitness.matchAll(/\{ width: (\d+), height: (\d+) \}/g)].map((m) => `${m[1]}x${m[2]}`);
  if (viewports.length !== 3) throw new Error(`the walk iterates ${viewports.length} viewports, not the three row 100 books (${viewports.join(", ")})`);
  if (!/for \(const locale of \["en", "fa"\]\)/.test(visualWitness)) {
    throw new Error("the walk no longer iterates the en/fa pair, so the booked cell count is wrong");
  }
  const cells = viewports.length * 2;

  // The instruments the row is booked with. `seal()` has to derive each scenario's status from the cell,
  // and the tail has to fail the harness when a cell failed - otherwise a red walk is a shorter green one.
  const required = [
    'cells.push({ viewport, locale, status: "pass", initial, dialog, afterResize });',
    'cells.push({ viewport, locale, status: "pass", initial, dialog, afterResize, windowSwitch: { reports, restored } });',
    'cells.push({ viewport, locale, status: "fail", error: String(cellError?.message ?? cellError ?? "unknown") });',
    'status: cell.status === "fail" ? "fail" : "pass",',
    'const failedCells = cells.filter((cell) => cell.status === "fail");',
    "assert(failedCells.length === 0,",
    "report.summary = { passed:",
    'seal(cells.some((cell) => cell.status === "fail") ? "failed" : "harness-error");',
    'writeFileSync(join(outDir, "workspace-visual-acceptance-v26.json"), json);',
    "const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();",
    "startManagedRuntime",
  ];
  const missingIn = (source) => required.filter((entry) => !source.includes(entry));
  const missing = missingIn(visualWitness);
  if (missing.length) {
    throw new Error(`the visual walk no longer carries the instruments row 100 books it with:\n${missing.join("\n")}`);
  }

  // The harness is only a CI witness while the boot contract covers it: it must stay in CI_CERTIFIABLE,
  // inside that array's own text, so a removal cannot hide behind an unrelated edit elsewhere in the file.
  const listAt = visualBootSource.indexOf("CI_CERTIFIABLE = [");
  if (listAt < 0) throw new Error("the boot contract no longer declares CI_CERTIFIABLE");
  const listBody = visualBootSource.slice(listAt, visualBootSource.indexOf("\n]", listAt));
  if (!listBody.includes('"workspace-visual-acceptance-v26"')) {
    throw new Error("the visual walk left CI_CERTIFIABLE, so its CI leg is not certifiable under the four boot rules");
  }

  // The census half: row 100 is the retirement of the last zero-scenario booking, so the census must pin
  // the row at the cell count and excuse none - an empty zeroScenario is the whole point of the unit.
  if (!new RegExp(`"workspace-visual-acceptance-v26": "${cells}"`).test(visualCensusSource)) {
    throw new Error(`the closure census does not pin this row at ${cells} verified scenarios`);
  }
  if (!/zeroScenario:\s*\[\s*\]/.test(visualCensusSource)) {
    throw new Error("the census still carries a zero-scenario exemption, which is the class row 100 retired");
  }

  // The register half, read from the ledger rather than from this file's comment.
  const row = (suiteRegisterSource.split("\n").find((line) => line.startsWith("workspace-visual-acceptance-v26\t")) || "").split("\t");
  if (row.length !== 11) throw new Error(`the register row this witness books is missing or malformed (${row.length} columns)`);
  if (row[1] !== "VERIFIED") throw new Error(`the register calls this row ${row[1]}, not VERIFIED`);
  if (row[4] !== `${cells}+0-${cells}`) {
    throw new Error(`the ledger books "${row[4]}" while the walk iterates ${cells} cells - a zero-scenario triple is exactly what row 100 retired`);
  }
  if (row[2] !== String(cells) || row[3] !== "0") {
    throw new Error(`the ledger counters ${row[2]}/${row[3]} disagree with the walk's own ${cells} cells`);
  }
  if (!/^github-actions run \d+ \(line5-browser-witness\)$/.test(row[5])) {
    throw new Error(`the row's evidence '${row[5]}' is not a CI witness artifact`);
  }
  if (!/witnessed in CI on \w{9}: \d+ scenarios, \d+ pass \/ \d+ fail/.test(row[9])) {
    throw new Error("the note does not carry the CI witness claim this row is booked with");
  }
  // The retired prose may survive only where the scoring instrument puts it: as a `Previously:` carry, not as an
  // assertion. Refusing the phrase outright would refuse the sync's own provenance clause.
  if (staleClaimAsserted(row[9], "single-scenario spec")) {
    throw new Error("the note asserts this walk is a single-scenario spec instead of carrying the retired claim after `Previously:`");
  }
  // A re-booking pushes the original claim a level deeper than the carry can show, and the sync replaces the
  // dropped tail with its collapse marker (`scenario-register-row-sync.mjs:477`). So the ledger proves the
  // retirement either by carrying the retired phrase itself or by carrying that marker - never by dropping the
  // story, which is how this row reached `0+0-0` prose in the first place.
  const carriesRetirement = (note) =>
    (note.match(/Previously: /g) || []).length === 1 &&
    (/single-scenario spec/.test(note) || note.includes("(older notes: the history of this file)"));
  if (!carriesRetirement(row[9])) {
    throw new Error("the ledger row no longer carries the retired claim - neither `Previously: single-scenario spec` nor the sync's collapse marker - so this rule reads on nothing");
  }
  // The provenance rule is not vacuous: removing the `Previously:` marker has to break the carry, and the
  // retired phrase written as the row's own claim has to read as an assertion.
  if (carriesRetirement(row[9].replace("Previously: ", ""))) {
    throw new Error("the note provenance control no longer distinguishes an asserted claim from a carried one");
  }
  if (!staleClaimAsserted("a single-scenario spec", "single-scenario spec")) {
    throw new Error("the stale-claim rule stopped reading a bare retired phrase as an assertion");
  }

  // Every selector the walk types must exist in the served tree.
  const used = witnessAttributes(visualWitness);
  if (used.length < 20) throw new Error(`attribute scan looks broken: ${used.length} attributes in a six-cell layout walk`);
  const dead = used.filter((item) => !deleteLiveAttrs.has(item.attr));
  if (dead.length) {
    throw new Error(
      `${dead.length} visual-walk selector(s) match no data-attribute in the served tree:\n` +
        dead.map((d) => `  e2e/workspace-visual-acceptance-v26.mjs:${d.line}  [data-${d.attr}]  ${d.text.slice(0, 90)}`).join("\n"),
    );
  }
  for (const attr of ["details-splitter", "p6-columns-dialog", "reports-page", "gantt-activity-id"]) {
    if (!used.some((item) => item.attr === attr)) {
      throw new Error(`the visual walk no longer types [data-${attr}], so this guard would pass on a different walk`);
    }
  }

  // Negative control one: a walk that pushes only passing cells is the shape row 100 repaired, so removing
  // the failure push has to redden this guard rather than stay green.
  const noFailureCell = visualWitness.replace('cells.push({ viewport, locale, status: "fail", error: String(cellError?.message ?? cellError ?? "unknown") });', "void cellError;");
  if (noFailureCell === visualWitness) throw new Error("the per-cell failure mutation control no longer matches the walk, so this guard proves nothing");
  if (!missingIn(noFailureCell).length) throw new Error("a walk that drops its failing cell still passes this guard");
  // Negative control two: a seal that stamps every scenario "pass" whatever the cell recorded is the other
  // half of the same defect, and it has to be caught too rather than by the cell push alone.
  const unconditionalSeal = visualWitness.replace('status: cell.status === "fail" ? "fail" : "pass",', 'status: "pass",');
  if (unconditionalSeal === visualWitness) throw new Error("the seal-status mutation control no longer matches the walk");
  if (!missingIn(unconditionalSeal).length) throw new Error("a walk that stamps every scenario pass still passes this guard");
  // Negative control three: an unreadable verdict status is a certificate the verdict step cannot open.
  const unreadableSeal = visualWitness.replace('seal(cells.some((cell) => cell.status === "fail") ? "failed" : "harness-error");', 'seal("harness-error");');
  if (unreadableSeal === visualWitness) throw new Error("the verdict-status mutation control no longer matches the walk");
  if (!missingIn(unreadableSeal).length) throw new Error("a walk that seals only harness-error still passes this guard");
  // Negative control four: a selector the shell has never painted must read as dead, not as a passing scan.
  const invented = visualWitness.replace('"[data-details-splitter]"', '"[data-details-splitter-missing]"');
  if (invented === visualWitness) throw new Error("the selector mutation control no longer matches the walk");
  if (!witnessAttributes(invented).some((item) => item.attr === "details-splitter-missing" && !deleteLiveAttrs.has(item.attr))) {
    throw new Error("the attribute scan cannot see a selector the served tree never defines");
  }
});

// ── HS-027 (row 101b): the seventeen rows that contradicted themselves ---------------------------
//
// Seventeen ledger rows carried a `scenarios` triple that disagreed with their own `passed`/`failed` counters -
// in every case a phantom leg, the tally's failed digit beside a `failed` column of 0 - and all seventeen rested on a 2026-12-02/03
// `spec re-run (isolated runtime)` transcript whose own note states the worktree it ran in held 147 to 381 files
// dirty. `tests/test_e2e_harness_register_census.py` documented that refusal in prose. Row 101b re-scored every
// one of them from a downloaded CI artifact on 152042083ac: run 51858102549 (the seventeen-leg batch) for twelve
// of them, run 51867366648 for the two legs its re-witness 51866060963 lost, run 51862043303 for
// `activity-wbs-collapse-v26`, whose leg in that batch was cancelled before its harness step ran, and
// 51858102549 again for the two legs that came back red and stay PARTIAL. A batch carries one conclusion for all
// its legs, so 51858102549 concludes failure on its two reds and the twelve VERIFIED rows that cite it carry
// HS-016's disclosure - the run named, the retained-artifact harvest stated, and a byte-identity claim the gate
// checks against the run's head - which the guard below re-checks from CI. The refusal itself is retired,
// register-wide, with no baseline and no exemption.
//
// This leg guards the half the python census cannot see from CI: the citations the rows carry, the numbers the
// closure census pins, and the scoring instrument's own reach over the batch. It is deliberately not a copy of the
// arithmetic gate - it is the guard that a re-booking which silently reverts to prose, or drops a census pin, or
// leaves a row citing a run that never witnessed it, turns this file red.
test("row 101b's seventeen re-scored rows stay CI-cited, census-pinned and reachable by the sync", () => {
  const REBOOKED = [
    "activities-v26-scenarios", "activity-export-assign-v26", "activity-group-sort-v26", "activity-scope-v26",
    "activity-trace-logic-v26", "activity-wbs-collapse-v26", "administration-v26", "calendars-v26",
    "documents-binary-v26", "exchange-v26", "gantt-calendar-nonworking-toggle-v26", "layout-selector-v26",
    "layout-undo-redo-v26", "progress-history-v26", "project-register-v26", "projects-v26", "workspace-shell-v26",
  ];
  // HS-028 (row 101c) closed the two red legs of this batch: each stale equality became the relation its scenario
  // guards, with the measured cardinality kept as a floor, and run 51929741402 on 4cc492af4 stamped administration
  // 9 pass / 0 fail and exchange 8 pass / 0 fail. `RED` is the shape a leg has to be moved back into for the old
  // assertions below to read again, so it stays declared and empty rather than deleted.
  const RED = [];
  const CLOSED_ON_101C = ["administration-v26", "exchange-v26"];
  const CITE_101C = "github-actions run 51929741402 (line5-browser-witness)";
  const REBOOK_CITE = /^github-actions run (51858102549|51862043303|51867366648|51929741402) \(line5-browser-witness\)$/;
  const DISCLOSED_ON_BATCH = 12;
  const rows = suiteRegisterSource
    .split("\n")
    .filter((line) => line.trim() && !line.startsWith("spec\t"))
    .map((line) => line.split("\t"));
  const byName = new Map(rows.map((r) => [r[0], r]));

  const tripleIsHonest = (r) => {
    const found = /^(\d+)\+(\d+)-(\d+)$/.exec(r[4].trim());
    return !!found
      && Number(found[1]) === Number(r[2])
      && Number(found[2]) === Number(r[3])
      && Number(found[3]) === Number(r[2]) + Number(r[3]);
  };

  for (const stem of REBOOKED) {
    const row = byName.get(stem);
    if (!row) throw new Error(`row 101b re-scored ${stem} and the ledger no longer carries it`);
    if (row.length !== 11) throw new Error(`${stem} carries ${row.length} columns, not the register's 11`);
    if (!REBOOK_CITE.test(row[5])) {
      throw new Error(`${stem} cites '${row[5]}'; the row this unit re-scored has to carry its CI witness run`);
    }
    if (!tripleIsHonest(row)) {
      throw new Error(`${stem} books '${row[4]}' against counters ${row[2]}/${row[3]} - the shape row 101b closed`);
    }
    // The note has to name the head the cited run actually witnessed. Row 101b's fifteen legs all rest on the
    // batch taken at 152042083; the two rows row 101c closed rest on 4cc492af4 and keep that older red in their
    // "Previously:" chain, because a re-booking that silently drops the history it overwrote is the erasure HS-016
    // refuses. The claim is keyed per row rather than batch-wide, which is what makes the guard survive a partial
    // re-run: only the row that moved needs its new head.
    const witnessedHead = CLOSED_ON_101C.includes(stem) ? "4cc492af4" : "152042083";
    if (!new RegExp("witnessed in CI on " + witnessedHead + ":").test(row[9])) {
      throw new Error(`${stem}'s note does not carry the ${witnessedHead} witness claim its evidence cites`);
    }
    if (CLOSED_ON_101C.includes(stem) && !/Previously: Scenario conversion witnessed in CI on 152042083:/.test(row[9])) {
      throw new Error(`${stem}'s re-booking dropped the "Previously:" chain that records the red it closed`);
    }
    const red = RED.includes(stem);
    if (red && row[1] !== "PARTIAL") throw new Error(`${stem} came back red and reads ${row[1]}, not PARTIAL`);
    if (!red && row[1] !== "VERIFIED") throw new Error(`${stem} was witnessed clean and reads ${row[1]}, not VERIFIED`);
    if (!red && row[3] !== "0") throw new Error(`${stem} is VERIFIED with ${row[3]} failures recorded`);
  }

  // The two legs row 101c closed stay closed on the record. The contradiction runs both ways, so both halves are
  // pinned: a cause claiming "(fixed)" beside a PARTIAL row is what row 101b refused, and a cause still reading
  // "open, not fixed" beside a VERIFIED row is the state the sync's rootCauseFor left behind for this unit to
  // hand-close. `(fixed)` is the register's own closed-cause vocabulary.
  for (const stem of CLOSED_ON_101C) {
    const row = byName.get(stem);
    if (row[5] !== CITE_101C) {
      throw new Error(`${stem} no longer cites the run that closed it: '${row[5]}'`);
    }
    if (row[2] !== (stem === "administration-v26" ? "9" : "8")) {
      throw new Error(`${stem} books ${row[2]} passed, not the tally run 51929741402 stamped for it`);
    }
    if (!/\(fixed/.test(row[8])) {
      throw new Error(`${stem} is VERIFIED while its cause carries no '(fixed)' token`);
    }
    if (/open, not fixed/.test(row[8])) {
      throw new Error(`${stem}'s cause still reads "open, not fixed" against a VERIFIED booking`);
    }
    if (!/count-drift|nineteen/.test(row[8])) {
      throw new Error(`${stem}'s cause does not name the measured finding: ${row[8].slice(0, 90)}`);
    }
    if (/^PRODUCT:/.test(row[8])) {
      throw new Error(`${stem} carries the PRODUCT: prefix, which the census reads as a decided scope hold`);
    }
  }

  // HS-016's rule, readable from the cheapest thing CI runs: a VERIFIED row may cite a run that did not conclude
  // success only when its own note names that run, states the retained-artifact harvest and claims byte-identity -
  // the same three tests register-run-claims.mjs makes, the third of them against git rather than a string.
  const runMap = JSON.parse(readFileSync(
    join(repoRoot, "docs", "qa", "tools", "v26-help-parity-audit", "register-run-claims.json"), "utf8",
  ).replace(/\r\n/g, "\n")).runs;
  if (Object.keys(runMap).length < 100) {
    throw new Error("the captured run map is too small to judge the register's citations over");
  }
  const citedRun = (r) => (/^github-actions run (\d+)/.exec(r[5]) || [])[1] || "";
  const undisclosed = (rs) => rs.filter((r) => {
    if (r[1] !== "VERIFIED") return false;
    const run = runMap[citedRun(r)];
    if (!run || (run.status === "completed" && run.conclusion === "success")) return false;
    return !new RegExp("\\bruns?\\s+" + citedRun(r) + "\\b", "i").test(r[9])
      || !/(harvested|retains for run)/i.test(r[9])
      || !/byte-identical/i.test(r[9]);
  }).map((r) => r[0]);
  if (undisclosed(rows).length) {
    throw new Error(`VERIFIED rows rest on a red-conclusion run without disclosing it: ${undisclosed(rows).join(", ")}`);
  }
  const disclosedRows = rows.filter((r) => r[1] === "VERIFIED" && citedRun(r) === "51858102549").map((r) => r[0]);
  if (disclosedRows.length !== DISCLOSED_ON_BATCH) {
    throw new Error(`${disclosedRows.length} VERIFIED rows cite the seventeen-leg batch, not the ${DISCLOSED_ON_BATCH} this unit booked`);
  }

  // The re-dispatched leg says so: one batch, three runs, and a reader has to be able to tell which row came from
  // which without going back to the Actions UI.
  const wbs = byName.get("activity-wbs-collapse-v26");
  if (!/run 51862043303/.test(wbs[5])) {
    throw new Error("the re-dispatched leg's row does not cite run 51862043303 as its witness");
  }
  if (!/Re-dispatched leg/.test(wbs[9])) {
    throw new Error("the re-dispatched leg's note no longer explains why its run differs from the batch's");
  }

  // The closure census has to pin the same numbers the ledger books, or the two instruments disagree by design.
  const censusSource = readFileSync(
    join(repoRoot, "docs", "qa", "tools", "v26-help-parity-audit", "line5-closure-census.mjs"), "utf8",
  ).replace(/\r\n/g, "\n");
  for (const stem of REBOOKED) {
    const row = byName.get(stem);
    const inVerified = new RegExp(`"${stem}": "${row[2]}"`).test(censusSource);
    // Row 101c moved two legs out of the census's partial bucket, so the scan keys on the bucket's shape
    // (a run citation as its value) rather than on the one batch it used to name: a re-opened row citing any
    // witness still reads here, and a row pinned in both buckets at once is the disagreement this checks for.
    const inPartial = new RegExp(`"${stem}": "github-actions run \\d+ \\(line5-browser-witness\\)"`).test(censusSource);
    if (!inVerified && !inPartial) {
      throw new Error(`the census pins neither a verified count nor a partial citation for ${stem}`);
    }
    if (inVerified && inPartial) {
      throw new Error(`${stem} is pinned in both census buckets, so the two instruments no longer decide it`);
    }
    if (RED.includes(stem) && !inPartial) throw new Error(`${stem} is a red leg the census pins as verified`);
    if (!RED.includes(stem) && !inVerified) throw new Error(`${stem} is a clean leg the census pins as partial`);
  }

  // The scoring instrument has to be able to reach every row it books. `activities-v26-scenarios.mjs` ends in
  // `-scenarios.mjs`, so neither the workflow's discovery glob nor the `*-v26.mjs` half of the sync's universe can
  // see it; the row is bookable only because the named half lists it.
  const syncSource = readFileSync(
    join(repoRoot, "docs", "qa", "tools", "v26-help-parity-audit", "scenario-register-row-sync.mjs"), "utf8",
  ).replace(/\r\n/g, "\n");
  const namedAt = syncSource.indexOf("HARNESS_NAMED = [");
  if (namedAt < 0) throw new Error("the sync no longer declares HARNESS_NAMED, so this guard reads on nothing");
  const namedBody = syncSource.slice(namedAt, syncSource.indexOf("\n];", namedAt));
  if (!namedBody.includes('"activities-v26-scenarios"')) {
    throw new Error("activities-v26-scenarios left the sync's named universe, so its row cannot be re-scored from CI");
  }

  // The refusal this unit retired has to stay retired: the census gate asserts the rule register-wide and names no
  // exemption list.
  const gateSource = readFileSync(join(repoRoot, "tests", "test_e2e_harness_register_census.py"), "utf8").replace(/\r\n/g, "\n");
  if (!gateSource.includes("def test_every_row_scores_its_own_counters")) {
    throw new Error("the register-wide triple gate is gone, which re-opens the refusal row 101b closed");
  }

  // Negative controls, so none of the above passes vacuously.
  const mutated = rows.map((r) => (r[0] === "calendars-v26" ? [r[0], r[1], r[2], r[3], "10+1-11", ...r.slice(5)] : r));
  if (mutated.every(tripleIsHonest)) {
    throw new Error("the arithmetic predicate accepts a phantom leg, so the guard above proves nothing");
  }
  const deCited = rows.map((r) => (r[0] === "projects-v26" ? [r[0], r[1], r[2], r[3], r[4], "spec re-run (isolated runtime)", ...r.slice(6)] : r));
  if (deCited.every((r) => !REBOOK_CITE.test(r[5]))) {
    throw new Error("the citation pattern matches nothing, so a row could revert to prose unreported");
  }
  if (deCited.filter((r) => REBOOK_CITE.test(r[5])).length !== REBOOKED.length - 1) {
    throw new Error("the citation pattern does not read the seventeen rows individually");
  }
  const noToken = rows.map((r) => (r[0] === "calendars-v26"
    ? [...r.slice(0, 9), r[9].replace("byte-identical", "identical"), r[10]] : r));
  if (undisclosed(noToken).length === undisclosed(rows).length) {
    throw new Error("the disclosure scan passes a row whose byte-identity claim was removed, so it reads nothing");
  }
  const movedBack = rows.map((r) => (r[0] === "layout-selector-v26"
    ? [...r.slice(0, 5), "github-actions run 51858102549 (line5-browser-witness)", ...r.slice(6)] : r));
  if (!undisclosed(movedBack).includes("layout-selector-v26")) {
    throw new Error("the disclosure scan passes a green row moved back onto the failed batch without disclosing it");
  }
  const droppedPin = censusSource.replace('"layout-selector-v26": "15",\n', "");
  if (droppedPin === censusSource || new RegExp('"layout-selector-v26": "15"').test(droppedPin)) {
    throw new Error("the census-pin scan cannot see a pin being removed");
  }
  // HS-028: the two pins row 101c added are read by the same scan, so plant each one and refuse the guard
  // that would pass on nothing. The first plant renames a tally; the second puts a closed row back in the
  // partial bucket while its green tally stays, which is the both-buckets shape checked above.
  const plantedAdmin = censusSource.replace('"administration-v26": "9",', '"administration-v26": "8",');
  if (plantedAdmin === censusSource) {
    throw new Error("the census carries no administration-v26 tally to guard, so the closed row is unpinnded");
  }
  const adminPin = new RegExp('"administration-v26": "' + byName.get("administration-v26")[2] + '"');
  if (!adminPin.test(censusSource)) {
    throw new Error("the census carries no administration-v26 tally matching its row, so the closed row is unpinnded");
  }
  if (adminPin.test(plantedAdmin)) {
    throw new Error("the census-pin scan cannot see a tally changed under a row");
  }
  const plantedPartial = censusSource.replace(
    '      "monitor-thresholds-v26": "github-actions run 51735996078 (line5-browser-witness)",',
    '      "monitor-thresholds-v26": "github-actions run 51735996078 (line5-browser-witness)",' + "\n" +
      '      "exchange-v26": "github-actions run 51858102549 (line5-browser-witness)",',
  );
  if (plantedPartial === censusSource) {
    throw new Error("the census partial bucket no longer reads the way the scan expects, so a re-opened row could hide");
  }
  if (!new RegExp('"exchange-v26": "github-actions run \\d+ \\(line5-browser-witness\\)"').test(plantedPartial)) {
    throw new Error("the partial-citation scan cannot see a closed row put back in the bucket");
  }
});

// --- HS-028: row 101c's count-drift repair (e2e/exchange-v26.mjs, e2e/administration-v26.mjs) -----
//
// Row 101b re-scored these two harnesses from CI and left them PARTIAL on causes the witness itself
// named: `exchange-v26` pinned the export select to the six datasets EXCHANGE_DATASETS held on
// 2026-12-03, and `administration-v26` pinned the window to four tabs and the permission universe to
// nineteen ids. Measured on the tree this test reads, the product ships sixteen importable datasets
// (src/construction_pm/exchange_application.py:322-343), nineteen Administration tabs
// (apps/web/src/main.ts:916-943) and twenty-one Permission values
// (src/construction_pm/application/authorization.py:25-54, whose two extras are
// project.members.manage and project.settings.manage). Help v26 is silent on all three counts - the
// word "dataset" appears zero times in docs/reference/help/engineering-v26/pages.txt and chapter 12
// prints four tabs of a window later units widened - so under the owner's 2026-12-22 directive the
// repair is not to move the numbers but to stop typing them: each harness now reads the set from the
// route or the declaration that serves it and keeps the measured count as a floor.
//
// This section is the class guard for that decision. It re-measures the three product sets from
// source, demands that the harness floors still equal them - the alarm that fires the day a tab, a
// dataset or a grant ships, which is exactly the day the old snapshots went red unowned - demands that
// the walked subsets really are subsets, and refuses the equality shapes back. HS numbers are a
// shared namespace here: row 101b's own limits paragraph reports HS-027 as claimed twice on main (its
// re-score section and row 36's dialog walk, booked by #2844), and that collision was reported to the
// owner instead of renamed, so this section takes the next free number rather than joining it.

test("row 101c reads the growing sets where the product declares them, and the guard can see a pin", () => {
  const lf = (text) => text.replace(/\r\n/g, "\n");
  const read = (path) => lf(readFileSync(path, "utf8"));
  const exchange = read(join(webRoot, "e2e", "exchange-v26.mjs"));
  const administration = read(join(webRoot, "e2e", "administration-v26.mjs"));

  // The product side, parsed now rather than remembered.
  const mainSource = read(join(webRoot, "src", "main.ts"));
  const tabBlock = /const ADMIN_TAB_KEYS = new Set<string>\(\[([\s\S]*?)\]\);/.exec(mainSource);
  if (!tabBlock) {
    throw new Error("main.ts no longer declares ADMIN_TAB_KEYS as a Set literal, so the tab floor has nothing to be measured against");
  }
  const tabKeys = [...tabBlock[1].matchAll(/^\s*"([a-z-]+)",$/gm)].map((match) => match[1]);
  const exchangePy = read(join(repoRoot, "src", "construction_pm", "exchange_application.py"));
  const datasetBlock = /EXCHANGE_DATASETS: dict\[str, dict\[str, Any\]\] = \{([\s\S]*?)\n\}/.exec(exchangePy);
  if (!datasetBlock) {
    throw new Error("exchange_application.py no longer declares EXCHANGE_DATASETS as a literal mapping");
  }
  const datasetKeys = [...datasetBlock[1].matchAll(/^ {4}"([a-z_]+)": \{/gm)].map((match) => match[1]);
  const authzPy = read(join(repoRoot, "src", "construction_pm", "application", "authorization.py"));
  const permissionBlock = /class Permission\(str, Enum\):\n([\s\S]*?)\n\n/.exec(authzPy);
  if (!permissionBlock) {
    throw new Error("authorization.py no longer opens with the Permission enum, so the matrix has no declared universe to mirror");
  }
  const permissionIds = [...permissionBlock[1].matchAll(/^ {4}[A-Z_]+ = "([a-z.]+)"$/gm)].map((match) => match[1]);
  if (!tabKeys.length || !datasetKeys.length || !permissionIds.length) {
    throw new Error(`the three parses came back empty: ${tabKeys.length}/${datasetKeys.length}/${permissionIds.length}`);
  }

  const quotedList = (source, marker) => {
    const block = new RegExp(`const ${marker} = \\[([^\\]]*)\\]`).exec(source);
    if (!block) throw new Error(`the harness no longer declares ${marker}, so the subset check reads on nothing`);
    return [...block[1].matchAll(/"([^"]+)"/g)].map((match) => match[1]);
  };
  const walkedTabs = quotedList(administration, "walkedTabs");
  const walkedLabels = quotedList(administration, "walkedLabels");
  const canonicalDatasets = quotedList(exchange, "canonicalDatasets");
  const canonicalPermissions = quotedList(administration, "CANONICAL_PERMISSIONS");

  const REQUIRED = {
    exchange: [
      ["the served-catalogue fetch", 'const catalogue = await api(page, "GET", exchangeUrl("/datasets"))'],
      ["the select-to-catalogue mirror", 'state.exportOptions.join(",") === servedDatasets.join(",")'],
      ["the catalogue duplicate guard", "new Set(servedDatasets).size === servedDatasets.length"],
      ["the canonical-core containment", "canonicalDatasets.every((name) => servedDatasets.includes(name))"],
      ["the derived read-only loop", "filter((d) => d.importable === false)"],
      ["the read-only refusal on the derived set", "EXCHANGE_DATASET_READ_ONLY"],
      ["the unknown-dataset refusal", "EXCHANGE_DATASET_UNKNOWN"],
      ["the strip settle budget the Viewer leg earned", '"exchange tabs settled",\n    60000,'],
      ["the exchange settle timing inside the artifact", "tabSettle.push("],
    ],
    administration: [
      ["the walked-tab containment", "walkedTabs.every((key) => servedKeys.includes(key))"],
      ["the walked-tab order", 'servedKeys.filter((key) => walkedTabs.includes(key)).join(",") === walkedTabs.join(",")'],
      ["the initial tab", 'servedKeys[0] === "preferences"'],
      ["the initial selection", 'state.tabs[0].selected === "true"'],
      ["the walked-label containment", "walkedLabels.every((label) => servedLabels.includes(label))"],
      ["the untranslated-label guard", "some((label) => /^[a-z-]+$/.test(label))"],
      ["the permission containment", "CANONICAL_PERMISSIONS.every((id) => servedPermissions.includes(id))"],
      ["the permission duplicate guard", "new Set(servedPermissions).size === servedPermissions.length"],
      ["the sorted-matrix guard", '[...servedPermissions].sort().join(",")'],
      ["the role-subset invariant", "role.permissions.every((id) => servedPermissions.includes(id))"],
      ["the viewer grid containment", "CANONICAL_PERMISSIONS.every((id) => renderedPermissions.includes(id))"],
      ["the viewer grid floor", "renderedPermissions.length >= CANONICAL_PERMISSIONS.length"],
      ["the settle budget the measurement earned", '"administration tabs settled",\n    60000,'],
      ["the settle timing inside the artifact", "tabSettle.push("],
      ["the read settle the remount earned", "administration window painted for"],
      ["the read settle timing inside the artifact", "windowSettle.push("],
      ["the branding rule still names the marks", String.raw`/oracle|primavera|\bp6\b/i`],
      ["the branding rule masks read-back URLs only", String.raw`state.bodyText.replace(/https?:\/\/\S+/g, " ")`],
      ["the notice is read from an observer, not a node poll", "window.__adminNoticeObserver = new MutationObserver(record)"],
      ["the notice wait's budget", '"preference save notice",\n    30000,'],
      ["the notice samples inside the artifact", "saveNotice.push("],
    ],
  };
  const FORBIDDEN = {
    exchange: [
      ["a typed dataset equality", "state.exportOptions.length === canonicalDatasets.length"],
      ["the pre-expansion registry cite", /exchange_application\.py:12[0-9]\b/],
      ["a pinned read-only dataset name", "risksReadOnly"],
      ["a claim that a shipped dataset is not importable", "importable=False"],
    ],
    administration: [
      ["a four-tab pin", "state.tabs.length === 4"],
      ["a typed tab-key equality", 'tab).key).join(",") === "'],
      ["a typed Persian label equality", 'tab).label).join(",") === "'],
      ["a permission-universe equality", "permissions.length === CANONICAL_PERMISSIONS.length"],
      ["a scenario reading the window without the settle", "= await page.evaluate(pageState)"],
      ["a node poll for the save notice", 'notice?.dataset.state === "ok" && notice.textContent.includes("Preferences saved")'],
    ],
  };
  const hits = (source, needle) => (typeof needle === "string" ? source.includes(needle) : needle.test(source));
  const scan = (source, side) => [
    ...REQUIRED[side].filter(([, needle]) => !hits(source, needle)).map(([label]) => `missing ${label}`),
    ...FORBIDDEN[side].filter(([, needle]) => hits(source, needle)).map(([label]) => `restored ${label}`),
  ];
  const floors = (source, side) => {
    const out = [];
    if (side === "exchange") {
      const at = /servedDatasets\.length >= (\d+)/.exec(source);
      out.push(["the dataset floor", at ? Number(at[1]) : -1, datasetKeys.length]);
    } else {
      for (const [label, pattern, product] of [
        ["the tab floor", /state\.tabs\.length >= (\d+)/, tabKeys.length],
        ["the Persian tab floor", /servedLabels\.length >= (\d+)/, tabKeys.length],
      ]) {
        const at = pattern.exec(source);
        out.push([label, at ? Number(at[1]) : -1, product]);
      }
    }
    return out;
  };
  const floorProblems = (source, side) => floors(source, side)
    .filter(([, measured, product]) => measured !== product)
    .map(([label, measured, product]) => `${label} reads ${measured}, the product declares ${product}`);

  for (const [side, source] of [["exchange", exchange], ["administration", administration]]) {
    const problems = scan(source, side);
    if (problems.length) throw new Error(`${side}-v26.mjs: ${problems.join("; ")}`);
    const off = floorProblems(source, side);
    if (off.length) {
      throw new Error(`${side}-v26.mjs: ${off.join("; ")} - the floor is the measured count, so raise it and re-witness the row`);
    }
  }

  // The subsets the two harnesses walk have to be subsets of what the product declares, in order.
  if (!canonicalDatasets.every((name) => datasetKeys.includes(name))) {
    throw new Error(`the exchange harness walks datasets the registry does not declare: ${
      canonicalDatasets.filter((name) => !datasetKeys.includes(name)).join(",")}`);
  }
  if (!walkedTabs.every((key) => tabKeys.includes(key))) {
    throw new Error(`the administration harness walks tabs outside ADMIN_TAB_KEYS: ${
      walkedTabs.filter((key) => !tabKeys.includes(key)).join(",")}`);
  }
  if (walkedTabs.join(",") !== tabKeys.filter((key) => walkedTabs.includes(key)).join(",")) {
    throw new Error(`the harness's walked tab order is not the window's: ${walkedTabs.join(",")}`);
  }
  if (walkedLabels.length !== walkedTabs.length) {
    throw new Error(`${walkedLabels.length} Persian labels for ${walkedTabs.length} walked tabs`);
  }
  if (!canonicalPermissions.every((id) => permissionIds.includes(id))) {
    throw new Error(`the harness names permissions the enum does not declare: ${
      canonicalPermissions.filter((id) => !permissionIds.includes(id)).join(",")}`);
  }

  // Negative controls: every clause above has to bite on the shape it exists to refuse.
  const bitten = (plant, side, expected) => {
    if (plant === (side === "exchange" ? exchange : administration)) {
      throw new Error(`the ${side} plant matched nothing, so ${expected} reads on nothing`);
    }
    const problems = scan(plant, side).join("; ");
    if (!problems.includes(expected)) {
      throw new Error(`the ${side} scan passes a planted ${expected}: ${problems || "clean"}`);
    }
  };
  bitten(exchange.replace('state.exportOptions.join(",") === servedDatasets.join(",")',
    "state.exportOptions.length === canonicalDatasets.length"), "exchange", "the select-to-catalogue mirror");
  bitten(exchange.split("EXCHANGE_DATASET_UNKNOWN").join("EXCHANGE_DATASET_REMOVED"), "exchange", "the unknown-dataset refusal");
  bitten(exchange.replace("filter((d) => d.importable === false)",
    "filter((d) => d.importable === false) // risks importable=False in the pre-expansion registry"),
    "exchange", "a claim that a shipped dataset is not importable");
  bitten(administration.replace("walkedTabs.every((key) => servedKeys.includes(key))", "state.tabs.length === 4"),
    "administration", "the walked-tab containment");
  bitten(administration.replace('walkedLabels.every((label) => servedLabels.includes(label))',
    'state.tabs.map((tab) => tab.label).join(",") === "whatever"'), "administration", "the walked-label containment");
  bitten(administration.replace("role.permissions.every((id) => servedPermissions.includes(id))", "true"),
    "administration", "the role-subset invariant");
  bitten(administration.replace("renderedPermissions.length >= CANONICAL_PERMISSIONS.length",
    "renderedPermissions.length === CANONICAL_PERMISSIONS.length"), "administration", "the viewer grid floor");
  bitten(administration.replace('"administration tabs settled",\n    60000,', '"administration tabs settled",'),
    "administration", "the settle budget the measurement earned");
  bitten(administration.replace('const state = await readState(page, "02 saved row");',
    "const state = await page.evaluate(pageState);"),
    "administration", "a scenario reading the window without the settle");
  bitten(administration.replace("windowSettle.push({ stage, ms });", "// timing dropped"),
    "administration", "the read settle timing inside the artifact");
  bitten(exchange.replace('"exchange tabs settled",\n    60000,', '"exchange tabs settled",'),
    "exchange", "the strip settle budget the Viewer leg earned");
  bitten(administration.replace(String.raw`/oracle|primavera|\bp6\b/i.exec(copy)`, "/nothing-a-guard-would-see/i.exec(copy)"),
    "administration", "the branding rule still names the marks");
  bitten(administration.replace(String.raw`state.bodyText.replace(/https?:\/\/\S+/g, " ")`, "state.bodyText"),
    "administration", "the branding rule masks read-back URLs only");
  bitten(administration.replace("window.__adminNoticeObserver = new MutationObserver(record);", "// observer dropped"),
    "administration", "the notice is read from an observer, not a node poll");
  bitten(administration.replace('"preference save notice",\n    30000,', '"preference save notice",'),
    "administration", "the notice wait's budget");
  bitten(administration.replace("/saved|not saved/i.test(entry.text)",
    'notice?.dataset.state === "ok" && notice.textContent.includes("Preferences saved")'),
  "administration", "a node poll for the save notice");
  bitten(administration.replace("saveNotice.push({", "noticeSamples.push({"),
    "administration", "the notice samples inside the artifact");

  // A floor that no longer matches its source is the drift this row was booked for: an old number has
  // to read as a problem, and so has a product set that grows without the harness noticing.
  const staleFloor = administration.replace("state.tabs.length >= 19", "state.tabs.length >= 4");
  const stale = floorProblems(staleFloor, "administration");
  if (!stale.some((line) => line.startsWith("the tab floor"))) {
    throw new Error(`the floor check passes a restored four-tab snapshot: ${stale.join("; ") || "clean"}`);
  }
  if (floorProblems(administration, "administration").length) {
    throw new Error("the floor check disagrees with itself on the shipped harness");
  }
  const strayTab = administration.replace('"matrix", "periods"];', '"matrix", "not-a-tab"];');
  if (strayTab === administration) {
    throw new Error("the stray-tab plant matched nothing, so the walked-tab list is not where this check reads it");
  }
  if (quotedList(strayTab, "walkedTabs").every((key) => tabKeys.includes(key))) {
    throw new Error("the ADMIN_TAB_KEYS parse cannot see a walked tab leaving the window's set");
  }
});

// --- HS-027: row 36's dialog walk (e2e/dialog-open-state-v26.mjs) -------------------------------
//
// The row booked `PARTIAL 0+1-1` on `1: ASSERTION_FAILED: dialog.resource-codes: no element bound to the
// command`, and because the harness seals on the first refusal the other nine scenarios never ran. The
// ledger called that a workspace-shell finding; measured against the sources it is this harness's own
// premise. Seven of the eight ids the walk clicks are bound by a `command: "…"` row inside
// workspace-desktop-shell.ts, so the menubar markup carries them whether or not a menu is open and
// whether or not anything is displayed. `dialog.resource-codes` is not: its only binding is the
// Dictionaries toolbar Resource Codes row (workspace-toolbar-registry.ts:495 ends in
// run("dialog.resource-codes"), and workspace-toolbar-view.ts:88 paints that target as the button
// data-desktop-command), and Help v26 prints of that toolbar "By default, this toolbar is not
// displayed" (docs/reference/help/engineering-v26/pages.txt:4300, the section opening at :4296) - shipped as
// CB-62b's
// `defaultVisible: false` on the family at workspace-toolbar-registry.ts:68. So no element could ever
// answer that click on a first-run workspace: the witness has to take the operator step Help documents
// (View > Toolbars, pages.txt:2341-2345) before the command is bound at all.
//
// This section is the class guard: every command the walk clicks is either bound by a shipped menu row
// or declares the rail family that binds it, and a declared family must really be hidden by the shipped
// default, really paint a row running that command, and really be displayed by the harness own code.
// The four negative controls keep the guard from rotting back into the assumption that broke the row.

const dialogWalkPath = join(webRoot, "e2e", "dialog-open-state-v26.mjs");
const toolbarRegistryPath = join(webRoot, "src", "workspace-toolbar-registry.ts");
const desktopShellPath = join(webRoot, "src", "workspace-desktop-shell.ts");
const dialogWalk = readFileSync(dialogWalkPath, "utf8");
const toolbarRegistry = readFileSync(toolbarRegistryPath, "utf8");
const desktopShell = readFileSync(desktopShellPath, "utf8");

/** The WINDOWS table read as source: command, dialog key, and the toolbar it must display first. */
function walkTable(source) {
  const start = source.indexOf("const WINDOWS = [");
  if (start < 0) throw new Error("the dialog walk no longer declares a WINDOWS table");
  const body = source.slice(start, source.indexOf("];", start));
  return [...body.matchAll(/\{\s*command:\s*"([^"]+)"\s*,\s*dialog:\s*"([^"]+)"\s*(?:,\s*toolbar:\s*"([^"]+)")?\s*\}/g)]
    .map((m) => ({ command: m[1], dialog: m[2], toolbar: m[3] ?? null }));
}

/** Command ids the menubar binds on its own rows and shortcuts, independent of any displayed toolbar. */
function menuBoundCommands(source) {
  return new Set([...source.matchAll(/command:\s*"(dialog\.[a-z0-9-]+)"/g)].map((m) => m[1]));
}

/** Rail families the shipped registry hides until the operator displays them (CB-62b lists five). */
function hiddenFamilies(source) {
  const out = new Set();
  for (const line of source.split("\n")) {
    const id = line.match(/\{\s*id:\s*"([a-z0-9-]+)"/)?.[1];
    if (id && line.includes("defaultVisible: false")) out.add(id);
  }
  return out;
}

/** Rail families that paint a row whose action runs `command`, mapped to that row's registry id. */
function familiesBindingCommand(source, command) {
  const out = new Map();
  const needle = `run("${command}")`;
  for (let at = source.indexOf(needle); at !== -1; at = source.indexOf(needle, at + 1)) {
    const start = source.lastIndexOf("cmd(", at);
    if (start < 0) continue;
    const call = source.slice(start, at + needle.length);
    const families = call.match(/\[\s*([^\]]*?)\s*\]\s*,\s*run\(/);
    if (!families) continue;
    const rowId = call.match(/cmd\(\s*"([^"]+)"/)?.[1] ?? "";
    for (const family of [...families[1].matchAll(/"([^"]+)"/g)].map((m) => m[1])) out.set(family, rowId);
  }
  return out;
}

/** Every way this walk could click something the served tree never binds. */
function walkProblems(source) {
  const menuBound = menuBoundCommands(desktopShell);
  const hidden = hiddenFamilies(toolbarRegistry);
  const problems = [];
  for (const entry of walkTable(source)) {
    const bound = menuBound.has(entry.command);
    if (!entry.toolbar) {
      if (!bound) problems.push(`${entry.command}: bound by no menu row, so only a toolbar binds it - the entry must declare that family`);
      continue;
    }
    if (bound) problems.push(`${entry.command}: a menu row binds it as well, so the declared ${entry.toolbar} show step is dead weight that proves nothing`);
    if (!hidden.has(entry.toolbar)) problems.push(`${entry.command}: ${entry.toolbar} is not a family the shipped registry hides by default, so displaying it is not the step this command needs`);
    if (!familiesBindingCommand(toolbarRegistry, entry.command).has(entry.toolbar)) problems.push(`${entry.command}: the ${entry.toolbar} family paints no rail row whose action runs it`);
    if (!source.includes('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="view.rail-toolbar-${familyId}"]')) {
      problems.push(`${entry.command}: the walk declares ${entry.toolbar} but ticks no View > Toolbars flyout row keyed by the family it is shown`);
    }
  }
  if (!/for \(const \{ command, dialog, toolbar \} of WINDOWS\)/.test(source)) {
    problems.push("scenario 1 no longer reads the toolbar field out of the WINDOWS entries, so a declaration would go unread");
  }
  if (!source.includes("await showToolbar(page, toolbar, command)")) {
    problems.push("the walk declares toolbars but never displays one before openWindow");
  }
  return problems;
}

test("row 36 dialog walk clicks only commands the served tree binds, or shows the toolbar that binds them", () => {
  const table = walkTable(dialogWalk);
  if (table.length !== 8) throw new Error(`the WINDOWS scan looks broken: ${table.length} entries, expected the eight dialog families`);
  if (menuBoundCommands(desktopShell).size < 5) throw new Error(`the menu binding scan looks broken: ${menuBoundCommands(desktopShell).size} ids`);
  if (hiddenFamilies(toolbarRegistry).size < 5) throw new Error(`the hidden-family scan looks broken: ${hiddenFamilies(toolbarRegistry).size} families`);
  const declared = table.filter((entry) => entry.toolbar).map((entry) => `${entry.command}=${entry.toolbar}`);
  if (declared.length !== 1 || declared[0] !== "dialog.resource-codes=dictionaries") {
    throw new Error(`the walk toolbar declarations moved off the measured shape: ${JSON.stringify(declared)}`);
  }
  const problems = walkProblems(dialogWalk);
  if (problems.length) {
    throw new Error(`${problems.length} dialog-walk binding(s) the served tree cannot answer:\n${problems.map((p) => `  ${p}`).join("\n")}`);
  }

  // Control one: the exact shape that booked row 36 red - the entry clicks a toolbar-only command
  // without declaring the family. Removing the declaration has to redden this guard.
  const undeclared = dialogWalk.replace(
    '{ command: "dialog.resource-codes", dialog: "resource-codes", toolbar: "dictionaries" }',
    '{ command: "dialog.resource-codes", dialog: "resource-codes" }',
  );
  if (undeclared === dialogWalk) throw new Error("the undeclared-toolbar control no longer matches the walk");
  if (!walkProblems(undeclared).some((p) => p.includes("must declare that family"))) {
    throw new Error("a walk that clicks dialog.resource-codes with no toolbar declared still passes this guard");
  }

  // Control two: a family that is not hidden by default cannot be the reason a command is unbound.
  const wrongFamily = dialogWalk.replace('toolbar: "dictionaries"', 'toolbar: "tools"');
  if (wrongFamily === dialogWalk) throw new Error("the wrong-family control no longer matches the walk");
  if (!walkProblems(wrongFamily).some((p) => p.includes("not a family the shipped registry hides"))) {
    throw new Error("declaring an always-visible family as the show step still passes this guard");
  }

  // Control three: a menu-bound command must not smuggle in a show step, which would let the witness
  // pass on a state no operator had to reach.
  const extraStep = dialogWalk.replace('{ command: "dialog.summarize", dialog: "summarize" }', '{ command: "dialog.summarize", dialog: "summarize", toolbar: "find" }');
  if (extraStep === dialogWalk) throw new Error("the dead-weight control no longer matches the walk");
  if (!walkProblems(extraStep).some((p) => p.includes("dead weight"))) {
    throw new Error("a show step on a menu-bound command still passes this guard");
  }

  // Control four: a command id the sources never run is dead, whatever the entry declares.
  const invented = dialogWalk.replace('{ command: "dialog.resource-codes", dialog: "resource-codes"', '{ command: "dialog.resource-codes-absent", dialog: "resource-codes"');
  if (invented === dialogWalk) throw new Error("the invented-command control no longer matches the walk");
  if (!walkProblems(invented).some((p) => p.includes("paints no rail row"))) {
    throw new Error("a command id no rail row runs still passes this guard");
  }
});


test("row 101d settles the two witness reads on what they claim, and the cost is recorded", () => {
  const lf = (text) => text.replace(/\r\n/g, "\n");
  const read = (path) => lf(readFileSync(path, "utf8"));
  const progress = read(join(webRoot, "e2e", "progress-history-v26.mjs"));
  const layout = read(join(webRoot, "e2e", "layout-selector-v26.mjs"));

  // Two identical-byte rep pairs on 5f254473c were measured before this test existed: the pair agreed on
  // the scenario they died in, while two dispatches of the same sha on the runner (52024837400,
  // 52024847097) came back green - so the variance is host-bound, and a read that samples between paints
  // is what turns it into a red. Each clause below is the shape that makes the red name a number instead.
  const REQUIRED = {
    progress: [
      ["the settle takes the count the scenario claims", "async function readProgress(page, expectRows = null) {"],
      ["the panel/document mirror clause survives", "if (inPanel !== total) return false;"],
      ["the count is asserted, not assumed", "return ${expectRows === null ? \"true\" : `total >= ${expectRows}`};"],
      ["the settle budget the measurement earned", "event rows`,\n    60000,"],
      ["the row paint budget the locale leg earned", "activityId} painted`,\n    60000,"],
      ["the history settle inside the artifact", "settles.push({ at: new Date().toISOString(), role: \"history\""],
      ["the row settle inside the artifact", "settles.push({ at: new Date().toISOString(), activityId"],
      ["the first update settles on one event", "await readProgress(page, 1);\n      assert(state.historyEventIds[0]"],
      ["the second update settles on two events", "await readProgress(page, 2);\n      assert(state.historyEventIds.join(\",\")"],
      ["the reload read settles on two events", "await readProgress(page, 2);\n      assert(state.historyCount === 2, `history after reload"],
      ["the viewer read settles on two events", "await readProgress(page, 2);\n      assert(state.historyCount === 2, `viewer history"],
      ["the Persian read settles on two events", "await readProgress(page, 2);\n      assert(state.historyCount === 2, `fa history"],
      ["the Persian claim is still an equality", "assert(state.historyCount === 2, `fa history ${state.historyCount}`)"],
      ["the row assert survived the settle", "assert(clicked, `activity row ${activityId} is missing`)"],
    ],
    layout: [
      ["the probe budget before the re-press", "await page.waitFor(isOpen, \"layout menu open\", 8000);"],
      ["the full budget on the unchanged predicate", "await page.waitFor(isOpen, \"layout menu open\", 60000);"],
      ["the press count starts at the one press", "let presses = 1;"],
      ["a single re-press, not a retry loop", "presses += 1;"],
      ["the late red is still raised", "if (late) throw late;"],
      ["the press record inside the artifact", "menuPresses.push("],
      ["the catalogue budget the measurement earned", "\"layout catalogue\", 60000);"],
      ["the catalogue record inside the artifact", "catalogueSettles.push("],
      ["the close is settled on the product's own state", "return !menu || menu.hidden;"],
      ["the close carries the budget it earned", "\"layout menu closed\", 60000);"],
      ["the close record inside the artifact", "menuCloses.push({ at: new Date().toISOString(), ms });"],
      ["the catalogue timeout is numbered, not swallowed", "catalogueSettles.push({ at: new Date().toISOString(), ms, settled: false, afterMs"],
      ["the success record says it settled", "settled: true, options: seen.options"],
      ["the diagnosis re-probes the same predicate", "if ((await page.evaluate(probeCatalogue)).options > 0) afterMs = Date.now() - startedAt;"],
      ["the diagnosis keeps its own bounded window", "const deadline = Date.now() + 30000;"],
      ["the numbered red is still raised", "throw late;\n  }\n  catalogueSettles.push({ at: new Date().toISOString(), ms, settled: true"],
      ["the catalogue claim is unchanged", "assert(menu.options.length === 2, `catalogue shows"],
    ],
  };
  const FORBIDDEN = {
    progress: [
      ["a settle that passes on whatever is attached", "return panel.querySelectorAll(\"[data-progress-history-row]\").length ==="],
      ["a count-asserting read taken without its expectation", "await readProgress(page);\n      assert(state.historyCount === 2"],
      ["a settle budget dropped back to the harness default", "progress history attached to the rebuilt panel\",\n  );"],
    ],
    layout: [
      ["the single-press shape this unit replaced", "assert(opened, \"layout selector trigger is missing\");"],
      ["a menu wait on the harness default budget", "\"layout menu open\");"],
      ["a catalogue record that drops the settled flag", "catalogueSettles.push({ at: new Date().toISOString(), ms, options: seen.options"],
      ["a scenario that ends on a fixed sleep after the trigger click", /data-layout-trigger\]`\)\?\.click\(\)`\);\n\s*await sleep\(300\);/],
      ["a catalogue wait on the harness default budget", "\"layout catalogue\");"],
    ],
  };
  const hits = (source, needle) => (typeof needle === "string" ? source.includes(needle) : needle.test(source));
  const scan = (source, side) => [
    ...REQUIRED[side].filter(([, needle]) => !hits(source, needle)).map(([label]) => `missing ${label}`),
    ...FORBIDDEN[side].filter(([, needle]) => hits(source, needle)).map(([label]) => `restored ${label}`),
  ];
  const NAMES = { progress: "progress-history-v26.mjs", layout: "layout-selector-v26.mjs" };

  for (const side of ["progress", "layout"]) {
    const problems = scan(side === "progress" ? progress : layout, side);
    if (problems.length) throw new Error(`${NAMES[side]}: ${problems.join("; ")}`);
  }
  // Every expectation the harness now settles on has to be the number the scenario then asserts, so the
  // wait cannot become a budget for a claim the test no longer makes.
  const settled = [...progress.matchAll(/readProgress\(page, (\d+)\)/g)].map((match) => Number(match[1]));
  if (settled.join(",") !== "1,2,2,2,2") {
    throw new Error(`the settled reads carry the expectation list ${settled.join(",")} instead of 1,2,2,2,2`);
  }

  const bitten = (plant, side, expected, label) => {
    const original = side === "progress" ? progress : layout;
    if (plant === original) throw new Error(`the ${label} plant matched nothing, so ${expected} reads on nothing`);
    const problems = scan(plant, side).join("; ");
    if (!problems.includes(expected)) {
      throw new Error(`the ${side} scan passes a planted ${expected}: ${problems || "clean"}`);
    }
  };
  bitten(progress.replace("return ${expectRows === null ? \"true\" : `total >= ${expectRows}`};", "return true;"),
    "progress", "the count is asserted, not assumed", "count-clause");
  bitten(progress.replace("event rows`,\n    60000,", "event rows`,"),
    "progress", "the settle budget the measurement earned", "history-budget");
  bitten(progress.replace("await readProgress(page, 2);\n      assert(state.historyCount === 2, `fa history",
    "await readProgress(page);\n      assert(state.historyCount === 2, `fa history"),
    "progress", "a count-asserting read taken without its expectation", "fa-expectation");
  bitten(progress.replace("settles.push({ at: new Date().toISOString(), role: \"history\", ms: Date.now() - startedAt, expectRows });",
    "// timing dropped"),
    "progress", "the history settle inside the artifact", "history-record");
  bitten(layout.replace("await page.waitFor(isOpen, \"layout menu open\", 8000);",
    "const opened = true;\n  assert(opened, \"layout selector trigger is missing\");\n  await page.waitFor(isOpen, \"layout menu open\");"),
    "layout", "the single-press shape this unit replaced", "menu-shape");
  bitten(layout.replace("\"layout catalogue\", 60000);", "\"layout catalogue\");"),
    "layout", "a catalogue wait on the harness default budget", "catalogue-budget");
  bitten(layout.replace("const deadline = Date.now() + 30000;", "const deadline = Date.now();"),
    "layout", "the diagnosis keeps its own bounded window", "diag-window");
  bitten(layout.replace("if ((await page.evaluate(probeCatalogue)).options > 0) afterMs = Date.now() - startedAt;",
    "await sleep(1000);"),
    "layout", "the diagnosis re-probes the same predicate", "diag-probe");
  bitten(layout.replace("throw late;\n  }\n  catalogueSettles.push({ at: new Date().toISOString(), ms, settled: true",
    "  }\n  catalogueSettles.push({ at: new Date().toISOString(), ms, settled: true"),
    "layout", "the numbered red is still raised", "diag-throw");
  bitten(layout.replace("\"layout menu closed\", 60000);", "\"layout menu closed\");"),
    "layout", "the close carries the budget it earned", "close-budget");
  bitten(layout.replace("menuPresses.push({ at: new Date().toISOString(), ms, presses, open: seen.open, inDom: seen.inDom, hidden: seen.hidden });",
    "// presses dropped"),
    "layout", "the press record inside the artifact", "press-record");
});
/* ------------------------------------------------------------------ *
 * PWRC-21 - an evaluated template that ate its own backslash.
 *
 * `page.evaluate` is handed a string, and here the string is built by a template literal. A template literal
 * resolves escapes before the page ever sees the text. `\s` is not an escape JavaScript knows, so it collapses
 * to the bare letter `s`; `\b` is defined, but as a backspace character rather than a word boundary. The file
 * reads correctly to a human and arrives at the page as something else:
 *
 *     await page.evaluate(`(() => "a  b".replace(/\s+/g, " "))()`)   // the page runs /s+/g, not /\s+/g
 *
 * Nothing about the answer looks broken. It is a trimmed string, and it still reads like a label. Witness run
 * 52045090589 (target `0ff667ab9`) scored `ASSERTION_FAILED: graphics legend is "Graphic", not "Graphics"; the
 * same read held "<legend>Graphics</legend>"` against a page that had painted the plural, because
 * `dialogState` (e2e/project-website-v26.mjs:169,179,187,195,198) was mangling its own input and its two settle
 * reads agreed on the mangled value. That is the fourth deterministic red on ledger row 86, and PWRC-19's
 * `labelDiagnosis` could not explain it because the product had never been wrong: the read was.
 *
 * The same shape sat in three other witnesses. `dictionary-codes-v26.mjs:235-236` reached the page as
 * `/maxs*length/i` and as a pattern delimited by two backspace characters, so scenario 09's absent-control
 * counts could only ever come out 0 - an absence recorded without looking. `top-down-estimation-v26.mjs:1443`
 * lost the class in its gate `/:\s*—/`, which then matched the placeholder line never at all, so the wait
 * returned on its first poll. `preview-e2e.mjs:708` rewrote every `s` in the risk row it reads back.
 *
 * No check could have seen this, because nothing parsed these files. The scan below walks a template the way
 * the engine does - escapes, `${}` nesting and nested backticks honoured, the rules `readTemplateLiteral` was
 * written for - and convicts a page-side regular-expression escape that resolution removes. Only the segments
 * the page receives verbatim are judged: inside `${}` the characters are Node's own expression code, where
 * `/\\s+/g` is a regex literal written the ordinary way and nothing is eaten. The legs under it then *run* the
 * shipped text against a fake host, so the claim is behavioural and the pre-repair read is reproduced rather
 * than remembered.
 */

/** One backslash, spelled once, so the needles below cannot be miscounted through another layer of quoting. */
const BACKSLASH = "\\";
const GRAVE = "`";

/** Measured, one letter at a time: `s S d D w W p P` have no JavaScript escape meaning and lose the backslash
 * outright; `b` is defined, but as U+0008 backspace rather than a word boundary, and `B` collapses to the
 * letter `B`. Every one of those leaves the page's regular expression meaning something else. Other letters are
 * deliberately not convicted: `\n` inside an evaluated string is the newline its author asked for, and scoring
 * it would read half the harnesses as broken with no defect behind it. */
const EATEN_ESCAPE = /(?<!\\)\\([sSdDwWbBpP])/g;

/** The page-visible segments of the template literal whose content starts at `at`. */
function templateLiteralParts(source, at) {
  const parts = [];
  let depth = 0;
  let start = at;
  let i = at;
  const flush = (end) => {
    if (depth === 0 && end > start) parts.push({ text: source.slice(start, end), start });
  };
  while (i < source.length) {
    const c = source[i];
    if (c === BACKSLASH) { i += 2; continue; }
    if (depth === 0) {
      if (c === GRAVE) { flush(i); return { parts, end: i }; }
      if (c === "$" && source[i + 1] === "{") { flush(i); depth = 1; i += 2; start = i; continue; }
    } else {
      if (c === "{") {
        depth += 1;
      } else if (c === "}") {
        depth -= 1;
        start = i + 1;
      } else if (c === GRAVE) {
        const inner = templateLiteralParts(source, i + 1);
        if (inner === null) return null;
        for (const p of inner.parts) parts.push(p);
        i = inner.end;
      }
    }
    i += 1;
  }
  return null;
}

/** Every eaten escape in an evaluated template, with the file line it was written on. */
function eatenEvaluateEscapes(source) {
  const found = [];
  const opener = /\.(evaluate|evaluateHandle|waitFor)\(\s*`/g;
  let hit;
  while ((hit = opener.exec(source))) {
    const read = templateLiteralParts(source, hit.index + hit[0].length);
    if (read === null) continue;
    for (const part of read.parts) {
      for (const m of part.text.matchAll(EATEN_ESCAPE)) {
        found.push({
          line: source.slice(0, part.start + m.index).split("\n").length,
          escape: m[0],
          where: part.text.slice(m.index).split("\n")[0].slice(0, 72),
        });
      }
    }
    opener.lastIndex = read.end + 1;
  }
  return found;
}

/** Resolve characters exactly as a file writes them through the template-literal rule the engine applies. */
function pageVisible(raw) {
  return new Function("return " + GRAVE + raw + GRAVE + ";")();
}

function countOf(text, needle) {
  return text.split(needle).length - 1;
}

test("no witness harness ships an escape its own evaluate template eats", () => {
  const offenders = [];
  for (const [name, source] of harnessSources()) {
    offenders.push(...eatenEvaluateEscapes(source).map((h) => `${name}:${h.line}  ${h.escape}  ${h.where}`));
  }
  if (offenders.length !== 0) {
    throw new Error(
      `page scripts whose template literal removes a regular-expression escape before the page sees it:\n  ${offenders.join("\n  ")}`,
    );
  }
});

test("the eaten-escape scan is not vacuous: it reads the shape the witnesses shipped", () => {
  const broken = 'const read = await page.evaluate(' + GRAVE + '(() => (el.textContent || "").replace(/'
    + BACKSLASH + 's+/g, " ").trim())()' + GRAVE + ');';
  const fixed = 'const read = await page.evaluate(' + GRAVE + '(() => (el.textContent || "").replace(/'
    + BACKSLASH + BACKSLASH + 's+/g, " ").trim())()' + GRAVE + ');';
  if (eatenEvaluateEscapes(broken).length !== 1) throw new Error("the bug shape must be found by the scan");
  if (eatenEvaluateEscapes(fixed).length !== 0) throw new Error("the repaired shape must read clean");

  // The waitFor half, broken across lines the way `top-down-estimation-v26.mjs` writes it.
  const waitBroken = 'await page.waitFor(\n  ' + GRAVE + '(() => !/:' + BACKSLASH + 's*\u2014/.test(t))' + GRAVE + ','
    + '\n  "answer arrives",\n  30000,\n);';
  if (eatenEvaluateEscapes(waitBroken).length !== 1) {
    throw new Error("a multi-line waitFor script must be scanned too");
  }
  // Inside `${}` the text is Node's own code: a regex literal there is written `/\s/` and compiles correctly,
  // so convicting it would report a bug in every harness that filters by pattern before it reads.
  const interpolated = 'await page.evaluate(' + GRAVE + '(() => { const sel = ${JSON.stringify('
    + 'rows.filter((r) => /^row' + BACKSLASH + 'd+$/.test(r.id)))}; return document.querySelector(sel) !== null; })()'
    + GRAVE + ');';
  if (eatenEvaluateEscapes(interpolated).length !== 0) {
    throw new Error("a Node-side regex inside the interpolation is not a page-side eaten escape");
  }
  // An escape that survives as what its author asked for is not this defect.
  const newline = 'await page.evaluate(' + GRAVE + '(() => "a' + BACKSLASH + 'nb".length())' + GRAVE + ');';
  if (eatenEvaluateEscapes(newline).length !== 0) {
    throw new Error("\\n inside an evaluated string is the newline the harness wrote, not an eaten escape");
  }
  // A nested template inside the interpolation must not be mistaken for the end of the call.
  const nested = 'await page.evaluate(' + GRAVE + '(() => { document.querySelector(${JSON.stringify('
    + GRAVE + '${DIALOG} [data-pw-reports-note]' + GRAVE + ')})?.textContent.trim() ?? ""; })()' + GRAVE + ');';
  if (eatenEvaluateEscapes(nested).length !== 0) throw new Error("a nested template must read clean");
  const nestedBroken = 'await page.evaluate(' + GRAVE + '(() => { const sel = ${JSON.stringify('
    + GRAVE + '${DIALOG} [data-x]' + GRAVE + ')}; return document.querySelector(sel)?.textContent.replace(/'
    + BACKSLASH + 's+/g, " "); })()' + GRAVE + ');';
  if (eatenEvaluateEscapes(nestedBroken).length !== 1) {
    throw new Error("nesting must not hide the bug either");
  }
});

test("the scan convicts the text this unit repaired and clears the shipped harnesses", () => {
  const pw = readFileSync(join(webRoot, "e2e", "project-website-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  const goodNeedle = "replace(/" + BACKSLASH + BACKSLASH + "s+/g";
  const badNeedle = "replace(/" + BACKSLASH + "s+/g";
  if (countOf(pw, goodNeedle) !== 13) {
    throw new Error(`expected the thirteen collapse reads this file ships, found ${countOf(pw, goodNeedle)}`);
  }
  if (countOf(pw, badNeedle) !== 0) {
    throw new Error(`${countOf(pw, badNeedle)} read(s) still hand the page a collapsed character class`);
  }
  // Write the same thirteen reads the way the defect had them and the scan must convict all thirteen, no more.
  // PUB-001d moved this pin from eight to thirteen: the Display Properties panel added five collapse reads of
  // its own to `dialogState`, all written the repaired way, so the corpus scan still reports 0 convictions and
  // only the file's own count moved.
  const relapsed = pw.split(goodNeedle).join(badNeedle);
  const hits = eatenEvaluateEscapes(relapsed);
  if (hits.length !== 13) throw new Error(`the relapsed file must convict thirteen reads, it reported ${hits.length}`);
  const lines = hits.map((h) => h.line).sort((a, b) => a - b);
  const wanted = [179, 191, 196, 204, 214, 222, 230, 233, 242, 244, 250, 259, 260];
  if (lines.join(",") !== wanted.join(",")) {
    throw new Error(`the relapsed reads are no longer the thirteen lines this file ships: ${lines.join(",")}`);
  }
});

/* ------------------------------------------------------------------ *
 * The behavioural half. A scan can say the file changed; only running the shipped text can say the page now
 * reads the label it was given. `dialogState` is executed here the way a browser executes it: its template
 * literal is resolved from the shipped source, the resolved string is compiled, and the answer is what the
 * witness would have asserted on. Every selector the read touches is planted, and an unplanned one is an
 * error rather than a null, so a read that starts reaching for a new control cannot pass by being ignored.
 */

class FakeElement {
  constructor(where, props = {}) {
    this.where = where;
    this.textContent = props.textContent ?? "";
    this.outerHTML = props.outerHTML ?? "<legend>" + this.textContent + "</legend>";
    this.attrs = props.attrs ?? {};
    this.dataset = props.dataset ?? {};
    this.checked = props.checked ?? false;
    this.disabled = props.disabled ?? false;
    this.one = props.one ?? null;
    this.all = props.all ?? null;
    this.parent = props.parent ?? null;
    // PUB-001d: the element panel reads controls as controls, not as text, so the host answers tagName/type/
    // value and a class list. A read that reaches for a property the panel does not set gets undefined, which
    // the legs below compare against, rather than a silent null.
    this.tagName = props.tagName ?? null;
    this.type = props.type ?? null;
    this.value = props.value ?? null;
    this.parentElement = props.parentElement ?? null;
    const classes = props.classes ?? [];
    this.classList = { contains: (name) => classes.includes(name) };
  }

  getAttribute(name) {
    return this.attrs[name] ?? null;
  }

  querySelector(selector) {
    if (this.one === null || !(selector in this.one)) {
      throw new Error("FAKE_HOST_MISSING_SELECTOR: " + this.where + " " + selector);
    }
    return this.one[selector];
  }

  querySelectorAll(selector) {
    if (this.all === null || !(selector in this.all)) {
      throw new Error("FAKE_HOST_MISSING_LIST: " + this.where + " " + selector);
    }
    return this.all[selector];
  }

  closest(selector) {
    if (selector !== "label") throw new Error("FAKE_HOST_MISSING_CLOSEST: " + this.where + " " + selector);
    return this.parent;
  }
}

const INDENT = "\n            ";

/** The publisher dialog as the shipped page paints it: legends indented the way the view writes them and
 * labels full of the letter this defect was eating. Row 86's witness compares the two group legends and the
 * report stamp `N row(s)`, so those are the planted values. */
function fakeWebsiteDialog() {
  const reportLabel = new FakeElement("report-label", {
    textContent: "Risk Register" + INDENT + "3 row(s)",
  });
  const reportBox = new FakeElement("report-box", {
    dataset: { pwReport: "risk-register" },
    checked: true,
    parent: reportLabel,
  });
  const graphics = new FakeElement("graphics", {
    one: {
      legend: new FakeElement("graphics-legend", {
        textContent: "\n              Graphics\n            ",
        outerHTML: "<legend>Graphics</legend>",
      }),
      '[data-pw-flag="include_graphics"]': new FakeElement("graphics-flag", { checked: true }),
      "[data-pw-graphics-note]": new FakeElement("graphics-note", {
        textContent: "Graphics are copied" + INDENT + "from the project's layouts.",
      }),
    },
    all: {
      "[data-pw-layout]": [new FakeElement("layout-box", { dataset: { pwLayout: "activity" } })],
      "[data-pw-graphics-empty]": [
        new FakeElement("graphics-empty", { dataset: { pwGraphicsEmpty: "tracking" } }),
      ],
    },
  });
  const reports = new FakeElement("reports", {
    one: {
      legend: new FakeElement("reports-legend", {
        textContent: "\n            Reports" + INDENT,
        outerHTML: "<legend>Reports</legend>",
      }),
      '[data-pw-flag="include_reports"]': new FakeElement("reports-flag", { checked: true }),
      "[data-pw-reports-note]": new FakeElement("reports-note", {
        textContent: "The site carries the project's own reports.",
      }),
      "[data-pw-reports-empty]": null,
    },
    all: { "[data-pw-report]": [reportBox] },
  });
  // The Display Properties panel as the shipped page paints it for site-name (Help's Item field, the eight
  // lines in Help's printed order, the limits sentence, the rule, and a clickable sample area of the tab).
  const splashGroup = new FakeElement("optgroup-splash", { attrs: { label: "Splash screen" } });
  const mainGroup = new FakeElement("optgroup-main", { attrs: { label: "Main Form" } });
  const elementOption = (value, label, group) =>
    new FakeElement("element-option-" + value, { value, textContent: label, parentElement: group });
  const elementLine = (field) =>
    new FakeElement("element-line-" + field, { attrs: { "data-pw-element-line": field } });
  const textControl = (field, answer) =>
    new FakeElement("element-field-" + field, {
      dataset: { pwElementField: field },
      tagName: "INPUT",
      type: "text",
      value: answer,
    });
  const flagControl = (field, on) =>
    new FakeElement("element-field-" + field, {
      dataset: { pwElementField: field },
      tagName: "INPUT",
      type: "checkbox",
      checked: on,
      value: "on",
    });
  const sampleItem = (value, label, selected, style) =>
    new FakeElement("element-sample-" + value, {
      dataset: { pwSampleItem: value },
      classes: selected ? ["cp-website-sample-item", "is-selected"] : ["cp-website-sample-item"],
      attrs: { style },
      textContent: label,
    });
  const elements = new FakeElement("elements", {
    attrs: { "data-state": "ready", "data-pw-selected-element": "site-name" },
    one: {
      legend: new FakeElement("elements-legend", {
        textContent: "\n              Display Properties" + INDENT,
        outerHTML: "<legend>Display Properties</legend>",
      }),
      "[data-pw-elements-unavailable]": null,
      "[data-pw-element-item]": new FakeElement("element-item", {
        tagName: "SELECT",
        value: "site-name",
      }),
      "[data-pw-element-limits]": new FakeElement("element-limits", {
        textContent:
          "The publisher  accepts" + INDENT + "Size 6\u201396 and Location X/Y -200\u20131200 / -200\u2013800. A line left blank keeps the scheme's own value.",
      }),
      "[data-pw-element-rule]": new FakeElement("element-rule", {
        textContent: "Help prints the two Color lines" + INDENT + "in this order, Color then Color, on both tabs.",
      }),
      "[data-pw-sample]": new FakeElement("element-sample-area", { attrs: { "data-tab": "splash" } }),
    },
    all: {
      "[data-pw-element-line]": [
        elementLine("item"),
        elementLine("color"),
        elementLine("location"),
        elementLine("font"),
        elementLine("size"),
        elementLine("format_color"),
        elementLine("bold"),
        elementLine("italic"),
      ],
      "[data-pw-element-item] option": [
        elementOption("site-name", "Site" + INDENT + "name", splashGroup),
        elementOption("splash-text", "Splash text", splashGroup),
        elementOption("description", "Description", splashGroup),
        elementOption("navigation", "Navigation", mainGroup),
        elementOption("page-heading", "Page heading", mainGroup),
        elementOption("table-heading", "Table heading", mainGroup),
        elementOption("body-text", "Body" + INDENT + "text", mainGroup),
      ],
      "[data-pw-element-field]": [
        textControl("color", "#1B3A5C"),
        textControl("x", "12"),
        textControl("y", "-4"),
        new FakeElement("element-field-font", {
          dataset: { pwElementField: "font" },
          tagName: "SELECT",
          value: "",
        }),
        textControl("size", "14"),
        textControl("format_color", "#FFFFFF"),
        flagControl("bold", true),
        flagControl("italic", false),
      ],
      "[data-pw-sample-item]": [
        sampleItem("site-name", "Site name", true, "color: #1B3A5C; font-size: 14pt; font-weight: bold"),
        sampleItem("splash-text", "Splash text", false, ""),
        sampleItem("description", "Description", false, ""),
      ],
    },
  });
  const siteRow = new FakeElement("site-row", {
    attrs: { "data-pw-site-row": "row79-witness-site" },
    one: {
      "[data-pw-open]": new FakeElement("site-open", { attrs: { href: "/sites/row79-witness-site/" } }),
    },
    all: {
      td: [
        new FakeElement("site-cell-0", { textContent: "  row79-witness-site" + INDENT }),
        new FakeElement("site-cell-1", { textContent: "Sites" + INDENT + "(3)" }),
        new FakeElement("site-cell-2", { textContent: "2026-12-21 09:14" }),
      ],
    },
  });
  const schemeRow = new FakeElement("scheme-row", {
    attrs: { "data-pw-scheme-row": "ocean" },
    one: { "[data-pw-delete-scheme]": new FakeElement("scheme-delete", { disabled: true }) },
    all: {
      td: [
        new FakeElement("scheme-cell-0", { textContent: "Ocean" }),
        new FakeElement("scheme-cell-1", { textContent: "Welcome to the sites" }),
        new FakeElement("scheme-cell-2", { textContent: "\u2014" }),
      ],
    },
  });
  const dialog = new FakeElement("dialog", {
    one: {
      "[data-project-website-heading]": new FakeElement("heading", {
        textContent: "Publish" + INDENT + "this project's web  site",
      }),
      "[data-pw-privilege]": new FakeElement("privilege", { textContent: "project_admin" }),
      "[data-pw-divergence]": new FakeElement("divergence", { textContent: "" }),
      "[data-pw-notice]": new FakeElement("notice", {
        textContent: "Stored  schemes" + INDENT + "differ",
        attrs: { "data-state": "ok" },
      }),
      "[data-pw-editing]": new FakeElement("editing", { attrs: { "data-pw-editing": "site-name" } }),
      "[data-pw-empty]": null,
      "[data-pw-graphics]": graphics,
      "[data-pw-reports]": reports,
      "[data-pw-elements]": elements,
      "[data-pw-read-only]": null,
      '[data-pw-action="publish"]': new FakeElement("publish", {}),
    },
    all: {
      "[data-pw-site-row]": [siteRow],
      "[data-pw-scheme-row]": [schemeRow],
    },
  });
  return {
    dialog,
    querySelector(selector) {
      if (selector !== "[data-project-website-dialog]") {
        throw new Error("FAKE_HOST_MISSING_DOCUMENT_SELECTOR: " + selector);
      }
      return dialog;
    },
  };
}

/** The resolved page text of the shipped `dialogState` read, taken from the file that runs in the witness. */
function shippedDialogScript() {
  const source = readFileSync(join(webRoot, "e2e", "project-website-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  const head = source.indexOf("async function dialogState(page) {");
  if (head < 0) throw new Error("dialogState is no longer the shipped read of the publisher dialog");
  const opened = source.indexOf(GRAVE, source.indexOf("page.evaluate(", head));
  const read = templateLiteralParts(source, opened + 1);
  if (read === null) throw new Error("the dialog read is no longer a template the scan can close");
  if (read.parts.length !== 1) {
    throw new Error("the dialog read interpolates now; these legs run one literal template");
  }
  return pageVisible(read.parts[0].text);
}

test("the shipped dialogState hands the page the read the file says, and the labels survive it", () => {
  const script = shippedDialogScript();
  const wanted = 'replace(/' + BACKSLASH + 's+/g, " ")';
  if (countOf(script, wanted) !== 13) {
    // PUB-001d: all thirteen collapse reads live inside dialogState, so this leg and the census above count
    // the same thirteen; the pin moved from eight with them, not because the rule changed.
    throw new Error(`the resolved read should carry thirteen collapse calls, it carries ${countOf(script, wanted)}`);
  }
  const run = (text) => new Function("document", "return (" + text + ")")(fakeWebsiteDialog());
  const state = run(script);

  // Row 86's two red legends, read from the text the witness artifact recorded as painted.
  if (state.graphics.legend !== "Graphics") {
    throw new Error(`graphics legend read as ${JSON.stringify(state.graphics.legend)} off <legend>Graphics</legend>`);
  }
  if (state.reports.legend !== "Reports") {
    throw new Error(`reports legend read as ${JSON.stringify(state.reports.legend)} off <legend>Reports</legend>`);
  }
  // The stamp the ledger row cites, and the collapse the read exists to perform.
  if (state.reports.boxes[0].stamp !== "Risk Register 3 row(s)") {
    throw new Error(`the report stamp read as ${JSON.stringify(state.reports.boxes[0].stamp)}`);
  }
  if (state.graphics.note !== "Graphics are copied from the project's layouts.") {
    throw new Error(`the graphics note read as ${JSON.stringify(state.graphics.note)}`);
  }
  if (state.reports.note !== "The site carries the project's own reports.") {
    throw new Error(`the reports note read as ${JSON.stringify(state.reports.note)}`);
  }
  if (state.heading !== "Publish this project's web site") {
    throw new Error(`the heading read as ${JSON.stringify(state.heading)}`);
  }
  if (state.notice !== "Stored schemes differ") {
    throw new Error(`the notice read as ${JSON.stringify(state.notice)}`);
  }
  if (state.sites[0].cells[0] !== "row79-witness-site" || state.sites[0].cells[1] !== "Sites (3)") {
    throw new Error(`the site row cells read as ${JSON.stringify(state.sites[0].cells)}`);
  }
  if (state.schemes[0].cells[1] !== "Welcome to the sites") {
    throw new Error(`the scheme row cells read as ${JSON.stringify(state.schemes[0].cells)}`);
  }
  // PUB-001d's five new collapse reads: the legend, the limits sentence, the rule, the option label. Same
  // whitespace, same cure — the panel is written on more lines than the two legends row 86 first caught.
  if (state.elements.legend !== "Display Properties") {
    throw new Error(`the element legend read as ${JSON.stringify(state.elements.legend)}`);
  }
  if (state.elements.limits !== "The publisher accepts Size 6–96 and Location X/Y -200–1200 / -200–800. A line left blank keeps the scheme's own value.") {
    throw new Error(`the limits sentence read as ${JSON.stringify(state.elements.limits)}`);
  }
  if (state.elements.rule !== "Help prints the two Color lines in this order, Color then Color, on both tabs.") {
    throw new Error(`the rule sentence read as ${JSON.stringify(state.elements.rule)}`);
  }
  if (state.elements.items[0].label !== "Site name" || state.elements.items[6].label !== "Body text") {
    throw new Error(`the Item options read as ${JSON.stringify(state.elements.items.map((i) => i.label))}`);
  }
  if (
    state.elements.items.filter((i) => i.tab === "Splash screen").length !== 3 ||
    state.elements.items.filter((i) => i.tab === "Main Form").length !== 4
  ) {
    throw new Error(`the Item options lost their tab groups: ${JSON.stringify(state.elements.items)}`);
  }
  // Nothing else about the record moved: the fix cannot have traded one read for a partial one.
  const rest = [
    state.present === true,
    state.privilege === "project_admin",
    state.divergence === "",
    state.noticeState === "ok",
    state.editing === "site-name",
    state.empty === false,
    state.readOnly === false,
    state.publishDisabled === false,
    state.graphics.include === true,
    state.graphics.tickDisabled === false,
    state.graphics.legendHtml === "<legend>Graphics</legend>",
    state.graphics.boxes[0].id === "activity",
    state.graphics.boxes[0].checked === false,
    state.graphics.empty[0] === "tracking",
    state.reports.include === true,
    state.reports.empty === false,
    state.reports.boxes[0].id === "risk-register",
    state.reports.boxes[0].checked === true,
    state.sites[0].id === "row79-witness-site",
    state.sites[0].openHref === "/sites/row79-witness-site/",
    state.schemes[0].id === "ocean",
    state.schemes[0].deleteDisabled === true,
    state.elements.state === "ready",
    state.elements.selected === "site-name",
    state.elements.selectValue === "site-name",
    state.elements.tab === "splash",
    state.elements.lines.join(",") === "item,color,location,font,size,format_color,bold,italic",
    state.elements.controls.length === 8,
    state.elements.controls.find((c) => c.field === "font").answer === "",
    state.elements.controls.find((c) => c.field === "font").kind === "select",
    state.elements.controls.find((c) => c.field === "bold").answer === true,
    state.elements.controls.find((c) => c.field === "italic").answer === false,
    state.elements.unavailable === "",
    state.elements.items.length === 7,
    state.elements.sample.length === 3,
    state.elements.sample[0].selected === true,
    state.elements.sample[1].style === "",
    state.elements.legendHtml === "<legend>Display Properties</legend>",
  ];
  if (rest.some((ok) => !ok)) {
    throw new Error(`the rest of the dialog record changed shape: ${JSON.stringify(state)}`);
  }

  // Mutation control: the same host, the same script, and the escape resolved the way the file used to write
  // it. The witness red is reproduced here rather than quoted from a run, and the newline that survives the
  // collapse is what proves the read had stopped collapsing anything at all.
  const asShipped = script.split(BACKSLASH + "s").join("s");
  if (asShipped === script) throw new Error("the mutation control no longer finds the escape it restores");
  const before = run(asShipped);
  if (before.graphics.legend !== "Graphic" || before.reports.legend !== "Report") {
    throw new Error(`the pre-repair read no longer reproduces run 52045090589: ${JSON.stringify(
      [before.graphics.legend, before.reports.legend])}`);
  }
  if (before.reports.boxes[0].stamp !== "Ri k Regi ter" + INDENT + "3 row( )") {
    throw new Error(`the pre-repair stamp read as ${JSON.stringify(before.reports.boxes[0].stamp)}`);
  }
  if (before.graphics.note.indexOf("\n") < 0) {
    throw new Error("the pre-repair read still collapsed whitespace, so it was not the bug being cured");
  }
  // The panel PUB-001d added carries the same five reads, so the same relapse must break them the same way:
  // an eaten 's' where a collapse was meant to run, and the indentation left in the value.
  if (before.elements.legend !== "Di play Propertie" || before.elements.limits.indexOf("\n") < 0) {
    throw new Error(`the pre-repair element reads no longer relapse: ${JSON.stringify(
      [before.elements.legend, before.elements.limits.slice(0, 40)])}`);
  }
});

test("the other three witnesses now hand the page the pattern their file shows", () => {
  const codes = readFileSync(join(webRoot, "e2e", "dictionary-codes-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  const estimation = readFileSync(
    join(webRoot, "e2e", "top-down-estimation-v26.mjs"), "utf8").replace(/\r\n/g, "\n");
  const rows = readFileSync(join(webRoot, "e2e", "preview-e2e.mjs"), "utf8").replace(/\r\n/g, "\n");
  const B = BACKSLASH;

  // Each repaired literal, in the form the file holds it, once: the scan proves the shape and these pins prove
  // the line the unit set out to touch is still the line that reads.
  const maxlenGood = "/max" + B + B + "s*length/i";
  const deleteGood = "/" + B + B + "bdelete" + B + B + "b|" + B + B + "bremove" + B + B + "b/i";
  const gateGood = "!/:" + B + B + "s*\u2014/";
  const collapseGood = "replace(/" + B + B + "s+/g, \" \").trim()";
  if (countOf(codes, maxlenGood) !== 1 || countOf(codes, deleteGood) !== 1) {
    throw new Error("the dictionary-codes absence probes are no longer the two repaired literals");
  }
  if (countOf(estimation, gateGood) !== 1) throw new Error("the units-answer gate is no longer the repaired literal");
  const aiwRow = "row: document.querySelector('[data-risk=\"R-AIW-1\"]')?.textContent?." + collapseGood + " ?? null";
  if (countOf(rows, aiwRow) !== 1) {
    throw new Error("the AIW row read is no longer the repaired collapse on the line this unit touched");
  }
  for (const [name, source, bad] of [["dictionary-codes", codes, "/max" + B + "s*length/i"],
    ["top-down-estimation", estimation, "!/:" + B + "s*\u2014/"], ["preview-e2e", rows, collapseGood.replace("/" + B + B, "/" + B)]]) {
    if (countOf(source, bad) !== 0) throw new Error(`${name} still writes the eaten form`);
  }

  // Scenario 09 counts controls Help draws that this contract cannot store. The count is only worth what the
  // probe can see, so each probe is compiled from the text the page receives.
  const maxlen = pageVisible(maxlenGood);
  if (maxlen !== "/max" + B + "s*length/i") throw new Error(`unexpected resolved probe ${maxlen}`);
  const maxLength = new Function("return " + maxlen)();
  if (!maxLength.test("Max Length") || !maxLength.test("maxlength")) {
    throw new Error(`the repaired max-length probe cannot see either spelling: ${maxlen}`);
  }
  const maxlenBefore = new Function("return " + pageVisible("/max" + B + "s*length/i"))();
  if (maxlenBefore.test("Max Length")) {
    throw new Error("the pre-repair probe still saw a spaced label, so the count was never narrowed");
  }
  if (!maxlenBefore.test("maxlength")) {
    throw new Error("the pre-repair probe reads as something other than the glued pattern the file said");
  }

  const deletion = pageVisible(deleteGood);
  if (deletion !== "/" + B + "bdelete" + B + "b|" + B + "bremove" + B + "b/i") {
    throw new Error(`unexpected resolved delete probe ${JSON.stringify(deletion)}`);
  }
  const del = new Function("return " + deletion)();
  if (!del.test("Delete selected code") || !del.test("Remove") || del.test("Deleting")) {
    throw new Error(`the repaired delete probe lost its word boundaries: ${deletion}`);
  }
  // Written the way the file had it, `\b` reached the page as U+0008 rather than as a boundary, so no label
  // of any shape could ever have been counted: scenario 09's zero was vacuous, not observed.
  const delBefore = new Function("return " + pageVisible("/" + B + "bdelete" + B + "b|" + B + "bremove" + B + "b/i"))();
  if (delBefore.test("Delete selected code") || delBefore.test("Remove")) {
    throw new Error("the pre-repair delete probe still matched, so the absence claim was not the defect");
  }
  if (delBefore.source.indexOf("\u0008") < 0) {
    throw new Error(`the pre-repair delete probe reads as ${JSON.stringify(delBefore.source)}, not backspaces`);
  }

  // The estimation wait runs while the answer still holds its placeholder. A gate that cannot match the
  // placeholder answers on its first poll, which is the shape a witness passes without ever looking.
  const gate = pageVisible(gateGood.slice(1));
  if (gate !== "/:" + B + "s*\u2014/") throw new Error(`unexpected resolved gate ${JSON.stringify(gate)}`);
  const waiting = new Function("return " + gate)();
  if (!waiting.test("Estimated Units: \u2014 the product")) {
    throw new Error(`the repaired gate cannot see an unanswered line: ${gate}`);
  }
  if (waiting.test("Estimated Units: 12 — the product")) {
    throw new Error("the repaired gate reads an answered line as unanswered, so the wait would never end");
  }
  const gateBefore = new Function("return " + pageVisible("/:" + B + "s*\u2014/"))();
  if (gateBefore.test("Estimated Units: \u2014 the product")) {
    throw new Error("the pre-repair gate still saw the placeholder, so the early return was never the defect");
  }
  if (!gateBefore.test("Estimated Units:s\u2014")) {
    throw new Error(`the pre-repair gate reads as ${JSON.stringify(gateBefore.source)}, not the collapsed pattern`);
  }

  // The AIW row read collapses the stored row before the assertion compares it.
  const collapse = pageVisible(collapseGood);
  const apply = new Function("text", "return text." + collapse + ";");
  const sample = "R-AIW-1\n      Mitigate  slips\n";
  if (apply(sample) !== "R-AIW-1 Mitigate slips") {
    throw new Error(`the repaired row read came back as ${JSON.stringify(apply(sample))}`);
  }
  const applyBefore = new Function("text", "return text." + pageVisible(collapseGood.replace(B + B, B)) + ";");
  if (applyBefore(sample) !== "R-AIW-1\n      Mitigate   lip") {
    throw new Error(`the pre-repair row read came back as ${JSON.stringify(applyBefore(sample))}`);
  }
});
