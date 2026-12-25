import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { ADMIN_API_VERSION } from "./workspace-administration.js";
import type { AssignmentRecord } from "./workspace-assignments.js";
import {
  createWizardFieldNames,
  createWizardStepCount,
  createWizardSteps,
} from "./workspace-create-wizard.js";
import { DEFAULT_PRESENTATION, normalizeFormats } from "./workspace-presentation.js";
import {
  RESOURCE_API_VERSION,
  RESOURCE_RATE_WRITE_API_VERSION,
  buildResourceRatePayload,
  buildResourceRows,
  createResource,
  loadResourceWorkspace,
  parseCapacitySegment,
  parseRateFact,
  mountWorkspaceResourcesPage,
  parseResourceMaster,
  resourceRateErrorNotice,
  resourceSaveErrorNotice,
  saveResourceRate,
  sumDecimal,
  updateResource,
  type ResourceCapacitySegment,
  type ResourceInput,
  type ResourceMasterRecord,
  type ResourceRateFact,
  type ResourceRateInput,
} from "./workspace-resources.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };
const RESOURCES_PATH = "/api/projects/project-1/p6/resources";

function assignment(overrides: Partial<AssignmentRecord> = {}): AssignmentRecord {
  return {
    assignmentId: "AS-1",
    activityId: "A100",
    resourceId: "RPS-CIVIL-CREW",
    roleId: null,
    units: "8.0",
    actualUnits: null,
    remainingUnits: null,
    plannedCost: "1200.50",
    actualCost: "300",
    remainingCost: null,
    unit: "hour",
    currency: "USD",
    calendarId: "CUBI-RPS-CAL",
    calendarVersion: null,
    note: null,
    isDriving: null,
    unitsPerTime: null,
    unitsPerTimePeriod: null,
    hoursPerUnitsTimePeriod: null,
    ...overrides,
  };
}

function segment(overrides: Partial<ResourceCapacitySegment> = {}): ResourceCapacitySegment {
  return {
    resourceId: "RPS-CIVIL-CREW",
    identity: "RPS-CIVIL-CREW",
    maxUnits: "8",
    unitBasis: "day",
    hoursPerTimePeriod: "8",
    unitsPerHour: null,
    effectiveFrom: "2026-09-21",
    effectiveTo: "2026-10-14",
    source: "preview-fixture:RPS-rev7-capacity-1",
    ...overrides,
  };
}

function rate(overrides: Partial<ResourceRateFact> = {}): ResourceRateFact {
  return {
    resourceId: "RPS-CIVIL-CREW",
    identity: "RPS-CIVIL-CREW",
    rate: "480.00",
    basis: "per_day",
    currency: "USD",
    unit: "crew-day",
    effectiveFrom: "2026-09-21",
    effectiveTo: "2026-10-14",
    source: "preview-fixture:RPS-rev7-rate-1",
    ...overrides,
  };
}

function master(overrides: Partial<ResourceMasterRecord> = {}): ResourceMasterRecord {
  return {
    resourceId: "RPS-CIVIL-CREW",
    name: "Riverside Civil Crew",
    resourceType: "labor",
    parentResourceId: null,
    calendarId: "CUBI-RPS-CAL",
    defaultUnitsPerTime: "8",
    unitOfMeasure: "crew",
    email: null,
    isActive: true,
    recordRevision: 1,
    ...overrides,
  };
}

function input(overrides: Partial<ResourceInput> = {}): ResourceInput {
  return {
    resourceId: "RPS-CRANE",
    name: "Tower Crane",
    resourceType: "nonlabor",
    parentResourceId: "RPS-CIVIL-CREW",
    calendarId: null,
    defaultUnitsPerTime: "4.5",
    unitOfMeasure: null,
    email: "crew@example.test",
    isActive: false,
    ...overrides,
  };
}

function capacityDto(capacity: ResourceCapacitySegment, kind = "resource_capacity_segment") {
  return {
    contract_version: "p6-resource-capacity-read-api.v1",
    kind,
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    capacity: {
      resource_id: capacity.resourceId,
      identity: capacity.identity,
      max_units: capacity.maxUnits,
      unit_basis: capacity.unitBasis,
      hours_per_time_period: capacity.hoursPerTimePeriod,
      units_per_hour: capacity.unitsPerHour,
      effective_from: capacity.effectiveFrom,
      effective_to: capacity.effectiveTo,
      source: capacity.source,
    },
  };
}

function rateDto(fact: ResourceRateFact) {
  return {
    resource_id: fact.resourceId,
    identity: fact.identity,
    rate: fact.rate,
    basis: fact.basis,
    currency: fact.currency,
    unit: fact.unit,
    effective_from: fact.effectiveFrom,
    effective_to: fact.effectiveTo,
    source: fact.source,
  };
}

function resourceDto(record: ResourceMasterRecord) {
  return {
    contract_version: RESOURCE_API_VERSION,
    kind: "p6_resource",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    resource: {
      resource_id: record.resourceId,
      name: record.name,
      resource_type: record.resourceType,
      parent_resource_id: record.parentResourceId,
      calendar_id: record.calendarId,
      default_units_per_time: record.defaultUnitsPerTime,
      unit_of_measure: record.unitOfMeasure,
      email: record.email,
      is_active: record.isActive,
      record_revision: record.recordRevision,
    },
  };
}

function resourceList(...records: ResourceMasterRecord[]) {
  return { contract_version: RESOURCE_API_VERSION, resources: records.map(resourceDto) };
}

const ASSIGNMENT_DTO = {
  assignment_id: "AS-1",
  activity_id: "A100",
  resource_id: "RPS-CIVIL-CREW",
  role_id: null,
  units: "8.0",
  actual_units: null,
  remaining_units: null,
  planned_cost: "1200.50",
  actual_cost: "300",
  remaining_cost: null,
  unit: "hour",
  currency: "USD",
  calendar_id: "CUBI-RPS-CAL",
  calendar_version: null,
  note: null,
  is_driving: null,
  units_per_time: null,
  units_per_time_period: null,
  hours_per_units_time_period: null,
};

function assignmentDto(assignmentValue: Record<string, unknown> = ASSIGNMENT_DTO) {
  return {
    contract_version: "p6-resource-read-api.v1",
    kind: "resource_assignment",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    assignment: assignmentValue,
  };
}

/**
 * The Admin Preferences row the usage panel reads for the General tab's Starting Day of
 * Week (G57535-02 ch. 12 printed p. 5). Blank is the state an unset tab leaves, which is
 * what every test below uses so its buckets stay the Monday ones already pinned.
 */
