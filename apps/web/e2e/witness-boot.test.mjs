/**
 * CB-50 — unit checks for e2e/witness-boot.mjs and for the harnesses converted with it.
 *
 * These are the tests that do NOT need a browser: the gate's counting rule, the report stamp, and the
 * static shape every converted harness must keep (boots, releases the runtime from a teardown that every exit
 * path reaches, stamps its verdict before it serialises, and no longer names a magic port in code or in its
 * Usage prose). Two teardown shapes are checked, because the harnesses do not all own their teardown: batches
 * 1-3 stamp inside the finally that stops the runtime, and batch 4 converts files whose report is written
 * from inside main, where the stamp has to sit on each write instead. A witness run on the hosted runner
 * proves the browser work; this file proves the plumbing cannot rot silently when another harness is
 * converted in a later batch.
 *
 * Usage: node --test e2e/witness-boot.test.mjs
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { ensurePreview, isWitnessAbort, splitWitnessAborts, stampWitnessReport, witnessGateStatus } from "./witness-boot.mjs";

const here = dirname(fileURLToPath(import.meta.url));
/**
 * Sources are read with platform line endings normalised to \n.
 *
 * Every rule in this file is an anchored line regex (`/^\s*stampWitnessReport\(\w+, scenarios\);$/`) or a line
 * window taken from split("\n"). A carriage return at the end of a line defeats both: on a CRLF checkout a harness
 * whose write is stamped is read as unstamped, which is a red the corpus does not have. Git yields CRLF working
 * files on Windows, so this is the difference between the guard and the checkout, not between two harnesses.
 */
const normalise = (text) => text.replace(/\r\n?/g, "\n");
const read = (name) => normalise(readFileSync(join(here, name), "utf8"));

/**
 * Is this offset inside a single- or double-quoted string on its line?
 *
 * The witness-member rule asks "does this harness call something ensurePreview never returns?", and reading that
 * from raw source answers it for file names: activity-box-template writes its artifact to `join(outDir, "witness.json")`,
 * and the scan reported `calls witness.json`, calling a correct harness a leak. A template literal is NOT blanked,
 * because a real access can sit in its `${…}` hole and a literal part cannot hold a member expression.
 */
function insideAString(line, at) {
  let dq = 0;
  let sq = 0;
  for (let i = 0; i < at; i += 1) {
    if (line[i] === "\\") { i += 1; continue; }
    if (line[i] === '"') dq ^= 1;
    else if (line[i] === "'") sq ^= 1;
  }
  return dq === 1 || sq === 1;
}

/**
 * The magic-port rule, as a function rather than an inline assertion, so it can be falsified below.
 *
 * What the rule defends against is a harness that reaches for a preview at a fixed address instead of resolving
 * one: a default of `http://127.0.0.1:4xxx`, an attach fallback behind `||`, or Usage prose that tells the next
 * reader to point the harness at a running server. All three describe a port the CI runner does not have, and
 * four harnesses carried the prose form above a booting harness when CB-50 found them.
 *
 * What it does not describe is a documented override: `CUBI_PREVIEW_URL=http://127.0.0.1:4173 node e2e/x.mjs`
 * hands a preview to `ensurePreview`, which is the attach branch the module exists to serve and the one tested
 * at the top of this file. Scanning the whole file for `127.0.0.1:4\d{3}`, as this clause did, called that
 * example a defect — and once six harnesses on other lines carried it, the whole guard was red on main and
 * stopped protecting the rule it exists to protect. So the exemption is keyed to the env assignment on the same
 * line and nothing else: the planted falsifications below re-assert that every unsanctioned shape still fails.
 */
function magicPortFindings(src) {
  const out = [];
  for (const [i, line] of src.split("\n").entries()) {
    for (const m of line.matchAll(/127\.0\.0\.1:4\d{3}/g)) {
      if (/CUBI_PREVIEW_URL\s*=\s*["'`]?http:\/\/127\.0\.0\.1:4\d{3}/.test(line)) continue;
      out.push(`${i + 1}: ${line.trim().slice(0, 70)} (${m[0]})`);
    }
  }
  return out;
}

test("the guard cannot be fooled by the checkout's line endings", () => {
  // The fixture is the shape being defended against: if it stops carrying a carriage return the assertion
  // below proves nothing, so say so instead of passing vacuously.
  const crlf = "  report.failed = 0;\r\n  stampWitnessReport(report, scenarios);\r\n";
  assert.ok(crlf.includes("\r"), "the fixture no longer has the shape this rule defends against");
  assert.equal(normalise(crlf).includes("\r"), false, "normalise leaves a carriage return, so the anchored line rules still miss");
  assert.match(normalise(crlf), /^  stampWitnessReport\(report, scenarios\);$/m, "a stamped write still does not match the ordering rule");
  // And the reader really uses it: a corpus read must be carriage-free on any platform.
  for (const name of ["activity-filters-v26.mjs", "witness-boot.mjs"]) {
    assert.equal(read(name).includes("\r"), false, `read(${JSON.stringify(name)}) returns raw platform line endings`);
  }
});
/**
 * Split a call's arguments at depth-zero commas. `writeFileSync(join(outDir, `${name}.json`), json)` cannot be
 * read with a `[^,]+` pattern: its first argument contains commas of its own, and a guard that only sees
 * `join(outDir` concludes the harness writes nothing. Quotes are respected so a comma inside a file name does
 * not end an argument either.
 */
function splitArgs(text) {
  const out = [];
  let depth = 0;
  let quote = "";
  let cur = "";
  for (const ch of text) {
    if (quote) {
      cur += ch;
      if (ch === quote) quote = "";
      continue;
    }
    if (ch === '"' || ch === "'" || ch === "`") { quote = ch; cur += ch; continue; }
    if ("([{".includes(ch)) depth += 1;
    if (")]}".includes(ch)) depth -= 1;
    if (ch === "," && depth === 0) { out.push(cur.trim()); cur = ""; continue; }
    cur += ch;
  }
  if (cur.trim()) out.push(cur.trim());
  return out;
}

test("the gate status follows the gate's own rule: anything not pass is a failure", () => {
  assert.equal(witnessGateStatus([]), "no_scenarios");
  assert.equal(witnessGateStatus([{ status: "pass" }, { status: "pass" }]), "passed");
  for (const status of ["failed", "fail", "harness-error", "error", "blocked", "skipped", undefined, "PASS"]) {
    assert.equal(witnessGateStatus([{ status: "pass" }, { status }]), "failed", `status ${String(status)}`);
  }
});

test("the stamp writes the four fields the verdict script reads", () => {
  const report = { contract: "x", scenarios: [] };
  const scenarios = [{ status: "pass" }, { status: "pass" }, { status: "failed" }];
  stampWitnessReport(report, scenarios);
  assert.equal(report.status, "failed");
  assert.equal(report.passed, 2);
  assert.equal(report.failed, 1);
  assert.deepEqual(report.scenarios, scenarios);
  stampWitnessReport(report, [{ status: "pass" }]);
  assert.equal(report.status, "passed");
  assert.equal(report.passed, 1);
  assert.equal(report.failed, 0);
  stampWitnessReport(report, []);
  assert.equal(report.status, "no_scenarios", "an empty list is not a pass, so the gate cannot read it as one");
});

test("the stamp does not invent a scenario that the harness never recorded", () => {
  const report = {};
  stampWitnessReport(report, undefined);
  assert.deepEqual(report.scenarios, []);
  assert.equal(report.status, "no_scenarios");
  assert.equal(report.failed, 0);
});

test("ensurePreview is the only place a converted harness resolves its target", async () => {
  const attached = await ensurePreview("http://127.0.0.1:59999", () => {});
  assert.equal(attached.baseUrl, "http://127.0.0.1:59999");
  assert.equal(attached.runtime, null, "an attached preview must never be stopped by the harness");
  assert.equal(typeof attached.stop, "function", "the attach path still has to answer the harness's one teardown line");
  await attached.stop();
});

/**
 * The refined port clause is a narrowing, not a loophole. Each shape below is a real way a magic address gets
 * back into a harness; a rule that accepts any of them lets a CI witness quietly depend on a server the runner
 * never started, which is the failure CB-50 closed. The one accepted shape is an env-prefixed example, because
 * that line documents the attach path rather than defaulting to it.
 */
test("the magic-port clause still refuses every unsanctioned address", () => {
  const cases = [
    ["default in code", 'let baseUrl = "http://127.0.0.1:4193";', true],
    ["attach fallback", 'const url = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4193";', true],
    ["Usage prose without the assignment", " *   run the harness against an already-running preview at 127.0.0.1:4193", true],
    ["navigate built on a literal", 'await page.navigate("http://127.0.0.1:4193/app");', true],
    ["documented override", " *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node e2e/example-v26.mjs", false],
    ["free port with no override", " *   CUBI_OTHER_URL=http://127.0.0.1:4173 node e2e/example-v26.mjs", true],
  ];
  for (const [tag, line, expectFinding] of cases) {
    const findings = magicPortFindings(`${"// header\n".repeat(3)}${line}`);
    assert.equal(findings.length > 0, expectFinding, `${tag}: the clause reports ${findings.length} finding(s) for ${JSON.stringify(line)}`);
  }
  // And the corpus is what the rule now reads: a harness whose only magic address is a documented override has to
  // stay green, so this cannot be a rule that fires on every file it is handed.
  const withOverride = read("activity-box-template-v26.mjs");
  assert.ok(/127\.0\.0\.1:4\d{3}/.test(withOverride), "the fixture harness no longer carries a documented override to exempt");
  assert.deepEqual(magicPortFindings(withOverride), [], `documented overrides still read as findings: ${magicPortFindings(withOverride).join(" | ")}`);
});

/**
 * Every object ensurePreview can hand back, per exit path. The union of the paths is useless here: the first
 * CB-50 witness run died in the teardown on `witness.stop is not a function` because only the boot path
 * forgot `stop`, and a set built from both returns still contained it. A harness's `finally` is one line that
 * has to work on whichever path it took, so a member the harness touches must exist on every path.
 */
const bootPaths = () => {
  const body = read("witness-boot.mjs").match(/export async function ensurePreview[\s\S]*?\n\}/);
  assert.ok(body, "ensurePreview not found in witness-boot.mjs");
  return [...body[0].matchAll(/return \{([^}]*)\}/g)].map(
    (m) => new Set(m[1].split(",").map((part) => part.trim().split(/[:\s]/)[0]).filter(Boolean)),
  );
};

