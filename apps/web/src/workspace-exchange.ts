import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { exportFilename, sha256Hex } from "./workspace-activity-export.js";

/**
 * Project exchange client: CSV datasets and the complete XLSX workbook.
 *
 * Exports are read-only snapshots of the authoritative activity, resource and
 * risk facts. Imports are validated on the server first, and only a valid
 * preview can be applied. The workbook routes carry every supported dataset in
 * one file, so the whole project moves through the same importer the CSV
 * datasets use; nothing here assembles spreadsheet content in the browser.
 */

export const EXCHANGE_API_VERSION = "p6-exchange-api.v1";
export const WORKBOOK_SCHEMA_VERSION = "p6-exchange-workbook.v1";

export type ExchangeTab = "export" | "import" | "history";

export type ExchangeDataset = {
  dataset: string;
  columns: string[];
  importable: boolean;
};

export type ExchangeCatalogue = {
  datasets: ExchangeDataset[];
  maxImportChars: number;
};

export type ExchangeExport = {
  dataset: string;
  columns: string[];
  rows: Record<string, unknown>[];
  rowCount: number;
  content: string;
  projectRevision: number;
  generatedAt: string;
};

export type ExchangeRowError = {
  row: number;
  field: string;
  code: string;
  sheet?: string;
};

export type ExchangeImportResult = {
  dataset: string;
  columns: string[];
  rowCount: number;
  accepted: number;
  rejected: number;
  valid: boolean;
  errors: ExchangeRowError[];
  rows: Record<string, unknown>[];
  created: string[];
  runId: string | null;
  replayed: boolean;
};

export type ExchangeImportRun = {
  runId: string;
  dataset: string;
  mode: string;
  rowCount: number;
  accepted: number;
  rejected: number;
  occurredAt: string;
  actorId: string;
  idempotencyKey: string | null;
};

export type ExchangeWorkbookSheet = {
  sheet: string;
  dataset: string;
  columns: string[];
  rowCount: number;
  accepted: number;
  rejected: number;
  importable: boolean;
  valid: boolean;
  errors: ExchangeRowError[];
  unknownColumns: string[];
  missingColumns: string[];
  reason: string | null;
};

export type ExchangeStagingStage = {
  stage: string;
  status: string;
  counters: { key: string; value: number }[];
};

export type ExchangeWorkbookCheck = {
  schemaVersion: string;
  sheets: string[];
  datasets: ExchangeWorkbookSheet[];
  rowCount: number;
  accepted: number;
  rejected: number;
  valid: boolean;
  errors: ExchangeRowError[];
  warnings: string[];
  conflicts: Record<string, unknown>[];
  staging: Record<string, unknown> | null;
  stages: ExchangeStagingStage[];
  created: Record<string, string[]>;
  createdCount: number;
  atomic: boolean | null;
  rolledBack: boolean | null;
  runId: string | null;
  replayed: boolean;
};

export type ExchangeWorkbookDownload = {
  filename: string;
  byteSize: number;
  sha256: string | null;
  blob: Blob;
};

export type ExchangePageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  canWrite: boolean;
};

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.request.invalid",
      available_actions: [],
    },
  };
}

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value;
}

function integer(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(code);
  }
  return value;
}

