import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  WORKSPACE_CONTROL_ROOM_READ_PATH,
  WORKSPACE_CONTROL_ROOM_READ_VERSION,
  WorkspaceReadClient,
  type WorkspaceControlRoomReadSnapshot,
} from "./workspace-read-api.js";

const context: ProjectContext = {
  tenant_id: "tenant-1",
  project_id: "project-1",
  revision: 7,
};

function workspaceSnapshot(): WorkspaceControlRoomReadSnapshot {
  return {
    contract_version: WORKSPACE_CONTROL_ROOM_READ_VERSION,
    context,
    workspace: {
      contract_version: "workspace-control-room.v2",
      context,
      columns: [{
        id: "activity_id",
        label: "Activity ID",
        data_type: "text",
        editable: false,
        formula: null,
        width: 120,
      }],
      activities: [{
        id: "A-101",
        wbs_id: "WBS-1",
        code: "A-101",
        name: "Foundation",
        cells: { activity_id: "A-101" },
        gantt: null,
      }],
      wbs_nodes: [{
        wbs_id: "WBS-1",
        parent_kind: "project",
        parent_wbs_id: null,
        local_code: "1",
        name: "Project",
        sequence_number: 0,
        record_revision: 1,
      }],
    },
    control_intelligence: null,
    field_daily_logs: [],
    field_issues: [{
      contract_version: "field-issue.v1",
      issue_id: "issue-1",
      scope: {
        tenant_id: context.tenant_id,
        project_id: context.project_id,
        project_revision: context.revision,
      },
      category: "quality",
      severity: "high",
      status: "open",
      title_key: "issue.honeycombing",
      detail_key: "issue.detail",
      reported_by: "qc-1",
      location_key: "tower-a",
      activity_ids: ["A-101"],
      evidence_refs: [{
        source_id: "photo-1",
        source_type: "photo",
        locator: "/photos/1",
        revision: 7,
      }],
      audit: {
        created_by: "qc-1",
        created_at: "2026-09-27T06:00:00Z",
        updated_at: "2026-09-27T07:00:00Z",
      },
    }],
    field_timecards: [],
    equipment_status_reports: [],
    inspections: [],
    quality_records: [],
    safety_observations: [],
    punch_items: [],
    documents: [{
      document_id: "DOC-1",
      tenant_id: context.tenant_id,
      project_id: context.project_id,
      resource_type: "rfi",
      title: "RFI — foundation reinforcement",
      status: "submitted",
      storage_ref: "object://documents/DOC-1",
      content_hash: "sha256:" + "a".repeat(64),
      linked_entity_refs: ["A-101"],
      revision: context.revision,
    }],
  };
}

class StubTransport implements ApiTransport {
  public path = "";
  public paths: string[] = [];
  public context: ProjectContext | null = null;

