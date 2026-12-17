/**
 * The witness harness's own contract, separated from the driver so CI can execute it.
 *
 * Two rules live here because both were broken by this unit and both were only visible when a leg happened
 * to reach them: a scenario body that returns a field the harness owns silently rewrites its own verdict
 * column, and a planted control that reports an un-planted condition it never ran proves nothing about
 * non-vacuity. Keeping them importable means `npm test` checks them against every scenario body in the
 * driver on every push, instead of waiting for one browser leg to trip over them.
 *
 * The static half of the scan lives in `witness-scan.mjs`, which needs a real parser; this module is what
 * the driver itself loads, so it stays dependency-free.
 */

/** Fields the harness writes into a scenario row; a body may not supply any of them. */
export const HARNESS_RECORD_FIELDS = [
  "id", "surface", "name", "status", "duration_ms", "error", "returned_fields",
];

/** The failure text a product red takes, so a plant stays distinguishable from a harness abort. */
export const ASSERTION_PREFIX = "ASSERTION_FAILED";

export function assertionFailure(message) {
  return `${ASSERTION_PREFIX}: ${message}`;
}

/** Marks the red a plant forced, so a harness abort stays distinguishable from a product red. */
export const PLANT_FAILURE_MARK = "PLANTED_EXPECTATION_FAILED";

export function isPlantedFailure(message) {
  return String(message ?? "").includes(PLANT_FAILURE_MARK);
}

/**
 * Builds the driver's `expect`.
 *
 * `sink` receives one record per planted scenario. The un-planted assertion is executed through the same
 * path a product red takes, so `un_planted_result` measures what the page really did rather than guessing
 * that it "probably" passed; the row is then forced red, because a green ledger has to be capable of being
 * contradicted.
 *
 * The forced red is deferred to the end of the body through `pending`, and a plant armed without that slot
 * is refused. Throwing at the first planted assertion used to abandon the row mid-flight: `S2-RACE` left its
 * raced submit in flight, and the next workspace row graded a page the aborted row had half-run. A row that
 * runs to completion and is *then* forced red leaves the surface exactly where the same row leaves it when
 * it passes, so no per-surface repair of the page is needed and no following row can inherit the plant.
 */
export function makeExpect({ plantIds = new Set(), sink = () => {}, pending = null } = {}) {
  if (plantIds.size && !pending) throw new Error("PLANT_NEEDS_PENDING_SLOT: a plant must not abort its row");
  return function expect(condition, message, scenarioId) {
    if (plantIds.has(scenarioId)) {
      let measured;
      let failure = null;
      try {
        if (!condition) throw new Error(assertionFailure(message));
        measured = "green";
      } catch (error) {
        measured = "red";
        failure = String(error instanceof Error ? error.message : error);
      }
      sink({
        scenario: scenarioId,
        un_planted_result: measured,
        un_planted_failure: failure,
        observed: String(message).slice(0, 400),
        at: new Date().toISOString(),
      });
      if (!pending.id) {
        pending.id = scenarioId;
        pending.message = plantFailureText(scenarioId, measured, failure ?? String(message));
      }
      return true;
    }
    if (!condition) throw new Error(assertionFailure(message));
    return true;
  };
}

/** The text a forced red carries, so the ledger names the condition the plant contradicted. */
export function plantFailureText(scenarioId, unPlantedResult, message) {
  return `${PLANT_FAILURE_MARK}: ${scenarioId} ran the un-planted assertion through the real path and it `
    + `came back ${unPlantedResult}; the plant forces this row red at the end of its body, so a green ledger `
    + `cannot be vacuous and no following row inherits an abandoned turn. Measured observation: `
    + `${String(message).slice(0, 400)}`;
}

/**
 * Claims the deferred red for the row whose body just finished. Returns null for every other row, and can
 * only be claimed once, so a plant cannot survive into the row after the one it was armed for.
 */
export function takePlant(pending, scenarioId) {
  if (!pending || pending.id !== scenarioId) return null;
  const message = pending.message;
  pending.id = null;
  pending.message = null;
  return message;
}

/**
 * Which rows the plants actually measured, counted by row rather than by record.
 *
 * A deferred red lets its body keep running, so one planted row writes a measurement for every assertion it
 * owns (`S0-COMPOSED` measured seven on the H5 leg). Counting records against the armed list would call that
 * over-coverage and refuse a leg that contradicted every row it named, which is the opposite failure from the
 * one `plantCoverage` guards against. `unmeasured` is still the real risk: an armed name whose body never ran
 * has no record at all.
 */
export function plantMeasurementCoverage(armedIds, checks) {
  const armed = [...new Set(armedIds ?? [])];
  const byRow = new Map();
  for (const record of checks ?? []) {
    const row = record?.scenario;
    if (!armed.includes(row)) continue;
    const seen = byRow.get(row) ?? { measurements: 0, green: 0, red: 0 };
    seen.measurements += 1;
    if (record.un_planted_result === "green") seen.green += 1;
    else if (record.un_planted_result === "red") seen.red += 1;
    byRow.set(row, seen);
  }
  const rows = [...byRow.keys()].sort();
  const unmeasured = armed.filter((id) => !byRow.has(id));
  return {
    rows,
    per_row: rows.map((id) => `${id}:${byRow.get(id).green}green+${byRow.get(id).red}red`),
    unmeasured,
    coverage: unmeasured.length === 0 && rows.length === armed.length ? "COMPLETE" : "INCOMPLETE",
  };
}

/**
 * Every red in a planted leg has to be explainable: either the plant contradicted that row, or the same row
 * was already red in the clean leg on the same head. Anything else measured the harness, not the product,
 * which is exactly how a planted abort used to turn an unrelated row red while the ledger still read as a
 * three-row control.
 */
export function plantAttribution({ fired = [], cleanReds = [], plantReds = [] } = {}) {
  const explained = new Set([...fired, ...cleanReds]);
  const unexplained = [...new Set(plantReds)].filter((id) => !explained.has(id)).sort();
  return { unexplained, attribution: unexplained.length ? "CONTAMINATED" : "CLEAN" };
}

/** The keys a body tried to publish, and which of them the harness owns. */
export function collidingFields(detail, fields = HARNESS_RECORD_FIELDS) {
  if (detail === null || typeof detail !== "object") return [];
  return fields.filter((field) => field in detail);
}

/**
 * Runtime half of the rule, over the rows a leg published. `returned_fields` is the harness's own column, so
 * it is excluded from the list it is checked against; every other harness column must never arrive from a
 * body. This is what turns "one collision fired" into "no collision exists in any executed row".
 */
export function ledgerCollisions(rows, fields = HARNESS_RECORD_FIELDS) {
  const owned = fields.filter((field) => field !== "returned_fields");
  const out = [];
  for (const row of rows ?? []) {
    for (const key of row.returned_fields ?? []) {
      if (owned.includes(key)) out.push(`${row.id}:${key}`);
    }
  }
  return out;
}

/**
 * Which planted rows really fired.
 *
 * A plant name that no armed scenario matches used to be silently ignored, so a leg could report a
 * three-row control while only two rows ran: `S5-HEALTH` is registered in the uncompounded composition
 * only, and naming it in an enabled-phase leg planted nothing. Coverage is published next to the checks so a
 * reader can see the gap rather than infer that the control was weaker than the ledger claimed.
 */
export function plantCoverage(plantIds, firedIds) {
  const fired = [...new Set([...(firedIds ?? [])].filter((id) => plantIds.has(id)))].sort();
  return { fired, unreached: [...plantIds].filter((id) => !fired.includes(id)).sort() };
}
