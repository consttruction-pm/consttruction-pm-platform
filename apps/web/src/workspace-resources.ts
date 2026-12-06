import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  loadAssignmentPeriods,
  loadAssignments,
  type AssignmentPeriod,
  type AssignmentRecord,
} from "./workspace-assignments.js";
import { loadCalendarCatalogue } from "./workspace-calendars.js";
import { formatCostValue, formatDisplayDate, formatStoredRate } from "./workspace-formats.js";
import { DEFAULT_PRESENTATION, type DisplayFormats, type WorkspacePresentation } from "./workspace-presentation.js";
import type { WorkspaceCalendarMode, WorkspaceCalendarRecord } from "./workspace-model.js";
import {
  buildResourceUsage,
  groupResourceUsageBuckets,
  groupResourceUsagePeriods,
  RESOURCE_USAGE_TIMESCALES,
  resourceUsageResolveKey,
  summarizeResourceUsageRates,
  type CapacityResolution,
  type ResourceUsageEntry,
  type ResourceUsageStatus,
  type ResourceUsageTimescale,
} from "./resource-usage.js";
import { anchorPoint, openContextMenu } from "./workspace-context-menu.js";
import {
  openProfileOptionsDialog,
  PROFILE_OPTIONS_DEFAULTS,
  profileChartBackground,
  profileChartClassName,
  profileOptionsMenuItems,
  readProfileOptions,
  renderProfileLegend,
  storeProfileOptions,
  type ProfileOptions,
} from "./workspace-profile-options.js";

export const RESOURCE_API_VERSION = "p6-resource-api.v1";
export const RESOURCE_CAPACITY_READ_API_VERSION = "p6-resource-capacity-read-api.v1";
export const RESOURCE_RATE_READ_API_VERSION = "p6-resource-rate-read-api.v1";
export const RESOURCE_RATE_WRITE_API_VERSION = "p6-resource-rate-write-api.v1";

export const RESOURCE_RATE_BASES = ["per_unit", "per_hour", "per_day", "lump_sum"] as const;
export type ResourceRateBasis = (typeof RESOURCE_RATE_BASES)[number];

export type ResourceType = "labor" | "nonlabor" | "material";

export const RESOURCE_TYPES: readonly ResourceType[] = ["labor", "nonlabor", "material"];

export type ResourceMasterRecord = {
  resourceId: string;
  name: string;
  resourceType: ResourceType;
  parentResourceId: string | null;
  calendarId: string | null;
  defaultUnitsPerTime: string | null;
  unitOfMeasure: string | null;
  email: string | null;
  isActive: boolean;
  recordRevision: number;
  notes: string | null;
};

export type ResourceInput = {
  resourceId: string;
  name: string;
  resourceType: ResourceType;
  parentResourceId: string | null;
  calendarId: string | null;
  defaultUnitsPerTime: string | null;
  unitOfMeasure: string | null;
  email: string | null;
  isActive: boolean;
  notes: string | null;
};

export type ResourceCapacitySegment = {
  resourceId: string;
  identity: string;
  maxUnits: string;
  unitBasis: string;
  hoursPerTimePeriod: string | null;
  unitsPerHour: string | null;
  effectiveFrom: string;
  effectiveTo: string | null;
  source: string;
};

export type ResourceRateFact = {
  resourceId: string;
  identity: string;
  rate: string;
  basis: string;
  currency: string;
  unit: string;
  effectiveFrom: string;
  effectiveTo: string | null;
  source: string;
};

export type ResourceRow = {
  resourceId: string;
  /** Stored resource master record, when the project has one for this id. */
  master: ResourceMasterRecord | null;
  name: string | null;
  resourceType: ResourceType | null;
  parentResourceId: string | null;
  /** Hierarchy depth after parents-first ordering; masters without a parent start at 0. */
  depth: number;
  hasChildren: boolean;
  assignments: readonly AssignmentRecord[];
  capacities: readonly ResourceCapacitySegment[];
  rates: readonly ResourceRateFact[];
  budgetedUnits: string | null;
  plannedCost: string | null;
  actualCost: string | null;
  /** Max units of the most recently effective stored segment, if any. */
  latestMaxUnits: string | null;
  latestEffectiveFrom: string | null;
};

export type ResourceWorkspaceData = {
  assignments: readonly AssignmentRecord[];
  capacities: readonly ResourceCapacitySegment[];
  rates: readonly ResourceRateFact[];
  resources: readonly ResourceMasterRecord[];
};

export type ResourcePageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** User preferences that govern the usage profile's rate and cost forms. */
  presentation?: WorkspacePresentation;
  /**
   * Calendar the project's dates are read in, from the same workspace state the
   * activity grid formats with. Without it the effective-dated tables could only
   * ever print the stored ISO form.
   */
  calendarMode?: WorkspaceCalendarMode;
};

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

/**
 * Stable editor message for a rejected master save. The domain code is always
 * shown so a calendar reference rejected by the service is distinguishable
 * from transport or revision failures.
 */
export function resourceSaveErrorNotice(code: string, creating: boolean, locale: string): string {
  if (code === "RESOURCE_CALENDAR_NOT_FOUND") {
    return text(
      locale,
      "The selected calendar is not stored in this project. Choose a stored calendar or the project default.",
      "تقویم انتخاب‌شده در این پروژه ذخیره نشده است. یک تقویم ذخیره‌شده یا تقویم پیش‌فرض پروژه را انتخاب کنید.",
    ) + ` (${code})`;
  }
  const prefix = creating
    ? text(locale, "Resource was not created", "منبع ایجاد نشد")
    : text(locale, "Save failed", "ذخیره ناموفق بود");
  return `${prefix} (${code})`;
}

export type ResourceRateInput = {
  rate: string;
  basis: ResourceRateBasis;
  currency: string;
  unit: string;
  effectiveFrom: string;
  effectiveTo: string | null;
  /** Close the stored open-ended interval on the day before the new start. */
  closeOpenSegment: boolean;
};

export type ResourceRateWriteResult = {
  rate: ResourceRateFact;
  superseded: { identity: string; replacementIdentity: string; effectiveTo: string | null } | null;
};

/**
 * Stable editor message for a rejected effective-dated rate change. The
 * service remains authoritative for interval overlap, revision and permission
 * decisions, so the domain code is always shown next to the explanation.
 */
export function resourceRateErrorNotice(code: string, locale: string): string {
  if (code === "RESOURCE_RATE_FIELDS_REQUIRED") {
    return text(
      locale,
      "Enter a non-negative rate, currency, unit and effective-from date.",
      "نرخ غیرمنفی، ارز، واحد و تاریخ شروع اعتبار را وارد کنید.",
    ) + ` (${code})`;
  }
  if (code === "RATE_INTERVALS_OVERLAP") {
    return text(
      locale,
      "This interval overlaps a stored rate. Close the open-ended rate or choose a later start date.",
      "این بازه با نرخ ذخیره‌شده هم‌پوشانی دارد. نرخ بدون پایان را ببندید یا تاریخ شروع دیرتری انتخاب کنید.",
    ) + ` (${code})`;
  }
  if (code === "REVISION_CONFLICT") {
    return text(
      locale,
      "The project changed since this window loaded. Refresh and enter the rate again.",
      "پروژه از زمان بارگذاری این پنجره تغییر کرده است. به‌روزرسانی کنید و نرخ را دوباره وارد کنید.",
    ) + ` (${code})`;
  }
  if (code === "AUTHORIZATION_PERMISSION_DENIED" || code === "AUTHORIZATION_DENIED" || code === "RESOURCE_RATE_WRITE_NOT_AUTHORIZED") {
    return text(
      locale,
      "Your role cannot change resource rates.",
      "نقش شما اجازهٔ تغییر نرخ منابع را ندارد.",
    ) + ` (${code})`;
  }
  if (code === "IMMUTABLE_RESOURCE_RATE_FACT" || code === "RESOURCE_RATE_INSERT_CONFLICT") {
    return text(
      locale,
      "A conflicting rate fact is already stored for this interval.",
      "یک نرخ متعارض برای این بازه از قبل ذخیره شده است.",
    ) + ` (${code})`;
  }
  if (code === "RESOURCE_RATE_WRITE_SERVICE_NOT_CONFIGURED") {
    return text(
      locale,
      "Rate changes are not available in this deployment.",
      "تغییر نرخ در این استقرار در دسترس نیست.",
    ) + ` (${code})`;
  }
  return `${text(locale, "Rate was not stored", "نرخ ذخیره نشد")} (${code})`;
}

function isResourceRateBasis(value: string): value is ResourceRateBasis {
  return (RESOURCE_RATE_BASES as readonly string[]).includes(value);
}

export function buildResourceRatePayload(
  resourceId: string,
  input: ResourceRateInput,
  expectedRevision: number,
): Record<string, unknown> | null {
  if (!resourceId.trim()) return null;
  if (!/^[0-9]+(\.[0-9]+)?$/.test(input.rate)) return null;
  if (!isResourceRateBasis(input.basis)) return null;
  if (!input.currency.trim() || !input.unit.trim() || !input.effectiveFrom) return null;
  return {
    contract_version: RESOURCE_RATE_WRITE_API_VERSION,
    resource_id: resourceId,
    rate: input.rate,
    basis: input.basis,
    currency: input.currency.trim(),
    unit: input.unit.trim(),
    effective_from: input.effectiveFrom,
    effective_to: input.effectiveTo,
    expected_revision: expectedRevision,
    close_open_segment: input.closeOpenSegment,
  };
}

function parseRateWriteResult(payload: unknown): ResourceRateWriteResult {
  if (
    !isRecord(payload) ||
    payload.contract_version !== RESOURCE_RATE_WRITE_API_VERSION ||
    payload.kind !== "resource_rate_write"
  ) {
    throw new Error("INVALID_RESOURCE_RATE_WRITE");
  }
  const superseded = isRecord(payload.superseded)
    ? {
        identity: requiredText(payload.superseded.identity, "INVALID_RESOURCE_RATE_WRITE"),
        replacementIdentity: requiredText(payload.superseded.replacement_identity, "INVALID_RESOURCE_RATE_WRITE"),
        effectiveTo: optionalString(payload.superseded.effective_to, "INVALID_RESOURCE_RATE_WRITE"),
      }
    : null;
  return { rate: parseRateFact(payload.rate), superseded };
}

export async function saveResourceRate(
  transport: ApiTransport,
  context: ProjectContext,
  resourceId: string,
  input: ResourceRateInput,
): Promise<ApiResult<ResourceRateWriteResult>> {
  const payload = buildResourceRatePayload(resourceId, input, context.revision);
  if (!payload) return localError("RESOURCE_RATE_FIELDS_REQUIRED");
  const result = await transport.post<Record<string, unknown>, unknown>(
    resourcePath(context, "resource-rates"),
    payload,
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseRateWriteResult(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_RESOURCE_RATE_WRITE");
  }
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
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value.trim();
}

function optionalDecimal(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string" && typeof value !== "number") throw new Error(code);
  const trimmed = String(value).trim();
  if (!trimmed) return null;
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) throw new Error(code);
  return trimmed;
}

