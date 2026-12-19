/**
 * CB-50 — unit checks for e2e/witness-boot.mjs and for the harnesses converted with it.
 *
 * These are the tests that do NOT need a browser: the gate's counting rule, the report stamp, and the
 * static shape every converted harness must keep (boots, stops first in the finally, stamps before it
 * serialises, and no longer names a magic port as its default target). A witness run on the hosted runner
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

test("every converted harness keeps the four witness edits", () => {
  const paths = bootPaths();
  assert.equal(paths.length, 2, "ensurePreview is expected to have exactly the attach and boot exits");
  for (const [i, keys] of paths.entries()) {
    assert.ok(keys.has("baseUrl") && keys.has("stop"), `ensurePreview exit path ${i} returns ${[...keys]}, a harness needs baseUrl and stop on every path`);
  }
  const names = readdirSync(here)
    .filter((file) => file.endsWith(".mjs") && !file.endsWith(".test.mjs") && file !== "witness-boot.mjs")
    .filter((file) => read(file).includes("./witness-boot.mjs"))
    .map((file) => file.replace(/\.mjs$/, ""));
  assert.ok(names.length >= 4, `expected the batch-1 harnesses, found ${names.length}`);
  for (const name of names) {
    const src = read(`${name}.mjs`);
    assert.match(src, /import \{ ensurePreview, stampWitnessReport \} from "\.\/witness-boot\.mjs";/, `${name}: import`);
    assert.match(src, /^let baseUrl = process\.env\.CUBI_PREVIEW_URL \|\| "";$/m, `${name}: no default magic port`);
    assert.equal((src.match(/CUBI_PREVIEW_URL \|\| "http/g) || []).length, 0, `${name}: a hard-coded attach target came back`);
    assert.match(src, /const witness = await ensurePreview\(baseUrl(?:, log)?\);/, `${name}: boot`);
    assert.match(src, /baseUrl = witness\.baseUrl;/, `${name}: adopts the booted address`);
    for (const used of new Set([...src.matchAll(/\bwitness\.([A-Za-z_$][\w$]*)/g)].map((m) => m[1]))) {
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
    assert.ok(
      fin.indexOf("witness.stop()") < fin.indexOf("stampWitnessReport"),
      `${name}: the runtime is stopped before the report is stamped and written`,
    );
    assert.ok(
      fin.indexOf("stampWitnessReport") < (fin.match(/writeFileSync|writeReport\(\)/)?.index ?? Number.MAX_SAFE_INTEGER),
      `${name}: the stamp must precede the write, or the artifact carries no outcome`,
    );
  }
});
