import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  RELATIONSHIP_LAG_API_VERSION,
  applyRelationshipLagRegister,
  loadRelationshipLagRegister,
  parseRelationshipLagDto,
  parseRelationshipLagRegister,
  relationshipLagRegisterPath,
  RELATIONSHIP_LAG_FIXED_OPTIONS,
  RELATIONSHIP_LAG_FOLLOW_PROJECT,
  RELATIONSHIP_LAG_LABELS,
  RELATIONSHIP_LAG_OPTIONS,
  clearRelationshipLag,
  parseRelationshipLag,
  relationshipLagCopy,
  relationshipLagPath,
  relationshipLagPayload,
  saveRelationshipLag,
  validateRelationshipLagDraft,
} from "./relationship-lag.js";

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  async delete<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    this.calls.push({ method: "DELETE", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}

const context = { tenant_id: "tenant-1", project_id: "p1", revision: 7 };
const PATH = "/api/projects/p1/p6/relationships/REL-1/lag-calendar";

const dto = (over: Record<string, unknown> = {}) => ({
  contract_version: RELATIONSHIP_LAG_API_VERSION,
  kind: "p6_relationship_lag_calendar",
  scope: { tenant_id: "tenant-1", project_id: "p1", project_revision: 7 },
  assignment: {
    relationship_id: "REL-1",
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
    calendar_id: null,
    calendar_version: null,
    record_revision: 1,
    ...over,
  },
});

test("the client vocabulary is Help's four policies with two fixed calendars", () => {
  assert.deepEqual([...RELATIONSHIP_LAG_OPTIONS], [
    "SUCCESSOR_ACTIVITY_CALENDAR",
    "PREDECESSOR_ACTIVITY_CALENDAR",
    "24_HOUR_CALENDAR",
    "PROJECT_DEFAULT_CALENDAR",
  ]);
  assert.deepEqual([...RELATIONSHIP_LAG_FIXED_OPTIONS], ["24_HOUR_CALENDAR", "PROJECT_DEFAULT_CALENDAR"]);
  for (const option of RELATIONSHIP_LAG_OPTIONS) {
    assert.ok(RELATIONSHIP_LAG_LABELS[option].en.length > 0, option);
    assert.ok(RELATIONSHIP_LAG_LABELS[option].fa.length > 0, option);
  }
});

test("the draft is refused locally before any request leaves the panel", () => {
  for (const draft of [
    { option: "", calendarId: "", calendarVersion: "" },
    { option: "   ", calendarId: "", calendarVersion: "" },
  ]) {
    const result = validateRelationshipLagDraft(draft);
    assert.equal(result.ok, false);
    assert.equal((result as { code: string }).code, "RELATIONSHIP_LAG_OPTION_REQUIRED");
  }
  const unknown = validateRelationshipLagDraft({
    option: " calendar_of_the_week ",
    calendarId: "",
    calendarVersion: "",
  });
  assert.equal(unknown.ok, false);
  assert.equal((unknown as { code: string }).code, "RELATIONSHIP_LAG_UNKNOWN_OPTION:calendar_of_the_week");
  // Help describes the 24 Hour and Project Default calendars as fixed, so the
  // reference fields have nothing to name.
  const fixed = validateRelationshipLagDraft({
    option: "24_hour_calendar",
    calendarId: "CAL-2",
    calendarVersion: "v9",
  });
  assert.equal(fixed.ok, false);
  assert.equal((fixed as { code: string }).code, "RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:24_HOUR_CALENDAR");
  const half = validateRelationshipLagDraft({
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendarId: "CAL-2",
    calendarVersion: "",
  });
  assert.equal(half.ok, false);
  assert.equal((half as { code: string }).code, "RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE");
});

test("a locally refused draft costs the route nothing", async () => {
  const transport = new FakeTransport();
  const result = await saveRelationshipLag(transport, "p1", "REL-1", {
    option: "24_HOUR_CALENDAR",
    calendarId: "CAL-2",
    calendarVersion: "v9",
  }, context);
  assert.deepEqual(result, { ok: false, code: "RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:24_HOUR_CALENDAR" });
  assert.deepEqual(transport.calls, []);
});

test("an accepted draft normalises the option and trims the reference", () => {
  const accepted = validateRelationshipLagDraft({
    option: "successor_activity_calendar",
    calendarId: " CAL-2 ",
    calendarVersion: " v9 ",
  });
  assert.equal(accepted.ok, true);
  const request = (accepted as { request: Record<string, unknown> }).request;
  assert.deepEqual(request, {
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendarId: "CAL-2",
    calendarVersion: "v9",
    expectedRevision: null,
  });
  assert.deepEqual(relationshipLagPayload(request as never), {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendar_id: "CAL-2",
    calendar_version: "v9",
  });
  // An absent revision is omitted rather than sent as null, which the route reads
  // as a malformed integer.
  assert.deepEqual(relationshipLagPayload({
    option: "PROJECT_DEFAULT_CALENDAR",
    calendarId: null,
    calendarVersion: null,
    expectedRevision: null,
  }), {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: "PROJECT_DEFAULT_CALENDAR",
  });
});

test("the sub-route addresses the relationship inside its own project", () => {
  assert.equal(relationshipLagPath("p 1", "REL/1"), "/api/projects/p%201/p6/relationships/REL%2F1/lag-calendar");
});

test("the GET envelope's override is read, and an unknown shape is no override", () => {
  assert.deepEqual(parseRelationshipLag({ relationship_id: "REL-1", assignment: dto() }), {
    relationshipId: "REL-1",
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
    calendarId: null,
    calendarVersion: null,
    recordRevision: 1,
  });
  assert.equal(parseRelationshipLag({ relationship_id: "REL-1", assignment: null }), null);
  assert.equal(parseRelationshipLag(null), null);
  assert.equal(parseRelationshipLag({ assignment: dto({ option: "CALENDAR_OF_THE_WEEK" }) }), null);
  // A row the register has never written carries revision 0; the client keeps that
  // honest zero instead of inventing a revision to send back.
  assert.deepEqual(parseRelationshipLag({ assignment: dto({ record_revision: 0 }) })?.recordRevision, 0);
});

test("a first override is created without a revision, after the row has been read", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { relationship_id: "REL-1", assignment: null } }, { ok: true, data: dto() });
  const result = await saveRelationshipLag(transport, "p1", "REL-1", {
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
    calendarId: "",
    calendarVersion: "",
  }, context);
  assert.deepEqual(transport.calls.map((call) => call.method), ["GET", "POST"]);
  assert.equal(transport.calls[0].path, PATH);
  assert.deepEqual(transport.calls[1].request, {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
  });
  assert.deepEqual(result, { ok: true, assignment: {
    relationshipId: "REL-1",
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
    calendarId: null,
    calendarVersion: null,
    recordRevision: 1,
  } });
});

