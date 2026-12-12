import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  buildProgressPayload,
  buildSuspendResumePayload,
  loadProgressActivities,
  loadProgressHistory,
  loadSuspendResume,
  mountWorkspaceProgressPage,
  parseProgressActivity,
  parseProgressHistory,
  parseSuspendResume,
  saveProgress,
  saveSuspendResume,
  suspendResumeBlockReason,
  SUSPEND_RESUME_ERROR_CODES,
  type ProgressActivity,
  type SuspendResumeRecord,
} from "./workspace-progress.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const ACTIVITY = {
  activity_id: "A140",
  name: "Piling and foundations",
  status: "Not Started",
  status_code: "Planned",
  percent_complete: null,
  actual_start: null,
  actual_finish: null,
  remaining_duration: null,
  record_revision: 3,
};

function envelope(activity: unknown = ACTIVITY) {
  return {
    contract_version: "p6-activity-master-api.v1",
    kind: "p6_activity_master",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    activity,
  };
}

const PARSED: ProgressActivity = {
  activityId: "A140",
  name: "Piling and foundations",
  status: "Not Started",
  statusCode: "Planned",
  percentComplete: null,
  actualStart: null,
  actualFinish: null,
  remainingDuration: null,
  recordRevision: 3,
};

type Calls = {
  gets: { path: string }[];
  patches: { path: string; request: unknown }[];
};

function transportWith(
  result: ApiResult<unknown>,
  calls: Calls = { gets: [], patches: [] },
  withPatch = true,
): ApiTransport {
  const transport: ApiTransport = {
    async get(path) {
      calls.gets.push({ path });
      return result as ApiResult<never>;
    },
    async post() {
      throw new Error("progress must not POST");
    },
  };
  if (withPatch) {
    transport.patch = async (path, request) => {
      calls.patches.push({ path, request });
      return result as ApiResult<never>;
    };
  }
  return transport;
}

test("progress list reads the activity master contract and preserves stored progress", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const stored = {
    ...ACTIVITY,
    status: "In Progress",
    status_code: "Active",
    percent_complete: 37.5,
    actual_start: "2026-10-07",
    remaining_duration: 5,
    record_revision: 4,
  };
  const result = await loadProgressActivities(
    transportWith({ ok: true, data: { contract_version: "p6-activity-master-api.v1", activities: [envelope(stored)] } }, calls),
    CONTEXT,
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, [{
    activityId: "A140",
    name: "Piling and foundations",
    status: "In Progress",
    statusCode: "Active",
    percentComplete: 37.5,
    actualStart: "2026-10-07",
    actualFinish: null,
    remainingDuration: 5,
    recordRevision: 4,
  }]);
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/activities" }]);
});

test("progress list fails closed on a foreign contract, a missing identity or a bad revision", async () => {
  for (const activities of [
    [{ ...envelope(), contract_version: "other-api.v1" }],
    [envelope({ ...ACTIVITY, activity_id: "" })],
    [envelope({ ...ACTIVITY, record_revision: 0 })],
    [envelope({ ...ACTIVITY, percent_complete: 120 })],
    [envelope({ ...ACTIVITY, remaining_duration: -1 })],
  ]) {
    const result = await loadProgressActivities(
      transportWith({ ok: true, data: { contract_version: "p6-activity-master-api.v1", activities } }),
      CONTEXT,
    );
    assert.equal(result.ok, false, JSON.stringify(activities));
  }
});

test("parseProgressActivity rejects a non-activity envelope", () => {
  assert.throws(() => parseProgressActivity(null), /INVALID_ACTIVITY_RECORD/);
  assert.throws(() => parseProgressActivity({}), /INVALID_ACTIVITY_RESPONSE/);
  assert.throws(() => parseProgressActivity({ ...envelope(), kind: "p6_resource" }), /INVALID_ACTIVITY_RESPONSE/);
});

test("progress payload carries the loaded revision and normalized progress values", () => {
  const payload = buildProgressPayload(PARSED, {
    status: "In Progress",
    percentComplete: " 20.5 ",
    actualStart: "2026-10-07",
    actualFinish: "",
    remainingDuration: "6",
  });
  assert.deepEqual(payload, {
    contract_version: "p6-activity-master-api.v1",
    expected_revision: 3,
    percent_complete: 20.5,
    actual_start: "2026-10-07",
    actual_finish: null,
    remaining_duration: 6,
    status: "In Progress",
  });
});

