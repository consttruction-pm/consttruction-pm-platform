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
 * The atomic server half is already on main: `src/construction_pm/activity_dissolve_api.py`
 * rewires and deletes inside one transaction and refuses an activity without both a
 * predecessor and a successor, exactly as pages.txt:11287-11288 requires. What is not
 * reachable is its HTTP entry: `src/construction_pm/http/dissolve_routes.py:35-38` owns
 * only paths that start with `/p6/activities/`, while the WSGI dispatcher hands every
 * mounted family the full project-scoped path (`src/construction_pm/http/wsgi.py:163-171`),
 * so a served request never matches and the family's own parser then asks for three
 * path segments and answers 501. The command therefore stays disabled in the shell, and
 * this module carries the contract the shell will call once the route answers - the same
 * canonical shape the request document names in
 * docs/workspace/architecture/p6-activity-dissolve-and-fill-down-contract-request.md
 * and every sibling namespace uses (`/api/projects/<id>/p6/...`).
 */
import type { WorkspaceRelationshipRow, WorkspaceRelationshipType } from "./workspace-model.js";

/** Body/version tag for the dissolve write, mirroring `p6-activity-operations.v1`. */
export const ACTIVITY_DISSOLVE_CONTRACT_VERSION = "p6-activity-dissolve.v1";

/** The path line 3's contract request names; the client builds it, the server must answer it. */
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

export type ActivityDissolveResult = {
  kind: "activity_dissolve";
  activity_id: string;
  created_relationships: string[];
  removed_relationships: string[];
  project_revision: number;
};

/** Server codes the shell can name to the user; the contract request lists these five. */
export type ActivityDissolveErrorCode =
  | "P6_ACTIVITY_NOT_FOUND"
  | "P6_REVISION_CONFLICT"
  | "P6_WRITE_FORBIDDEN"
  | "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
  | "P6_ACTIVITY_HAS_CHILD_ACTIVITIES";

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
};

/**
 * Help's refusal rule, stated the way the command's enablement is documented:
 * "You cannot dissolve an activity unless it has a predecessor and successor"
 * (pages.txt:11287-11288). A row that has only one side is not dissolvable, and the
 * shell says which half is missing instead of a blanket "unavailable".
 */
export function dissolveRefusal(
  activityId: string | undefined,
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
 * The full rejoin the server performs, computed here so the shell can state what the
 * command will do before it is ever enabled. Lag follows pages.txt:11328-11331: zero by
 * default, and the sum of the predecessor and successor lags when Retain lag is set.
 * Note the shipped engine currently copies the successor's lag instead
 * (src/construction_pm/activity_dissolve_api.py:119-120), which this module does not
 * mirror; that difference is recorded as a defect against Help's sentence.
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
