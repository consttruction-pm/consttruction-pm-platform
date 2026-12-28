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
 *
 * A third class arrived with the plant itself: forcing a red by throwing abandoned the row's turn in flight,
 * and the next row graded the page that left. The forced red is now deferred to the end of its own body, and
 * every red in a planted leg has to be attributable to a plant or to the clean leg on the same head.
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  HARNESS_RECORD_FIELDS, assertionFailure, collidingFields, isPlantedFailure, ledgerCollisions,
  makeExpect, plantAttribution, plantCoverage, plantMeasurementCoverage, takePlant,
} from "./witness-control.mjs";
import {
  parseModule, registeredScenarioIds, scanScenarioBodies, typescriptAvailable, TYPESCRIPT_UNAVAILABLE_REASON,
} from "./witness-scan.mjs";

const here = dirname(fileURLToPath(import.meta.url));
/**
 * Five legs below walk the driver's AST; thirteen do not need a parser at all.
 *
 * Measured 2026-12-28 on a checkout with no node_modules, this file could not even load: the scan module's
 * top-level `import ts from "typescript"` threw ERR_MODULE_NOT_FOUND and every leg went unreached, including the
 * plant and verdict-column rules that need nothing but `witness-control.mjs`. A missing declared dependency is a
 * condition this file can name, so the five parser legs now skip with `TYPESCRIPT_UNAVAILABLE_REASON` and the
 * thirteen stay hard. CI installs the dependency and runs all eighteen.
 */
const NEEDS_PARSER = typescriptAvailable() ? false : TYPESCRIPT_UNAVAILABLE_REASON;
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

test("a plant records the condition it measured and waits for the body to finish", () => {
  const sink = [];
  const pending = { id: null, message: null };
  const expect = makeExpect({ plantIds: new Set(["S2-RACE"]), sink: (r) => sink.push(r), pending });
  // Throwing here is the defect this rule replaced: the row abandoned a turn in flight and the next row
  // graded a page the harness had half-run.
  assert.equal(expect(true, "the raced submit could not run", "S2-RACE"), true,
    "a plant must not abort its own scenario body");
  assert.equal(sink.length, 1);
  assert.equal(sink[0].scenario, "S2-RACE");
  assert.equal(sink[0].un_planted_result, "green");
  assert.equal(sink[0].un_planted_failure, null);
  assert.equal(pending.id, "S2-RACE");
  assert.match(pending.message, /^PLANTED_EXPECTATION_FAILED: S2-RACE/);
  assert.match(pending.message, /came back green/);
  assert.match(pending.message, /the raced submit could not run/);
  assert.ok(isPlantedFailure(pending.message), "the forced red must stay distinguishable from a product red");
  const claimed = takePlant(pending, "S2-RACE");
  assert.ok(claimed.includes("PLANTED_EXPECTATION_FAILED"));
  assert.equal(pending.id, null, "a claimed plant must not survive into the next row");
  assert.equal(takePlant(pending, "S2-RACE"), null, "the same plant cannot fire twice");
});

test("a plant armed without a pending slot is refused", () => {
  // Without the slot the only way to force a red is to abandon the row mid-body, which is the leak.
  assert.throws(() => makeExpect({ plantIds: new Set(["S2-RACE"]), sink: () => {} }),
    /PLANT_NEEDS_PENDING_SLOT/);
  assert.doesNotThrow(() => makeExpect({ plantIds: new Set(), sink: () => {} }),
    "an un-planted run needs no slot");
});

test("a plant measures a red condition instead of claiming one", () => {
  const sink = [];
  const pending = { id: null, message: null };
  const expect = makeExpect({
    plantIds: new Set(["S5-HEALTH"]), sink: (r) => sink.push(r), pending,
  });
  assert.equal(expect(false, 'the health block claims " + json(health) + "', "S5-HEALTH"), true);
  assert.equal(sink.length, 1);
  assert.equal(sink[0].un_planted_result, "red");
  assert.ok(
    String(sink[0].un_planted_failure).startsWith("ASSERTION_FAILED:"),
    `the recorded failure must come from the assertion path, got ${sink[0].un_planted_failure}`,
  );
  assert.match(pending.message, /came back red/);
});

