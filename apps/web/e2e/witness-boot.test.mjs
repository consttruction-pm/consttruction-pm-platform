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
const read = (name) => readFileSync(join(here, name), "utf8");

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
  assert.ok(names.length >= 50, `expected the four converted batches, found ${names.length} harnesses importing witness-boot`);
  for (const name of names) {
    const src = read(`${name}.mjs`);
    assert.match(src, /import \{ ensurePreview, stampWitnessReport \} from "\.\/witness-boot\.mjs";/, `${name}: import`);
    assert.match(src, /^let baseUrl = process\.env\.CUBI_PREVIEW_URL \|\| "";$/m, `${name}: no default magic port`);
    assert.equal((src.match(/CUBI_PREVIEW_URL \|\| "http/g) || []).length, 0, `${name}: a hard-coded attach target came back`);
    // The Usage header is part of the contract too: four harnesses carried "against an already-running preview
    // at 127.0.0.1:42xx" above a booting harness, which is prose that tells the next reader to do the very
    // thing CI cannot. Checking the whole file, not just the assignment, is what makes that impossible to hide.
    assert.equal((src.match(/127\.0\.0\.1:4\d{3}/g) || []).length, 0, `${name}: a magic preview port survives, in code or in the Usage prose`);
    // Batches 1-3 declare the runtime inside main, where the teardown can see it. Batch 4 converts harnesses
    // whose state and teardown live at module scope, so the boot has to be an assignment to `let witness`.
    // Both shapes are checked for the same three guarantees; which lines carry them differs, so the branch is
    // read off the boot line itself rather than from a list of file names that would rot with the next batch.
    const boot = src.match(/^\s*(const )?witness = await ensurePreview\(baseUrl(?:, log)?\);$/m);
    assert.ok(boot, `${name}: boot`);
    if (!boot[1]) assert.match(src, /^let witness = null;$/m, `${name}: module-scope boot assigns to nothing`);
    assert.match(src, /baseUrl = witness\.baseUrl;/, `${name}: adopts the booted address`);
    if (!boot[1]) {
      const health = src.indexOf("/preview/health");
      assert.ok(
        health >= 0 && boot.index < health,
        `${name}: the boot has to come before the first request that needs the runtime`,
      );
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
    assert.ok(stopAt >= 0, `${name}: runtime must be stopped`);
    const finAt = src.lastIndexOf("} finally {", stopAt);
    assert.ok(finAt >= 0, `${name}: the stop must sit in a finally block, not on the happy path`);
    // Read the teardown from the stop onward rather than from the file's first `finally`: a harness may
    // close a browser in an inner finally, and that one has nothing to do with the witness runtime.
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
      const lines = src.split("\n");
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
});
