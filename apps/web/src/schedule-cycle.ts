import type { ApiTransport, ProjectContext } from "./client.js";
import type { AuthoritativeScheduleFacts } from "./workspace-model.js";
import {
  formatJalaliDateInput,
  isValidCanonicalIsoDate,
  parseJalaliDateInput,
} from "./workspace-jalali-entry.js";
import {
  createCalendarHolidayEditor,
  type CalendarHolidayLabels,
} from "./calendar-holidays.js";

export type ScheduleReferenceStatus =
  | "mapped_unverified"
  | "known_gap"
  | "not_inventoried"
  | "unverified"
  | "edge_case_review_needed";

export type ScheduleRequirementReference = {
  id: string;
  area: string;
  feature: string;
  description: string;
  options: string[];
  status: ScheduleReferenceStatus;
  known_gap: string;
  acceptance_evidence: string[];
};

export type ScheduleFormulaReference = {
  id: string;
  feature: string;
  algorithm: string;
  inputs: string[];
  options: string[];
  calendar_rules: string;
  edge_cases: string[];
  status: ScheduleReferenceStatus;
  known_gap: string;
};

export type ScheduleMenuOptionReference = {
  id: string;
  requirement_id: string;
  area: string;
  menu_path: string;
  name: string;
  values: string[];
  behavior: string;
  inputs: string[];
  outputs: string[];
  status: ScheduleReferenceStatus;
  known_gap: string;
  implementation_mapping_count: number;
  regression_test_count: number;
};

export type ScheduleOptionSchema = {
  name: string;
  kind: "enum" | "date" | "boolean" | "number" | "json" | "text";
  default: unknown;
  choices: string[];
};

export type ScheduleCodeReferenceCatalog = {
  contract_version: "schedule-code-reference.v1";
  reference_version: string;
  as_of: string;
  summary: {
    requirement_count: number;
    formula_count: number;
    option_count: number;
    option_status: Record<string, number>;
    option_registry_valid: boolean;
    requirement_status: Record<string, number>;
    documentation_review: Record<string, number>;
    parity_claimed_complete: false;
  };
  requirements: ScheduleRequirementReference[];
  formulas: ScheduleFormulaReference[];
  options: ScheduleMenuOptionReference[];
  option_reference_version: string;
  option_reference_as_of: string;
  schedule_options_schema: ScheduleOptionSchema[];
};

export type ScheduleSettingsDTO = {
  contract_version: "p6-project-schedule-settings-api.v1";
  kind: "project_schedule_settings";
  scope: { tenant_id: string; project_id: string; project_revision: number };
  record_revision: number;
  mode: "DATE_BASED" | "TIME_AWARE";
  project_calendar: {
    calendar_id: string;
    calendar_version: string;
    kind: string;
    system: "gregorian" | "jalali";
  };
  project_start: string;
  project_finish: string | null;
  schedule_options: Record<string, unknown>;
  project_leveling_priority: number;
  /**
   * The Calculations-tab checkbox Help v26 Ch.16 describes (engineering-v26
   * pages.txt:39727-39736): "When this option is checked, Budgeted or Planned,
   * Remaining, and At Completion values are set to equal for not started
   * activities." It is a project fact, so the panel that owns Project Details
   * is the one that edits it.
   */
  link_planned_and_at_completion: boolean;
};

type SessionInfo = { session_id: string; user_id: string; tenant_id: string; roles: string[] };
type ProjectCalendarDTO = { calendar_id: string; calendar_version: string; kind: "working-day" | "working-time"; calendar_type: string; name: string; record_revision: number };
type CalendarCatalogDTO = { contract_version: string; kind: "calendar_catalog"; calendars: ProjectCalendarDTO[] };

type ScheduleSettingsDraft = Record<string, string | boolean>;
let scheduleReferenceCache: ScheduleCodeReferenceCatalog | null = null;
type ScheduleRunCacheRecord = { snapshot_id: string; snapshot_hash: string; data: Record<string, unknown> };
const scheduleRunResults = new Map<string, ScheduleRunCacheRecord>();

function scheduleRunCacheKey(context: ProjectContext, thresholds?: Record<string, number | string>): string {
  // Thresholds change no date and no float, so the calculation itself is identical; but the
  // schedule-check block inside the answer is not, and a cached answer counted against another
  // threshold must never be handed to a sheet that asks for a different one.
  const signature = thresholds
    ? Object.entries(thresholds)
        .filter(([, value]) => value !== undefined && value !== null && String(value) !== "")
        .map(([key, value]) => `${key}=${value}`)
        .sort()
        .join(",")
    : "";
  return `${context.tenant_id}:${context.project_id}:${context.revision}${signature ? `:th:${signature}` : ""}`;
}

/**
 * One authoritative schedule calculation, shared by the Schedule run panel and
 * by Tools > Check Schedule so a check never analyses a different snapshot than
 * the one the user scheduled. The path is the one the platform already owns:
 * session → published snapshot → `/api/v1/schedule/query`.
 */
export type AuthoritativeScheduleRun = {
  snapshotId: string;
  snapshotHash: string;
  data: Record<string, unknown>;
  /** Activities the calculation answered for; the population for a percentage. */
  activityCount: number;
};