function optionalString(value: unknown, code: string): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new Error(code);
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

export function parseCapacitySegment(value: unknown): ResourceCapacitySegment {
  const code = "INVALID_RESOURCE_CAPACITY";
  if (!isRecord(value) || value.kind !== "resource_capacity_segment" || !isRecord(value.capacity)) {
    throw new Error(code);
  }
  const capacity = value.capacity;
  return {
    resourceId: requiredText(capacity.resource_id, code),
    identity: requiredText(capacity.identity, code),
    maxUnits: requiredText(optionalDecimal(capacity.max_units, code), code),
    unitBasis: requiredText(capacity.unit_basis, code),
    hoursPerTimePeriod: optionalDecimal(capacity.hours_per_time_period, code),
    unitsPerHour: optionalDecimal(capacity.units_per_hour, code),
    effectiveFrom: requiredText(capacity.effective_from, code),
    effectiveTo: optionalString(capacity.effective_to, code),
    source: optionalString(capacity.source, code) ?? "",
  };
}

export function parseRateFact(value: unknown): ResourceRateFact {
  const code = "INVALID_RESOURCE_RATE";
  if (!isRecord(value)) throw new Error(code);
  return {
    resourceId: requiredText(value.resource_id, code),
    identity: requiredText(value.identity, code),
    rate: requiredText(optionalDecimal(value.rate, code), code),
    basis: requiredText(value.basis, code),
    currency: requiredText(value.currency, code),
    unit: requiredText(value.unit, code),
    effectiveFrom: requiredText(value.effective_from, code),
    effectiveTo: optionalString(value.effective_to, code),
    source: optionalString(value.source, code) ?? "",
  };
}

export function parseResourceMaster(value: unknown): ResourceMasterRecord {
  const code = "INVALID_RESOURCE_RECORD";
  if (!isRecord(value)) throw new Error(code);
  const { resource_id, name, resource_type, parent_resource_id, calendar_id, default_units_per_time, unit_of_measure, email, is_active, record_revision, notes } = value;
  if (typeof resource_type !== "string" || !RESOURCE_TYPES.includes(resource_type as ResourceType)) throw new Error(code);
  if (typeof is_active !== "boolean") throw new Error(code);
  if (typeof record_revision !== "number" || !Number.isInteger(record_revision) || record_revision < 0) throw new Error(code);
  return {
    resourceId: requiredText(resource_id, code),
    name: requiredText(name, code),
    resourceType: resource_type as ResourceType,
    parentResourceId: optionalString(parent_resource_id, code),
    calendarId: optionalString(calendar_id, code),
    defaultUnitsPerTime: optionalDecimal(default_units_per_time, code),
    unitOfMeasure: optionalString(unit_of_measure, code),
    email: optionalString(email, code),
    isActive: is_active,
    recordRevision: record_revision,
    notes: optionalString(notes, code),
  };
}

function parseResourceEnvelope(payload: unknown): ResourceMasterRecord {
  if (!isRecord(payload) || payload.contract_version !== RESOURCE_API_VERSION || payload.kind !== "p6_resource") {
    throw new Error("INVALID_RESOURCE_RESPONSE");
  }
  return parseResourceMaster(payload.resource);
}