function preferencesDto(overrides: Record<string, unknown> = {}) {
  return {
    contract_version: ADMIN_API_VERSION,
    currency: "USD",
    unit_of_measure: "day",
    date_display: "gregorian",
    decimal_places: 2,
    fiscal_year_start_month: 1,
    week_start_day: "",
    revision: 3,
    ...overrides,
  };
}

type PostCall = { path: string; request: unknown };

function transportWith(
  routes: Record<string, ApiResult<unknown>>,
  gets: string[] = [],
  postRoutes: Record<string, (request: unknown) => ApiResult<unknown>> = {},
  posts: PostCall[] = [],
): ApiTransport {
  return {
    async get<T>(path: string): Promise<ApiResult<T>> {
      gets.push(path);
      const result = routes[path];
      if (!result) throw new Error(`unexpected GET ${path}`);
      return result as ApiResult<T>;
    },
    async post<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
      posts.push({ path, request });
      const handler = postRoutes[path];
      if (!handler) throw new Error(`unexpected POST ${path}`);
      return handler(request) as ApiResult<TResponse>;
    },
  };
}

test("sumDecimal keeps exact decimal addition instead of float rounding", () => {
  assert.equal(sumDecimal(["0.1", "0.2"]), "0.3");
  assert.equal(sumDecimal(["8.0", "2.5"]), "10.5");
  assert.equal(sumDecimal(["1200.50", "300", "0.005"]), "1500.505");
  assert.equal(sumDecimal(["-2.5", "1"]), "-1.5");
  assert.equal(sumDecimal(["10.00", "-10"]), "0");
  assert.equal(sumDecimal([]), null);
  assert.equal(sumDecimal([null, null]), null);
});

test("capacity, rate and resource master parsers keep the stored contract fields", () => {
  assert.deepEqual(parseCapacitySegment(capacityDto(segment())), segment());
  assert.deepEqual(parseRateFact(rateDto(rate())), rate());
  assert.deepEqual(parseResourceMaster(resourceDto(master()).resource), master());

  assert.throws(() => parseCapacitySegment(capacityDto(segment(), "resource_capacity_profile")), /INVALID_RESOURCE_CAPACITY/);
  assert.throws(() => parseCapacitySegment({ kind: "resource_capacity_segment" }), /INVALID_RESOURCE_CAPACITY/);
  assert.throws(() => parseRateFact({ ...rateDto(rate()), rate: "free" }), /INVALID_RESOURCE_RATE/);
  assert.throws(() => parseResourceMaster({ ...resourceDto(master()).resource, resource_type: "equipment" }), /INVALID_RESOURCE_RECORD/);
  assert.throws(() => parseResourceMaster({ ...resourceDto(master()).resource, is_active: "yes" }), /INVALID_RESOURCE_RECORD/);
  assert.throws(() => parseResourceMaster({ ...resourceDto(master()).resource, record_revision: -1 }), /INVALID_RESOURCE_RECORD/);
  assert.throws(() => parseResourceMaster({ ...resourceDto(master()).resource, default_units_per_time: "many" }), /INVALID_RESOURCE_RECORD/);
});

test("buildResourceRows groups facts per resource and reports the latest stored capacity segment", () => {
  const rows = buildResourceRows(
    [
      assignment({ assignmentId: "AS-1", units: "8.0", plannedCost: "1200.50", actualCost: "300" }),
      assignment({ assignmentId: "AS-2", units: "2.5", plannedCost: "400.25", actualCost: null }),
      assignment({ assignmentId: "AS-3", resourceId: "NSE-DESIGN-TEAM", units: "4", plannedCost: "100", actualCost: "0", currency: "IRR", calendarId: null }),
    ],
    [
      segment({ effectiveFrom: "2026-09-21", effectiveTo: "2026-10-14", maxUnits: "8" }),
      segment({ effectiveFrom: "2026-10-15", effectiveTo: null, maxUnits: "12" }),
      segment({ resourceId: "NSE-DESIGN-TEAM", identity: "NSE-DESIGN-TEAM", effectiveFrom: "2027-02-02", effectiveTo: null, maxUnits: "4" }),
    ],
    [
      rate({ effectiveFrom: "2026-09-21", effectiveTo: "2026-10-14", rate: "480.00" }),
      rate({ effectiveFrom: "2026-10-15", effectiveTo: null, rate: "525.00" }),
    ],
  );

  assert.deepEqual(rows.map((row) => row.resourceId), ["NSE-DESIGN-TEAM", "RPS-CIVIL-CREW"]);
  const crew = rows[1];
  assert.equal(crew.assignments.length, 2);
  assert.equal(crew.budgetedUnits, "10.5");
  assert.equal(crew.plannedCost, "1600.75");
  assert.equal(crew.actualCost, "300");
  assert.equal(crew.latestMaxUnits, "12");
  assert.equal(crew.latestEffectiveFrom, "2026-10-15");
  assert.equal(crew.master, null);
  assert.equal(crew.name, null);
  assert.equal(crew.depth, 0);
  assert.deepEqual(crew.capacities.map((item) => item.effectiveFrom), ["2026-09-21", "2026-10-15"]);
  assert.deepEqual(crew.rates.map((item) => item.rate), ["480.00", "525.00"]);

  const design = rows[0];
  assert.equal(design.budgetedUnits, "4");
  assert.equal(design.latestMaxUnits, "4");
  assert.equal(design.rates.length, 0);
});