test("an existing override is rewritten under the revision just read", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { assignment: dto({ record_revision: 3 }) } },
    { ok: true, data: dto({ option: "PROJECT_DEFAULT_CALENDAR", record_revision: 4 }) },
  );
  const result = await saveRelationshipLag(transport, "p1", "REL-1", {
    option: "PROJECT_DEFAULT_CALENDAR",
    calendarId: "",
    calendarVersion: "",
  }, context);
  assert.equal((transport.calls[1].request as Record<string, unknown>).expected_revision, 3);
  assert.equal(result.ok, true);
  assert.equal((result as { assignment: { recordRevision: number } }).assignment.recordRevision, 4);
});

test("a server refusal is reported with its own code and no fake success", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { assignment: dto({ record_revision: 2 }) } },
    { ok: false, error: { code: "RELATIONSHIP_LAG_STALE_REVISION", message_key: "error.revision.conflict", status: 409 } as never },
  );
  const result = await saveRelationshipLag(transport, "p1", "REL-1", {
    option: "24_HOUR_CALENDAR",
    calendarId: "",
    calendarVersion: "",
  }, context);
  assert.deepEqual(result, { ok: false, code: "RELATIONSHIP_LAG_STALE_REVISION" });
});

test("a stored calendar reference survives the round trip", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { assignment: null } },
    { ok: true, data: dto({ option: "SUCCESSOR_ACTIVITY_CALENDAR", calendar_id: "CAL-2", calendar_version: "v9" }) },
  );
  const result = await saveRelationshipLag(transport, "p1", "REL-1", {
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendarId: "CAL-2",
    calendarVersion: "v9",
  }, context);
  assert.deepEqual((transport.calls[1].request as Record<string, unknown>), {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendar_id: "CAL-2",
    calendar_version: "v9",
  });
  assert.equal((result as { assignment: { calendarId: string | null } }).assignment.calendarId, "CAL-2");
});

test("clearing reads first and never deletes a row that is not there", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { assignment: null } });
  const result = await clearRelationshipLag(transport, "p1", "REL-1", context);
  assert.deepEqual(result, { ok: false, code: "RELATIONSHIP_LAG_NO_OVERRIDE" });
  assert.deepEqual(transport.calls.map((call) => call.method), ["GET"]);
});

test("clearing sends the revision the read reported and drops the override", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { assignment: dto({ record_revision: 2 }) } },
    { ok: true, data: { kind: "p6_relationship_lag_calendar_clear", deleted: true } },
  );
  const result = await clearRelationshipLag(transport, "p1", "REL-1", context);
  assert.deepEqual((transport.calls[1].request as Record<string, unknown>), { expected_revision: 2 });
  assert.deepEqual(result, { ok: true, assignment: null });
});