function exchangePath(context: ProjectContext, suffix: string): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/exchange${suffix}`;
}

function stringList(value: unknown, code: string): string[] {
  if (!Array.isArray(value)) throw new Error(code);
  return value.map((item) => requiredText(item, code));
}

export function parseCatalogue(value: unknown): ExchangeCatalogue {
  if (!isRecord(value) || value.contract_version !== EXCHANGE_API_VERSION) {
    throw new Error("INVALID_EXCHANGE_CATALOGUE");
  }
  if (!Array.isArray(value.datasets)) throw new Error("INVALID_EXCHANGE_CATALOGUE");
  const datasets: ExchangeDataset[] = value.datasets.map((entry) => {
    if (!isRecord(entry) || typeof entry.importable !== "boolean") {
      throw new Error("INVALID_EXCHANGE_CATALOGUE");
    }
    return {
      dataset: requiredText(entry.dataset, "INVALID_EXCHANGE_CATALOGUE"),
      columns: stringList(entry.columns, "INVALID_EXCHANGE_CATALOGUE"),
      importable: entry.importable,
    };
  });
  if (new Set(datasets.map((entry) => entry.dataset)).size !== datasets.length) {
    throw new Error("INVALID_EXCHANGE_CATALOGUE");
  }
  return {
    datasets,
    maxImportChars: integer(value.max_import_chars, "INVALID_EXCHANGE_CATALOGUE"),
  };
}

export function parseExport(value: unknown): ExchangeExport {
  if (!isRecord(value) || value.contract_version !== EXCHANGE_API_VERSION) {
    throw new Error("INVALID_EXCHANGE_EXPORT");
  }
  if (!Array.isArray(value.rows)) throw new Error("INVALID_EXCHANGE_EXPORT");
  const rows = value.rows.map((row) => {
    if (!isRecord(row)) throw new Error("INVALID_EXCHANGE_EXPORT");
    return row;
  });
  const rowCount = integer(value.row_count, "INVALID_EXCHANGE_EXPORT");
  if (rowCount < rows.length) throw new Error("INVALID_EXCHANGE_EXPORT");
  return {
    dataset: requiredText(value.dataset, "INVALID_EXCHANGE_EXPORT"),
    columns: stringList(value.columns, "INVALID_EXCHANGE_EXPORT"),
    rows,
    rowCount,
    content: requiredText(value.content, "INVALID_EXCHANGE_EXPORT"),
    projectRevision: integer(value.project_revision, "INVALID_EXCHANGE_EXPORT"),
    generatedAt: requiredText(value.generated_at, "INVALID_EXCHANGE_EXPORT"),
  };
}

export function parseImportResult(value: unknown): ExchangeImportResult {
  if (!isRecord(value) || value.contract_version !== EXCHANGE_API_VERSION) {
    throw new Error("INVALID_EXCHANGE_IMPORT");
  }
  if (typeof value.valid !== "boolean" || !Array.isArray(value.errors)) {
    throw new Error("INVALID_EXCHANGE_IMPORT");
  }
  const errors: ExchangeRowError[] = value.errors.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_EXCHANGE_IMPORT");
    return {
      row: integer(entry.row, "INVALID_EXCHANGE_IMPORT"),
      field: requiredText(entry.field, "INVALID_EXCHANGE_IMPORT"),
      code: requiredText(entry.code, "INVALID_EXCHANGE_IMPORT"),
    };
  });
  const rows = Array.isArray(value.rows)
    ? value.rows.map((row) => {
        if (!isRecord(row)) throw new Error("INVALID_EXCHANGE_IMPORT");
        return row;
      })
    : [];
  const created = Array.isArray(value.created)
    ? stringList(value.created, "INVALID_EXCHANGE_IMPORT")
    : [];
  return {
    dataset: requiredText(value.dataset, "INVALID_EXCHANGE_IMPORT"),
    columns: stringList(value.columns, "INVALID_EXCHANGE_IMPORT"),
    rowCount: integer(value.row_count, "INVALID_EXCHANGE_IMPORT"),
    accepted: integer(value.accepted, "INVALID_EXCHANGE_IMPORT"),
    rejected: integer(value.rejected, "INVALID_EXCHANGE_IMPORT"),
    valid: value.valid,
    errors,
    rows,
    created,
    runId: typeof value.run_id === "string" ? value.run_id : null,
    replayed: value.replayed === true,
  };
}

export function parseImportRuns(value: unknown): ExchangeImportRun[] {
  if (!isRecord(value) || value.contract_version !== EXCHANGE_API_VERSION) {
    throw new Error("INVALID_EXCHANGE_RUNS");
  }
  if (!Array.isArray(value.runs)) throw new Error("INVALID_EXCHANGE_RUNS");
  return value.runs.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_EXCHANGE_RUNS");
    return {
      runId: requiredText(entry.run_id, "INVALID_EXCHANGE_RUNS"),
      dataset: requiredText(entry.dataset, "INVALID_EXCHANGE_RUNS"),
      mode: requiredText(entry.mode, "INVALID_EXCHANGE_RUNS"),
      rowCount: integer(entry.row_count, "INVALID_EXCHANGE_RUNS"),
      accepted: integer(entry.accepted, "INVALID_EXCHANGE_RUNS"),
      rejected: integer(entry.rejected, "INVALID_EXCHANGE_RUNS"),
      occurredAt: requiredText(entry.occurred_at, "INVALID_EXCHANGE_RUNS"),
      actorId: requiredText(entry.actor_id, "INVALID_EXCHANGE_RUNS"),
      idempotencyKey:
        typeof entry.idempotency_key === "string" ? entry.idempotency_key : null,
    };
  });
}

export async function loadCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ExchangeCatalogue>> {
  const result = await transport.get<unknown>(exchangePath(context, "/datasets"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCatalogue(result.data) };
  } catch {
    return localError("INVALID_EXCHANGE_CATALOGUE");
  }
}

export async function exportDataset(
  transport: ApiTransport,
  context: ProjectContext,
  dataset: string,
): Promise<ApiResult<ExchangeExport>> {
  const result = await transport.get<unknown>(
    `${exchangePath(context, "/export")}?dataset=${encodeURIComponent(dataset)}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExport(result.data) };
  } catch {
    return localError("INVALID_EXCHANGE_EXPORT");
  }
}

export async function previewImport(
  transport: ApiTransport,
  context: ProjectContext,
  dataset: string,
  content: string,
): Promise<ApiResult<ExchangeImportResult>> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    exchangePath(context, "/import/preview"),
    { dataset, content },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseImportResult(result.data) };
  } catch {
    return localError("INVALID_EXCHANGE_IMPORT");
  }
}

export async function applyImport(
  transport: ApiTransport,
  context: ProjectContext,
  dataset: string,
  content: string,
  idempotencyKey: string,
): Promise<ApiResult<ExchangeImportResult>> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    exchangePath(context, "/import"),
    { dataset, content, idempotency_key: idempotencyKey },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseImportResult(result.data) };
  } catch {
    return localError("INVALID_EXCHANGE_IMPORT");
  }
}

export async function loadImportRuns(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ExchangeImportRun[]>> {
  const result = await transport.get<unknown>(exchangePath(context, "/imports"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseImportRuns(result.data) };
  } catch {
    return localError("INVALID_EXCHANGE_RUNS");
  }
}

export const STAGING_STAGES = [
  "upload",
  "mapping",
  "validation",
  "conflict_detection",
  "preview",
  "commit",
  "results",
] as const;

/**
 * Turn a staging session into the seven stages the operator is shown.
 *
 * A stage is only reported as completed when the server returned a result for
 * it, and the numbers are the counters that run produced, never a restatement
 * of the workbook's own totals.
 */
export function parseStagingStages(value: unknown): ExchangeStagingStage[] {
  if (!isRecord(value)) return [];
  const current = typeof value.current_stage === "string" ? value.current_stage : "";
  const sessionStatus = typeof value.status === "string" ? value.status : "";
  const terminal =
    sessionStatus === "blocked" ||
    sessionStatus === "failed" ||
    sessionStatus === "rolled_back";
  return STAGING_STAGES.map((stage) => {
    const result = isRecord(value[stage]) ? (value[stage] as Record<string, unknown>) : null;
    let status = result ? "completed" : stage === current ? "in_progress" : "pending";
    // The workflow stops on the stage that refused the batch, so that stage — and
    // only that stage — carries the session's terminal state into its own row.
    if (result && stage === current && terminal) status = sessionStatus;
    if (result && result.rolled_back === true) status = "rolled_back";
    const counters = Object.entries(result ?? {})
      .filter(([, entry]) => typeof entry === "number")
      .map(([key, entry]) => ({ key, value: entry as number }));
    return { stage, status, counters };
  });
}

function workbookErrors(value: readonly unknown[]): ExchangeRowError[] {
  return value.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_EXCHANGE_WORKBOOK");
    const error: ExchangeRowError = {
      row: integer(entry.row, "INVALID_EXCHANGE_WORKBOOK"),
      field: requiredText(entry.field, "INVALID_EXCHANGE_WORKBOOK"),
      code: requiredText(entry.code, "INVALID_EXCHANGE_WORKBOOK"),
    };
    if (typeof entry.sheet === "string") error.sheet = entry.sheet;
    return error;
  });
}