test("buildResourceRows merges master records into a parents-first hierarchy with fact-only rows", () => {
  const rows = buildResourceRows(
    [
      assignment({ assignmentId: "AS-1", resourceId: "R-CREW-A", units: "3" }),
      assignment({ assignmentId: "AS-2", resourceId: "R-FACT-ONLY", units: "2" }),
    ],
    [segment({ resourceId: "R-CREW", identity: "R-CREW", maxUnits: "6" })],
    [],
    [
      master({ resourceId: "R-CREW-B", name: "Crew B", parentResourceId: "R-CREW" }),
      master({ resourceId: "R-CREW-A-1", name: "Crew A1", parentResourceId: "R-CREW-A" }),
      master({ resourceId: "R-CREW", name: "Civil Crew", defaultUnitsPerTime: "6" }),
      master({ resourceId: "R-CREW-A", name: "Crew A", parentResourceId: "R-CREW" }),
      master({ resourceId: "R-LEGACY", name: "Legacy Resource", calendarId: null, defaultUnitsPerTime: null, unitOfMeasure: null }),
    ],
  );

  assert.deepEqual(rows.map((row) => [row.resourceId, row.depth, row.hasChildren]), [
    ["R-CREW", 0, true],
    ["R-CREW-A", 1, true],
    ["R-CREW-A-1", 2, false],
    ["R-CREW-B", 1, false],
    ["R-FACT-ONLY", 0, false],
    ["R-LEGACY", 0, false],
  ]);
  assert.equal(rows[1].name, "Crew A");
  assert.equal(rows[1].master?.recordRevision, 1);
  assert.equal(rows[1].budgetedUnits, "3");
  assert.equal(rows[0].latestMaxUnits, "6");
  assert.equal(rows[4].master, null);
  assert.equal(rows[4].budgetedUnits, "2");
  assert.equal(rows[5].name, "Legacy Resource");
  assert.equal(rows[5].assignments.length, 0);

  const cyclic = buildResourceRows([], [], [], [
    master({ resourceId: "R-A", name: "A", parentResourceId: "R-B" }),
    master({ resourceId: "R-B", name: "B", parentResourceId: "R-A" }),
  ]);
  assert.deepEqual(cyclic.map((row) => row.resourceId).sort(), ["R-A", "R-B"]);
});

test("loadResourceWorkspace reads assignments, capacity, rates and the resource master from their own endpoints", async () => {
  const gets: string[] = [];
  const transport = transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: true,
      data: { contract_version: "p6-resource-read-api.v1", assignments: [assignmentDto()] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [capacityDto(segment())] },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [rateDto(rate())] },
    },
    [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
  }, gets);

  const result = await loadResourceWorkspace(transport, CONTEXT);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.assignments.length, 1);
  assert.deepEqual(result.data.capacities, [segment()]);
  assert.deepEqual(result.data.rates, [rate()]);
  assert.deepEqual(result.data.resources, [master()]);
  assert.deepEqual(gets.sort(), [
    "/api/projects/project-1/p6/resource-assignments",
    "/api/projects/project-1/p6/resource-capacities",
    "/api/projects/project-1/p6/resource-rates",
    "/api/projects/project-1/p6/resources",
  ]);
});

test("loadResourceWorkspace fails closed on a foreign contract or unreadable list", async () => {
  const foreignCapacity = await loadResourceWorkspace(transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: true,
      data: { contract_version: "p6-resource-read-api.v1", assignments: [] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: { contract_version: "other", capacities: [] },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
    },
    [RESOURCES_PATH]: { ok: true, data: resourceList() },
  }), CONTEXT);
  assert.equal(foreignCapacity.ok, false);
  if (!foreignCapacity.ok) assert.equal(foreignCapacity.error.code, "INVALID_RESOURCE_CAPACITY_LIST");

  const foreignResources = await loadResourceWorkspace(transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: true,
      data: { contract_version: "p6-resource-read-api.v1", assignments: [] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
    },
    [RESOURCES_PATH]: { ok: true, data: { contract_version: "p6-resource-api.v0", resources: [] } },
  }), CONTEXT);
  assert.equal(foreignResources.ok, false);
  if (!foreignResources.ok) assert.equal(foreignResources.error.code, "INVALID_RESOURCE_LIST");

  const assignmentFailure = await loadResourceWorkspace(transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: false,
      error: { code: "RESOURCE_READ_NOT_AUTHORIZED", retryable: false, message_key: "error.authorization.denied", available_actions: [] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
    },
    [RESOURCES_PATH]: { ok: true, data: resourceList() },
  }), CONTEXT);
  assert.equal(assignmentFailure.ok, false);
  if (!assignmentFailure.ok) assert.equal(assignmentFailure.error.code, "RESOURCE_READ_NOT_AUTHORIZED");
});

test("createResource posts the trimmed master payload with an idempotency key", async () => {
  const posts: { path: string; body: Record<string, unknown>; key: string }[] = [];
  const expected = master({
    resourceId: "RPS-CRANE",
    name: "Tower Crane",
    resourceType: "nonlabor",
    parentResourceId: "RPS-CIVIL-CREW",
    calendarId: null,
    defaultUnitsPerTime: "4.5",
    unitOfMeasure: null,
    email: "crew@example.test",
    isActive: false,
    recordRevision: 1,
  });
  const transport: ApiTransport = {
    async get<T>(): Promise<ApiResult<T>> {
      throw new Error("create must not read");
    },
    async post<TRequest, TResponse>(path: string, request: TRequest, _context: ProjectContext, key?: string): Promise<ApiResult<TResponse>> {
      posts.push({ path, body: request as Record<string, unknown>, key: key ?? "" });
      return { ok: true, data: resourceDto(expected) } as ApiResult<TResponse>;
    },
  };

  const result = await createResource(transport, CONTEXT, input({
    parentResourceId: " RPS-CIVIL-CREW ",
    email: " crew@example.test ",
  }));
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, expected);
  assert.equal(posts.length, 1);
  assert.equal(posts[0].path, RESOURCES_PATH);
  assert.ok(posts[0].key.length > 0);
  assert.deepEqual(posts[0].body, {
    resource_id: "RPS-CRANE",
    name: "Tower Crane",
    resource_type: "nonlabor",
    parent_resource_id: "RPS-CIVIL-CREW",
    calendar_id: null,
    default_units_per_time: "4.5",
    unit_of_measure: null,
    email: "crew@example.test",
    is_active: false,
  });

  const missing = await createResource(transport, CONTEXT, input({ resourceId: " " }));
  assert.equal(missing.ok, false);
  if (!missing.ok) assert.equal(missing.error.code, "RESOURCE_FIELDS_REQUIRED");
  assert.equal(posts.length, 1);
});

