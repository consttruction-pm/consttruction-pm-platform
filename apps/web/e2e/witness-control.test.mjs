#!/usr/bin/env node
/**
 * The witness harness contract, executed in CI instead of being asserted by prose in a ledger.
 *
 * Two defects in the browser witness were only visible because a leg happened to reach them:
 * `DRIVER_FIELD_COLLISION S6-REFUSED: status` fired on the fallback composition after the same rule had
 * passed unnoticed through twenty-one rows, and the planted control reported an un-planted assertion as
 * "probably green" without ever running it. A fix demonstrated by one example is not a fix applied to all
 * paths, so both rules now live in `witness-control.mjs` and this file checks them against every scenario
 * body the driver registers, on every push, with no browser and no server.
 *
 * The negative controls are load-bearing: the scan must flag an injected `status:` literal, and the plant
 * must record a condition it measured as red. A check that cannot fail is the defect this unit is fixing.
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  HARNESS_RECORD_FIELDS, assertionFailure, collidingFields, ledgerCollisions, makeExpect,
} from "./witness-control.mjs";
import { parseModule, registeredScenarioIds, scanScenarioBodies } from "./witness-scan.mjs";

const here = dirname(fileURLToPath(import.meta.url));
// Mutant anchors are multi-line, so a CRLF checkout must not silently turn "anchor not found" into a pass.
const driverSource = readFileSync(join(here, "assistant-native-witness.mjs"), "utf8").replace(/\r\n/g, "\n");

test("the harness owns its verdict columns and says so", () => {
  for (const field of ["id", "surface", "name", "status", "duration_ms", "error", "returned_fields"]) {
    assert.ok(HARNESS_RECORD_FIELDS.includes(field), `${field} must be harness-owned`);
  }
  assert.deepEqual(collidingFields({ note: "x", sources: ["dom"] }), []);
  assert.deepEqual(collidingFields({ status: "A read was taken", turn: {} }), ["status"]);
});

test("an un-planted expectation runs the real assertion path", () => {
  const sink = [];
  const expect = makeExpect({ plantIds: new Set(), sink: (r) => sink.push(r) });
  assert.equal(expect(true, "should not fire", "S1-RISK"), true);
  assert.throws(() => expect(false, "the panel did not answer", "S1-RISK"), (error) => {
    return error.message.startsWith(assertionFailure("the panel did not answer").slice(0, 17))
      && error.message.includes("the panel did not answer");
  });
  assert.equal(sink.length, 0, "an un-planted row must not write control evidence");
});

test("a plant records the condition it measured, green", () => {
  const sink = [];
  const expect = makeExpect({ plantIds: new Set(["S2-RACE"]), sink: (r) => sink.push(r) });
  assert.throws(() => expect(true, "the raced submit could not run", "S2-RACE"), (error) => {
    assert.ok(error.message.startsWith("ASSERTION_FAILED: PLANTED_EXPECTATION_FAILED: S2-RACE"), error.message);
    assert.match(error.message, /came back green/);
    assert.match(error.message, /the raced submit could not run/);
    return true;
  });
  assert.equal(sink.length, 1);
  assert.equal(sink[0].scenario, "S2-RACE");
  assert.equal(sink[0].un_planted_result, "green");
  assert.equal(sink[0].un_planted_failure, null);
});

test("a plant measures a red condition instead of claiming one", () => {
  const sink = [];
  const expect = makeExpect({ plantIds: new Set(["S5-HEALTH"]), sink: (r) => sink.push(r) });
  assert.throws(() => expect(false, 'the health block claims " + json(health) + "', "S5-HEALTH"), (error) => {
    assert.match(error.message, /came back red/);
    return true;
  });
  assert.equal(sink.length, 1);
  assert.equal(sink[0].un_planted_result, "red");
  assert.ok(
    String(sink[0].un_planted_failure).startsWith("ASSERTION_FAILED:"),
    `the recorded failure must come from the assertion path, got ${sink[0].un_planted_failure}`,
  );
});

test("a plant list reds every named row and leaves the others alone", () => {
  const sink = [];
  const expect = makeExpect({
    plantIds: new Set(["S2-RACE", "S1-UNKNOWN"]),
    sink: (r) => sink.push(r),
  });
  for (const id of ["S2-RACE", "S1-UNKNOWN"]) {
    assert.throws(() => expect(true, `planted ${id}`, id), /PLANTED_EXPECTATION_FAILED/);
  }
  assert.equal(expect(true, "not planted", "S1-STORE"), true);
  assert.deepEqual(sink.map((record) => record.scenario), ["S2-RACE", "S1-UNKNOWN"]);
});

test("every scenario body in the driver is scanned, and none owns a harness field", () => {
  const registered = registeredScenarioIds(driverSource);
  assert.ok(registered.length >= 20, `the driver registers only ${registered.length} scenarios`);
  assert.equal(new Set(registered).size, registered.length, "a scenario id is registered twice");
  const rows = scanScenarioBodies(driverSource);
  assert.equal(rows.length, registered.length, "the scan skipped a registered scenario");
  const offenders = rows.flatMap((row) => row.offenders);
  assert.deepEqual(offenders, [], `scenario bodies own harness fields: ${offenders.join(", ")}`);
  // "No offenders" is only worth stating if the scan really sees what each body publishes. Every registered
  // body must resolve to at least one published key, and no spread may be left unresolved: an unresolved
  // spread is a body whose columns the static half cannot vouch for.
  const silent = rows.filter((row) => row.own_keys.length + row.resolved_keys.length === 0).map((row) => row.id);
  assert.deepEqual(silent, [], `bodies whose published keys the scan cannot see: ${silent.join(", ")}`);
  const guessing = rows.filter((row) => row.unresolved_spreads.length)
    .map((row) => `${row.id}(${row.unresolved_spreads.join("+")})`);
  assert.deepEqual(guessing, [], `unresolved spreads hide published columns: ${guessing.join(", ")}`);
  const keys = rows.reduce((sum, row) => sum + row.own_keys.length + row.resolved_keys.length, 0);
  assert.ok(keys >= 100, `the scan resolved only ${keys} published keys across ${rows.length} bodies`);
});

function count(source, needle) {
  return source.split(needle).length - 1;
}

/** Puts `text` in front of an anchor that must exist exactly once, so a drifting driver cannot vacate a control. */
function inject(source, anchor, text) {
  const at = source.indexOf(anchor);
  assert.ok(at >= 0, `mutant anchor absent from the driver: ${anchor.slice(0, 60)}`);
  assert.equal(count(source, anchor), 1, `mutant anchor is not unique: ${anchor.slice(0, 60)}`);
  return source.slice(0, at) + text + source.slice(at);
}

