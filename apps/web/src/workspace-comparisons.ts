import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

/**
 * The Comparisons window (CUBI-003) — Line 3.
 *
 * Everything that decides what a difference *is* lives on the server in
 * `construction_pm/scenario_diff.py`; this module renders the answer the
 * `p6-comparisons.v1` routes hand back and never recomputes a row. That division is the
 * reason the window and line 2's merge dialog cannot disagree: both are projections of one
 * difference set, so this file is shape, scope and refusal handling only.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):
 *   - Activities Window, printed "Page 2 of 79": "Compare projects against each other or
 *     against their baselines" — the command this window is.
 *   - Preview Changes to Project dialog box, printed "Page 112-113 of 187": *Group Changes
 *     by* (Subject Area / Activity), the Status values, *Field*, *Value before merging*
 *     (the source) and *Value after merging* (the reflection). Those are the columns below.
 *   - Applying a change is that same dialog's job, not this window's: `apply_available_here`
 *     is false in the server's own catalogue and the button hands the run id to line 2.
 *
 * The contract is read-only where it must be: a recorded run is immutable, so no verb in this
 * file can change one, and the Record button is the only call that writes (an immutable run,
 * never a project row).
 */

export const COMPARISONS_API_VERSION = "p6-comparisons.v1" as const;
export const COMPARISONS_ENGINE_API_VERSION = "scenario-diff.v1" as const;

/** `group_by` is the engine's own vocabulary; the hyphen spelling is refused with 400. */
export type ComparisonsGroupBy = "activity" | "subject_area";

export type ComparisonsTab = "grid" | "runs" | "coverage";

/**
 * A stored value in its two served forms. `GET …/p6/comparisons` answers the engine's grid
 * view, where a Decimal or a date arrives as text; `GET …/run/<id>` answers the stored
 * payload, where the same cell is `{"type": "decimal", "value": "27"}` so precision survives
 * JSON. Both normalize to `text` plus a declared `kind`, and the grid columns come from the
 * server's own `value_before_merging` / `value_after_merging` rather than from either.
 */
export type ComparisonsValue = Readonly<{
  kind: "text" | "decimal" | "datetime" | "date" | "boolean" | "empty";
  text: string;
}>;

/** One side of the comparison: the source project or the reflection (Help p.113's two values). */
export type ComparisonsSide = Readonly<{
  role: "source" | "reflection";
  tenant_id: string;
  project_id: string;
  name: string;
  revision: number;
  settings_revision: number;
  status: string;
}>;

/** One field cell of a difference row (p.113: Field / Value before merging / Value after merging). */
export type ComparisonsFieldCell = Readonly<{
  field: string;
  label: string;
  before: ComparisonsValue;
  after: ComparisonsValue;
  value_before_merging: string;
  value_after_merging: string;
  classification: string;
  /** Help p.24: a scheduling field is recorded but not displayed, so the grid skips it. */
  shown: boolean;
  note: string;
}>;

/** One changed entity — an activity, WBS element, milestone, relationship or the project row. */
export type ComparisonsDifferenceRow = Readonly<{
  domain: string;
  subject_area: string;
  entity_id: string;
  title: string;
  status: string;
  help_status: string;
  classification: string;
  activity_id: string;
  wbs_id: string;
  wbs_code: string;
  /** False for a project-level row and for a duplicate: nothing there can be marked. */
  merge_selectable: boolean;
  note: string;
  fields: readonly ComparisonsFieldCell[];
}>;

/**
 * A band of the grouped grid. Activity grouping carries `band_label` and the Merge column;
 * Subject Area grouping bands by domain and has neither, which is why both fields are
 * optional here instead of defaulted to something the server never sent.
 */
export type ComparisonsBand = Readonly<{
  group_by: ComparisonsGroupBy;
  band: string;
  band_label: string | null;
  merge_selectable: boolean;
  rows: readonly ComparisonsDifferenceRow[];
}>;

/** The identity the run was, or would be, stored under. */
export type ComparisonsRun = Readonly<{
  run_id: string;
  result_hash: string;
  /** Only a banked run carries these: a view is an identity without a row. */
  tenant_id: string | null;
  scenario_project_id: string | null;
  kind: string | null;
  base_project_id: string | null;
  base_revision: number | null;
  target_revision: number | null;
  created_by: string | null;
  created_at: string | null;
}>;

/** The comparison document: sides, provenance, coverage, summary and the grouped grid. */
export type ComparisonsResult = Readonly<{
  sources: Readonly<{ reference: ComparisonsSide; compared: ComparisonsSide }>;
  provenance: Readonly<{
    source_revision_at_creation: number;
    source_moved_after_reflection: boolean;
    captured_at: string;
    group_by_default: ComparisonsGroupBy;
    identity_matching: string;
  }>;
  coverage: Readonly<{
    compared_domains: readonly string[];
    not_compared: Readonly<Record<string, string>>;
    incomparable: readonly string[];
  }>;
  summary: Readonly<{
    rows: number;
    by_status: Readonly<Record<string, number>>;
    by_domain: Readonly<Record<string, number>>;
    changed_activities: number;
    hidden_scheduling_fields: number;
    incomparable: number;
  }>;
  differences: readonly ComparisonsDifferenceRow[];
  groups: readonly ComparisonsBand[];
}>;

