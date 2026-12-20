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
import { ensurePreview, stampWitnessReport, witnessGateStatus } from "./witness-boot.mjs";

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
  assert.ok(names.length >= 71, `expected every harness the branch converted, found ${names.length} importing witness-boot`);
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
    if (!selfManaged) {
    assert.match(src, /^let baseUrl = process\.env\.CUBI_PREVIEW_URL \|\| "";$/m, `${name}: no default magic port`);
    assert.equal((src.match(/CUBI_PREVIEW_URL \|\| "http/g) || []).length, 0, `${name}: a hard-coded attach target came back`);
    // The Usage header is part of the contract too: four harnesses carried "against an already-running preview
    // at 127.0.0.1:42xx" above a booting harness, which is prose that tells the next reader to do the very
    // thing CI cannot. Checking the whole file, not just the assignment, is what makes that impossible to hide.
    assert.equal((src.match(/127\.0\.0\.1:4\d{3}/g) || []).length, 0, `${name}: a magic preview port survives, in code or in the Usage prose`);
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
    // Both shapes are checked for the same three guarantees; which lines carry them differs, so the branch is
    // read off the boot line itself rather than from a list of file names that would rot with the next batch.
    const boot = selfManaged ? null : src.match(/^\s*(const )?witness = await ensurePreview\(baseUrl(?:, log)?\);$/m);
    if (!selfManaged) {
    assert.ok(boot, `${name}: boot`);
    if (!boot[1]) assert.match(src, /^let witness = null;$/m, `${name}: module-scope boot assigns to nothing`);
    assert.match(src, /baseUrl = witness\.baseUrl;/, `${name}: adopts the booted address`);

    if (!boot[1]) {
      // The health CALL, not the string: tools005 names /preview/health in its header prose, and a guard that
      // reads a comment as a request reports a boot that is three hundred lines late.
      const health = src.match(/waitForHttp\(`\$\{baseUrl\}\/preview\/health`/);
      assert.ok(
        health && boot.index < health.index,
        `${name}: the boot has to come before the first request that needs the runtime`,
      );
    }
    }
    // Member accesses are read from driver lines only. Harness prose names files like
    // pro004-served-witness.py, and a guard that reports "calls witness.py" for a comment is the kind of
    // red that teaches everyone to ignore the guard.
    const code = src.replace(/^\/\*[\s\S]*?\*\//m, "").split("\n").filter((line) => !/^\s*(?:\/\/|\*)/.test(line)).join("\n");
    for (const used of new Set([...code.matchAll(/\bwitness\.([A-Za-z_$][\w$]*)/g)].map((m) => m[1]))) {
      for (const [i, keys] of paths.entries()) {
        assert.ok(keys.has(used), `${name}: calls witness.${used}, which ensurePreview exit path ${i} does not return`);
      }
    }
    const stopAt = src.indexOf("if (witness) await witness.stop();");
    const finAt = stopAt < 0 ? -1 : src.lastIndexOf("} finally {", stopAt);
    if (!selfManaged) {
    assert.ok(stopAt >= 0, `${name}: runtime must be stopped`);
    assert.ok(finAt >= 0, `${name}: the stop must sit in a finally block, not on the happy path`);
    // process.exit() ends the process where it is called, so one that sits BEFORE the teardown means the
    // finally above it never runs and the preview keeps the runner's port. An exit after the stop is only
    // reporting a status - activity-grid-keyboard's `main().catch(() => process.exit(1))` is that case, and a
    // blanket ban would have called a correct harness a leak.
    let at = 0;
    for (const line of src.split("\n")) {
      if (/process\.exit\(/.test(line) && !/^\s*(?:\/\/|\*)/.test(line)) {
        assert.ok(at > stopAt, `${name}: process.exit() ahead of the teardown skips the release of the witness runtime`);
      }
      at += line.length + 1;
    }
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
      // The teardown shape: stamp inside the block that releases the runtime, after the release.
      assert.ok(
        fin.indexOf("witness.stop()") < fin.indexOf("stampWitnessReport"),
        `${name}: the runtime is stopped before the report is stamped and written`,
      );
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
    // A stamped verdict reads the scenario list and nothing else (witness-boot.mjs:74-82). So a harness whose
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
    // alone; a body that pushes into a checks/results array, prints FAIL, and never touches scenarios is it.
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
      if (!/(?:checks|results)\.push\(/.test(recCode) || !/FAIL/.test(recCode) || !/\blog\(/.test(recCode)) continue;
      assert.ok(
        /scenarios\.push\(/.test(recCode),
        `${name}:${i + 1} ${fn[1]}() records checks and prints FAIL but pushes no scenario, so the stamp can write passed over a red run`,
      );
    }
  }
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