test("progress payload clears optional values only when the form is empty", () => {
  const started: ProgressActivity = {
    ...PARSED,
    status: "In Progress",
    statusCode: "Active",
    percentComplete: 37.5,
    actualStart: "2026-10-07",
    remainingDuration: 5,
    recordRevision: 9,
  };
  const payload = buildProgressPayload(started, {
    status: "In Progress",
    percentComplete: "",
    actualStart: "",
    actualFinish: "",
    remainingDuration: "",
  });
  assert.equal(payload.percent_complete, null);
  assert.equal(payload.actual_start, null);
  assert.equal(payload.remaining_duration, null);
  assert.equal(payload.expected_revision, 9);
});

test("progress payload preserves a stored timestamp when the edited day did not change", () => {
  const started: ProgressActivity = {
    ...PARSED,
    status: "In Progress",
    statusCode: "Active",
    actualStart: "2026-10-07T08:30:00",
    recordRevision: 5,
  };
  const payload = buildProgressPayload(started, {
    status: "In Progress",
    percentComplete: "40",
    actualStart: "2026-10-07",
    actualFinish: "",
    remainingDuration: "4",
  });
  assert.equal(payload.actual_start, "2026-10-07T08:30:00");
});

test("progress payload enforces the shared activity constraints before the write", () => {
  const base = {
    status: "In Progress",
    percentComplete: "40",
    actualStart: "2026-10-07",
    actualFinish: "",
    remainingDuration: "4",
  };
  const cases: { input: typeof base; code: RegExp }[] = [
    { input: { ...base, percentComplete: "101" }, code: /INVALID_PERCENT_COMPLETE/ },
    { input: { ...base, percentComplete: "-1" }, code: /INVALID_PERCENT_COMPLETE/ },
    { input: { ...base, percentComplete: "abc" }, code: /INVALID_PERCENT_COMPLETE/ },
    { input: { ...base, remainingDuration: "-2" }, code: /INVALID_REMAINING_DURATION/ },
    { input: { ...base, remainingDuration: "1.5" }, code: /INVALID_REMAINING_DURATION/ },
    { input: { ...base, actualStart: "07/10/2026" }, code: /INVALID_ACTUAL_START/ },
    {
      input: { ...base, actualFinish: "2026-10-06", remainingDuration: "0" },
      code: /FINISH_BEFORE_START/,
    },
    {
      input: { ...base, actualStart: "", actualFinish: "2026-10-08", remainingDuration: "0" },
      code: /FINISH_REQUIRES_START/,
    },
    {
      input: { ...base, actualFinish: "2026-10-08", remainingDuration: "4" },
      code: /COMPLETED_REMAINING_DURATION/,
    },
    {
      input: { ...base, actualFinish: "2026-10-08", remainingDuration: "0", percentComplete: "50" },
      code: /COMPLETED_PERCENT_REQUIRED/,
    },
    { input: { ...base, status: "Paused" }, code: /INVALID_ACTIVITY_STATUS/ },
  ];
  for (const item of cases) {
    assert.throws(() => buildProgressPayload(PARSED, item.input), item.code);
  }
});

test("saveProgress PATCHes the activity and returns the stored record", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const updated = {
    ...ACTIVITY,
    status: "In Progress",
    status_code: "Active",
    percent_complete: 20.5,
    actual_start: "2026-10-07",
    remaining_duration: 6,
    record_revision: 4,
  };
  const result = await saveProgress(
    transportWith({ ok: true, data: envelope(updated) }, calls),
    CONTEXT,
    PARSED,
    {
      status: "In Progress",
      percentComplete: "20.5",
      actualStart: "2026-10-07",
      actualFinish: "",
      remainingDuration: "6",
    },
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.recordRevision, 4);
  assert.equal(result.data.percentComplete, 20.5);
  assert.deepEqual(calls.patches, [{
    path: "/api/projects/project-1/p6/activities/A140",
    request: {
      contract_version: "p6-activity-master-api.v1",
      expected_revision: 3,
      percent_complete: 20.5,
      actual_start: "2026-10-07",
      actual_finish: null,
      remaining_duration: 6,
      status: "In Progress",
    },
  }]);
});