  constructor(
    private readonly result: ApiResult<WorkspaceControlRoomReadSnapshot>,
    private readonly calendarResult: ApiResult<unknown> = {
      ok: false,
      error: { code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.not_found", available_actions: [] },
    },
  ) {}

  async get<T>(path: string, contextValue: ProjectContext): Promise<ApiResult<T>> {
    this.paths.push(path);
    if (this.paths.length === 1) {
      this.path = path;
      this.context = contextValue;
      return this.result as ApiResult<T>;
    }
    return this.calendarResult as ApiResult<T>;
  }

  async post<TRequest, TResponse>(): Promise<ApiResult<TResponse>> {
    throw new Error("POST_NOT_EXPECTED");
  }
}

test("workspace read client hydrates the control room and field issue projection", async () => {
  const transport = new StubTransport({ ok: true, data: workspaceSnapshot() });
  const result = await new WorkspaceReadClient(transport).load(context, {
    locale: "fa",
    calendarMode: "jalali",
  });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.equal(result.data.activities[0]?.id, "A-101");
  assert.deepEqual(result.data.wbsNodes.map((node) => node.id), ["WBS-1"]);
  assert.equal(result.data.fieldIssues[0]?.issueId, "issue-1");
  assert.equal(result.data.locale, "fa");
  assert.equal(result.data.direction, "rtl");
  assert.equal(result.data.calendarMode, "jalali");
  assert.equal(transport.path, WORKSPACE_CONTROL_ROOM_READ_PATH);
  assert.deepEqual(transport.context, context);
});

test("workspace read client loads the authenticated project calendar catalogue", async () => {
  const transport = new StubTransport(
    { ok: true, data: workspaceSnapshot() },
    {
      ok: true,
      data: {
        contract_version: "p6-calendar-read-api.v1",
        kind: "calendar_catalog",
        scope: { tenant_id: context.tenant_id, project_id: context.project_id, project_revision: context.revision },
        calendars: [{
          calendar_id: "CAL-PROJECT",
          calendar_version: "v3",
          kind: "working-time",
          calendar_type: "project",
          name: "Project Standard",
          record_revision: 4,
        }],
      },
    },
  );
  const result = await new WorkspaceReadClient(transport).load(context);
  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.deepEqual(result.data.calendarCatalog, {
    status: "loaded",
    calendars: [{
      calendarId: "CAL-PROJECT",
      calendarVersion: "v3",
      kind: "working-time",
      calendarType: "project",
      name: "Project Standard",
      recordRevision: 4,
    }],
    errorCode: null,
  });
  assert.equal(transport.paths[1], "/api/projects/project-1/p6/calendars");
});

test("workspace read client preserves API errors without masking them", async () => {
  const transport = new StubTransport({
    ok: false,
    error: {
      code: "FORBIDDEN",
      retryable: false,
      message_key: "error.forbidden",
      available_actions: [],
    },
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected API error");
  assert.equal(result.error.code, "FORBIDDEN");
});

test("workspace read client rejects stale envelope scope with a stable error", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      context: { ...context, revision: 6 },
    },
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected stale scope error");
  assert.equal(result.error.code, "STALE_WORKSPACE_READ_SCOPE");
});

test("workspace read client rejects unsupported envelope versions", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      contract_version: "workspace-control-room-read.v99",
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected version error");
  assert.equal(result.error.code, "UNSUPPORTED_WORKSPACE_READ_CONTRACT");
});

test("workspace read client rejects malformed read context with a stable error", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      context: null,
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected invalid context error");
  assert.equal(result.error.code, "INVALID_WORKSPACE_READ_CONTEXT");
});

test("workspace read client rejects malformed workspace with a stable error", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      workspace: null,
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected invalid workspace error");
  assert.equal(result.error.code, "INVALID_WORKSPACE_READ_WORKSPACE");
});

test("workspace read client hydrates document workflow metadata and links", async () => {
  const transport = new StubTransport({ ok: true, data: workspaceSnapshot() });
  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.equal(result.data.documents[0]?.documentId, "DOC-1");
  assert.equal(result.data.documents[0]?.resourceType, "rfi");
  assert.equal(result.data.documents[0]?.status, "submitted");
  assert.deepEqual(result.data.documents[0]?.linkedEntityRefs, ["A-101"]);
});

test("workspace read client rejects malformed document collection", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      documents: { invalid: true },
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected invalid collection error");
  assert.equal(result.error.code, "INVALID_WORKSPACE_READ_COLLECTION");
});

test("workspace read client rejects malformed procurement collection", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      procurement_quotes: { invalid: true },
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected invalid procurement collection error");
  assert.equal(result.error.code, "INVALID_WORKSPACE_READ_COLLECTION");
});

test("workspace read client rejects null optional collections", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      documents: null,
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected invalid optional collection error");
  assert.equal(result.error.code, "INVALID_WORKSPACE_READ_COLLECTION");
});

