import type { ApiTransport, ProjectContext } from "./client.js";
import type { ScheduleSettingsDTO } from "./schedule-cycle.js";

/**
 * Tools > Level Resources (Help v26 chapter 6, printed pp.36-40 of pages.txt).
 *
 * The dialog reads the catalogue contract (`p6-level-resources.v1`) for its
 * opening state: the stored (or engine-default) leveling slice of the project's
 * schedule settings with its CAS revision, the project's resources, and Help's
 * thirteen Leveling Priorities rows annotated with `engine_applied`. Run is not
 * a second scheduler: the dialog merges its draft onto the stored settings,
 * saves them through the settings contract's CAS, then executes the same
 * authoritative calculation the Schedule run panel owns
 * (`runAuthoritativeSchedule`) and reads the immutable leveling log back by the
 * calculation run identity. Help's "Log to File" maps to that register: every
 * leveled run writes it, so the dialog shows the run's moves and conflicts
 * instead of pretending to write a file.
 *
 * Nothing here derives scheduling facts in the browser; every value is parsed
 * from a server answer, and the merge that Run writes touches only the eight
 * leveling controls Help draws in the dialog.
 */

export const LEVEL_RESOURCES_CONTRACT = "p6-level-resources.v1";
export const SCHEDULE_SETTINGS_CONTRACT = "p6-project-schedule-settings-api.v1";

export type LevelingPriorityVocabRow = {
  helpName: string;
  optionValue: string;
  engineApplied: boolean;
};

export type LevelResourceRow = {
  resourceId: string;
  name: string;
  resourceType: string | null;
  parentResourceId: string | null;
  isActive: boolean;
};

export type LevelingStoredPriorityRow = {
  fieldName: string;
  sortOrder: string;
  engineApplied: boolean;
};

export type LevelResourcesOptions = {
  externalProjectPriorityLimit: number | null;
  preserveScheduledEarlyAndLateDates: boolean;
  levelAllResources: boolean;
  resourceList: string[] | null;
  priorityList: { fieldName: string; sortOrder: string }[] | null;
  minFloatToPreserve: number | null;
  overAllocationPercentage: number | null;
  levelWithinFloat: boolean;
};

export type LevelResourcesCatalogue = {
  contractVersion: string;
  kind: string;
  recordRevision: number | null;
  projectLevelingPriority: number | null;
  options: LevelResourcesOptions;
  optionsSource: "defaults" | "stored";
  storedPriorityList: LevelingStoredPriorityRow[];
  resources: LevelResourceRow[];
  levelingPriorities: LevelingPriorityVocabRow[];
  sortOrders: string[];
  levelingLogBasePath: string;
};

export type LevelingPriorityDraftRow = {
  fieldName: string;
  sortOrder: "ASCENDING" | "DESCENDING";
};

export type LevelResourcesDraft = {
  levelAllResources: boolean;
  levelWithinFloat: boolean;
  preserveScheduledEarlyAndLateDates: boolean;
  minFloatToPreserve: string;
  overAllocationPercentage: string;
  externalProjectPriorityLimit: string;
  resourceIds: string[];
  priorityRows: LevelingPriorityDraftRow[];
};

export type LevelingLogMove = {
  activityId: string;
  direction: string;
  newStart: string | null;
  shiftWorkingDays: number | null;
  advancedDays: number | null;
};

export type LevelingLogConflict = {
  resourceId: string;
  period: string;
  demand: number | null;
  baseCapacity: number | null;
};

export type LevelingLogDocument = {
  runIdentity: string | null;
  verdict: string | null;
  moves: LevelingLogMove[];
  conflicts: LevelingLogConflict[];
  deferredCount: number;
};

export type LevelResourcesDialogState = {
  catalogue: LevelResourcesCatalogue | null;
  draft: LevelResourcesDraft;
  busy: boolean;
  error: string | null;
  loaded: boolean;
  result: LevelingLogDocument | null;
  runError: string | null;
};

export type LevelResourcesAction =
  | "reload"
  | "run"
  | "priority-add"
  | "priority-remove"
  | "priority-move";