test("saveProgress keeps the transport receiver for the optional PATCH method", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const updated = {
    ...ACTIVITY,
    status: "In Progress",
    status_code: "Active",
    actual_start: "2026-10-12",
    remaining_duration: 9,
    record_revision: 2,
  };
  class BoundTransport implements ApiTransport {
    readonly calls = calls;
    async get(): Promise<ApiResult<never>> {
      throw new Error("unused");
    }
    async post(): Promise<ApiResult<never>> {
      throw new Error("unused");
    }
    async patch(path: string, request: unknown): Promise<ApiResult<never>> {
      this.calls.patches.push({ path, request });
      return { ok: true, data: envelope(updated) } as ApiResult<never>;
    }
  }
  const result = await saveProgress(new BoundTransport(), CONTEXT, PARSED, {
    status: "In Progress",
    percentComplete: "15",
    actualStart: "2026-10-12",
    actualFinish: "",
    remainingDuration: "9",
  });
  assert.equal(result.ok, true);
  assert.equal(calls.patches.length, 1);
  assert.equal(calls.patches[0]?.path, "/api/projects/project-1/p6/activities/A140");
});

test("saveProgress refuses an invalid draft or a transport without PATCH and writes nothing", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const invalid = await saveProgress(
    transportWith({ ok: true, data: envelope() }, calls),
    CONTEXT,
    PARSED,
    {
      status: "In Progress",
      percentComplete: "101",
      actualStart: "",
      actualFinish: "",
      remainingDuration: "",
    },
  );
  assert.equal(invalid.ok, false);
  if (!invalid.ok) assert.equal(invalid.error.code, "INVALID_PERCENT_COMPLETE");
  assert.deepEqual(calls.patches, []);

  const unsupported = await saveProgress(
    transportWith({ ok: true, data: envelope() }, calls, false),
    CONTEXT,
    PARSED,
    {
      status: "In Progress",
      percentComplete: "10",
      actualStart: "",
      actualFinish: "",
      remainingDuration: "2",
    },
  );
  assert.equal(unsupported.ok, false);
  if (!unsupported.ok) assert.equal(unsupported.error.code, "PROGRESS_TRANSPORT_UNAVAILABLE");
  assert.deepEqual(calls.patches, []);
});

const HISTORY = {
  contract_version: "p6-activity-progress-history-api.v1",
  kind: "p6_activity_progress_history",
  scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
  activity_id: "A140",
  events: [
    {
      event_id: "A140@4",
      activity_id: "A140",
      recorded_at: "2026-11-12T08:30:00+00:00",
      actor_user_id: "preview-planner",
      from_record_revision: 3,
      to_record_revision: 4,
      changes: [
        { field: "actual_start", before: null, after: "2026-10-07" },
        { field: "percent_complete", before: null, after: "20.0" },
      ],
      out_of_sequence: {
        is_out_of_sequence: true,
        findings: [
          {
            code: "FS_PREDECESSOR_NOT_FINISHED",
            relationship_id: "REL-RPS-130",
            predecessor_id: "A130",
            relationship_type: "FS",
          },
        ],
      },
    },
  ],
  percent_complete_trend: [
    { to_record_revision: 4, recorded_at: "2026-11-12T08:30:00+00:00", percent_complete: "20.0" },
  ],
  out_of_sequence_review: {
    evaluated_event_id: "A140@4",
    evaluated_at: "2026-11-12T08:30:00+00:00",
    is_out_of_sequence: true,
    findings: [
      {
        code: "FS_PREDECESSOR_NOT_FINISHED",
        relationship_id: "REL-RPS-130",
        predecessor_id: "A130",
        relationship_type: "FS",
      },
    ],
  },
};