test("a plant list contradicts every named row and leaves the others alone", () => {
  const sink = [];
  const pending = { id: null, message: null };
  const expect = makeExpect({
    plantIds: new Set(["S2-RACE", "S1-UNKNOWN"]), sink: (r) => sink.push(r), pending,
  });
  for (const id of ["S2-RACE", "S1-UNKNOWN"]) {
    assert.equal(expect(true, `planted ${id}`, id), true);
    // Each row's body ends before the next row starts, which is how the driver claims them.
    assert.match(takePlant(pending, id), new RegExp(`PLANTED_EXPECTATION_FAILED: ${id}`));
  }
  assert.equal(expect(true, "not planted", "S1-STORE"), true);
  assert.equal(takePlant(pending, "S1-STORE"), null, "an un-planted row cannot inherit a plant");
  assert.deepEqual(sink.map((record) => record.scenario), ["S2-RACE", "S1-UNKNOWN"]);
});

test("every scenario body in the driver is scanned, and none owns a harness field", { skip: NEEDS_PARSER }, () => {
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

test("the scan catches the defect the witness actually hit", { skip: NEEDS_PARSER }, () => {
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

test("a harness field smuggled through a spread is caught too", { skip: NEEDS_PARSER }, () => {
  // S5-FALLBACK publishes `{ sources, turn, ...view }`, where `view` is a page-side object built from a
  // template string: resolving that string is what makes the "all bodies" claim more than a keyword search.
  const injected = inject(driverSource, 'fallback_panel: document.querySelector("#aiw-fallback")?.hidden ?? null,',
    'status: "MUTANT: a page-side verdict",\n        ');
  const hit = scanScenarioBodies(injected).find((row) => row.id === "S5-FALLBACK");
  assert.ok(hit.offenders.includes("S5-FALLBACK:status"), `the spread hid the collision: ${hit.offenders}`);
  assert.deepEqual(hit.unresolved_spreads, [], "the page-side source stopped resolving");
});

test("a harness field returned bare is caught too", { skip: NEEDS_PARSER }, () => {
  // S2-MOUNT publishes `return view;` with no object literal in the body at all.
  const injected = inject(driverSource, 'actions_panel: Boolean(document.querySelector("#cp-ai-action-panel")),',
    'error: "MUTANT: a bare-returned verdict",\n          ');
  const hit = scanScenarioBodies(injected).find((row) => row.id === "S2-MOUNT");
  assert.ok(hit.offenders.includes("S2-MOUNT:error"), `the bare return hid the collision: ${hit.offenders}`);
});

test("the driver parses, so the scan cannot silently register fewer bodies", { skip: NEEDS_PARSER }, () => {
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

test("a planted name that never fires is reported instead of counted", () => {
  // Naming S5-HEALTH in an enabled leg plants nothing, and the ledger used to claim a three-row control
  // anyway. Coverage is now the difference between the names armed and the rows that threw a plant.
  const coverage = plantCoverage(new Set(["S2-RACE", "S1-UNKNOWN", "S5-HEALTH"]),
    ["S2-RACE", "S1-UNKNOWN"]);
  assert.deepEqual(coverage.fired, ["S1-UNKNOWN", "S2-RACE"]);
  assert.deepEqual(coverage.unreached, ["S5-HEALTH"]);
  assert.deepEqual(plantCoverage(new Set(["S1-EMPTY"]), ["S1-EMPTY"]),
    { fired: ["S1-EMPTY"], unreached: [] });
  // A row that reds without being armed must not inflate the coverage of the names that were.
  assert.deepEqual(plantCoverage(new Set(["S1-EMPTY"]), ["S1-EMPTY", "S9-GHOST"]).fired, ["S1-EMPTY"]);
  assert.deepEqual(plantCoverage(new Set(), []).unreached, []);
});

test("the harness's forced red stays distinguishable from a product red", () => {
  // Attribution depends on this: the wrapper may only excuse a red the plant itself wrote, and a product red
  // has to keep reporting the page exactly as the surface left it.
  const sink = [];
  const pending = { id: null, message: null };
  const expect = makeExpect({ plantIds: new Set(["S2-RACE"]), sink: (r) => sink.push(r), pending });
  expect(true, "the raced submit could not run: {}", "S2-RACE");
  const planted = takePlant(pending, "S2-RACE");
  assert.ok(planted, "the plant stopped forcing its row red");
  assert.ok(isPlantedFailure(assertionFailure(planted)), "the message a row throws must read as a plant");
  assert.equal(isPlantedFailure(assertionFailure("an ordinary product red")), false,
    "a product red would be mistaken for a plant, so its red could be excused from attribution");
});

test("the driver defers every forced red to the end of its own row", () => {
  // These anchors are the isolation rule itself. A phase rewrite that drops one silently returns the leg to
  // the behaviour that made S2-PROPOSALS red against a page the harness had left mid-turn.
  assert.equal(count(driverSource, "const forced = takePlant(plantPending, id);"), 1,
    "the driver no longer claims its plant after the body finishes");
  assert.equal(count(driverSource, "if (forced) throw new Error(assertionFailure(forced));"), 1,
    "a claimed plant that is never thrown cannot make the row red");
  assert.equal(count(driverSource, "takePlant(plantPending, id);"), 2,
    "a row that threw before forcing must still clear the slot");
  assert.equal(count(driverSource, "plantedFired.add(record.scenario)"), 1,
    "the driver stopped recording which plants fired, so coverage would be invented");
  for (const gone of ["setRemount", "plant_surface_reset", "current.remount"]) {
    assert.equal(count(driverSource, gone), 0, `${gone} is back: re-mounting repaired the page instead of `
      + "leaving it where a passing row would have left it");
  }
  const dropped = driverSource.replace("if (forced) throw new Error(assertionFailure(forced));", "");
  assert.notEqual(count(dropped, "if (forced) throw new Error(assertionFailure(forced));"), 1,
    "this check cannot notice the forced red going missing, so it would pass by absence");
});

test("a plant-leg red is only a finding when the clean leg cannot explain it", () => {
  const armed = ["S0-COMPOSED", "S1-UNKNOWN", "S2-RACE"];
  assert.deepEqual(plantAttribution({ fired: armed, cleanReds: [], plantReds: [...armed] }),
    { unexplained: [], attribution: "CLEAN" });
  // The exact shape this head produced before the rule existed: a fourth row, red for a harness reason.
  const leak = plantAttribution({ fired: armed, cleanReds: [], plantReds: [...armed, "S2-PROPOSALS"] });
  assert.deepEqual(leak.unexplained, ["S2-PROPOSALS"]);
  assert.equal(leak.attribution, "CONTAMINATED");
  // A row already red in the clean leg on the same head is a product finding, not contamination.
  assert.deepEqual(plantAttribution({ fired: ["S2-RACE"], cleanReds: ["S3-SCAN"], plantReds: ["S3-SCAN", "S2-RACE"] }).unexplained,
    [], "a pre-existing product red must not be reported as harness leakage");
  assert.deepEqual(plantAttribution({ plantReds: ["S2-RACE"] }).unexplained, ["S2-RACE"],
    "a red with no plant behind it and no clean-leg history is never explained by absence");
  assert.deepEqual(plantAttribution({ fired: ["S2-RACE"], plantReds: ["S2-RACE", "S2-RACE"] }),
    { unexplained: [], attribution: "CLEAN" }, "a repeated row name cannot inflate the count");
});

test("coverage of a deferred plant counts rows, not measurement records", () => {
  // The shape the H5 leg really produced: three armed rows, sixteen measurements, because a planted row now
  // finishes its body and each of its own assertions records what it measured. A readback that compared
  // records to the armed list refused that leg as incomplete while every named row had in fact fired.
  const armed = ["S0-COMPOSED", "S1-UNKNOWN", "S2-RACE"];
  const checks = [
    ...Array.from({ length: 7 }, () => ({ scenario: "S0-COMPOSED", un_planted_result: "green" })),
    ...Array.from({ length: 3 }, () => ({ scenario: "S1-UNKNOWN", un_planted_result: "green" })),
    ...Array.from({ length: 6 }, () => ({ scenario: "S2-RACE", un_planted_result: "green" })),
  ];
  const full = plantMeasurementCoverage(armed, checks);
  assert.deepEqual(full.rows, armed);
  assert.deepEqual(full.per_row, ["S0-COMPOSED:7green+0red", "S1-UNKNOWN:3green+0red", "S2-RACE:6green+0red"]);
  assert.deepEqual(full.unmeasured, []);
  assert.equal(full.coverage, "COMPLETE", "over-coverage of a row that ran all its assertions is not a gap");
  // A name whose body never ran has no record at all: that is the gap this rule exists to catch.
  const gap = plantMeasurementCoverage(armed, checks.filter((c) => c.scenario !== "S1-UNKNOWN"));
  assert.deepEqual(gap.unmeasured, ["S1-UNKNOWN"]);
  assert.equal(gap.coverage, "INCOMPLETE");
  // Measured reds are coverage too: the plant contradicted a condition the page genuinely failed.
  assert.deepEqual(plantMeasurementCoverage(["S2-RACE"], [{ scenario: "S2-RACE", un_planted_result: "red" }]).per_row,
    ["S2-RACE:0green+1red"]);
  // A record for a row nobody armed may not stand in for an armed row that never ran.
  assert.deepEqual(plantMeasurementCoverage(["S5-HEALTH"], checks).unmeasured, ["S5-HEALTH"]);
  assert.equal(plantMeasurementCoverage(armed, []).coverage, "INCOMPLETE");
  assert.equal(plantMeasurementCoverage([], []).coverage, "COMPLETE", "no armed name means nothing to measure");
  // The stale equality this replaces: same rows, more records, verdict unchanged.
  assert.equal(plantMeasurementCoverage(armed, [...checks, checks[0]]).coverage, "COMPLETE");
});

test("the leg readback shares these rules instead of restating them", () => {
  // `tools/assistant-legs-trio.sh` is the instrument that turns a ledger into a stage verdict, and it carries
  // the committed evidence for this unit. If it re-derived coverage or attribution inline, the copy CI tests
  // could drift from the copy that decides PASS — which is how the records-vs-rows rule outlived the design
  // change that made it wrong and refused a leg whose three plants had all fired.
  const trio = readFileSync(join(here, "..", "..", "..", "docs", "workspace", "evidence",
    "assistant-native-browser-witness-2026-12-17", "tools", "assistant-legs-trio.sh"), "utf8")
    .replace(/\r\n/g, "\n");
  assert.match(trio, /plantAttribution, plantMeasurementCoverage/,
    "the readback stopped importing the tested rules and is inventing its own");
  assert.equal(count(trio, "checks.length === armed.length"), 0,
    "the pre-deferral equality is back: a planted row that measures every assertion it owns would be refused");
  // A refusal line has to name itself. Both of these once referenced a shell variable that JavaScript never
  // had, so the leg exited non-zero on a ReferenceError and the log carried a stack trace instead of the code.
  for (const refusal of ["PLANT_MEASUREMENT_REFUSED", "PLANT_ATTRIBUTION_REFUSED", "PLANT_READBACK_DISAGREEMENT"]) {
    const line = trio.split("\n").find((l) => l.includes(refusal) && l.includes("console.log"));
    assert.ok(line, `${refusal} is no longer printed by the readback`);
    assert.doesNotMatch(line, /\$\{label\}/, `${refusal} interpolates a shell variable inside node and crashes`);
  }
});