export async function runAuthoritativeSchedule(
  transport: ApiTransport,
  context: ProjectContext,
  locale: string,
  /**
   * Check Schedule thresholds to send with the request (Help's "Check Schedule Thresholds" option).
   * They change no date and no float, so the calculation is the same one the Schedule panel runs;
   * they decide only which activities a threshold analysis counts, so the answer is cached under
   * the set it was produced with and never reused for a different one.
   */
  scheduleCheckThresholds?: Record<string, number>,
): Promise<AuthoritativeScheduleRun> {
  const sessionResult = await transport.get<SessionInfo>("/api/session", context);
  if (!sessionResult.ok || !sessionResult.data.user_id) {
    throw new Error(sessionResult.ok ? "SESSION_USER_REQUIRED" : sessionResult.error.code);
  }
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const snapshotResult = await transport.post<Record<string, string>, PublishedSnapshot>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/schedule/snapshots`,
    { contract_version: "p6-schedule-snapshot-api.v1", timezone },
    context,
    crypto.randomUUID(),
  );
  if (!snapshotResult.ok) throw new Error(snapshotResult.error.code);
  const thresholds = scheduleCheckThresholds && Object.keys(scheduleCheckThresholds).length > 0
    ? scheduleCheckThresholds
    : undefined;
  const queryPayload = {
    contract_version: "schedule-query.v1",
    query_id: crypto.randomUUID(),
    scope: { tenant_id: context.tenant_id, project_id: context.project_id, project_revision: context.revision },
    requested_by: sessionResult.data.user_id,
    query_text: "Show calculated schedule facts for this saved project snapshot.",
    kind: "fact",
    language: locale,
    constraints: {
      snapshot_id: snapshotResult.data.snapshot_id,
      ...(thresholds ? { schedule_check_thresholds: thresholds } : {}),
    },
  };
  const queryResult = await transport.post<typeof queryPayload, ScheduleQueryResult>(
    "/api/v1/schedule/query", queryPayload, context, crypto.randomUUID(),
  );
  if (!queryResult.ok) throw new Error(queryResult.error.code);
  const queryData = queryResult.data;
  if (queryData.error) throw new Error(queryData.error.code ?? queryData.error.message ?? "SCHEDULE_QUERY_FAILED");
  const data = queryData.answer?.data ?? queryData.data ?? queryData as unknown as Record<string, unknown>;
  const record: ScheduleRunCacheRecord = {
    snapshot_id: snapshotResult.data.snapshot_id,
    snapshot_hash: snapshotResult.data.snapshot_hash,
    data,
  };
  scheduleRunResults.set(scheduleRunCacheKey(context, thresholds), record);
  return {
    snapshotId: record.snapshot_id,
    snapshotHash: record.snapshot_hash,
    data,
    activityCount: Object.keys(extractAuthoritativeScheduleFacts(data)?.activities ?? {}).length,
  };
}

/** The last calculation this project answered with, if any. */
export function cachedAuthoritativeScheduleRun(context: ProjectContext): AuthoritativeScheduleRun | null {
  const cached = scheduleRunResults.get(scheduleRunCacheKey(context));
  if (!cached) return null;
  return {
    snapshotId: cached.snapshot_id,
    snapshotHash: cached.snapshot_hash,
    data: cached.data,
    activityCount: Object.keys(extractAuthoritativeScheduleFacts(cached.data)?.activities ?? {}).length,
  };
}

export function dropCachedScheduleRun(context: ProjectContext): void {
  scheduleRunResults.delete(scheduleRunCacheKey(context));
}

function extractAuthoritativeScheduleFacts(value: unknown): AuthoritativeScheduleFacts | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  const rawActivities = record.activities;
  if (!rawActivities || typeof rawActivities !== "object" || Array.isArray(rawActivities)) return null;
  const activities: Record<string, AuthoritativeScheduleFacts["activities"][string]> = {};
  for (const [id, raw] of Object.entries(rawActivities)) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    const activity = raw as Record<string, unknown>;
    if (typeof activity.start !== "string" || typeof activity.finish !== "string") return null;
    if (activity.duration !== undefined && (typeof activity.duration !== "number" || !Number.isFinite(activity.duration))) return null;
    if (activity.critical !== undefined && typeof activity.critical !== "boolean") return null;
    const optionalDates: Pick<AuthoritativeScheduleFacts["activities"][string], "early_start" | "early_finish" | "late_start" | "late_finish"> = {};
    for (const key of ["early_start", "early_finish", "late_start", "late_finish"] as const) {
      const value = activity[key];
      if (value === undefined) continue;
      if (typeof value !== "string" || !Number.isFinite(Date.parse(value))) return null;
      optionalDates[key] = value;
    }
    const optionalNumbers: Pick<AuthoritativeScheduleFacts["activities"][string], "total_float" | "free_float" | "float_path" | "float_path_order"> = {};
    for (const key of ["total_float", "free_float", "float_path", "float_path_order"] as const) {
      const value = activity[key];
      if (value === undefined || value === null) continue;
      if (typeof value !== "number" || !Number.isFinite(value)) return null;
      optionalNumbers[key] = value;
    }
    activities[id] = {
      start: activity.start,
      finish: activity.finish,
      ...(typeof activity.duration === "number" ? { duration: activity.duration } : {}),
      ...(typeof activity.critical === "boolean" ? { critical: activity.critical } : {}),
      ...optionalDates,
      ...optionalNumbers,
    };
  }
  return {
    ...(typeof record.calculation_run_identity === "string" ? { calculation_run_identity: record.calculation_run_identity } : {}),
    ...(typeof record.project_finish === "string" ? { project_finish: record.project_finish } : {}),
    ...(typeof record.activity_count === "number" ? { activity_count: record.activity_count } : {}),
    activities,
  };
}

/**
 * SCH-006 — the population every count in this panel was taken from.
 *
 * Help v26 names the population a report divided by and states what it left out
 * (Schedule Checks, printed page 52 of 187: "Milestones, WBS Summary activities, and
 * Level of Effort activities are not included in this analysis."), so a bare
 * "Activity count: 2100" is not the form this product's own reporting takes. The served
 * ``schedule_completeness`` block is the document the server enforced before it
 * projected an answer, and the numbers shown here are read out of that document rather
 * than recounted from the rows in the payload: a browser recounting a list it may have
 * received truncated is the failure this unit exists to make visible.
 */
export type ScheduleCompletenessFact = {
  contract: string;
  /** Persisted rows for this scope; null when nothing could measure them. */
  stored: number | null;
  snapshot: number;
  calculated: number;
  returned: number;
  cpmNetwork: number;
  cpmNetworkExcluded: number;
  storedCountSource: string;
  consistent: boolean;
  /** Rows a named rule took out of a population, each with the code that says why. */
  excluded: { activityId: string; stage: string; reasonCode: string }[];
  unexplained: string[];
  /** A stored side measured only by size, with the number of rows nothing names. */
  unnamedStoredShortfall: number;
  digest: string;
};

const COMPLETENESS_STAGES = new Set([
  "stored_to_snapshot",
  "snapshot_to_output",
  "output_to_facts",
  "output_to_requested",
  "outside_snapshot_input",
  "facts_outside_output",
]);

/**
 * How many ids of one reason the line lists. The count beside it is always the full
 * number, so a cap here shortens the sentence and never the population.
 */
const POPULATION_EXCLUDED_IDS_SHOWN = 12;

function nonNegativeInteger(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null;
}

/** ``null`` means "this answer carries no trustworthy population", never "zero". */
export function extractScheduleCompleteness(value: unknown): ScheduleCompletenessFact | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const record = (value as Record<string, unknown>).schedule_completeness;
  if (!record || typeof record !== "object" || Array.isArray(record)) return null;
  const block = record as Record<string, unknown>;
  if (typeof block.contract !== "string" || !block.contract.startsWith("cubi-schedule-completeness.v")) {
    return null;
  }
  const counts = block.counts;
  if (!counts || typeof counts !== "object" || Array.isArray(counts)) return null;
  const size = counts as Record<string, unknown>;
  const snapshot = nonNegativeInteger(size.snapshot);
  const output = nonNegativeInteger(size.output);
  const returned = nonNegativeInteger(size.returned_facts);
  const cpmNetwork = nonNegativeInteger(size.cpm_network);
  const cpmNetworkExcluded = nonNegativeInteger(size.cpm_network_excluded);
  if (
    snapshot === null || output === null || returned === null
    || cpmNetwork === null || cpmNetworkExcluded === null
  ) {
    return null;
  }
  const stored = size.stored === null ? null : nonNegativeInteger(size.stored);
  if (size.stored !== null && stored === null) return null;
  const excludedRaw = Array.isArray(block.excluded) ? block.excluded : null;
  if (!excludedRaw) return null;
  const excluded: ScheduleCompletenessFact["excluded"] = [];
  for (const entry of excludedRaw) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) return null;
    const item = entry as Record<string, unknown>;
    if (
      typeof item.activity_id !== "string" || typeof item.reason_code !== "string"
      || typeof item.stage !== "string" || !COMPLETENESS_STAGES.has(item.stage)
    ) {
      return null;
    }
    excluded.push({
      activityId: item.activity_id,
      stage: item.stage,
      reasonCode: item.reason_code,
    });
  }
  if (!Array.isArray(block.unexplained_activity_ids)) return null;
  const unexplained = block.unexplained_activity_ids.filter(
    (item): item is string => typeof item === "string",
  );
  if (unexplained.length !== block.unexplained_activity_ids.length) return null;
  const unnamedStoredShortfall = nonNegativeInteger(block.unnamed_stored_shortfall);
  if (
    unnamedStoredShortfall === null
    || typeof block.consistent !== "boolean"
    || typeof block.stored_count_source !== "string"
    || typeof block.digest !== "string"
  ) {
    return null;
  }
  return {
    contract: block.contract,
    stored,
    snapshot,
    calculated: output,
    returned,
    cpmNetwork,
    cpmNetworkExcluded,
    storedCountSource: block.stored_count_source,
    consistent: block.consistent,
    excluded,
    unexplained,
    unnamedStoredShortfall,
    digest: block.digest,
  };
}

/** Widened to `string` so one label set from either locale satisfies it. */
type PopulationLabelKey =
  | "populationTitle" | "populationStored" | "populationSnapshot" | "populationCalculated"
  | "populationReturned" | "populationNotMeasured" | "populationNetwork" | "populationGrowth"
  | "populationShortfall" | "populationConsistent" | "populationSource"
  | "populationExcluded" | "populationMore";

type PopulationLabels = { readonly [key in PopulationLabelKey]: string };

/**
 * The population line for one served calculation, in the locale the panel is using.
 *
 * Counts stay equal-width (`<bdi>`) so a Persian sentence reads correctly around a
 * grouped number, and the line never implies the rows the network leaves out are
 * missing from the answer: they are calculated and named, only not CPM-driven.
 */
export function renderSchedulePopulation(
  completeness: ScheduleCompletenessFact,
  labels: PopulationLabels,
  locale: string,
): string {
  const localeTag = locale === "fa" ? "fa-IR" : "en-US";
  const number = (value: number): string =>
    `<bdi dir="ltr">${value.toLocaleString(localeTag)}</bdi>`;
  const fill = (template: string, values: Record<string, string>): string =>
    template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
  const source = `<bdi dir="ltr">${safe(completeness.storedCountSource)}</bdi>`;
  const parts = [
    `${labels.populationStored}: ${completeness.stored === null ? safe(labels.populationNotMeasured) : number(completeness.stored)}`,
    `${labels.populationSnapshot}: ${number(completeness.snapshot)}`,
    `${labels.populationCalculated}: ${number(completeness.calculated)}`,
    `${labels.populationReturned}: ${number(completeness.returned)}`,
  ].join(" · ");
  const notes: string[] = [];
  if (completeness.cpmNetworkExcluded > 0) {
    notes.push(fill(labels.populationNetwork, { count: number(completeness.cpmNetworkExcluded) }));
  }
  if (completeness.stored !== null && completeness.stored !== completeness.snapshot) {
    notes.push(fill(labels.populationGrowth, {
      stored: number(completeness.stored),
      snapshot: number(completeness.snapshot),
      source,
    }));
  }
  // A row that left a population with a stated reason is listed, not folded into the
  // count above it: the reason code is the contract's own, and the ids are what an
  // auditor would otherwise have to request from the server.
  const byReason = new Map<string, string[]>();
  for (const entry of completeness.excluded) {
    const ids = byReason.get(entry.reasonCode) ?? [];
    ids.push(entry.activityId);
    byReason.set(entry.reasonCode, ids);
  }
  for (const reason of [...byReason.keys()].sort()) {
    const ids = [...(byReason.get(reason) ?? [])].sort();
    const shown = ids.slice(0, POPULATION_EXCLUDED_IDS_SHOWN)
      .map((id) => `<bdi dir="ltr">${safe(id)}</bdi>`).join(" · ");
    notes.push(
      `<span data-population-exclusion="${safe(reason)}">` +
      fill(labels.populationExcluded, {
        reason: `<bdi dir="ltr">${safe(reason)}</bdi>`,
        count: number(ids.length),
        ids: shown,
      }) +
      (ids.length > POPULATION_EXCLUDED_IDS_SHOWN
        ? " " + fill(labels.populationMore, { count: number(ids.length - POPULATION_EXCLUDED_IDS_SHOWN) })
        : "") +
      "</span>",
    );
  }
  if (completeness.unexplained.length || completeness.unnamedStoredShortfall) {
    notes.push(fill(labels.populationShortfall, {
      count: number(completeness.unexplained.length + completeness.unnamedStoredShortfall),
    }));
  }
  if (!notes.length && completeness.consistent) {
    notes.push(labels.populationConsistent);
  }
  const state = completeness.unexplained.length || completeness.unnamedStoredShortfall
    ? "shortfall"
    : completeness.consistent ? "consistent" : "difference";
  return (
    `<p class="cp-schedule-population" data-schedule-population="${state}" ` +
    `data-population-digest="${safe(completeness.digest)}">` +
    `<b>${safe(labels.populationTitle)}:</b> ${parts}` +
    (notes.length ? ` <span class="cp-muted">${notes.join(" ")}</span>` : "") +
    ` <span class="cp-muted">${fill(labels.populationSource, { source })}</span>` +
    `</p>`
  );
}

export function schedulePopulationLabels(locale: string): PopulationLabels {
  return LABELS[language(locale)];
}

export type ScheduleCheckSeverityValue = "ERROR" | "WARNING" | "INFO";

export type ScheduleCheckRule = {
  ruleId: string;
  severity: ScheduleCheckSeverityValue;
  count: number;
  /**
   * The population this rule's own analysis read, or null when the rule read the block's
   * whole ``population``. Help prints an exclusion clause on several analyses - completed,
   * WBS Summary and Level of Effort activities leave the float and constraint percentages,
   * and a relationship between two finished activities leaves the lag ones - so the server
   * shrinks that rule's base instead of dividing a shrunken count by the whole project.
   */
  analysed: number | null;
  /**
   * The two counts of an index-style row, or null when the row is a plain finding count. Help states
   * one such row: BEI is "the number of completed activities in the project against the number of
   * baseline activities calculated to finish before the open project's data date" (engineering-v26
   * pages.txt:30750-30764, printed p. 52 of 187), and the two counts are independent of the findings
   * list - completed work the baseline never covered raises the numerator without touching the
   * denominator. A reader that divided ``count`` by ``analysed`` would print the complement of the
   * index and label it BEI, so the server prints the pair and this parser keeps it intact.
   */
  numerator: number | null;
  denominator: number | null;
};

export type ScheduleCheckFinding = {
  ruleId: string;
  severity: ScheduleCheckSeverityValue;
  message: string;
  activityId: string | null;
  relationshipId: string | null;
  constraintId: string | null;
  details: Record<string, string>;
};

export type ScheduleCheck = {
  contractVersion: "p6-schedule-check.v1";
  snapshotId: string;
  snapshotHash: string;
  calculationRunIdentity: string;
  scope: { projectId: string; projectRevision: number };
  /**
   * Denominators the Check Schedule report divides by (Help p.34: targets are
   * percentages of activities or relationships). Zero when the server that
   * answered is older than the population field.
   */
  population: { activities: number; relationships: number };
  /** False when the answering server predates the population field. */
  populationExposed: boolean;
  total: number;
  counts: { error: number; warning: number; info: number };
  rules: ScheduleCheckRule[];
  findings: ScheduleCheckFinding[];
  /**
   * Analyses the engine declares but could not run on this schedule, each with the
   * server's own reason. A rule listed here is absent from `rules`, so the report can
   * say "not analysed" instead of showing the zero an unrun check would otherwise
   * look like. Empty when the answering server predates the census.
   */
  notRun: { ruleId: string; reason: string }[];
  /**
   * The operator thresholds the engine says it applied, in working days and keyed as the request
   * sent them (Help's "Check Schedule Thresholds" option, engineering-v26 pages.txt:16284-16286,
   * printed p. 36 of 61). A count over "float greater than x" is only readable with x, so the
   * report compares the sheet's number against this echo instead of assuming them equal.
   */
  thresholds: Record<string, string>;
  /** False when the answering server predates the echo; then no threshold count can be confirmed. */
  thresholdsExposed: boolean;
};

const CHECK_SEVERITIES: readonly ScheduleCheckSeverityValue[] = ["ERROR", "WARNING", "INFO"];

function readCheckSeverity(value: unknown): ScheduleCheckSeverityValue {
  if (typeof value !== "string" || !(CHECK_SEVERITIES as readonly string[]).includes(value)) {
    throw new Error("INVALID_SCHEDULE_CHECK_SEVERITY");
  }
  return value as ScheduleCheckSeverityValue;
}

function readNonNegativeInteger(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) throw new Error(code);
  return value;
}

function readOptionalText(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error(code);
  return value;
}

/**
 * Parse the server-side schedule check block. The document is authoritative:
 * rules, severities, counts and findings are rendered as returned. The browser
 * never infers a rule or recomputes a count.
 */
export function extractScheduleCheck(value: unknown): ScheduleCheck | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const raw = (value as Record<string, unknown>).schedule_check;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const block = raw as Record<string, unknown>;
  if (block.contract_version !== "p6-schedule-check.v1" || block.kind !== "schedule_check") return null;
  if (!Array.isArray(block.rules) || !Array.isArray(block.findings)) return null;
  if (!block.counts || typeof block.counts !== "object" || Array.isArray(block.counts)) return null;
  const counts = block.counts as Record<string, unknown>;
  if (!block.scope || typeof block.scope !== "object" || Array.isArray(block.scope)) {
    throw new Error("INVALID_SCHEDULE_CHECK_SCOPE");
  }
  const scope = block.scope as Record<string, unknown>;
  if (typeof scope.project_id !== "string" || !scope.project_id) {
    throw new Error("INVALID_SCHEDULE_CHECK_SCOPE");
  }
  const projectRevision = readNonNegativeInteger(scope.project_revision, "INVALID_SCHEDULE_CHECK_SCOPE");
  const rules = block.rules.map((item) => {
    if (!item || typeof item !== "object" || Array.isArray(item)) throw new Error("INVALID_SCHEDULE_CHECK_RULE");
    const rule = item as Record<string, unknown>;
    if (typeof rule.rule_id !== "string" || !rule.rule_id) throw new Error("INVALID_SCHEDULE_CHECK_RULE");
    // An analysed base is only trustworthy if it can hold the count printed beside it. A
    // server that ships 6 findings over a base of 4 has drifted, and dividing by either
    // number would print a percentage the report cannot defend.
    const analysed =
      rule.analysed === undefined || rule.analysed === null
        ? null
        : readNonNegativeInteger(rule.analysed, "INVALID_SCHEDULE_CHECK_RULE");
    const count = readNonNegativeInteger(rule.count, "INVALID_SCHEDULE_CHECK_RULE");
    if (analysed !== null && analysed < count) throw new Error("INVALID_SCHEDULE_CHECK_RULE");
    // An index states both of its counts or neither. A row with a numerator and no denominator would
    // be rendered as a percentage of nothing, and one over a zero denominator is not an index at all,
    // so a half-stated pair is refused the same way a base that cannot hold its own count is.
    const statesNumerator = rule.numerator !== undefined && rule.numerator !== null;
    const statesDenominator = rule.denominator !== undefined && rule.denominator !== null;
    if (statesNumerator !== statesDenominator) throw new Error("INVALID_SCHEDULE_CHECK_RULE");
    const numerator = statesNumerator
      ? readNonNegativeInteger(rule.numerator, "INVALID_SCHEDULE_CHECK_RULE")
      : null;
    const denominator = statesDenominator
      ? readNonNegativeInteger(rule.denominator, "INVALID_SCHEDULE_CHECK_RULE")
      : null;
    if (denominator !== null && denominator < 1) throw new Error("INVALID_SCHEDULE_CHECK_RULE");
    return {
      ruleId: rule.rule_id,
      severity: readCheckSeverity(rule.severity),
      count,
      analysed,
      numerator,
      denominator,
    };
  });
  const findings = block.findings.map((item) => {
    if (!item || typeof item !== "object" || Array.isArray(item)) throw new Error("INVALID_SCHEDULE_CHECK_FINDING");
    const finding = item as Record<string, unknown>;
    if (typeof finding.rule_id !== "string" || !finding.rule_id) throw new Error("INVALID_SCHEDULE_CHECK_FINDING");
    if (typeof finding.message !== "string") throw new Error("INVALID_SCHEDULE_CHECK_FINDING");
    const details: Record<string, string> = {};
    if (finding.details !== undefined && finding.details !== null) {
      if (typeof finding.details !== "object" || Array.isArray(finding.details)) {
        throw new Error("INVALID_SCHEDULE_CHECK_FINDING");
      }
      for (const [key, detail] of Object.entries(finding.details as Record<string, unknown>)) {
        if (detail !== null && detail !== undefined) details[key] = String(detail);
      }
    }
    return {
      ruleId: finding.rule_id,
      severity: readCheckSeverity(finding.severity),
      message: finding.message,
      activityId: readOptionalText(finding.activity_id, "INVALID_SCHEDULE_CHECK_FINDING"),
      relationshipId: readOptionalText(finding.relationship_id, "INVALID_SCHEDULE_CHECK_FINDING"),
      constraintId: readOptionalText(finding.constraint_id, "INVALID_SCHEDULE_CHECK_FINDING"),
      details,
    };
  });
  // The census is additive: a server that predates it answers without the key, and an
  // empty list then means "every declared rule ran", exactly as before this field.
  let notRun: { ruleId: string; reason: string }[] = [];
  if (block.not_run !== undefined && block.not_run !== null) {
    if (!Array.isArray(block.not_run)) throw new Error("INVALID_SCHEDULE_CHECK_NOT_RUN");
    notRun = block.not_run.map((item) => {
      if (!item || typeof item !== "object" || Array.isArray(item)) throw new Error("INVALID_SCHEDULE_CHECK_NOT_RUN");
      const entry = item as Record<string, unknown>;
      if (typeof entry.rule_id !== "string" || !entry.rule_id) throw new Error("INVALID_SCHEDULE_CHECK_NOT_RUN");
      if (typeof entry.reason !== "string" || !entry.reason) throw new Error("INVALID_SCHEDULE_CHECK_NOT_RUN");
      return { ruleId: entry.rule_id, reason: entry.reason };
    });
  }
  // Additive like the census: a server older than the thresholds echo answers without the key, and
  // the Check Schedule sheet then refuses to judge a threshold row instead of assuming its own
  // field is what ran. Values are strings because the engine prints Decimals.
  const thresholds: Record<string, string> = {};
  const rawThresholds = block.thresholds;
  const thresholdsExposed = rawThresholds !== undefined && rawThresholds !== null;
  if (thresholdsExposed) {
    if (typeof rawThresholds !== "object" || Array.isArray(rawThresholds)) {
      throw new Error("INVALID_SCHEDULE_CHECK_THRESHOLDS");
    }
    for (const [key, value] of Object.entries(rawThresholds as Record<string, unknown>)) {
      const days = typeof value === "number" || typeof value === "string" ? String(value) : "";
      if (!/^\d+(\.\d+)?$/.test(days)) throw new Error("INVALID_SCHEDULE_CHECK_THRESHOLDS");
      thresholds[key] = days;
    }
  }
  return {
    contractVersion: "p6-schedule-check.v1",
    snapshotId: typeof block.snapshot_id === "string" ? block.snapshot_id : "",
    snapshotHash: typeof block.snapshot_hash === "string" ? block.snapshot_hash : "",
    calculationRunIdentity:
      typeof block.calculation_run_identity === "string" ? block.calculation_run_identity : "",
    scope: { projectId: scope.project_id, projectRevision },
    // A server older than the population field answers without one; zero means
    // "not exposed" rather than "empty project", and the report says so.
    population: (() => {
      const raw = block.population;
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) return { activities: 0, relationships: 0 };
      const entry = raw as Record<string, unknown>;
      const count = (value: unknown): number =>
        typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : 0;
      return { activities: count(entry.activities), relationships: count(entry.relationships) };
    })(),
    populationExposed: Boolean(block.population && typeof block.population === "object" && !Array.isArray(block.population)),
    total: readNonNegativeInteger(counts.total, "INVALID_SCHEDULE_CHECK_COUNTS"),
    counts: {
      error: readNonNegativeInteger(counts.ERROR, "INVALID_SCHEDULE_CHECK_COUNTS"),
      warning: readNonNegativeInteger(counts.WARNING, "INVALID_SCHEDULE_CHECK_COUNTS"),
      info: readNonNegativeInteger(counts.INFO, "INVALID_SCHEDULE_CHECK_COUNTS"),
    },
    rules,
    findings,
    notRun,
    thresholds,
    thresholdsExposed,
  };
}

type ScheduleCheckLabels = {
  checkTitle: string;
  checkIntro: string;
  checkRerunHint: string;
  checkScope: string;
  checkTotal: string;
  checkErrors: string;
  checkWarnings: string;
  checkInfo: string;
  checkRule: string;
  checkSeverity: string;
  checkCount: string;
  checkFindings: string;
  checkNoFindings: string;
  checkOpenActivity: string;
  checkNotAnalysed: string;
  severityError: string;
  severityWarning: string;
  severityInfo: string;
  ruleNegativeFloat: string;
  ruleOpenStart: string;
  ruleOpenFinish: string;
  ruleActivityConstraint: string;
  ruleMandatoryConstraint: string;
  ruleNegativeLag: string;
  rulePositiveLag: string;
  ruleLongLag: string;
  ruleNonFinishToStart: string;
  ruleOutOfSequence: string;
  ruleDanglingStart: string;
  ruleDanglingFinish: string;
  ruleInvalidProgressDate: string;
  ruleLargeFloat: string;
  ruleLargeDuration: string;
  ruleResourceCost: string;
  ruleLateActivities: string;
  ruleMissingBaseline: string;
  ruleBaselineExecutionIndex: string;
};

function checkRuleLabel(ruleId: string, labels: ScheduleCheckLabels): string {
  switch (ruleId) {
    case "NEGATIVE_FLOAT": return labels.ruleNegativeFloat;
    case "OPEN_START": return labels.ruleOpenStart;
    case "OPEN_FINISH": return labels.ruleOpenFinish;
    case "ACTIVITY_CONSTRAINT": return labels.ruleActivityConstraint;
    case "MANDATORY_CONSTRAINT": return labels.ruleMandatoryConstraint;
    case "NEGATIVE_LAG": return labels.ruleNegativeLag;
    case "POSITIVE_LAG": return labels.rulePositiveLag;
    case "LONG_LAG": return labels.ruleLongLag;
    case "NON_FINISH_TO_START": return labels.ruleNonFinishToStart;
    case "OUT_OF_SEQUENCE": return labels.ruleOutOfSequence;
    case "DANGLING_START": return labels.ruleDanglingStart;
    case "DANGLING_FINISH": return labels.ruleDanglingFinish;
    case "INVALID_PROGRESS_DATE": return labels.ruleInvalidProgressDate;
    case "LARGE_FLOAT": return labels.ruleLargeFloat;
    case "LARGE_DURATION": return labels.ruleLargeDuration;
    case "RESOURCE_COST": return labels.ruleResourceCost;
    case "LATE_ACTIVITIES": return labels.ruleLateActivities;
    case "MISSING_BASELINE": return labels.ruleMissingBaseline;
    case "BASELINE_EXECUTION_INDEX": return labels.ruleBaselineExecutionIndex;
    default: return ruleId;
  }
}

/**
 * Which operator-set number a threshold analysis was counted against, from the answer's own echo.
 * A row that says "Large total float" without it leaves the reader to guess whether the project
 * was checked over 10 working days or 100.
 */
const THRESHOLD_KEY_BY_RULE: Readonly<Record<string, string>> = {
  LONG_LAG: "LONG_LAG_WORKING_DAYS",
  LARGE_FLOAT: "LARGE_FLOAT_WORKING_DAYS",
  LARGE_DURATION: "LARGE_DURATION_WORKING_DAYS",
};

function checkThresholdSuffix(ruleId: string, thresholds: Record<string, string>): string {
  const key = THRESHOLD_KEY_BY_RULE[ruleId];
  const days = key ? thresholds[key] : undefined;
  return days === undefined ? "" : ` (over ${days} wd)`;
}

function checkSeverityLabel(severity: ScheduleCheckSeverityValue, labels: ScheduleCheckLabels): string {
  if (severity === "ERROR") return labels.severityError;
  if (severity === "WARNING") return labels.severityWarning;
  return labels.severityInfo;
}

function checkFindingEvidence(finding: ScheduleCheckFinding): string {
  const details = finding.details;
  if (finding.relationshipId) {
    const path = `${details.predecessor_id ?? ""} → ${details.successor_id ?? ""}`;
    const suffix = [details.relationship_type, details.lag].filter(Boolean).join(", ");
    return suffix ? `${path} (${suffix})` : path;
  }
  if (details.constraint_types) {
    // One finding is one activity per constraint class, so the lists can carry several types and
    // several dates. The count says how many rather than leaving a comma-run to be read as noise.
    const count = Number(details.constraint_count);
    const again = Number.isInteger(count) && count > 1 ? ` ×${count}` : "";
    return [details.constraint_types, details.constraint_dates].filter(Boolean).join(" · ") + again;
  }
  if (details.scheduled_finish && details.reference_finish) {
    // Late Activities flags a comparison rather than a date, so the row prints both sides and names
    // which reference the server used: the baseline finish where the activity has a baseline
    // counterpart, the planned finish where Help says the missing counterpart itself is the failure
    // (engineering-v26 pages.txt:30742-30749). The engine's own `case` key decides the word, so the
    // report cannot claim a baseline that the finding was not measured against.
    const against = details.case === "NO_BASELINE_COUNTERPART_LATER_THAN_PLAN" ? "plan" : details.baseline_id || "baseline";
    return `${details.scheduled_finish} > ${details.reference_finish} · ${against}`;
  }
  if (details.case === "BASELINE_ACTIVITY_NOT_COMPLETED") {
    // BEI's row is a date comparison, and the index it belongs to is printed beside it so a reader can
    // see which ratio one outstanding activity came out of (engineering-v26 pages.txt:30750-30764).
    const index =
      details.bei_numerator !== undefined && details.bei_denominator !== undefined
        ? ` · ${details.bei_numerator}/${details.bei_denominator}`
        : "";
    return `${details.baseline_finish} ≤ ${details.data_date}${index}`;
  }
  if (details.baseline_id !== undefined && details.activity_type !== undefined) {
    // Help's report for a missing baseline row prints the activity's name with its id
    // (pages.txt:16293-16294), so the name the engine read is shown rather than only the id.
    return [details.activity_name, details.status, details.baseline_id].filter(Boolean).join(" · ");
  }
  if (details.total_float !== undefined) return details.total_float;
  return finding.activityId ?? "";
}

export function renderScheduleCheck(check: ScheduleCheck, labels: ScheduleCheckLabels): string {
  const ruleRows = check.rules.map((rule) => {
    // An index row is not a share of its findings, so the two counts it is a ratio of are printed next
    // to the count and carried as attributes the report can read back (Help p. 52's BEI sentence).
    const index =
      rule.numerator !== null && rule.denominator !== null
        ? ` data-check-numerator="${rule.numerator}" data-check-denominator="${rule.denominator}"`
        : "";
    const countCell =
      rule.numerator !== null && rule.denominator !== null
        ? `${rule.count}<span class="cp-muted"> · ${rule.numerator}/${rule.denominator}</span>`
        : `${rule.count}`;
    return `<tr data-check-rule="${safe(rule.ruleId)}" data-check-severity="${safe(rule.severity)}" data-check-count="${rule.count}"${index}>` +
      `<td>${safe(checkRuleLabel(rule.ruleId, labels) + checkThresholdSuffix(rule.ruleId, check.thresholds))}</td>` +
      `<td>${safe(checkSeverityLabel(rule.severity, labels))}</td>` +
      `<td>${countCell}</td></tr>`;
  }).join("");
  const findings = check.findings.map((finding) => {
    const focus = finding.activityId;
    const action = focus
      ? `<button type="button" class="cp-detail-action" data-check-focus="${safe(focus)}" data-check-rule="${safe(finding.ruleId)}">${safe(labels.checkOpenActivity)} ${safe(focus)}</button>`
      : "";
    return `<li data-check-finding data-check-rule="${safe(finding.ruleId)}" data-check-severity="${safe(finding.severity)}" title="${safe(finding.message)}">` +
      `<span>${safe(checkRuleLabel(finding.ruleId, labels))}</span>` +
      `<span class="cp-muted">${safe(checkFindingEvidence(finding))}</span>` +
      `${action}</li>`;
  }).join("");
  const notRun = check.notRun.map((entry) =>
    `<li data-check-not-run="${safe(entry.ruleId)}">` +
    `<span>${safe(checkRuleLabel(entry.ruleId, labels))}</span>` +
    `<span class="cp-muted">${safe(entry.reason)}</span></li>`,
  ).join("");
  return `<section class="cp-schedule-check" data-schedule-check data-check-snapshot="${safe(check.snapshotId)}">` +
    `<h3>${safe(labels.checkTitle)}</h3>` +
    `<p class="cp-muted">${safe(labels.checkIntro)} ${safe(labels.checkRerunHint)}</p>` +
    `<p data-check-scope="${safe(check.scope.projectId)}@${check.scope.projectRevision}"><b>${safe(labels.checkScope)}:</b> ${safe(check.scope.projectId)} · r${check.scope.projectRevision}</p>` +
    `<p data-check-total="${check.total}"><b>${safe(labels.checkTotal)}:</b> ${check.total} · ` +
    `${safe(labels.checkErrors)}: ${check.counts.error} · ${safe(labels.checkWarnings)}: ${check.counts.warning} · ` +
    `${safe(labels.checkInfo)}: ${check.counts.info}</p>` +
    `<table class="cp-schedule-check-rules"><thead><tr>` +
    `<th scope="col">${safe(labels.checkRule)}</th><th scope="col">${safe(labels.checkSeverity)}</th><th scope="col">${safe(labels.checkCount)}</th>` +
    `</tr></thead><tbody>${ruleRows}</tbody></table>` +
    (notRun
      ? `<h4>${safe(labels.checkNotAnalysed)}</h4><ul class="cp-schedule-check-not-run" data-check-not-runs>${notRun}</ul>`
      : "") +
    `<h4>${safe(labels.checkFindings)}</h4>` +
    (findings ? `<ul class="cp-schedule-check-findings" data-check-findings>${findings}</ul>` : `<p data-check-empty>${safe(labels.checkNoFindings)}</p>`) +
    `</section>`;
}

function renderScheduleRunResult(
  panel: HTMLElement,
  cached: ScheduleRunCacheRecord,
  labels: (typeof LABELS)["en"] | (typeof LABELS)["fa"],
  locale: "en" | "fa",
): void {
  const facts = extractAuthoritativeScheduleFacts(cached.data);
  if (!facts) {
    panel.innerHTML = '<p role="alert">' + safe(labels.runFailed) + '</p>';
    return;
  }
  const entries = Object.entries(facts.activities).sort(([left], [right]) => left.localeCompare(right));
  let check: ScheduleCheck | null = null;
  try {
    check = extractScheduleCheck(cached.data);
  } catch {
    // A malformed check block must not hide the authoritative schedule table.
    check = null;
  }
  const showsFloat = entries.some(([, fact]) => fact.total_float !== undefined && fact.total_float !== null);
  const showsFloatPaths = entries.some(([, fact]) => fact.float_path !== undefined && fact.float_path !== null);
  const rows = entries.map(([id, fact]) => {
    const critical = fact.critical ? labels.yes : labels.no;
    const number = (value: number | null | undefined): string =>
      value === undefined || value === null ? safe(labels.empty) : safe(value);
    const cells = [
      `<td>${safe(id)}</td>`,
      `<td>${safe(fact.start)}</td>`,
      `<td>${safe(fact.finish)}</td>`,
      `<td>${fact.duration === undefined ? safe(labels.empty) : safe(fact.duration)}</td>`,
      ...(showsFloat ? [`<td>${number(fact.total_float)}</td>`] : []),
      ...(showsFloatPaths
        ? [`<td data-float-path>${number(fact.float_path)}</td>`, `<td data-float-path-order>${number(fact.float_path_order)}</td>`]
        : []),
      `<td>${safe(critical)}</td>`,
    ];
    return `<tr>${cells.join("")}</tr>`;
  }).join("");
  panel.innerHTML =
    '<p class="cp-muted">' + safe(labels.outputBinding) + '</p>' +
    '<div class="cp-schedule-result-meta"><span><b>' + safe(labels.snapshot) + ':</b> ' + safe(cached.snapshot_id) +
    '</span><span><b>' + safe(labels.hash) + ':</b> <code>' + safe(cached.snapshot_hash) + '</code></span>' +
    (facts.project_finish ? '<span><b>' + safe(labels.projectFinish) + ':</b> ' + safe(facts.project_finish) + '</span>' : '') +
    (facts.activity_count !== undefined ? '<span><b>' + safe(labels.activityCount) + ':</b> ' + safe(facts.activity_count) + '</span>' : '') +
    '</div>' +
    (() => {
      // SCH-006: the count above is only meaningful with the population it was taken
      // from. A served answer that carries no trustworthy block shows the count alone
      // rather than a line of numbers this browser invented.
      const completeness = extractScheduleCompleteness(cached.data);
      return completeness ? renderSchedulePopulation(completeness, labels, locale) : '';
    })() +
    '<h3>' + safe(labels.results) + '</h3>' +
    '<table class="cp-schedule-result-table"><thead><tr>' +
    '<th scope="col">' + safe(labels.columnActivity) + '</th>' +
    '<th scope="col">' + safe(labels.columnStart) + '</th>' +
    '<th scope="col">' + safe(labels.columnFinish) + '</th>' +
    '<th scope="col">' + safe(labels.columnDuration) + '</th>' +
    (showsFloat ? '<th scope="col">' + safe(labels.columnTotalFloat) + '</th>' : '') +
    (showsFloatPaths ? '<th scope="col">' + safe(labels.columnFloatPath) + '</th><th scope="col">' + safe(labels.columnFloatPathOrder) + '</th>' : '') +
    '<th scope="col">' + safe(labels.columnCritical) + '</th>' +
    '</tr></thead><tbody>' +
    (rows || `<tr><td colspan="${(showsFloat ? 6 : 5) + (showsFloatPaths ? 2 : 0)}">${safe(labels.empty)}</td></tr>`) +
    '</tbody></table>' +
    (check ? renderScheduleCheck(check, labels) : '');
}
const scheduleSettingsDrafts = new Map<string, ScheduleSettingsDraft>();
type PublishedSnapshot = {
  contract_version: string;
  kind: string;
  snapshot_id: string;
  snapshot_hash: string;
  calculation_identity: string;
};
type ScheduleQueryResult = {
  contract_version: string;
  query_id?: string;
  answer?: { answer_key?: string; data?: Record<string, unknown>; source_refs?: unknown[] };
  data?: Record<string, unknown>;
  error?: { category?: string; code?: string; message?: string };
};

const STATUS_LABELS: Record<ScheduleReferenceStatus, { en: string; fa: string }> = {
  mapped_unverified: { en: "Mapped — not verified", fa: "کد‌یابی‌شده؛ تأییدنشده" },
  known_gap: { en: "Known gap", fa: "کمبود شناخته‌شده" },
  not_inventoried: { en: "Inventory required", fa: "نیازمند فهرست‌برداری" },
  unverified: { en: "Formula not verified", fa: "فرمول تأییدنشده" },
  edge_case_review_needed: { en: "Edge-case review needed", fa: "نیازمند بررسی حالت‌های مرزی" },
};

const LABELS = {
  en: {
    options: "Calculation settings", run: "Run schedule", reference: "Scheduling code reference",
    intro: "Settings are saved to the project and consumed by the shared scheduling engine. The browser does not calculate dates.",
    runIntro: "Publish an immutable snapshot from saved project data, then request results from the authoritative schedule service.",
    calendarId: "Project calendar ID", calendarVersion: "Calendar version", chooseCalendar: "Choose an existing project calendar", calendarLoadError: "Could not load project calendars; enter an existing calendar ID and version.", calendarSystem: "Calendar date system",
    start: "Project start", finish: "Project finish (optional)", mode: "Calculation mode", priority: "Project leveling priority",
    calculations: "Calculations",
    linkPlanned: "Link Planned or Budget and At Completion for not started activities",
    linkPlannedHint: "While marked, the Resource Analysis future periods keep Planned and Remaining equal for a not started activity; unmark it to plan the two series independently.",
    jalaliDateHint: "Type a Jalali date, for example ۱۴۰۵/۰۷/۱۵. It is stored as the canonical Gregorian date.",
    save: "Save settings", calculate: "Calculate and show results", saved: "Settings saved.", saving: "Saving…",
    running: "Publishing snapshot and retrieving results…", needSession: "An active sign-in is required.",
    settingsError: "Could not load saved settings.", saveFailed: "Settings were not saved.", runFailed: "Schedule calculation did not complete.",
    mustSave: "Save project settings first. Use an existing calendar ID and version from this project.",
    refIntro: "Search the available requirement and formula catalogue. The status labels distinguish a code mapping from verified behavior; this catalogue does not certify complete parity.",
    search: "Search IDs, features, options, formulas and gaps", allStatuses: "All status values", allAreas: "All areas", allKinds: "All reference entries", optionValidationWarning: "The menu-option reference registry has validation errors; affected items must not be treated as verified.",
    requirements: "Requirements", formulas: "Formula / algorithm references", menuOptions: "Menu options", noMatches: "No matching entries.", noGap: "No known gap is recorded for this entry.", menuPath: "Menu path", behavior: "Required behavior", outputs: "Outputs / effects", mappingEvidence: "Code mappings", testEvidence: "Regression tests", linkedRequirement: "Linked requirement",
    choices: "Options", inputs: "Inputs", calendarRules: "Units and calendar rules", edgeCases: "Edge cases", acceptance: "Acceptance evidence",
    referenceVersion: "Reference version", sourceDate: "Catalogue date", noSettingsApi: "The settings service is not available in this running environment.",
    noReferenceApi: "The reference catalogue is not available in this running environment.", noRunApi: "The schedule service is not available in this running environment.",
    holidaysTitle: "Calendar holidays and exceptions", holidaysIntro: "Record a non-working day for the selected project calendar. The scheduling engine reads it on the next calculation; this page never shifts dates itself.",
    holidayDate: "Non-working day", holidayAdd: "Add holiday", holidayAdding: "Saving holiday…", holidayAdded: "The holiday is saved. Run the schedule again to see its effect.", holidayFailed: "The holiday was not saved.",
    holidayForbidden: "Your role may read this calendar but not change it.", holidayAlreadyRecorded: "That day is already recorded as a non-working day for this calendar.",
    holidayInvalidDate: "Enter a valid date for the selected calendar system.", holidayReading: "Loading recorded holidays…", holidayReadFailed: "Recorded holidays could not be loaded.",
    holidayEmpty: "No exceptions are recorded for this calendar.", holidayNoCalendar: "Select or save a project calendar before recording a holiday.",
    holidayModeNonwork: "Non-working day", holidayModeTotalHours: "Total work hours", holidayModeDetailedHours: "Detailed work hours", holidayModeResetStandard: "Reset to standard",
    holidayCanonicalDate: "Stored date", holidayRerunHint: "The calendar changed. Run the schedule again to refresh authoritative dates.",
    results: "Calculation output", snapshot: "Snapshot", hash: "Content hash", outputBinding: "Matching loaded activities are updated in the grid and Gantt; critical status is shown only when returned by the scheduling service.", empty: "—",
    columnActivity: "Activity", columnStart: "Start", columnFinish: "Finish", columnDuration: "Duration", columnTotalFloat: "Total float", columnFloatPath: "Float path", columnFloatPathOrder: "Float path order", columnCritical: "Critical", yes: "Yes", no: "No", projectFinish: "Project finish", activityCount: "Activity count",
    checkTitle: "Schedule check", checkIntro: "Explicit quality checks run against this exact snapshot and calculation. A finding never rewrites the schedule.", checkRerunHint: "Fix the input and run the schedule again to recalculate the checks.",
    checkScope: "Scope",
    checkTotal: "Findings", checkErrors: "Errors", checkWarnings: "Warnings", checkInfo: "Info", checkRule: "Condition", checkSeverity: "Severity", checkCount: "Count", checkFindings: "Affected facts", checkNoFindings: "No condition was flagged by the supported checks.", checkOpenActivity: "Open activity", checkNotAnalysed: "Analyses that did not run",
    severityError: "Error", severityWarning: "Warning", severityInfo: "Info", ruleNegativeFloat: "Negative total float", ruleOpenStart: "No predecessor", ruleOpenFinish: "No successor", ruleActivityConstraint: "Activity constraint", ruleMandatoryConstraint: "Mandatory constraint", ruleNegativeLag: "Negative relationship lag", rulePositiveLag: "Positive relationship lag", ruleLongLag: "Long relationship lag", ruleNonFinishToStart: "Non Finish-to-Start relationship", ruleOutOfSequence: "Out of sequence progress", ruleDanglingStart: "Dangling start", ruleDanglingFinish: "Dangling finish", ruleInvalidProgressDate: "Invalid progress date", ruleLargeFloat: "Large total float", ruleLargeDuration: "Large remaining duration", ruleResourceCost: "No resource, role or expense assigned", ruleLateActivities: "Scheduled later than its baseline or planned finish", ruleMissingBaseline: "No row in the assigned baseline", ruleBaselineExecutionIndex: "Baseline work not completed by the data date",
    populationTitle: "Population of this calculation", populationStored: "stored", populationSnapshot: "in the snapshot", populationCalculated: "calculated", populationReturned: "returned", populationNotMeasured: "not measured",
    populationNetwork: "{count} of them are Level of Effort or WBS Summary rows, which the shared core dates outside the predecessor-driven network.",
    populationGrowth: "The activity table now holds {stored} rows against the {snapshot} this snapshot was captured from; the stored number came from {source}.",
    populationShortfall: "Activities left a population without a stated reason: {count}.",
    populationExcluded: "Named exclusions — {reason} × {count}: {ids}.",
    populationMore: "{count} further ids are not listed here.",
    populationConsistent: "Every activity in the snapshot was calculated and returned.",
    populationSource: "Completeness source: {source}.",
  },
  fa: {
    options: "تنظیمات محاسبه", run: "اجرای زمان‌بندی", reference: "مرجع کد زمان‌بندی",
    intro: "تنظیمات در پروژه ذخیره می‌شود و هستهٔ مشترک زمان‌بندی از آن استفاده می‌کند. مرورگر محاسبهٔ تاریخ‌ها را انجام نمی‌دهد.",
    runIntro: "از داده‌های ذخیره‌شده یک تصویر تغییرناپذیر ایجاد می‌شود و سپس نتیجه از سرویس اصلی زمان‌بندی دریافت می‌شود.",
    calendarId: "شناسهٔ تقویم پروژه", calendarVersion: "نسخهٔ تقویم", chooseCalendar: "انتخاب تقویم ثبت‌شدهٔ پروژه", calendarLoadError: "فهرست تقویم‌ها دریافت نشد؛ شناسه و نسخهٔ موجود را وارد کنید.", calendarSystem: "سیستم تاریخ تقویم",
    start: "شروع پروژه", finish: "پایان پروژه (اختیاری)", mode: "روش محاسبه", priority: "اولویت تسطیح منابع پروژه",
    calculations: "محاسبات",
    linkPlanned: "پیوند بودجه‌ای/برنامه‌ای با زمان‌اتمام برای فعالیت‌های شروع‌نشده",
    linkPlannedHint: "تا این گزینه علامت دارد، دوره‌های آیندهٔ تحلیل منابع برای فعالیت شروع‌نشده برنامه‌ای و باقی‌مانده را برابر نگه می‌دارد؛ برای برنامه‌ریزی مستقل این دو، علامت را بردارید.",
    jalaliDateHint: "تاریخ شمسی را مانند ۱۴۰۵/۰۷/۱۵ وارد کنید؛ به‌صورت تاریخ میلادی استاندارد ذخیره می‌شود.",
    save: "ذخیرهٔ تنظیمات", calculate: "محاسبه و نمایش نتیجه", saved: "تنظیمات ذخیره شد.", saving: "در حال ذخیره…",
    running: "در حال انتشار تصویر و دریافت نتیجه…", needSession: "ورود معتبر به سامانه لازم است.",
    settingsError: "خواندن تنظیمات ذخیره‌شده ممکن نشد.", saveFailed: "تنظیمات ذخیره نشد.", runFailed: "اجرای زمان‌بندی کامل نشد.",
    mustSave: "ابتدا تنظیمات پروژه را ذخیره کنید. از شناسه و نسخهٔ موجود تقویم پروژه استفاده کنید.",
    refIntro: "در فهرست الزامات و فرمول‌های موجود جست‌وجو کنید. وضعیت‌ها میان وجود مسیر کد و رفتار آزموده‌شده تفاوت می‌گذارند؛ این فهرست گواهی برابری کامل نیست.",
    search: "جست‌وجو در شناسه، ویژگی، گزینه، فرمول و کمبود", allStatuses: "همهٔ وضعیت‌ها", allAreas: "همهٔ حوزه‌ها", allKinds: "همهٔ موارد مرجع", optionValidationWarning: "در اعتبارسنجی مرجع گزینه‌های منو خطا وجود دارد؛ موارد مربوط را تأییدشده تلقی نکنید.",
    requirements: "الزامات", formulas: "مراجع فرمول و الگوریتم", menuOptions: "گزینه‌های منو", noMatches: "موردی مطابق جست‌وجو نیست.", noGap: "کمبود مشخصی برای این مورد ثبت نشده است.", menuPath: "مسیر منو", behavior: "رفتار لازم", outputs: "خروجی‌ها / اثرها", mappingEvidence: "نگاشت‌های کد", testEvidence: "آزمون‌های رگرسیون", linkedRequirement: "الزام مرتبط",
    choices: "گزینه‌ها", inputs: "ورودی‌ها", calendarRules: "واحدها و قواعد تقویم", edgeCases: "حالت‌های مرزی", acceptance: "شواهد پذیرش",
    referenceVersion: "نسخهٔ مرجع", sourceDate: "تاریخ فهرست", noSettingsApi: "سرویس تنظیمات در این محیط اجرا در دسترس نیست.",
    noReferenceApi: "فهرست مرجع در این محیط اجرا در دسترس نیست.", noRunApi: "سرویس زمان‌بندی در این محیط اجرا در دسترس نیست.",
    holidaysTitle: "تعطیلات و استثناهای تقویم", holidaysIntro: "روز غیرکاری را برای تقویم انتخاب‌شدهٔ پروژه ثبت کنید. هستهٔ زمان‌بندی آن را در محاسبهٔ بعدی می‌خواند؛ این صفحه خودش تاریخ‌ها را جابه‌جا نمی‌کند.",
    holidayDate: "روز غیرکاری", holidayAdd: "افزودن تعطیلی", holidayAdding: "در حال ذخیرهٔ تعطیلی…", holidayAdded: "تعطیلی ذخیره شد. برای دیدن اثر آن زمان‌بندی را دوباره اجرا کنید.", holidayFailed: "تعطیلی ذخیره نشد.",
    holidayForbidden: "نقش شما اجازهٔ خواندن این تقویم را دارد اما اجازهٔ تغییر آن را ندارد.", holidayAlreadyRecorded: "این روز پیش‌تر برای این تقویم به‌عنوان روز غیرکاری ثبت شده است.",
    holidayInvalidDate: "تاریخ معتبری برای سیستم تقویم انتخاب‌شده وارد کنید.", holidayReading: "در حال خواندن تعطیلات ثبت‌شده…", holidayReadFailed: "خواندن تعطیلات ثبت‌شده ممکن نشد.",
    holidayEmpty: "هیچ استثنایی برای این تقویم ثبت نشده است.", holidayNoCalendar: "پیش از ثبت تعطیلی، تقویم پروژه را انتخاب یا ذخیره کنید.",
    holidayModeNonwork: "روز غیرکاری", holidayModeTotalHours: "مجموع ساعت کاری", holidayModeDetailedHours: "ساعت کاری تفصیلی", holidayModeResetStandard: "بازگشت به استاندارد",
    holidayCanonicalDate: "تاریخ ذخیره‌شده", holidayRerunHint: "تقویم تغییر کرد. برای دریافت تاریخ‌های معتبر، زمان‌بندی را دوباره اجرا کنید.",
    results: "خروجی محاسبه", snapshot: "تصویر محاسبات", hash: "هش محتوا", outputBinding: "فعالیت‌های منطبق در جدول و گانت به‌روزرسانی می‌شوند؛ وضعیت بحرانی فقط در صورت بازگشت از سرویس زمان‌بندی نمایش داده می‌شود.", empty: "—",
    columnActivity: "فعالیت", columnStart: "شروع", columnFinish: "پایان", columnDuration: "مدت", columnTotalFloat: "شناوری کل", columnFloatPath: "مسیر شناوری", columnFloatPathOrder: "ترتیب مسیر شناوری", columnCritical: "بحرانی", yes: "بله", no: "خیر", projectFinish: "پایان پروژه", activityCount: "تعداد فعالیت",
    checkTitle: "بررسی زمان‌بندی", checkIntro: "بررسی‌های کیفی صریح روی همین تصویر و محاسبه اجرا می‌شود. یافته‌ها هرگز زمان‌بندی را بازنویسی نمی‌کنند.", checkRerunHint: "ورودی را اصلاح و زمان‌بندی را دوباره اجرا کنید تا بررسی‌ها بازمحاسبه شوند.",
    checkScope: "دامنه",
    checkTotal: "یافته‌ها", checkErrors: "خطاها", checkWarnings: "هشدارها", checkInfo: "اطلاعات", checkRule: "شرط", checkSeverity: "شدت", checkCount: "تعداد", checkFindings: "موارد متأثر", checkNoFindings: "هیچ شرطی توسط بررسی‌های پشتیبانی‌شده علامت‌گذاری نشد.", checkOpenActivity: "باز کردن فعالیت", checkNotAnalysed: "تحلیل‌هایی اجرا نشدند",
    severityError: "خطا", severityWarning: "هشدار", severityInfo: "اطلاع", ruleNegativeFloat: "شناوری کل منفی", ruleOpenStart: "بدون پیش‌نیاز", ruleOpenFinish: "بدون پس‌نیاز", ruleActivityConstraint: "محدودیت فعالیت", ruleMandatoryConstraint: "محدودیت اجباری", ruleNegativeLag: "وقفهٔ منفی رابطه", rulePositiveLag: "وقفهٔ مثبت رابطه", ruleLongLag: "وقفهٔ بلند رابطه", ruleNonFinishToStart: "رابطهٔ غیر از پایان به شروع", ruleOutOfSequence: "پیشرفت خارج از توالی", ruleDanglingStart: "شروع معلق", ruleDanglingFinish: "پایان معلق", ruleInvalidProgressDate: "تاریخ پیشرفت نامعتبر", ruleLargeFloat: "شناوری کل بزرگ", ruleLargeDuration: "مدت باقیماندهٔ بزرگ", ruleResourceCost: "بدون منبع، نقش یا هزینهٔ تخصیص‌یافته", ruleLateActivities: "برنامه‌ریزی‌شده دیرتر از پایان خط پایه یا پایان برنامه‌ای", ruleMissingBaseline: "بدون ردیف در خط پایهٔ تخصیص‌یافته", ruleBaselineExecutionIndex: "کار خط پایه تا تاریخ داده کامل نشده",
    populationTitle: "جامعهٔ این محاسبه", populationStored: "ذخیره‌شده", populationSnapshot: "در تصویر", populationCalculated: "محاسبه‌شده", populationReturned: "بازگردانده‌شده", populationNotMeasured: "اندازه‌گیری‌نشده",
    populationNetwork: "{count} ردیف از آن‌ها سطح تلاش یا خلاصهٔ WBS است و هستهٔ مشترک زمان‌بندی تاریخ‌هایشان را بیرون از شبکهٔ پیش‌نیازها به دست می‌آورد.",
    populationGrowth: "اکنون {stored} ردیف در جدول فعالیت‌ها ثبت شده است، در حالی که این تصویر از {snapshot} ردیف ساخته شده بود؛ عدد ذخیره‌شده از {source} خوانده شد.",
    populationShortfall: "فعالیت‌هایی که بدون دلیل ثبت‌شده از یک جامعه بیرون افتادند: {count}.",
    populationExcluded: "دلایل ثبت‌شدهٔ حذف — {reason} × {count}: {ids}.",
    populationMore: "{count} شناسهٔ دیگر فهرست نشده است.",
    populationConsistent: "همهٔ فعالیت‌های موجود در تصویر محاسبه و بازگردانده شدند.",
    populationSource: "منبع این سنجش: {source}.",
  },
} as const;

function safe(value: unknown): string {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character] ?? character);
}

function language(locale: string): "fa" | "en" {
  return locale.toLowerCase().startsWith("fa") ? "fa" : "en";
}

const FIELD_LABELS: Record<string, { en: string; fa: string }> = {
  mode: { en: "Scheduling mode", fa: "روش زمان‌بندی" },
  compute_total_float_type: { en: "Total float calculation", fa: "روش محاسبه شناوری کل" },
  critical_activity_float_threshold: { en: "Critical activity float threshold", fa: "آستانه شناوری فعالیت بحرانی" },
  critical_activity_path_type: { en: "Critical path method", fa: "روش مسیر بحرانی" },
  make_open_ended_activities_critical: { en: "Treat open-ended activities as critical", fa: "فعالیت‌های بدون رابطه را بحرانی در نظر بگیر" },
  multiple_float_paths_enabled: { en: "Enable multiple float paths", fa: "فعال‌سازی مسیرهای شناوری چندگانه" },
  maximum_multiple_float_paths: { en: "Maximum number of float paths", fa: "حداکثر تعداد مسیرهای شناوری" },
  multiple_float_paths_ending_activity_object_id: { en: "Float-path ending activity ID", fa: "شناسه فعالیت پایان مسیر شناوری" },
  multiple_float_paths_ending_activity_short_name: { en: "Float-path ending activity short name", fa: "نام کوتاه فعالیت پایان مسیر شناوری" },
  multiple_float_paths_use_total_float: { en: "Use total float for multiple paths", fa: "استفاده از شناوری کل برای مسیرهای چندگانه" },
  min_float_to_preserve: { en: "Minimum float to preserve", fa: "حداقل شناوری برای حفظ" },
  out_of_sequence_schedule_type: { en: "Out-of-sequence progress method", fa: "روش پیشرفت خارج از توالی" },
  start_to_start_lag_calculation_type: { en: "Start-to-start lag calculation", fa: "محاسبه وقفه رابطه شروع-شروع" },
  relationship_lag_calendar: { en: "Relationship lag calendar", fa: "تقویم وقفه روابط" },
  use_expected_finish_dates: { en: "Use expected finish dates", fa: "استفاده از تاریخ پایان مورد انتظار" },
  recalculate_resource_costs: { en: "Recalculate resource costs", fa: "محاسبه مجدد هزینه منابع" },
  calculate_float_based_on_finish_date: { en: "Calculate float from finish dates", fa: "محاسبه شناوری بر اساس تاریخ پایان" },
  ignore_other_project_relationships: { en: "Ignore other-project relationships", fa: "نادیده‌گرفتن روابط پروژه‌های دیگر" },
  include_external_res_ass: { en: "Include external resource assignments", fa: "لحاظ‌کردن تخصیص منابع خارجی" },
  level_all_resources: { en: "Level all resources", fa: "تسطیح همه منابع" },
  level_within_float: { en: "Level within available float", fa: "تسطیح در محدوده شناوری" },
  over_allocation_percentage: { en: "Allowed overallocation percentage", fa: "درصد اضافه‌تخصیص مجاز" },
  resource_list: { en: "Resource list (JSON)", fa: "فهرست منابع (JSON)" },
  priority_list: { en: "Priority order (JSON)", fa: "ترتیب اولویت (JSON)" },
  external_project_priority_limit: { en: "External project priority limit", fa: "حد اولویت پروژه‌های خارجی" },
  preserve_scheduled_early_and_late_dates: { en: "Preserve scheduled early/late dates", fa: "حفظ تاریخ‌های زود/دیر محاسبه‌شده" },
  data_date: { en: "Data date", fa: "تاریخ داده" },
};

const CHOICE_LABELS: Record<string, { en: string; fa: string }> = {
  EARLIEST: { en: "Earliest dates", fa: "تاریخ‌های زودترین" },
  ALAP: { en: "As late as possible", fa: "در حد امکان دیرترین" },
  START_FLOAT: { en: "Start float", fa: "شناوری شروع" },
  FINISH_FLOAT: { en: "Finish float", fa: "شناوری پایان" },
  SMALLER_FLOAT: { en: "Smaller of start/finish float", fa: "کمینه شناوری شروع و پایان" },
  CRITICAL_FLOAT: { en: "Critical by float threshold", fa: "بحرانی بر اساس آستانه شناوری" },
  LONGEST_PATH: { en: "Longest path", fa: "طولانی‌ترین مسیر" },
  RETAINED_LOGIC: { en: "Retained logic", fa: "منطق حفظ‌شده" },
  PROGRESS_OVERRIDE: { en: "Progress override", fa: "جایگزینی منطق بر اساس پیشرفت" },
  ACTUAL_DATES: { en: "Actual dates", fa: "تاریخ‌های واقعی" },
  EARLY_START: { en: "Early start", fa: "شروع زودترین" },
  ACTUAL_START: { en: "Actual start", fa: "شروع واقعی" },
  PROJECT_DEFAULT: { en: "Project default", fa: "پیش‌فرض پروژه" },
  PREDECESSOR: { en: "Predecessor calendar", fa: "تقویم فعالیت پیش‌نیاز" },
  SUCCESSOR: { en: "Successor calendar", fa: "تقویم فعالیت پس‌نیاز" },
  TWENTY_FOUR_HOUR: { en: "24-hour calendar", fa: "تقویم ۲۴ ساعته" },
  ASCENDING: { en: "Ascending", fa: "صعودی" },
  DESCENDING: { en: "Descending", fa: "نزولی" },
};

function settingFieldLabel(name: string, locale: "fa" | "en"): string {
  return FIELD_LABELS[name]?.[locale] ?? humanize(name);
}

function settingChoiceLabel(value: string, locale: "fa" | "en"): string {
  return CHOICE_LABELS[value]?.[locale] ?? humanize(value);
}

function localDateString(date = new Date()): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function localDateTimeString(date: Date): string {
  return `${localDateString(date)}T${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
}

function humanize(value: string): string {
  return value.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/^./, (character) => character.toUpperCase());
}