test("progress history reads the append-only event contract", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const result = await loadProgressHistory(
    transportWith({ ok: true, data: HISTORY }, calls),
    CONTEXT,
    "A140",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.events.length, 1);
  const event = result.data.events[0];
  assert.equal(event.eventId, "A140@4");
  assert.equal(event.fromRecordRevision, 3);
  assert.equal(event.toRecordRevision, 4);
  assert.equal(event.outOfSequence, true);
  assert.equal(event.findings[0].code, "FS_PREDECESSOR_NOT_FINISHED");
  assert.equal(event.findings[0].predecessorId, "A130");
  assert.deepEqual(event.changes, [
    { field: "actual_start", before: null, after: "2026-10-07" },
    { field: "percent_complete", before: null, after: "20.0" },
  ]);
  assert.deepEqual(result.data.trend, [
    { toRecordRevision: 4, percentComplete: "20.0" },
  ]);
  assert.equal(result.data.review?.isOutOfSequence, true);
  assert.deepEqual(calls.gets, [
    { path: "/api/projects/project-1/p6/activities/A140/progress-history" },
  ]);
});

test("progress history fails closed on a foreign contract or malformed events", async () => {
  const malformed: unknown[] = [
    { ...HISTORY, contract_version: "other-api.v1" },
    { ...HISTORY, kind: "p6_activity_master" },
    { ...HISTORY, events: [{ ...HISTORY.events[0], event_id: "" }] },
    { ...HISTORY, events: [{ ...HISTORY.events[0], from_record_revision: 0 }] },
    { ...HISTORY, events: [{ ...HISTORY.events[0], out_of_sequence: null }] },
    { ...HISTORY, percent_complete_trend: [{ to_record_revision: 0, percent_complete: "1" }] },
    { ...HISTORY, out_of_sequence_review: { evaluated_event_id: "", is_out_of_sequence: true, findings: [] } },
  ];
  for (const data of malformed) {
    const result = await loadProgressHistory(
      transportWith({ ok: true, data }),
      CONTEXT,
      "A140",
    );
    assert.equal(result.ok, false, JSON.stringify(data));
  }
  assert.throws(() => parseProgressHistory(null), /INVALID_PROGRESS_HISTORY/);
});

test("progress history accepts an empty register and a null review", async () => {
  const result = await loadProgressHistory(
    transportWith({
      ok: true,
      data: { ...HISTORY, events: [], percent_complete_trend: [], out_of_sequence_review: null },
    }),
    CONTEXT,
    "A140",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data.events, []);
  assert.deepEqual(result.data.trend, []);
  assert.equal(result.data.review, null);
});

const PERIOD_LIST = {
  contract_version: "p6-financial-period-api.v1",
  financial_periods: [
    {
      contract_version: "p6-financial-period-api.v1",
      kind: "p6_financial_period",
      financial_period: {
        period_id: "2026-09",
        name: "Sep 2026",
        start_date: "2026-09-01",
        end_date: "2026-09-30",
        status: "OPEN",
      },
    },
  ],
};

const PERIOD_ACTUAL_LIST = {
  contract_version: "p6-activity-period-actual-api.v1",
  activity_period_actuals: [
    {
      contract_version: "p6-activity-period-actual-api.v1",
      kind: "p6_activity_period_actual",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
      activity_period_actual: {
        actual_id: "SPP-A140-2026-09",
        activity_id: "A140",
        period_id: "2026-09",
        actual_units: "3.125",
        actual_cost: "20.50",
        unit: "h",
        currency: "USD",
        note: "period actual",
      },
    },
  ],
};

function mountProgressHost() {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelector: () => null,
    querySelectorAll: () => [],
    contains: () => true,
  };
  const clickRow = (activityId: string): void => {
    const target = {
      dataset: { activityId },
      closest: (selector: string) => (selector === "[data-progress-row]" ? target : null),
    };
    listeners.get("click")?.({ target } as unknown as Event);
  };
  const submitPeriodActual = (values: Record<string, string>): void => {
    const form = {
      matches: (selector: string) => selector === "[data-period-actual-form]",
      querySelector: (selector: string) => {
        const match = /\[name="([^"]+)"\]/.exec(selector);
        return { value: match ? values[match[1]] ?? "" : "" };
      },
    };
    listeners.get("submit")?.({ target: form, preventDefault: () => {} } as unknown as Event);
  };
  return { host, clickRow, submitPeriodActual };
}