test("the scan catches the defect the witness actually hit", () => {
  const registration = 'await scenario(workspaceFallback, "S6-REFUSED"';
  assert.equal(count(driverSource, registration), 1, "the rename anchor is not unique");
  const renamed = driverSource.replace(registration, 'await scenario(workspaceFallback, "S6-MUTANT"');
  // The body's own return literal is the historic shape: a `status` key there overwrote the verdict column.
  const injected = inject(renamed, "panel_statement: view.status,",
    'status: "MUTANT: a body writing the verdict column", ');
  const hit = scanScenarioBodies(injected).find((row) => row.id === "S6-MUTANT");
  assert.ok(hit, "the mutant scenario was not registered by the scan");
  assert.ok(hit.offenders.includes("S6-MUTANT:status"), `the scan missed the planted collision: ${hit.offenders}`);
  // The same scan over the untouched driver must stay clean, so the mutant is the only reason it is red.
  assert.deepEqual(scanScenarioBodies(driverSource).flatMap((row) => row.offenders), []);
});

test("a harness field smuggled through a spread is caught too", () => {
  // S5-FALLBACK publishes `{ sources, turn, ...view }`, where `view` is a page-side object built from a
  // template string: resolving that string is what makes the "all bodies" claim more than a keyword search.
  const injected = inject(driverSource, 'fallback_panel: document.querySelector("#aiw-fallback")?.hidden ?? null,',
    'status: "MUTANT: a page-side verdict",\n        ');
  const hit = scanScenarioBodies(injected).find((row) => row.id === "S5-FALLBACK");
  assert.ok(hit.offenders.includes("S5-FALLBACK:status"), `the spread hid the collision: ${hit.offenders}`);
  assert.deepEqual(hit.unresolved_spreads, [], "the page-side source stopped resolving");
});

test("a harness field returned bare is caught too", () => {
  // S2-MOUNT publishes `return view;` with no object literal in the body at all.
  const injected = inject(driverSource, 'actions_panel: Boolean(document.querySelector("#cp-ai-action-panel")),',
    'error: "MUTANT: a bare-returned verdict",\n          ');
  const hit = scanScenarioBodies(injected).find((row) => row.id === "S2-MOUNT");
  assert.ok(hit.offenders.includes("S2-MOUNT:error"), `the bare return hid the collision: ${hit.offenders}`);
});

test("the driver parses, so the scan cannot silently register fewer bodies", () => {
  // A body the parser cannot reach simply never appears as a row, which would make "no offenders" true by
  // absence. The parse check is validated against a broken snippet so it can actually fail.
  const diagnostics = parseModule(driverSource).parseDiagnostics;
  assert.ok(Array.isArray(diagnostics),
    "the parser stopped exposing parse diagnostics, so this check measures nothing");
  assert.deepEqual(diagnostics.map((item) => item.code), [], "the driver has syntax errors");
  const broken = parseModule("const a = ;\n").parseDiagnostics;
  assert.ok(Array.isArray(broken) && broken.length > 0, "the parse check cannot detect a broken module");
});

test("published ledger rows are checked against the harness columns", () => {
  assert.deepEqual(ledgerCollisions([{ id: "S1-RISK", returned_fields: ["sources", "turn"] }]), []);
  assert.deepEqual(
    ledgerCollisions([{ id: "S6-REFUSED", returned_fields: ["status", "turn"] }]),
    ["S6-REFUSED:status"],
  );
});
