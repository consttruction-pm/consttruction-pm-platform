import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { AssignmentRecord } from "./workspace-assignments.js";
import { DEFAULT_PRESENTATION, normalizeFormats } from "./workspace-presentation.js";
import {
  RESOURCE_API_VERSION,
  RESOURCE_RATE_WRITE_API_VERSION,
  buildResourceRatePayload,
  buildResourceRows,
  createResource,
  deleteResource,
  loadResourceWorkspace,
  parseCapacitySegment,
  parseRateFact,
  mountWorkspaceResourcesPage,
  parseResourceMaster,
  resourceDeleteErrorNotice,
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
    notes: null,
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
    notes: null,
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
      notes: record.notes,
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
    notes: null,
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
    notes: null,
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


test("deleteResource deletes with expected_revision and reports the removed facts", async () => {
  const deletes: { path: string; body: Record<string, unknown> }[] = [];
  const transport: ApiTransport = {
    async get<T>(): Promise<ApiResult<T>> {
      throw new Error("delete must not read");
    },
    async post<TRequest, TResponse>(): Promise<ApiResult<TResponse>> {
      throw new Error("delete must not create");
    },
    async delete<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
      deletes.push({ path, body: request as Record<string, unknown> });
      return {
        ok: true,
        data: {
          contract_version: RESOURCE_API_VERSION,
          kind: "p6_resource_deleted",
          deleted: true,
          resource_id: "RPS-CIVIL-CREW",
          removed_rows: { rate_facts: 2, capacity_segments: 1 },
        },
      } as ApiResult<TResponse>;
    },
  };

  const result = await deleteResource(transport, CONTEXT, master({ recordRevision: 3 }));
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data.resourceId, "RPS-CIVIL-CREW");
    assert.deepEqual(result.data.removedRows, { rate_facts: 2, capacity_segments: 1 });
  }
  assert.equal(deletes.length, 1);
  assert.equal(deletes[0].path, `${RESOURCES_PATH}/RPS-CIVIL-CREW`);
  assert.deepEqual(deletes[0].body, { expected_revision: 3 });

  const unpersisted = await deleteResource(transport, CONTEXT, master({ recordRevision: 0 }));
  assert.equal(unpersisted.ok, false);
  if (!unpersisted.ok) assert.equal(unpersisted.error.code, "RESOURCE_REVISION_REQUIRED");
  assert.equal(deletes.length, 1);

  const noTransport = await deleteResource(
    { async get<T>(): Promise<ApiResult<T>> { throw new Error("unused"); }, async post<TRequest, TResponse>(): Promise<ApiResult<TResponse>> { throw new Error("unused"); } },
    CONTEXT,
    master(),
  );
  assert.equal(noTransport.ok, false);
  if (!noTransport.ok) assert.equal(noTransport.error.code, "RESOURCE_DELETE_TRANSPORT_UNAVAILABLE");
});

test("resource delete notices name the references that block the delete", () => {
  const blocked = resourceDeleteErrorNotice("RESOURCE_IN_USE", "en", { assignments: 2, role_links: 1 });
  assert.match(blocked, /still referenced/);
  assert.match(blocked, /assignments: 2/);
  assert.match(blocked, /role_links: 1/);
  assert.match(blocked, /RESOURCE_IN_USE/);
  assert.match(resourceDeleteErrorNotice("RESOURCE_IN_USE", "fa", { assignments: 2 }), /هنوز ارجاع دارد.*RESOURCE_IN_USE/);
  assert.match(resourceDeleteErrorNotice("REVISION_CONFLICT", "en"), /Refresh before deleting.*REVISION_CONFLICT/);
  assert.match(resourceDeleteErrorNotice("AUTHORIZATION_DENIED", "fa"), /اجازهٔ حذف منابع را ندارد/);
});

test("the General tab asks for an explicit confirmation before deleting a stored resource", async () => {
  const deletes: { path: string; body: Record<string, unknown> }[] = [];
  const transport = transportWith({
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
    [RESOURCES_PATH]: { ok: true, data: resourceList(master()) },
    "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
  });
  transport.delete = async <TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> => {
    deletes.push({ path, body: request as Record<string, unknown> });
    return {
      ok: true,
      data: {
        contract_version: RESOURCE_API_VERSION,
        kind: "p6_resource_deleted",
        deleted: true,
        resource_id: "RPS-CIVIL-CREW",
        removed_rows: { rate_facts: 2 },
      },
    } as ApiResult<TResponse>;
  };
  const { host, click, clickRow } = mountHost();
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  clickRow("RPS-CIVIL-CREW");

  assert.match(host.innerHTML, /data-resource-action="delete-confirm"/);
  assert.doesNotMatch(host.innerHTML, /data-resource-delete-confirm/);
  assert.equal(deletes.length, 0);

  click("delete-confirm");
  assert.match(host.innerHTML, /data-resource-delete-confirm/);
  assert.match(host.innerHTML, /assignments, role links or child resources/);
  assert.equal(deletes.length, 0);

  click("delete");
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(deletes.length, 1);
  assert.equal(deletes[0].path, `${RESOURCES_PATH}/RPS-CIVIL-CREW`);
  assert.deepEqual(deletes[0].body, { expected_revision: 1 });
  assert.match(host.innerHTML, /data-resource-notice/);
  assert.match(host.innerHTML, /Resource deleted/);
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
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
  };
  const fire = (dataset: Record<string, string>, kind: "row" | "tab" | "action"): void => {
    const target = {
      dataset,
      closest: (selector: string) => {
        if (selector === "[data-resource-toggle]") return null;
        if (selector === "[data-resource-row]" && kind === "row") return target;
        if (selector === "[data-resource-tab]" && kind === "tab") return target;
        if (selector === "[data-resource-action]" && kind === "action") return target;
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
  return {
    host,
    click: (action: string) => fire({ resourceAction: action }, "action"),
    clickRow: (resourceId: string) => fire({ resourceId }, "row"),
    clickTab: (tab: string) => fire({ resourceTab: tab }, "tab"),
    change,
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
test("the Notes tab renders the stored comments and a save form", async () => {
  const { host, clickRow, clickTab } = mountHost();
  mountWorkspaceResourcesPage(host as unknown as HTMLElement, {
    transport: transportWith({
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
      [RESOURCES_PATH]: { ok: true, data: resourceList(master({ notes: "Crew works six days; call the foreman first." })) },
      "/api/projects/project-1/p6/calendars": { ok: true, data: calendarCatalogue() },
    }),
    context: CONTEXT,
    locale: "en",
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  clickRow("RPS-CIVIL-CREW");
  clickTab("notes");

  assert.match(host.innerHTML, /data-resource-notes-form/);
  assert.match(host.innerHTML, /name="resource-notes"/);
  assert.match(host.innerHTML, /Crew works six days; call the foreman first\./);
  assert.match(host.innerHTML, /Save notes/);
  assert.match(host.innerHTML, /same record revision as the other master fields/);
});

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
