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

/**
 * Builds the driver's `expect`.
 *
 * `sink` receives one record per planted scenario. The un-planted assertion is executed through the same
 * path a product red takes, so `un_planted_result` measures what the page really did rather than guessing
 * that it "probably" passed; the plant then forces the row red, because a green ledger has to be capable of
 * being contradicted. The thrown message carries the `ASSERTION_FAILED` prefix on purpose: a product red
 * leaves the run to measure the remaining surfaces, so a plant list can prove several rows red in one leg.
 */
export function makeExpect({ plantIds = new Set(), sink = () => {} } = {}) {
  return function expect(condition, message, scenarioId) {
    if (plantIds.has(scenarioId)) {
      let measured;
      try {
        if (!condition) throw new Error(assertionFailure(message));
        measured = { un_planted_result: "green", un_planted_failure: null };
      } catch (error) {
        measured = {
          un_planted_result: "red",
          un_planted_failure: String(error instanceof Error ? error.message : error).slice(0, 400),
        };
      }
      sink({
        scenario: scenarioId,
        ...measured,
        observed: String(message).slice(0, 400),
        at: new Date().toISOString(),
      });
      throw new Error(assertionFailure(
        `PLANTED_EXPECTATION_FAILED: ${scenarioId} ran the un-planted assertion through the real path and it ` +
        `came back ${measured.un_planted_result}; the plant makes this row fail so a green ledger cannot be ` +
        `vacuous. Measured observation: ${measured.un_planted_failure ?? String(message).slice(0, 400)}`,
      ));
    }
    if (!condition) throw new Error(assertionFailure(message));
    return true;
  };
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

/** Marks the red a plant forced, so a harness abort stays distinguishable from a product red. */
export const PLANT_FAILURE_MARK = "PLANTED_EXPECTATION_FAILED";

export function isPlantedFailure(message) {
  return String(message ?? "").includes(PLANT_FAILURE_MARK);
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