export type LevelResourcesActionPayload = {
  draft?: LevelResourcesDraft;
  fieldName?: string;
  sortOrder?: string;
  index?: number;
  direction?: "up" | "down";
};

const LEVELING_OPTION_KEYS = [
  "external_project_priority_limit",
  "preserve_scheduled_early_and_late_dates",
  "level_all_resources",
  "resource_list",
  "priority_list",
  "min_float_to_preserve",
  "over_allocation_percentage",
  "level_within_float",
] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asNumberOrNull(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  return null;
}

function asStringOrNull(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

/**
 * Parse the catalogue answer. The contract version and kind are load-bearing:
 * the dialog renders checkbox/number/row shapes from them, so a mismatched
 * answer refuses to render rather than guessing.
 */
export function parseLevelResourcesCatalogue(raw: unknown): LevelResourcesCatalogue {
  if (!isRecord(raw) || raw.contract_version !== LEVEL_RESOURCES_CONTRACT) {
    throw new Error("LEVEL_RESOURCES_CONTRACT_MISMATCH");
  }
  if (raw.kind !== "level_resources_catalogue") {
    throw new Error("LEVEL_RESOURCES_CONTRACT_MISMATCH");
  }
  const optionsRaw = isRecord(raw.options) ? raw.options : {};
  const resourceListRaw = optionsRaw.resource_list;
  const resourceList = Array.isArray(resourceListRaw)
    ? resourceListRaw.filter((item): item is string => typeof item === "string")
    : null;
  const priorityListRaw = optionsRaw.priority_list;
  const priorityList = Array.isArray(priorityListRaw)
    ? priorityListRaw
        .filter(isRecord)
        .filter((item) => typeof item.field_name === "string")
        .map((item) => ({
          fieldName: String(item.field_name),
          sortOrder: String(item.sort_order ?? "ASCENDING"),
        }))
    : null;
  const storedRaw = Array.isArray(raw.stored_priority_list) ? raw.stored_priority_list : [];
  const storedPriorityList = storedRaw
    .filter(isRecord)
    .filter((item) => typeof item.field_name === "string")
    .map((item) => ({
      fieldName: String(item.field_name),
      sortOrder: String(item.sort_order ?? "ASCENDING"),
      engineApplied: item.engine_applied === true,
    }));
  const resourcesRaw = Array.isArray(raw.resources) ? raw.resources : [];
  const resources = resourcesRaw
    .filter(isRecord)
    .filter((item) => typeof item.resource_id === "string")
    .map((item) => ({
      resourceId: String(item.resource_id),
      name: typeof item.name === "string" ? item.name : item.resource_id as string,
      resourceType: asStringOrNull(item.resource_type),
      parentResourceId: asStringOrNull(item.parent_resource_id),
      isActive: item.is_active === true,
    }));
  const vocabRaw = Array.isArray(raw.leveling_priorities) ? raw.leveling_priorities : [];
  const levelingPriorities = vocabRaw
    .filter(isRecord)
    .filter((item) => typeof item.option_value === "string")
    .map((item) => ({
      helpName: typeof item.help_name === "string" ? item.help_name : String(item.option_value),
      optionValue: String(item.option_value),
      engineApplied: item.engine_applied === true,
    }));
  const sortOrdersRaw = Array.isArray(raw.sort_orders) ? raw.sort_orders : [];
  const recordRevision = asNumberOrNull(raw.record_revision);
  return {
    contractVersion: LEVEL_RESOURCES_CONTRACT,
    kind: "level_resources_catalogue",
    recordRevision,
    projectLevelingPriority: asNumberOrNull(raw.project_leveling_priority),
    options: {
      externalProjectPriorityLimit: asNumberOrNull(optionsRaw.external_project_priority_limit),
      preserveScheduledEarlyAndLateDates: optionsRaw.preserve_scheduled_early_and_late_dates === true,
      levelAllResources: optionsRaw.level_all_resources === true,
      resourceList,
      priorityList: priorityList,
      minFloatToPreserve: asNumberOrNull(optionsRaw.min_float_to_preserve),
      overAllocationPercentage: asNumberOrNull(optionsRaw.over_allocation_percentage),
      levelWithinFloat: optionsRaw.level_within_float === true,
    },
    optionsSource: raw.options_source === "stored" ? "stored" : "defaults",
    storedPriorityList,
    resources,
    levelingPriorities,
    sortOrders: sortOrdersRaw.filter((item): item is string => typeof item === "string"),
    levelingLogBasePath: typeof raw.leveling_log_base_path === "string"
      ? raw.leveling_log_base_path
      : `/api/projects/unknown/p6/leveling-log`,
  };
}

export function defaultLevelResourcesDraft(catalogue: LevelResourcesCatalogue | null): LevelResourcesDraft {
  const options = catalogue?.options ?? null;
  const numberToString = (value: number | null): string => (value === null ? "" : String(value));
  return {
    levelAllResources: options?.levelAllResources ?? false,
    levelWithinFloat: options?.levelWithinFloat ?? false,
    preserveScheduledEarlyAndLateDates: options?.preserveScheduledEarlyAndLateDates ?? false,
    minFloatToPreserve: numberToString(options?.minFloatToPreserve ?? null),
    overAllocationPercentage: numberToString(options?.overAllocationPercentage ?? null),
    externalProjectPriorityLimit: numberToString(
      options?.externalProjectPriorityLimit === null ? 0 : options?.externalProjectPriorityLimit ?? 0,
    ),
    resourceIds: options?.resourceList ? [...options.resourceList] : [],
    priorityRows: (options?.priorityList ?? []).map((row) => ({
      fieldName: row.fieldName,
      sortOrder: row.sortOrder === "DESCENDING" ? "DESCENDING" : "ASCENDING",
    })),
  };
}

export function defaultLevelResourcesState(): LevelResourcesDialogState {
  return {
    catalogue: null,
    draft: defaultLevelResourcesDraft(null),
    busy: false,
    error: null,
    loaded: false,
    result: null,
    runError: null,
  };
}

/**
 * The state a *read* of the leveling catalogue leaves behind.
 *
 * Help's Level Resources page (printed p.94-95 of 187, pages.txt:32892-32960) documents the
 * dialog's controls as *leveling preferences* - the scheduling-options source, the float and
 * over-allocation numbers, the leveling-priority list. Those are the operator's settings and
 * they stay. What it documents nowhere is a result panel surviving a close: `result` is the
 * leveling log one specific Level run wrote and `runError` the sentence one specific run
 * refused with, so a window reopened from the Tools menu must not present a previous visit's
 * log as the answer of the project now open. `draft` keeps the values it held once the dialog
 * had been loaded, which is the shipped prefill rule, and a failed read keeps the catalogue.
 */
export function levelResourcesReadResult(
  previous: LevelResourcesDialogState,
  outcome: { ok: true; catalogue: LevelResourcesCatalogue | null } | { ok: false; error: string },
): LevelResourcesDialogState {
  const cleared = { ...previous, result: null, runError: null, busy: false };
  return outcome.ok
    ? {
        ...cleared,
        catalogue: outcome.catalogue,
        draft: previous.loaded ? previous.draft : defaultLevelResourcesDraft(outcome.catalogue),
        loaded: true,
        error: null,
      }
    : { ...cleared, loaded: false, error: outcome.error };
}

/** Read the dialog's form fields over the previous draft; priority rows stay server-shaped state. */
export function readLevelResourcesForm(
  data: { get(name: string): FormDataEntryValue | null; getAll(name: string): FormDataEntryValue[] },
  previous: LevelResourcesDraft,
): LevelResourcesDraft {
  const flag = (name: string): boolean => data.get(name) === "on";
  const text = (name: string): string => {
    const value = data.get(name);
    return typeof value === "string" ? value.trim() : "";
  };
  return {
    levelAllResources: flag("lrLevelAll"),
    levelWithinFloat: flag("lrWithinFloat"),
    preserveScheduledEarlyAndLateDates: flag("lrPreserveDates"),
    minFloatToPreserve: text("lrMinFloat"),
    overAllocationPercentage: text("lrOverAllocation"),
    externalProjectPriorityLimit: text("lrExternalLimit"),
    resourceIds: data
      .getAll("lrResource")
      .filter((entry): entry is string => typeof entry === "string"),
    priorityRows: previous.priorityRows,
  };
}

/**
 * The stated reasons Run refuses to write: a number the settings contract
 * would reject, or a priority row the engine cannot apply (the vocabulary
 * greys those rows; a stale draft must not sneak one into a run).
 */
export function levelingDraftIssues(
  draft: LevelResourcesDraft,
  catalogue: LevelResourcesCatalogue | null,
): string[] {
  const issues: string[] = [];
  const minFloat = Number(draft.minFloatToPreserve);
  // The engine stores an integer float limit (scheduling/schedule_options.py);
  // "10.5" would be refused by the CAS after the POST, so it is refused here.
  if (draft.minFloatToPreserve !== "" && (!Number.isFinite(minFloat) || minFloat < 0 || !Number.isInteger(minFloat))) {
    issues.push("LR_MIN_FLOAT_INVALID");
  }
  const over = Number(draft.overAllocationPercentage);
  if (draft.overAllocationPercentage !== "" && (!Number.isFinite(over) || over < 0 || over > 100)) {
    issues.push("LR_OVERALLOCATION_RANGE");
  }
  const external = Number(draft.externalProjectPriorityLimit);
  if (
    draft.externalProjectPriorityLimit !== ""
    && (!Number.isFinite(external) || external < 0 || external > 100 || !Number.isInteger(external))
  ) {
    issues.push("LR_EXTERNAL_LIMIT_RANGE");
  }
  if (catalogue) {
    const applied = new Set(
      catalogue.levelingPriorities.filter((row) => row.engineApplied).map((row) => row.optionValue),
    );
    if (draft.priorityRows.some((row) => !applied.has(row.fieldName))) {
      issues.push("LR_PRIORITY_FIELD_NOT_APPLIED");
    }
  }
  return issues;
}

function numberOrNull(text: string): number | null {
  if (text.trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) ? value : null;
}

/**
 * The eight leveling controls the dialog owns, as the settings contract's
 * schedule_options patch. Everything else in schedule_options is preserved by
 * the merge in `buildSettingsBody`.
 */
export function levelingOptionsPatch(draft: LevelResourcesDraft): Record<string, unknown> {
  const patch: Record<string, unknown> = {
    level_all_resources: draft.levelAllResources,
    level_within_float: draft.levelWithinFloat,
    preserve_scheduled_early_and_late_dates: draft.preserveScheduledEarlyAndLateDates,
    resource_list: draft.resourceIds.length > 0 ? [...draft.resourceIds] : null,
    priority_list:
      draft.priorityRows.length > 0
        ? draft.priorityRows.map((row) => ({ field_name: row.fieldName, sort_order: row.sortOrder }))
        : null,
  };
  // The settings CAS stores an integer for the float limit and the external
  // priority limit and a finite number for the over-allocation percentage; a
  // blank control means "keep the stored value", so its key is omitted from
  // the patch instead of writing an explicit null the contract would refuse.
  // The validator refuses non-integers before the POST, so these write through
  // exactly as typed.
  const minFloat = numberOrNull(draft.minFloatToPreserve);
  if (minFloat !== null) patch.min_float_to_preserve = minFloat;
  const over = numberOrNull(draft.overAllocationPercentage);
  if (over !== null) patch.over_allocation_percentage = over;
  const external = numberOrNull(draft.externalProjectPriorityLimit);
  if (external !== null) patch.external_project_priority_limit = external;
  return patch;
}

/**
 * Run's settings write: the stored settings DTO (the record that owns mode,
 * calendar and dates) with the leveling slice replaced, as the CAS body the
 * settings route validates field-for-field.
 */
export function buildSettingsBody(
  saved: ScheduleSettingsDTO,
  draft: LevelResourcesDraft,
): Record<string, unknown> {
  const mergedOptions: Record<string, unknown> = {
    ...(isRecord(saved.schedule_options) ? saved.schedule_options : {}),
    ...levelingOptionsPatch(draft),
  };
  return {
    contract_version: SCHEDULE_SETTINGS_CONTRACT,
    expected_record_revision: saved.record_revision,
    mode: saved.mode,
    project_calendar_id: saved.project_calendar.calendar_id,
    project_calendar_version: saved.project_calendar.calendar_version,
    project_calendar_system: saved.project_calendar.system,
    project_start: saved.project_start,
    project_finish: saved.project_finish,
    schedule_options: mergedOptions,
    project_leveling_priority: saved.project_leveling_priority,
  };
}

/** Parse the leveling-log by-run answer into the rows the dialog shows. */
export function parseLevelingLogDocument(raw: unknown): LevelingLogDocument {
  const doc = isRecord(raw) && isRecord(raw.log) ? raw.log : null;
  if (!doc) throw new Error("LEVELING_LOG_CONTRACT_MISMATCH");
  const run = isRecord(doc.run) ? doc.run : {};
  const movesRaw = Array.isArray(doc.moves) ? doc.moves : [];
  const moves = movesRaw
    .filter(isRecord)
    .filter((item) => typeof item.activity_id === "string")
    .map((item) => ({
      activityId: String(item.activity_id),
      direction: typeof item.direction === "string" ? item.direction : "",
      newStart: asStringOrNull(item.new_start),
      shiftWorkingDays: asNumberOrNull(item.shift_working_days),
      advancedDays: asNumberOrNull(item.advanced_days),
    }));
  const conflictsRaw = Array.isArray(doc.conflicts) ? doc.conflicts : [];
  const conflicts = conflictsRaw
    .filter(isRecord)
    .map((item) => ({
      resourceId: typeof item.resource_id === "string" ? item.resource_id : "",
      period: typeof item.period === "string" ? item.period : "",
      demand: asNumberOrNull(item.demand),
      baseCapacity: asNumberOrNull(item.base_capacity),
    }));
  const deferredRaw = Array.isArray(doc.deferred) ? doc.deferred : [];
  return {
    runIdentity: asStringOrNull(run.calculation_run_identity),
    verdict: asStringOrNull(doc.verdict),
    moves,
    conflicts,
    deferredCount: deferredRaw.length,
  };
}

/** Pure row edits for the Leveling Priorities editor. */
export function priorityRowAdd(
  rows: LevelingPriorityDraftRow[],
  fieldName: string,
  sortOrder: string,
): LevelingPriorityDraftRow[] {
  if (!fieldName) return rows;
  return [...rows, { fieldName, sortOrder: sortOrder === "DESCENDING" ? "DESCENDING" : "ASCENDING" }];
}

export function priorityRowRemove(
  rows: LevelingPriorityDraftRow[],
  index: number,
): LevelingPriorityDraftRow[] {
  if (index < 0 || index >= rows.length) return rows;
  return rows.filter((_, position) => position !== index);
}

export function priorityRowMove(
  rows: LevelingPriorityDraftRow[],
  index: number,
  direction: "up" | "down",
): LevelingPriorityDraftRow[] {
  const target = direction === "up" ? index - 1 : index + 1;
  if (index < 0 || index >= rows.length || target < 0 || target >= rows.length) return rows;
  const next = [...rows];
  const [row] = next.splice(index, 1);
  next.splice(target, 0, row);
  return next;
}

/** The catalogue read the dialog opens with. */
export async function loadLevelResourcesCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<LevelResourcesCatalogue> {
  const result = await transport.get<unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/level-resources`,
    context,
  );
  if (!result.ok) throw new Error(result.error.code);
  return parseLevelResourcesCatalogue(result.data);
}

/**
 * The stored settings the Run merges onto. Absence is a stated condition, not
 * an error: the dialog refuses Run with a reason pointing at Schedule Options,
 * which owns the calendar and dates a leveled snapshot needs.
 */
export async function loadStoredScheduleSettings(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ScheduleSettingsDTO | null> {
  const result = await transport.get<ScheduleSettingsDTO>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/schedule/settings`,
    context,
  );
  if (result.ok) return result.data;
  if (result.error.code === "PROJECT_SCHEDULE_SETTINGS_NOT_FOUND") return null;
  throw new Error(result.error.code);
}