export function parseWorkbookCheck(value: unknown): ExchangeWorkbookCheck {
  if (!isRecord(value) || value.contract_version !== EXCHANGE_API_VERSION) {
    throw new Error("INVALID_EXCHANGE_WORKBOOK");
  }
  if (value.kind !== "workbook" || value.schema_version !== WORKBOOK_SCHEMA_VERSION) {
    throw new Error("UNSUPPORTED_EXCHANGE_WORKBOOK");
  }
  if (!Array.isArray(value.datasets) || !Array.isArray(value.sheets)) {
    throw new Error("INVALID_EXCHANGE_WORKBOOK");
  }
  const datasets: ExchangeWorkbookSheet[] = value.datasets.map((entry) => {
    if (!isRecord(entry) || typeof entry.importable !== "boolean") {
      throw new Error("INVALID_EXCHANGE_WORKBOOK");
    }
    return {
      sheet: requiredText(entry.sheet, "INVALID_EXCHANGE_WORKBOOK"),
      dataset: requiredText(entry.dataset, "INVALID_EXCHANGE_WORKBOOK"),
      columns: stringList(entry.columns, "INVALID_EXCHANGE_WORKBOOK"),
      rowCount: integer(entry.row_count, "INVALID_EXCHANGE_WORKBOOK"),
      accepted: integer(entry.accepted, "INVALID_EXCHANGE_WORKBOOK"),
      rejected: integer(entry.rejected, "INVALID_EXCHANGE_WORKBOOK"),
      importable: entry.importable,
      valid: entry.valid === true,
      errors: workbookErrors(Array.isArray(entry.errors) ? entry.errors : []),
      unknownColumns: Array.isArray(entry.unknown_columns)
        ? stringList(entry.unknown_columns, "INVALID_EXCHANGE_WORKBOOK")
        : [],
      missingColumns: Array.isArray(entry.missing_columns)
        ? stringList(entry.missing_columns, "INVALID_EXCHANGE_WORKBOOK")
        : [],
      reason: typeof entry.reason === "string" ? entry.reason : null,
    };
  });
  const created: Record<string, string[]> = {};
  if (isRecord(value.created)) {
    for (const [dataset, ids] of Object.entries(value.created)) {
      created[dataset] = stringList(ids, "INVALID_EXCHANGE_WORKBOOK");
    }
  }
  const staging = isRecord(value.staging) ? value.staging : null;
  return {
    schemaVersion: requiredText(value.schema_version, "INVALID_EXCHANGE_WORKBOOK"),
    sheets: stringList(value.sheets, "INVALID_EXCHANGE_WORKBOOK"),
    datasets,
    rowCount: integer(value.row_count, "INVALID_EXCHANGE_WORKBOOK"),
    accepted: integer(value.accepted, "INVALID_EXCHANGE_WORKBOOK"),
    rejected: integer(value.rejected, "INVALID_EXCHANGE_WORKBOOK"),
    valid: value.valid === true,
    errors: workbookErrors(Array.isArray(value.errors) ? value.errors : []),
    warnings: Array.isArray(value.warnings)
      ? value.warnings.map((warning) => requiredText(warning, "INVALID_EXCHANGE_WORKBOOK"))
      : [],
    conflicts: Array.isArray(value.conflicts) ? value.conflicts.filter(isRecord) : [],
    staging,
    stages: parseStagingStages(staging),
    created,
    createdCount: isRecord(value.created)
      ? integer(value.created_count, "INVALID_EXCHANGE_WORKBOOK")
      : 0,
    atomic: typeof value.atomic === "boolean" ? value.atomic : null,
    rolledBack: typeof value.rolled_back === "boolean" ? value.rolled_back : null,
    runId: typeof value.run_id === "string" ? value.run_id : null,
    replayed: value.replayed === true,
  };
}

/** Encode upload bytes the way the workbook route expects to receive them. */
export function encodeWorkbookBase64(bytes: Uint8Array): string {
  const b64 = (globalThis as { btoa?: (input: string) => string }).btoa;
  if (!b64) throw new Error("EXCHANGE_BASE64_UNSUPPORTED");
  const step = 0x8000;
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += step) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + step));
  }
  return b64(binary);
}

export async function previewWorkbook(
  transport: ApiTransport,
  context: ProjectContext,
  content: string,
  wbsRootPolicy: string,
): Promise<ApiResult<ExchangeWorkbookCheck>> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    exchangePath(context, "/workbook/preview"),
    { content, wbs_root_policy: wbsRootPolicy },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseWorkbookCheck(result.data) };
  } catch (error) {
    return workbookFailure(error);
  }
}

export async function applyWorkbook(
  transport: ApiTransport,
  context: ProjectContext,
  content: string,
  idempotencyKey: string,
  wbsRootPolicy: string,
): Promise<ApiResult<ExchangeWorkbookCheck>> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    exchangePath(context, "/workbook"),
    { content, idempotency_key: idempotencyKey, wbs_root_policy: wbsRootPolicy },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseWorkbookCheck(result.data) };
  } catch (error) {
    return workbookFailure(error);
  }
}

/**
 * Download the whole-project workbook, verified against the server digest.
 *
 * The bytes come from the authoritative exporter over persisted data; an empty
 * or re-encoded body is refused rather than offered to the operator.
 */