test("updateResource patches with expected_revision and refuses missing or stale revisions", async () => {
  const patches: { path: string; body: Record<string, unknown> }[] = [];
  const transport: ApiTransport = {
    async get<T>(): Promise<ApiResult<T>> {
      throw new Error("update must not read");
    },
    async post<TRequest, TResponse>(): Promise<ApiResult<TResponse>> {
      throw new Error("update must not create");
    },
    async patch<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
      patches.push({ path, body: request as Record<string, unknown> });
      if ((request as { expected_revision?: number }).expected_revision === 1) {
        return { ok: true, data: resourceDto(master({ name: "Renamed Crew", recordRevision: 2 })) } as ApiResult<TResponse>;
      }
      return {
        ok: false,
        error: { code: "REVISION_CONFLICT", retryable: false, message_key: "error.p6.resource.conflict", available_actions: [] },
      } as ApiResult<TResponse>;
    },
  };

  const updated = await updateResource(transport, CONTEXT, master({ recordRevision: 1 }), input({
    resourceId: "IGNORED",
    name: "Renamed Crew",
    resourceType: "labor",
    parentResourceId: null,
    calendarId: "CUBI-RPS-CAL",
    defaultUnitsPerTime: "8",
    unitOfMeasure: "crew",
    email: null,
    isActive: true,
  }));
  assert.equal(updated.ok, true);
  if (updated.ok) {
    assert.equal(updated.data.name, "Renamed Crew");
    assert.equal(updated.data.recordRevision, 2);
  }
  assert.equal(patches.length, 1);
  assert.equal(patches[0].path, `${RESOURCES_PATH}/RPS-CIVIL-CREW`);
  assert.deepEqual(patches[0].body, {
    resource_id: "RPS-CIVIL-CREW",
    name: "Renamed Crew",
    resource_type: "labor",
    parent_resource_id: null,
    calendar_id: "CUBI-RPS-CAL",
    default_units_per_time: "8",
    unit_of_measure: "crew",
    email: null,
    is_active: true,
    expected_revision: 1,
  });

  const stale = await updateResource(transport, CONTEXT, master({ recordRevision: 99 }), input());
  assert.equal(stale.ok, false);
  if (!stale.ok) assert.equal(stale.error.code, "REVISION_CONFLICT");
  assert.equal(patches.length, 2);

  const unpersisted = await updateResource(transport, CONTEXT, master({ recordRevision: 0 }), input());
  assert.equal(unpersisted.ok, false);
  if (!unpersisted.ok) assert.equal(unpersisted.error.code, "RESOURCE_REVISION_REQUIRED");
  assert.equal(patches.length, 2);
});


function calendarCatalogue(...entries: { id: string; version: string; name: string }[]) {
  return {
    contract_version: "p6-calendar-read-api.v1",
    kind: "calendar_catalog",
    calendars: entries.map((entry) => ({
      calendar_id: entry.id,
      calendar_version: entry.version,
      kind: "working-day",
      calendar_type: "resource",
      name: entry.name,
      record_revision: 1,
    })),
  };
}

function mountHost() {
  const listeners = new Map<string, (event: Event) => void>();
  let submits = 0;
  const createForm = {
    matches: (selector: string) => selector === "form[data-resource-create-form]",
    requestSubmit: () => { submits += 1; },
  };
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === "form[data-resource-create-form]" ? createForm : null),
    contains: () => true,
  };
  const fire = (dataset: Record<string, string>, kind: "row" | "tab" | "action" | "wizard"): void => {
    const target = {
      dataset,
      closest: (selector: string) => {
        if (selector === "[data-resource-toggle]") return null;
        if (selector === "[data-resource-row]" && kind === "row") return target;
        if (selector === "[data-resource-tab]" && kind === "tab") return target;
        if (selector === "[data-resource-action]" && kind === "action") return target;
        if (selector === "[data-wizard-action]" && kind === "wizard") return target;
        return null;
      },
    };
    listeners.get("click")?.({ target } as unknown as Event);
  };
  const change = (value: string): void => {
    const target = {
      value,
      matches: (selector: string) => selector === "[data-resource-usage-timescale]",
    };
    listeners.get("change")?.({ target } as unknown as Event);
  };
  /** Typing goes through the page's own listeners, so a test never writes to the state directly. */
  const type = (name: string, value: string): void => {
    const control = { name, value, checked: value === "on", matches: () => false };
    listeners.get("input")?.({ target: control } as unknown as Event);
    listeners.get("change")?.({ target: control } as unknown as Event);
  };
  return {
    host,
    click: (action: string) => fire({ resourceAction: action }, "action"),
    clickRow: (resourceId: string) => fire({ resourceId }, "row"),
    clickTab: (tab: string) => fire({ resourceTab: tab }, "tab"),
    clickWizard: (action: string) => fire({ wizardAction: action }, "wizard"),
    change,
    type,
    submits: () => submits,
  };
}

function resourceWorkspaceTransport(calendars: unknown) {
  return transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: true,
      data: { contract_version: "p6-resource-read-api.v1", assignments: [assignmentDto()] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
    },
    [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
    "/api/projects/project-1/p6/calendars": { ok: true, data: calendars },
    "/api/projects/project-1/administration/preferences": { ok: true, data: preferencesDto() },
  });
}

test("resource editor offers the stored calendars instead of a free-text id", async () => {
  const { host, click } = mountHost();
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport: resourceWorkspaceTransport(
      calendarCatalogue(
        { id: "CUBI-RPS-CAL", version: "v2", name: "Riverside resource calendar" },
        { id: "CUBI-RPS-CAL", version: "v1", name: "Riverside resource calendar" },
      ),
    ),
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.match(host.innerHTML, /Riverside Civil Crew/);

  click("new");
  assert.match(host.innerHTML, /<select name="resource-calendar">/);
  assert.match(host.innerHTML, /Project calendar \(default\)/);
  assert.match(host.innerHTML, /Riverside resource calendar — CUBI-RPS-CAL \(v1, v2\)/);
  assert.doesNotMatch(host.innerHTML, /<input name="resource-calendar"/);
});

test("resource editor falls back to a typed calendar id when the catalogue is empty", async () => {
  const { host, click } = mountHost();
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport: resourceWorkspaceTransport(calendarCatalogue()),
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  click("new");
  assert.match(host.innerHTML, /<input name="resource-calendar"/);
  assert.match(host.innerHTML, /No calendar is stored in this project yet/);
});

test("resource save errors keep the calendar domain code visible", () => {
  assert.equal(
    resourceSaveErrorNotice("RESOURCE_CALENDAR_NOT_FOUND", true, "en"),
    "The selected calendar is not stored in this project. Choose a stored calendar or the project default. (RESOURCE_CALENDAR_NOT_FOUND)",
  );
  assert.match(resourceSaveErrorNotice("REVISION_CONFLICT", false, "fa"), /ذخیره ناموفق بود \(REVISION_CONFLICT\)/);
});