function progressTransport(
  postResult: ApiResult<unknown>,
  calls: { gets: string[]; posts: { path: string; request: unknown }[] },
): ApiTransport {
  return {
    async get<T>(path: string): Promise<ApiResult<T>> {
      calls.gets.push(path);
      if (path === "/api/projects/project-1/p6/activities") {
        return { ok: true, data: { contract_version: "p6-activity-master-api.v1", activities: [envelope()] } } as ApiResult<T>;
      }
      if (path === "/api/projects/project-1/p6/activities/A140/progress-history") {
        return { ok: true, data: { ...HISTORY, events: [], percent_complete_trend: [], out_of_sequence_review: null } } as ApiResult<T>;
      }
      if (path === "/api/projects/project-1/p6/financial-periods") {
        return { ok: true, data: PERIOD_LIST } as ApiResult<T>;
      }
      if (path === "/api/projects/project-1/p6/activity-period-actuals") {
        return { ok: true, data: PERIOD_ACTUAL_LIST } as ApiResult<T>;
      }
      throw new Error(`unexpected GET ${path}`);
    },
    async post(path, request) {
      calls.posts.push({ path, request });
      return postResult as ApiResult<never>;
    },
  };
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("the Progress page renders stored period performance and posts an exact period actual", async () => {
  const calls = { gets: [] as string[], posts: [] as { path: string; request: unknown }[] };
  const { host, clickRow, submitPeriodActual } = mountProgressHost();
  mountWorkspaceProgressPage(host as unknown as HTMLElement, {
    transport: progressTransport({ ok: true, data: PERIOD_ACTUAL_LIST.activity_period_actuals[0] }, calls),
    context: CONTEXT,
    locale: "en",
  });
  await tick();
  await tick();
  assert.match(host.innerHTML, /Stored Period Performance/);
  assert.match(host.innerHTML, /Sep 2026/);
  assert.match(host.innerHTML, /SPP-A140-2026-09/);
  assert.match(host.innerHTML, /3\.125/);
  assert.match(host.innerHTML, /immutable/);

  clickRow("A140");
  await tick();
  submitPeriodActual({
    "period-id": "2026-09",
    "period-units": "3.125",
    "period-cost": "20.50",
    "period-unit": "h",
    "period-currency": "USD",
    "period-note": "period actual",
  });
  await tick();
  await tick();
  assert.deepEqual(calls.posts, [
    {
      path: "/api/projects/project-1/p6/activity-period-actuals",
      request: {
        contract_version: "p6-activity-period-actual-api.v1",
        actual_id: "SPP-A140-2026-09",
        activity_id: "A140",
        period_id: "2026-09",
        actual_units: "3.125",
        actual_cost: "20.50",
        unit: "h",
        currency: "USD",
        note: "period actual",
      },
    },
  ]);
  assert.match(host.innerHTML, /Period actual stored for 2026-09\./);
});

test("the Progress page explains an immutable stored period actual in Persian", async () => {
  const calls = { gets: [] as string[], posts: [] as { path: string; request: unknown }[] };
  const { host, clickRow, submitPeriodActual } = mountProgressHost();
  mountWorkspaceProgressPage(host as unknown as HTMLElement, {
    transport: progressTransport(
      {
        ok: false,
        error: {
          code: "IMMUTABLE_ACTIVITY_PERIOD_ACTUAL",
          retryable: false,
          message_key: "error.request.invalid",
          available_actions: [],
        },
      },
      calls,
    ),
    context: CONTEXT,
    locale: "fa",
  });
  await tick();
  await tick();
  clickRow("A140");
  await tick();
  submitPeriodActual({
    "period-id": "2026-09",
    "period-units": "4",
    "period-cost": "",
    "period-unit": "",
    "period-currency": "",
    "period-note": "",
  });
  await tick();
  await tick();
  assert.match(host.innerHTML, /تغییرناپذیر/);
  assert.match(host.innerHTML, /واقعی دوره/);
});

// PRO-004 — the Status tab's two interruption days (Help v26, Activity field dictionary printed p.4 of
// 68 and "Suspend or resume an activity's progress" printed p.16 of 61).

const SUSPEND_ACTIVITY = {
  ...ACTIVITY,
  status: "In Progress",
  status_code: "Active",
  actual_start: "2026-11-02",
  activity_type: "Task Dependent",
  suspend_date: "2026-11-06",
  resume_date: "2026-11-09",
};

const SUSPEND_RECORD: SuspendResumeRecord = {
  activityId: "A140",
  recordRevision: 3,
  actualStart: "2026-11-02",
  actualFinish: null,
  activityType: "Task Dependent",
  suspendDate: "2026-11-06",
  resumeDate: "2026-11-09",
};

test("suspend/resume reads the stored interruption days from the activity master contract", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const result = await loadSuspendResume(
    transportWith({ ok: true, data: envelope(SUSPEND_ACTIVITY) }, calls),
    CONTEXT,
    "A140",
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, SUSPEND_RECORD);
  assert.deepEqual(calls.gets, [{ path: "/api/projects/project-1/p6/activities/A140" }]);
});