export function filterScheduleReferences(
  catalog: ScheduleCodeReferenceCatalog,
  searchTerm: string,
  status: string,
  area: string,
  kind: "all" | "requirements" | "formulas" | "options" = "all",
): { requirements: ScheduleRequirementReference[]; formulas: ScheduleFormulaReference[]; options: ScheduleMenuOptionReference[] } {
  const query = searchTerm.trim().toLocaleLowerCase();
  const includesQuery = (values: unknown[]): boolean =>
    !query || values.some((value) => String(value ?? "").toLocaleLowerCase().includes(query));
  return {
    requirements: kind === "formulas" || kind === "options" ? [] : catalog.requirements.filter((item) =>
      (status === "all" || item.status === status) &&
      (area === "all" || item.area === area) &&
      includesQuery([item.id, item.area, item.feature, item.description, ...item.options, item.known_gap, ...item.acceptance_evidence])),
    formulas: kind === "requirements" || kind === "options" ? [] : catalog.formulas.filter((item) =>
      (status === "all" || item.status === status) &&
      (area === "all" || area === "formula") &&
      includesQuery([item.id, item.feature, item.algorithm, ...item.inputs, ...item.options, item.calendar_rules, ...item.edge_cases, item.known_gap])),
    options: kind === "requirements" || kind === "formulas" ? [] : catalog.options.filter((item) =>
      (status === "all" || item.status === status) &&
      (area === "all" ? true : area === "formula" ? false : item.area === area) &&
      includesQuery([item.id, item.requirement_id, item.area, item.menu_path, item.name, ...item.values, item.behavior, ...item.inputs, ...item.outputs, item.known_gap])),
  };
}