test("the Usage tab compares stored assignment Units/Time with the service-resolved capacity", async () => {
  const { host, clickRow, clickTab } = mountHost();
  const posts: PostCall[] = [];
  const transport = transportWith(
    {
      "/api/projects/project-1/p6/resource-assignments": {
        ok: true,
        data: {
          contract_version: "p6-resource-read-api.v1",
          assignments: [assignmentDto({
            ...ASSIGNMENT_DTO,
            units_per_time: "12",
            units_per_time_period: "day",
            hours_per_units_time_period: "8",
          })],
        },
      },
      "/api/projects/project-1/p6/resource-capacities": {
        ok: true,
        data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
      },
      "/api/projects/project-1/p6/resource-rates": {
        ok: true,
        data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
      },
      [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
      "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
      "/api/projects/project-1/administration/preferences": { ok: true, data: preferencesDto() },
      "/api/projects/project-1/p6/resource-assignment-periods": {
        ok: true,
        data: {
          contract_version: "p6-resource-read-api.v1",
          periods: [{
            contract_version: "p6-resource-read-api.v1",
            kind: "resource_assignment_period",
            scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
            period: {
              assignment_id: "AS-1",
              activity_id: "A100",
              resource_id: "RPS-CIVIL-CREW",
              period_start: "2026-09-30",
              units: "12",
              cost: "960",
            },
          }],
        },
      },
    },
    [],
    {
      "/api/projects/project-1/p6/resource-capacities/RPS-CIVIL-CREW/resolve": () => ({
        ok: true,
        data: {
          contract_version: "p6-resource-capacity-read-api.v1",
          kind: "resource_capacity_value",
          period: "2026-09-30",
          capacity: "8",
          basis: "day",
          identity: "segment-1",
          source: "preview-fixture:RPS-rev7-capacity-1",
          status: "RESOLVED",
        },
      }),
    },
    posts,
  );
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
  });
  const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
  await flush();
  assert.match(host.innerHTML, /Riverside Civil Crew/);

  clickRow("RPS-CIVIL-CREW");
  clickTab("usage");
  await flush();
  await flush();
  await flush();

  assert.match(host.innerHTML, /data-resource-panel="usage"/);
  assert.match(host.innerHTML, /data-period-start="2026-09-30" data-status="overallocated"/);
  assert.match(host.innerHTML, /Overallocated/);
  assert.match(host.innerHTML, />8</);
  assert.match(host.innerHTML, /1 stored period\(s\) · 1 compared · 1 overallocated\./);
  assert.match(host.innerHTML, /no scheduler or leveling pass runs here/);
  assert.equal(posts.length, 1);
  assert.equal(posts[0].path, "/api/projects/project-1/p6/resource-capacities/RPS-CIVIL-CREW/resolve");
  assert.deepEqual(posts[0].request, {
    contract_version: "p6-resource-capacity-read-api.v1",
    period: "2026-09-30",
    basis: "day",
    hours_per_time_period: "8",
  });
});

test("the usage chart groups stored periods by the selected display timescale without spreading amounts", async () => {
  const { host, clickRow, clickTab, change } = mountHost();
  const periods = [
    { period_start: "2026-09-29", units: "12", cost: "960" },
    { period_start: "2026-09-30", units: "12", cost: "960" },
    { period_start: "2026-10-16", units: "4", cost: "320" },
  ].map((period) => ({
    contract_version: "p6-resource-read-api.v1",
    kind: "resource_assignment_period",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    period: {
      assignment_id: "AS-1",
      activity_id: "A100",
      resource_id: "RPS-CIVIL-CREW",
      ...period,
    },
  }));
  const transport = transportWith(
    {
      "/api/projects/project-1/p6/resource-assignments": {
        ok: true,
        data: {
          contract_version: "p6-resource-read-api.v1",
          assignments: [assignmentDto({
            ...ASSIGNMENT_DTO,
            units_per_time: "12",
            units_per_time_period: "day",
            hours_per_units_time_period: "8",
          })],
        },
      },
      "/api/projects/project-1/p6/resource-capacities": {
        ok: true,
        data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
      },
      "/api/projects/project-1/p6/resource-rates": {
        ok: true,
        data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
      },
      [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
      "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
      "/api/projects/project-1/administration/preferences": { ok: true, data: preferencesDto() },
      "/api/projects/project-1/p6/resource-assignment-periods": {
        ok: true,
        data: { contract_version: "p6-resource-read-api.v1", periods },
      },
    },
    [],
    {
      "/api/projects/project-1/p6/resource-capacities/RPS-CIVIL-CREW/resolve": (request) => {
        const period = (request as { period: string }).period;
        return {
          ok: true,
          data: {
            contract_version: "p6-resource-capacity-read-api.v1",
            kind: "resource_capacity_value",
            period,
            capacity: period === "2026-09-30" ? "8" : "20",
            basis: "day",
            identity: "segment-1",
            source: "preview-fixture:RPS-rev7-capacity-1",
            status: "RESOLVED",
          },
        };
      },
    },
  );
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
  });
  const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
  await flush();
  clickRow("RPS-CIVIL-CREW");
  clickTab("usage");
  await flush();
  await flush();
  await flush();

  const bars = () => [...host.innerHTML.matchAll(
    /data-resource-usage-bar data-bucket-start="([^"]+)" data-bucket-end="([^"]+)" data-demand="([^"]+)" data-periods="(\d+)"/g,
  )].map((match) => [match[1], match[2], match[3], match[4]]);

  assert.match(host.innerHTML, /data-resource-usage-chart data-timescale="day"/);
  assert.match(host.innerHTML, /Stored usage profile/);
  assert.match(host.innerHTML, /Each bar sums the stored period values/);
  assert.deepEqual(bars(), [
    ["2026-09-29", "2026-09-29", "12", "1"],
    ["2026-09-30", "2026-09-30", "12", "1"],
    ["2026-10-16", "2026-10-16", "4", "1"],
  ]);
  assert.match(
    host.innerHTML,
    /class="cp-usage-bar is-overallocated" data-resource-usage-bar data-bucket-start="2026-09-30"/,
  );
  assert.match(
    host.innerHTML,
    /class="cp-usage-bar" data-resource-usage-bar data-bucket-start="2026-09-29"/,
  );

  change("week");
  assert.match(host.innerHTML, /data-resource-usage-chart data-timescale="week"/);
  assert.deepEqual(bars(), [
    ["2026-09-28", "2026-10-04", "24", "2"],
    ["2026-10-12", "2026-10-18", "4", "1"],
  ]);
  assert.match(host.innerHTML, /2026-09-28 → 2026-10-04/);

  change("month");
  assert.match(host.innerHTML, /data-resource-usage-chart data-timescale="month"/);
  assert.deepEqual(bars(), [
    ["2026-09-01", "2026-09-30", "24", "2"],
    ["2026-10-01", "2026-10-31", "4", "1"],
  ]);
  assert.match(host.innerHTML, /2026-10/);

  change("fortnight");
  assert.match(host.innerHTML, /data-resource-usage-chart data-timescale="day"/);
});

