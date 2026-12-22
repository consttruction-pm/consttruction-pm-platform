/**
 * RES-007 — the Resource Usage Spreadsheet's own copy of the future-bucket rules.
 *
 * The grid grays what ``bucketIsEditable`` answers false for and refuses what
 * ``bucketRefusal`` names, which is the client half of one sentence in G57535-02
 * (PDF p. 248: "When you display timescale intervals smaller than the interval specified
 * as your user preference, the buckets are not editable"). The server refuses the same
 * cell through :mod:`construction_pm.resources.future_periods`, so a browser cannot make
 * a bucket look editable and neither can a posted request make it look grayed.
 *
 * The arithmetic deliberately does *not* live here. What a typed "1d" becomes is the
 * server's answer, converted off the assignment's own Unit/Time and the Admin Preferences
 * tab (PDF p. 248); the grid displays the number that comes back. Restating the factors in
 * the client would put a second copy of a stored preference in front of the user.
 */

/** PDF p. 226 lists the buckets; "hour" joins the assignment rate vocabulary. */
export const FUTURE_BUCKET_TIMESCALES = [
  "hour",
  "day",
  "week",
  "month",
  "quarter",
  "financial_period",
  "year",
] as const;

export type FutureBucketTimescale = (typeof FUTURE_BUCKET_TIMESCALES)[number];

/** CUBI's unset state, the same default ``resources.future_periods`` documents (D4). */
export const DEFAULT_BUCKET_INTERVAL: FutureBucketTimescale = "hour";

/** PDF p. 245: the Curve value a hand-entered bucket puts on the assignment. */
export const MANUAL_CURVE = "Manual";

/** The two fields the 'Edit Future Periods' box names (PDF p. 492). */
export const FUTURE_BUCKET_FIELDS = ["planned", "remaining"] as const;

export type FutureBucketField = (typeof FUTURE_BUCKET_FIELDS)[number];

/**
 * Suffixes the Help itself spells (p. 161 writes "3d6h", p. 226 lists the increments).
 * Used only to say whether a cell is readable before it is posted: a bare "m" or "y"
 * names two increments, so it stays refused here exactly as the parser refuses it.
 */
export const BUCKET_SUFFIXES: Readonly<Record<string, FutureBucketTimescale>> = {
  h: "hour",
  d: "day",
  w: "week",
  wk: "week",
  mo: "month",
  q: "quarter",
  yr: "year",
};

const RANK: ReadonlyMap<string, number> = new Map(
  FUTURE_BUCKET_TIMESCALES.map((name, index) => [name, index]),
);

/** The position of a timescale word in the ordered list, or null for an unknown word. */
export function timescaleRank(value: string | null | undefined): number | null {
  if (typeof value !== "string") return null;
  const word = value.trim().toLowerCase().replace(/[-\s]/g, "_");
  const alias = word === "financial" || word === "fiscal_period" || word === "financial_periods"
    ? "financial_period"
    : word;
  return RANK.get(alias) ?? null;
}

/** PDF p. 248: a bucket finer than the interval preference is not editable. */
export function bucketIsEditable(input: { timescale: string; interval?: string }): boolean {
  const bucket = timescaleRank(input.timescale);
  const interval = timescaleRank(input.interval ?? DEFAULT_BUCKET_INTERVAL);
  if (bucket === null || interval === null) return false;
  return bucket >= interval;
}

/**
 * The refusal a gray cell stands for, as the code the route answers with for the same
 * state. Null means the write may be attempted.
 */
export function bucketRefusal(input: {
  timescale: string;
  interval?: string;
  editable?: Partial<Record<FutureBucketField, boolean>>;
}): string | null {
  if (timescaleRank(input.timescale) === null) return "UNSUPPORTED_BUCKET_TIMESCALE";
  if (!bucketIsEditable({ timescale: input.timescale, interval: input.interval })) {
    return "BUCKET_INTERVAL_NOT_EDITABLE";
  }
  for (const field of FUTURE_BUCKET_FIELDS) {
    if (input.editable && input.editable[field] === false) return "BUCKET_FIELD_NOT_EDITABLE";
  }
  return null;
}