/**
 * The boot/release shape of one harness, as findings rather than inline assertions, so the same rules can be
 * pointed at planted defects (see the falsification test) and not only at the corpus.
 *
 * Line 5 converted its harnesses one way; harnesses converted on other lines spell the same guarantees another
 * way — `const baseUrl = … || null`, the runtime declared inside main instead of at module scope, `witness?.stop`
 * instead of `witness`, the booted address adopted into a local `origin` instead of back into `baseUrl`. Matching
 * the spelling rather than the guarantee turned this guard red on main for code that boots, uses and releases a
 * preview correctly, and a guard that is red on main is a guard nobody reads. What stays required is the
 * substance: no default address anywhere, the preview resolved through `ensurePreview`, the address it hands back
 * actually sent a request, only members `ensurePreview` really returns, and a release that sits in a finally
 * every exit path reaches, ahead of any `process.exit()`.
 *
 * `lateRelease` is reported rather than refused here, because six harnesses on other lines serialise inside the
 * same finally before they release the runtime. That ordering is a narrow but real leak — a `writeFileSync` that
 * throws, the CB-54 shape, skips the release below it — so the caller pins the list instead of dropping the rule.
 */
function bootShapeFindings(src, paths) {
  const out = [];
  const codeLines = src.split("\n").filter((line) => !/^\s*(?:\/\/|\*)/.test(line));
  const code = codeLines.join("\n");

  if (!/^(?:let|const) baseUrl = process\.env\.CUBI_PREVIEW_URL \|\| (?:""|null);$/m.test(src)) {
    out.push('baseUrl is not `process.env.CUBI_PREVIEW_URL || ""` (nor `|| null`), so the harness carries a default address');
  }
  if (/CUBI_PREVIEW_URL \|\| "http/.test(src)) out.push("a hard-coded attach target came back");
  const ports = magicPortFindings(src);
  if (ports.length) out.push(`a magic preview port survives outside a documented CUBI_PREVIEW_URL override — ${ports.join(" | ")}`);

  const boot = src.match(/^\s*(?:const |let )?witness = await ensurePreview\(\w+(?:, \w+)?\);$/m);
  if (!boot) out.push("no `witness = await ensurePreview(<target>, log)` line resolves the preview");
  if (boot && !/^\s*const witness =/.test(boot[0])) {
    if (!/^\s*let witness = null;$/m.test(src)) out.push("the runtime is assigned with no `let witness = null;` the teardown can see");
    // The health CALL, not the string: tools005 names /preview/health in its header prose, and a guard that
    // reads a comment as a request reports a boot that is three hundred lines late. The two are compared by line
    // number rather than by character offset, because a match taken from comment-stripped text and a match taken
    // from the raw file do not share an offset space — activity-box-template's boot is three lines older than its
    // health check and read as 400 lines younger.
    let bootLine = -1;
    let healthLine = -1;
    for (const [i, line] of src.split("\n").entries()) {
      if (/^\s*(?:\/\/|\*)/.test(line)) continue;
      if (bootLine < 0 && /^\s*(?:const |let )?witness = await ensurePreview\(/.test(line)) bootLine = i;
      if (healthLine < 0 && /waitForHttp\(\s*[`"'][^`"']*\/preview\/health/.test(line)) healthLine = i;
    }
    if (healthLine < 0 || bootLine > healthLine) out.push("the boot has to come before the first request that needs the runtime");
  }
  const adopt = code.match(/\b(\w+)\s*=\s*witness\.baseUrl;/);
  if (!adopt) out.push("adopts no address from the runtime it booted");
  else if (!code.slice(adopt.index + adopt[0].length).includes("${" + adopt[1] + "}")) {
    out.push(`reads witness.baseUrl into ${adopt[1]} and never sends a request to it, so the run talks to a preview it did not boot`);
  }

  // Member accesses are read from driver lines only, and only outside quoted text. Harness prose names files like
  // pro004-served-witness.py and harness code names artifacts like "witness.json"; a guard that reports
  // "calls witness.py" for either is the kind of red that teaches everyone to ignore the guard.
  const usedMembers = new Set();
  for (const line of codeLines) {
    for (const m of line.matchAll(/\bwitness\.([A-Za-z_$][\w$]*)/g)) {
      if (!insideAString(line, m.index)) usedMembers.add(m[1]);
    }
  }
  for (const used of usedMembers) {
    for (const [i, keys] of paths.entries()) {
      if (!keys.has(used)) out.push(`calls witness.${used}, which ensurePreview exit path ${i} does not return`);
    }
  }

  const stop = src.match(/^\s*if \(witness(?:\?\.stop)?\) await witness\.stop\(\);$/m);
  if (!stop) return { findings: [...out, "runtime must be stopped"], lateRelease: false, stopAt: -1, finAt: -1 };
  const stopAt = src.indexOf(stop[0]);
  const finAt = src.lastIndexOf("} finally {", stopAt);
  if (finAt < 0) out.push("the stop must sit in a finally block, not on the happy path");
  // process.exit() ends the process where it is called, so one that sits BEFORE the teardown means the
  // finally above it never runs and the preview keeps the runner's port. An exit after the stop is only
  // reporting a status - activity-grid-keyboard's `main().catch(() => process.exit(1))` is that case, and a
  // blanket ban would have called a correct harness a leak.
  let at = 0;
  for (const line of src.split("\n")) {
    if (/process\.exit\(/.test(line) && !/^\s*(?:\/\/|\*)/.test(line) && at < stopAt) {
      out.push("process.exit() ahead of the teardown skips the release of the witness runtime");
    }
    at += line.length + 1;
  }
  const fin = src.slice(finAt, finAt + 2000);
  const stamped = fin.includes("stampWitnessReport");
  const lateRelease = stamped && fin.indexOf("witness.stop()") > fin.indexOf("stampWitnessReport");
  if (stamped && !lateRelease) {
    const writeAt = fin.match(/writeFileSync|writeReport\(\)/)?.index ?? Number.MAX_SAFE_INTEGER;
    if (fin.indexOf("stampWitnessReport") > writeAt) out.push("the stamp must precede the write, or the artifact carries no outcome");
  }
  return { findings: out, lateRelease, stopAt, finAt };
}

/**
 * Functions that grade their own observations without feeding the verdict.
 *
 * The defect this names is project-register's round-7 shape: a `check()` that pushes `{ ok }` into its own
 * array, logs PASS/FAIL, decides the exit code, while the scenario list — the only thing `stampWitnessReport`
 * reads — stays clean, so the artifact said `status=passed` over a red run.
 *
 * The predicate has to be the recorder and not the words `checks.push` plus `FAIL`: `activity-network-positions`
 * collects `results.push({ label, error })` inside main() and prints a summary `FAILED:` line, which is data
 * gathering with a verdict-free push, and its scenarios said so while this guard called it a recorder. A push
 * that carries a verdict field, a printed verdict, and no path into the scenario list is the whole class.
 */
function recorderFindings(src) {
  const lines = src.split("\n");
  const out = [];
  for (const [i, line] of lines.entries()) {
    const fn = line.match(/^\s*(?:async )?function (\w+)\(/);
    if (!fn || /^\s*(?:\/\/|\*)/.test(line)) continue;
    let depth = 0;
    const rec = [];
    for (let j = i; j < lines.length; j += 1) {
      depth += (lines[j].match(/\{/g) || []).length - (lines[j].match(/\}/g) || []).length;
      rec.push(lines[j]);
      if (j > i && depth <= 0) break;
    }
    const recCode = rec.filter((l) => !/^\s*(?:\/\/|\*)/.test(l)).join("\n");
    if (!/(?:checks|results)\.push\(\{[^)]*\b(?:ok|passed|pass|verdict|status|failed)\s*:/.test(recCode)) continue;
    if (!/\bFAIL\b/.test(recCode) || !/\blog\(/.test(recCode)) continue;
    if (/scenarios\.push\(|\brecord\(|\bscenario\(/.test(recCode)) continue;
    out.push(`${i + 1} ${fn[1]}() records a verdict and prints FAIL but pushes no scenario, so the stamp can write passed over a red run`);
  }
  return out;
}

/**
 * Harnesses whose teardown serialises the witness report before it releases the preview. Both halves run in the

 * same finally, so the walk is witnessed and the runtime is released on every path that does not throw between
 * those two lines — which is the leak the ordering protects. Pinned by name, not excused: a seventh entry turns
 * this guard red (a new harness must release first), and repairing one turns it red the other way until the list
 * shrinks, the way the census pins its own counts.
 */
const LATE_RELEASE = new Set([
  "activity-box-template-v26",
  "activity-network-options-v26",
  "activity-network-positions-v26",
  "admin-time-abbreviations-v26",
  "help-online-preference-v26",
  "project-website-v26",
]);

test("every converted harness keeps its witness edits, in whichever teardown shape it has", () => {
  const paths = bootPaths();
  assert.equal(paths.length, 2, "ensurePreview is expected to have exactly the attach and boot exits");
  for (const [i, keys] of paths.entries()) {
    assert.ok(keys.has("baseUrl") && keys.has("stop"), `ensurePreview exit path ${i} returns ${[...keys]}, a harness needs baseUrl and stop on every path`);
  }
  const names = readdirSync(here)
    .filter((file) => file.endsWith(".mjs") && !file.endsWith(".test.mjs") && file !== "witness-boot.mjs")
    .filter((file) => read(file).includes("./witness-boot.mjs"))
    .map((file) => file.replace(/\.mjs$/, ""));
  // A lower count means a converted harness lost its import or a batch was dropped on the way to the branch;
  // the per-file checks below would then simply have less to say, which is not how a guard should behave.
  // Raised with each batch on purpose: the number is the thing being protected. CB-51 brings the 67th: the
  // launcher witness, which is the one harness in this directory whose file name does not end in -v26 and
  // which therefore joins the matrix only through the workflow's `harness` input, never by diff detection.
  // CB-55 brings the 69th and 70th members: toolbar-rails and context-menus, the last two line-5 harnesses whose
  // register rows were scored from hand-written logs rather than a gate-readable artifact. The floor is set to
  // what the directory actually holds (71, counting the two this unit converted) so a dropped import fails here.
  // CB-58 raises it to 72: workspace-window-tabs boots through the shared module now, and its import is the thing
  // this floor protects. Other lines have grown the directory past the floor, which is why the floor only ever
  // moves up from the batch that is converting, never down to whatever a branch last counted.
  assert.ok(names.length >= 72, `expected every harness the branch converted, found ${names.length} importing witness-boot`);
  // Collected while walking the corpus, then compared to the pinned list: a new harness that releases after it
  // writes, or one of the six that finally releases first, both land here as a difference.
  const lateRelease = [];
  for (const name of names) {
    const src = read(`${name}.mjs`);
    // The import check used to be one exact string. CB-52 then gave activity-suspend-resume a third name on the
    // same line (attributeWitnessNoise), and CB-55 found the checkout red for it long after the merge: an
    // exact-line match protects the shape of the import, not the contract it carries. What matters is that the
    // stamp is imported, and that the shared boot is imported by every harness whose preview comes from it.
    // One citizen is exempt from the boot half by name - top-down-estimation starts and stops its own disposable
    // full-stack preview rather than resolving one through ensurePreview - and it is listed rather than inferred
    // so a harness cannot lose its ensurePreview import and quietly downgrade to the weaker shape.
    const SELF_MANAGED_PREVIEW = new Set(["top-down-estimation-v26"]);
    const wb = src.match(/import \{([^}]*)\} from "\.\/witness-boot\.mjs";/);
    assert.ok(wb, `${name}: does not import ./witness-boot.mjs`);
    const wbNames = wb[1].split(",").map((part) => part.trim()).filter(Boolean);
    for (const part of wbNames) assert.match(part, /^[A-Za-z_$][\w$]*$/, `${name}: import ${part} is aliased, but the checks below read the exported names`);
    assert.ok(wbNames.includes("stampWitnessReport"), `${name}: import is missing stampWitnessReport (${wbNames.join(", ") || "empty"})`);
    const selfManaged = !wbNames.includes("ensurePreview");
    if (selfManaged) {
      assert.ok(SELF_MANAGED_PREVIEW.has(name), `${name}: imports ./witness-boot.mjs without ensurePreview and is not a self-managed-preview harness`);
      // With no shared boot there is no stop/finally pair to order, so the ordering the stamp exists for is
      // checked directly: the bytes the gate reads must come after the stamp filled the report they serialise.
      const own = src.split("\n");
      const stampLine = own.findIndex((line) => /^\s*stampWitnessReport\((\w+), scenarios\);$/.test(line));
      const gateLine = own.findIndex((line) => /writeFileSync\(.*outDir.*JSON\.stringify\((\w+)/.test(line));
      assert.ok(stampLine >= 0 && gateLine > stampLine, `${name}: the artifact under outDir is serialised before the stamp (stamp line ${stampLine + 1}, write line ${gateLine + 1})`);
    }
    // A string formatted at module scope captured the baseUrl of the old attach-only harness, which is now the
    // empty string until the boot runs. gantt-calendar-nonworking-toggle proved what that looks like in CI:
    // every navigate fails with "Cannot navigate to invalid URL", and the report is written anyway, so the
    // artifact is stamped and red and reads like a product regression rather than a conversion mistake. The
    // same expression inside a function is fine, because by then the boot has assigned baseUrl.
    const lines = src.split("\n");
    const fnOf = [];
    let curFn = "(module)";
    for (const [i, line] of lines.entries()) {
      if (/^(?:export )?(?:async )?function \w+[^\n]*\{\s*$/.test(line)) curFn = (line.match(/function (\w+)/) || [])[1] ?? curFn;
      else if (/^\}/.test(line)) curFn = "(module)";
      fnOf[i] = curFn;
    }
    for (const [i, line] of lines.entries()) {
      if (fnOf[i] !== "(module)" || /^\s*(?:\/\/|\*)/.test(line)) continue;
      const ini = line.match(/^(?:const|let)\s+\w+\s*=\s*(.+)$/);
      if (ini && ini[1].includes("${baseUrl}") && !/^(\(|function\b|async\b)/.test(ini[1])) {
        assert.fail(`${name}:${i + 1} bakes baseUrl into ${ini[0].trim().slice(0, 60)} before ensurePreview can fill it in`);
      }
    }
    // Batches 1-3 declare the runtime inside main, where the teardown can see it. Batch 4 converts harnesses
    // whose state and teardown live at module scope, so the boot has to be an assignment to `let witness`.
    // Both shapes, and the two spellings other lines converted with, are read by one function so that function can
    // be falsified against planted fixtures (the next test) rather than only against the corpus.
    const code = src.replace(/^\/\*[\s\S]*?\*\//m, "").split("\n").filter((line) => !/^\s*(?:\/\/|\*)/.test(line)).join("\n");
    let stopAt = -1;
    let finAt = -1;
    if (!selfManaged) {
      const shape = bootShapeFindings(src, paths);
      assert.deepEqual(shape.findings, [], `${name}: ${shape.findings.join(" | ")}`);
      if (shape.lateRelease) lateRelease.push(name);
      stopAt = shape.stopAt;
      finAt = shape.finAt;
    }
    // A stamp is only worth writing if the code around it can resolve the object it names. Round 3 found the
    // counter-example in four harnesses: the converter put `stampWitnessReport(report, scenarios);` above the
    // `writeReport();` call in main's teardown, but in those files `report` is a local of writeReport(), so the
    // teardown threw ReferenceError, no JSON was serialised, and the job died with an empty evidence directory.
    // Eleven other harnesses carry that identical line and resolve it, because there `report` is a local of main.
    // The difference is scope, so the guard resolves scope with the same column-0 function map the bake check
    // above builds: the declaration has to be at module scope, or earlier in the stamp's own function.
    for (const [i, line] of lines.entries()) {
      const m = line.match(/^(\s*)stampWitnessReport\((\w+), scenarios\);\s*$/);
      if (!m || /^\s*(?:\/\/|\*)/.test(line)) continue;
      const id = m[2];
      const visible = lines.some((decl, d) => d <= i && new RegExp(`^\\s*(?:const|let|var)\\s+${id}\\s*=`).test(decl)
        && (!/^\s/.test(decl) || fnOf[d] === fnOf[i]));
      assert.ok(visible, `${name}:${i + 1} stamps ${id}, which is not declared at module scope or earlier in ${fnOf[i]}()`);
    }
    // The CI gate judges apps/web/e2e/artifacts/<harness>, so a report that only reaches
    // docs/workspace/evidence is a green run the witness job cannot read. activity-scale and calendars-jalali
    // were both red in round 3 for this alone: every scenario passed, and the gate saw no JSON.
    assert.match(
      src,
      /(?:writeFileSync|copyFileSync)\([^;\n]*join\(\s*outDir[^;\n]*\.json/,
      `${name}: no JSON reaches apps/web/e2e/artifacts/${name}, so the gate has no artifact to read`,
    );
    // A write is only stamped if the bytes were taken AFTER the stamp filled the verdict in. Round 7 found the
    // counter-example in four harnesses: `const json = JSON.stringify(report)` on the line above
    // `stampWitnessReport(report, scenarios)`, then both writes use `json`. The artifact therefore carries the
    // scenario array (a shared reference, mutated later) and no `status`, and the gate answers
    // problems=[status_absent] on a run where every scenario passed. Ordering the stamp before the write, as the
    // rule above checks, is not enough: the stamp has to precede the serialisation.
    for (const [i, line] of lines.entries()) {
      if (!/writeFileSync\(/.test(line) || !/outDir/.test(line) || /^\s*(?:\/\/|\*)/.test(line)) continue;
      const args = splitArgs((line.match(/writeFileSync\((.*)\)\s*;?\s*$/) || [])[1] ?? "");
      if (args.length < 2) continue;
      const payload = args[args.length - 1];
      let obj = (payload.match(/JSON\.stringify\((\w+)/) || [])[1] ?? null;
      let produced = obj ? i : -1;
      if (!obj) {
        const varName = (payload.match(/^\s*`?\$\{(\w+)/) || payload.match(/^\s*(\w+)/) || [])[1];
        if (!varName) continue;
        for (let j = i - 1; j >= 0; j -= 1) {
          const m = lines[j].match(new RegExp(`^\\s*(?:const|let|var)\\s+${varName}\\s*=.*JSON\\.stringify\\((\\w+)`));
          if (m) { obj = m[1]; produced = j; break; }
        }
      }
      if (!obj || produced < 0) continue;
      let stampedAfterBytes = -1;
      for (let j = produced + 1; j < i; j += 1) {
        if (new RegExp(`^\\s*stampWitnessReport\\(${obj}, scenarios\\);$`).test(lines[j])) stampedAfterBytes = j;
      }
      assert.ok(
        stampedAfterBytes < 0,
        `${name}:${i + 1} writes a string taken from ${obj} at line ${produced + 1}, but ${obj} is only stamped at ${stampedAfterBytes + 1} — the bytes on disk carry no verdict`,
      );
    }
    // Clause 4 of the witness rule: the gate may only attribute an artifact to a code state if the artifact
    // names that state, and the verdict instrument marks an artifact without testedCodeSha red
    // (cb48-verdict-instrument.mjs:97). layout-trace and projects wrote `gitHead: gitHead()` and nothing else,
    // so they could boot a preview all day and still certify no register row; the converter refuses that shape
    // rather than producing it. Read from code, not from the Usage header: a harness that only names the
    // variable in prose is the case this rule exists to catch.
    assert.match(
      code,
      /process\.env\.CUBI_TESTED_CODE_SHA/,
      `${name}: never reads CUBI_TESTED_CODE_SHA, so clause 4 cannot attribute its artifact to a code state`,
    );
    assert.match(
      code,
      /(?:^|[{,\s])testedCodeSha\s*[:,]/,
      `${name}: reads the tested sha but does not write it into the artifact the gate judges`,
    );
    // The other half of clause 4, and the half six harnesses were still missing in round 7: the instrument
    // compares the two heads and prints problems=[gitHead_absent; cannot_compare_absent_gitHead] for an artifact
    // that names only the environment's sha. documents-binary, tracking, edit-find, edit-replace and both
    // suspend-resume files bound testedCodeSha and never wrote gitHead, so a fully green browser run still
    // certified nothing.
    assert.match(
      code,
      /(?:^|[\s{,])gitHead\s*:/,
      `${name}: the artifact names testedCodeSha but not gitHead, so the gate cannot compare the two heads`,
    );
    // Read the teardown from the stop onward rather than from the file's first `finally`: a harness may
    // close a browser in an inner finally, and that one has nothing to do with the witness runtime. The
    // self-managed-preview harness has no shared stop, so its ordering was checked at the import above.
    if (!selfManaged) {
    const fin = src.slice(finAt, finAt + 2000);
    if (fin.includes("stampWitnessReport")) {
      // The teardown shape: stamp inside the block that releases the runtime. Whether the release comes before or
      // after it is the `lateRelease` list above, because six harnesses write first and both orders keep the
      // release inside the finally; what neither may do is serialise before the verdict was stamped in.
      assert.ok(
        fin.indexOf("stampWitnessReport") < (fin.match(/writeFileSync|writeReport\(\)/)?.index ?? Number.MAX_SAFE_INTEGER),
        `${name}: the stamp must precede the write, or the artifact carries no outcome`,
      );
    } else {
      // The module-scope shape: the harness serialises inside main(), so ordering the stamp after the stop
      // would mean moving the write out of main. What still has to hold is the guarantee the order protected -
      // no write of a witness artifact that has not had its verdict stamped into the very object written.
      // Checked at every write, because these harnesses serialise from two branches and the crash branch is
      // the one the gate has to be able to read.
      let stampedWrites = 0;
      for (let i = 0; i < lines.length; i += 1) {
        if (!/writeFileSync\(/.test(lines[i]) || !/outDir/.test(lines[i])) continue;
        const before = lines.slice(Math.max(0, i - 3), i);
        const stamp = before.find((line) => /^\s*stampWitnessReport\((\w+), scenarios\);$/.test(line));
        assert.ok(stamp, `${name}: ${lines[i].trim().slice(0, 70)} writes the evidence directory without a stamped verdict`);
        const serialised = lines[i].match(/JSON\.stringify\((\w+)/)?.[1]
          ?? before.join("\n").match(/const json =[^=]*JSON\.stringify\((\w+)/)?.[1];
        assert.equal(
          (stamp.match(/stampWitnessReport\((\w+),/) || [])[1],
          serialised,
          `${name}: the stamp above this write names an object other than the one the write serialises`,
        );
        stampedWrites += 1;
      }
      assert.ok(stampedWrites > 0, `${name}: nothing is written into apps/web/e2e/artifacts, so the gate has no artifact to read`);
      // A stop that only runs when main() resolves is the leak the wrap exists to close, so for the shape whose
      // teardown is module scope, prove the finally is the one that closes an awaited main().
      const finIndent = (src.slice(0, finAt).match(/\n( *)$/)?.[1] ?? "").length;
      if (finIndent === 0) {
        const tryAt = src.lastIndexOf("\ntry {", stopAt);
        assert.ok(
          tryAt >= 0 && /await main\(\)/.test(src.slice(tryAt, stopAt)),
          `${name}: the module-scope teardown must wrap an awaited main(), or a rejection skips the stop`,
        );
      }
    }
    }
    // A stamped verdict reads the scenario list and nothing else (witness-boot.mjs:161-177). So a harness whose
    // catch records a crash only as `report.error` writes an artifact reading "passed" over a run that never
    // finished - the same trust problem as a missing stamp, and round 3 showed its outline from the other
    // side, when activity-grid-keyboard's uploaded report read 8/8 green while the job was cancelled. Where
    // the catch that owns the teardown assigns the stamped object's error field, it has to record a failing
    // scenario in the same breath. The walk is the census walk: the nearest owning catch at or above the
    // stamp's indentation, its body down to the finally, code lines only.
    for (const [i, line] of lines.entries()) {
      const m = line.match(/^(\s*)stampWitnessReport\((\w+), scenarios\);\s*$/);
      if (!m || /^\s*(?:\/\/|\*)/.test(line)) continue;
      const id = m[2];
      let catchAt = -1;
      for (let j = i - 1; j >= 0; j -= 1) {
        const c = lines[j].match(/^(\s*)\} catch \((\w+)\) \{$/);
        if (c && c[1].length <= m[1].length) { catchAt = j; break; }
        if (/^(?:export )?(?:async )?function \w+/.test(lines[j])) break;
      }
      if (catchAt < 0) continue;
      let end = lines.length;
      for (let j = catchAt + 1; j < lines.length; j += 1) {
        if (new RegExp(`^\\s{0,${m[1].length}}\\}(?: finally \\{|$)`).test(lines[j])) { end = j; break; }
      }
      const body = lines.slice(catchAt + 1, end).filter((l) => !/^\s*\/\//.test(l));
      if (!body.some((l) => new RegExp(`^\\s*${id}\\.error\\s*=`).test(l))) continue;
      assert.ok(
        body.some((l) => /scenarios\.push\(|\brecord\(|\bscenario\(/.test(l)),
        `${name}:${catchAt + 1} records ${id}.error but no failing scenario, so an aborted run still stamps passed`,
      );
    }
    // The same failure through the other sink. Nine harnesses do not touch the stamped object in their catch at
    // all: they push the stack into an `exceptions` array, or set `report.fatal`, and the stamp lives in a
    // separate writeReport() that reads only the scenario list. Round 7 proved the consequence - edit-replace's
    // job died mid-run and its artifact still serialised status=passed. So any catch that owns the teardown
    // (indentation <=4, i.e. not an inner catch allowed to swallow) and records a crash anywhere has to record
    // it as a scenario too. This is the census walk of cb50-census-catch.mjs turned into a gate.
    for (const [i, line] of lines.entries()) {
      const m = line.match(/^(\s*)\} catch \((\w+)\) \{$/);
      if (!m || m[1].length > 4 || /^\s*(?:\/\/|\*)/.test(line)) continue;
      let end = lines.length;
      for (let j = i + 1; j < lines.length; j += 1) {
        if (new RegExp(`^\\s{0,${m[1].length}}\\}(?: finally \\{|$)`).test(lines[j])) { end = j; break; }
      }
      const body = lines.slice(i + 1, end).filter((l) => !/^\s*(?:\/\/|\*)/.test(l)).join("\n");
      if (!/exceptions\.push\(|errors\.push\(|\bfatal\s*=|\.error\s*=/.test(body)) continue;
      assert.ok(
        /scenarios\.push\(|\brecord\(|\bscenario\(/.test(body),
        `${name}:${i + 1} catch records the crash outside the scenario list, so a run that threw still writes a passed verdict`,
      );
    }
    // A recorder is only trusted if its red observations reach the list the verdict is computed from. Seven
    // harnesses kept a `check()` that pushed into its own `checks` array, printed FAIL and decided the exit code,
    // while the scenario list stayed clean — round 7 showed project-register's artifact reading status=passed,
    // scenarios=9 over a run whose prj1-domain-cells check failed. The predicate is the recorder, not the word:
    // chart-box and tools005 print FAILURES/FAILED in summary lines and are not recorders, so they are left
    // alone; a body that pushes a verdict into a checks/results array, prints that verdict, and never touches
    // scenarios is it.
    for (const finding of recorderFindings(src)) assert.fail(`${name}:${finding}`);
  }
  // The pinned list is the debt, not the exemption: it says exactly which harnesses still write before they
  // release, and it is compared both ways so the file cannot grow quietly and cannot claim a repair it did not
  // make. Each entry is another line's converted harness, which is why it is reported to the owner rather than
  // rewritten from this unit.
  assert.deepEqual(
    [...lateRelease].sort(),
    [...LATE_RELEASE].sort(),
    `harnesses that release the preview after they write the artifact changed: now ${lateRelease.join(", ") || "none"} (pinned: ${[...LATE_RELEASE].join(", ")})`,
  );
});

/**
 * The shape rules are only trusted because they still fire on the defects they were written for. Six planted
 * harnesses, each removing one guarantee the conversion exists to keep; every one has to be named, and the
 * two accepted spellings (line 5's own, and another line's `|| null` + `witness?.stop` variant) have to be clean.
 * Without this the relaxation above is a rule that quietly stopped checking.
 */
test("the boot-shape rules still fire on the defects they exist to catch", () => {
  const paths = bootPaths();
  const good = [
    'let baseUrl = process.env.CUBI_PREVIEW_URL || "";',
    "let witness = null;",
    "async function main() {",
    "  try {",
    "    witness = await ensurePreview(baseUrl, log);",
    "    baseUrl = witness.baseUrl;",
    "    await waitForHttp(`${baseUrl}/preview/health`, 30000);",
    "    await page.navigate(`${baseUrl}/app`);",
    "  } finally {",
    "    if (witness) await witness.stop();",
    "  }",
    "}",
  ].join("\n");
  assert.deepEqual(bootShapeFindings(good, paths).findings, [], "the canonical line-5 shape no longer reads as clean");
  const otherSpelling = [
    'const baseUrl = process.env.CUBI_PREVIEW_URL || null;',
    "async function main() {",
    "  let witness = null;",
    "  try {",
    "    witness = await ensurePreview(baseUrl, log);",
    "    const origin = witness.baseUrl;",
    "    await waitForHttp(`${origin}/preview/health`, 20000);",
    "    await page.navigate(`${origin}/app`);",
    "  } finally {",
    "    if (witness?.stop) await witness.stop();",
    "  }",
    "}",
  ].join("\n");
  assert.deepEqual(bootShapeFindings(otherSpelling, paths).findings, [], "another line's equivalent spelling reads as a defect");
  assert.equal(bootShapeFindings(otherSpelling, paths).lateRelease, false);

  const mutants = [
    ["default address", (s) => s.replace('|| "";', '|| "http://127.0.0.1:4193";')],
    ["attach fallback", (s) => s.replace('|| "";', '|| "http://127.0.0.1:4193"')],
    ["Usage prose naming a port", (s) => `${s}\n// run it against an already-running preview at 127.0.0.1:4193`],
    ["no shared boot", (s) => s.replace("ensurePreview(baseUrl, log)", "resolvePreview(baseUrl, log)")],
    ["boot after the first request", (s) => s.replace("    witness = await ensurePreview(baseUrl, log);", "    await waitForHttp(`${baseUrl}/preview/health`, 1);\n    witness = await ensurePreview(baseUrl, log);")],
    ["runtime used but never released", (s) => s.replace("    if (witness) await witness.stop();\n", "")],
    ["release on the happy path", (s) => s.replace("  } finally {\n    if (witness) await witness.stop();\n  }", "  }\n  if (witness) await witness.stop();\n  try { } finally { }")],
    ["exit before the teardown", (s) => s.replace("async function main() {", "process.exit(0);\nasync function main() {")],
    ["a member ensurePreview never returns", (s) => s.replace("baseUrl = witness.baseUrl;", "baseUrl = witness.baseUrl; const port = witness.port;")],
    ["address read but unused", (s) => s.split("${baseUrl}").join("http://127.0.1.1:3000")],
  ];
  const caught = [];
  for (const [tag, mutate] of mutants) {
    const findings = bootShapeFindings(mutate(good), paths).findings;
    if (findings.length) caught.push(tag);
    assert.ok(findings.length, `the rule missed the planted defect: ${tag}`);
  }
  // And the leak that the pinned list carries: write-before-release must be reported, not silently accepted.
  const late = good.replace(
    "    if (witness) await witness.stop();",
    "    stampWitnessReport(report, scenarios);\n    writeFileSync(join(outDir, \"report.json\"), JSON.stringify(report, null, 2));\n    if (witness) await witness.stop();",
  );
  assert.equal(bootShapeFindings(late, paths).lateRelease, true, "a harness that writes before it releases is no longer noticed");
  assert.equal(caught.length, mutants.length, `${mutants.length - caught.length} planted boot-shape defects escaped the rules`);
});

/**
 * The recorder predicate, both directions. It exists to name a `check()` that grades itself outside the scenario
 * list, and it was also calling a harness that merely collects data one — so the fixture that must fire and the
 * fixture that must not are both pinned here, next to each other.
 */
test("the recorder rule fires on a self-graded check and not on a data collector", () => {
  const recorder = [
    "const checks = [];",
    "function check(id, name, condition) {",
    "  checks.push({ id, name, ok: Boolean(condition) });",
    "  if (condition) log(`  PASS ${id} ${name}`);",
    "  else log(`  FAIL ${id} ${name}`);",
    "}",
  ].join("\n");
  assert.equal(recorderFindings(recorder).length, 1, "a check() that grades itself outside the scenario list escaped the rule");
  const fixed = recorder.replace('  else log(`  FAIL ${id} ${name}`);', '  else { scenarios.push({ id, name, status: "fail" }); log(`  FAIL ${id} ${name}`); }');
  assert.deepEqual(recorderFindings(fixed), [], "the same recorder with a scenario push is still called a defect");
  const collector = [
    "const results = [];",
    "async function main() {",
    "  for (const entry of rows) results.push({ label: entry.label, error: state.error });",
    "  log(`FAILED: ${threw}`);",
    "}",
  ].join("\n");
  assert.deepEqual(recorderFindings(collector), [], "a verdict-free data collection inside main() is still read as a recorder");
});

/**
 * Which directories a harness creates under artifactsDir, and which of them its screenshots actually need.
 * Answers one finding per screenshot that lands in a top-level directory nothing creates.
 *
 * CB-54 is why this is here rather than left to the next witness round. The CB-50 conversion re-pointed each
 * harness's `outDir` at the directory the witness job reads — and for three wbs harnesses `outDir` had been the
 * register's prefix directory as well, which was the only thing creating it. `capture()` still writes
 * join(artifactsDir, `${outPrefix}/<name>.png`), because that is the path the register cites, and
 * preview-e2e.mjs:2412-2423 (`screenshot`) creates no directory of its own. Run 50447520244 therefore lost
 * scenario 01 of wbs-hierarchy, wbs-status-milestones and wbs-cut-copy-paste to ENOENT, before any of them
 * could record a product observation. A harness that gains a screenshot directory has to create it; that is a
 * rule about every future conversion too, which is what makes it a guard rather than a fix note.
 *
 * The resolver is deliberately narrow: string and one-level template constants, join() indirections, and
 * mkdirSync of either. A path whose directory part stays unknown is left alone, because guessing there would
 * make the guard cry over shapes it never saw.
 */
function screenshotDirFindings(src) {
  const str = new Map();
  for (const m of src.matchAll(/^[ \t]*const (\w+) = "([^"]*)";$/gm)) str.set(m[1], m[2]);
  for (const m of src.matchAll(/^[ \t]*const (\w+) = `([^`]*)`;\n/gm)) str.set(m[1], m[2]);
  const dirs = new Map();
  for (let pass = 0; pass < 3; pass += 1) {
    for (const m of src.matchAll(/^[ \t]*const (\w+) = join\(artifactsDir, (?:"([^"]*)"|(\w+))(?:,\s*"([^"]*)")?\);$/gm)) {
      const tail = m[4] ? `/${m[4]}` : "";
      const base = m[2] !== undefined ? m[2] : (dirs.get(m[3]) ?? str.get(m[3]) ?? null);
      if (base !== null) dirs.set(m[1], base + tail);
    }
    for (const m of src.matchAll(/^[ \t]*const (\w+) = join\(artifactsDir, `([^`]*)`\);$/gm)) dirs.set(m[1], m[2]);
  }
  const expand = (text) => {
    let out = text;
    for (let pass = 0; pass < 3; pass += 1) {
      const next = out.replace(/\$\{(\w+)\}/g, (_, name) => str.get(name) ?? "*");
      if (next === out) break;
      out = next;
    }
    return out;
  };
  const created = new Set(["."]);
  for (const m of src.matchAll(/^[ \t]*mkdirSync\((\w+), \{ recursive: true \}\);$/gm)) {
    if (dirs.has(m[1])) created.add(expand(dirs.get(m[1])).split("/")[0]);
  }
  for (const m of src.matchAll(/^[ \t]*mkdirSync\(join\(artifactsDir, (?:"([^"]*)"|(\w+))\)(?:,\s*"([^"]*)")?, \{ recursive: true \}\);$/gm)) {
    const base = m[1] !== undefined ? m[1] : (dirs.get(m[2]) ?? str.get(m[2]) ?? null);
    if (base) created.add(expand(base + (m[3] ? `/${m[3]}` : "")).split("/")[0]);
  }
  const findings = [];
  for (const m of src.matchAll(/screenshot\((?:`([^`]*)`|"([^"]*)"|(\w+))/g)) {
    const raw = m[1] ?? m[2] ?? null;
    const target = raw === null ? (dirs.get(m[3]) ?? str.get(m[3])) : raw;
    if (!target) continue;
    const resolved = expand(target);
    const at = resolved.lastIndexOf("/");
    if (at < 0) continue; // straight into artifactsDir, which always exists
    const dir = resolved.slice(0, at).split("/")[0];
    if (dir.startsWith("*")) continue;
    if (!created.has(dir)) findings.push(`screenshots into artifacts/${dir}/ (${m[3] ?? "literal"}) and nothing creates it`);
  }
  return findings;
}

test("no harness screenshots into a directory nothing creates", () => {
  const files = readdirSync(here)
    .filter((file) => file.endsWith(".mjs") && !file.endsWith(".test.mjs") && !file.endsWith(".diag.mjs"))
    .filter((file) => read(file).includes("./witness-boot.mjs"));
  // Raised with each batch, and CB-55 raises it to the directory's actual membership (71), because the two
  // harnesses it converts are the first whose screenshots land in a directory of their own naming.
  assert.ok(files.length >= 71, `expected the converted harnesses, found ${files.length}`);
  // Both directions of the analyzer are pinned before it is trusted over the corpus: a resolver that reports
  // nothing at all would "pass" this test the way the missing initialize() call passed three witness rounds.
  const broken = [
    'const outPrefix = "wbs-999-prefix";',
    'const evidenceDir = join(artifactsDir, "wbs-999");',
    "mkdirSync(evidenceDir, { recursive: true });",
    "const file = `${outPrefix}/01-shot.png`;",
    "await page.screenshot(file);",
  ].join("\n");
  assert.deepEqual(screenshotDirFindings(broken), ["screenshots into artifacts/wbs-999-prefix/ (file) and nothing creates it"]);
  assert.deepEqual(screenshotDirFindings(`${broken}\nmkdirSync(join(artifactsDir, outPrefix), { recursive: true });`), []);
  const findings = [];
  for (const file of files) for (const f of screenshotDirFindings(read(file))) findings.push(`${file}: ${f}`);
  assert.deepEqual(findings, [], `${findings.length} harness(es) screenshot into a directory nothing creates: ${findings.join("; ")}`);
});


/**
 * WB-02 — launchChrome's failure paths, and the runtime that leaked with them.
 *
 * Actions run 51102205299 printed `E2E FAILED: CHROME_DID_NOT_START` and then sat until the job's
 * 30-minute timeout, because the Chrome it had already spawned stayed alive and its stdio pipes kept the
 * event loop ref'd - the harness had reported its failure and written its evidence, and only the process
 * exit was missing. A second leak sat behind that one: main() called launchChrome() in front of its `try`,
 * so a Chrome that refused to start also skipped the `finally` that stops the managed preview runtime, and
 * the job left a booted server behind. Both shapes are static, so both are guarded here rather than by a
 * browser that has to fail on demand; the runtime side was walked with a stub Chrome in
 * docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md.
 */
function launchChromeBlock(source) {
  const at = source.indexOf("async function launchChrome(");
  if (at < 0) return null;
  let depth = 0;
  for (let i = source.indexOf("{", at); i < source.length; i += 1) {
    if (source[i] === "{") depth += 1;
    else if (source[i] === "}") {
      depth -= 1;
      if (depth === 0) return { start: at, end: i + 1, text: source.slice(at, i + 1) };
    }
  }
  return null;
}

function chromeBailFindings(source) {
  const findings = [];
  const body = launchChromeBlock(source);
  if (!body) return ["launchChrome is gone from preview-e2e.mjs"];
  const spawnAt = body.text.indexOf("const child = spawn(");
  if (spawnAt < 0) return ["launchChrome no longer spawns a child this rule can bound"];
  const bailAt = body.text.indexOf("const bail = async (message) => {");
  if (bailAt < 0) return findings.concat("launchChrome has no bail() that retires the browser it started");
  let bailDepth = 0;
  let bailEnd = -1;
  for (let i = body.text.indexOf("{", bailAt); i < body.text.length; i += 1) {
    if (body.text[i] === "{") bailDepth += 1;
    else if (body.text[i] === "}") {
      bailDepth -= 1;
      if (bailDepth === 0) { bailEnd = i + 1; break; }
    }
  }
  if (bailEnd < 0) return findings.concat("bail() does not close, so the throw census would be meaningless");
  const lines = body.text.split("\n");
  for (let n = 0, pos = 0; n < lines.length; n += 1) {
    const at = pos;
    pos += lines[n].length + 1;
    if (at < spawnAt || !/\bthrow new Error\(/.test(lines[n])) continue;
    if (at >= bailAt && at < bailEnd) continue; // bail's own exit door is allowed to throw
    findings.push(`throws past a live browser without bail(): ${lines[n].trim().slice(0, 64)}`);
  }
  const calls = (body.text.match(/\breturn bail\(/g) || []).length;
  if (calls < 5) findings.push(`only ${calls} failure paths route through bail(), the census found 5`);
  if (!/child\.stdout\?\.destroy\(\);/.test(body.text) || !/child\.stderr\?\.destroy\(\);/.test(body.text)) {
    findings.push("bail() leaves the spawn pipes open, so the runner still cannot exit");
  }
  if (!/rmSync\(userDataDir/.test(body.text)) findings.push("bail() leaves the temporary Chrome profile behind");
  const mainAt = source.indexOf("async function main(");
  if (mainAt < 0) return findings.concat("main() is gone from preview-e2e.mjs");
  const call = source.indexOf("chrome = await launchChrome();", mainAt);
  const guard = source.indexOf("\n  try {", mainAt);
  if (call < 0 || guard < 0) findings.push("main()'s launch/try shape moved; this rule needs re-reading");
  else if (call < guard) findings.push("main() launches Chrome before its try, so a failed start skips the runtime teardown");
  if (/[^?]chrome\.cdp\.close\(\);/.test(source)) findings.push("an unguarded chrome.cdp.close() throws on the way out again");
  return findings;
}

test("launchChrome retires the browser and the runtime on every failure path", () => {
  const findings = chromeBailFindings(read("preview-e2e.mjs"));
  assert.deepEqual(findings, [], `${findings.length} leak shape(s): ${findings.join("; ")}`);
});

test("the bail rule fires on the two leaks it was written for", () => {
  const source = read("preview-e2e.mjs");
  // Leak one: the pre-WB-02 shape of the CHROME_DID_NOT_START path, a bare rejection with Chrome running.
  const throwing = source.replace(
    "return bail(`CHROME_DID_NOT_START ${stderr.slice(-800)}`);",
    "throw new Error(`CHROME_DID_NOT_START ${stderr.slice(-800)}`);",
  );
  if (throwing === source) throw new Error("the bare-throw plant no longer matches the file; the guard is untested");
  assert.ok(
    chromeBailFindings(throwing).some((f) => f.startsWith("throws past a live browser without bail()")),
    "a throw that leaves Chrome alive must be refused",
  );
  // Leak two: the call moved back in front of the try, which is how the runtime survived the failed run.
  const moved = source
    .replace("    chrome = await launchChrome();\n", "")
    .replace("  let chrome = null;\n  let page;\n  try {", "  let chrome = null;\n  let page;\n  chrome = await launchChrome();\n  try {");
  if (moved === source) throw new Error("the ordering plant no longer matches the file; the guard is untested");
  assert.ok(
    chromeBailFindings(moved).some((f) => f.includes("before its try")),
    "launching Chrome outside the teardown's try must be refused",
  );
  // Vacuity has two directions: a pipe that is not released must also be caught.
  const leakyPipes = source.replace("child.stdout?.destroy();\n    child.stderr?.destroy();", "child.stdout?.resume();");
  if (leakyPipes === source) throw new Error("the pipe plant no longer matches the file; the guard is untested");
  assert.ok(
    chromeBailFindings(leakyPipes).some((f) => f.includes("spawn pipes")),
    "bail() that leaves the pipes open must be refused",
  );
  assert.deepEqual(chromeBailFindings(source), [], "the repaired file must read clean");
});

/**
 * WT-002 — a walk that died on the way to its teardown reported that death as a scenario, so the register's `ids`
 * cell named a leg no Help page and no contract request has: `administration-v26` booked
 * "ids 01,administration-aborted", `exchange-v26` booked "ids 01,exchange-aborted", and
 * `tools005-summary-periods-v26` booked "ids S1,S2,tools005-summary-periods-aborted".
 *
 * Three things have to hold at once, because each is a different way this repair could turn into a lie. The record
 * has to leave `scenarios` (that is the ledger's problem). It has to arrive somewhere a reader can see it
 * (otherwise the stamp has only hidden a red). And the run has to stay red (otherwise a crash that happened after
 * the last leg passed would certify a witness that never finished). The third is the one that would buy green, and
 * it is checked with a fixture whose every leg passes.
 */
const ABORT_SHAPE = {
  id: "walk-aborted",
  name: "the run reaches its teardown without throwing",
  status: "fail",
  error: "PAGE_CRASHED: target closed",
};

test("an abort is read by the three marks together, so a product leg about aborting stays a leg", () => {
  assert.equal(isWitnessAbort(ABORT_SHAPE), true, "the shape the corpus writes is no longer recognised, so the stamp would publish it as a scenario");
  // A harness owns its id namespace, so a leg may legitimately be about cancelling: one mark alone would file a
  // real product observation under harness noise, which is the same defect aimed the other way.
  const legs = [
    { id: "07", name: "abort on confirm leaves the row untouched", status: "fail" },
    { id: "08-abort", name: "the request is cancelled mid-flight", status: "fail" },
    { id: "09", name: "the teardown menu closes on Escape", status: "pass" },
    // The phase key is what the stamp writes on the way out. Read as an input, it would re-classify any future leg
    // that names the phase it measured, and the witness would stop being a map of the walk in the other direction.
    { id: "10", name: "the toolbar repaints in the teardown phase", status: "fail", phase: "details" },
  ];
  for (const leg of legs) assert.equal(isWitnessAbort(leg), false, `${leg.id}: a product leg is read as the harness's own death`);
  // A pass is never an abort, whatever it is called - the mark that keeps a green leg that mentions both words in
  // the ledger. The gate's own vocabulary says the same thing (`ci-witness-verdict.mjs`: anything not "pass").
  for (const entry of [null, undefined, "walk-aborted", 7, { id: "walk-aborted" }, { name: "the teardown", status: "fail" }]) {
    assert.equal(isWitnessAbort(entry), false, `${JSON.stringify(entry)} is not a scenario record at all`);
  }
});

test("the stamp moves the death record out of scenarios, publishes it, and keeps the run red", () => {
  const legs = [{ id: "01", name: "the dialog opens", status: "pass" }, { id: "02", name: "the row repaints", status: "pass" }];
  const scenarios = [...legs, ABORT_SHAPE];
  const report = { contract: "walk", scenarios };
  stampWitnessReport(report, scenarios);
  assert.deepEqual(report.scenarios, legs, "the death record is still being published as a scenario the register can cite");
  assert.equal(report.aborted, 1, "the artifact stopped saying the run aborted, which is a hidden red, not a repair");
  assert.deepEqual(report.aborts, [{ ...ABORT_SHAPE, phase: "teardown" }], "the record arrived without the reason it was moved");
  // The counters have to describe the list the verdict instrument recomputes them from, or the gate refuses the
  // artifact for `passed_counter_mismatch` and the real reason never reaches the reader.
  assert.equal(report.passed, 2);
  assert.equal(report.failed, 0);
  assert.equal(report.status, "failed", "a walk that never reached its teardown must not be stamped passed over green legs");
  assert.equal(witnessGateStatus(report.scenarios, report.aborts), "failed");
});

test("the stamp loses the crash and nothing else, on every shape a harness can hand it", () => {
  // Only the death record: an empty leg list is not a pass, and it must not read as one because the abort moved.
  const alone = stampWitnessReport({ contract: "x", scenarios: [ABORT_SHAPE] }, [ABORT_SHAPE]);
  assert.deepEqual(alone.scenarios, []);
  assert.equal(alone.aborted, 1);
  assert.equal(alone.passed, 0);
  assert.equal(alone.failed, 0);
  assert.equal(alone.status, "failed");
  assert.equal(witnessGateStatus(alone.scenarios, alone.aborts), "failed", "an aborted run with no legs reads as anything but a failure");
  // A harness that already published the record itself gets one abort, not two: the id is unique in its own
  // namespace, so the same death reaching the stamp twice is one event seen twice.
  const carried = { contract: "x", scenarios: [{ id: "01", status: "pass" }, ABORT_SHAPE], aborts: [ABORT_SHAPE] };
  stampWitnessReport(carried, carried.scenarios);
  assert.equal(carried.aborted, 1, `the crash was counted ${carried.aborted} times`);
  assert.equal(carried.passed, 1);
  // Stamping twice is the shape of a harness with two exit paths. Neither pass may invent a leg or lose a death.
  const twice = { contract: "x", scenarios: [{ id: "01", status: "pass" }, ABORT_SHAPE] };
  stampWitnessReport(twice, twice.scenarios);
  const after = JSON.parse(JSON.stringify(twice));
  stampWitnessReport(twice, twice.scenarios);
  assert.deepEqual(twice, after, "the second stamp changed the artifact, so the two exits do not agree");
  assert.equal(twice.aborted, 1);
  assert.equal(twice.status, "failed");
  // And a list that is not a list at all: no legs, no aborts, and a verdict the gate cannot read as green.
  const empty = stampWitnessReport({ contract: "x" }, undefined);
  assert.deepEqual(empty.scenarios, []);
  assert.equal(empty.aborted, 0);
  assert.equal(empty.status, "no_scenarios");
});

/**
 * The debt, named rather than counted away. Every harness here still writes its death record into the scenario
 * list and relies on the shared stamp to move it; the repair each one needs is to push into `aborts` instead, and
 * when one does this list has to shrink or the guard goes red. It is pinned both ways for the reason the
 * `LATE_RELEASE` list above is: a count that only ever grows notices neither the new offender nor the fix.
 */
const ABORT_IN_SCENARIOS = [
  "activity-group-sort-v26",
  "activity-suspend-resume-v26",
  "activity-table-font-v26",
  "activity-wbs-band-v26",
  "administration-v26",
  "backup-v26",
  "context-menus-v26",
  "cost-capture-v26",
  // Added by the §6 dissolve harness #2930 landed after WT-002: dissolve-v26.mjs is byte-pinned
  // (tests/test_dissolve_register_booking.py:235), so its record push is debt this census records rather than
  // edits this unit may make to the harness. The list still only shrinks for every harness this unit can touch.
  "dissolve-v26",
  "edit-find-v26",
  "edit-replace-v26",
  "exchange-v26",
  "launcher-reference-project",
  "project-register-v26",
  "ref001-register-columns-v26",
  "register-context-menus-v26",
  "res007-d6-project-link-v26",
  "res007-interval-preference-v26",
  "suspend-resume-v26",
  "tools005-summary-periods-v26",
  "wbs-cut-copy-paste-v26",
  "wbs-hierarchy-v26",
  "wbs-milestone-row-names-v26",
  "wbs-status-milestones-v26",
  "workspace-canonical-v26",
];

/** Which of these harness sources push an id ending `-aborted` into the scenario list, across a line break too. */
function abortPushing(sources) {
  const found = [];
  for (const [name, src] of sources) {
    const lines = src.split("\n");
    for (let i = 0; i < lines.length; i += 1) {
      if (!/scenarios\.push\(/.test(lines[i]) || /^\s*(?:\/\/|\*)/.test(lines[i])) continue;
      const window = lines.slice(i, i + 4).join(" ");
      // Both halves are needed: the call has to be the scenario list's, and the id it names has to carry the mark.
      // Prose above a `scenarios.push({ id: "01" … })` that mentions a sibling's abort is the shape this refuses.
      if (/-aborted/.test(window) && /id:\s*(?:"[^"]*|-aborted"|`[^`]*-aborted`)/.test(window)) {
        found.push(name);
        break;
      }
    }
  }
  return found.sort();
}

function harnessSources() {
  return readdirSync(here)
    .filter((file) => file.endsWith(".mjs") && !file.endsWith(".test.mjs") && !file.endsWith(".diag.mjs") && file !== "witness-boot.mjs")
    .map((file) => [file.replace(/\.mjs$/, ""), read(file)]);
}

test("the harnesses that still book their crash as a scenario are pinned, and the list only shrinks", () => {
  const measured = abortPushing(harnessSources());
  assert.deepEqual(
    measured,
    [...ABORT_IN_SCENARIOS].sort(),
    `the corpus no longer matches the pinned debt list: measured ${measured.join(", ") || "none"} (pinned ${ABORT_IN_SCENARIOS.length})`,
  );
  // Vacuity, the other direction: the predicate has to fire on a shape it has not seen, or a harness that starts
  // writing the record on a line of its own joins the corpus without joining the list.
  const planted = [
    "async function main() {",
    "  try { walk(); } catch (error) {",
    "    scenarios.push({",
    '      id: "planted-aborted",',
    '      name: "the run reaches its teardown without throwing",',
    '      status: "fail",',
    "    });",
    "  }",
    "}",
  ].join("\n");
  assert.deepEqual(abortPushing([["planted-witness-v26", planted]]), ["planted-witness-v26"], "a multi-line abort push escaped the census");
  // And it stays quiet on the two shapes that are not the debt: a leg that merely mentions an abort, and a harness
  // that already publishes the record where it belongs.
  assert.deepEqual(abortPushing([["clean-v26", 'scenarios.push({ id: "07", name: "abort on confirm", status: "fail" });']] ), []);
  assert.deepEqual(abortPushing([["fixed-v26", "aborts.push({ id: \"fixed-aborted\", name: \"the run reaches its teardown without throwing\", status: \"fail\" });"]]), []);
});
