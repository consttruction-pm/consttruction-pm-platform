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
});

test("every converted harness keeps the four witness edits", () => {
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