export async function downloadProjectWorkbook(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ExchangeWorkbookDownload>> {
  if (typeof transport.download !== "function") {
    return localError("TRANSPORT_DOWNLOAD_UNSUPPORTED");
  }
  const result = await transport.download(exchangePath(context, "/workbook"), context);
  if (!result.ok) return result;
  const bytes = await result.data.blob.arrayBuffer();
  if (!bytes.byteLength) return localError("EXCHANGE_WORKBOOK_EMPTY");
  const actual = await sha256Hex(bytes);
  const declared = result.data.contentSha256.trim().toLowerCase();
  if (declared && actual && declared !== actual) {
    return localError("EXCHANGE_WORKBOOK_DIGEST_MISMATCH");
  }
  return {
    ok: true,
    data: {
      filename: exportFilename(
        result.data.contentDisposition,
        `${context.project_id}-exchange.xlsx`,
      ),
      byteSize: bytes.byteLength,
      sha256: actual ?? (declared || null),
      blob: result.data.blob,
    },
  };
}

function workbookFailure(error: unknown): ApiResult<never> {
  return localError(error instanceof Error ? error.message : "INVALID_EXCHANGE_WORKBOOK");
}

export function mountWorkspaceExchangePage(
  host: HTMLElement,
  options: ExchangePageOptions,
): void {
  const { transport, context, locale, canWrite } = options;
  const say = (en: string, fa: string) => text(locale, en, fa);

  const state: {
    status: "loading" | "ready" | "error";
    tab: ExchangeTab;
    catalogue: ExchangeCatalogue | null;
    exportDataset: string;
    exported: ExchangeExport | null;
    exporting: boolean;
    importDataset: string;
    content: string;
    preview: ExchangeImportResult | null;
    applying: boolean;
    runs: ExchangeImportRun[];
    busy: boolean;
    workbookName: string;
    workbookContent: string;
    workbookPreview: ExchangeWorkbookCheck | null;
    workbookApplied: ExchangeWorkbookCheck | null;
    workbookBusy: boolean;
    wbsRootPolicy: string;
    workbookDownload: ExchangeWorkbookDownload | null;
    errorCode: string | null;
    notice: { kind: "ok" | "warn" | "error"; message: string } | null;
  } = {
    status: "loading",
    tab: "export",
    catalogue: null,
    exportDataset: "resources",
    exported: null,
    exporting: false,
    importDataset: "resources",
    content: "",
    preview: null,
    applying: false,
    runs: [],
    busy: false,
    workbookName: "",
    workbookContent: "",
    workbookPreview: null,
    workbookApplied: null,
    workbookBusy: false,
    wbsRootPolicy: "reject",
    workbookDownload: null,
    errorCode: null,
    notice: null,
  };
  let idempotencyKey = "";
  let downloadUrl: string | null = null;

  function importableDatasets(): ExchangeDataset[] {
    return (state.catalogue?.datasets ?? []).filter((entry) => entry.importable);
  }

  async function loadAll(): Promise<void> {
    state.status = "loading";
    render();
    const catalogue = await loadCatalogue(transport, context);
    if (!catalogue.ok) {
      state.status = "error";
      state.errorCode = catalogue.error.code;
      render();
      return;
    }
    state.catalogue = catalogue.data;
    if (!state.catalogue.datasets.some((entry) => entry.dataset === state.exportDataset)) {
      state.exportDataset = state.catalogue.datasets[0]?.dataset ?? "";
    }
    const importable = importableDatasets();
    if (!importable.some((entry) => entry.dataset === state.importDataset)) {
      state.importDataset = importable[0]?.dataset ?? "";
    }
    const runs = await loadImportRuns(transport, context);
    state.runs = runs.ok ? runs.data : [];
    state.status = "ready";
    state.errorCode = null;
    render();
  }

  async function doExport(): Promise<void> {
    if (!state.exportDataset || state.exporting) return;
    state.exporting = true;
    state.notice = null;
    render();
    const result = await exportDataset(transport, context, state.exportDataset);
    state.exporting = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: `${say("Export failed", "خروجی ناموفق بود")} (${result.error.code})`,
      };
    } else {
      state.exported = result.data;
      state.notice = {
        kind: "ok",
        message: `${result.data.rowCount} ${say("rows exported", "ردیف صادر شد")}`,
      };
    }
    render();
  }

  async function doValidate(): Promise<void> {
    if (!state.importDataset || state.busy) return;
    if (!state.content.trim()) {
      state.notice = {
        kind: "warn",
        message: say("Paste or choose a CSV file first.", "ابتدا فایل CSV را جای‌گذاری یا انتخاب کنید."),
      };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await previewImport(
      transport,
      context,
      state.importDataset,
      state.content,
    );
    state.busy = false;
    if (!result.ok) {
      state.preview = null;
      state.notice = {
        kind: "error",
        message: `${say("Validation failed", "اعتبارسنجی ناموفق بود")} (${result.error.code})`,
      };
    } else {
      state.preview = result.data;
      idempotencyKey = newIdempotencyKey();
      state.notice = {
        kind: result.data.valid ? "ok" : "warn",
        message: result.data.valid
          ? say("File is valid and ready to import.", "فایل معتبر و آمادهٔ ورود است.")
          : say("The file has errors; fix them before importing.", "فایل خطا دارد؛ پیش از ورود آن را اصلاح کنید."),
      };
    }
    render();
  }

  async function doApply(): Promise<void> {
    if (!state.preview?.valid || state.applying) return;
    if (!canWrite) {
      state.notice = {
        kind: "error",
        message: say(
          "Your role cannot import data.",
          "نقش شما اجازهٔ ورود داده را ندارد.",
        ),
      };
      render();
      return;
    }
    state.applying = true;
    render();
    const result = await applyImport(
      transport,
      context,
      state.importDataset,
      state.content,
      idempotencyKey,
    );
    state.applying = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: `${say("Import failed", "ورود ناموفق بود")} (${result.error.code})`,
      };
    } else {
      state.preview = result.data;
      state.notice = {
        kind: result.data.valid ? "ok" : "error",
        message: result.data.valid
          ? `${result.data.replayed ? say("Replayed import", "ورود بازپخش‌شده") : say("Imported", "وارد شد")} ${result.data.created.length} ${say("resources", "منبع")}`
          : say("The server rejected the file.", "سرور فایل را رد کرد."),
      };
      if (result.data.valid) {
        const runs = await loadImportRuns(transport, context);
        if (runs.ok) state.runs = runs.data;
      }
    }
    render();
  }

  function newIdempotencyKey(): string {
    const cryptoObject = (globalThis as { crypto?: Crypto }).crypto;
    if (cryptoObject?.randomUUID) return cryptoObject.randomUUID();
    return `exchange-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  }

  async function doWorkbookExport(): Promise<void> {
    if (state.workbookBusy) return;
    state.workbookBusy = true;
    state.notice = null;
    render();
    const result = await downloadProjectWorkbook(transport, context);
    state.workbookBusy = false;
    if (!result.ok) {
      state.workbookDownload = null;
      state.notice = {
        kind: "error",
        message: `${say("Workbook export failed", "خروجی دفترچهٔ کاری ناموفق بود")} (${result.error.code})`,
      };
    } else {
      state.workbookDownload = result.data;
      state.notice = {
        kind: "ok",
        message: `${say("Workbook exported", "دفترچهٔ کاری صادر شد")}: ${result.data.byteSize} ${say("bytes", "بایت")}${
          result.data.sha256 ? ` · sha256 ${result.data.sha256.slice(0, 12)}…` : ""
        }`,
      };
    }
    render();
  }

  function saveWorkbookFile(): void {
    const workbook = state.workbookDownload;
    if (!workbook || typeof document === "undefined") return;
    const url = URL.createObjectURL(workbook.blob);
    try {
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = workbook.filename;
      anchor.rel = "noopener";
      host.appendChild(anchor);
      anchor.click();
      anchor.remove();
    } finally {
      setTimeout(() => URL.revokeObjectURL(url), 0);
    }
  }

  async function doWorkbookValidate(): Promise<void> {
    if (state.workbookBusy) return;
    if (!state.workbookContent) {
      state.notice = {
        kind: "warn",
        message: say("Choose an .xlsx workbook first.", "ابتدا یک فایل xlsx انتخاب کنید."),
      };
      render();
      return;
    }
    state.workbookBusy = true;
    state.notice = null;
    render();
    const result = await previewWorkbook(
      transport,
      context,
      state.workbookContent,
      state.wbsRootPolicy,
    );
    state.workbookBusy = false;
    if (!result.ok) {
      state.workbookPreview = null;
      state.notice = {
        kind: "error",
        message: `${say("Workbook validation failed", "اعتبارسنجی دفترچه ناموفق بود")} (${result.error.code})`,
      };
    } else {
      state.workbookPreview = result.data;
      state.workbookApplied = null;
      idempotencyKey = newIdempotencyKey();
      state.notice = {
        kind: result.data.valid ? "ok" : "warn",
        message: result.data.valid
          ? say("Workbook is valid and ready to import.", "دفترچه معتبر و آمادهٔ ورود است.")
          : say(
              "The workbook has refusals; the whole file is rejected until they are fixed.",
              "دفترچه موارد رد دارد؛ تا اصلاح نشود کل فایل رد می‌شود.",
            ),
      };
    }
    render();
  }

  async function doWorkbookApply(): Promise<void> {
    if (!state.workbookPreview?.valid || state.workbookBusy) return;
    if (!canWrite) {
      state.notice = {
        kind: "error",
        message: say("Your role cannot import data.", "نقش شما اجازهٔ ورود داده را ندارد."),
      };
      render();
      return;
    }
    state.workbookBusy = true;
    render();
    const result = await applyWorkbook(
      transport,
      context,
      state.workbookContent,
      idempotencyKey,
      state.wbsRootPolicy,
    );
    state.workbookBusy = false;
    if (!result.ok) {
      state.notice = {
        kind: "error",
        message: `${say("Workbook import failed", "ورود دفترچه ناموفق بود")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.workbookApplied = result.data;
    state.workbookPreview = result.data;
    const written = result.data.createdCount;
    state.notice = {
      kind: result.data.valid ? "ok" : "error",
      message: result.data.valid
        ? `${result.data.replayed ? say("Replayed import", "ورود بازپخش‌شده") : say("Imported", "وارد شد")}: ${written} ${say("records", "رکورد")}`
        : result.data.rolledBack
          ? say(
              "The batch failed and was rolled back; nothing was changed.",
              "پرداخت ناموفق بود و بازگردانی شد؛ هیچ داده‌ای تغییر نکرد.",
            )
          : say("The server refused the workbook.", "سرور دفترچه را رد کرد."),
    };
    const runs = await loadImportRuns(transport, context);
    if (runs.ok) state.runs = runs.data;
    render();
  }

  function renderTabs(): string {
    const tabs: { key: ExchangeTab; en: string; fa: string }[] = [
      { key: "export", en: "Export", fa: "خروجی" },
      { key: "import", en: "Import", fa: "ورود" },
      { key: "history", en: "Import history", fa: "تاریخچهٔ ورود" },
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        (tab) =>
          `<button type="button" role="tab" data-exchange-tab="${tab.key}" aria-selected="${state.tab === tab.key}" class="${state.tab === tab.key ? "is-active" : ""}">${escapeHtml(say(tab.en, tab.fa))}</button>`,
      )
      .join("")}</div>`;
  }

  function renderExport(): string {
    const options = (state.catalogue?.datasets ?? [])
      .map(
        (entry) =>
          `<option value="${escapeHtml(entry.dataset)}" ${state.exportDataset === entry.dataset ? "selected" : ""}>${escapeHtml(entry.dataset)}</option>`,
      )
      .join("");
    const meta = state.exported
      ? `<p class="cp-register-notice" data-exchange-export-meta>${escapeHtml(say("Rows", "ردیف"))}: <strong>${state.exported.rowCount}</strong> · ${escapeHtml(say("project revision", "نسخهٔ پروژه"))} ${state.exported.projectRevision} · ${escapeHtml(state.exported.generatedAt)}</p>
        <div class="cp-table-scroll"><table class="cp-register-table" data-exchange-export-table><thead><tr>${state.exported.columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead><tbody>${state.exported.rows
          .map(
            (row) =>
              `<tr>${state.exported!.columns.map((column) => `<td>${escapeHtml(row[column] === null || row[column] === undefined ? "" : String(row[column]))}</td>`).join("")}</tr>`,
          )
          .join("")}</tbody></table></div>`
      : `<div class="cp-calendar-empty">${escapeHtml(say("Choose a dataset and export it to preview the CSV rows.", "یک مجموعه داده انتخاب و برای پیش‌نمایش ردیف‌های CSV آن را صادر کنید."))}</div>`;
    return `<div class="cp-register-filters"><label>${escapeHtml(say("Dataset", "مجموعه داده"))}<select name="exchange-dataset" data-exchange-dataset>${options}</select></label>
      <button type="button" data-exchange-action="export" ${state.exporting ? "disabled" : ""}>${escapeHtml(say("Export CSV", "خروجی CSV"))}</button>
      ${state.exported ? `<button type="button" data-exchange-action="download">${escapeHtml(say("Download", "بارگیری"))}</button>` : ""}</div>
      <div class="cp-register-filters" data-exchange-workbook-export>
      <button type="button" data-exchange-action="workbook-export" ${state.workbookBusy ? "disabled" : ""}>${escapeHtml(say("Export complete workbook (XLSX)", "خروجی کامل دفترچه (XLSX)"))}</button>
      ${state.workbookDownload ? `<button type="button" data-exchange-action="workbook-download">${escapeHtml(say("Save workbook", "ذخیرهٔ دفترچه"))}</button>` : ""}
      <p class="cp-register-notice" data-exchange-workbook-meta>${escapeHtml(
        state.workbookDownload
          ? `${state.workbookDownload.filename} · ${state.workbookDownload.byteSize} ${say("bytes", "بایت")}${
              state.workbookDownload.sha256 ? ` · sha256 ${state.workbookDownload.sha256}` : ""
            }`
          : say(
              "One file with every supported sheet, written from persisted data. The manifest sheet lists the sheets, fields, row counts and anything the file cannot carry.",
              "یک فایل با همهٔ شیت‌های پشتیبانی‌شده، نوشته‌شده از دادهٔ ماندگار. شیت manifest شمار شیت‌ها، فیلدها، ردیف‌ها و هر آنچه فایل نمی‌تواند حمل کند فهرست می‌کند.",
            ),
      )}</p></div>
      ${meta}`;
  }

  function renderImport(): string {
    const options = importableDatasets()
      .map(
        (entry) =>
          `<option value="${escapeHtml(entry.dataset)}" ${state.importDataset === entry.dataset ? "selected" : ""}>${escapeHtml(entry.dataset)}</option>`,
      )
      .join("");
    const disabled = canWrite ? "" : "disabled";
    const errors = state.preview?.errors ?? [];
    const summary = state.preview
      ? `<p class="cp-register-notice" data-exchange-import-summary data-valid="${state.preview.valid}" data-accepted="${state.preview.accepted}" data-rejected="${state.preview.rejected}">${escapeHtml(say("Rows", "ردیف"))}: ${state.preview.rowCount} · ${escapeHtml(say("accepted", "پذیرفته"))}: ${state.preview.accepted} · ${escapeHtml(say("rejected", "رد"))}: ${state.preview.rejected}</p>
        ${
          errors.length
            ? `<div class="cp-table-scroll"><table class="cp-register-table" data-exchange-errors><thead><tr><th>${escapeHtml(say("Row", "ردیف"))}</th><th>${escapeHtml(say("Field", "فیلد"))}</th><th>${escapeHtml(say("Code", "کد"))}</th></tr></thead><tbody>${errors
                .map(
                  (error) =>
                    `<tr data-exchange-error-row data-row="${error.row}" data-field="${escapeHtml(error.field)}" data-code="${escapeHtml(error.code)}"><td>${error.row}</td><td>${escapeHtml(error.field)}</td><td><code>${escapeHtml(error.code)}</code></td></tr>`,
                )
                .join("")}</tbody></table></div>`
            : ""
        }
        ${
          state.preview.created.length
            ? `<p class="cp-register-notice" data-exchange-created>${escapeHtml(say("Created", "ایجاد شد"))}: ${state.preview.created.map((id) => escapeHtml(id)).join(", ")}</p>`
            : ""
        }`
      : "";
    return `<div class="cp-register-filters"><label>${escapeHtml(say("Import dataset", "مجموعه دادهٔ ورود"))}<select name="exchange-import-dataset" data-exchange-import-dataset ${disabled}>${options}</select></label>
      <label>${escapeHtml(say("CSV file", "فایل CSV"))}<input type="file" accept=".csv,text/csv" data-exchange-file ${disabled}></label></div>
      <label class="cp-report-field">${escapeHtml(say("CSV content", "محتوای CSV"))}<textarea name="exchange-content" data-exchange-content rows="6" ${disabled} placeholder="resource_id,name,...">${escapeHtml(state.content)}</textarea></label>
      <div class="cp-calendar-panel-actions">
        <button type="button" data-exchange-action="validate" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Validate file", "اعتبارسنجی فایل"))}</button>
        <button type="button" data-exchange-action="apply" ${state.preview?.valid && canWrite && !state.applying ? "" : "disabled"}>${escapeHtml(say("Apply import", "اعمال ورود"))}</button>
      </div>
      ${summary}
      ${renderWorkbookImport()}`;
  }

  const STAGE_LABELS: Record<string, [string, string]> = {
    upload: ["Upload", "بارگذاری"],
    mapping: ["Mapping", "نگاشت"],
    validation: ["Validation", "اعتبارسنجی"],
    conflict_detection: ["Conflict detection", "تشخیص تضاد"],
    preview: ["Preview", "پیش‌نمایش"],
    commit: ["Commit", "ثبت"],
    results: ["Results", "نتایج"],
  };

  function renderWorkbookImport(): string {
    const disabled = canWrite ? "" : "disabled";
    const check = state.workbookApplied ?? state.workbookPreview;
    const sheets = check
      ? `<div class="cp-table-scroll"><table class="cp-register-table" data-exchange-workbook-sheets><thead><tr><th>${escapeHtml(say("Sheet", "شیت"))}</th><th>${escapeHtml(say("Rows", "ردیف"))}</th><th>${escapeHtml(say("Accepted", "پذیرفته"))}</th><th>${escapeHtml(say("Rejected", "رد"))}</th><th>${escapeHtml(say("Importable", "قابل ورود"))}</th><th>${escapeHtml(say("Note", "یادداشت"))}</th></tr></thead><tbody>${check.datasets
          .map(
            (entry) =>
              `<tr data-exchange-workbook-sheet="${escapeHtml(entry.sheet)}" data-importable="${entry.importable}" data-rows="${entry.rowCount}"><td><code>${escapeHtml(entry.sheet)}</code></td><td>${entry.rowCount}</td><td>${entry.accepted}</td><td>${entry.rejected}</td><td>${entry.importable ? say("yes", "بله") : say("no", "خیر")}</td><td>${escapeHtml(
                [
                  entry.reason,
                  entry.unknownColumns.length
                    ? `${say("unknown", "ناشناخته")}: ${entry.unknownColumns.join(", ")}`
                    : "",
                  entry.missingColumns.length
                    ? `${say("missing", "غایب")}: ${entry.missingColumns.join(", ")}`
                    : "",
                ]
                  .filter(Boolean)
                  .join(" · "),
              )}</td></tr>`,
          )
          .join("")}</tbody></table></div>`
      : "";
    const errors = check?.errors.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table" data-exchange-workbook-errors><thead><tr><th>${escapeHtml(say("Sheet", "شیت"))}</th><th>${escapeHtml(say("Row", "ردیف"))}</th><th>${escapeHtml(say("Field", "فیلد"))}</th><th>${escapeHtml(say("Code", "کد"))}</th></tr></thead><tbody>${check.errors
          .map(
            (error) =>
              `<tr data-exchange-workbook-error-row data-sheet="${escapeHtml(error.sheet ?? "")}" data-row="${error.row}" data-code="${escapeHtml(error.code)}"><td>${escapeHtml(error.sheet ?? "")}</td><td>${error.row}</td><td>${escapeHtml(error.field)}</td><td><code>${escapeHtml(error.code)}</code></td></tr>`,
          )
          .join("")}</tbody></table></div>`
      : "";
    const warnings = check?.warnings.length
      ? `<ul class="cp-register-notice" data-exchange-workbook-warnings>${check.warnings
          .map((warning) => `<li>${escapeHtml(warning)}</li>`)
          .join("")}</ul>`
      : "";
    const stages = check?.stages.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table" data-exchange-stages><thead><tr><th>${escapeHtml(say("Stage", "مرحله"))}</th><th>${escapeHtml(say("Status", "وضعیت"))}</th><th>${escapeHtml(say("Counters", "شماردها"))}</th></tr></thead><tbody>${check.stages
          .map(
            (stage) =>
              `<tr data-exchange-stage="${escapeHtml(stage.stage)}" data-status="${escapeHtml(stage.status)}"><td>${escapeHtml(
                say(STAGE_LABELS[stage.stage]?.[0] ?? stage.stage, STAGE_LABELS[stage.stage]?.[1] ?? stage.stage),
              )}</td><td>${escapeHtml(stage.status)}</td><td>${escapeHtml(
                stage.counters.map((counter) => `${counter.key}=${counter.value}`).join(" · "),
              )}</td></tr>`,
          )
          .join("")}</tbody></table></div>`
      : "";
    const created = check && Object.keys(check.created).length
      ? `<p class="cp-register-notice" data-exchange-workbook-created>${escapeHtml(
          Object.entries(check.created)
            .map(([dataset, ids]) => `${dataset}: ${ids.length}`)
            .join(" · "),
        )}</p>`
      : "";
    return `<div class="cp-register-filters cp-exchange-workbook" data-exchange-workbook-block>
      <h4>${escapeHtml(say("Complete workbook (XLSX)", "دفترچهٔ کامل (XLSX)"))}</h4>
      <label>${escapeHtml(say("Workbook file", "فایل دفترچه"))}<input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" data-exchange-workbook-file ${disabled}></label>
      <label>${escapeHtml(say("Project root WBS", "ریشهٔ WBS پروژه"))}<select name="exchange-root-policy" data-exchange-root-policy ${disabled}>
        <option value="reject" ${state.wbsRootPolicy === "reject" ? "selected" : ""}>${escapeHtml(say("Reject a foreign root", "رد ریشهٔ بیگانه"))}</option>
        <option value="map" ${state.wbsRootPolicy === "map" ? "selected" : ""}>${escapeHtml(say("Map onto the target root", "نگاشت بر ریشهٔ مقصد"))}</option>
      </select></label>
      <div class="cp-calendar-panel-actions">
        <button type="button" data-exchange-action="workbook-validate" ${state.workbookBusy || !state.workbookContent ? "disabled" : ""}>${escapeHtml(say("Validate workbook", "اعتبارسنجی دفترچه"))}</button>
        <button type="button" data-exchange-action="workbook-apply" ${state.workbookPreview?.valid && canWrite && !state.workbookBusy ? "" : "disabled"}>${escapeHtml(say("Apply workbook", "اعمال دفترچه"))}</button>
      </div>
      ${
        state.workbookName
          ? `<p class="cp-register-notice" data-exchange-workbook-file>${escapeHtml(state.workbookName)}</p>`
          : ""
      }
      ${
        check
          ? `<p class="cp-register-notice" data-exchange-workbook-summary data-valid="${check.valid}" data-rows="${check.rowCount}" data-accepted="${check.accepted}" data-rejected="${check.rejected}">${escapeHtml(say("Sheets", "شیت‌ها"))}: ${check.sheets.length} · ${escapeHtml(say("Rows", "ردیف"))}: ${check.rowCount} · ${escapeHtml(say("accepted", "پذیرفته"))}: ${check.accepted} · ${escapeHtml(say("rejected", "رد"))}: ${check.rejected}${check.replayed ? ` · ${escapeHtml(say("replayed", "بازپخش"))}` : ""}${
              check.rolledBack ? ` · ${escapeHtml(say("rolled back", "بازگردانی شد"))}` : ""
            }</p>`
          : `<div class="cp-calendar-empty">${escapeHtml(
              say(
                "Choose a workbook exported from CUBI to import every supported dataset in one atomic batch.",
                "یک دفترچهٔ خروجی‌گرفته‌شده از CUBI انتخاب کنید تا همهٔ مجموعه‌های دادهٔ پشتیبانی‌شده در یک بستهٔ اتمی وارد شوند.",
              ),
            )}</div>`
      }
      ${sheets}${warnings}${errors}${stages}${created}</div>`;
  }

  function renderHistory(): string {
    if (!state.runs.length) {
      return `<div class="cp-calendar-empty" data-exchange-history-empty>${escapeHtml(say("No import runs have been recorded for this project.", "هیچ اجرای ورودی برای این پروژه ثبت نشده است."))}</div>`;
    }
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-exchange-history><thead><tr><th>${escapeHtml(say("Run", "اجرا"))}</th><th>${escapeHtml(say("Dataset", "مجموعه"))}</th><th>${escapeHtml(say("Mode", "حالت"))}</th><th>${escapeHtml(say("Rows", "ردیف"))}</th><th>${escapeHtml(say("Accepted", "پذیرفته"))}</th><th>${escapeHtml(say("Rejected", "رد"))}</th><th>${escapeHtml(say("When", "زمان"))}</th></tr></thead><tbody>${state.runs
      .map(
        (run) =>
          `<tr data-exchange-run-row data-run-id="${escapeHtml(run.runId)}"><td><code>${escapeHtml(run.runId)}</code></td><td>${escapeHtml(run.dataset)}</td><td>${escapeHtml(run.mode)}</td><td>${run.rowCount}</td><td>${run.accepted}</td><td>${run.rejected}</td><td>${escapeHtml(run.occurredAt)}</td></tr>`,
      )
      .join("")}</tbody></table></div>`;
  }

  function render(): void {
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Import / Export", "ورود / خروجی"))}</strong></div><div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading exchange datasets…", "در حال خواندن مجموعه‌های داده…"))}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Import / Export", "ورود / خروجی"))}</strong><div><button type="button" data-exchange-action="reload">${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button></div></div><div class="cp-calendar-empty" role="alert">${escapeHtml(say("Exchange datasets could not be read", "خواندن مجموعه‌های داده ناموفق بود"))} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const body =
      state.tab === "export"
        ? renderExport()
        : state.tab === "import"
          ? renderImport()
          : renderHistory();
    host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Import / Export", "ورود / خروجی"))}</strong><div><button type="button" data-exchange-action="reload">${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button></div></div>
      ${renderTabs()}
      <div class="cp-admin-body" data-exchange-body data-exchange-active-tab="${state.tab}">${body}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-exchange-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}`;
  }

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-exchange-tab]")
      ?.dataset.exchangeTab as ExchangeTab | undefined;
    if (tab) {
      state.tab = tab;
      state.notice = null;
      render();
      return;
    }
    const action = target.closest<HTMLElement>("[data-exchange-action]")?.dataset
      .exchangeAction;
    if (action === "reload") {
      void loadAll();
    } else if (action === "export") {
      void doExport();
    } else if (action === "download") {
      if (state.exported) {
        if (downloadUrl) URL.revokeObjectURL(downloadUrl);
        const blob = new Blob([state.exported.content], {
          type: "text/csv;charset=utf-8",
        });
        downloadUrl = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = downloadUrl;
        anchor.download = `${state.exported.dataset}.csv`;
        host.appendChild(anchor);
        anchor.click();
        anchor.remove();
      }
    } else if (action === "validate") {
      void doValidate();
    } else if (action === "apply") {
      void doApply();
    } else if (action === "workbook-export") {
      void doWorkbookExport();
    } else if (action === "workbook-download") {
      saveWorkbookFile();
    } else if (action === "workbook-validate") {
      void doWorkbookValidate();
    } else if (action === "workbook-apply") {
      void doWorkbookApply();
    }
  });

  host.addEventListener("input", (event) => {
    const target = event.target as HTMLTextAreaElement;
    if (target.matches("[data-exchange-content]")) {
      state.content = target.value;
      state.preview = null;
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    if (target.matches("[data-exchange-dataset]")) {
      state.exportDataset = target.value;
      state.exported = null;
      render();
      return;
    }
    if (target.matches("[data-exchange-import-dataset]")) {
      state.importDataset = target.value;
      state.preview = null;
      render();
      return;
    }
    if (target.matches("[data-exchange-file]")) {
      const file = (target as HTMLInputElement).files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.addEventListener("load", () => {
        state.content = String(reader.result ?? "");
        state.preview = null;
        render();
      });
      reader.addEventListener("error", () => {
        state.notice = {
          kind: "error",
          message: say("The selected file could not be read.", "فایل انتخاب‌شده خوانده نشد."),
        };
        render();
      });
      reader.readAsText(file);
      return;
    }
    if (target.matches("[data-exchange-root-policy]")) {
      state.wbsRootPolicy = target.value || "reject";
      state.workbookPreview = null;
      state.workbookApplied = null;
      render();
      return;
    }
    if (target.matches("[data-exchange-workbook-file]")) {
      const file = (target as HTMLInputElement).files?.[0];
      if (!file) return;
      void file
        .arrayBuffer()
        .then((bytes) => {
          const content = encodeWorkbookBase64(new Uint8Array(bytes));
          const bound = state.catalogue?.maxImportChars ?? 0;
          if (bound && content.length > bound) {
            state.notice = {
              kind: "error",
              message: say(
                "The workbook is larger than the server accepts in one request.",
                "دفترچه از آنچه سرور در یک درخواست می‌پذیرد بزرگ‌تر است.",
              ),
            };
            render();
            return;
          }
          state.workbookContent = content;
          state.workbookName = file.name;
          state.workbookPreview = null;
          state.workbookApplied = null;
          state.notice = {
            kind: "ok",
            message: `${file.name} · ${bytes.byteLength} ${say("bytes read", "بایت خوانده شد")}`,
          };
          render();
        })
        .catch(() => {
          state.notice = {
            kind: "error",
            message: say("The selected file could not be read.", "فایل انتخاب‌شده خوانده نشد."),
          };
          render();
        });
    }
  });

  void loadAll();
}