/** Exact decimal addition so budgeted units and costs are not rounded through floats. */
export function sumDecimal(values: readonly (string | null)[]): string | null {
  const present = values.filter((value): value is string => typeof value === "string" && value !== "");
  if (!present.length) return null;
  const split = present.map((value) => {
    const negative = value.startsWith("-");
    const digits = negative ? value.slice(1) : value;
    const [whole = "0", fraction = ""] = digits.split(".");
    return { negative, whole, fraction };
  });
  const scale = Math.max(...split.map((part) => part.fraction.length));
  let total = 0n;
  for (const part of split) {
    const scaled = BigInt((part.whole || "0") + part.fraction.padEnd(scale, "0"));
    total += part.negative ? -scaled : scaled;
  }
  const negative = total < 0n;
  const magnitude = (negative ? -total : total).toString().padStart(scale + 1, "0");
  const whole = scale ? magnitude.slice(0, magnitude.length - scale) : magnitude;
  const fraction = scale ? magnitude.slice(magnitude.length - scale).replace(/0+$/, "") : "";
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

type FactBucket = {
  assignments: AssignmentRecord[];
  capacities: ResourceCapacitySegment[];
  rates: ResourceRateFact[];
};

export function buildResourceRows(
  assignments: readonly AssignmentRecord[],
  capacities: readonly ResourceCapacitySegment[],
  rates: readonly ResourceRateFact[],
  resources: readonly ResourceMasterRecord[] = [],
): readonly ResourceRow[] {
  const byResource = new Map<string, FactBucket>();
  const bucket = (resourceId: string): FactBucket => {
    const existing = byResource.get(resourceId);
    if (existing) return existing;
    const created: FactBucket = { assignments: [], capacities: [], rates: [] };
    byResource.set(resourceId, created);
    return created;
  };
  for (const assignment of assignments) bucket(assignment.resourceId).assignments.push(assignment);
  for (const segment of capacities) bucket(segment.resourceId).capacities.push(segment);
  for (const rate of rates) bucket(rate.resourceId).rates.push(rate);

  const masters = new Map<string, ResourceMasterRecord>();
  for (const master of resources) {
    masters.set(master.resourceId, master);
    bucket(master.resourceId);
  }

  const children = new Map<string, string[]>();
  const roots: string[] = [];
  for (const resourceId of byResource.keys()) {
    const parent = masters.get(resourceId)?.parentResourceId ?? null;
    if (parent && parent !== resourceId && byResource.has(parent)) {
      const siblings = children.get(parent) ?? [];
      siblings.push(resourceId);
      children.set(parent, siblings);
    } else {
      roots.push(resourceId);
    }
  }
  const byId = (left: string, right: string): number => left.localeCompare(right);
  const ordered: { resourceId: string; depth: number }[] = [];
  const visited = new Set<string>();
  const visit = (resourceId: string, depth: number): void => {
    if (visited.has(resourceId)) return;
    visited.add(resourceId);
    ordered.push({ resourceId, depth });
    for (const child of [...(children.get(resourceId) ?? [])].sort(byId)) visit(child, depth + 1);
  };
  for (const root of [...roots].sort(byId)) visit(root, 0);
  for (const leftover of [...byResource.keys()].filter((resourceId) => !visited.has(resourceId)).sort(byId)) {
    visit(leftover, 0);
  }

  return ordered.map(({ resourceId, depth }) => {
    const entry = byResource.get(resourceId) as FactBucket;
    const master = masters.get(resourceId) ?? null;
    const segments = [...entry.capacities].sort((left, right) => left.effectiveFrom.localeCompare(right.effectiveFrom));
    const latest = segments.length ? segments[segments.length - 1] : null;
    return {
      resourceId,
      master,
      name: master?.name ?? null,
      resourceType: master?.resourceType ?? null,
      parentResourceId: master?.parentResourceId ?? null,
      depth,
      hasChildren: (children.get(resourceId)?.length ?? 0) > 0,
      assignments: entry.assignments,
      capacities: segments,
      rates: [...entry.rates].sort((left, right) => left.effectiveFrom.localeCompare(right.effectiveFrom)),
      budgetedUnits: sumDecimal(entry.assignments.map((item) => item.units)),
      plannedCost: sumDecimal(entry.assignments.map((item) => item.plannedCost)),
      actualCost: sumDecimal(entry.assignments.map((item) => item.actualCost)),
      latestMaxUnits: latest?.maxUnits ?? null,
      latestEffectiveFrom: latest?.effectiveFrom ?? null,
    };
  });
}

function resourcePath(context: ProjectContext, suffix: string): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/${suffix}`;
}

export async function loadResourceWorkspace(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ResourceWorkspaceData>> {
  const [assignmentResult, capacityResult, rateResult, resourceResult] = await Promise.all([
    loadAssignments(transport, context),
    transport.get<unknown>(resourcePath(context, "resource-capacities"), context),
    transport.get<unknown>(resourcePath(context, "resource-rates"), context),
    transport.get<unknown>(resourcePath(context, "resources"), context),
  ]);
  if (!assignmentResult.ok) return assignmentResult;
  if (!capacityResult.ok) return capacityResult;
  if (!rateResult.ok) return rateResult;
  if (!resourceResult.ok) return resourceResult;
  const capacityPayload = capacityResult.data;
  if (!isRecord(capacityPayload) || capacityPayload.contract_version !== RESOURCE_CAPACITY_READ_API_VERSION || !Array.isArray(capacityPayload.capacities)) {
    return localError("INVALID_RESOURCE_CAPACITY_LIST");
  }
  const ratePayload = rateResult.data;
  if (!isRecord(ratePayload) || ratePayload.contract_version !== RESOURCE_RATE_READ_API_VERSION || !Array.isArray(ratePayload.rates)) {
    return localError("INVALID_RESOURCE_RATE_LIST");
  }
  const resourcePayload = resourceResult.data;
  if (!isRecord(resourcePayload) || resourcePayload.contract_version !== RESOURCE_API_VERSION || !Array.isArray(resourcePayload.resources)) {
    return localError("INVALID_RESOURCE_LIST");
  }
  try {
    return {
      ok: true,
      data: {
        assignments: assignmentResult.data,
        capacities: capacityPayload.capacities.map(parseCapacitySegment),
        rates: ratePayload.rates.map(parseRateFact),
        resources: resourcePayload.resources.map((item) => parseResourceEnvelope(item)),
      },
    };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_RESOURCE_DATA");
  }
}

function nullableText(value: string | null): string | null {
  const trimmed = value?.trim() ?? "";
  return trimmed ? trimmed : null;
}

function buildResourcePayload(input: ResourceInput): Record<string, unknown> | null {
  if (!input.resourceId.trim() || !input.name.trim()) return null;
  if (!RESOURCE_TYPES.includes(input.resourceType)) return null;
  return {
    resource_id: input.resourceId.trim(),
    name: input.name.trim(),
    resource_type: input.resourceType,
    parent_resource_id: nullableText(input.parentResourceId),
    calendar_id: nullableText(input.calendarId),
    default_units_per_time: nullableText(input.defaultUnitsPerTime),
    unit_of_measure: nullableText(input.unitOfMeasure),
    email: nullableText(input.email),
    is_active: input.isActive,
    notes: nullableText(input.notes),
  };
}

export async function createResource(
  transport: ApiTransport,
  context: ProjectContext,
  input: ResourceInput,
): Promise<ApiResult<ResourceMasterRecord>> {
  const payload = buildResourcePayload(input);
  if (!payload) return localError("RESOURCE_FIELDS_REQUIRED");
  const result = await transport.post<Record<string, unknown>, unknown>(
    resourcePath(context, "resources"),
    payload,
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseResourceEnvelope(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_RESOURCE_RESPONSE");
  }
}

export async function updateResource(
  transport: ApiTransport,
  context: ProjectContext,
  resource: ResourceMasterRecord,
  input: ResourceInput,
): Promise<ApiResult<ResourceMasterRecord>> {
  const payload = buildResourcePayload({ ...input, resourceId: resource.resourceId });
  if (!payload) return localError("RESOURCE_FIELDS_REQUIRED");
  if (resource.recordRevision < 1) return localError("RESOURCE_REVISION_REQUIRED");
  if (!transport.patch) return localError("RESOURCE_UPDATE_TRANSPORT_UNAVAILABLE");
  const body = { ...payload, expected_revision: resource.recordRevision };
  const result = await transport.patch<typeof body, unknown>(
    `${resourcePath(context, "resources")}/${encodeURIComponent(resource.resourceId)}`,
    body,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseResourceEnvelope(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_RESOURCE_RESPONSE");
  }
}

export type ResourceDeleteResult = {
  resourceId: string;
  removedRows: Record<string, number>;
};

/**
 * Stable editor message for a refused delete. The service deletes only a
 * resource nothing else references, so a blocked delete names the counts the
 * caller must clear first instead of pretending the row disappeared.
 */
export function resourceDeleteErrorNotice(code: string, locale: string, dependencies?: unknown): string {
  if (code === "RESOURCE_IN_USE") {
    const counts = isRecord(dependencies)
      ? Object.entries(dependencies)
          .filter(([, value]) => typeof value === "number" && value > 0)
          .map(([key, value]) => `${key}: ${value}`)
          .join(", ")
      : "";
    const message = text(
      locale,
      "The resource is still referenced, so it was not deleted",
      "منبع هنوز ارجاع دارد و حذف نشد",
    );
    return `${message}${counts ? ` — ${counts}` : ""} (${code})`;
  }
  if (code === "REVISION_CONFLICT") {
    return text(
      locale,
      "The resource changed since this window loaded. Refresh before deleting.",
      "منبع از زمان بارگذاری این پنجره تغییر کرده است. پیش از حذف به‌روزرسانی کنید.",
    ) + ` (${code})`;
  }
  if (code === "RESOURCE_REVISION_REQUIRED") {
    return text(
      locale,
      "A stored resource revision is required before deleting.",
      "برای حذف، ویرایش ذخیره‌شدهٔ منبع لازم است.",
    ) + ` (${code})`;
  }
  if (code === "AUTHORIZATION_PERMISSION_DENIED" || code === "AUTHORIZATION_DENIED") {
    return text(
      locale,
      "Your role cannot delete resources.",
      "نقش شما اجازهٔ حذف منابع را ندارد.",
    ) + ` (${code})`;
  }
  return `${text(locale, "Resource was not deleted", "منبع حذف نشد")} (${code})`;
}

export async function deleteResource(
  transport: ApiTransport,
  context: ProjectContext,
  resource: ResourceMasterRecord,
): Promise<ApiResult<ResourceDeleteResult>> {
  if (resource.recordRevision < 1) return localError("RESOURCE_REVISION_REQUIRED");
  if (!transport.delete) return localError("RESOURCE_DELETE_TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<{ expected_revision: number }, unknown>(
    `${resourcePath(context, "resources")}/${encodeURIComponent(resource.resourceId)}`,
    { expected_revision: resource.recordRevision },
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== RESOURCE_API_VERSION ||
    payload.kind !== "p6_resource_deleted" ||
    payload.deleted !== true
  ) {
    return localError("INVALID_RESOURCE_DELETE_RESPONSE");
  }
  const removedRows: Record<string, number> = {};
  if (isRecord(payload.removed_rows)) {
    for (const [key, value] of Object.entries(payload.removed_rows)) {
      if (typeof value === "number" && Number.isInteger(value) && value >= 0) removedRows[key] = value;
    }
  }
  return {
    ok: true,
    data: {
      resourceId: typeof payload.resource_id === "string" ? payload.resource_id : resource.resourceId,
      removedRows,
    },
  };
}

type ResourceTab = "general" | "assignments" | "capacity" | "rates" | "notes" | "usage";
type ResourceFilter = "all" | ResourceType;
type RateDraft = {
  rate: string;
  basis: ResourceRateBasis;
  currency: string;
  unit: string;
  effectiveFrom: string;
  effectiveTo: string;
  closeOpenSegment: boolean;
};

function emptyRateDraft(): RateDraft {
  return {
    rate: "",
    basis: "per_day",
    currency: "USD",
    unit: "",
    effectiveFrom: "",
    effectiveTo: "",
    closeOpenSegment: true,
  };
}

type PageState = {
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  rows: readonly ResourceRow[];
  selectedId: string | null;
  tab: ResourceTab;
  filter: ResourceFilter;
  collapsed: Set<string>;
  mode: "browse" | "create" | "edit";
  /** The delete confirmation is an explicit second step; no row disappears on one click. */
  deleteConfirm: boolean;
  busy: boolean;
  notice: { kind: "ok" | "error"; message: string } | null;
  draft: ResourceInput;
  rateDraft: RateDraft;
  /** Stored calendars in this project scope; the resource editor assigns by id. */
  calendars: readonly WorkspaceCalendarRecord[];
  calendarError: string | null;
  usageResourceId: string | null;
  usageStatus: "idle" | "loading" | "loaded" | "error";
  usageErrorCode: string | null;
  usagePeriods: readonly AssignmentPeriod[];
  usagePeriodsLoaded: boolean;
  usageResolutions: Map<string, CapacityResolution>;
  usageRequestToken: number;
  usageTimescale: ResourceUsageTimescale;
};

function emptyDraft(): ResourceInput {
  return {
    resourceId: "",
    name: "",
    resourceType: "labor",
    parentResourceId: null,
    calendarId: null,
    defaultUnitsPerTime: null,
    unitOfMeasure: null,
    email: null,
    isActive: true,
    notes: null,
  };
}

function draftFromMaster(master: ResourceMasterRecord): ResourceInput {
  return {
    resourceId: master.resourceId,
    name: master.name,
    resourceType: master.resourceType,
    parentResourceId: master.parentResourceId,
    calendarId: master.calendarId,
    defaultUnitsPerTime: master.defaultUnitsPerTime,
    unitOfMeasure: master.unitOfMeasure,
    email: master.email,
    isActive: master.isActive,
    notes: master.notes,
  };
}

/**
 * Repaint hooks for mounted Resource Activity Pages, so a preference change
 * reaches the live usage profile without dropping the selected resource.
 */
const resourcePageRefreshers = new WeakMap<HTMLElement, (options: ResourcePageOptions) => void>();

/**
 * Apply fresh page options to an already mounted page, mounting it when this is
 * the first call.
 */
export function updateWorkspaceResourcesPage(host: HTMLElement, options: ResourcePageOptions): void {
  // The workspace renderer keeps the node alive across a rebuild only while it
  // belongs to this project and locale, so a window left mounted from another
  // context still remounts fresh.
  host.dataset.pageProject = options.context.project_id;
  host.dataset.pageLocale = options.locale;
  const refresh = resourcePageRefreshers.get(host);
  if (!refresh) {
    mountWorkspaceResourcesPage(host, options);
    return;
  }
  refresh(options);
}

export function mountWorkspaceResourcesPage(host: HTMLElement, options: ResourcePageOptions): void {
  if (host.dataset.resourcesMounted === "true") return;
  host.dataset.resourcesMounted = "true";
  const { transport, context, locale } = options;
  let pagePresentation = options.presentation ?? DEFAULT_PRESENTATION;
  let pageCalendarMode: WorkspaceCalendarMode = options.calendarMode ?? "gregorian";
  const rateFormats = (): DisplayFormats => pagePresentation.formats;
  // One money form for the whole window: the register's cost columns and the Usage
  // profile print the same stored decimal through the Currency preference, so the
  // table cannot disagree with the tab beneath it.
  const money = (value: string | null): string =>
    value === null ? "—" : formatCostValue(value, rateFormats()) ?? value;
  /**
   * A stored day printed in the preferred form. The Dates tab is a display rule,
   * so only cells and messages go through here; the raw ISO stays in the `data-*`
   * attributes and in the `<input type="date">` values the write path reads.
   */
  const day = (value: string): string => formatDisplayDate(value, pageCalendarMode, pagePresentation.formats);
  const state: PageState = {
    status: "loading",
    errorCode: null,
    rows: [],
    selectedId: null,
    tab: "general",
    filter: "all",
    collapsed: new Set<string>(),
    mode: "browse",
    deleteConfirm: false,
    busy: false,
    notice: null,
    draft: emptyDraft(),
    rateDraft: emptyRateDraft(),
    calendars: [],
    calendarError: null,
    usageResourceId: null,
    usageStatus: "idle",
    usageErrorCode: null,
    usagePeriods: [],
    usagePeriodsLoaded: false,
    usageResolutions: new Map<string, CapacityResolution>(),
    usageRequestToken: 0,
    usageTimescale: "day",
  };

  const say = (en: string, fa: string): string => text(locale, en, fa);
  const currentProfileOptions = (): ProfileOptions => {
    try {
      return readProfileOptions(window.localStorage, context, "resource-usage");
    } catch {
      return { ...PROFILE_OPTIONS_DEFAULTS };
    }
  };
  const selected = (): ResourceRow | null => state.rows.find((row) => row.resourceId === state.selectedId) ?? null;
  const typeLabel = (type: ResourceType): string => type === "labor"
    ? say("Labor", "نیروی کار")
    : type === "nonlabor" ? say("Nonlabor", "غیر نیروی کار") : say("Material", "ماده");

  function visibleRows(): readonly ResourceRow[] {
    if (state.filter !== "all") {
      return state.rows.filter((row) => row.resourceType === state.filter);
    }
    const parentOf = new Map(state.rows.map((row) => [row.resourceId, row.parentResourceId]));
    return state.rows.filter((row) => {
      let parentId = row.parentResourceId;
      while (parentId) {
        if (state.collapsed.has(parentId)) return false;
        parentId = parentOf.get(parentId) ?? null;
      }
      return true;
    });
  }

  function renderRegister(): string {
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading the resource master, assignments, capacity and rates…", "در حال خواندن مستر منابع، تخصیص‌ها، ظرفیت و نرخ‌ها…"))}</div>`;
    }
    if (state.status === "error") {
      return `<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Resource records could not be read", "خواندن رکوردهای منبع ناموفق بود"))} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
    }
    if (!state.rows.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("No resource master, assignment, capacity or rate records are stored for this project.", "هیچ رکورد مستر منبع، تخصیص، ظرفیت یا نرخی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = visibleRows();
    if (!rows.length) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("No resource matches the selected type filter or every matching row is inside a collapsed branch.", "هیچ منبعی با فیلتر نوع انتخاب‌شده مطابقت ندارد یا همهٔ سطرهای منطبق داخل شاخهٔ جمع‌شده هستند."))}</div>`;
    }
    const body = rows.map((row) => {
      const active = row.resourceId === state.selectedId;
      const expanded = !state.collapsed.has(row.resourceId);
      const tree = `<div class="cp-resource-tree-cell" style="padding-inline-start:${row.depth * 14}px">${row.hasChildren
        ? `<button type="button" class="cp-resource-tree-toggle" data-resource-toggle="${escapeHtml(row.resourceId)}" aria-expanded="${expanded}" aria-label="${escapeHtml(expanded ? say("Collapse children", "جمع کردن زیرشاخه‌ها") : say("Expand children", "باز کردن زیرشاخه‌ها"))}">${expanded ? "−" : "+"}</button>`
        : `<span class="cp-resource-tree-spacer" aria-hidden="true"></span>`}<span class="cp-resource-tree-label">${row.name
        ? `<strong>${escapeHtml(row.name)}</strong><br><span>${escapeHtml(row.resourceId)}</span>`
        : `<strong>${escapeHtml(row.resourceId)}</strong><br><span>${escapeHtml(say("No master record", "بدون رکورد مستر"))}</span>`}</span></div>`;
      return `<tr data-resource-row data-resource-id="${escapeHtml(row.resourceId)}" tabindex="0" role="button" aria-selected="${active}" class="${active ? "is-selected" : ""}"><td>${tree}</td><td>${escapeHtml(row.resourceType ? typeLabel(row.resourceType) : "—")}</td><td>${row.assignments.length}</td><td>${escapeHtml(row.budgetedUnits ?? "—")}</td><td>${escapeHtml(money(row.plannedCost))}</td><td>${escapeHtml(money(row.actualCost))}</td><td>${escapeHtml(row.latestMaxUnits ?? "—")}</td><td>${row.rates.length}</td></tr>`;
    }).join("");
    return `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Resource", "منبع"))}</th><th>${escapeHtml(say("Type", "نوع"))}</th><th>${escapeHtml(say("Assignments", "تخصیص‌ها"))}</th><th>${escapeHtml(say("Budgeted Units", "واحد بودجه"))}</th><th>${escapeHtml(say("Planned Cost", "هزینه برنامه‌ای"))}</th><th>${escapeHtml(say("Actual Cost", "هزینه واقعی"))}</th><th>${escapeHtml(say("Latest Max Units", "آخرین حداکثر واحد"))}</th><th>${escapeHtml(say("Rates", "نرخ‌ها"))}</th></tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function field(label: string, value: string | null): string {
    return `<label>${escapeHtml(label)}<input readonly value="${escapeHtml(value ?? say("Not provided", "ارائه نشده"))}"></label>`;
  }

  function parentCandidates(editingId: string | null): readonly ResourceRow[] {
    if (!editingId) return state.rows;
    const descendants = new Set<string>([editingId]);
    let grew = true;
    while (grew) {
      grew = false;
      for (const row of state.rows) {
        if (row.parentResourceId && descendants.has(row.parentResourceId) && !descendants.has(row.resourceId)) {
          descendants.add(row.resourceId);
          grew = true;
        }
      }
    }
    return state.rows.filter((row) => !descendants.has(row.resourceId));
  }

  function calendarGroups(): readonly { id: string; name: string; versions: readonly string[]; kind: string }[] {
    const groups = new Map<string, { id: string; name: string; versions: string[]; kind: string }>();
    for (const calendar of state.calendars) {
      const existing = groups.get(calendar.calendarId);
      if (existing) {
        existing.versions.push(calendar.calendarVersion);
        continue;
      }
      groups.set(calendar.calendarId, {
        id: calendar.calendarId,
        name: calendar.name,
        versions: [calendar.calendarVersion],
        kind: calendar.kind,
      });
    }
    return [...groups.values()]
      .map((group) => ({ ...group, versions: [...group.versions].sort() }))
      .sort((left, right) => left.id.localeCompare(right.id));
  }

  function calendarLabel(calendarId: string): string {
    const group = calendarGroups().find((item) => item.id === calendarId);
    return group ? `${group.name} — ${group.id}` : calendarId;
  }

  function calendarInput(draft: ResourceInput): string {
    const groups = calendarGroups();
    if (!groups.length) {
      const hint = state.calendarError
        ? say(`Stored calendars could not be read (${state.calendarError}); enter an existing calendar id.`, `خواندن تقویم‌های ذخیره‌شده ناموفق بود (${state.calendarError})؛ شناسهٔ تقویم موجود را وارد کنید.`)
        : say("No calendar is stored in this project yet. The resource will use the project calendar until a calendar is assigned.", "هنوز تقویمی در این پروژه ذخیره نشده است. تا زمانی که تقویمی انتساب نیابد، منبع از تقویم پروژه استفاده می‌کند.");
      return `<label>${escapeHtml(say("Calendar", "تقویم"))}<input name="resource-calendar" value="${escapeHtml(draft.calendarId ?? "")}" list="cp-resource-calendar-ids" autocomplete="off"><datalist id="cp-resource-calendar-ids"></datalist></label><p class="cp-calendar-hint">${escapeHtml(hint)}</p>`;
    }
    const seen = new Set<string>();
    const options: string[] = [`<option value="">${escapeHtml(say("Project calendar (default)", "تقویم پروژه (پیش‌فرض)"))}</option>`];
    for (const group of groups) {
      seen.add(group.id);
      const selected = draft.calendarId === group.id ? " selected" : "";
      const versions = group.versions.join(", ");
      options.push(`<option value="${escapeHtml(group.id)}"${selected}>${escapeHtml(`${group.name} — ${group.id} (${versions})`)}</option>`);
    }
    if (draft.calendarId && !seen.has(draft.calendarId)) {
      options.push(`<option value="${escapeHtml(draft.calendarId)}" selected>${escapeHtml(`${draft.calendarId} (${say("not stored", "ذخیره نشده")})`)}</option>`);
    }
    return `<label>${escapeHtml(say("Calendar", "تقویم"))}<select name="resource-calendar">${options.join("")}</select></label><p class="cp-calendar-hint">${escapeHtml(say("Capacity follows the assigned calendar id; calendar versions are bound by the stored calendar facts and schedule runs.", "ظرفیت از شناسهٔ تقویم منتسب پیروی می‌کند؛ نسخه‌های تقویم توسط حقایق تقویم ذخیره‌شده و اجرای زمان‌بندی تعیین می‌شوند."))}</p>`;
  }

  function renderForm(editing: ResourceRow | null): string {
    const draft = state.draft;
    const parents = parentCandidates(editing?.resourceId ?? null);
    const options = [`<option value="">${escapeHtml(say("No parent (top level)", "بدون والد (سطح بالا)"))}</option>`]
      .concat(parents.map((row) => `<option value="${escapeHtml(row.resourceId)}" ${draft.parentResourceId === row.resourceId ? "selected" : ""}>${escapeHtml(row.name ? `${row.name} (${row.resourceId})` : row.resourceId)}</option>`))
      .join("");
    const typeOptions = RESOURCE_TYPES.map((type) => `<option value="${type}" ${draft.resourceType === type ? "selected" : ""}>${escapeHtml(typeLabel(type))}</option>`).join("");
    const idField = editing
      ? `<label>${escapeHtml(say("Resource ID", "شناسه منبع"))}<input readonly value="${escapeHtml(editing.resourceId)}"></label>`
      : `<label>${escapeHtml(say("Resource ID", "شناسه منبع"))}<input name="resource-id" value="${escapeHtml(draft.resourceId)}" required></label>`;
    return `<form ${editing ? "data-resource-edit-form" : "data-resource-create-form"} class="cp-calendar-fields">
      ${idField}
      <label>${escapeHtml(say("Resource Name", "نام منبع"))}<input name="resource-name" value="${escapeHtml(draft.name)}" required></label>
      <label>${escapeHtml(say("Resource Type", "نوع منبع"))}<select name="resource-type">${typeOptions}</select></label>
      <label>${escapeHtml(say("Parent Resource", "منبع والد"))}<select name="resource-parent">${options}</select></label>
      ${calendarInput(draft)}
      <label>${escapeHtml(say("Default Units per Time", "واحد پیش‌فرض در دوره"))}<input name="resource-units" value="${escapeHtml(draft.defaultUnitsPerTime ?? "")}" inputmode="decimal"></label>
      <label>${escapeHtml(say("Unit of Measure", "واحد اندازه‌گیری"))}<input name="resource-uom" value="${escapeHtml(draft.unitOfMeasure ?? "")}"></label>
      <label>${escapeHtml(say("E-mail", "ایمیل"))}<input name="resource-email" type="email" value="${escapeHtml(draft.email ?? "")}"></label>
      <label class="cp-resource-active"><input type="checkbox" name="resource-active" ${draft.isActive ? "checked" : ""}> ${escapeHtml(say("Active resource", "منبع فعال"))}</label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save changes", "ذخیره تغییرات") : say("Create resource", "ایجاد منبع"))}</button><button type="button" data-resource-action="cancel">${escapeHtml(say("Cancel", "لغو"))}</button></div>
    </form>`;
  }

  function renderGeneral(row: ResourceRow): string {
    const master = row.master;
    const aggregates = `
      ${field(say("Assignments", "تخصیص‌ها"), String(row.assignments.length))}
      ${field(say("Budgeted Units", "واحد بودجه"), row.budgetedUnits)}
      ${field(say("Planned Cost", "هزینه برنامه‌ای"), money(row.plannedCost))}
      ${field(say("Actual Cost", "هزینه واقعی"), money(row.actualCost))}
      ${field(say("Latest Max Units", "آخرین حداکثر واحد"), row.latestMaxUnits)}
      ${field(say("Capacity Effective From", "اعتبار ظرفیت از"), row.latestEffectiveFrom === null ? null : day(row.latestEffectiveFrom))}
      ${field(say("Currencies", "ارزها"), [...new Set(row.assignments.map((item) => item.currency).filter((value): value is string => !!value))].join(", ") || null)}`;
    if (!master) {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="general">
        <div class="cp-calendar-fields">
          ${field(say("Resource ID", "شناسه منبع"), row.resourceId)}
          ${field(say("Resource Master", "مستر منبع"), say("Not stored for this id", "برای این شناسه ذخیره نشده"))}
          ${aggregates}
        </div>
        <p class="cp-calendar-hint">${escapeHtml(say("Assignments, capacity and rates reference this resource id, but no resource master record is stored for it. Create a master with the same id to add its name, type, parent and calendar without changing the stored facts.", "تخصیص‌ها، ظرفیت و نرخ‌ها به این شناسه منبع ارجاع می‌دهند، اما رکورد مستری برای آن ذخیره نشده است. برای افزودن نام، نوع، والد و تقویم بدون تغییر حقایق ذخیره‌شده، مستری با همان شناسه ایجاد کنید."))}</p>
      </section>`;
    }
    return `<section class="cp-calendar-editor-panel" data-resource-panel="general">
      <div class="cp-calendar-fields">
        ${field(say("Resource ID", "شناسه منبع"), master.resourceId)}
        ${field(say("Resource Name", "نام منبع"), master.name)}
        ${field(say("Resource Type", "نوع منبع"), typeLabel(master.resourceType))}
        ${field(say("Parent Resource", "منبع والد"), master.parentResourceId)}
        ${field(say("Calendar", "تقویم"), master.calendarId ? calendarLabel(master.calendarId) : say("Project calendar (default)", "تقویم پروژه (پیش‌فرض)"))}
        ${field(say("Default Units per Time", "واحد پیش‌فرض در دوره"), master.defaultUnitsPerTime)}
        ${field(say("Unit of Measure", "واحد اندازه‌گیری"), master.unitOfMeasure)}
        ${field(say("E-mail", "ایمیل"), master.email)}
        ${field(say("Active", "فعال"), master.isActive ? say("Yes", "بله") : say("No", "خیر"))}
        ${field(say("Record Revision", "ویرایش رکورد"), String(master.recordRevision))}
        ${aggregates}
      </div>
      <div class="cp-calendar-panel-actions"><button type="button" data-resource-action="edit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Edit resource", "ویرایش منبع"))}</button><button type="button" data-resource-action="delete-confirm" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Delete resource", "حذف منبع"))}</button></div>
      ${state.deleteConfirm ? `<div class="cp-calendar-delete-confirm" data-resource-delete-confirm role="alert">
        <p>${escapeHtml(say("Delete this stored resource? The service refuses a resource that still has assignments, role links or child resources; clear those first. Capacity and rate facts owned by the resource are removed with it.", "این منبع ذخیره‌شده حذف شود؟ سرویس منبعی را که هنوز تخصیص، پیوند نقش یا منبع فرزند دارد رد می‌کند؛ ابتدا آن‌ها را بردارید. حقایق ظرفیت و نرخ متعلق به منبع همراه آن حذف می‌شوند."))}</p>
        <div class="cp-calendar-panel-actions"><button type="button" data-resource-action="delete" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Delete permanently", "حذف قطعی"))}</button><button type="button" data-resource-action="delete-cancel" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Cancel", "لغو"))}</button></div>
      </div>` : ""}
      <p class="cp-calendar-hint">${escapeHtml(say("Master fields come from the stored resource record; assignments, capacity and rates are separate stored facts. Latest Max Units is the most recently effective stored capacity segment, not a data-date resolution.", "فیلدهای مستر از رکورد ذخیره‌شدهٔ منبع می‌آیند؛ تخصیص‌ها، ظرفیت و نرخ‌ها حقایق ذخیره‌شدهٔ جداگانه‌اند. «آخرین حداکثر واحد» آخرین بازه ظرفیتی ذخیره‌شده و مؤثر است، نه نتیجه محاسبه در تاریخ داده."))}</p>
    </section>`;
  }

  function renderAssignments(row: ResourceRow): string {
    if (!row.assignments.length) {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="assignments"><div class="cp-calendar-empty">${escapeHtml(say("No assignment is stored for this resource.", "هیچ تخصیصی برای این منبع ذخیره نشده است."))}</div></section>`;
    }
    const rows = row.assignments.map((item) => `<tr><td>${escapeHtml(item.assignmentId)}</td><td>${escapeHtml(item.activityId)}</td><td>${escapeHtml(item.roleId ?? "—")}</td><td>${escapeHtml(item.units ?? "—")}</td><td>${escapeHtml(item.unit ?? "—")}</td><td>${escapeHtml(money(item.plannedCost))}</td><td>${escapeHtml(money(item.actualCost))}</td><td>${escapeHtml(item.isDriving === null ? "—" : item.isDriving ? say("Yes", "بله") : say("No", "خیر"))}</td></tr>`).join("");
    return `<section class="cp-calendar-editor-panel" data-resource-panel="assignments"><div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Assignment", "تخصیص"))}</th><th>${escapeHtml(say("Activity", "فعالیت"))}</th><th>${escapeHtml(say("Role", "نقش"))}</th><th>${escapeHtml(say("Budgeted Units", "واحد بودجه"))}</th><th>${escapeHtml(say("Unit", "واحد"))}</th><th>${escapeHtml(say("Planned Cost", "هزینه برنامه‌ای"))}</th><th>${escapeHtml(say("Actual Cost", "هزینه واقعی"))}</th><th>${escapeHtml(say("Driving", "تعیین‌کننده"))}</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
  }

  function renderCapacity(row: ResourceRow): string {
    if (!row.capacities.length) {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="capacity"><div class="cp-calendar-empty">${escapeHtml(say("No capacity segment is stored for this resource.", "هیچ بازه ظرفیتی برای این منبع ذخیره نشده است."))}</div></section>`;
    }
    const rows = row.capacities.map((segment) => `<tr><td>${escapeHtml(segment.maxUnits)}</td><td>${escapeHtml(segment.unitBasis)}</td><td>${escapeHtml(segment.hoursPerTimePeriod ?? "—")}</td><td>${escapeHtml(segment.unitsPerHour ?? "—")}</td><td>${escapeHtml(day(segment.effectiveFrom))}</td><td>${escapeHtml(segment.effectiveTo === null ? say("Open-ended", "بدون پایان") : day(segment.effectiveTo))}</td></tr>`).join("");
    return `<section class="cp-calendar-editor-panel" data-resource-panel="capacity"><div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Max Units", "حداکثر واحد"))}</th><th>${escapeHtml(say("Unit Basis", "مبنای واحد"))}</th><th>${escapeHtml(say("Hours per Time Period", "ساعت در دوره"))}</th><th>${escapeHtml(say("Units per Hour", "واحد در ساعت"))}</th><th>${escapeHtml(say("Effective From", "اعتبار از"))}</th><th>${escapeHtml(say("Effective To", "اعتبار تا"))}</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
  }

  function rateBasisLabel(basis: ResourceRateBasis): string {
    switch (basis) {
      case "per_unit": return say("Per unit", "به ازای واحد");
      case "per_hour": return say("Per hour", "به ازای ساعت");
      case "per_day": return say("Per day", "به ازای روز");
      default: return say("Lump sum", "مبلغ یکجا");
    }
  }

  function renderRates(row: ResourceRow): string {
    const draft = state.rateDraft;
    const table = row.rates.length
      ? `<div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Rate", "نرخ"))}</th><th>${escapeHtml(say("Basis", "مبنا"))}</th><th>${escapeHtml(say("Currency", "ارز"))}</th><th>${escapeHtml(say("Unit", "واحد"))}</th><th>${escapeHtml(say("Effective From", "اعتبار از"))}</th><th>${escapeHtml(say("Effective To", "اعتبار تا"))}</th></tr></thead><tbody>${row.rates.map((rate) => `<tr><td>${escapeHtml(money(rate.rate))}</td><td>${escapeHtml(rate.basis)}</td><td>${escapeHtml(rate.currency)}</td><td>${escapeHtml(rate.unit)}</td><td>${escapeHtml(day(rate.effectiveFrom))}</td><td>${escapeHtml(rate.effectiveTo === null ? say("Open-ended", "بدون پایان") : day(rate.effectiveTo))}</td></tr>`).join("")}</tbody></table></div>`
      : `<div class="cp-calendar-empty">${escapeHtml(say("No rate fact is stored for this resource.", "هیچ نرخ ذخیره‌شده‌ای برای این منبع وجود ندارد."))}</div>`;
    const basisOptions = RESOURCE_RATE_BASES.map((basis) => `<option value="${basis}" ${draft.basis === basis ? "selected" : ""}>${escapeHtml(rateBasisLabel(basis))}</option>`).join("");
    const form = `<form data-resource-rate-form class="cp-calendar-fields cp-resource-rate-form">
      <label>${escapeHtml(say("Rate", "نرخ"))}<input name="rate-value" value="${escapeHtml(draft.rate)}" inputmode="decimal" required></label>
      <label>${escapeHtml(say("Basis", "مبنا"))}<select name="rate-basis">${basisOptions}</select></label>
      <label>${escapeHtml(say("Currency", "ارز"))}<input name="rate-currency" value="${escapeHtml(draft.currency)}" required></label>
      <label>${escapeHtml(say("Unit", "واحد"))}<input name="rate-unit" value="${escapeHtml(draft.unit)}" required></label>
      <label>${escapeHtml(say("Effective From", "اعتبار از"))}<input type="date" name="rate-from" value="${escapeHtml(draft.effectiveFrom)}" required></label>
      <label>${escapeHtml(say("Effective To", "اعتبار تا"))}<input type="date" name="rate-to" value="${escapeHtml(draft.effectiveTo)}"></label>
      <label class="cp-resource-active"><input type="checkbox" name="rate-close" ${draft.closeOpenSegment ? "checked" : ""}> ${escapeHtml(say("Close the open-ended rate the day before", "بستن نرخ بدون پایان در روز قبل"))}</label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Add rate change", "افزودن تغییر نرخ"))}</button></div>
    </form>`;
    return `<section class="cp-calendar-editor-panel" data-resource-panel="rates">${table}${form}
      <p class="cp-calendar-hint" data-resource-rate-hint>${escapeHtml(say(
        "Each change appends an effective-dated rate fact; the previous open-ended rate ends the day before the new start when closing is selected. Stored assignment costs and schedule facts are not recalculated here.",
        "هر تغییر یک نرخ مؤثر-تاریخ‌دار جدید ثبت می‌کند؛ در صورت انتخاب بستن، نرخ بدون پایان قبلی در روز قبل از شروع جدید پایان می‌یابد. هزینه‌های ذخیره‌شدهٔ تخصیص و حقایق زمان‌بندی در اینجا بازمحاسبه نمی‌شوند.",
      ))}</p>
    </section>`;
  }

  function renderNotes(row: ResourceRow): string {
    if (!row.master) {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="notes"><div class="cp-calendar-empty">${escapeHtml(say("Notes belong to a stored resource master; create the master before entering comments.", "یادداشت‌ها متعلق به مستر ذخیره‌شدهٔ منبع هستند؛ پیش از ثبت توضیحات، مستر را ایجاد کنید."))}</div></section>`;
    }
    return `<section class="cp-calendar-editor-panel" data-resource-panel="notes">
      <form data-resource-notes-form class="cp-calendar-fields">
        <label>${escapeHtml(say("Notes", "یادداشت‌ها"))}<textarea name="resource-notes" rows="6" ${state.busy ? "disabled" : ""}>${escapeHtml(row.master.notes ?? "")}</textarea></label>
        <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save notes", "ذخیرهٔ یادداشت‌ها"))}</button></div>
      </form>
      <p class="cp-calendar-hint">${escapeHtml(say("Resource comments are stored on the resource master and saved through the same record revision as the other master fields.", "توضیحات منبع روی مستر منبع ذخیره می‌شوند و با همان ویرایش رکوردِ سایر فیلدهای مستر ذخیره می‌شوند."))}</p>
    </section>`;
  }

  function assignmentsById(): Map<string, AssignmentRecord> {
    const map = new Map<string, AssignmentRecord>();
    for (const row of state.rows) {
      for (const assignment of row.assignments) map.set(assignment.assignmentId, assignment);
    }
    return map;
  }

  function usageStatusLabel(status: ResourceUsageStatus): string {
    switch (status) {
      case "overallocated": return say("Overallocated", "اضافه‌تخصیص");
      case "within": return say("Within capacity", "در محدودهٔ ظرفیت");
      case "missing-rate": return say("Units/Time not stored", "واحد/زمان ذخیره نشده");
      case "partial-rate": return say("Some assignments lack Units/Time", "برخی تخصیص‌ها واحد/زمان ندارند");
      case "mixed-basis": return say("Mixed time bases — not compared", "مبناهای زمانی متفاوت — مقایسه نشد");
      case "missing-capacity": return say("No capacity stored for this date", "برای این تاریخ ظرفیتی ذخیره نشده");
      case "capacity-conflict": return say("Stored capacity segments conflict", "بازه‌های ظرفیت ذخیره‌شده تعارض دارند");
      default: return say("Capacity could not be resolved", "خواندن ظرفیت ناموفق بود");
    }
  }

  async function resolveCapacity(
    resourceId: string,
    period: string,
    basis: string,
    hoursPerTimePeriod: string,
  ): Promise<CapacityResolution> {
    const result = await transport.post<Record<string, unknown>, unknown>(
      `${resourcePath(context, "resource-capacities")}/${encodeURIComponent(resourceId)}/resolve`,
      {
        contract_version: RESOURCE_CAPACITY_READ_API_VERSION,
        period,
        basis,
        hours_per_time_period: hoursPerTimePeriod,
      },
      context,
    );
    if (!result.ok) {
      const code = result.error.code;
      if (code === "RESOURCE_CAPACITY_NOT_REGISTERED" || code === "CAPACITY_SEGMENT_NOT_EFFECTIVE") {
        return { status: "not-registered", capacity: null, basis: null, identity: null, source: null, errorCode: code };
      }
      if (code === "CAPACITY_SEGMENTS_OVERLAP") {
        return { status: "conflict", capacity: null, basis: null, identity: null, source: null, errorCode: code };
      }
      return { status: "error", capacity: null, basis: null, identity: null, source: null, errorCode: code };
    }
    const payload = result.data;
    if (!isRecord(payload) || payload.contract_version !== RESOURCE_CAPACITY_READ_API_VERSION || payload.kind !== "resource_capacity_value") {
      return { status: "error", capacity: null, basis: null, identity: null, source: null, errorCode: "INVALID_RESOURCE_CAPACITY_RESOLUTION" };
    }
    const capacity = typeof payload.capacity === "string"
      ? payload.capacity
      : typeof payload.capacity === "number" ? String(payload.capacity) : "";
    if (!/^-?\d+(\.\d+)?$/.test(capacity)) {
      return { status: "error", capacity: null, basis: null, identity: null, source: null, errorCode: "INVALID_RESOURCE_CAPACITY_VALUE" };
    }
    return {
      status: "resolved",
      capacity,
      basis: typeof payload.basis === "string" ? payload.basis : basis,
      identity: typeof payload.identity === "string" ? payload.identity : null,
      source: typeof payload.source === "string" ? payload.source : null,
      errorCode: null,
    };
  }

  async function ensureUsage(resourceId: string): Promise<void> {
    const token = ++state.usageRequestToken;
    state.usageResourceId = resourceId;
    state.usageStatus = "loading";
    state.usageErrorCode = null;
    render();
    if (!state.usagePeriodsLoaded) {
      const result = await loadAssignmentPeriods(transport, context);
      if (token !== state.usageRequestToken) return;
      if (!result.ok) {
        state.usageStatus = "error";
        state.usageErrorCode = result.error.code;
        render();
        return;
      }
      state.usagePeriods = result.data;
      state.usagePeriodsLoaded = true;
    }
    const groups = groupResourceUsagePeriods(state.usagePeriods, resourceId);
    const assignments = assignmentsById();
    const pending = new Map<string, { period: string; basis: string; hours: string }>();
    for (const group of groups) {
      const summary = summarizeResourceUsageRates(group, assignments);
      if (summary.state !== "comparable") continue;
      const key = resourceUsageResolveKey(group.periodStart, summary.basis, summary.hoursPerTimePeriod);
      if (!state.usageResolutions.has(key) && !pending.has(key)) {
        pending.set(key, { period: group.periodStart, basis: summary.basis, hours: summary.hoursPerTimePeriod });
      }
    }
    await Promise.all([...pending.entries()].map(async ([key, request]) => {
      const resolution = await resolveCapacity(resourceId, request.period, request.basis, request.hours);
      state.usageResolutions.set(key, resolution);
    }));
    if (token !== state.usageRequestToken) return;
    state.usageStatus = "loaded";
    render();
  }

  function renderUsage(row: ResourceRow): string {
    const heading = `<div class="cp-calendar-section-head"><strong>${escapeHtml(say("Stored usage and resolved availability", "استفادهٔ ذخیره‌شده و دسترس‌پذیری حل‌شده"))}</strong><span>${escapeHtml(row.resourceId)}</span></div>`;
    if (state.usageResourceId !== row.resourceId || state.usageStatus === "idle") {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="usage">${heading}<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading stored assignment periods and resolving availability…", "در حال خواندن دوره‌های ذخیره‌شدهٔ تخصیص و حل دسترس‌پذیری…"))}</div></section>`;
    }
    if (state.usageStatus === "loading") {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="usage">${heading}<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading stored assignment periods and resolving availability…", "در حال خواندن دوره‌های ذخیره‌شدهٔ تخصیص و حل دسترس‌پذیری…"))}</div></section>`;
    }
    if (state.usageStatus === "error") {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="usage">${heading}<div class="cp-calendar-empty" role="alert">${escapeHtml(say("Stored assignment periods could not be read", "خواندن دوره‌های ذخیره‌شدهٔ تخصیص ناموفق بود"))} (${escapeHtml(state.usageErrorCode ?? "unknown")})</div></section>`;
    }
    const groups = groupResourceUsagePeriods(state.usagePeriods, row.resourceId);
    if (!groups.length) {
      return `<section class="cp-calendar-editor-panel" data-resource-panel="usage">${heading}<div class="cp-calendar-empty" data-resource-usage-empty>${escapeHtml(say("No assignment period is stored for this resource, so usage and availability cannot be compared.", "هیچ دورهٔ تخصیصی برای این منبع ذخیره نشده است، بنابراین استفاده و دسترس‌پذیری قابل مقایسه نیستند."))}</div></section>`;
    }
    const entries: readonly ResourceUsageEntry[] = buildResourceUsage(groups, assignmentsById(), state.usageResolutions);
    const usageRow = (entry: ResourceUsageEntry): string => {
      // The stored rate keeps its own basis and hours; the preference supplies
      // only the form, and the demand cost the Currency form.
      const formats = rateFormats();
      const rate = formatStoredRate(entry.unitsPerTime, entry.basis, entry.hoursPerTimePeriod, formats);
      const cost = entry.demandCost === null ? null : formatCostValue(entry.demandCost, formats);
      return `<tr data-resource-usage-row data-period-start="${escapeHtml(entry.periodStart)}" data-status="${escapeHtml(entry.status)}"><td>${escapeHtml(day(entry.periodStart))}</td><td>${escapeHtml(entry.demandUnits ?? "—")}</td><td>${escapeHtml(cost ?? entry.demandCost ?? "—")}</td><td>${entry.assignmentIds.length}</td><td>${escapeHtml(rate ?? "—")}</td><td>${escapeHtml(entry.basis ?? "—")}</td><td>${escapeHtml(entry.capacity ?? "—")}</td><td>${escapeHtml(entry.excess ?? "—")}</td><td>${escapeHtml(usageStatusLabel(entry.status))}</td></tr>`;
    };
    const rows = entries.map(usageRow).join("");
    const overallocated = entries.filter((entry) => entry.status === "overallocated").length;
    const compared = entries.filter((entry) => entry.status === "overallocated" || entry.status === "within").length;
    const overallocatedStarts = new Set(
      entries.filter((entry) => entry.status === "overallocated").map((entry) => entry.periodStart),
    );
    const buckets = groupResourceUsageBuckets(groups, state.usageTimescale, overallocatedStarts);
    const maxDemand = buckets.reduce((highest, bucket) => {
      const value = bucket.demandUnits === null ? 0 : Number(bucket.demandUnits);
      return Number.isFinite(value) && value > highest ? value : highest;
    }, 0);
    const timescaleOptions: readonly [ResourceUsageTimescale, string][] = [
      ["day", say("Day", "روز")],
      ["week", say("Week", "هفته")],
      ["month", say("Month", "ماه")],
    ];
    const bars = buckets.map((bucket) => {
      const demand = bucket.demandUnits ?? "—";
      const numeric = bucket.demandUnits === null ? 0 : Number(bucket.demandUnits);
      const height = maxDemand > 0 && Number.isFinite(numeric) ? Math.max(2, Math.round((numeric / maxDemand) * 100)) : 0;
      // A day or week bar is captioned with the same dates the table row prints, so
      // the caption follows the Dates preference. A month bucket is a period label
      // rather than a date, so it keeps its year-month grouping; the stored ISO
      // values stay untouched in data-bucket-start and data-bucket-end.
      const from = day(bucket.bucketStart);
      const to = day(bucket.bucketEnd);
      const label = state.usageTimescale === "day"
        ? from
        : state.usageTimescale === "week"
          ? `${from} → ${to}`
          : bucket.bucketStart.slice(0, 7);
      const periods = bucket.periodStarts.length;
      const title = say(
        `${from} to ${to}: ${demand} stored units from ${periods} stored period(s)` +
          (bucket.overallocatedPeriods ? `, ${bucket.overallocatedPeriods} overallocated` : ""),
        `${from} تا ${to}: ${demand} واحد ذخیره‌شده از ${periods} دورهٔ ذخیره‌شده` +
          (bucket.overallocatedPeriods ? `، ${bucket.overallocatedPeriods} اضافه‌تخصیص` : ""),
      );
      return `<div class="cp-usage-bar${bucket.overallocatedPeriods ? " is-overallocated" : ""}" data-resource-usage-bar data-bucket-start="${escapeHtml(bucket.bucketStart)}" data-bucket-end="${escapeHtml(bucket.bucketEnd)}" data-demand="${escapeHtml(demand)}" data-periods="${periods}" title="${escapeHtml(title)}">
        <span class="cp-usage-bar-track"><span class="cp-usage-bar-fill" style="height:${height}%"></span></span>
        <span class="cp-usage-bar-value">${escapeHtml(demand)}</span>
        <span class="cp-usage-bar-label">${escapeHtml(label)}</span>
      </div>`;
    }).join("");
    const chartOptions = currentProfileOptions();
    const chartBackground = profileChartBackground(chartOptions);
    const chart = `<div class="cp-usage-chart-head"><strong>${escapeHtml(say("Stored usage profile", "نمای استفادهٔ ذخیره‌شده"))}</strong><label>${escapeHtml(say("Timescale", "مقیاس زمانی"))}<select data-resource-usage-timescale>${timescaleOptions.map(([value, label]) => `<option value="${value}" ${state.usageTimescale === value ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select></label></div>
      <div class="${profileChartClassName("cp-usage-chart", chartOptions)}" data-resource-usage-chart data-timescale="${state.usageTimescale}"${chartBackground ? ` style="${chartBackground}"` : ""} role="img" aria-label="${escapeHtml(say("Stored demand units per display bucket", "واحد تقاضای ذخیره‌شده در هر بازهٔ نمایش"))}">
        <div class="cp-usage-chart-bars">${bars}</div>
      </div>
      ${chartOptions.showLegend ? renderProfileLegend("resource-usage", locale) : ""}
      <p class="cp-calendar-hint" data-resource-usage-chart-hint>${escapeHtml(say(
        "Each bar sums the stored period values whose start falls in the bucket. A stored amount is never spread across days and no bucket width is inferred; overallocation is still evaluated per stored period in the table below.",
        "هر ستون مقادیر دوره‌های ذخیره‌شده‌ای را جمع می‌زند که شروع آن‌ها در آن بازه قرار دارد. مقدار ذخیره‌شده هرگز در روزها پخش نمی‌شود و عرض بازه استنتاج نمی‌گردد؛ اضافه‌تخصیص همچنان برای هر دورهٔ ذخیره‌شده در جدول زیر ارزیابی می‌شود.",
      ))}</p>`;
    return `<section class="cp-calendar-editor-panel" data-resource-panel="usage">
      ${chart}
      <div class="cp-register-table-wrap"><table><thead><tr><th>${escapeHtml(say("Period Start", "شروع دوره"))}</th><th>${escapeHtml(say("Stored Demand Units", "واحد تقاضای ذخیره‌شده"))}</th><th>${escapeHtml(say("Stored Cost", "هزینهٔ ذخیره‌شده"))}</th><th>${escapeHtml(say("Assignments", "تخصیص‌ها"))}</th><th>${escapeHtml(say("Units/Time", "واحد/زمان"))}</th><th>${escapeHtml(say("Basis", "مبنا"))}</th><th>${escapeHtml(say("Resolved Max Units", "حداکثر واحد حل‌شده"))}</th><th>${escapeHtml(say("Excess", "مازاد"))}</th><th>${escapeHtml(say("Status", "وضعیت"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="cp-calendar-hint" data-resource-usage-summary>${escapeHtml(say(
        `${entries.length} stored period(s) · ${compared} compared · ${overallocated} overallocated.`,
        `${entries.length} دورهٔ ذخیره‌شده · ${compared} مقایسه‌شده · ${overallocated} اضافه‌تخصیص.`,
      ))}</p>
      <p class="cp-calendar-hint" data-resource-usage-hint>${escapeHtml(say(
        "Demand Units/Time and stored period amounts come from assignment facts. Max Units is resolved by the project service for each period start from the stored effective-dated capacity segment, converted to the demand's time basis and hours definition. Different time bases are never combined, and no scheduler or leveling pass runs here.",
        "واحد/زمان تقاضا و مقادیر دوره‌های ذخیره‌شده از حقایق تخصیص می‌آیند. حداکثر واحد توسط سرویس پروژه برای هر شروع دوره از بازهٔ ظرفیت مؤثر-تاریخ‌دار ذخیره‌شده حل می‌شود و به مبنای زمانی و تعریف ساعت تقاضا تبدیل می‌گردد. مبناهای زمانی متفاوت هرگز با هم جمع نمی‌شوند و هیچ اجرای زمان‌بندی یا تراز منابعی در اینجا انجام نمی‌شود.",
      ))}</p>
    </section>`;
  }

  function renderDetails(): string {
    if (state.mode === "create") return renderForm(null);
    const row = selected();
    if (!row) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("Select a resource in the register to read its stored master record, assignments, capacity and rates.", "برای خواندن رکورد مستر، تخصیص‌ها، ظرفیت و نرخ‌های ذخیره‌شده، یک منبع را از فهرست انتخاب کنید."))}</div>`;
    }
    if (state.mode === "edit") {
      if (!row.master) {
        return `<div class="cp-calendar-empty">${escapeHtml(say("This resource id has no stored master record to edit.", "این شناسه منبع رکورد مستر ذخیره‌شده‌ای برای ویرایش ندارد."))}</div>`;
      }
      return renderForm(row);
    }
    const tabs: readonly [ResourceTab, string][] = [
      ["general", say("General", "عمومی")],
      ["assignments", say("Assignments", "تخصیص‌ها")],
      ["capacity", say("Capacity", "ظرفیت")],
      ["rates", say("Rates", "نرخ‌ها")],
      ["notes", say("Notes", "یادداشت‌ها")],
      ["usage", say("Usage", "استفاده")],
    ];
    const panel = state.tab === "general" ? renderGeneral(row)
      : state.tab === "assignments" ? renderAssignments(row)
        : state.tab === "capacity" ? renderCapacity(row)
          : state.tab === "rates" ? renderRates(row)
            : state.tab === "notes" ? renderNotes(row) : renderUsage(row);
    return `<div class="cp-calendar-editor-tabs" role="tablist">${tabs.map(([key, label]) => `<button type="button" role="tab" data-resource-tab="${key}" aria-selected="${state.tab === key}" class="${state.tab === key ? "is-active" : ""}">${escapeHtml(label)}</button>`).join("")}</div><div class="cp-calendar-editor-content">${panel}</div>`;
  }

  resourcePageRefreshers.set(host, (next) => {
    const presentation = next.presentation ?? DEFAULT_PRESENTATION;
    const calendarMode = next.calendarMode ?? "gregorian";
    /* The old guard compared the formats object only, so a project switch that moved
       the calendar without touching a preference left every date in the previous
       calendar's reading. */
    if (presentation.formats === pagePresentation.formats && calendarMode === pageCalendarMode) return;
    pagePresentation = presentation;
    pageCalendarMode = calendarMode;
    render();
  });

  function render(): void {
    const row = selected();
    const filterOptions: readonly [ResourceFilter, string][] = [
      ["all", say("All resource types", "همهٔ انواع منبع")],
      ["labor", typeLabel("labor")],
      ["nonlabor", typeLabel("nonlabor")],
      ["material", typeLabel("material")],
    ];
    host.innerHTML = `<div class="cp-calendar-window-toolbar">
        <strong>${escapeHtml(say("Resource Register", "فهرست منابع"))}</strong>
        <div>
          <label class="cp-resource-filter">${escapeHtml(say("Type", "نوع"))}<select data-resource-filter>${filterOptions.map(([value, label]) => `<option value="${value}" ${state.filter === value ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select></label>
          <button type="button" data-resource-action="new" ${state.busy ? "disabled" : ""}>${escapeHtml(say("New Resource", "منبع جدید"))}</button>
          <button type="button" data-resource-action="reload" ${state.status === "loading" || state.busy ? "disabled" : ""}>${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button>
        </div>
      </div>
      <div class="cp-calendar-window-layout">
        <section class="cp-calendar-register">
          <div class="cp-calendar-section-head"><strong>${escapeHtml(say("Project Resources", "منابع پروژه"))}</strong><span>${state.rows.length}</span></div>
          ${renderRegister()}
        </section>
        <section class="cp-calendar-editor">
          <div class="cp-calendar-section-head"><strong>${escapeHtml(say("Resource Details", "جزئیات منبع"))}</strong><span>${row ? escapeHtml(row.name ?? row.resourceId) : escapeHtml(say("No selection", "بدون انتخاب"))}</span></div>
          ${renderDetails()}
        </section>
      </div>
      ${state.notice ? `<p class="cp-calendar-notice" data-resource-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}`;
  }

  async function reload(keepSelection: string | null): Promise<void> {
    state.usageRequestToken += 1;
    state.usageStatus = "idle";
    state.usageResourceId = null;
    state.usagePeriods = [];
    state.usagePeriodsLoaded = false;
    state.usageResolutions.clear();
    state.status = "loading";
    render();
    const [result, calendarResult] = await Promise.all([
      loadResourceWorkspace(transport, context),
      loadCalendarCatalogue(transport, context),
    ]);
    if (calendarResult.ok) {
      state.calendars = calendarResult.data;
      state.calendarError = null;
    } else {
      state.calendars = [];
      state.calendarError = calendarResult.error.code;
    }
    if (result.ok) {
      state.status = "loaded";
      state.errorCode = null;
      state.rows = buildResourceRows(result.data.assignments, result.data.capacities, result.data.rates, result.data.resources);
      state.selectedId = keepSelection && state.rows.some((row) => row.resourceId === keepSelection) ? keepSelection : null;
    } else {
      state.status = "error";
      state.errorCode = result.error.code;
      state.rows = [];
      state.selectedId = null;
    }
    render();
    if (state.tab === "usage" && state.selectedId) {
      void ensureUsage(state.selectedId);
    }
  }

  function readDraft(form: HTMLFormElement): ResourceInput {
    const data = new FormData(form);
    const value = (name: string): string => String(data.get(name) ?? "").trim();
    const type = value("resource-type") as ResourceType;
    return {
      resourceId: state.mode === "edit" ? state.draft.resourceId : value("resource-id"),
      name: value("resource-name"),
      resourceType: RESOURCE_TYPES.includes(type) ? type : "labor",
      parentResourceId: value("resource-parent") || null,
      calendarId: value("resource-calendar") || null,
      defaultUnitsPerTime: value("resource-units") || null,
      unitOfMeasure: value("resource-uom") || null,
      email: value("resource-email") || null,
      isActive: data.get("resource-active") === "on",
      notes: state.draft.notes,
    };
  }

  host.addEventListener("click", async (event) => {
    const target = event.target as HTMLElement;
    const toggle = target.closest<HTMLElement>("[data-resource-toggle]");
    if (toggle?.dataset.resourceToggle) {
      const resourceId = toggle.dataset.resourceToggle;
      if (state.collapsed.has(resourceId)) state.collapsed.delete(resourceId);
      else state.collapsed.add(resourceId);
      render();
      return;
    }
    const row = target.closest<HTMLElement>("[data-resource-row]");
    if (row?.dataset.resourceId) {
      state.selectedId = row.dataset.resourceId;
      state.tab = "general";
      state.mode = "browse";
      state.deleteConfirm = false;
      state.notice = null;
      state.rateDraft = emptyRateDraft();
      render();
      return;
    }
    const tab = target.closest<HTMLElement>("[data-resource-tab]")?.dataset.resourceTab as ResourceTab | undefined;
    if (tab) {
      state.tab = tab;
      state.deleteConfirm = false;
      const current = selected();
      if (tab === "usage" && current) {
        void ensureUsage(current.resourceId);
      }
      render();
      return;
    }
    const action = target.closest<HTMLElement>("[data-resource-action]")?.dataset.resourceAction;
    if (!action) return;
    if (action === "new") {
      state.mode = "create";
      state.draft = emptyDraft();
      state.notice = null;
      state.deleteConfirm = false;
      state.tab = "general";
      render();
      return;
    }
    if (action === "cancel") {
      state.mode = "browse";
      state.notice = null;
      state.deleteConfirm = false;
      render();
      return;
    }
    if (action === "edit") {
      const current = selected();
      if (!current?.master) return;
      state.mode = "edit";
      state.draft = draftFromMaster(current.master);
      state.notice = null;
      state.deleteConfirm = false;
      render();
      return;
    }
    if (action === "delete-confirm") {
      const current = selected();
      if (!current?.master || current.master.recordRevision < 1) return;
      state.deleteConfirm = true;
      state.notice = null;
      render();
      return;
    }
    if (action === "delete-cancel") {
      state.deleteConfirm = false;
      render();
      return;
    }
    if (action === "delete") {
      const current = selected();
      if (!current?.master || state.busy) return;
      const targetResource = current.master;
      state.busy = true;
      state.deleteConfirm = false;
      render();
      const result = await deleteResource(transport, context, targetResource);
      state.busy = false;
      if (result.ok) {
        await reload(null);
        const removed = Object.entries(result.data.removedRows)
          .filter(([, count]) => count > 0)
          .map(([key, count]) => `${key}: ${count}`)
          .join(", ");
        state.notice = {
          kind: "ok",
          message: `${say("Resource deleted", "منبع حذف شد")}: ${targetResource.resourceId}${removed ? ` — ${removed}` : ""}`,
        };
      } else {
        const details = result.error.details;
        const dependencies = isRecord(details) && isRecord(details.dependencies) ? details.dependencies : details;
        state.notice = {
          kind: "error",
          message: resourceDeleteErrorNotice(result.error.code, locale, dependencies),
        };
      }
      render();
      return;
    }
    if (action === "reload") {
      void reload(state.selectedId);
    }
  });

  host.addEventListener("contextmenu", (event) => {
    const target = event.target as HTMLElement | null;
    const chart = target && typeof target.closest === "function"
      ? target.closest<HTMLElement>("[data-resource-usage-chart]")
      : null;
    if (!chart) return;
    event.preventDefault();
    const point = event as MouseEvent;
    const fallback = anchorPoint(chart);
    openContextMenu({
      x: Number.isFinite(point.clientX) ? point.clientX : fallback.x,
      y: Number.isFinite(point.clientY) ? point.clientY : fallback.y,
      anchor: chart,
      focusFirst: false,
      kind: "resource-usage-profile",
      label: say("Resource Usage Profile", "نیم‌رخ مصرف منابع"),
      direction: locale.split("-")[0] === "fa" ? "rtl" : "ltr",
      items: profileOptionsMenuItems("resource-usage", locale),
      onCommand: () => {
        openProfileOptionsDialog({
          host,
          surface: "resource-usage",
          locale,
          options: currentProfileOptions(),
          onApply: ({ options }) => {
            try {
              storeProfileOptions(window.localStorage, context, "resource-usage", options);
            } catch {
              // Presentation-only preference; the choice still applies to this render.
            }
            render();
          },
        });
      },
    });
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    if (target.matches("[data-resource-usage-timescale]")) {
      const value = target.value as ResourceUsageTimescale;
      state.usageTimescale = RESOURCE_USAGE_TIMESCALES.includes(value) ? value : "day";
      render();
      return;
    }
    if (target.matches("[data-resource-filter]")) {
      state.filter = (target as HTMLSelectElement).value as ResourceFilter;
      render();
      return;
    }
    if (target.name) {
      const draft = { ...state.draft };
      if (target.name === "resource-id") draft.resourceId = target.value;
      if (target.name === "resource-name") draft.name = target.value;
      if (target.name === "resource-type") draft.resourceType = target.value as ResourceType;
      if (target.name === "resource-parent") draft.parentResourceId = target.value || null;
      if (target.name === "resource-calendar") draft.calendarId = target.value || null;
      if (target.name === "resource-units") draft.defaultUnitsPerTime = target.value || null;
      if (target.name === "resource-uom") draft.unitOfMeasure = target.value || null;
      if (target.name === "resource-email") draft.email = target.value || null;
      if (target.name === "resource-active") draft.isActive = (target as HTMLInputElement).checked;
      state.draft = draft;
    }
  });

  host.addEventListener("input", (event) => {
    const target = event.target as HTMLInputElement;
    if (!target.name) return;
    const draft = { ...state.draft };
    if (target.name === "resource-id") draft.resourceId = target.value;
    if (target.name === "resource-name") draft.name = target.value;
    if (target.name === "resource-calendar") draft.calendarId = target.value || null;
    if (target.name === "resource-units") draft.defaultUnitsPerTime = target.value || null;
    if (target.name === "resource-uom") draft.unitOfMeasure = target.value || null;
    if (target.name === "resource-email") draft.email = target.value || null;
    state.draft = draft;
  });

  host.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const row = (event.target as HTMLElement).closest<HTMLElement>("[data-resource-row]");
    if (!row?.dataset.resourceId) return;
    event.preventDefault();
    state.selectedId = row.dataset.resourceId;
    state.tab = "general";
    state.mode = "browse";
    state.notice = null;
    render();
  });

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement;
    if (form.matches("[data-resource-notes-form]")) {
      event.preventDefault();
      if (state.busy) return;
      const current = selected();
      if (!current?.master) return;
      const data = new FormData(form);
      const notes = String(data.get("resource-notes") ?? "");
      const input: ResourceInput = {
        ...draftFromMaster(current.master),
        notes: notes.trim() ? notes : null,
      };
      void (async () => {
        state.busy = true;
        render();
        const result = await updateResource(transport, context, current.master as ResourceMasterRecord, input);
        state.busy = false;
        if (!result.ok) {
          state.notice = { kind: "error", message: resourceSaveErrorNotice(result.error.code, false, locale) };
          render();
          return;
        }
        state.notice = {
          kind: "ok",
          message: say("Resource notes saved.", "یادداشت‌های منبع ذخیره شد."),
        };
        await reload(current.resourceId);
        render();
      })();
      return;
    }
    if (form.matches("[data-resource-rate-form]")) {
      event.preventDefault();
      if (state.busy) return;
      const current = selected();
      if (!current) return;
      const data = new FormData(form);
      const basisText = String(data.get("rate-basis") ?? "");
      const input: ResourceRateInput = {
        rate: String(data.get("rate-value") ?? "").trim(),
        basis: isResourceRateBasis(basisText) ? basisText : "per_day",
        currency: String(data.get("rate-currency") ?? "").trim(),
        unit: String(data.get("rate-unit") ?? "").trim(),
        effectiveFrom: String(data.get("rate-from") ?? ""),
        effectiveTo: String(data.get("rate-to") ?? "") || null,
        closeOpenSegment: data.get("rate-close") === "on",
      };
      state.rateDraft = {
        ...input,
        effectiveTo: input.effectiveTo ?? "",
      };
      void (async () => {
        state.busy = true;
        render();
        const result = await saveResourceRate(transport, context, current.resourceId, input);
        state.busy = false;
        if (!result.ok) {
          state.notice = { kind: "error", message: resourceRateErrorNotice(result.error.code, locale) };
          render();
          return;
        }
        /* The confirmation repeats what the table now shows, so it is printed through
           the same Currency and Dates forms instead of quoting the raw payload. */
        const superseded = result.data.superseded?.effectiveTo
          ? say(
              ` The previous open-ended rate now ends ${day(result.data.superseded.effectiveTo)}.`,
              ` نرخ بدون پایان قبلی اکنون در ${day(result.data.superseded.effectiveTo)} پایان می‌یابد.`,
            )
          : "";
        state.notice = {
          kind: "ok",
          message: say(
            `Rate ${money(result.data.rate.rate)} stored effective ${day(result.data.rate.effectiveFrom)}.`,
            `نرخ ${money(result.data.rate.rate)} با اعتبار از ${day(result.data.rate.effectiveFrom)} ذخیره شد.`,
          ) + superseded,
        };
        state.rateDraft = emptyRateDraft();
        await reload(current.resourceId);
      })();
      return;
    }
    const creating = form.matches("[data-resource-create-form]");
    const editing = form.matches("[data-resource-edit-form]");
    if (!creating && !editing) return;
    event.preventDefault();
    if (state.busy) return;
    const row = selected();
    if (editing && !row?.master) return;
    const input = readDraft(form);
    state.draft = input;
    void (async () => {
      state.busy = true;
      render();
      const result = creating
        ? await createResource(transport, context, input)
        : await updateResource(transport, context, (row as ResourceRow).master as ResourceMasterRecord, input);
      state.busy = false;
      if (!result.ok) {
        state.mode = creating ? "create" : "edit";
        state.notice = {
          kind: "error",
          message: resourceSaveErrorNotice(result.error.code, creating, locale),
        };
        render();
        return;
      }
      state.notice = {
        kind: "ok",
        message: creating
          ? say(`Resource ${result.data.resourceId} created.`, `منبع ${result.data.resourceId} ایجاد شد.`)
          : say(`Resource ${result.data.resourceId} saved.`, `منبع ${result.data.resourceId} ذخیره شد.`),
      };
      state.mode = "browse";
      await reload(result.data.resourceId);
    })();
  });

  void reload(null);
}