test("a stored starting day rotates the usage week buckets without moving a stored period", async () => {
  const periods = [
    { period_start: "2026-09-29", units: "12", cost: "960" },
    { period_start: "2026-09-30", units: "12", cost: "960" },
    { period_start: "2026-10-16", units: "4", cost: "320" },
  ].map((period) => ({
    contract_version: "p6-resource-read-api.v1",
    kind: "resource_assignment_period",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    period: {
      assignment_id: "AS-1",
      activity_id: "A100",
      resource_id: "RPS-CIVIL-CREW",
      ...period,
    },
  }));
  const mount = async (weekStartDay: string) => {
    const { host, clickRow, clickTab, change } = mountHost();
    const transport = transportWith(
      {
        "/api/projects/project-1/p6/resource-assignments": {
          ok: true,
          data: {
            contract_version: "p6-resource-read-api.v1",
            assignments: [assignmentDto({
              ...ASSIGNMENT_DTO,
              units_per_time: "12",
              units_per_time_period: "day",
              hours_per_units_time_period: "8",
            })],
          },
        },
        "/api/projects/project-1/p6/resource-capacities": {
          ok: true,
          data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [] },
        },
        "/api/projects/project-1/p6/resource-rates": {
          ok: true,
          data: { contract_version: "p6-resource-rate-read-api.v1", rates: [] },
        },
        [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
        "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
        "/api/projects/project-1/administration/preferences": {
          ok: true,
          data: preferencesDto({ week_start_day: weekStartDay }),
        },
        "/api/projects/project-1/p6/resource-assignment-periods": {
          ok: true,
          data: { contract_version: "p6-resource-read-api.v1", periods },
        },
      },
      [],
      {
        "/api/projects/project-1/p6/resource-capacities/RPS-CIVIL-CREW/resolve": (request) => {
          const period = (request as { period: string }).period;
          return {
            ok: true,
            data: {
              contract_version: "p6-resource-capacity-read-api.v1",
              kind: "resource_capacity_value",
              period,
              capacity: period === "2026-09-30" ? "8" : "20",
              basis: "day",
              identity: "segment-1",
              source: "preview-fixture:RPS-rev7-capacity-1",
              status: "RESOLVED",
            },
          };
        },
      },
    );
    mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
      transport,
      context: CONTEXT,
      locale: "en",
    });
    const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
    await flush();
    clickRow("RPS-CIVIL-CREW");
    clickTab("usage");
    await flush();
    await flush();
    await flush();
    change("week");
    const bars = [...host.innerHTML.matchAll(
      /data-resource-usage-bar data-bucket-start="([^"]+)" data-bucket-end="([^"]+)" data-demand="([^"]+)" data-periods="(\d+)"/g,
    )].map((match) => [match[1], match[2], match[3], match[4]]);
    const stored = [...host.innerHTML.matchAll(/data-period-start="([^"]+)"/g)].map((match) => match[1]);
    return { bars, stored };
  };

  // ch. 12 printed p. 5 with its Note: the stored day is the week the calendars follow,
  // so the usage profile groups on it too. 2026-09-26 is the Saturday that carries both
  // the Tuesday and the Wednesday start; 2026-10-10 is the next Saturday carrying Friday's.
  assert.deepEqual((await mount("saturday")).bars, [
    ["2026-09-26", "2026-10-02", "24", "2"],
    ["2026-10-10", "2026-10-16", "4", "1"],
  ]);
  // An unset tab moves nothing, which is the state the field's own text leaves it in.
  assert.deepEqual((await mount("")).bars, [
    ["2026-09-28", "2026-10-04", "24", "2"],
    ["2026-10-12", "2026-10-18", "4", "1"],
  ]);
  // A day the field would not print is not a week: the window keeps Monday rather than
  // guessing a boundary no administrator chose.
  assert.deepEqual((await mount("funday")).bars, (await mount("")).bars);

  const rotated = await mount("saturday");
  // The rotation relabels seven days, it never re-dates a stored period, and the same
  // stored rows carry the same amounts under either boundary.
  assert.deepEqual(rotated.stored, ["2026-09-29", "2026-09-30", "2026-10-16"]);
  assert.deepEqual(
    rotated.bars.map((bar) => bar[2]),
    (await mount("")).bars.map((bar) => bar[2]),
  );
  assert.equal(rotated.bars.reduce((sum, bar) => sum + Number(bar[3]), 0), 3);
});

const RATE_INPUT: ResourceRateInput = {
  rate: "610.00",
  basis: "per_day",
  currency: "USD",
  unit: "crew-day",
  effectiveFrom: "2026-11-01",
  effectiveTo: null,
  closeOpenSegment: true,
};

test("resource rate payload uses the write contract, project revision and authenticated provenance", () => {
  assert.deepEqual(buildResourceRatePayload("RPS-CIVIL-CREW", RATE_INPUT, 7), {
    contract_version: RESOURCE_RATE_WRITE_API_VERSION,
    resource_id: "RPS-CIVIL-CREW",
    rate: "610.00",
    basis: "per_day",
    currency: "USD",
    unit: "crew-day",
    effective_from: "2026-11-01",
    effective_to: null,
    expected_revision: 7,
    close_open_segment: true,
  });
  assert.equal(buildResourceRatePayload("RPS-CIVIL-CREW", { ...RATE_INPUT, rate: "-1" }, 7), null);
  assert.equal(buildResourceRatePayload("RPS-CIVIL-CREW", { ...RATE_INPUT, rate: "free" }, 7), null);
  assert.equal(buildResourceRatePayload("RPS-CIVIL-CREW", { ...RATE_INPUT, currency: " " }, 7), null);
  assert.equal(buildResourceRatePayload("RPS-CIVIL-CREW", { ...RATE_INPUT, effectiveFrom: "" }, 7), null);
});

