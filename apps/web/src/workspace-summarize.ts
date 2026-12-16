import type { ApiTransport, ProjectContext } from "./client.js";

/**
 * Tools > Summarize (Help v26 "Using Hot Keys" pages.txt:2179-2181, the Tools
 * toolbar table :5855-5882 and the summary-service rollup at :23396-23420).
 *
 * Help binds three keys to this one surface - Alt-T, Z, and the fly-out's
 * Alt-T, Z, O (Open Projects) and Alt-T, Z, A (All Projects) - and describes the
 * command as rolling up "resource quantity, cost, and/or custom user field
 * information starting at an EPS node or from a specific WBS level" and saving it
 * "over the previously calculated summary values". So this module is not a report
 * view: it opens a catalogue (`p6-summarize.v1`'s `summarize_catalogue`), and Run
 * writes through the same route (`summarize_run_result`).
 *
 * Two rules keep the dialog honest, and both come straight from the contract:
 *
 * * Money and units are the server's own strings or `null`
 *   (`summarize.py`'s `_publish`, which str()s a Decimal and leaves an absent one
 *   absent). Nothing here adds a `0`, a rounding step or a currency conversion; a
 *   node the register holds no row for is reported as "no summarized values yet",
 *   and a row whose field is null is reported as "not stored".
 * * The catalogue describes one project (`scope.project_id`, whose rolled rows are
 *   the register's stored ones) plus the visible project list, and the run answer
 *   describes one row per project it addressed. A run that failed a project keeps
 *   that project's stable `error` code instead of dropping the row, so the dialog
 *   can name the failure rather than announce success.
 */

export const SUMMARIZE_CONTRACT = "p6-summarize.v1";
export const SUMMARIZE_CATALOGUE_KIND = "summarize_catalogue";
export const SUMMARIZE_RESULT_KIND = "summarize_run_result";

/** Help's two fly-out choices (pages.txt:2180-2181) = `summarize.SUMMARIZE_SCOPES`. */
export type SummarizeScope = "open_projects" | "all_projects";

export const SUMMARIZE_SCOPES: readonly SummarizeScope[] = ["open_projects", "all_projects"];

/**
 * One stored rollup row, exactly as `summarize_persistence.list_rows` answers it
 * (`wbs_id, level, units, actual_units, remaining_units, planned_cost,
 * actual_cost, remaining_cost, currency, currency_mixed,
 * descendant_activity_count, summarized_at`). The server sends no code or name
 * here - those live on the catalogue's `wbs` list - and no reason string: the
 * reason a node carries nothing is whether a row exists at all.
 */
export type SummarizeRollupRow = {
  wbsId: string;
  level: number | null;
  units: string | null;
  actualUnits: string | null;
  remainingUnits: string | null;
  plannedCost: string | null;
  actualCost: string | null;
  remainingCost: string | null;
  currency: string | null;
  currencyMixed: boolean;
  descendantActivityCount: number;
  summarizedAt: string | null;
};

/** A WBS node the catalogue lists (code, name and depth from `P6WBSMasterAPI`). */
export type SummarizeWbsNodeRow = {
  wbsId: string;
  code: string | null;
  name: string | null;
  level: number | null;
};

/** A WBS node joined with its stored rollup: one table row in the dialog. */
export type SummarizeNodeRow = SummarizeWbsNodeRow & {
  /** False when the register holds no row for this node: never summarized. */
  stored: boolean;
  rollup: SummarizeRollupRow | null;
  /** The node has a row but every rolled value in it is null. */
  empty: boolean;
};

/**
 * A project row. In the catalogue this is the visible project list, which the
 * route builds from `GET /api/projects` and which carries only `project_id` and
 * `name`; in a run answer the same shape carries the outcome
 * (`summarize_project`'s return). Fields the answer does not send stay null -
 * in particular `isOpen`, which CUBI's contract never asserts.
 */
export type SummarizeProjectRow = {
  projectId: string;
  name: string | null;
  summarizeToWbsLevel: number | null;
  lastSummarizedOn: string | null;
  recordRevision: number | null;
  rowsWritten: number | null;
  error: string | null;
  rollup: SummarizeRollupRow[];
};

/** One `SUMMARIZE_FIELDS` entry: a Help behaviour and whether this engine applies it. */
export type SummarizeCatalogueField = {
  helpName: string;
  field: string;
  engineApplied: boolean;
  reason: string | null;
};