/** `comparisons_view`, `comparisons_latest`, `comparisons_recorded` and `comparisons_run`. */
export type ComparisonsDocument = Readonly<{
  kind: "comparisons_view" | "comparisons_latest" | "comparisons_recorded" | "comparisons_run";
  persisted: boolean;
  project_id: string;
  run: ComparisonsRun;
  result: ComparisonsResult;
}>;

export type ComparisonsHistory = Readonly<{
  project_id: string;
  count: number;
  total_recorded: number;
  limit: number;
  runs: readonly ComparisonsRun[];
}>;

/** The vocabularies, taken from the server so a rendered label cannot drift from a rule. */
export type ComparisonsCatalogue = Readonly<{
  group_by_modes: readonly ComparisonsGroupBy[];
  group_by_default: ComparisonsGroupBy;
  statuses: readonly Readonly<{ value: string; label: string }>[];
  compared_domains: readonly string[];
  not_compared_domains: Readonly<Record<string, string>>;
  history_limit_default: number;
  history_limit_max: number;
  record_writable: boolean;
  run_mutable: boolean;
  apply_available_here: boolean;
  apply_surface: string;
}>;

const EMPTY_VALUE: ComparisonsValue = Object.freeze({ kind: "empty" as const, text: "" });

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: string): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.comparisons.invalid_response",
      available_actions: ["refresh"],
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requiredText(value: unknown): string | null {
  const raw = text(value);
  return raw === null || raw.trim() === "" ? null : raw;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

/** Normalizes the grid text and the stored typed object into one comparable shape. */
export function parseComparisonsValue(value: unknown): ComparisonsValue {
  if (value === null || value === undefined || value === "") return EMPTY_VALUE;
  if (isRecord(value) && typeof value.type === "string" && "value" in value) {
    const inner = value.value;
    const kind = value.type === "decimal"
      || value.type === "datetime"
      || value.type === "date"
      ? value.type
      : "text";
    const raw = typeof inner === "string" ? inner : String(inner ?? "");
    return Object.freeze({ kind, text: raw });
  }
  if (typeof value === "boolean") return { kind: "boolean", text: value ? "Yes" : "No" };
  if (typeof value === "number") return Object.freeze({ kind: "decimal", text: String(value) });
  return Object.freeze({ kind: "text", text: String(value) });
}

function parseSide(value: unknown): ComparisonsSide | null {
  if (!isRecord(value)) return null;
  if (value.role !== "source" && value.role !== "reflection") return null;
  const fields = ["tenant_id", "project_id", "name", "status"] as const;
  if (fields.some((key) => requiredText(value[key]) === null)) return null;
  const revision = integer(value.revision);
  const settingsRevision = integer(value.settings_revision);
  if (revision === null || settingsRevision === null) return null;
  return Object.freeze({
    role: value.role,
    tenant_id: value.tenant_id as string,
    project_id: value.project_id as string,
    name: value.name as string,
    revision,
    settings_revision: settingsRevision,
    status: value.status as string,
  });
}

function parseFieldCell(value: unknown): ComparisonsFieldCell | null {
  if (!isRecord(value)) return null;
  if (requiredText(value.field) === null || requiredText(value.label) === null) return null;
  const before = text(value.value_before_merging);
  const after = text(value.value_after_merging);
  if (before === null || after === null) return null;
  const shown = boolean(value.shown);
  if (shown === null) return null;
  return Object.freeze({
    field: value.field as string,
    label: value.label as string,
    before: parseComparisonsValue(value.before),
    after: parseComparisonsValue(value.after),
    value_before_merging: before,
    value_after_merging: after,
    classification: text(value.classification) ?? "",
    shown,
    note: text(value.note) ?? "",
  });
}

function parseDifferenceRow(value: unknown): ComparisonsDifferenceRow | null {
  if (!isRecord(value) || !Array.isArray(value.fields)) return null;
  const fields = value.fields.map(parseFieldCell);
  if (fields.some((cell) => cell === null)) return null;
  const mergeSelectable = boolean(value.merge_selectable);
  if (mergeSelectable === null) return null;
  return Object.freeze({
    domain: text(value.domain) ?? "",
    subject_area: text(value.subject_area) ?? "",
    entity_id: text(value.entity_id) ?? "",
    title: text(value.title) ?? "",
    status: text(value.status) ?? "",
    help_status: text(value.help_status) ?? "",
    classification: text(value.classification) ?? "",
    activity_id: text(value.activity_id) ?? "",
    wbs_id: text(value.wbs_id) ?? "",
    wbs_code: text(value.wbs_code) ?? "",
    merge_selectable: mergeSelectable,
    note: text(value.note) ?? "",
    fields: Object.freeze(fields as ComparisonsFieldCell[]),
  });
}

function parseBand(value: unknown): ComparisonsBand | null {
  if (!isRecord(value) || !Array.isArray(value.rows)) return null;
  if (value.group_by !== "activity" && value.group_by !== "subject_area") return null;
  if (requiredText(value.band) === null) return null;
  const mergeSelectable = boolean(value.merge_selectable);
  if (mergeSelectable === null) return null;
  const rows = value.rows.map(parseDifferenceRow);
  if (rows.some((row) => row === null)) return null;
  return Object.freeze({
    group_by: value.group_by,
    band: value.band as string,
    band_label: text(value.band_label),
    merge_selectable: mergeSelectable,
    rows: Object.freeze(rows as ComparisonsDifferenceRow[]),
  });
}

function parseSummary(value: unknown): ComparisonsResult["summary"] | null {
  if (!isRecord(value)) return null;
  const counts = ["rows", "changed_activities", "hidden_scheduling_fields", "incomparable"] as const;
  if (counts.some((key) => integer(value[key]) === null)) return null;
  const tally = (candidate: unknown): Record<string, number> | null => {
    if (!isRecord(candidate)) return null;
    const out: Record<string, number> = {};
    for (const [key, item] of Object.entries(candidate)) {
      const count = integer(item);
      if (count === null) return null;
      out[key] = count;
    }
    return out;
  };
  const byStatus = tally(value.by_status);
  const byDomain = tally(value.by_domain);
  if (!byStatus || !byDomain) return null;
  return Object.freeze({
    rows: value.rows as number,
    by_status: Object.freeze(byStatus),
    by_domain: Object.freeze(byDomain),
    changed_activities: value.changed_activities as number,
    hidden_scheduling_fields: value.hidden_scheduling_fields as number,
    incomparable: value.incomparable as number,
  });
}

function parseResult(value: unknown): ComparisonsResult | null {
  if (!isRecord(value) || value.contract_version !== COMPARISONS_ENGINE_API_VERSION) return null;
  if (value.kind !== "scenario_difference") return null;
  if (!isRecord(value.sources)) return null;
  const reference = parseSide(value.sources.reference);
  const compared = parseSide(value.sources.compared);
  if (!reference || !compared) return null;
  if (!isRecord(value.provenance) || !isRecord(value.coverage)) return null;
  const capturedAt = requiredText(value.provenance.captured_at);
  const revisionAtCreation = integer(value.provenance.source_revision_at_creation);
  const moved = boolean(value.provenance.source_moved_after_reflection);
  if (capturedAt === null || revisionAtCreation === null || moved === null) return null;
  if (!Array.isArray(value.coverage.compared_domains) || !isRecord(value.coverage.not_compared)) return null;
  if (!Array.isArray(value.coverage.incomparable)) return null;
  if (!Array.isArray(value.differences) || !Array.isArray(value.groups)) return null;
  const summary = parseSummary(value.summary);
  const differences = value.differences.map(parseDifferenceRow);
  const groups = value.groups.map(parseBand);
  if (!summary || differences.some((row) => row === null) || groups.some((band) => band === null)) {
    return null;
  }
  return Object.freeze({
    sources: Object.freeze({
      reference: reference as ComparisonsSide,
      compared: compared as ComparisonsSide,
    }),
    provenance: Object.freeze({
      source_revision_at_creation: revisionAtCreation,
      source_moved_after_reflection: moved,
      captured_at: capturedAt,
      group_by_default: value.provenance.group_by_default === "subject_area"
        ? "subject_area"
        : "activity",
      identity_matching: text(value.provenance.identity_matching) ?? "",
    }),
    coverage: Object.freeze({
      compared_domains: Object.freeze([
        ...(value.coverage.compared_domains as unknown[]).filter(
          (domain): domain is string => typeof domain === "string",
        ),
      ]),
      not_compared: Object.freeze({ ...(value.coverage.not_compared as Record<string, string>) }),
      incomparable: Object.freeze(
        (value.coverage.incomparable as unknown[]).filter(
          (item): item is string => typeof item === "string",
        ),
      ),
    }),
    summary,
    differences: Object.freeze(differences as ComparisonsDifferenceRow[]),
    groups: Object.freeze(groups as ComparisonsBand[]),
  });
}

function parseRunIdentity(value: unknown): ComparisonsRun | null {
  if (!isRecord(value)) return null;
  const runId = requiredText(value.run_id);
  const resultHash = requiredText(value.result_hash);
  if (runId === null || resultHash === null) return null;
  const optional = (key: string): string | null => text(value[key]) ?? null;
  const revision = (key: string): number | null => (key in value ? integer(value[key]) : null);
  return Object.freeze({
    run_id: runId,
    result_hash: resultHash,
    tenant_id: optional("tenant_id"),
    scenario_project_id: optional("scenario_project_id"),
    kind: optional("kind"),
    base_project_id: optional("base_project_id"),
    base_revision: revision("base_revision"),
    target_revision: revision("target_revision"),
    created_by: optional("created_by"),
    created_at: optional("created_at"),
  });
}

function parseDocument(value: unknown, expected: readonly string[]): ComparisonsDocument | null {
  if (!isRecord(value) || value.contract_version !== COMPARISONS_API_VERSION) return null;
  if (!expected.includes(text(value.kind) ?? "")) return null;
  const persisted = boolean(value.persisted);
  if (persisted === null) return null;
  if (requiredText(value.project_id) === null) return null;
  const run = parseRunIdentity(value.run);
  const result = parseResult(value.result);
  if (!run || !result) return null;
  return Object.freeze({
    kind: value.kind as ComparisonsDocument["kind"],
    persisted,
    project_id: value.project_id as string,
    run,
    result,
  });
}

/** The four kinds share one envelope shape; each loader says which ones it accepts. */
function parseView(value: unknown): ComparisonsDocument | null {
  return parseDocument(value, ["comparisons_view", "comparisons_recorded"]);
}

function parseLatest(value: unknown): ComparisonsDocument | null {
  return parseDocument(value, ["comparisons_latest"]);
}

function parseStoredRun(value: unknown): ComparisonsDocument | null {
  return parseDocument(value, ["comparisons_run"]);
}

function parseHistory(value: unknown): ComparisonsHistory | null {
  if (!isRecord(value) || value.contract_version !== COMPARISONS_API_VERSION) return null;
  if (value.kind !== "comparisons_history" || !Array.isArray(value.runs)) return null;
  if (requiredText(value.project_id) === null) return null;
  const runs = value.runs.map(parseRunIdentity);
  if (runs.some((run) => run === null)) return null;
  const counts = ["count", "total_recorded", "limit"] as const;
  if (counts.some((key) => integer(value[key]) === null)) return null;
  return Object.freeze({
    project_id: value.project_id as string,
    count: value.count as number,
    total_recorded: value.total_recorded as number,
    limit: value.limit as number,
    runs: Object.freeze(runs as ComparisonsRun[]),
  });
}

function parseCatalogue(value: unknown): ComparisonsCatalogue | null {
  if (!isRecord(value) || value.contract_version !== COMPARISONS_API_VERSION) return null;
  if (value.kind !== "comparisons_catalogue") return null;
  if (!Array.isArray(value.group_by_modes) || !Array.isArray(value.statuses)) return null;
  if (!Array.isArray(value.compared_domains) || !isRecord(value.not_compared_domains)) return null;
  const flags = ["record_writable", "run_mutable", "apply_available_here"] as const;
  if (flags.some((key) => boolean(value[key]) === null)) return null;
  if (requiredText(value.apply_surface) === null) return null;
  const statuses: { value: string; label: string }[] = [];
  for (const item of value.statuses) {
    if (!isRecord(item) || requiredText(item.value) === null || requiredText(item.label) === null) {
      return null;
    }
    statuses.push(Object.freeze({ value: item.value as string, label: item.label as string }));
  }
  const limits = ["history_limit_default", "history_limit_max"] as const;
  if (limits.some((key) => integer(value[key]) === null)) return null;
  return Object.freeze({
    group_by_modes: Object.freeze(
      (value.group_by_modes as unknown[]).filter(
        (mode): mode is ComparisonsGroupBy => mode === "activity" || mode === "subject_area",
      ),
    ),
    group_by_default: value.group_by_default === "subject_area" ? "subject_area" : "activity",
    statuses: Object.freeze(statuses),
    compared_domains: Object.freeze(
      (value.compared_domains as unknown[]).filter(
        (domain): domain is string => typeof domain === "string",
      ),
    ),
    not_compared_domains: Object.freeze({ ...(value.not_compared_domains as Record<string, string>) }),
    history_limit_default: value.history_limit_default as number,
    history_limit_max: value.history_limit_max as number,
    record_writable: value.record_writable as boolean,
    run_mutable: value.run_mutable as boolean,
    apply_available_here: value.apply_available_here as boolean,
    apply_surface: value.apply_surface as string,
  });
}

function comparisonsPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/comparisons`;
  return tail ? `${base}/${tail}` : base;
}

function withGroupBy(path: string, groupBy: ComparisonsGroupBy | null): string {
  return groupBy ? `${path}?group_by=${encodeURIComponent(groupBy)}` : path;
}

function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
  code: string,
): ApiResult<T> {
  if (!result.ok) return result;
  const parsed = parse(result.data);
  return parsed ? { ok: true, data: parsed } : fail<T>(code);
}

/** The grid as it stands now. `persist=False` on the server: opening a window writes nothing. */
export async function loadComparisonView(
  transport: ApiTransport,
  context: ProjectContext,
  groupBy: ComparisonsGroupBy | null = null,
): Promise<ApiResult<ComparisonsDocument>> {
  return load(
    await transport.get<unknown>(withGroupBy(comparisonsPath(context), groupBy), context),
    parseView,
    "INVALID_COMPARISONS_VIEW",
  );
}

/** The one allowed write: bank the current difference as an immutable run. */
export async function recordComparison(
  transport: ApiTransport,
  context: ProjectContext,
  groupBy: ComparisonsGroupBy | null = null,
): Promise<ApiResult<ComparisonsDocument>> {
  return load(
    await transport.post<Record<string, never>, unknown>(
      withGroupBy(comparisonsPath(context), groupBy),
      {},
      context,
    ),
    parseView,
    "INVALID_COMPARISONS_RECORD",
  );
}

/** Reopen the stored run instead of silently recomputing it (CMP-01 §167). */
export async function loadLatestComparison(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ComparisonsDocument>> {
  return load(
    await transport.get<unknown>(comparisonsPath(context, "latest"), context),
    parseLatest,
    "INVALID_COMPARISONS_LATEST",
  );
}

/** The picker: run identities newest first, without a payload body. */
export async function loadComparisonHistory(
  transport: ApiTransport,
  context: ProjectContext,
  limit: number | null = null,
): Promise<ApiResult<ComparisonsHistory>> {
  const query = limit === null ? "" : `?limit=${encodeURIComponent(String(limit))}`;
  return load(
    await transport.get<unknown>(`${comparisonsPath(context, "history")}${query}`, context),
    parseHistory,
    "INVALID_COMPARISONS_HISTORY",
  );
}

/** One recorded run, payload included — the row the merge step is guarded against. */
export async function loadComparisonRun(
  transport: ApiTransport,
  context: ProjectContext,
  runId: string,
): Promise<ApiResult<ComparisonsDocument>> {
  return load(
    await transport.get<unknown>(
      comparisonsPath(context, `run/${encodeURIComponent(runId)}`),
      context,
    ),
    parseStoredRun,
    "INVALID_COMPARISONS_RUN",
  );
}

export async function loadComparisonsCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ComparisonsCatalogue>> {
  return load(
    await transport.get<unknown>(comparisonsPath(context, "catalogue"), context),
    parseCatalogue,
    "INVALID_COMPARISONS_CATALOGUE",
  );
}

/**
 * The grid in Help p.113's column order, banded the way the run was grouped.
 *
 * A band with no `band_label` is a Subject Area band: the dialog shows the same rows without
 * a Merge column, so `merge_selectable` is taken from the band as the server left it.
 */
export type ComparisonsGridLine = Readonly<{
  band: string;
  band_label: string;
  group_by: ComparisonsGroupBy;
  merge_selectable: boolean;
  row: ComparisonsDifferenceRow;
  cell: ComparisonsFieldCell;
}>;

export function comparisonsGridLines(
  result: ComparisonsResult,
  options: { includeHiddenFields?: boolean } = {},
): ComparisonsGridLine[] {
  const lines: ComparisonsGridLine[] = [];
  for (const band of result.groups) {
    for (const row of band.rows) {
      const cells = row.fields.filter(
        (cell) => options.includeHiddenFields === true || cell.shown,
      );
      if (!cells.length) {
        // A row can exist with nothing displayed (all its fields are scheduling
        // values). Help still shows the status, so the band keeps its line.
        lines.push(Object.freeze({
          band: band.band,
          band_label: band.band_label ?? band.band,
          group_by: band.group_by,
          merge_selectable: band.merge_selectable,
          row,
          cell: Object.freeze({
            field: "",
            label: "",
            before: EMPTY_VALUE,
            after: EMPTY_VALUE,
            value_before_merging: "",
            value_after_merging: "",
            classification: row.classification,
            shown: true,
            note: "",
          }),
        }));
        continue;
      }
      for (const cell of cells) {
        lines.push(Object.freeze({
          band: band.band,
          band_label: band.band_label ?? band.band,
          group_by: band.group_by,
          merge_selectable: band.merge_selectable && row.merge_selectable,
          row,
          cell,
        }));
      }
    }
  }
  return lines;
}

/** The activities line 2's dialog could mark, derived only from the server's own flags. */
export function mergeSelectableActivities(result: ComparisonsResult): readonly string[] {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const row of result.differences) {
    if (!row.merge_selectable || !row.activity_id) continue;
    if (seen.has(row.activity_id)) continue;
    seen.add(row.activity_id);
    ordered.push(row.activity_id);
  }
  return Object.freeze(ordered);
}

/** The source project a merge would be applied to: this reflection's reference side. */
export function comparisonSource(result: ComparisonsResult): ComparisonsSide {
  return result.sources.reference;
}

export type ComparisonsPageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** Recording a run is a write: viewers get the grid, the button and the refusal. */
  canRecord: boolean;
  /** Hands the banked run id to line 2's Preview Changes to Project dialog. */
  onPreviewChanges?: (sourceProjectId: string, runId: string) => void;
};

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Mount the Comparisons window into `host`. One document is held at a time (a fresh view or a
 * selected recorded run); the group-by switch and the run picker re-read from the server
 * rather than re-shading what is already on screen.
 */
export function mountWorkspaceComparisonsPage(
  host: HTMLElement,
  options: ComparisonsPageOptions,
): void {
  const { transport, context, locale, canRecord } = options;
  const state: {
    status: "loading" | "ready" | "error";
    tab: ComparisonsTab;
    groupBy: ComparisonsGroupBy;
    document: ComparisonsDocument | null;
    history: ComparisonsHistory | null;
    selectedRunId: string;
    catalogue: ComparisonsCatalogue | null;
    errorCode: string | null;
    busy: boolean;
    notice: { kind: "ok" | "warn" | "error"; message: string } | null;
  } = {
    status: "loading",
    tab: "grid",
    groupBy: "activity",
    document: null,
    history: null,
    selectedRunId: "",
    catalogue: null,
    errorCode: null,
    busy: false,
    notice: null,
  };

  const say = (en: string, persian: string): string =>
    translateWorkspaceUiText(locale as never, en, persian);

  async function loadView(): Promise<void> {
    state.status = "loading";
    render();
    const [view, history] = await Promise.all([
      loadComparisonView(transport, context, state.groupBy),
      loadComparisonHistory(transport, context),
    ]);
    if (!view.ok) {
      state.status = "error";
      state.errorCode = view.error.code;
      render();
      return;
    }
    state.document = view.data;
    state.history = history.ok ? history.data : null;
    state.selectedRunId = "";
    state.status = "ready";
    state.errorCode = null;
    render();
  }

  async function openRecordedRun(runId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await loadComparisonRun(transport, context, runId);
    state.busy = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: `${say("Could not open the recorded run", "اجرای ثبت‌شده باز نشد")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.document = result.data;
    state.selectedRunId = runId;
    state.notice = {
      kind: "ok",
      message: `${say("Showing recorded run", "در حال نمایش اجرای ثبت‌شده")} ${runId}`,
    };
    render();
  }

  async function doRecord(): Promise<void> {
    if (state.busy) return;
    if (!canRecord) {
      state.notice = {
        kind: "warn",
        message: say("Recording a comparison needs project write access.", "ثبت مقایسه به دسترسی نوشتن روی پروژه نیاز دارد."),
      };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await recordComparison(transport, context, state.groupBy);
    if (!result.ok) {
      state.busy = false;
      state.notice = {
        kind: "error",
        message: `${say("Record failed", "ثبت ناموفق بود")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.document = result.data;
    state.selectedRunId = result.data.run.run_id;
    const history = await loadComparisonHistory(transport, context);
    state.history = history.ok ? history.data : state.history;
    state.busy = false;
    state.notice = {
      kind: "ok",
      message: `${say("Recorded immutable run", "اجرای تغییرناپذیر ثبت شد")} ${result.data.run.run_id}`,
    };
    render();
  }

  function doPreviewChanges(): void {
    if (!state.document) return;
    const runId = state.document.persisted ? state.document.run.run_id : "";
    const sourceProjectId = comparisonSource(state.document.result).project_id;
    if (!runId) {
      state.notice = {
        kind: "warn",
        message: say(
          "Record this comparison first: the merge dialog is guarded against a stale grid.",
          "ابتدا این مقایسه را ثبت کنید؛ گفت‌وگوی ادغام مقابل شبکهٔ کهنه نگهبانی می‌کند.",
        ),
      };
      render();
      return;
    }
    options.onPreviewChanges?.(sourceProjectId, runId);
  }

  function renderSides(): string {
    const document = state.document;
    if (!document) return "";
    const reference = document.result.sources.reference;
    const compared = document.result.sources.compared;
    const provenance = document.result.provenance;
    const identity = document.persisted
      ? `${esc(document.run.created_at ?? provenance.captured_at)} · ${esc(document.run.created_by ?? "")}`
      : `${esc(provenance.captured_at)} · ${say("not recorded", "ثبت‌نشده")}`;
    return `<div class="cp-register-filters" data-comparisons-sides>
        <span data-comparisons-source>${esc(say("Source", "مبدأ"))}: <strong>${esc(reference.name)}</strong> <code>${esc(reference.project_id)}</code> · rev ${reference.revision}</span>
        <span data-comparisons-reflection>${esc(say("Reflection", "بازتاب"))}: <strong>${esc(compared.name)}</strong> <code>${esc(compared.project_id)}</code> · rev ${compared.revision}</span>
        <span data-comparisons-captured>${identity}</span>
        ${provenance.source_moved_after_reflection
          ? `<span class="cp-register-notice" data-comparisons-moved>${esc(say("The source moved after this reflection was created.", "پروژهٔ مبدأ پس از ساخت این بازتاب تغییر کرده است."))}</span>`
          : ""}
      </div>`;
  }

  function renderSummary(): string {
    const document = state.document;
    if (!document) return "";
    const summary = document.result.summary;
    const statuses = state.catalogue?.statuses ?? [];
    const order = statuses.length
      ? statuses.map((status) => status.label)
      : Object.keys(summary.by_status).sort();
    const chips = order
      .filter((label) => (summary.by_status[label] ?? 0) > 0)
      .map((label) => `<li>${esc(label)}: ${summary.by_status[label]}</li>`)
      .join("");
    return `<ul class="cp-comparisons-summary" data-comparisons-summary>
        <li>${esc(say("Rows", "ردیف‌ها"))}: ${summary.rows}</li>
        <li>${esc(say("Changed activities", "فعالیت‌های تغییریافته"))}: ${summary.changed_activities}</li>
        ${chips}
        ${summary.hidden_scheduling_fields
          ? `<li>${esc(say("Scheduling fields recorded but not displayed", "فیلدهای زمان‌بندی ثبت اما نمایش‌داده‌نشده"))}: ${summary.hidden_scheduling_fields}</li>`
          : ""}
        ${summary.incomparable
          ? `<li>${esc(say("Not comparable", "قابل مقایسه نیست"))}: ${summary.incomparable}</li>`
          : ""}
      </ul>`;
  }

  function renderGrid(): string {
    const document = state.document;
    if (!document) return "";
    const lines = comparisonsGridLines(document.result);
    if (!lines.length) {
      return `<div class="cp-calendar-empty" data-comparisons-empty>${esc(
        say("No differences between the source project and this reflection.", "هیچ اختلافی میان پروژهٔ مبدأ و این بازتاب نیست."),
      )}</div>`;
    }
    const showMerge = document.result.groups[0]?.group_by === "activity";
    let lastBand = "";
    const body = lines
      .map((line) => {
        const bandHead = line.band !== lastBand
          ? (() => {
              lastBand = line.band;
              return `<tr data-comparisons-band="${esc(line.band)}"><td colspan="${showMerge ? 6 : 5}">${esc(line.band_label)}</td></tr>`;
            })()
          : "";
        const cells = [
          `<td><code data-comparisons-activity="${esc(line.row.activity_id)}">${esc(line.row.activity_id || line.row.entity_id)}</code></td>`,
          `<td>${esc(line.cell.label || line.row.help_status)}</td>`,
          `<td>${esc(line.cell.value_before_merging)}</td>`,
          `<td>${esc(line.cell.value_after_merging)}</td>`,
          `<td>${esc(line.row.help_status)}</td>`,
        ];
        if (showMerge) cells.push(`<td>${line.merge_selectable ? "✓" : "—"}</td>`);
        return `${bandHead}<tr data-comparisons-row data-status="${esc(line.row.status)}" data-domain="${esc(line.row.domain)}">${cells.join("")}</tr>`;
      })
      .join("");
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-comparisons-table><thead><tr>
        <th>${esc(say("Activity", "فعالیت"))}</th>
        <th>${esc(say("Field", "فیلد"))}</th>
        <th>${esc(say("Value before merging", "مقدار پیش از ادغام"))}</th>
        <th>${esc(say("Value after merging", "مقدار پس از ادغام"))}</th>
        <th>${esc(say("Status", "وضعیت"))}</th>
        ${showMerge ? `<th>${esc(say("Merge", "ادغام"))}</th>` : ""}
      </tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function renderRuns(): string {
    const history = state.history;
    if (!history || !history.runs.length) {
      return `<div class="cp-calendar-empty" data-comparisons-runs-empty>${esc(
        say("No difference run has been recorded for this reflection yet.", "هنوز اجرای مقایسه‌ای برای این بازتاب ثبت نشده است."),
      )}</div>`;
    }
    const document = state.document;
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-comparisons-history><thead><tr>
        <th>${esc(say("Run", "اجرا"))}</th><th>${esc(say("Hash", "هش"))}</th>
        <th>${esc(say("Source rev", "ویرایش مبدأ"))}</th><th>${esc(say("Reflection rev", "ویرایش بازتاب"))}</th>
        <th>${esc(say("Recorded", "ثبت"))}</th><th>${esc(say("By", "کاربر"))}</th><th></th>
      </tr></thead><tbody>${history.runs
        .map(
          (run) => `<tr data-comparisons-run-row data-run-id="${esc(run.run_id)}" data-result-hash="${esc(run.result_hash)}">
            <td><code>${esc(run.run_id)}</code></td>
            <td><code>${esc(run.result_hash.slice(0, 12))}</code></td>
            <td>${run.base_revision ?? "—"}</td>
            <td>${run.target_revision ?? "—"}</td>
            <td>${esc(run.created_at ?? "")}</td>
            <td>${esc(run.created_by ?? "")}</td>
            <td><button type="button" data-comparisons-action="open-run" data-run-id="${esc(run.run_id)}" ${
              document?.run.run_id === run.run_id && document.persisted
                ? `disabled aria-label="${esc(say("Displayed", "در حال نمایش"))}"`
                : ""
            }>${esc(say("Open", "باز کردن"))}</button></td>
          </tr>`,
        )
        .join("")}</tbody></table></div>
      <p class="cp-register-notice">${esc(
        say("A recorded run is immutable: the server refuses PUT, PATCH and DELETE on it, and applying changes belongs to Preview Changes to Project.", "اجرای ثبت‌شده تغییرناپذیر است: کارنامه PUT، PATCH و DELETE را رد می‌کند و اعمال تغییرات به «پیش‌نمایش تغییرات روی پروژه» تعلق دارد."),
      )}</p>`;
  }

  function renderCoverage(): string {
    const document = state.document;
    const catalogue = state.catalogue;
    if (!document || !catalogue) {
      return `<div class="cp-calendar-empty">${esc(say("Coverage is read with the comparison grid.", "پوشش همراه شبکهٔ مقایسه خوانده می‌شود."))}</div>`;
    }
    const notCompared = Object.entries(catalogue.not_compared_domains)
      .map(([domain, reason]) => `<li><strong>${esc(domain)}</strong>: ${esc(reason)}</li>`)
      .join("");
    return `<div class="cp-admin-body" data-comparisons-coverage>
        <p>${esc(say("Compared domains", "دامنه‌های مقایسه‌شده"))}: ${catalogue.compared_domains.map((domain) => `<code>${esc(domain)}</code>`).join(" · ")}</p>
        <ul data-comparisons-not-compared>${notCompared}</ul>
        <p data-comparisons-identity>${esc(document.result.provenance.identity_matching)}</p>
        <p class="cp-register-notice" data-comparisons-apply>${esc(
          `${say("Applying changes is not this window's job:", "اعمال تغییرات کار این پنجره نیست:")}${" "}${catalogue.apply_surface}`,
        )}</p>
      </div>`;
  }

  function renderTabs(): string {
    const tabs: [ComparisonsTab, string, string][] = [
      ["grid", "Comparison", "مقایسه"],
      ["runs", "Recorded Runs", "اجراهای ثبت‌شده"],
      ["coverage", "Coverage", "پوشش"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-comparisons-tab="${key}" aria-selected="${state.tab === key}">${esc(say(en, persian))}</button>`,
      )
      .join("")}</div>`;
  }

  function renderToolbar(): string {
    const document = state.document;
    const groupBy = document?.result.groups[0]?.group_by ?? state.groupBy;
    const persisted = document?.persisted === true;
    return `<div class="cp-register-toolbar">
        <strong>${esc(say("Comparisons", "مقایسه‌ها"))}</strong>
        <label>${esc(say("Group changes by", "گروه‌بندی تغییرات بر اساس"))}<select data-comparisons-group-by>
          <option value="activity" ${groupBy === "activity" ? "selected" : ""}>${esc(say("Activity", "فعالیت"))}</option>
          <option value="subject_area" ${groupBy === "subject_area" ? "selected" : ""}>${esc(say("Subject Area", "حوزهٔ موضوع"))}</option>
        </select></label>
        <button type="button" data-comparisons-action="record" ${canRecord && !state.busy ? "" : "disabled"}>${esc(say("Record comparison", "ثبت مقایسه"))}</button>
        <button type="button" data-comparisons-action="preview-changes" ${persisted ? "" : "disabled"} title="${esc(say(persisted ? "Open line 2's Preview Changes to Project dialog with this run" : "Record this comparison first", persisted ? "گفت‌وگوی «پیش‌نمایش تغییرات روی پروژه» را با همین اجرا باز کنید" : "ابتدا این مقایسه را ثبت کنید"))}">${esc(say("Preview Changes to Project", "پیش‌نمایش تغییرات روی پروژه"))}</button>
        <button type="button" data-comparisons-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button>
      </div>`;
  }

  function render(): void {
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Comparisons", "مقایسه‌ها"))}</strong></div><div class="cp-calendar-empty" role="status">${esc(say("Reading the comparison…", "در حال خواندن مقایسه…"))}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Comparisons", "مقایسه‌ها"))}</strong><div><button type="button" data-comparisons-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button></div></div><div class="cp-calendar-empty" role="alert">${esc(say("The comparison could not be read", "خواندن مقایسه ناموفق بود"))} (${esc(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const body =
      state.tab === "grid"
        ? `${renderSides()}${renderSummary()}${renderGrid()}`
        : state.tab === "runs"
          ? renderRuns()
          : renderCoverage();
    host.innerHTML = `${renderToolbar()}
      ${renderTabs()}
      <div class="cp-admin-body" data-comparisons-body data-comparisons-active-tab="${state.tab}" data-persisted="${state.document?.persisted === true}" data-run-id="${esc(state.document?.run.run_id ?? "")}">${body}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-comparisons-notice data-state="${state.notice.kind}" role="status">${esc(state.notice.message)}</p>` : ""}`;
  }

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-comparisons-tab]")?.dataset
      .comparisonsTab as ComparisonsTab | undefined;
    if (tab) {
      state.tab = tab;
      state.notice = null;
      render();
      return;
    }
    const actionElement = target.closest<HTMLElement>("[data-comparisons-action]");
    const action = actionElement?.dataset.comparisonsAction;
    if (action === "reload") {
      void loadView();
    } else if (action === "record") {
      void doRecord();
    } else if (action === "open-run") {
      const runId = actionElement?.dataset.runId ?? "";
      if (runId) void openRecordedRun(runId);
    } else if (action === "preview-changes") {
      doPreviewChanges();
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLSelectElement;
    if (target.matches("[data-comparisons-group-by]")) {
      state.groupBy = target.value === "subject_area" ? "subject_area" : "activity";
      void loadView();
    }
  });

  void (async () => {
    const catalogue = await loadComparisonsCatalogue(transport, context);
    state.catalogue = catalogue.ok ? catalogue.data : null;
    if (catalogue.ok && catalogue.data.group_by_modes.length === 1) {
      state.groupBy = catalogue.data.group_by_modes[0] ?? state.groupBy;
    }
    await loadView();
  })();
}

/**
 * Open the same window as a modal, the way line 2 opens its merge dialog from the Projects
 * register. The shell owns nothing but the frame: reading, grouping, recording and the link to
 * Preview Changes all stay in :func:`mountWorkspaceComparisonsPage`.
 */
export function mountWorkspaceComparisonsDialog(
  options: ComparisonsPageOptions & { onClosed?: () => void },
): void {
  document.querySelectorAll<HTMLElement>("[data-comparisons-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  // Same shared modal scope as the Global Change register (line 3 audit, owner decision ب):
  // mounted on `document.body`, this window is outside `.cp-p6`, and the register aliases in
  // `apps/web/styles.css` key off this class instead.
  dialog.className = "cp-desktop-dialog cp-comparisons-dialog cp-modal-register";
  dialog.dataset.comparisonsDialog = "";
  const body = document.createElement("div");
  body.dataset.comparisonsHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(
    options.locale as never,
    "Close",
    "بستن",
  );
  footer.innerHTML = `<button type="button" data-comparisons-action="close-dialog">${esc(closeLabel)}</button>`;
  dialog.append(body, footer);
  document.body.append(dialog);

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-comparisons-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceComparisonsPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