test("saveResourceRate posts the effective change and parses the superseded interval", async () => {
  const posts: PostCall[] = [];
  const stored = rate({ identity: "rate-610", rate: "610.00", effectiveFrom: "2026-11-01", effectiveTo: null });
  const transport = transportWith(
    {},
    [],
    {
      "/api/projects/project-1/p6/resource-rates": (request) => {
        assert.deepEqual(request, {
          contract_version: RESOURCE_RATE_WRITE_API_VERSION,
          resource_id: "RPS-CIVIL-CREW",
          rate: "610.00",
          basis: "per_day",
          currency: "USD",
          unit: "crew-day",
          effective_from: "2026-11-01",
          effective_to: null,
          expected_revision: 4,
          close_open_segment: true,
        });
        return {
          ok: true,
          data: {
            contract_version: RESOURCE_RATE_WRITE_API_VERSION,
            kind: "resource_rate_write",
            scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
            rate: rateDto(stored),
            superseded: {
              identity: "rate-525-open",
              replacement_identity: "rate-525-closed",
              effective_to: "2026-10-31",
            },
            status: "REGISTERED",
          },
        };
      },
    },
    posts,
  );

  const result = await saveResourceRate(transport, CONTEXT, "RPS-CIVIL-CREW", RATE_INPUT);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data.rate, stored);
  assert.deepEqual(result.data.superseded, {
    identity: "rate-525-open",
    replacementIdentity: "rate-525-closed",
    effectiveTo: "2026-10-31",
  });
  assert.equal(posts.length, 1);
  assert.equal(posts[0].path, "/api/projects/project-1/p6/resource-rates");
});

test("saveResourceRate does not call the service when required fields are missing", async () => {
  const posts: PostCall[] = [];
  const transport = transportWith({}, [], {}, posts);
  const result = await saveResourceRate(transport, CONTEXT, "RPS-CIVIL-CREW", { ...RATE_INPUT, unit: "" });
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "RESOURCE_RATE_FIELDS_REQUIRED");
  assert.equal(posts.length, 0);
});

test("rate rejection notices explain overlap, revision and permission codes in both locales", () => {
  assert.match(resourceRateErrorNotice("RATE_INTERVALS_OVERLAP", "en"), /overlaps a stored rate.*RATE_INTERVALS_OVERLAP/);
  assert.match(resourceRateErrorNotice("REVISION_CONFLICT", "en"), /Refresh and enter the rate again.*REVISION_CONFLICT/);
  assert.match(resourceRateErrorNotice("AUTHORIZATION_PERMISSION_DENIED", "en"), /role cannot change resource rates/);
  assert.match(resourceRateErrorNotice("RATE_INTERVALS_OVERLAP", "fa"), /هم‌پوشانی دارد.*RATE_INTERVALS_OVERLAP/);
  assert.match(resourceRateErrorNotice("AUTHORIZATION_PERMISSION_DENIED", "fa"), /اجازهٔ تغییر نرخ منابع را ندارد/);
  assert.match(resourceRateErrorNotice("SOMETHING_ELSE", "en"), /Rate was not stored \(SOMETHING_ELSE\)/);
});