/** The `unsupported` list: the same rows with `engine_applied` false. */
export type SummarizeUnsupportedField = {
  helpName: string;
  field: string;
  reason: string;
};

export type SummarizeCatalogue = {
  contractVersion: string;
  kind: string;
  /** The project the catalogue was read for (`scope.project_id`), null if unnamed. */
  scopeProjectId: string | null;
  /** Help's two scopes; `all_projects` is the visible set, `open_projects` the tab set. */
  scopes: SummarizeScope[];
  /** Whether this deployment has a summary register at all (503 otherwise). */
  storeAvailable: boolean;
  project: {
    projectId: string | null;
    summarizeToWbsLevel: number | null;
    lastSummarizedOn: string | null;
    recordRevision: number | null;
  };
  wbs: SummarizeWbsNodeRow[];
  rollup: SummarizeRollupRow[];
  projects: SummarizeProjectRow[];
  fields: SummarizeCatalogueField[];
  unsupported: SummarizeUnsupportedField[];
};

/** A stable code from the run answer's `errors` list. */
export type SummarizeRunError = { projectId: string | null; code: string };

export type SummarizeRunResult = {
  contractVersion: string;
  kind: string;
  /** The scope the run executed - the answer states it as `scope.choice`. */
  scope: SummarizeScope | null;
  summarizeToWbsLevel: number | null;
  startingWbsId: string | null;
  projects: SummarizeProjectRow[];
  projectsRun: number | null;
  projectsFailed: number | null;
  rowsWritten: number | null;
  errors: SummarizeRunError[];
};

export type SummarizeDraft = {
  scope: SummarizeScope;
  /** The "Summarize to WBS Level" control, kept as typed so a bad value is refused, not coerced. */
  summarizeToWbsLevel: string;
  /** The optional starting node; "" means the whole breakdown, which is Help's default. */
  startingWbsId: string;
};

export type SummarizeDialogState = {
  catalogue: SummarizeCatalogue | null;
  draft: SummarizeDraft;
  busy: boolean;
  error: string | null;
  loaded: boolean;
  result: SummarizeRunResult | null;
  runError: string | null;
};

/**
 * What the dialog can tell the host it did. `run` POSTs the roll-up, `reload`
 * re-reads the catalogue, `scope` is Help's fly-out choice moved inside the
 * dialog, and `close` dismisses the dialog with the draft kept for the next open.
 * A ceiling change is not an action of its own: the field is read with whichever
 * button submits the form.
 */
export type SummarizeAction = "scope" | "reload" | "run" | "close";

export type SummarizeActionPayload = {
  draft?: SummarizeDraft;
  scope?: SummarizeScope;
};