test("suspend/resume rejects a foreign contract and an unusable activity identity", () => {
  assert.throws(
    () => parseSuspendResume(envelope({ ...SUSPEND_ACTIVITY, activity_id: "" })),
    /INVALID_ACTIVITY_RECORD/,
  );
  assert.throws(
    () => parseSuspendResume(envelope({ ...SUSPEND_ACTIVITY, record_revision: 0 })),
    /INVALID_ACTIVITY_RECORD/,
  );
  assert.throws(
    () => parseSuspendResume(envelope({ ...SUSPEND_ACTIVITY, activity_type: "  " })),
    /INVALID_ACTIVITY_RECORD/,
  );
  assert.throws(
    () => parseSuspendResume({ ...envelope(SUSPEND_ACTIVITY), contract_version: "other-api.v1" }),
    /INVALID_ACTIVITY_RESPONSE/,
  );
  assert.throws(
    () => parseSuspendResume(envelope({ ...SUSPEND_ACTIVITY, suspend_date: 20261106 })),
    /INVALID_ACTIVITY_RECORD/,
  );
});

test("suspend/resume blocks each Help entry rule with the code the server uses", () => {
  assert.equal(suspendResumeBlockReason(SUSPEND_RECORD, { suspendDate: "2026-11-05", resumeDate: "2026-11-10" }), null);
  assert.equal(
    suspendResumeBlockReason(
      { ...SUSPEND_RECORD, activityType: "Level of Effort" },
      { suspendDate: "2026-11-05", resumeDate: "2026-11-10" },
    ),
    SUSPEND_RESUME_ERROR_CODES.activityTypeNotAllowed,
  );
  assert.equal(
    suspendResumeBlockReason(SUSPEND_RECORD, { suspendDate: "", resumeDate: "2026-11-10" }),
    SUSPEND_RESUME_ERROR_CODES.resumeWithoutSuspend,
  );
  assert.equal(
    suspendResumeBlockReason(
      { ...SUSPEND_RECORD, actualStart: null },
      { suspendDate: "2026-11-05", resumeDate: "" },
    ),
    SUSPEND_RESUME_ERROR_CODES.actualStartRequired,
  );
  assert.equal(
    suspendResumeBlockReason(SUSPEND_RECORD, { suspendDate: "2026-11-02", resumeDate: "" }),
    SUSPEND_RESUME_ERROR_CODES.notAfterActualStart,
  );
  assert.equal(
    suspendResumeBlockReason(SUSPEND_RECORD, { suspendDate: "2026-11-10", resumeDate: "2026-11-09" }),
    SUSPEND_RESUME_ERROR_CODES.notAfterSuspend,
  );
  assert.equal(
    suspendResumeBlockReason(
      { ...SUSPEND_RECORD, actualFinish: "2026-11-10" },
      { suspendDate: "2026-11-05", resumeDate: "2026-11-10" },
    ),
    SUSPEND_RESUME_ERROR_CODES.notBeforeActualFinish,
  );
  // Leaving both boxes empty clears the interruption; no rule can be broken by absent dates.
  assert.equal(suspendResumeBlockReason(SUSPEND_RECORD, { suspendDate: "", resumeDate: "" }), null);
});