/**
 * Whether the cell is in this vocabulary at all, so the form can say so while it is being
 * typed instead of after the request. Conversion is still the server's.
 */
export function bucketEntryIsReadable(raw: string): boolean {
  const match = /^\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$/.exec(raw);
  if (!match) return false;
  if (match[1].startsWith("-")) return false;
  const suffix = match[2].toLowerCase();
  return suffix === "" || BUCKET_SUFFIXES[suffix] !== undefined;
}

/**
 * PDF p. 245: an assignment whose buckets were typed by hand reports the Manual curve.
 * Derived from the stored origins, because that is the fact the write path keeps.
 */
export function assignmentCurve(origins: readonly (string | null | undefined)[]): string | null {
  return origins.some((origin) => String(origin ?? "").trim().toUpperCase() === "MANUAL")
    ? MANUAL_CURVE
    : null;
}

/**
 * PDF p. 247: with the Calculations-tab option marked, a value typed in one field
 * populates the other — for a not started activity, and in both directions. The grid uses
 * it to show the field the module would fill; the stored pair is the server's answer.
 */
export function linkedBucketPair(input: {
  linkPlannedAndAtCompletion: boolean;
  notStarted: boolean;
  planned: string | null;
  remaining: string | null;
}): { planned: string | null; remaining: string | null } {
  if (!input.linkPlannedAndAtCompletion || !input.notStarted) {
    return { planned: input.planned, remaining: input.remaining };
  }
  if (input.planned !== null && input.remaining === null) {
    return { planned: input.planned, remaining: input.planned };
  }
  if (input.remaining !== null && input.planned === null) {
    return { planned: input.remaining, remaining: input.remaining };
  }
  return { planned: input.planned, remaining: input.remaining };
}

export type FutureBucketDraft = {
  assignmentId: string;
  periodStart: string;
  plannedUnits: string;
  plannedCost?: string;
  remainingUnits?: string;
  remainingCost?: string;
  timescale?: string;
  interval?: string;
  /**
   * Preview-only. Help puts this option on Project Details > Calculations
   * (engineering-v26 pages.txt:39727-39736) and calls it "the project option" in the very
   * page that teaches future-period entry (pages.txt:13519-13528, printed p.52 of 68), so
   * the value comes from the stored settings and never travels on the bucket request.
   */
  linkPlannedAndAtCompletion?: boolean;
  notStarted?: boolean;
};

/**
 * The body the plan and edit routes read. The cell goes out as it was typed — "1d" stays
 * "1d" — because the conversion into the assignment's own Unit/Time belongs to the server;
 * sending a pre-converted number would let the browser's idea of an hours-per-day win.
 */
export function buildFutureBucketPayload(draft: FutureBucketDraft): Record<string, unknown> {
  if (!draft.assignmentId.trim()) throw new Error("FUTURE_BUCKET_ASSIGNMENT_REQUIRED");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.periodStart.trim())) {
    throw new Error("INVALID_ASSIGNMENT_PERIOD_START");
  }
  const payload: Record<string, unknown> = {
    assignment_id: draft.assignmentId.trim(),
    period_start: draft.periodStart.trim(),
    planned_units: draft.plannedUnits.trim(),
  };
  if (draft.plannedCost !== undefined && draft.plannedCost.trim()) {
    payload.planned_cost = draft.plannedCost.trim();
  }
  if (draft.remainingUnits !== undefined && draft.remainingUnits.trim()) {
    payload.remaining_units = draft.remainingUnits.trim();
  }
  if (draft.remainingCost !== undefined && draft.remainingCost.trim()) {
    payload.remaining_cost = draft.remainingCost.trim();
  }
  if (draft.timescale) payload.timescale = draft.timescale;
  if (draft.interval) payload.interval = draft.interval;
  // No link flag here on purpose: the route answers LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING
  // for that key, because the mirror is the project's own setting and a per-cell override would
  // let one typed bucket disagree with Project Details > Calculations.
  if (draft.notStarted) payload.not_started = true;
  return payload;
}
