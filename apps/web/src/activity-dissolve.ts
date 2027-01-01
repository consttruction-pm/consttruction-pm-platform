/**
 * ENG-KEY-K023 — the client half of Help v26's Edit > Dissolve contract.
 *
 * Help defines Dissolve as an **activity** command: "Deletes the selected activity
 * and joins its predecessor and successor activities with a finish to start
 * relationship" (docs/reference/help/engineering-v26/pages.txt:2920-2926), reachable
 * through `Edit, Dissolve` with the chord `Alt-E, O` (pages.txt:2077, 4779-4783).
 * The rewriting rule and its worked example are pages.txt:11283-11306; the lag rule
 * is pages.txt:11328-11331 with the `Retain lag` preference at pages.txt:29500-29503.
 *
 * The atomic server half is on main: `src/construction_pm/activity_dissolve_api.py` rewires and
 * deletes inside one transaction, refuses an activity without both a predecessor and a successor
 * exactly as pages.txt:11287-11288 requires, drops the lag by default and sums the two halves
 * under Retain lag (pages.txt:11328-11331, proven by tests/test_activity_dissolve_api.py). The
 * HTTP family now answers the canonical path: `src/construction_pm/http/dissolve_routes.py` takes
 * its scope from the opened session rather than from the body, and
 * `src/construction_pm/http/production_composition.py` mounts it as an `extra_routes` family, so
 * the WSGI dispatcher hands it the full project-scoped path
 * (`src/construction_pm/http/wsgi.py:163-171`) and it answers - served end to end in
 * tests/test_dissolve_production_composition.py. The write is gated on the relationships box plus
 * the delete box (`tests/test_dissolve_routes.py`), which is why the shell asks for both roles.
 * This module carries the request and result shapes and Help's refusal and rejoin rules; the
 * command itself - confirm, send, read back, notify - is in `activity-dissolve-command.ts`.
 */
import type { WorkspaceRelationshipRow, WorkspaceRelationshipType } from "./workspace-model.js";

/** Body/version tag for the dissolve write, mirroring `p6-activity-operations.v1`. */
export const ACTIVITY_DISSOLVE_CONTRACT_VERSION = "p6-activity-dissolve.v1";

