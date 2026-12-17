/**
 * Tools > Report Wizard model (Help v26, Reporting Guide p.7 "Report Wizard").
 *
 * The wizard is a thin authoring surface over the report contract the platform
 * already serves (`p6-report-api.v1`, apps/web/src/workspace-reports.ts): a
 * definition is a subject, an ordered subset of that subject's fields, and the
 * parameters it binds. This module owns the draft, the column editor and the
 * payload; it never invents a fact about the data. Every list it shows —
 * subjects, fields, parameters, existing reports — is parsed from the server
 * response, and anything the server does not declare is refused rather than
 * guessed.
 *
 * The Reporting Guide also promises grouping/sorting, actual-to-date versus
 * past-period values and column sizes. `ReportDefinition` carries none of
 * those, so they are reported by `REPORT_WIZARD_UNEVALUATED` and rendered as a
 * stated limitation instead of controls that would silently do nothing.
 */

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { REPORT_API_VERSION, parseReportRun, type ReportCatalogueSubject, type ReportSubject } from "./workspace-reports.js";

export type ReportWizardStep = "subject" | "fields" | "filter" | "finish";

export const REPORT_WIZARD_STEPS: ReadonlyArray<{
  id: ReportWizardStep;
  label: { en: string; fa: string };
}> = [
  { id: "subject", label: { en: "Subject Areas", fa: "حوزه‌های موضوعی" } },
  { id: "fields", label: { en: "Fields", fa: "فیلدها" } },
  { id: "filter", label: { en: "Filter", fa: "پالایش" } },
  { id: "finish", label: { en: "Title and Finish", fa: "عنوان و پایان" } },
];

export function isReportWizardStep(value: unknown): value is ReportWizardStep {
  return typeof value === "string" && REPORT_WIZARD_STEPS.some((step) => step.id === value);
}

export function reportWizardStepLabel(step: ReportWizardStep): { en: string; fa: string } {
  return (REPORT_WIZARD_STEPS.find((entry) => entry.id === step) ?? REPORT_WIZARD_STEPS[0]).label;
}

/** Help promises these; the definition contract cannot express them. */
export const REPORT_WIZARD_UNEVALUATED: ReadonlyArray<{ en: string; fa: string }> = [
  {
    en: "Group and sort report data — a stored definition keeps one column order, so grouping would be a browser-side rearrangement the server never sees.",
    fa: "گروه‌بندی و مرتب‌سازی دادهٔ گزارش — تعریف ذخیره‌شده فقط یک ترتیب ستون نگه می‌دارد، پس گروه‌بندی جابه‌جایی سمت مرورگر می‌شد که سرور هرگز آن را نمی‌بیند.",
  },
  {
    en: "Report values from actual to date or past period actual — the run reads the stored snapshot rows it is given.",
    fa: "مقادیر گزارش از واقعی تا امروز یا واقعی دورهٔ گذشته — اجرا همان سطور ذخیره‌شدهٔ اسنپ‌شات را می‌خواند.",
  },
  {
    en: "Control report column sizes — column width lives in the layout contract, not in the report definition.",
    fa: "کنترل عرض ستون‌های گزارش — عرض ستون در قرارداد چیدمان است، نه در تعریف گزارش.",
  },
];

/** One parameter a subject offers, as the server catalogue declares it. */
export type ReportParameterSpec = {
  key: string;
  label: string;
  dataType: string;
  choices: string[];
};

/**
 * One subject's parameter set, exactly as `GET /reports/catalogue` groups it.
 * The same key can exist for two subjects (`status` for activities and risks),
 * so parameters are never flattened into one list.
 */
export type ReportParameterSet = {
  subject: ReportSubject;
  parameters: ReportParameterSpec[];
};

/** A parameter the definition binds, with the value the run will use. */
export type ReportParameterBinding = {
  key: string;
  required: boolean;
  defaultValue: string;
};

export type ReportWizardDraft = {
  step: ReportWizardStep;
  /** Set when the wizard modifies a stored report instead of creating one. */
  modifyReportId: string | null;
  /** Revision the modify path must send, so a concurrent edit cannot be lost. */
  modifyRevision: number | null;
  reportId: string;
  name: string;
  description: string;
  subject: ReportSubject | "";
  columns: string[];
  bindings: ReportParameterBinding[];
};