test("workspace read client rejects document revision drift", async () => {
  const snapshot = workspaceSnapshot();
  const transport = new StubTransport({
    ok: true,
    data: {
      ...snapshot,
      documents: [{
        ...snapshot.documents?.[0],
        revision: context.revision - 1,
      }],
    } as never,
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, false);
  if (result.ok) throw new Error("expected stale document scope error");
  assert.equal(result.error.code, "STALE_DOCUMENT_SCOPE");
});

class PathTransport implements ApiTransport {
  public readonly paths: string[] = [];

  constructor(private readonly responses: Readonly<Record<string, ApiResult<unknown>>>) {}

  async get<T>(path: string): Promise<ApiResult<T>> {
    this.paths.push(path);
    const result = this.responses[path];
    if (!result) throw new Error(`UNEXPECTED_PATH:${path}`);
    return result as ApiResult<T>;
  }

  async post<TRequest, TResponse>(): Promise<ApiResult<TResponse>> {
    throw new Error("POST_NOT_EXPECTED");
  }
}

const READ_PATH = WORKSPACE_CONTROL_ROOM_READ_PATH;
const CALENDARS_PATH = `/api/projects/${context.project_id}/p6/calendars`;

function calendarCatalogue(): ApiResult<unknown> {
  return {
    ok: true,
    data: {
      contract_version: "p6-calendar-read-api.v1",
      kind: "calendar_catalog",
      scope: { tenant_id: context.tenant_id, project_id: context.project_id, project_revision: context.revision },
      calendars: [{
        calendar_id: "CAL-1",
        calendar_version: "1",
        kind: "working-day",
        calendar_type: "project",
        name: "Project calendar",
        record_revision: 3,
        base_calendar_id: null,
        base_calendar_version: null,
      }],
    },
  };
}

function calendarSnapshot(
  workingWeekdays: unknown,
  holidays: unknown,
  timePeriodFactors?: Record<string, unknown>,
): ApiResult<unknown> {
  return {
    ok: true,
    data: {
      contract_version: "p6-calendar-read-api.v1",
      kind: "calendar_snapshot",
      scope: { tenant_id: context.tenant_id, project_id: context.project_id, project_revision: context.revision },
      calendar: {
        calendar_id: "CAL-1",
        calendar_version: "1",
        kind: "working-day",
        calendar_type: "project",
        name: "Project calendar",
        record_revision: 3,
        base_calendar_id: null,
        base_calendar_version: null,
      },
      snapshot: {
        system: "gregorian",
        working_weekdays: workingWeekdays,
        holidays,
        ...(timePeriodFactors ? { time_period_factors: timePeriodFactors } : {}),
      },
    },
  };
}

function calendarDayFacts(overrides: readonly { date: string; working: boolean; source: string }[] = []): ApiResult<unknown> {
  return {
    ok: true,
    data: {
      contract_version: "p6-calendar-day-facts.v1",
      kind: "calendar_day_facts",
      scope: { tenant_id: context.tenant_id, project_id: context.project_id, project_revision: context.revision },
      calendar: {
        calendar_id: "CAL-1",
        calendar_version: "1",
        kind: "working-day",
        system: "gregorian",
        record_revision: 3,
      },
      overrides,
    },
  };
}

test("workspace read resolves the primary calendar's version-bound non-working facts", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
    [`${CALENDARS_PATH}/CAL-1/1/snapshot`]: calendarSnapshot([0, 1, 2, 3, 4], ["2026-10-28"]),
    [`${CALENDARS_PATH}/CAL-1/1/day-facts`]: calendarDayFacts(),
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-1" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.deepEqual(result.data.projectCalendar, {
    status: "loaded",
    calendarId: "CAL-1",
    calendarVersion: "1",
    workingWeekdays: [0, 1, 2, 3, 4],
    holidays: ["2026-10-28"],
    workingDates: [],
    nonWorkingDates: [],
    // A snapshot that declares no Hours per Time Period offers no conversion
    // basis, so the display layer keeps the stored unit instead of assuming one.
    factors: { hours_per_day: null, hours_per_week: null, hours_per_month: null, hours_per_year: null },
    errorCode: null,
    dayFactsErrorCode: null,
  });
  assert.deepEqual(transport.paths, [READ_PATH, CALENDARS_PATH, `${CALENDARS_PATH}/CAL-1/1/snapshot`, `${CALENDARS_PATH}/CAL-1/1/day-facts`]);
});