function renderReferenceEntries(
  catalog: ScheduleCodeReferenceCatalog,
  query: string,
  status: string,
  area: string,
  kind: "all" | "requirements" | "formulas" | "options",
  locale: "fa" | "en",
  labels: (typeof LABELS)["en"] | (typeof LABELS)["fa"],
): string {
  const filtered = filterScheduleReferences(catalog, query, status, area, kind);
  const requirementCards = filtered.requirements.map((item) => {
    const statusLabel = STATUS_LABELS[item.status][locale];
    return `<details class="cp-reference-entry"><summary><span class="cp-reference-id">${safe(item.id)}</span><span class="cp-reference-title">${safe(item.feature)}</span><span class="cp-reference-status is-${safe(item.status)}">${safe(statusLabel)}</span></summary>
      <div class="cp-reference-body"><p>${safe(item.description)}</p>
      ${item.options.length ? `<h4>${safe(labels.choices)}</h4><ul>${item.options.map((option) => `<li>${safe(option)}</li>`).join("")}</ul>` : ""}
      ${item.known_gap ? `<h4>${safe(labels.acceptance)}</h4><p>${safe(item.known_gap)}</p>` : `<p class="cp-muted">${safe(labels.noGap)}</p>`}
      ${item.acceptance_evidence.length ? `<h4>${safe(labels.acceptance)}</h4><ul>${item.acceptance_evidence.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      </div></details>`;
  }).join("");
  const formulaCards = filtered.formulas.map((item) => {
    const statusLabel = STATUS_LABELS[item.status][locale];
    return `<details class="cp-reference-entry"><summary><span class="cp-reference-id">${safe(item.id)}</span><span class="cp-reference-title">${safe(item.feature)}</span><span class="cp-reference-status is-${safe(item.status)}">${safe(statusLabel)}</span></summary>
      <div class="cp-reference-body"><p>${safe(item.algorithm)}</p>
      ${item.inputs.length ? `<h4>${safe(labels.inputs)}</h4><ul>${item.inputs.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      ${item.options.length ? `<h4>${safe(labels.choices)}</h4><ul>${item.options.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      ${item.calendar_rules ? `<h4>${safe(labels.calendarRules)}</h4><p>${safe(item.calendar_rules)}</p>` : ""}
      ${item.edge_cases.length ? `<h4>${safe(labels.edgeCases)}</h4><ul>${item.edge_cases.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      ${item.known_gap ? `<h4>${safe(labels.acceptance)}</h4><p>${safe(item.known_gap)}</p>` : ""}
      </div></details>`;
  }).join("");
  const optionCards = filtered.options.map((item) => {
    const statusLabel = STATUS_LABELS[item.status][locale];
    return `<details class="cp-reference-entry"><summary><span class="cp-reference-id">${safe(item.id)}</span><span class="cp-reference-title">${safe(item.name)}</span><span class="cp-reference-status is-${safe(item.status)}">${safe(statusLabel)}</span></summary>
      <div class="cp-reference-body"><p><b>${safe(labels.linkedRequirement)}:</b> ${safe(item.requirement_id)}</p>
      <p><b>${safe(labels.menuPath)}:</b> ${safe(item.menu_path)}</p><p><b>${safe(labels.behavior)}:</b> ${safe(item.behavior)}</p>
      ${item.values.length ? `<h4>${safe(labels.choices)}</h4><ul>${item.values.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      ${item.inputs.length ? `<h4>${safe(labels.inputs)}</h4><ul>${item.inputs.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      ${item.outputs.length ? `<h4>${safe(labels.outputs)}</h4><ul>${item.outputs.map((value) => `<li>${safe(value)}</li>`).join("")}</ul>` : ""}
      <p class="cp-reference-meta"><span>${safe(labels.mappingEvidence)}: ${item.implementation_mapping_count}</span><span>${safe(labels.testEvidence)}: ${item.regression_test_count}</span></p>
      ${item.known_gap ? `<h4>${safe(labels.acceptance)}</h4><p>${safe(item.known_gap)}</p>` : `<p class="cp-muted">${safe(labels.noGap)}</p>`}
      </div></details>`;
  }).join("");
  const count = filtered.requirements.length + filtered.formulas.length + filtered.options.length;
  if (!count) return `<p class="cp-empty">${safe(labels.noMatches)}</p>`;
  return `${requirementCards ? `<h3>${safe(labels.requirements)} (${filtered.requirements.length})</h3>${requirementCards}` : ""}
    ${formulaCards ? `<h3>${safe(labels.formulas)} (${filtered.formulas.length})</h3>${formulaCards}` : ""}
    ${optionCards ? `<h3>${safe(labels.menuOptions)} (${filtered.options.length})</h3>${optionCards}` : ""}`;
}

export async function mountScheduleCyclePanels(
  workspace: HTMLElement,
  transport: ApiTransport,
  context: ProjectContext,
  locale: string,
  onScheduleFacts?: (facts: AuthoritativeScheduleFacts) => void,
): Promise<void> {
  const optionsPanel = workspace.querySelector<HTMLElement>("#cp-schedule-options [data-schedule-panel]");
  const runPanel = workspace.querySelector<HTMLElement>("#cp-schedule-run [data-schedule-panel]");
  const referencePanel = workspace.querySelector<HTMLElement>("#cp-schedule-reference [data-schedule-panel]");
  if (!optionsPanel || !runPanel || !referencePanel) return;
  const languageCode = language(locale);
  const labels = LABELS[languageCode];
  let catalog = scheduleReferenceCache;
  let referenceError: string | null = null;
  if (!catalog) {
    const referenceResult = await transport.get<ScheduleCodeReferenceCatalog>("/api/v1/schedule/code-reference", context);
    if (referenceResult.ok) {
      catalog = referenceResult.data;
      scheduleReferenceCache = catalog;
    } else {
      referenceError = referenceResult.error.code;
    }
  }

  mountReferencePanel(referencePanel, catalog, referenceError, labels, languageCode);
  await mountSettingsPanel(optionsPanel, transport, context, catalog, labels, languageCode);
  mountRunPanel(runPanel, transport, context, locale, labels, languageCode, onScheduleFacts);
}

function mountReferencePanel(
  panel: HTMLElement,
  catalog: ScheduleCodeReferenceCatalog | null,
  errorCode: string | null,
  labels: (typeof LABELS)["en"] | (typeof LABELS)["fa"],
  locale: "fa" | "en",
): void {
  if (!catalog) {
    panel.innerHTML = `<p role="status">${safe(labels.noReferenceApi)} ${errorCode ? `(${safe(errorCode)})` : ""}</p>`;
    return;
  }
  panel.innerHTML = `
    <p>${safe(labels.refIntro)}</p>
    ${catalog.summary.option_registry_valid ? "" : `<p role="alert">${safe(labels.optionValidationWarning)}</p>`}
    <div class="cp-reference-meta"><span>${safe(labels.referenceVersion)}: ${safe(catalog.reference_version)} / ${safe(catalog.option_reference_version)}</span><span>${safe(labels.sourceDate)}: ${safe(catalog.as_of)}</span>
    <span>${safe(labels.requirements)}: ${catalog.summary.requirement_count}</span><span>${safe(labels.formulas)}: ${catalog.summary.formula_count}</span><span>${safe(labels.menuOptions)}: ${catalog.summary.option_count}</span></div>
    <div class="cp-reference-filters">
      <label>${safe(labels.search)}<input type="search" data-reference-search placeholder="${safe(labels.search)}" /></label>
      <label>${safe(labels.allStatuses)}<select data-reference-status><option value="all">${safe(labels.allStatuses)}</option>${Object.entries(STATUS_LABELS).map(([key, text]) => `<option value="${safe(key)}">${safe(text[locale])}</option>`).join("")}</select></label>
      <label>${safe(labels.allAreas)}<select data-reference-area><option value="all">${safe(labels.allAreas)}</option>${[...new Set([...catalog.requirements.map((item) => item.area), ...catalog.options.map((item) => item.area)])].sort().map((area) => `<option value="${safe(area)}">${safe(area)}</option>`).join("")}<option value="formula">${safe(labels.formulas)}</option></select></label>
      <label>${safe(labels.allKinds)}<select data-reference-kind><option value="all">${safe(labels.allKinds)}</option><option value="requirements">${safe(labels.requirements)}</option><option value="formulas">${safe(labels.formulas)}</option><option value="options">${safe(labels.menuOptions)}</option></select></label>
    </div>
    <div class="cp-reference-results" data-reference-results></div>
    <p class="cp-muted">${safe(locale === "fa" ? "وضعیت «تأییدنشده» به معنی اثبات رفتار نیست؛ فقط مسیرهای ثبت‌شده در مرجع را نشان می‌دهد." : "An unverified status is not proof of implemented behavior; it reflects the evidence recorded in the catalogue.")}</p>`;
  const searchInput = panel.querySelector<HTMLInputElement>("[data-reference-search]")!;
  const statusInput = panel.querySelector<HTMLSelectElement>("[data-reference-status]")!;
  const areaInput = panel.querySelector<HTMLSelectElement>("[data-reference-area]")!;
  const kindInput = panel.querySelector<HTMLSelectElement>("[data-reference-kind]")!;
  const results = panel.querySelector<HTMLElement>("[data-reference-results]")!;
  const render = () => {
    results.innerHTML = renderReferenceEntries(catalog!, searchInput.value, statusInput.value, areaInput.value, kindInput.value as "all" | "requirements" | "formulas" | "options", locale, labels);
  };
  searchInput.addEventListener("input", render);
  statusInput.addEventListener("change", render);
  areaInput.addEventListener("change", render);
  kindInput.addEventListener("change", render);
  render();
}

function renderSettingControl(schema: ScheduleOptionSchema, value: unknown, locale: "fa" | "en"): string {
  const label = settingFieldLabel(schema.name, locale);
  const id = `cp-schedule-option-${schema.name}`;
  if (schema.kind === "boolean") return `<label class="cp-schedule-option" for="${safe(id)}"><span>${safe(label)}</span><input id="${safe(id)}" type="checkbox" data-option="${safe(schema.name)}" ${value === true ? "checked" : ""} /></label>`;
  if (schema.kind === "enum") return `<label class="cp-schedule-option" for="${safe(id)}"><span>${safe(label)}</span><select id="${safe(id)}" data-option="${safe(schema.name)}">${schema.choices.map((choice) => `<option value="${safe(choice)}" ${String(value) === choice ? "selected" : ""}>${safe(settingChoiceLabel(choice, locale))}</option>`).join("")}</select></label>`;
  if (schema.kind === "json") return `<label class="cp-schedule-option is-json" for="${safe(id)}"><span>${safe(label)} (JSON)</span><textarea id="${safe(id)}" data-option="${safe(schema.name)}" rows="2" spellcheck="false">${safe(JSON.stringify(value ?? null))}</textarea></label>`;
  const inputType = schema.kind === "date" ? "date" : schema.kind === "number" ? "number" : "text";
  return `<label class="cp-schedule-option" for="${safe(id)}"><span>${safe(label)}</span><input id="${safe(id)}" type="${inputType}" data-option="${safe(schema.name)}" ${schema.kind === "number" ? 'step="any"' : ""} value="${safe(value ?? "")}" /></label>`;
}

async function mountSettingsPanel(
  panel: HTMLElement,
  transport: ApiTransport,
  context: ProjectContext,
  catalog: ScheduleCodeReferenceCatalog | null,
  labels: (typeof LABELS)["en"] | (typeof LABELS)["fa"],
  locale: "fa" | "en",
): Promise<void> {
  const path = `/api/projects/${encodeURIComponent(context.project_id)}/p6/schedule/settings`;
  const calendarsPath = `/api/projects/${encodeURIComponent(context.project_id)}/p6/calendars`;
  const [savedResult, calendarsResult] = await Promise.all([
    transport.get<ScheduleSettingsDTO>(path, context),
    transport.get<CalendarCatalogDTO>(calendarsPath, context),
  ]);
  const projectCalendars = calendarsResult.ok ? (calendarsResult.data?.calendars ?? []) : [];
  const defaultOptions = Object.fromEntries((catalog?.schedule_options_schema ?? []).map((item) => [item.name, item.default]));
  let saved: ScheduleSettingsDTO | null = savedResult.ok ? savedResult.data : null;
  let missing = !savedResult.ok && savedResult.error.code === "PROJECT_SCHEDULE_SETTINGS_NOT_FOUND";
  const draftKey = `${context.tenant_id}:${context.project_id}:${context.revision}:${locale}`;
  const draft = scheduleSettingsDrafts.get(draftKey);
  if (!savedResult.ok && !missing) {
    panel.innerHTML = `<p role="status">${safe(labels.settingsError)} (${safe(savedResult.error.code)})</p>`;
  }
  const initial = {
    record_revision: saved?.record_revision ?? 0,
    mode: String(draft?.mode ?? saved?.mode ?? "DATE_BASED"),
    calendar_id: String(draft?.calendar_id ?? saved?.project_calendar.calendar_id ?? ""),
    calendar_version: String(draft?.calendar_version ?? saved?.project_calendar.calendar_version ?? ""),
    calendar_system: String(draft?.calendar_system ?? saved?.project_calendar.system ?? "gregorian"),
    project_start: String(draft?.project_start ?? saved?.project_start ?? localDateString()),
    project_finish: String(draft?.project_finish ?? saved?.project_finish ?? ""),
    project_leveling_priority: Number(draft?.project_leveling_priority ?? saved?.project_leveling_priority ?? 10),
    // A draft keeps an unchecking that has not been saved yet; with no draft the
    // stored project fact is what the checkbox shows.
    link_planned_and_at_completion: draft && Object.hasOwn(draft, "link_planned_and_at_completion")
      ? draft.link_planned_and_at_completion === "true"
      : Boolean(saved?.link_planned_and_at_completion),
    schedule_options: {
      ...defaultOptions,
      ...(saved?.schedule_options ?? {}),
      ...Object.fromEntries((catalog?.schedule_options_schema ?? [])
        .filter((item) => draft && Object.hasOwn(draft, `option:${item.name}`))
        .map((item) => [item.name, draft![`option:${item.name}`]])),
    },
  };
  const usesTypedJalali = (system: string, mode: string): boolean =>
    system === "jalali" && mode === "DATE_BASED";
  const formatDateInput = (value: string, mode: string, jalali: boolean): string => {
    if (!value) return "";
    if (jalali) return formatJalaliDateInput(value);
    if (mode !== "TIME_AWARE") return value.slice(0, 10);
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return value.slice(0, 16);
    return localDateTimeString(parsed);
  };
  const calendarField = projectCalendars.length > 0
    ? "<label class=\"cp-schedule-option\"><span>" + safe(labels.chooseCalendar) + "</span><select required name=\"calendar_ref\"><option value=\"\">" + safe(labels.chooseCalendar) + "</option>" + projectCalendars.map((calendar) => {
        const value = JSON.stringify({ id: calendar.calendar_id, version: calendar.calendar_version, kind: calendar.kind });
        const isDraftSelection = typeof draft?.calendar_ref === "string" && draft.calendar_ref === value;
        const selected = isDraftSelection || (!draft?.calendar_ref && calendar.calendar_id === initial.calendar_id && calendar.calendar_version === initial.calendar_version);
        return "<option value=\"" + safe(value) + "\"" + (selected ? " selected" : "") + ">" + safe(calendar.name) + " — " + safe(calendar.calendar_id) + " @ " + safe(calendar.calendar_version) + " (" + safe(calendar.kind) + ")</option>";
      }).join("") + "</select></label>"
    : "<label class=\"cp-schedule-option\"><span>" + safe(labels.calendarId) + "</span><input required name=\"calendar_id\" value=\"" + safe(initial.calendar_id) + "\" autocomplete=\"off\" /></label>"
      + "<label class=\"cp-schedule-option\"><span>" + safe(labels.calendarVersion) + "</span><input required name=\"calendar_version\" value=\"" + safe(initial.calendar_version) + "\" autocomplete=\"off\" /></label>"
      + "<p class=\"cp-muted\">" + safe(calendarsResult.ok ? (locale === "fa" ? "هنوز تقویمی در پروژه ثبت نشده است." : "No calendars are registered in this project yet.") : labels.calendarLoadError) + "</p>";
  const controls = (catalog?.schedule_options_schema ?? []).map((schema) =>
    renderSettingControl(schema, initial.schedule_options[schema.name] ?? schema.default, locale)).join("");
  const dateField = (
    name: "project_start" | "project_finish",
    value: string,
    required: boolean,
  ): string => {
    const jalali = usesTypedJalali(initial.calendar_system, initial.mode);
    const type = jalali ? "text" : initial.mode === "TIME_AWARE" ? "datetime-local" : "date";
    const label = name === "project_start" ? labels.start : labels.finish;
    return `<label class="cp-schedule-option"><span>${safe(label)}</span><input${required ? " required" : ""} name="${name}" type="${type}" value="${safe(formatDateInput(value, initial.mode, jalali))}" data-date-system="${jalali ? "jalali" : "gregorian"}" data-iso="${safe(value)}"${jalali ? ' inputmode="numeric" placeholder="۱۴۰۵/۰۷/۱۵" autocomplete="off"' : ""} />${jalali ? `<small class="cp-muted">${safe(labels.jalaliDateHint)}</small>` : ""}</label>`;
  };
  panel.innerHTML = `
    <p>${safe(labels.intro)}</p>
    ${!saved && !missing ? `<p role="alert">${safe(labels.noSettingsApi)}</p>` : ""}
    <form data-schedule-settings-form class="cp-schedule-settings-form">
      <input type="hidden" name="record_revision" value="${initial.record_revision}" />
      <label class="cp-schedule-option"><span>${safe(labels.mode)}</span><select name="mode"><option value="DATE_BASED" ${initial.mode === "DATE_BASED" ? "selected" : ""}>${safe(locale === "fa" ? "تاریخ‌محور" : "Date based")}</option><option value="TIME_AWARE" ${initial.mode === "TIME_AWARE" ? "selected" : ""}>${safe(locale === "fa" ? "زمان‌محور" : "Time aware")}</option></select></label>
      ${calendarField}
      <label class="cp-schedule-option"><span>${safe(labels.calendarSystem)}</span><select name="calendar_system"><option value="gregorian" ${initial.calendar_system === "gregorian" ? "selected" : ""}>${safe(locale === "fa" ? "میلادی" : "Gregorian")}</option><option value="jalali" ${initial.calendar_system === "jalali" ? "selected" : ""}>${safe(locale === "fa" ? "هجری شمسی" : "Jalali")}</option></select></label>
      ${dateField("project_start", initial.project_start, true)}
      ${dateField("project_finish", initial.project_finish, false)}
      <label class="cp-schedule-option"><span>${safe(labels.priority)}</span><input required name="project_leveling_priority" type="number" min="1" max="100" step="1" value="${initial.project_leveling_priority}" /></label>
      <h3 class="cp-schedule-options-subtitle">${safe(labels.calculations)}</h3>
      <label class="cp-schedule-option"><span>${safe(labels.linkPlanned)}</span><input name="link_planned_and_at_completion" type="checkbox" data-schedule-link ${initial.link_planned_and_at_completion ? "checked" : ""} /></label>
      <p class="cp-muted" data-schedule-link-hint>${safe(labels.linkPlannedHint)}</p>
      ${controls ? `<h3 class="cp-schedule-options-subtitle">${safe(locale === "fa" ? "گزینه‌های هستهٔ محاسبه" : "Calculation engine options")}</h3><div class="cp-schedule-options-grid">${controls}</div>` : ""}
      <div class="cp-schedule-actions"><button type="submit">${safe(labels.save)}</button><span role="status" data-settings-status></span></div>
    </form>
    <div data-calendar-holidays-host></div>`;
  const form = panel.querySelector<HTMLFormElement>("[data-schedule-settings-form]");
  const modeInput = form?.elements.namedItem("mode") as HTMLSelectElement | null;
  const startInput = form?.elements.namedItem("project_start") as HTMLInputElement | null;
  const finishInput = form?.elements.namedItem("project_finish") as HTMLInputElement | null;
  const calendarRefInput = form?.elements.namedItem("calendar_ref") as HTMLSelectElement | null;
  const calendarSystemInput = form?.elements.namedItem("calendar_system") as HTMLSelectElement | null;
  const linkInput = form?.elements.namedItem("link_planned_and_at_completion") as HTMLInputElement | null;
  const recordIso = (input: HTMLInputElement) => {
    if (input.dataset.dateSystem === "jalali") {
      // An unparsable entry must not leave the previously valid ISO value
      // behind: switching calendars would silently resurrect that date.
      input.dataset.iso = parseJalaliDateInput(input.value) ?? "";
      return;
    }
    const raw = input.value.trim();
    if (!raw) {
      input.dataset.iso = "";
      return;
    }
    if (input.type === "datetime-local") {
      const parsed = new Date(raw);
      input.dataset.iso = Number.isNaN(parsed.getTime()) ? "" : parsed.toISOString();
      return;
    }
    input.dataset.iso = raw.slice(0, 10);
  };
  const syncDateTypes = () => {
    if (!modeInput || !startInput || !finishInput) return;
    const jalali = usesTypedJalali(calendarSystemInput?.value ?? initial.calendar_system, modeInput.value);
    for (const input of [startInput, finishInput]) {
      const iso = String(input.dataset.iso ?? input.value);
      if (jalali) {
        input.type = "text";
        input.inputMode = "numeric";
        input.placeholder = "۱۴۰۵/۰۷/۱۵";
        input.autocomplete = "off";
        input.value = formatJalaliDateInput(iso);
        input.dataset.dateSystem = "jalali";
        continue;
      }
      input.type = modeInput.value === "TIME_AWARE" ? "datetime-local" : "date";
      input.removeAttribute("inputmode");
      input.removeAttribute("placeholder");
      input.value = modeInput.value === "TIME_AWARE"
        ? (iso ? (iso.includes("T") ? iso.slice(0, 16) : `${iso.slice(0, 10)}T08:00`) : "")
        : iso.slice(0, 10);
      input.dataset.dateSystem = "gregorian";
    }
  };
  for (const input of [startInput, finishInput]) {
    input?.addEventListener("input", () => recordIso(input));
    input?.addEventListener("change", () => recordIso(input));
  }
  const captureDraft = () => {
    if (!form) return;
    const data = new FormData(form);
    const nextDraft: ScheduleSettingsDraft = {};
    for (const [key, value] of data.entries()) nextDraft[key] = String(value);
    for (const input of [startInput, finishInput]) {
      if (!input) continue;
      recordIso(input);
      nextDraft[input.name] = input.dataset.iso || input.value;
    }
    // An unchecked checkbox is absent from FormData, which would make an unchecking
    // invisible to the draft and resurrect the stored mark on the next repaint.
    if (linkInput) nextDraft.link_planned_and_at_completion = String(linkInput.checked);
    for (const schema of catalog?.schedule_options_schema ?? []) {
      const control = form.querySelector<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(`[data-option="${schema.name}"]`);
      if (!control) continue;
      nextDraft[`option:${schema.name}`] = schema.kind === "boolean"
        ? (control as HTMLInputElement).checked
        : control.value;
    }
    scheduleSettingsDrafts.set(draftKey, nextDraft);
  };
  form?.addEventListener("input", captureDraft);
  form?.addEventListener("change", captureDraft);
  modeInput?.addEventListener("change", syncDateTypes);
  calendarSystemInput?.addEventListener("change", syncDateTypes);
  calendarRefInput?.addEventListener("change", () => {
    try {
      const selected = JSON.parse(calendarRefInput.value) as { id: string; version: string; kind: string };
      if (modeInput) modeInput.value = selected.kind === "working-time" ? "TIME_AWARE" : "DATE_BASED";
      syncDateTypes();
    } catch {
      // A blank selector is a prompt, not a selectable calendar.
    }
  });
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const status = panel.querySelector<HTMLElement>("[data-settings-status]");
    const submit = form.querySelector<HTMLButtonElement>('button[type="submit"]');
    if (!status || !submit) return;
    status.textContent = labels.saving;
    submit.disabled = true;
    try {
      const data = new FormData(form);
      const mode = String(data.get("mode"));
      const readDate = (name: "project_start" | "project_finish", required: boolean): string | null => {
        const input = form.elements.namedItem(name) as HTMLInputElement | null;
        const raw = String(input?.value ?? data.get(name) ?? "").trim();
        if (!raw) {
          if (required) throw new Error(`${name.toUpperCase()}_REQUIRED`);
          return null;
        }
        if (mode === "DATE_BASED") {
          if (input?.dataset.dateSystem === "jalali") {
            const iso = parseJalaliDateInput(raw);
            if (!iso) throw new Error("INVALID_" + name.toUpperCase());
            return iso;
          }
          const iso = raw.slice(0, 10);
          if (!isValidCanonicalIsoDate(iso)) throw new Error("INVALID_" + name.toUpperCase());
          return iso;
        }
        const date = new Date(raw);
        if (Number.isNaN(date.getTime())) throw new Error("INVALID_" + name.toUpperCase());
        return date.toISOString();
      };
      const scheduleOptions: Record<string, unknown> = {};
      for (const schema of catalog?.schedule_options_schema ?? []) {
        const input = form.querySelector<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(`[data-option="${schema.name}"]`);
        if (!input) continue;
        if (schema.kind === "boolean") scheduleOptions[schema.name] = (input as HTMLInputElement).checked;
        else if (schema.kind === "number") {
          const value = input.value.trim();
          scheduleOptions[schema.name] = value === "" ? schema.default : Number(value);
        } else if (schema.kind === "json") scheduleOptions[schema.name] = JSON.parse(input.value || "null") as unknown;
        else scheduleOptions[schema.name] = input.value === "" ? schema.default : input.value;
      }
      let calendarId = String(data.get("calendar_id") ?? "").trim();
      let calendarVersion = String(data.get("calendar_version") ?? "").trim();
      const selectedCalendarRaw = String(data.get("calendar_ref") ?? "");
      if (selectedCalendarRaw) {
        const selectedCalendar = JSON.parse(selectedCalendarRaw) as { id: string; version: string; kind: string };
        const expectedMode = selectedCalendar.kind === "working-time" ? "TIME_AWARE" : "DATE_BASED";
        if (mode !== expectedMode) throw new Error("CALENDAR_KIND_MODE_MISMATCH");
        calendarId = selectedCalendar.id;
        calendarVersion = selectedCalendar.version;
      }
      const request = {
        contract_version: "p6-project-schedule-settings-api.v1",
        expected_record_revision: Number(data.get("record_revision") ?? 0),
        mode,
        project_calendar_id: calendarId,
        project_calendar_version: calendarVersion,
        project_calendar_system: String(data.get("calendar_system") ?? "gregorian"),
        project_start: readDate("project_start", true),
        project_finish: readDate("project_finish", false),
        schedule_options: scheduleOptions,
        project_leveling_priority: Number(data.get("project_leveling_priority") ?? 10),
        // The panel that owns the Calculations tab is the one allowed to write it, and
        // it writes the box's real state rather than a guess, so unmarking persists.
        link_planned_and_at_completion: linkInput ? linkInput.checked : Boolean(saved?.link_planned_and_at_completion),
      };
      const result = await transport.post<typeof request, ScheduleSettingsDTO>(path, request, context, crypto.randomUUID());
      if (!result.ok) {
        status.textContent = `${labels.saveFailed} (${result.error.code})`;
        return;
      }
      saved = result.data;
      const revisionField = form.elements.namedItem("record_revision") as HTMLInputElement | null;
      if (revisionField) revisionField.value = String(saved.record_revision);
      if (modeInput) modeInput.value = saved.mode;
      if (calendarSystemInput) calendarSystemInput.value = saved.project_calendar.system;
      if (linkInput) linkInput.checked = Boolean(saved.link_planned_and_at_completion);
      if (startInput) startInput.dataset.iso = saved.project_start;
      if (finishInput) finishInput.dataset.iso = saved.project_finish ?? "";
      syncDateTypes();
      scheduleSettingsDrafts.delete(draftKey);
      holidaysEditor?.setCalendar(
        saved.project_calendar.calendar_id,
        saved.project_calendar.calendar_version,
        saved.project_calendar.system,
      );
      status.textContent = labels.saved;
    } catch (error) {
      status.textContent = `${labels.saveFailed} (${error instanceof Error ? error.message : "INVALID_SETTINGS"})`;
    } finally {
      submit.disabled = false;
    }
  });

  // Calendar exceptions are project data, not presentation state: the editor
  // writes through the calendar API and then re-reads the stored rows. A saved
  // holiday invalidates any cached calculation because the authoritative CPM
  // result is evaluated against the persisted calendar.
  const holidaysHost = panel.querySelector<HTMLElement>("[data-calendar-holidays-host]");
  let holidaysEditor: ReturnType<typeof createCalendarHolidayEditor> | null = null;
  if (holidaysHost) {
    const holidayLabels: CalendarHolidayLabels = {
      title: labels.holidaysTitle,
      intro: labels.holidaysIntro,
      date: labels.holidayDate,
      add: labels.holidayAdd,
      adding: labels.holidayAdding,
      added: labels.holidayAdded,
      failed: labels.holidayFailed,
      forbidden: labels.holidayForbidden,
      alreadyRecorded: labels.holidayAlreadyRecorded,
      invalidDate: labels.holidayInvalidDate,
      reading: labels.holidayReading,
      readFailed: labels.holidayReadFailed,
      empty: labels.holidayEmpty,
      noCalendar: labels.holidayNoCalendar,
      nonwork: labels.holidayModeNonwork,
      totalHours: labels.holidayModeTotalHours,
      detailedHours: labels.holidayModeDetailedHours,
      resetStandard: labels.holidayModeResetStandard,
      canonicalDate: labels.holidayCanonicalDate,
    };
    const readSystem = (): "gregorian" | "jalali" =>
      calendarSystemInput?.value === "jalali" ? "jalali" : "gregorian";
    const readCalendar = (): { id: string; version: string } => {
      const raw = calendarRefInput?.value ?? "";
      if (raw) {
        try {
          const parsed = JSON.parse(raw) as { id?: string; version?: string };
          if (parsed.id && parsed.version) return { id: parsed.id, version: parsed.version };
        } catch {
          // A blank or malformed selector falls back to the manual fields.
        }
      }
      const idField = form?.elements.namedItem("calendar_id") as HTMLInputElement | null;
      const versionField = form?.elements.namedItem("calendar_version") as HTMLInputElement | null;
      return {
        id: (idField?.value ?? initial.calendar_id).trim(),
        version: (versionField?.value ?? initial.calendar_version).trim(),
      };
    };
    const selected = readCalendar();
    holidaysEditor = createCalendarHolidayEditor({
      transport,
      context,
      labels: holidayLabels,
      calendarId: selected.id,
      calendarVersion: selected.version,
      system: readSystem(),
      onSaved: () => {
        scheduleRunResults.delete(scheduleRunCacheKey(context));
        const results = panel.ownerDocument.querySelector<HTMLElement>("[data-run-results]");
        if (results) results.innerHTML = "";
        const runStatus = panel.ownerDocument.querySelector<HTMLElement>("[data-run-status]");
        if (runStatus) runStatus.textContent = labels.holidayRerunHint;
      },
    });
    holidaysHost.append(holidaysEditor.element);
    const syncHolidayCalendar = () => {
      const next = readCalendar();
      holidaysEditor?.setCalendar(next.id, next.version, readSystem());
    };
    calendarRefInput?.addEventListener("change", syncHolidayCalendar);
    calendarSystemInput?.addEventListener("change", syncHolidayCalendar);
  }
}

function mountRunPanel(
  panel: HTMLElement,
  transport: ApiTransport,
  context: ProjectContext,
  locale: string,
  labels: (typeof LABELS)["en"] | (typeof LABELS)["fa"],
  languageCode: "fa" | "en",
  onScheduleFacts?: (facts: AuthoritativeScheduleFacts) => void,
): void {
  panel.innerHTML = `<p>${safe(labels.runIntro)}</p><p class="cp-muted">${safe(labels.mustSave)}</p>
    <button type="button" data-run-schedule>${safe(labels.calculate)}</button>
    <p role="status" data-run-status></p><section data-run-results aria-live="polite"></section>`;
  const button = panel.querySelector<HTMLButtonElement>("[data-run-schedule]");
  const status = panel.querySelector<HTMLElement>("[data-run-status]");
  const resultPanel = panel.querySelector<HTMLElement>("[data-run-results]");
  resultPanel?.addEventListener("click", (event) => {
    const target = event.target instanceof Element
      ? event.target.closest<HTMLElement>("[data-check-focus]")
      : null;
    const activityId = target?.dataset.checkFocus;
    if (!activityId) return;
    const rows = Array.from(
      panel.ownerDocument.querySelectorAll<HTMLElement>("#cp-activity-grid tbody tr[data-activity-id]"),
    );
    const row = rows.find((candidate) => candidate.dataset.activityId === activityId);
    if (!row) return;
    row.click();
    row.scrollIntoView({ block: "center" });
  });
  const cached = scheduleRunResults.get(scheduleRunCacheKey(context));
  if (cached && resultPanel) renderScheduleRunResult(resultPanel, cached, labels, languageCode);
  button?.addEventListener("click", async () => {
    if (!button || !status || !resultPanel) return;
    button.disabled = true;
    status.textContent = labels.running;
    resultPanel.innerHTML = "";
    try {
      const run = await runAuthoritativeSchedule(transport, context, locale);
      status.textContent = "";
      renderScheduleRunResult(resultPanel, { snapshot_id: run.snapshotId, snapshot_hash: run.snapshotHash, data: run.data }, labels, languageCode);
      const facts = extractAuthoritativeScheduleFacts(run.data);
      if (facts) onScheduleFacts?.(facts);
    } catch (error) {
      status.textContent = `${labels.runFailed} (${error instanceof Error ? error.message : "SCHEDULE_RUN_FAILED"})`;
      resultPanel.innerHTML = "";
    } finally {
      button.disabled = false;
    }
  });
}