test("the Rates tab renders an effective-dated change form next to the stored facts", async () => {
  const { host, clickRow, clickTab } = mountHost();
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport: transportWith({
      "/api/projects/project-1/p6/resource-assignments": {
        ok: true,
        data: { contract_version: "p6-resource-read-api.v1", assignments: [assignmentDto()] },
      },
      "/api/projects/project-1/p6/resource-capacities": {
        ok: true,
        data: { contract_version: "p6-resource-capacity-read-api.v1", capacities: [capacityDto(segment())] },
      },
      "/api/projects/project-1/p6/resource-rates": {
        ok: true,
        data: { contract_version: "p6-resource-rate-read-api.v1", rates: [rateDto(rate())] },
      },
      [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
      "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
      "/api/projects/project-1/administration/preferences": { ok: true, data: preferencesDto() },
    }),
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  clickRow("RPS-CIVIL-CREW");
  clickTab("rates");

  assert.match(host.innerHTML, /data-resource-rate-form/);
  assert.match(host.innerHTML, /name="rate-value"/);
  assert.match(host.innerHTML, /name="rate-basis"/);
  assert.match(host.innerHTML, /name="rate-close" checked/);
  assert.match(host.innerHTML, /Add rate change/);
  assert.match(host.innerHTML, /Effective From/);
  assert.match(host.innerHTML, /480\.00/);
  assert.match(host.innerHTML, /Stored assignment costs and schedule facts are not recalculated here/);
});

/*
 * Dates tab (Help p.110) is a display rule, so every day this window prints has to
 * follow it — while the stored day stays exactly what the service returned. The
 * second mount is the same page without a preference, which keeps the default form
 * pinned instead of letting a new default pass unnoticed.
 */
test("the Dates tab reorders effective dates without moving the stored day", async () => {
  const ratesTransport = () => transportWith({
    "/api/projects/project-1/p6/resource-assignments": {
      ok: true,
      data: { contract_version: "p6-resource-read-api.v1", assignments: [assignmentDto()] },
    },
    "/api/projects/project-1/p6/resource-capacities": {
      ok: true,
      data: {
        contract_version: "p6-resource-capacity-read-api.v1",
        capacities: [capacityDto({ ...segment(), effectiveTo: null })],
      },
    },
    "/api/projects/project-1/p6/resource-rates": {
      ok: true,
      data: { contract_version: "p6-resource-rate-read-api.v1", rates: [rateDto(rate())] },
    },
    [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
    "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
    "/api/projects/project-1/administration/preferences": { ok: true, data: preferencesDto() },
  });

  const preferred = mountHost();
  mountWorkspaceResourcesPage(preferred.host as unknown as HTMLElement, {
    transport: ratesTransport(),
    context: CONTEXT,
    locale: "en",
    presentation: {
      ...DEFAULT_PRESENTATION,
      formats: normalizeFormats({ dateOrder: "day-first", monthName: true, separator: "/" }),
    },
    calendarMode: "gregorian",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  preferred.clickRow("RPS-CIVIL-CREW");
  assert.match(preferred.host.innerHTML, /21\/Sep\/2026/);
  assert.doesNotMatch(preferred.host.innerHTML, /2026-09-21/);
  preferred.clickTab("rates");
  assert.match(preferred.host.innerHTML, /<td>21\/Sep\/2026<\/td><td>14\/Oct\/2026<\/td>/);
  preferred.clickTab("capacity");
  assert.match(preferred.host.innerHTML, /<td>21\/Sep\/2026<\/td><td>Open-ended<\/td>/);

  const plain = mountHost();
  mountWorkspaceResourcesPage(plain.host as unknown as HTMLElement, {
    transport: ratesTransport(),
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  plain.clickRow("RPS-CIVIL-CREW");
  plain.clickTab("rates");
  assert.match(plain.host.innerHTML, /<td>2026-09-21<\/td><td>2026-10-14<\/td>/);
});

/* ── ADM-004o row 114 — the Assistance box decides HOW a resource is added ─────────────── */

/** Every control name a rendered form carries, in document order. */
function controlNames(html: string): string[] {
  return [...html.matchAll(/name="([^"]+)"/g)].map((match) => match[1]);
}

/** The create form alone, so a rate form elsewhere on the page cannot answer a question about the guide. */
function createFormMarkup(html: string): string {
  return html.match(/<form data-resource-create-form[\s\S]*?<\/form>/)?.[0] ?? "";
}

/** One wizard page, by the step number it declares. */
function wizardPanel(html: string, step: number): string {
  const start = html.indexOf(`data-wizard-step="${step}"`);
  assert.notEqual(start, -1, `the guide renders a panel for step ${step}`);
  const next = html.indexOf("<div data-wizard-contract=", start);
  return html.slice(start, next === -1 ? html.length : next);
}

function mountResourcePage(useNewResourceWizard: boolean, locale: "en" | "fa" = "en") {
  const page = mountHost();
  mountWorkspaceResourcesPage(page.host as unknown as HTMLElement, {
    transport: resourceWorkspaceTransport(calendarCatalogue({ id: "CUBI-RPS-CAL", version: "v1", name: "Riverside resource calendar" })),
    context: CONTEXT,
    locale,
    useNewResourceWizard,
  });
  return page;
}

test("the flat resource form renders exactly the controls the guide claims to page", async () => {
  const { host, click } = mountResourcePage(false);
  await new Promise((resolve) => setTimeout(resolve, 0));
  click("new");
  const markup = createFormMarkup(host.innerHTML);
  assert.deepEqual(
    controlNames(markup).filter((name) => name.startsWith("resource-")),
    createWizardFieldNames("resource"),
    "a control the guide does not page would be unreachable once the box is ticked",
  );
  assert.match(markup, /name="resource-id"[^>]*required/, "the flat form keeps the browser's own mandatory mark");
  assert.doesNotMatch(markup, /data-wizard-contract/, "an unticked box changes nothing about how a row is added");
});

test("the wizard box pages the same controls rather than replacing the form", async () => {
  const { host, click } = mountResourcePage(true);
  await new Promise((resolve) => setTimeout(resolve, 0));
  click("new");
  const markup = createFormMarkup(host.innerHTML);
  assert.deepEqual(
    controlNames(markup).filter((name) => name.startsWith("resource-")),
    createWizardFieldNames("resource"),
    "paging neither adds nor loses a control",
  );
  assert.equal(markup.split("<div data-wizard-contract=").length - 1, createWizardStepCount("resource"), "every declared page is rendered");
  createWizardSteps("resource").forEach((step, index) => {
    const panel = wizardPanel(markup, index + 1);
    assert.deepEqual(
      controlNames(panel).filter((name) => name.startsWith("resource-")),
      [...step.fields],
      `step ${index + 1} shows its own controls, in order`,
    );
  });
  assert.match(markup, /data-wizard-step="1">/, "the identity page opens");
  assert.match(markup, /data-wizard-step="2" hidden/, "the rest wait");
  assert.doesNotMatch(markup, /name="resource-id"[^>]*required/, "a hidden invalid control would block the submit the guide cannot focus");
  assert.doesNotMatch(markup, /<button type="submit"/, "Finish is a plain button, so the guide checks the page before the form runs");
  assert.match(markup, /data-wizard-action="resource:prev" disabled aria-disabled="true"/);
  assert.match(markup, /Step 1 of 3: Identity/);
});

test("the guide says which field keeps it on the page, and going back is never refused", async () => {
  const { host, click, clickWizard, type } = mountResourcePage(true);
  await new Promise((resolve) => setTimeout(resolve, 0));
  click("new");
  clickWizard("resource:next");
  assert.match(host.innerHTML, /resource-id, resource-name must be filled before the next step/, "a refused move explains itself");
  assert.match(createFormMarkup(host.innerHTML), /data-wizard-step="1">/, "and the page it refused to leave is still open");
  type("resource-id", "CREW-1");
  type("resource-name", "Riverside Civil Crew");
  clickWizard("resource:next");
  assert.match(createFormMarkup(host.innerHTML), /data-wizard-step="2">[\s\S]*name="resource-parent"/);
  assert.match(createFormMarkup(host.innerHTML), /data-wizard-step="1" hidden/);
  clickWizard("resource:prev");
  const back = createFormMarkup(host.innerHTML);
  assert.match(back, /data-wizard-step="1">[\s\S]*value="CREW-1"/, "a page move keeps what was typed");
  assert.match(back, /value="Riverside Civil Crew"/);
  assert.doesNotMatch(back, /must be filled before the next step/);
});

test("Finish runs the form's own submit only once the guide is complete", async () => {
  const { host, click, clickWizard, type, submits } = mountResourcePage(true);
  await new Promise((resolve) => setTimeout(resolve, 0));
  click("new");
  clickWizard("resource:finish");
  assert.equal(submits(), 0, "an empty identity page cannot create a resource");
  assert.match(createFormMarkup(host.innerHTML), /data-wizard-step="1">/, "and the guide opens the page that is short");
  assert.match(host.innerHTML, /The guide opened step 1/);
  type("resource-id", "CREW-1");
  type("resource-name", "Riverside Civil Crew");
  clickWizard("resource:next");
  clickWizard("resource:next");
  clickWizard("resource:next");
  assert.match(createFormMarkup(host.innerHTML), /Step 3 of 3/, "the last page does not advance past itself");
  clickWizard("resource:finish");
  assert.equal(submits(), 1, "the create command stays the only writer, reached through the form");
  type("resource-name", "");
  clickWizard("resource:finish");
  assert.equal(submits(), 1, "clearing a mandatory field again refuses the write");
  assert.match(createFormMarkup(host.innerHTML), /data-wizard-step="1">/);
});

test("Cancel leaves the guide, and the box off means the flat form as it was", async () => {
  const guided = mountResourcePage(true);
  await new Promise((resolve) => setTimeout(resolve, 0));
  guided.click("new");
  guided.clickWizard("resource:cancel");
  assert.equal(createFormMarkup(guided.host.innerHTML), "", "the window returns to the register");
  guided.click("new");
  assert.match(createFormMarkup(guided.host.innerHTML), /data-wizard-step="1">/, "and the next New Resource starts at page 1");

  const flat = mountResourcePage(true, "fa");
  await new Promise((resolve) => setTimeout(resolve, 0));
  flat.click("new");
  assert.match(createFormMarkup(flat.host.innerHTML), /گام ۱|گام 1/);
  assert.match(createFormMarkup(flat.host.innerHTML), /شناسه/);
});