export type ReportWizardCatalogue = {
  subjects: ReportCatalogueSubject[];
  parameters: ReportParameterSet[];
};

export type ReportWizardEntry = {
  reportId: string;
  name: string;
  subject: ReportSubject;
  columns: string[];
  bindings: ReportParameterBinding[];
  revision: number;
};

export type ReportWizardState = {
  step: ReportWizardStep;
  draft: ReportWizardDraft;
  catalogue: ReportWizardCatalogue | null;
  reports: ReportWizardEntry[];
  preview: ReportWizardPreview | null;
  busy: boolean;
  error: string | null;
};

/** The dialog reads its whole surface from this shape; absent means never opened. */
export type ReportWizardDialogState = ReportWizardState;

export type ReportWizardPreview =
  | { kind: "definition"; lines: string[] }
  | {
      kind: "run";
      reportId: string;
      runId: string;
      columns: string[];
      rows: Array<Record<string, unknown>>;
      rowCount: number;
      revision: number;
    };

export type ReportWizardAction =
  | "step"
  | "subject"
  | "column-add"
  | "column-remove"
  | "column-all"
  | "column-none"
  | "column-up"
  | "column-down"
  | "binding"
  | "preview"
  | "run"
  | "finish"
  | "modify"
  | "cancel";

export function readReportWizardAction(value: unknown): ReportWizardAction | null {
  const allowed: ReportWizardAction[] = [
    "step",
    "subject",
    "column-add",
    "column-remove",
    "column-all",
    "column-none",
    "column-up",
    "column-down",
    "binding",
    "preview",
    "run",
    "finish",
    "modify",
    "cancel",
  ];
  return typeof value === "string" && (allowed as string[]).includes(value)
    ? (value as ReportWizardAction)
    : null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

const SUBJECTS: readonly string[] = ["activities", "resources", "risks"];

function asSubject(value: unknown): ReportSubject | null {
  return typeof value === "string" && SUBJECTS.includes(value) ? (value as ReportSubject) : null;
}

/**
 * `GET /reports/catalogue` → the parameter sets. Fail-closed: an entry that is
 * not a subject the client knows, or a parameter without a key and label,
 * drops the whole catalogue instead of rendering a partial filter list.
 */
export function parseReportParameterCatalogue(value: unknown): ReportParameterSet[] {
  if (!Array.isArray(value)) throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
  const sets: ReportParameterSet[] = [];
  for (const entry of value) {
    if (!isRecord(entry)) throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
    const subject = asSubject(entry.subject);
    if (!subject || !Array.isArray(entry.parameters)) {
      throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
    }
    if (sets.some((item) => item.subject === subject)) {
      throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
    }
    const specs: ReportParameterSpec[] = [];
    for (const item of entry.parameters) {
      if (!isRecord(item)) throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
      const key = requiredText(item.key);
      const label = requiredText(item.label);
      const dataType = requiredText(item.data_type);
      if (!key || !label || !dataType) throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
      if (specs.some((spec) => spec.key === key)) throw new Error("INVALID_REPORT_PARAMETER_CATALOGUE");
      specs.push({
        key,
        label,
        dataType,
        choices: Array.isArray(item.choices) ? item.choices.filter((choice): choice is string => typeof choice === "string") : [],
      });
    }
    sets.push({ subject, parameters: specs });
  }
  return sets;
}

/** The list response, narrowed to what the wizard needs to modify a report. */
export function parseReportWizardEntries(value: unknown): ReportWizardEntry[] {
  if (!isRecord(value) || value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_LIST");
  }
  if (!Array.isArray(value.reports)) throw new Error("INVALID_REPORT_LIST");
  const entries: ReportWizardEntry[] = [];
  for (const item of value.reports) {
    if (!isRecord(item)) throw new Error("INVALID_REPORT_REPORT");
    const reportId = requiredText(item.report_id);
    const name = requiredText(item.name);
    const subject = asSubject(item.subject);
    if (!reportId || !name || !subject) throw new Error("INVALID_REPORT_REPORT");
    if (!Array.isArray(item.columns) || item.columns.some((column) => typeof column !== "string")) {
      throw new Error("INVALID_REPORT_REPORT");
    }
    const revision = item.record_revision;
    if (typeof revision !== "number" || !Number.isInteger(revision) || revision < 1) {
      throw new Error("INVALID_REPORT_REPORT");
    }
    entries.push({
      reportId,
      name,
      subject,
      columns: item.columns as string[],
      bindings: parseReportBindings(item.parameters),
      revision,
    });
  }
  if (new Set(entries.map((entry) => entry.reportId)).size !== entries.length) {
    throw new Error("INVALID_REPORT_REPORT");
  }
  return entries;
}

function parseReportBindings(value: unknown): ReportParameterBinding[] {
  if (value === undefined || value === null || value === "") return [];
  if (!Array.isArray(value)) throw new Error("INVALID_REPORT_PARAMETER_LIST");
  return value.map((item) => {
    if (!isRecord(item)) throw new Error("INVALID_REPORT_PARAMETER_LIST");
    const key = requiredText(item.key);
    if (!key) throw new Error("INVALID_REPORT_PARAMETER_LIST");
    const rawDefault = item.default;
    const defaultValue =
      rawDefault === undefined || rawDefault === null
        ? ""
        : typeof rawDefault === "string"
          ? rawDefault
          : typeof rawDefault === "number" || typeof rawDefault === "boolean"
            ? String(rawDefault)
            : (() => {
                throw new Error("INVALID_REPORT_PARAMETER_LIST");
              })();
    return { key, required: item.required === true, defaultValue };
  });
}

/** Both calls behind one entry point: fields come from the list, parameters from the catalogue. */
export async function loadReportWizardModel(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<{ ok: true; catalogue: ReportWizardCatalogue; reports: ReportWizardEntry[] } | { ok: false; error: string }> {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/reports`;
  const list = await transport.get<unknown>(base, context);
  if (!list.ok) return { ok: false, error: list.error.code };
  let reports: ReportWizardEntry[];
  let subjects: ReportCatalogueSubject[];
  try {
    reports = parseReportWizardEntries(list.data);
    subjects = parseReportCatalogueSubjects(list.data);
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "INVALID_REPORT_LIST" };
  }
  const catalogue = await transport.get<unknown>(`${base}/catalogue`, context);
  if (!catalogue.ok) return { ok: false, error: catalogue.error.code };
  try {
    const value = isRecord(catalogue.data) ? catalogue.data : null;
    if (!value || value.contract_version !== REPORT_API_VERSION) {
      return { ok: false, error: "INVALID_REPORT_RESPONSE" };
    }
    return { ok: true, catalogue: { subjects, parameters: parseReportParameterCatalogue(value.parameters) }, reports };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "INVALID_REPORT_RESPONSE" };
  }
}

function parseReportCatalogueSubjects(value: unknown): ReportCatalogueSubject[] {
  if (!isRecord(value) || !Array.isArray(value.catalogue)) throw new Error("INVALID_REPORT_CATALOGUE");
  const subjects: ReportCatalogueSubject[] = [];
  for (const entry of value.catalogue) {
    if (!isRecord(entry)) throw new Error("INVALID_REPORT_CATALOGUE");
    const subject = asSubject(entry.subject);
    const label = requiredText(entry.label);
    if (!subject || !label || !Array.isArray(entry.fields)) throw new Error("INVALID_REPORT_CATALOGUE");
    const fields = entry.fields.map((field) => {
      if (!isRecord(field)) throw new Error("INVALID_REPORT_CATALOGUE");
      const key = requiredText(field.key);
      const fieldLabel = requiredText(field.label);
      if (!key || !fieldLabel) throw new Error("INVALID_REPORT_CATALOGUE");
      return { key, label: fieldLabel, dataType: requiredText(field.data_type) ?? "string" };
    });
    if (!fields.length) throw new Error("INVALID_REPORT_CATALOGUE");
    subjects.push({ subject, label, fields });
  }
  if (!subjects.length) throw new Error("INVALID_REPORT_CATALOGUE");
  return subjects;
}

/** A fresh draft; the id is seeded so a repeat run never collides silently. */
export function defaultReportWizardDraft(seed = ""): ReportWizardDraft {
  return {
    step: "subject",
    modifyReportId: null,
    modifyRevision: null,
    reportId: reportWizardDraftId(seed),
    name: "",
    description: "",
    subject: "",
    columns: [],
    bindings: [],
  };
}

/**
 * The state a *read* of the report register leaves behind - the wizard's own open and its
 * Reload, which is the same request.
 *
 * A successful read starts the wizard at the beginning: Help's Report Wizard row (pages.txt:
 * 3873-3874) describes it as the way to *start* a report, so a reopened window opens on the
 * subject step with an empty draft, never on step three of a visit that was abandoned.
 * `preview` is the one field that must clear in both halves: it is either the definition text
 * or the rows one specific run returned, and a read that failed cannot make it current.
 */
export function reportWizardReadResult(
  previous: ReportWizardState,
  outcome:
    | { ok: true; catalogue: ReportWizardCatalogue; reports: readonly ReportWizardEntry[]; seed: string }
    | { ok: false; error: string },
): ReportWizardState {
  if (outcome.ok) {
    return {
      step: "subject",
      draft: defaultReportWizardDraft(outcome.seed),
      catalogue: outcome.catalogue,
      reports: [...outcome.reports],
      preview: null,
      busy: false,
      error: null,
    };
  }
  return { ...previous, catalogue: null, reports: [], preview: null, busy: false, error: outcome.error };
}

export function reportWizardDraftId(seed = ""): string {
  const stamp = Date.now().toString(36);
  const suffix = seed ? `-${seed.replace(/[^A-Za-z0-9]+/g, "").slice(0, 6)}` : "";
  return `wizard${suffix}-${stamp}`;
}

export function reportWizardDraftFromEntry(entry: ReportWizardEntry): ReportWizardDraft {
  return {
    step: "fields",
    modifyReportId: entry.reportId,
    modifyRevision: entry.revision,
    reportId: entry.reportId,
    name: entry.name,
    description: "",
    subject: entry.subject,
    columns: [...entry.columns],
    bindings: entry.bindings.map((binding) => ({ ...binding })),
  };
}

export function reportWizardFields(
  catalogue: ReportWizardCatalogue | null,
  subject: ReportSubject | "",
): ReportCatalogueSubject["fields"] {
  if (!catalogue || !subject) return [];
  return catalogue.subjects.find((entry) => entry.subject === subject)?.fields ?? [];
}

export function reportWizardCatalogueParameters(
  catalogue: ReportWizardCatalogue | null,
  subject: ReportSubject | "",
): ReportParameterSpec[] {
  if (!catalogue || !subject) return [];
  return catalogue.parameters.find((entry) => entry.subject === subject)?.parameters ?? [];
}

export function reportWizardFieldLabel(
  catalogue: ReportWizardCatalogue | null,
  subject: ReportSubject | "",
  key: string,
): string {
  return reportWizardFields(catalogue, subject).find((field) => field.key === key)?.label ?? key;
}

/** Moving a subject resets the column order: the old keys are not fields of the new subject. */
export function setReportWizardSubject(draft: ReportWizardDraft, subject: ReportSubject | ""): ReportWizardDraft {
  if (draft.subject === subject) return draft;
  return { ...draft, subject, columns: [], bindings: [] };
}

export type ReportWizardColumnEdit =
  | { kind: "add" | "remove" | "up" | "down"; key: string }
  | { kind: "all" }
  | { kind: "none" };

export function editReportWizardColumns(
  draft: ReportWizardDraft,
  catalogue: ReportWizardCatalogue | null,
  edit: ReportWizardColumnEdit,
): ReportWizardDraft {
  const keys = reportWizardFields(catalogue, draft.subject).map((field) => field.key);
  if (edit.kind === "none") return { ...draft, columns: [] };
  if (edit.kind === "all") return { ...draft, columns: [...keys] };
  if (!keys.includes(edit.key)) return draft;
  const columns = draft.columns.filter((column) => keys.includes(column));
  if (edit.kind === "add") {
    if (columns.includes(edit.key)) return { ...draft, columns };
    return { ...draft, columns: [...columns, edit.key] };
  }
  if (edit.kind === "remove") return { ...draft, columns: columns.filter((key) => key !== edit.key) };
  const index = columns.indexOf(edit.key);
  if (index < 0) return { ...draft, columns };
  const target = edit.kind === "up" ? index - 1 : index + 1;
  if (target < 0 || target >= columns.length) return { ...draft, columns };
  const ordered = [...columns];
  [ordered[index], ordered[target]] = [ordered[target], ordered[index]];
  return { ...draft, columns: ordered };
}

export function setReportWizardBinding(
  draft: ReportWizardDraft,
  spec: ReportParameterSpec,
  value: string,
  required: boolean,
): ReportWizardDraft {
  const trimmed = value.trim();
  if (!trimmed && !required) {
    return { ...draft, bindings: draft.bindings.filter((binding) => binding.key !== spec.key) };
  }
  const next: ReportParameterBinding = { key: spec.key, required, defaultValue: trimmed };
  const index = draft.bindings.findIndex((binding) => binding.key === spec.key);
  if (index < 0) return { ...draft, bindings: [...draft.bindings, next] };
  const bindings = [...draft.bindings];
  bindings[index] = next;
  return { ...draft, bindings };
}

/**
 * Read the wizard form back into a draft. The submitted values are the truth of
 * the moment (the user may have typed a title without a re-render), and every
 * value is re-checked against the catalogue the server declared: a key that the
 * catalogue does not serve is dropped instead of being stored, so the client can
 * never invent a column or parameter the report contract would reject.
 */
export function readReportWizardForm(
  form: FormData,
  previous: ReportWizardDraft,
  catalogue: ReportWizardCatalogue | null,
): ReportWizardDraft {
  const stepValue = form.get("reportWizardStep");
  const step = isReportWizardStep(stepValue) ? stepValue : previous.step;
  const subjectValue = form.get("reportWizardSubject");
  const known = new Set((catalogue?.subjects ?? []).map((entry) => entry.subject));
  const subject = typeof subjectValue === "string" && known.has(subjectValue as ReportSubject)
    ? (subjectValue as ReportSubject)
    : previous.subject;
  const fieldKeys = reportWizardFields(catalogue, subject).map((field) => field.key);
  const rawColumns = String(form.get("reportWizardColumns") ?? "");
  const columns = rawColumns
    .split(",")
    .map((key) => key.trim())
    .filter((key, index, all) => key && fieldKeys.includes(key) && all.indexOf(key) === index);
  // An absent hidden field means the markup did not carry it, not that the list
  // is empty: "Remove all" submits an empty value and must stay empty.
  const orderedColumns = form.has("reportWizardColumns") ? columns : previous.columns.filter((key) => fieldKeys.includes(key));
  const parameterSpecs = reportWizardCatalogueParameters(catalogue, subject);
  const bindings: ReportParameterBinding[] = [];
  for (const spec of parameterSpecs) {
    const value = String(form.get(`reportWizardParam${spec.key}`) ?? "").trim();
    const required = form.get(`reportWizardParamRequired${spec.key}`) === "1";
    if (!value && !required) continue;
    bindings.push({ key: spec.key, required, defaultValue: value });
  }
  const revisionValue = String(form.get("reportWizardRevision") ?? "").trim();
  const revision = /^\d+$/.test(revisionValue) ? Number(revisionValue) : null;
  const target = String(form.get("reportWizardTarget") ?? "").trim();
  // A subject switch resets the definition, exactly as setReportWizardSubject
  // does: the old columns and bindings are keys of a different subject.
  const subjectChanged = subject !== previous.subject;
  return {
    step,
    modifyReportId: previous.modifyReportId ?? (target || null),
    modifyRevision: revision ?? previous.modifyRevision,
    reportId: String(form.get("reportWizardId") ?? previous.reportId).trim() || previous.reportId,
    name: String(form.get("reportWizardName") ?? previous.name),
    description: String(form.get("reportWizardDescription") ?? previous.description),
    subject,
    columns: subjectChanged ? [] : orderedColumns,
    bindings: subjectChanged ? [] : bindings,
  };
}

export const REPORT_WIZARD_VALIDATION_CODES = [
  "WIZARD_SUBJECT_REQUIRED",
  "WIZARD_COLUMNS_REQUIRED",
  "WIZARD_COLUMN_UNKNOWN",
  "WIZARD_NAME_REQUIRED",
  "WIZARD_ID_INVALID",
  "WIZARD_BINDING_UNKNOWN",
  "WIZARD_BINDING_CHOICE_INVALID",
  "WIZARD_BINDING_DATE_INVALID",
] as const;

export type ReportWizardValidationCode = (typeof REPORT_WIZARD_VALIDATION_CODES)[number];

/**
 * Client-side mirror of the server's `ReportDefinition.validate()` so a Finish
 * click explains itself before a request is made. The server stays the
 * authority: these codes only pre-check, they never widen what is accepted.
 */
export function validateReportWizardDraft(
  draft: ReportWizardDraft,
  catalogue: ReportWizardCatalogue | null,
): ReportWizardValidationCode[] {
  const errors: ReportWizardValidationCode[] = [];
  if (!draft.subject) errors.push("WIZARD_SUBJECT_REQUIRED");
  if (!draft.columns.length) errors.push("WIZARD_COLUMNS_REQUIRED");
  const allowed = new Set(reportWizardFields(catalogue, draft.subject).map((field) => field.key));
  if (draft.columns.some((column) => !allowed.has(column))) errors.push("WIZARD_COLUMN_UNKNOWN");
  if (!draft.name.trim()) errors.push("WIZARD_NAME_REQUIRED");
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(draft.reportId.trim())) errors.push("WIZARD_ID_INVALID");
  const known = reportWizardCatalogueParameters(catalogue, draft.subject);
  const knownKeys = new Set(known.map((spec) => spec.key));
  for (const binding of draft.bindings) {
    if (!knownKeys.has(binding.key)) {
      errors.push("WIZARD_BINDING_UNKNOWN");
      continue;
    }
    const spec = known.find((entry) => entry.key === binding.key);
    if (!spec || !binding.defaultValue) continue;
    if (spec.dataType === "enum" && !spec.choices.includes(binding.defaultValue)) {
      errors.push("WIZARD_BINDING_CHOICE_INVALID");
    }
    if (spec.dataType === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(binding.defaultValue)) {
      errors.push("WIZARD_BINDING_DATE_INVALID");
    }
  }
  return errors;
}

export function reportWizardCreatePayload(draft: ReportWizardDraft): {
  report_id: string;
  name: string;
  description: string;
  subject: string;
  columns: string[];
  parameters: Array<{ key: string; required: boolean; default: string | null }>;
} {
  return {
    report_id: draft.reportId.trim(),
    name: draft.name.trim(),
    description: draft.description,
    subject: draft.subject,
    columns: [...draft.columns],
    parameters: [...draft.bindings]
      .sort((left, right) => left.key.localeCompare(right.key))
      .map((binding) => ({
        key: binding.key,
        required: binding.required,
        default: binding.defaultValue ? binding.defaultValue : null,
      })),
  };
}

/** The Finish step's read-back: what the definition will say, in field order. */
export function reportWizardDefinitionLines(
  draft: ReportWizardDraft,
  catalogue: ReportWizardCatalogue | null,
  locale: string,
): string[] {
  const fa = locale.split("-")[0] === "fa";
  const subjectLabel = catalogue?.subjects.find((entry) => entry.subject === draft.subject)?.label ?? draft.subject;
  const lines = [
    fa ? `موضوع: ${subjectLabel}` : `Subject: ${subjectLabel}`,
    fa
      ? `ستون‌ها (${draft.columns.length}): ${draft.columns.map((key) => reportWizardFieldLabel(catalogue, draft.subject, key)).join("، ") || "هیچ"}`
      : `Columns (${draft.columns.length}): ${draft.columns.map((key) => reportWizardFieldLabel(catalogue, draft.subject, key)).join(", ") || "none"}`,
  ];
  const specs = reportWizardCatalogueParameters(catalogue, draft.subject);
  const bound = draft.bindings.filter((binding) => binding.defaultValue);
  lines.push(
    bound.length
      ? fa
        ? `پالایش: ${bound.map((binding) => `${specs.find((spec) => spec.key === binding.key)?.label ?? binding.key} = ${binding.defaultValue}`).join("، ")}`
        : `Filter: ${bound.map((binding) => `${specs.find((spec) => spec.key === binding.key)?.label ?? binding.key} = ${binding.defaultValue}`).join(", ")}`
      : fa
        ? "پالایش: بدون پالایش"
        : "Filter: no parameter bound",
  );
  lines.push(fa ? `شناسهٔ گزارش: ${draft.reportId}` : `Report ID: ${draft.reportId}`);
  return lines;
}

function reportWizardBase(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/reports`;
}

export type ReportWizardStoreResult =
  | { ok: true; reportId: string; revision: number }
  | { ok: false; error: string };

/**
 * Finish. A new definition is POSTed with an idempotency key, a loaded one is
 * PATCHed with the revision it was read at, so a concurrent edit surfaces as a
 * conflict instead of a silent overwrite. The server's `ReportDefinition.validate`
 * stays the authority; `validateReportWizardDraft` only pre-checks the same rules.
 */
export async function storeReportWizard(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ReportWizardDraft,
  catalogue: ReportWizardCatalogue | null,
): Promise<ReportWizardStoreResult> {
  const codes = validateReportWizardDraft(draft, catalogue);
  if (codes.length) return { ok: false, error: codes.join(", ") };
  const base = reportWizardBase(context);
  const payload = reportWizardCreatePayload(draft);
  if (draft.modifyReportId && draft.modifyRevision != null) {
    if (!transport.patch) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
    const result = await transport.patch<Record<string, unknown>, unknown>(
      `${base}/${encodeURIComponent(draft.modifyReportId)}`,
      { ...payload, expected_revision: draft.modifyRevision },
      context,
    );
    if (!result.ok) return { ok: false, error: result.error.code };
    try {
      const record = isRecord(result.data) ? result.data : null;
      const revision = typeof record?.revision === "number" ? record.revision : draft.modifyRevision + 1;
      return { ok: true, reportId: draft.modifyReportId, revision };
    } catch {
      return { ok: false, error: "INVALID_REPORT_RESPONSE" };
    }
  }
  if (!transport.post) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.post<Record<string, unknown>, unknown>(
    base,
    { ...payload, idempotency_key: `report-${payload.report_id}-${Date.now()}` },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  const record = isRecord(result.data) ? result.data : null;
  const reportId = typeof record?.report_id === "string" ? record.report_id : payload.report_id;
  const revision = typeof record?.revision === "number" ? record.revision : 1;
  return { ok: true, reportId, revision };
}

/**
 * Run. Only a stored report can be run - the contract takes a report id plus
 * parameter values, not an ad-hoc definition - so the wizard runs the id it is
 * editing and returns the server's own rows.
 */
export async function runReportWizard(
  transport: ApiTransport,
  context: ProjectContext,
  reportId: string,
  parameters: Record<string, string>,
): Promise<{ ok: true; preview: Extract<ReportWizardPreview, { kind: "run" }> } | { ok: false; error: string }> {
  if (!transport.post) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const body: Record<string, unknown> = Object.keys(parameters).length ? { parameters } : {};
  const result = await transport.post<Record<string, unknown>, unknown>(
    `${reportWizardBase(context)}/${encodeURIComponent(reportId)}/run`,
    body,
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    const run = parseReportRun(result.data);
    return {
      ok: true,
      preview: {
        kind: "run",
        reportId: run.reportId,
        runId: run.runId,
        columns: run.columns,
        rows: run.rows,
        rowCount: run.rowCount,
        revision: run.reportRevision,
      },
    };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : "INVALID_REPORT_RUN" };
  }
}

/** The parameter values a run receives from the draft: bound defaults only. */
export function reportWizardRunParameters(draft: ReportWizardDraft): Record<string, string> {
  const values: Record<string, string> = {};
  for (const binding of draft.bindings) {
    if (binding.defaultValue) values[binding.key] = binding.defaultValue;
  }
  return values;
}