export type SummarizeIssue = { field: string; message: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asNumberOrNull(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  return null;
}

function asIntOrNull(value: unknown): number | null {
  if (typeof value === "boolean") return null;
  if (typeof value === "number" && Number.isInteger(value)) return value;
  if (typeof value === "string" && value.trim() !== "" && Number.isInteger(Number(value))) return Number(value);
  return null;
}

function asStringOrNull(value: unknown): string | null {
  if (typeof value === "string") return value.trim() === "" ? null : value;
  // A stored Decimal that reached the browser as a JSON number keeps its value,
  // not a rounded display form; the table prints the string it was given.
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function asBoolean(value: unknown): boolean {
  return value === true;
}

function asScope(value: unknown): SummarizeScope | null {
  const text = typeof value === "string" ? value.trim() : "";
  return (SUMMARIZE_SCOPES as readonly string[]).includes(text) ? (text as SummarizeScope) : null;
}

/**
 * The scope an answer executed. The run result states it as `scope.choice`
 * (`_handle_summarize`'s answer block); the catalogue's `scope` block is the
 * read's tenant/project/revision target instead and states no choice, so a
 * caller that needs the dialog's scope uses the row the user pressed.
 */
function scopeChoiceOf(value: unknown): SummarizeScope | null {
  if (!isRecord(value)) return null;
  return asScope(value.choice);
}

function rollupRow(item: Record<string, unknown>): SummarizeRollupRow {
  return {
    wbsId: typeof item.wbs_id === "string" ? item.wbs_id : "",
    level: asIntOrNull(item.level),
    units: asStringOrNull(item.units),
    actualUnits: asStringOrNull(item.actual_units),
    remainingUnits: asStringOrNull(item.remaining_units),
    plannedCost: asStringOrNull(item.planned_cost),
    actualCost: asStringOrNull(item.actual_cost),
    remainingCost: asStringOrNull(item.remaining_cost),
    currency: asStringOrNull(item.currency),
    currencyMixed: asBoolean(item.currency_mixed),
    descendantActivityCount: asIntOrNull(item.descendant_activity_count) ?? 0,
    summarizedAt: asStringOrNull(item.summarized_at),
  };
}

const SUM_FIELDS: readonly (keyof SummarizeRollupRow)[] = [
  "units",
  "actualUnits",
  "remainingUnits",
  "plannedCost",
  "actualCost",
  "remainingCost",
];

/** True when a stored row holds no value at all - an empty register row, not a zero. */
function rollupIsEmpty(row: SummarizeRollupRow): boolean {
  return SUM_FIELDS.every((field) => row[field] === null);
}

/**
 * Parse one project row. Used for the catalogue's visible project list (which the
 * route builds with only `project_id` and `name`) and for the run answer's
 * outcomes (which add `error`, `rows_written`, `summarized_at`, `record_revision`,
 * `summarize_to_wbs_level` and the rolled `rollup` list).
 */
function projectRow(item: Record<string, unknown>): SummarizeProjectRow {
  const projectId = typeof item.project_id === "string" ? item.project_id : typeof item.id === "string" ? item.id : "";
  const rollupRaw = Array.isArray(item.rollup) ? item.rollup : [];
  return {
    projectId,
    name: asStringOrNull(item.name),
    summarizeToWbsLevel: asIntOrNull(item.summarize_to_wbs_level),
    // A catalogue read states the stored stamp as `last_summarized_on`
    // (`get_state`), a run answer states the run's instant as `summarized_at`
    // (`replace_rows`). Both are Help's "Last Summarized On"; neither is invented.
    lastSummarizedOn: asStringOrNull(item.last_summarized_on ?? item.summarized_at),
    recordRevision: asIntOrNull(item.record_revision),
    rowsWritten: asIntOrNull(item.rows_written),
    error: asStringOrNull(item.error),
    rollup: rollupRaw.filter(isRecord).map(rollupRow),
  };
}

function fieldRows(items: unknown): SummarizeCatalogueField[] {
  if (!Array.isArray(items)) return [];
  return items
    .filter(isRecord)
    .filter((item) => typeof item.field === "string")
    .map((item) => ({
      helpName: typeof item.help_name === "string" ? item.help_name : String(item.field),
      field: String(item.field),
      engineApplied: item.engine_applied === true,
      reason: asStringOrNull(item.reason),
    }));
}

function unsupportedRows(items: unknown, fields: SummarizeCatalogueField[]): SummarizeUnsupportedField[] {
  if (Array.isArray(items) && items.length > 0) {
    return items
      .filter(isRecord)
      .filter((item) => typeof item.field === "string")
      .map((item) => ({
        helpName: typeof item.help_name === "string" ? item.help_name : String(item.field),
        field: String(item.field),
        reason: typeof item.reason === "string" ? item.reason : "",
      }));
  }
  // `build_summarize_catalogue` publishes the same rows twice by design; if an
  // answer only carries `fields`, the unavailable half is derived from it rather
  // than left out.
  return fields
    .filter((item) => !item.engineApplied)
    .map((item) => ({ helpName: item.helpName, field: item.field, reason: item.reason ?? "" }));
}

/**
 * Parse the catalogue answer. The contract version and kind are load-bearing:
 * the dialog renders a scope pair, a ceiling field and a money table out of
 * them, so a mismatched answer refuses to render rather than guessing.
 */
export function parseSummarizeCatalogue(raw: unknown): SummarizeCatalogue {
  if (!isRecord(raw) || raw.contract_version !== SUMMARIZE_CONTRACT) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  if (raw.kind !== SUMMARIZE_CATALOGUE_KIND) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  const scope = isRecord(raw.scope) ? raw.scope : {};
  const project = isRecord(raw.project) ? raw.project : {};
  const scopes = Array.isArray(raw.scopes)
    ? raw.scopes.map(asScope).filter((item): item is SummarizeScope => item !== null)
    : [];
  const fields = fieldRows(raw.fields);
  const rollupRaw = Array.isArray(raw.rollup) ? raw.rollup : [];
  const projectsRaw = Array.isArray(raw.projects) ? raw.projects : [];
  const wbsRaw = Array.isArray(raw.wbs) ? raw.wbs : [];
  return {
    contractVersion: SUMMARIZE_CONTRACT,
    kind: SUMMARIZE_CATALOGUE_KIND,
    scopeProjectId: asStringOrNull(scope.project_id ?? project.project_id),
    // A deployment that answers with no scope list still has Help's two fly-out
    // choices in its contract (`SUMMARIZE_SCOPES`), so the control is not left empty.
    scopes: scopes.length > 0 ? scopes : [...SUMMARIZE_SCOPES],
    storeAvailable: raw.store_available !== false,
    project: {
      projectId: asStringOrNull(project.project_id),
      summarizeToWbsLevel: asIntOrNull(project.summarize_to_wbs_level),
      lastSummarizedOn: asStringOrNull(project.last_summarized_on),
      recordRevision: asIntOrNull(project.record_revision),
    },
    wbs: wbsRaw
      .filter(isRecord)
      .filter((item) => typeof item.wbs_id === "string")
      .map((item) => ({
        wbsId: String(item.wbs_id),
        code: asStringOrNull(item.code),
        name: asStringOrNull(item.name),
        level: asIntOrNull(item.level),
      })),
    rollup: rollupRaw.filter(isRecord).map(rollupRow),
    projects: projectsRaw.filter(isRecord).map(projectRow),
    fields,
    unsupported: unsupportedRows(raw.unsupported, fields),
  };
}

/**
 * Join the project's WBS nodes with the register's stored rows - Help's table of
 * summary values by level. Every node the account can see is listed, whether or
 * not it has been rolled; a node with no row is what the dialog calls "never
 * summarized", and a row whose values are all null is what it calls "not stored".
 */
export function summarizeNodeRows(catalogue: SummarizeCatalogue | null): SummarizeNodeRow[] {
  if (!catalogue) return [];
  const byNode = new Map(catalogue.rollup.map((row) => [row.wbsId, row]));
  const rows = catalogue.wbs.map((node) => {
    const rollup = byNode.get(node.wbsId) ?? null;
    return {
      ...node,
      stored: rollup !== null,
      rollup,
      empty: rollup !== null && rollupIsEmpty(rollup),
    };
  });
  return rows.sort((left, right) => {
    const level = (left.rollup?.level ?? left.level ?? 0) - (right.rollup?.level ?? right.level ?? 0);
    if (level !== 0) return level;
    return (left.code ?? left.wbsId).localeCompare(right.code ?? right.wbsId);
  });
}

/** The draft a fresh dialog opens with: the stored ceiling and the row's scope. */
export function defaultSummarizeDraft(
  source: SummarizeDialogState | SummarizeCatalogue | null,
  scope?: SummarizeScope | null,
): SummarizeDraft {
  const catalogue = source && "catalogue" in source ? source.catalogue : (source as SummarizeCatalogue | null);
  return {
    scope: scope ?? "open_projects",
    summarizeToWbsLevel: catalogue?.project.summarizeToWbsLevel === null
      || catalogue?.project.summarizeToWbsLevel === undefined
      ? ""
      : String(catalogue.project.summarizeToWbsLevel),
    startingWbsId: "",
  };
}

export function defaultSummarizeState(scope?: SummarizeScope | null): SummarizeDialogState {
  return {
    catalogue: null,
    draft: defaultSummarizeDraft(null, scope),
    busy: false,
    error: null,
    loaded: false,
    result: null,
    runError: null,
  };
}

/**
 * The state a *read* of the summarize catalogue leaves behind.
 *
 * Same split as Level Resources: Help's Summarize row (pages.txt:3729) and its `Alt-T,Z`
 * binding (:2179) document a dialog the operator configures and runs, so the draft's choices
 * stay - the shell's own `close` handler keeps them for the next open on purpose - while
 * `result` and `runError` are the outcome of one particular roll-up. Reopening the window after
 * that run belongs to an earlier visit must not show its numbers as the current answer.
 */
export function summarizeReadResult(
  previous: SummarizeDialogState,
  requestedScope: SummarizeScope,
  outcome: { ok: true; catalogue: SummarizeCatalogue | null } | { ok: false; error: string },
): SummarizeDialogState {
  const cleared = { ...previous, result: null, runError: null, busy: false };
  return outcome.ok
    ? {
        ...cleared,
        catalogue: outcome.catalogue,
        // A first read prefills the ceiling from the register's own stored state; a reload keeps
        // what the user typed.
        draft: previous.loaded ? previous.draft : defaultSummarizeDraft(outcome.catalogue, requestedScope),
        loaded: true,
        error: null,
      }
    : { ...cleared, loaded: false, error: outcome.error };
}

/** Read the dialog's three controls over the previous draft. */
export function readSummarizeForm(
  data: { get(name: string): FormDataEntryValue | null },
  previous: SummarizeDraft,
): SummarizeDraft {
  // A control the form does not carry is not a control the user emptied: `null` keeps the
  // value the dialog was opened with, an empty string is the user having cleared the box.
  const read = (name: string): string | null => {
    const value = data.get(name);
    return typeof value === "string" ? value.trim() : null;
  };
  const scope = asScope(read("summarizeScope") ?? "");
  return {
    // A form read that cannot see the radio (nothing checked) keeps the scope the
    // dialog was opened with instead of silently switching which projects the run
    // addresses. The two other controls follow the same rule: dropping the stored
    // ceiling on a form read that could not see it would summarize deeper than the
    // project's own setting on the next Run.
    scope: scope ?? previous.scope,
    summarizeToWbsLevel: read("summarizeToWbsLevel") ?? previous.summarizeToWbsLevel,
    startingWbsId: read("summarizeStartingWbs") ?? previous.startingWbsId,
  };
}

export function readSummarizeAction(value: FormDataEntryValue | null): SummarizeAction {
  const text = typeof value === "string" ? value.trim() : "";
  if (text === "run" || text === "reload" || text === "scope") return text;
  return "close";
}

/**
 * The scope a fly-out command names: `dialog.summarize.open_projects` and
 * `dialog.summarize.all_projects` are Help's Alt-T, Z, O and Alt-T, Z, A. A bare
 * `dialog.summarize` (Alt-T, Z, the menu row and the rail icon) carries no scope
 * and keeps whatever the dialog holds.
 */
export function summarizeScopeOfCommand(command: string): SummarizeScope | null {
  if (!command.startsWith("dialog.summarize.")) return null;
  return asScope(command.slice("dialog.summarize.".length));
}

/**
 * The stated reasons Run refuses to write. The server validates the same rules
 * (`summarize_request_from_payload`), so a value refused here is refused for the
 * reason the register would answer with, not an invented one.
 */
export function summarizeDraftIssues(
  draft: SummarizeDraft,
  catalogue: SummarizeCatalogue | null,
): SummarizeIssue[] {
  const issues: SummarizeIssue[] = [];
  if (!asScope(draft.scope)) issues.push({ field: "scope", message: "SUMMARIZE_SCOPE_INVALID" });
  const levelText = draft.summarizeToWbsLevel.trim();
  if (levelText !== "") {
    const level = Number(levelText);
    // Help's field is a whole number of levels; the request validator refuses a
    // non-integer or a level below 1, so the dialog says so before the POST.
    if (!Number.isFinite(level) || !Number.isInteger(level) || level < 1) {
      issues.push({ field: "summarizeToWbsLevel", message: "SUMMARIZE_WBS_LEVEL_INVALID" });
    }
  }
  const starting = draft.startingWbsId.trim();
  if (starting !== "" && catalogue && !catalogue.wbs.some((node) => node.wbsId === starting)) {
    issues.push({ field: "startingWbsId", message: "SUMMARIZE_STARTING_WBS_NOT_FOUND" });
  }
  return issues;
}

function levelOrNull(text: string): number | null {
  const value = asIntOrNull(text.trim());
  if (text.trim() === "") return null;
  return value;
}

/**
 * Run's body: exactly the keys `summarize_request_from_payload` accepts, because
 * an unknown key is refused with `SUMMARIZE_REQUEST_UNKNOWN_FIELDS`.
 *
 * The compare-and-set map can only name a revision the answer carried. The
 * catalogue publishes one (`project.record_revision`, the current project's
 * register state); the visible project list publishes only ids and names, so the
 * other projects in an All Projects run are left out of the map rather than given
 * a fabricated `0`, which would turn a stale read into a silent overwrite.
 * `open_project_ids` is Help's Open Projects half: the tab set the client knows,
 * which `_summarize_targets` unions with the project in the path.
 */
export function buildSummarizeRunBody(
  draft: SummarizeDraft,
  catalogue: SummarizeCatalogue | null,
  openProjectIds: readonly string[] = [],
): Record<string, unknown> {
  const expectedRevisions: Record<string, number> = {};
  const primary = catalogue?.project.projectId ?? catalogue?.scopeProjectId ?? null;
  if (primary && catalogue?.project.recordRevision !== null && catalogue?.project.recordRevision !== undefined) {
    expectedRevisions[primary] = catalogue.project.recordRevision;
  }
  for (const row of catalogue?.projects ?? []) {
    if (!row.projectId || row.recordRevision === null || row.projectId in expectedRevisions) continue;
    expectedRevisions[row.projectId] = row.recordRevision;
  }
  const starting = draft.startingWbsId.trim();
  const openIds = [...new Set(openProjectIds.map((id) => id.trim()).filter((id) => id !== ""))];
  return {
    contract_version: SUMMARIZE_CONTRACT,
    scope: draft.scope,
    starting_wbs_id: starting === "" ? null : starting,
    summarize_to_wbs_level: levelOrNull(draft.summarizeToWbsLevel),
    expected_revisions: expectedRevisions,
    open_project_ids: draft.scope === "open_projects" ? openIds : [],
  };
}

/** Parse the run answer into the rows and counters the result table shows. */
export function parseSummarizeRunResult(raw: unknown): SummarizeRunResult {
  if (!isRecord(raw) || raw.contract_version !== SUMMARIZE_CONTRACT) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  if (raw.kind !== SUMMARIZE_RESULT_KIND) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  const projectsRaw = Array.isArray(raw.projects) ? raw.projects : [];
  const errorsRaw = Array.isArray(raw.errors) ? raw.errors : [];
  return {
    contractVersion: SUMMARIZE_CONTRACT,
    kind: SUMMARIZE_RESULT_KIND,
    scope: scopeChoiceOf(raw.scope),
    summarizeToWbsLevel: asIntOrNull(raw.summarize_to_wbs_level),
    startingWbsId: asStringOrNull(raw.starting_wbs_id),
    projects: projectsRaw.filter(isRecord).map(projectRow),
    projectsRun: asIntOrNull(raw.projects_run),
    projectsFailed: asIntOrNull(raw.projects_failed),
    rowsWritten: asIntOrNull(raw.rows_written),
    errors: errorsRaw
      .filter(isRecord)
      .map((item) => ({ projectId: asStringOrNull(item.project_id), code: asStringOrNull(item.code) ?? "" })),
  };
}

/** The instant "Last Summarized On" reports: the run's own stamp, else the stored one. */
export function summarizeLastRunOn(
  state: SummarizeDialogState,
): string | null {
  const fromRun = state.result?.projects.find((row) => row.lastSummarizedOn)?.lastSummarizedOn ?? null;
  return fromRun ?? state.catalogue?.project.lastSummarizedOn ?? null;
}

function summarizePath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/summarize`;
}

/** The catalogue read the dialog opens with. */
export async function loadSummarizeCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<SummarizeCatalogue> {
  const result = await transport.get<unknown>(summarizePath(context), context);
  if (!result.ok) throw new Error(result.error.code);
  return parseSummarizeCatalogue(result.data);
}

/**
 * The roll-up write: the same route, POSTed, parsed by the run-result shape.
 * A refused run throws the server's stable code (`SUMMARIZE_REVISION_CONFLICT`,
 * `SUMMARIZE_STORE_UNAVAILABLE`, a privilege denial) so the dialog shows the
 * reason instead of a success message.
 */
export async function runSummarize(
  transport: ApiTransport,
  context: ProjectContext,
  body: Record<string, unknown>,
  idempotencyKey?: string,
): Promise<SummarizeRunResult> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    summarizePath(context),
    body,
    context,
    idempotencyKey,
  );
  if (!result.ok) throw new Error(result.error.code);
  return parseSummarizeRunResult(result.data);
}