/** The canonical path the family answers, built with both ids escaped. */
export function activityDissolvePath(projectId: string, activityId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/p6/activities/${encodeURIComponent(activityId)}/dissolve`;
}

export type ActivityDissolveRequest = {
  contract_version: string;
  expected_revision: number;
  idempotency_key: string;
  /** Help pages.txt:11328-11331: off by default, so the rejoined links carry zero lag. */
  retain_lag: boolean;
};

export function activityDissolveRequest(input: {
  expectedRevision: number;
  idempotencyKey: string;
  retainLag?: boolean;
}): ActivityDissolveRequest {
  return {
    contract_version: ACTIVITY_DISSOLVE_CONTRACT_VERSION,
    expected_revision: input.expectedRevision,
    idempotency_key: input.idempotencyKey,
    retain_lag: input.retainLag === true,
  };
}

/** One rejoined link as the server wrote it, read back from the receipt. */
export type ActivityDissolveCreatedLink = {
  predecessor_id: string;
  successor_id: string;
  relationship_type: string;
  lag_value: string;
  lag_unit: string;
};

export type ActivityDissolveResult = {
  kind: "activity_dissolve";
  activity_id: string;
  created_relationships: string[];
  removed_relationships: string[];
  /** Help's acceptance is the joined links themselves, so the receipt carries them (p.16). */
  created_links: ActivityDissolveCreatedLink[];
  /** Echo of the request flag, so a replay states the rule it applied. */
  retain_lag: boolean;
  project_revision: number;
  contract_version: string;
};

/**
 * Every code the served family can answer with. The first group is the engine's own
 * refusal set, read straight out of `DISSOLVE_ERROR_STATUS`
 * (`src/construction_pm/activity_dissolve_api.py:409-426`); the second is what
 * `src/construction_pm/http/dissolve_routes.py` answers before and after the engine
 * runs. `tests/test_dissolve_routes.py` fails if the server map gains a code that is
 * absent here, so the two lists cannot drift apart quietly.
 */
export type ActivityDissolveErrorCode =
  | "P6_ACTIVITY_NOT_FOUND"
  | "P6_REVISION_CONFLICT"
  | "P6_IDEMPOTENCY_KEY_REQUIRED"
  | "P6_IDEMPOTENCY_KEY_IN_PROGRESS"
  | "P6_ACTIVITY_OPERATION_INVALID"
  | "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
  | "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH"
  | "P6_ACTIVITY_DISSOLVE_DUPLICATE_LINK"
  | "P6_ACTIVITY_DISSOLVE_CREATES_CYCLE"
  | "P6_ACTIVITY_DISSOLVE_SELF_LINK"
  | "P6_ACTIVITY_DISSOLVE_LINK_CONFLICT"
  | "P6_ACTIVITY_DISSOLVE_LINK_REFUSED"
  | "P6_ACTIVITY_DISSOLVE_BLOCKED_DEPENDENCIES"
  | "P6_ACTIVITY_DISSOLVE_CONFIRMATION_REQUIRED"
  | "P6_ACTIVITY_DISSOLVE_DELETE_REFUSED"
  | "P6_ACTIVITY_DISSOLVE_RETAIN_LAG_INVALID"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "MODULE_ACCESS_DENIED"
  | "PRIVILEGE_DENIED"
  | "DISSOLVE_NOT_AUTHORIZED"
  | "METHOD_NOT_ALLOWED"
  | "INTERNAL_ERROR";

/**
 * Whether the outcome of a send is still in doubt, so the Idempotency-Key must survive for a
 * replay. The rule is the server's and the transport's, not a guess at either: `dissolve_routes.py`
 * marks an error retryable exactly when its status is 500 or above, and `client.ts` marks its own
 * failures NETWORK_ERROR / NETWORK_TIMEOUT without reaching the route at all. Every other code is a
 * decision the data made, and replaying it under the same key would only replay the same refusal.
 */
export function isDissolveOutcomeUncertain(error: { code: string; retryable: boolean }): boolean {
  return (
    error.retryable === true
    || error.code === "NETWORK_ERROR"
    || error.code === "NETWORK_TIMEOUT"
  );
}

export type DissolveRefusal = "NO_ACTIVITY" | "NO_PREDECESSOR" | "NO_SUCCESSOR";

export type DissolveLink = {
  predecessorId: string;
  successorId: string;
  type: WorkspaceRelationshipType;
  /** Decimal text, never recomputed client-side; zero lag is Help's default (§11328). */
  lagValue: string;
  lagUnit: string;
};

export type DissolvePlan = {
  /** Every relationship the dissolved activity leaves behind, in Help's pairing order. */
  created: DissolveLink[];
  /** Ids of the relationships that pointed at the dissolved activity. */
  removed: string[];
  /** Predecessor and successor rows the plan was built from, for the confirmation text. */
  predecessorIds: string[];
  successorIds: string[];
  /**
   * The rule the plan was built under, carried out rather than left implicit. A confirmation that
   * inferred it from `created` could not tell a retained 0d (0d + 0d) from a dropped one, and so
   * could not say which box decided the rejoin - which is the sentence the operator needs.
   */
  retainLag: boolean;
};

/**
 * Help's refusal rule, stated the way the command's enablement is documented:
 * "You cannot dissolve an activity unless it has a predecessor and successor"
 * (pages.txt:11287-11288). A row that has only one side is not dissolvable, and the
 * shell says which half is missing instead of a blanket "unavailable".
 */
export function dissolveRefusal(
  activityId: string | null | undefined,
  relationships: readonly WorkspaceRelationshipRow[],
): DissolveRefusal | null {
  if (!activityId) return "NO_ACTIVITY";
  const hasPredecessor = relationships.some((row) => row.successorId === activityId);
  const hasSuccessor = relationships.some((row) => row.predecessorId === activityId);
  if (!hasPredecessor) return "NO_PREDECESSOR";
  if (!hasSuccessor) return "NO_SUCCESSOR";
  return null;
}

/** True when Help's enablement rule is satisfied for this row. */
export function canDissolveActivity(
  activityId: string | undefined,
  relationships: readonly WorkspaceRelationshipRow[],
): boolean {
  return dissolveRefusal(activityId, relationships) === null;
}

/**
 * "the first half of the relationship between the predecessor (of the dissolved
 * activity) and each successor ... the second half ... remains the same"
 * (pages.txt:11289-11303). Relationship codes are two letters, predecessor side first,
 * so the rejoined type is predType[0] + succType[1] - Help's own example on
 * pages.txt:11312-11321 (A-B SF, B-C FF, B-D FS, B-E SF, B-F SS gives A-C SF, A-D SS,
 * A-E SF, A-F SS) is the assertion in activity-dissolve.test.ts.
 */
export function dissolveRelationshipType(
  predecessorType: WorkspaceRelationshipType,
  successorType: WorkspaceRelationshipType,
): WorkspaceRelationshipType {
  const code = `${predecessorType[0]}${successorType[1]}`;
  if (code !== "FS" && code !== "SS" && code !== "FF" && code !== "SF") {
    throw new Error(`uncombinable relationship pair: ${predecessorType}/${successorType}`);
  }
  return code as WorkspaceRelationshipType;
}

/**
 * The full rejoin the server performs, computed here so the confirmation can state what the
 * command is about to do. Lag follows pages.txt:11328-11331: zero by default, and the sum of the
 * predecessor and successor lags when Retain lag is set. The engine applies the same two rules
 * (`src/construction_pm/activity_dissolve_api.py`, proven by tests/test_activity_dissolve_api.py
 * and by the served legs in tests/test_dissolve_production_composition.py), and it refuses a pair
 * whose two halves carry different lag units rather than silently picking one.
 */
export function dissolvePlan(
  activityId: string,
  relationships: readonly WorkspaceRelationshipRow[],
  options: { retainLag?: boolean } = {},
): DissolvePlan {
  const predecessors = relationships.filter((row) => row.successorId === activityId);
  const successors = relationships.filter((row) => row.predecessorId === activityId);
  const created: DissolveLink[] = [];
  for (const pred of predecessors) {
    for (const succ of successors) {
      created.push({
        predecessorId: pred.predecessorId,
        successorId: succ.successorId,
        type: dissolveRelationshipType(pred.type, succ.type),
        lagValue: options.retainLag === true
          ? sumLagText(pred.lagValue, succ.lagValue, pred.lagUnit)
          : "0",
        lagUnit: pred.lagUnit || succ.lagUnit,
      });
    }
  }
  return {
    created,
    removed: [...predecessors, ...successors].map((row) => row.id),
    predecessorIds: predecessors.map((row) => row.predecessorId),
    successorIds: successors.map((row) => row.successorId),
    retainLag: options.retainLag === true,
  };
}

/** "the lag from the predecessor relationship is added to the lag from the successor relationship". */
function sumLagText(left: string, right: string, unit: string): string {
  const a = Number.parseFloat(left);
  const b = Number.parseFloat(right);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return "0";
  const total = a + b;
  return Number.isInteger(total) ? String(total) : total.toFixed(unit === "d" ? 1 : 2).replace(/\.?0+$/, "");
}