test("suspend/resume payloads always carry both keys so a clear is expressible", () => {
  assert.deepEqual(buildSuspendResumePayload(SUSPEND_RECORD, { suspendDate: "2026-11-05", resumeDate: "2026-11-10" }), {
    contract_version: "p6-activity-master-api.v1",
    expected_revision: 3,
    suspend_date: "2026-11-05",
    resume_date: "2026-11-10",
  });
  assert.deepEqual(buildSuspendResumePayload(SUSPEND_RECORD, { suspendDate: "", resumeDate: "" }), {
    contract_version: "p6-activity-master-api.v1",
    expected_revision: 3,
    suspend_date: null,
    resume_date: null,
  });
  assert.throws(
    () => buildSuspendResumePayload(SUSPEND_RECORD, { suspendDate: "2026-11-05", resumeDate: "2026-11-04" }),
    new RegExp(SUSPEND_RESUME_ERROR_CODES.notAfterSuspend),
  );
});

test("suspend/resume saves through PATCH and returns the stored record", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const saved = { ...SUSPEND_ACTIVITY, suspend_date: "2026-11-05", resume_date: "2026-11-10" };
  const result = await saveSuspendResume(
    transportWith({ ok: true, data: envelope(saved) }, calls),
    CONTEXT,
    SUSPEND_RECORD,
    { suspendDate: "2026-11-05", resumeDate: "2026-11-10" },
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.suspendDate, "2026-11-05");
  assert.equal(result.data.resumeDate, "2026-11-10");
  assert.deepEqual(calls.patches, [
    {
      path: "/api/projects/project-1/p6/activities/A140",
      request: {
        contract_version: "p6-activity-master-api.v1",
        expected_revision: 3,
        suspend_date: "2026-11-05",
        resume_date: "2026-11-10",
      },
    },
  ]);
});

test("suspend/resume never reaches the network for an entry it can already reject", async () => {
  const calls: Calls = { gets: [], patches: [] };
  const result = await saveSuspendResume(
    transportWith({ ok: true, data: envelope(SUSPEND_ACTIVITY) }, calls),
    CONTEXT,
    SUSPEND_RECORD,
    { suspendDate: "nonsense", resumeDate: "" },
  );
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_SUSPEND_DATE");
  assert.deepEqual(calls.patches, []);

  const blocked = await saveSuspendResume(
    transportWith({ ok: true, data: envelope(SUSPEND_ACTIVITY) }, calls),
    CONTEXT,
    SUSPEND_RECORD,
    { suspendDate: "2026-11-01", resumeDate: "" },
  );
  assert.equal(blocked.ok, false);
  if (blocked.ok) return;
  assert.equal(blocked.error.code, SUSPEND_RESUME_ERROR_CODES.notAfterActualStart);
  assert.deepEqual(calls.patches, []);
});

test("suspend/resume reports an unavailable PATCH and a rejected server rule by their codes", async () => {
  const noPatch = await saveSuspendResume(
    transportWith({ ok: true, data: envelope(SUSPEND_ACTIVITY) }, { gets: [], patches: [] }, false),
    CONTEXT,
    SUSPEND_RECORD,
    { suspendDate: "2026-11-05", resumeDate: "2026-11-10" },
  );
  assert.equal(noPatch.ok, false);
  if (noPatch.ok) return;
  assert.equal(noPatch.error.code, "PROGRESS_TRANSPORT_UNAVAILABLE");

  const rejected: ApiResult<never> = {
    ok: false,
    error: {
      code: SUSPEND_RESUME_ERROR_CODES.notBeforeActualFinish,
      retryable: false,
      message_key: "error.request.invalid",
      available_actions: [],
    },
  };
  const calls: Calls = { gets: [], patches: [] };
  const transport: ApiTransport = {
    async get() {
      return { ok: true, data: envelope(SUSPEND_ACTIVITY) } as ApiResult<never>;
    },
    async post() {
      throw new Error("suspend/resume must not POST");
    },
    async patch() {
      calls.patches.push({ path: "patched", request: null });
      return rejected;
    },
  };
  const result = await saveSuspendResume(
    transport,
    CONTEXT,
    SUSPEND_RECORD,
    { suspendDate: "2026-11-05", resumeDate: "2026-11-10" },
  );
  assert.equal(result, rejected);
  assert.equal(calls.patches.length, 1);
});