test("workspace read carries the calendar's Hours per Time Period as the conversion basis", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
    [`${CALENDARS_PATH}/CAL-1/1/snapshot`]: calendarSnapshot([0, 1, 2, 3, 4], [], {
      hours_per_day: "8",
      hours_per_week: "40",
      hours_per_month: "173.333",
    }),
    [`${CALENDARS_PATH}/CAL-1/1/day-facts`]: calendarDayFacts(),
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-1" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  // The preferences dialog converts only with the factors the calendar stores;
  // a period it never declared stays null rather than gaining a default.
  assert.deepEqual(result.data.projectCalendar.factors, {
    hours_per_day: "8",
    hours_per_week: "40",
    hours_per_month: "173.333",
    hours_per_year: null,
  });
});

test("workspace read projects persisted exceptions through the shared-core day facts", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
    [`${CALENDARS_PATH}/CAL-1/1/snapshot`]: calendarSnapshot([0, 1, 2, 3, 4], ["2026-10-28"]),
    [`${CALENDARS_PATH}/CAL-1/1/day-facts`]: calendarDayFacts([
      { date: "2026-10-28", working: true, source: "local" },
      { date: "2026-11-04", working: false, source: "local" },
    ]),
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-1" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.deepEqual(result.data.projectCalendar.workingDates, ["2026-10-28"]);
  assert.deepEqual(result.data.projectCalendar.nonWorkingDates, ["2026-11-04"]);
  assert.equal(result.data.projectCalendar.dayFactsErrorCode, null);
});

test("workspace read keeps base shading and names a failed exception projection", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
    [`${CALENDARS_PATH}/CAL-1/1/snapshot`]: calendarSnapshot([0, 1, 2, 3, 4], ["2026-10-28"]),
    [`${CALENDARS_PATH}/CAL-1/1/day-facts`]: {
      ok: false,
      error: { code: "P6_CALENDAR_DAY_FACTS_UNRESOLVED", retryable: false, message_key: "error.request.invalid", available_actions: [] },
    },
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-1" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.equal(result.data.projectCalendar.status, "loaded");
  assert.deepEqual(result.data.projectCalendar.workingDates, []);
  assert.deepEqual(result.data.projectCalendar.nonWorkingDates, []);
  assert.equal(result.data.projectCalendar.dayFactsErrorCode, "P6_CALENDAR_DAY_FACTS_UNRESOLVED");
});

test("workspace read reports an unknown primary calendar without inventing a workweek", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-9" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.deepEqual(result.data.projectCalendar, {
    status: "unavailable",
    calendarId: "CAL-9",
    calendarVersion: null,
    workingWeekdays: [],
    holidays: [],
    workingDates: [],
    nonWorkingDates: [],
    factors: { hours_per_day: null, hours_per_week: null, hours_per_month: null, hours_per_year: null },
    errorCode: "CALENDAR_NOT_FOUND",
    dayFactsErrorCode: null,
  });
});

test("workspace read stays unshaded when no primary calendar is configured", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
  });

  const result = await new WorkspaceReadClient(transport).load(context);

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.equal(result.data.projectCalendar.status, "not-loaded");
  assert.equal(result.data.projectCalendar.errorCode, null);
  assert.deepEqual(transport.paths, [READ_PATH, CALENDARS_PATH]);
});

test("workspace read refuses a calendar snapshot without a declared workweek", async () => {
  const transport = new PathTransport({
    [READ_PATH]: { ok: true, data: workspaceSnapshot() },
    [CALENDARS_PATH]: calendarCatalogue(),
    [`${CALENDARS_PATH}/CAL-1/1/snapshot`]: calendarSnapshot([], []),
  });

  const result = await new WorkspaceReadClient(transport).load(context, { primaryCalendarId: "CAL-1" });

  assert.equal(result.ok, true);
  if (!result.ok) throw new Error("expected success");
  assert.equal(result.data.projectCalendar.status, "unavailable");
  assert.equal(result.data.projectCalendar.errorCode, "CALENDAR_WORKWEEK_MISSING");
  assert.deepEqual(result.data.projectCalendar.workingWeekdays, []);
});