test("a delete the transport cannot perform is named instead of silently skipped", async () => {
  const transport = new FakeTransport();
  // An own property shadows the class method, which is how a transport built
  // without DELETE support actually looks to the client.
  Object.assign(transport, { delete: undefined });
  const result = await clearRelationshipLag(transport, "p1", "REL-1", context);
  assert.deepEqual(result, { ok: false, code: "DELETE_TRANSPORT_UNAVAILABLE" });
  assert.deepEqual(transport.calls, []);
});

test("a receipt that says nothing was deleted is not success", async () => {
  const transport = new FakeTransport();
  transport.responses.push(
    { ok: true, data: { assignment: dto() } },
    { ok: true, data: { kind: "p6_relationship_lag_calendar_clear", deleted: false } },
  );
  const result = await clearRelationshipLag(transport, "p1", "REL-1", context);
  assert.deepEqual(result, { ok: false, code: "RELATIONSHIP_LAG_NOT_DELETED" });
});

test("each refusal the sub-route answers gets its own copy", () => {
  const seen = new Set<string>();
  for (const code of [
    "RELATIONSHIP_LAG_STALE_REVISION",
    "RELATIONSHIP_LAG_MODE_UNSUPPORTED",
    "RELATIONSHIP_LAG_AMBIGUOUS_PAIR",
    "RELATIONSHIP_LAG_NO_OVERRIDE",
    "RELATIONSHIP_LAG_CALENDAR_NOT_FOUND:CAL-2@v9",
    "RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:24_HOUR_CALENDAR",
    "RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND",
    "SOMETHING_NEW",
  ]) {
    const copy = relationshipLagCopy(code);
    assert.ok(copy.en.length > 0 && copy.fa.length > 0, code);
    seen.add(copy.en);
  }
  // A generic fallback must not swallow the refusals the panel can actually cause.
  assert.equal(seen.size, 8, "refusal copy collapsed onto one paragraph");
  assert.equal(RELATIONSHIP_LAG_FOLLOW_PROJECT, "");
});

test("the register read is one request addressed to the project, not a row", () => {
  assert.equal(relationshipLagRegisterPath("p 1"), "/api/projects/p%201/p6/relationships/lag-calendar");
});

test("the register is keyed by relationship and unreadable rows drop out", () => {
  const register = parseRelationshipLagRegister({
    assignments: [
      dto({ option: "PREDECESSOR_ACTIVITY_CALENDAR" }),
      dto({ relationship_id: "", option: "24_HOUR_CALENDAR" }),
      dto({ relationship_id: "REL-3", option: "CALENDAR_OF_THE_WEEK" }),
      dto({ relationship_id: "REL-4", option: "SUCCESSOR_ACTIVITY_CALENDAR", calendar_id: "CAL-2", calendar_version: "v9" }),
    ],
  });
  assert.deepEqual([...register.keys()], ["REL-1", "REL-4"]);
  assert.deepEqual(register.get("REL-4"), {
    relationshipId: "REL-4",
    option: "SUCCESSOR_ACTIVITY_CALENDAR",
    calendarId: "CAL-2",
    calendarVersion: "v9",
    recordRevision: 1,
  });
  // A payload without the register array is an empty register, never a throw.
  assert.equal(parseRelationshipLagRegister(null).size, 0);
  assert.equal(parseRelationshipLagRegister({ assignments: "nope" }).size, 0);
  assert.deepEqual(parseRelationshipLagDto(dto()), {
    relationshipId: "REL-1",
    option: "PREDECESSOR_ACTIVITY_CALENDAR",
    calendarId: null,
    calendarVersion: null,
    recordRevision: 1,
  });
});

test("a failed register read leaves the panel on the project option", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: false,
    error: { code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.not_found", available_actions: [] } as never,
  });
  const register = await loadRelationshipLagRegister(transport, "p1", context);
  assert.equal(register.size, 0);
  assert.deepEqual(transport.calls.map((call) => call.path), [relationshipLagRegisterPath("p1")]);
});

test("stamping writes an explicit null so a cleared row cannot keep its old choice", () => {
  const rows = [
    { id: "REL-1", lagCalendarOption: "PREDECESSOR_ACTIVITY_CALENDAR", lagCalendarId: null, lagCalendarVersion: null },
    { id: "REL-2" },
  ];
  const register = parseRelationshipLagRegister({
    assignments: [dto({ relationship_id: "REL-2", option: "SUCCESSOR_ACTIVITY_CALENDAR", calendar_id: "CAL-2", calendar_version: "v9" })],
  });
  const stamped = applyRelationshipLagRegister(rows, register);
  assert.deepEqual(stamped, [
    { id: "REL-1", lagCalendarOption: null, lagCalendarId: null, lagCalendarVersion: null },
    { id: "REL-2", lagCalendarOption: "SUCCESSOR_ACTIVITY_CALENDAR", lagCalendarId: "CAL-2", lagCalendarVersion: "v9" },
  ]);
  // The original rows are untouched, so the caller can still compare against them.
  assert.equal(rows[0].lagCalendarOption, "PREDECESSOR_ACTIVITY_CALENDAR");
});
