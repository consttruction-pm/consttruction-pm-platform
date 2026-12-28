import assert from "node:assert/strict";
import test from "node:test";

import { readLayoutPatch } from "./workspace-dialogs.js";
import { DEFAULT_PRESENTATION, DEFAULT_FORMATS, CODE_DISPLAYS, normalizeFormats } from "./workspace-presentation.js";
import {
  codeCellText,
  codeValueColour,
  createActivityCodeDefinition,
  joinActivityCodes,
  loadActivityCodes,
  P6_CODE_VALUE_COLOUR_DEFAULT,
  P6_CODE_VALUE_COLOUR_REMOVED,
  parseP6CodeAssignments,
  parseP6CodeDefinitions,
  removeActivityCode,
  updateCodeDefinition,
} from "./workspace-codes.js";
import { renderActivityDetailsPanel } from "./workspace-activity-details.js";
import type { WorkspaceActivityRow } from "./workspace-model.js";

/**
 * Fixtures copied from the preview runtime's own answers (docs/qa/tools/
 * v26-help-parity-audit/logs/v6codes2.server.log): the seeded dictionary stores
 * Activity Status and Discipline, and A130 carries IP plus CW. Nothing here is
 * invented to make a case pass.
 */
const CODES_PAYLOAD = {
  contract_version: "p6-code-api.v1",
  codes: [
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      code: {
        code_id: "ACTIVITY_STATUS",
        name: "Activity Status",
        subject_area: "ACTIVITY",
        scope_kind: "PROJECT",
        scope_key: "preview-rps-01",
        values: [
          { value_id: "C", value: "C", description: "Completed" },
          { value_id: "IP", value: "IP", description: "In Progress" },
          { value_id: "NS", value: "NS", description: "Not Started" },
        ],
      },
    },
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      code: {
        code_id: "DISCIPLINE",
        name: "Discipline",
        subject_area: "ACTIVITY",
        scope_kind: "PROJECT",
        scope_key: "preview-rps-01",
        values: [{ value_id: "CW", value: "CW", description: "Civil works" }],
      },
    },
  ],
};

const ASSIGNMENTS_PAYLOAD = {
  contract_version: "p6-code-assignment-api.v1",
  assignments: [
    {
      contract_version: "p6-code-assignment-api.v1",
      kind: "p6_code_assignment",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      assignment: { code_id: "ACTIVITY_STATUS", value_id: "IP", owner_type: "ACTIVITY", owner_id: "A130", metadata: {} },
    },
    {
      contract_version: "p6-code-assignment-api.v1",
      kind: "p6_code_assignment",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      assignment: { code_id: "DISCIPLINE", value_id: "CW", owner_type: "ACTIVITY", owner_id: "A130", metadata: {} },
    },
  ],
};

const ACTIVITIES: WorkspaceActivityRow[] = [
  { id: "act-2", wbsId: "wbs-1", code: "A130", name: "Pour foundation" },
];

function transport(responses: Record<string, unknown>) {
  const calls: string[] = [];
  return {
    calls,
    async get<T>(path: string): Promise<
      | { ok: true; data: T }
      | { ok: false; error: { code: string; retryable: boolean; message_key: string; available_actions: string[] } }
    > {
      calls.push(path);
      const key = Object.keys(responses).find((entry) => path.startsWith(entry));
      if (!key) {
        return { ok: false, error: { code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.not_found", available_actions: [] } };
      }
      return { ok: true, data: responses[key] as T };
    },
  };
}

/**
 * A transport that records writes: the removal contract is a DELETE with a body.
 * `removeActivityCode` has to name the full key it deletes and report the
 * service's own "nothing was removed" answer instead of a bare success.
 */
function writeTransport(response: unknown) {
  const writes: { method: string; path: string; body: unknown }[] = [];
  return {
    writes,
    async delete<T>(path: string, body: unknown): Promise<{ ok: true; data: T }> {
      writes.push({ method: "DELETE", path, body });
      return { ok: true, data: response as T };
    },
  };
}

function postTransport(response: unknown) {
  const writes: { method: string; path: string; body: unknown; key: string }[] = [];
  return {
    writes,
    async post<T>(path: string, body: unknown, _context: unknown, key: string): Promise<{ ok: true; data: T }> {
      writes.push({ method: "POST", path, body, key });
      return { ok: true, data: response as T };
    },
  };
}

function form(entries: Record<string, string>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) data.append(key, value);
  return data;
}

test("the code dictionary keeps value and description as separate stored facts", () => {
  const definitions = parseP6CodeDefinitions(CODES_PAYLOAD);
  assert.deepEqual(definitions.map((code) => code.codeId), ["ACTIVITY_STATUS", "DISCIPLINE"]);
  const status = definitions[0];
  assert.equal(status?.name, "Activity Status");
  assert.equal(status?.values.length, 3);
  // The fixture is the preview runtime's own answer, recorded before ADM-004q, so every value
  // it carries reads back with no colour at all - which is the absence the swatch rule covers.
  assert.deepEqual(status?.values[1], { valueId: "IP", value: "IP", description: "In Progress", colour: "" });
  assert.throws(() => parseP6CodeDefinitions({ contract_version: "p6-code-api.v2", codes: [] }), /INVALID_P6_CODE_LIST/);
});

test("an assignment list is read from its own contract version", () => {
  const assignments = parseP6CodeAssignments(ASSIGNMENTS_PAYLOAD);
  assert.deepEqual(assignments.map((item) => `${item.codeId}/${item.valueId}/${item.ownerId}`), [
    "ACTIVITY_STATUS/IP/A130",
    "DISCIPLINE/CW/A130",
  ]);
  assert.throws(() => parseP6CodeAssignments({ contract_version: "p6-code-api.v1", assignments: [] }), /INVALID_P6_CODE_ASSIGNMENT_LIST/);
  assert.throws(
    () => parseP6CodeAssignments({ contract_version: "p6-code-assignment-api.v1", assignments: [{ kind: "p6_code_assignment", assignment: { code_id: "X" } }] }),
    /INVALID_P6_CODE_ASSIGNMENT_LIST/,
  );
});

test("joining assignments to the dictionary yields code name, value and description", () => {
  const rows = joinActivityCodes(parseP6CodeDefinitions(CODES_PAYLOAD), parseP6CodeAssignments(ASSIGNMENTS_PAYLOAD), ["A130"]);
  assert.deepEqual(rows.map((row) => `${row.codeName}=${row.value}`), ["Activity Status=IP", "Discipline=CW"]);
  assert.equal(rows[0]?.description, "In Progress");
});

test("a row for another activity or an unknown value is not adopted", () => {
  const definitions = parseP6CodeDefinitions(CODES_PAYLOAD);
  assert.deepEqual(joinActivityCodes(definitions, [{ codeId: "DISCIPLINE", valueId: "CW", ownerType: "ACTIVITY", ownerId: "A999" }], ["A130"]), []);
  assert.deepEqual(joinActivityCodes(definitions, [{ codeId: "DISCIPLINE", valueId: "ZZ", ownerType: "ACTIVITY", ownerId: "A130" }], ["A130"]), []);
  assert.deepEqual(joinActivityCodes(definitions, [{ codeId: "GONE", valueId: "CW", ownerType: "ACTIVITY", ownerId: "A130" }], ["A130"]), []);
});

test("code display offers exactly the two reference forms and falls back on junk", () => {
  assert.deepEqual([...CODE_DISPLAYS], ["value", "description"]);
  assert.equal(DEFAULT_FORMATS.codeDisplay, "value");
  assert.equal(normalizeFormats({ codeDisplay: "description" }).codeDisplay, "description");
  assert.equal(normalizeFormats({ codeDisplay: "short-code" }).codeDisplay, "value");
  assert.equal(normalizeFormats({}).codeDisplay, "value");
});

test("the preference chooses the cell text and an empty description still prints a value", () => {
  const row = { codeId: "DISCIPLINE", codeName: "Discipline", valueId: "CW", value: "CW", description: "" };
  assert.equal(codeCellText(row, "value"), "CW");
  assert.equal(codeCellText(row, "description"), "CW");
  const described = { ...row, description: "Civil works" };
  assert.equal(codeCellText(described, "description"), "Civil works");
  assert.equal(codeCellText(described, "value"), "CW");
});

test("User Preferences submits the Application choice into the canonical layout patch", () => {
  const patch = readLayoutPatch(form({ "formats.codeDisplay": "description" }), DEFAULT_PRESENTATION);
  assert.equal(patch.presentation?.formats.codeDisplay, "description");
  const untouched = readLayoutPatch(form({ rowHeight: "26" }), DEFAULT_PRESENTATION);
  // A submit that carries no formats.* control keeps the stored choice instead of
  // silently resetting the display form.
  assert.equal(untouched.presentation?.formats.codeDisplay, "value");
});

test("the Codes tab prints the stored value or its description according to the preference", () => {
  const records = joinActivityCodes(parseP6CodeDefinitions(CODES_PAYLOAD), parseP6CodeAssignments(ASSIGNMENTS_PAYLOAD), ["A130"]);
  const renderCodes = (codeDisplay: "value" | "description") => renderActivityDetailsPanel({
    locale: "en",
    activities: ACTIVITIES,
    selectedActivityId: "act-2",
    relationships: [],
    projectName: "RPS 01",
    dataDate: "2026-11-01",
    calendarMode: "gregorian",
    visibleTabs: ["codes"],
    formats: { ...DEFAULT_FORMATS, codeDisplay },
    data: { codes: { status: "loaded", errorCode: null, records } },
  });
  const byValue = renderCodes("value");
  assert.match(byValue, /<th>Activity Code<\/th><th>Code Value<\/th>/);
  assert.match(byValue, />IP</);
  assert.doesNotMatch(byValue, />In Progress</);
  const byDescription = renderCodes("description");
  assert.match(byDescription, /<th>Activity Code<\/th><th>Code Description<\/th>/);
  assert.match(byDescription, />In Progress</);
  assert.match(byDescription, />Civil works</);
});

test("createActivityCodeDefinition posts one project-scoped code and refuses incomplete input", async () => {
  const response = {
    contract_version: "p6-code-api.v1",
    kind: "p6_code",
    code: { code_id: "DISCIPLINE", name: "Discipline" },
  };
  const writer = postTransport(response);
  const created = await createActivityCodeDefinition(
    writer as never,
    { project_id: "preview-rps-01" } as never,
    {
      codeId: " DISCIPLINE ",
      name: " Discipline ",
      valueId: "CW",
      value: "Civil works",
      description: "Site civil works",
    },
  );
  assert.ok(created.ok);
  assert.equal(writer.writes.length, 1);
  const write = writer.writes[0];
  assert.equal(write?.method, "POST");
  assert.equal(write?.path, "/api/projects/preview-rps-01/p6/codes");
  assert.equal(write?.key.length, 36);
  assert.deepEqual(write?.body, {
    code_id: "DISCIPLINE",
    name: "Discipline",
    subject_area: "ACTIVITY",
    scope_kind: "PROJECT",
    scope_key: "preview-rps-01",
    values: [{ value_id: "CW", value: "Civil works", description: "Site civil works", colour: null }],
  });

  const incomplete = postTransport(response);
  const rejected = await createActivityCodeDefinition(
    incomplete as never,
    { project_id: "p1" } as never,
    { codeId: "D", name: "Discipline", valueId: " ", value: "Civil" },
  );
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "P6_CODE_DEFINITION_FIELDS_REQUIRED");
  assert.deepEqual(incomplete.writes, []);
});

test("the Codes tab separates unread, empty and assigned, and only writable sessions get the editor", () => {
  const base = {
    locale: "en",
    activities: ACTIVITIES,
    selectedActivityId: "act-2",
    relationships: [],
    projectName: "RPS 01",
    dataDate: "2026-11-01",
    calendarMode: "gregorian" as const,
    visibleTabs: ["codes"] as const,
  };
  const idle = renderActivityDetailsPanel({ ...base });
  assert.match(idle, /Activity codes have not been read/);
  assert.doesNotMatch(idle, /data-details-form="codes"/);
  const empty = renderActivityDetailsPanel({ ...base, data: { codes: { status: "loaded", errorCode: null, records: [] } } });
  assert.match(empty, /no code value assigned in the project dictionary/);
  assert.doesNotMatch(empty, /have not been read from the project service/);
  const readOnly = renderActivityDetailsPanel({
    ...base,
    canWrite: false,
    data: {
      codes: { status: "loaded", errorCode: null, records: [] },
      codeDictionary: { status: "loaded", errorCode: null, records: parseP6CodeDefinitions(CODES_PAYLOAD) },
    },
  });
  assert.doesNotMatch(readOnly, /data-details-form="codes"/);
  assert.doesNotMatch(readOnly, /data-details-form="code-definition"/);
  assert.match(readOnly, /data-details-refresh="codes"/);
  const dictionary = parseP6CodeDefinitions(CODES_PAYLOAD);
  const writable = renderActivityDetailsPanel({
    ...base,
    canWrite: true,
    data: {
      codes: { status: "loaded", errorCode: null, records: [] },
      codeDictionary: { status: "loaded", errorCode: null, records: dictionary },
    },
  });
  assert.match(writable, /data-details-form="codes"/);
  assert.match(writable, /name="codeValue"/);
  assert.match(writable, /<option value="ACTIVITY_STATUS::IP">Activity Status — IP \(In Progress\)<\/option>/);
  assert.match(writable, /data-details-form="code-definition"/);
  assert.match(writable, /name="codeId"/);
});

test("loadActivityCodes reads both endpoints and reports a failed read instead of an empty table", async () => {
  const reader = transport({
    "/api/projects/p1/p6/codes": CODES_PAYLOAD,
    "/api/projects/p1/p6/code-assignments": ASSIGNMENTS_PAYLOAD,
  });
  const result = await loadActivityCodes(reader as never, { project_id: "p1" } as never, ["A130"]);
  assert.ok(result.ok);
  assert.deepEqual(result.ok && result.data.map((row) => row.valueId), ["IP", "CW"]);
  assert.deepEqual(reader.calls, [
    "/api/projects/p1/p6/codes",
    "/api/projects/p1/p6/code-assignments?owner_type=ACTIVITY&owner_id=A130",
  ]);

  const missing = transport({ "/api/projects/p1/p6/codes": CODES_PAYLOAD });
  const failed = await loadActivityCodes(missing as never, { project_id: "p1" } as never, ["A130"]);
  assert.equal(failed.ok, false);
  if (!failed.ok) assert.equal(failed.error.code, "ROUTE_NOT_FOUND");

  const junk = transport({
    "/api/projects/p1/p6/codes": { contract_version: "p6-code-api.v1", codes: [{ kind: "p6_code" }] },
    "/api/projects/p1/p6/code-assignments": ASSIGNMENTS_PAYLOAD,
  });
  const rejected = await loadActivityCodes(junk as never, { project_id: "p1" } as never, ["A130"]);
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_P6_CODE_LIST");
});

test("removeActivityCode deletes exactly the pair the row carries", async () => {
  const writer = writeTransport({
    contract_version: "p6-code-assignment-api.v1",
    kind: "p6_code_assignment_removal",
    removed: true,
    assignment: { code_id: "ACTIVITY_STATUS", value_id: "IP", owner_type: "ACTIVITY", owner_id: "A130" },
  });
  const result = await removeActivityCode(writer as never, { project_id: "preview-rps-01" } as never, {
    codeId: "ACTIVITY_STATUS", valueId: "IP", ownerId: "A130",
  });
  assert.ok(result.ok);
  assert.equal(result.ok && result.data.removed, true);
  assert.deepEqual(writer.writes, [{
    method: "DELETE",
    path: "/api/projects/preview-rps-01/p6/code-assignments",
    body: { code_id: "ACTIVITY_STATUS", value_id: "IP", owner_type: "ACTIVITY", owner_id: "A130" },
  }]);
});

test("removeActivityCode refuses an incomplete key and reports a removal that changed nothing", async () => {
  const writer = writeTransport({ removed: false });
  const incomplete = await removeActivityCode(writer as never, { project_id: "p1" } as never, {
    codeId: "ACTIVITY_STATUS", valueId: "  ", ownerId: "A130",
  });
  assert.equal(incomplete.ok, false);
  if (!incomplete.ok) assert.equal(incomplete.error.code, "P6_CODE_ASSIGNMENT_FIELDS_REQUIRED");
  assert.deepEqual(writer.writes, []);

  const noop = await removeActivityCode(writer as never, { project_id: "p1" } as never, {
    codeId: "ACTIVITY_STATUS", valueId: "IP", ownerId: "A130",
  });
  assert.ok(noop.ok);
  assert.equal(noop.ok && noop.data.removed, false);
  assert.equal(writer.writes.length, 1);

  const noDeleteMethod = await removeActivityCode(transport({}) as never, { project_id: "p1" } as never, {
    codeId: "ACTIVITY_STATUS", valueId: "IP", ownerId: "A130",
  });
  assert.equal(noDeleteMethod.ok, false);
  if (!noDeleteMethod.ok) assert.equal(noDeleteMethod.error.code, "TRANSPORT_DELETE_UNAVAILABLE");
});

test("the Codes pane puts a removal control on each assigned row only for a writable role", () => {
  const assigned = joinActivityCodes(
    parseP6CodeDefinitions(CODES_PAYLOAD),
    parseP6CodeAssignments(ASSIGNMENTS_PAYLOAD),
    ["A130"],
  );
  const render = (canWrite: boolean, codeDisplay: "value" | "description") => renderActivityDetailsPanel({
    locale: "en",
    activities: ACTIVITIES,
    selectedActivityId: "act-2",
    relationships: [],
    projectName: "RPS 01",
    dataDate: "2026-11-01",
    calendarMode: "gregorian",
    visibleTabs: ["codes"],
    formats: { ...DEFAULT_FORMATS, codeDisplay },
    canWrite,
    data: { codes: { status: "loaded", errorCode: null, records: assigned } },
  });
  const writable = render(true, "value");
  assert.match(writable, /data-code-delete="ACTIVITY_STATUS::IP"/);
  assert.match(writable, /data-code-delete="DISCIPLINE::CW"/);
  assert.match(writable, /Remove: Activity Status — IP/);
  const described = render(true, "description");
  assert.match(described, /Remove: Activity Status — In Progress/);
  const readOnly = render(false, "value");
  assert.doesNotMatch(readOnly, /data-code-delete=/);
  assert.match(readOnly, /data-details-refresh="codes"/);
});

/**
 * ADM-004q - the colour on the read, and the edit verb on the write.
 *
 * Help gives the column three rules (G57535-02 pp. 146-147): a new value's colour "defaults to
 * blue", white "remove[s] color from an activity code value", and the colours are used "only in
 * Visualizer drawings". The server stores the hex triplet inside values_json (`colour` at
 * src/construction_pm/p6_code_repository.py:94, normalise_value_colour at :109-128) and prints it on
 * every DTO (p6_code_api.py:95-100), so the shapes below are the served ones rather than invented
 * ones; tests/test_adm004q_code_edit.py drives the same fields through the routes.
 */
function putTransport(response: unknown) {
  const writes: { method: string; path: string; body: unknown }[] = [];
  return {
    writes,
    async put<T>(path: string, body: unknown): Promise<{ ok: true; data: T }> {
      writes.push({ method: "PUT", path, body });
      return { ok: true, data: response as T };
    },
  };
}

test("a stored value keeps the colour the read served and an absent one reads back as blue", () => {
  const [row] = parseP6CodeDefinitions({
    contract_version: "p6-code-api.v1",
    codes: [
      {
        contract_version: "p6-code-api.v1",
        kind: "p6_code",
        code: {
          code_id: "DISCIPLINE",
          name: "Discipline",
          subject_area: "ACTIVITY",
          scope_kind: "PROJECT",
          scope_key: "preview-rps-01",
          values: [
            { value_id: "CW", value: "CW", description: "Civil works", colour: "#00FF00" },
            { value_id: "ST", value: "ST", description: "Structures", colour: "#FFFFFF" },
            { value_id: "XX", value: "XX", description: "", colour: "" },
          ],
        },
      },
    ],
  });
  assert.deepEqual(row?.values.map((value) => value.colour), ["#00FF00", "#FFFFFF", ""], "the read is not normalised away");
  assert.equal(codeValueColour(row?.values[0].colour), "#00FF00");
  assert.equal(codeValueColour(row?.values[1].colour), P6_CODE_VALUE_COLOUR_REMOVED, "white is a decision, not an absence");
  assert.equal(codeValueColour(row?.values[2].colour), P6_CODE_VALUE_COLOUR_DEFAULT);
  assert.equal(codeValueColour(undefined), P6_CODE_VALUE_COLOUR_DEFAULT);
  // The pre-D-741 answer above has no colour key at all, and it paints the same blue.
  assert.equal(codeValueColour(parseP6CodeDefinitions(CODES_PAYLOAD)[0]?.values[0].colour), P6_CODE_VALUE_COLOUR_DEFAULT);
});

test("updateCodeDefinition sends one PUT that names the whole row", async () => {
  const writer = putTransport({ contract_version: "p6-code-api.v1", kind: "p6_code" });
  const edited = await updateCodeDefinition(
    writer as never,
    { project_id: "preview-rps-01", tenant_id: "t" } as never,
    {
      codeId: " DISCIPLINE ",
      name: " Discipline ",
      subjectArea: "ACTIVITY",
      scopeKind: "PROJECT",
      scopeKey: "preview-rps-01",
      values: [
        { valueId: "CW", value: "Civil works", description: " Site ", colour: " #00ff00 " },
        { valueId: "RM", value: "Removed", colour: "" },
      ],
    },
  );
  assert.ok(edited.ok);
  assert.deepEqual(writer.writes.map((write) => [write.method, write.path]), [
    ["PUT", "/api/projects/preview-rps-01/p6/codes/DISCIPLINE"],
  ], "the id in the path is the trimmed row the window was holding");
  assert.deepEqual(writer.writes[0]?.body, {
    code_id: "DISCIPLINE",
    name: "Discipline",
    subject_area: "ACTIVITY",
    scope_kind: "PROJECT",
    scope_key: "preview-rps-01",
    values: [
      { value_id: "CW", value: "Civil works", description: "Site", colour: "#00FF00" },
      { value_id: "RM", value: "Removed", description: null, colour: null },
    ],
  }, "values are replaced whole, and an empty colour is the server's default rather than a client guess");
});

test("the edit verb refuses locally what costs a round trip to learn", async () => {
  const noVerb = { ...putTransport({}) };
  const unsupported = await updateCodeDefinition(
    { post: async () => ({ ok: true as const, data: {} }) } as never,
    { project_id: "p1" } as never,
    {
      codeId: "D", name: "Discipline", subjectArea: "ACTIVITY", scopeKind: "PROJECT", scopeKey: "p1",
      values: [{ valueId: "CW", value: "Civil works" }],
    },
  );
  assert.ok(!unsupported.ok && unsupported.error.code === "TRANSPORT_PUT_UNSUPPORTED");
  assert.deepEqual(noVerb.writes, [], "a runtime without the verb is reported, not worked around with a POST");

  const junk = putTransport({});
  const badColour = await updateCodeDefinition(junk as never, { project_id: "p1" } as never, {
    codeId: "D", name: "Discipline", subjectArea: "ACTIVITY", scopeKind: "PROJECT", scopeKey: "p1",
    values: [{ valueId: "CW", value: "Civil works", colour: "blue" }],
  });
  assert.ok(!badColour.ok && badColour.error.code === "INVALID_CODE_VALUE_COLOUR");
  assert.deepEqual(junk.writes, [], "normalise_value_colour at p6_code_repository.py:126-128 would refuse it anyway");

  const repeated = putTransport({});
  const dupe = await updateCodeDefinition(repeated as never, { project_id: "p1" } as never, {
    codeId: "D", name: "Discipline", subjectArea: "ACTIVITY", scopeKind: "PROJECT", scopeKey: "p1",
    values: [{ valueId: "CW", value: "one" }, { valueId: "ST", value: "one" }],
  });
  assert.ok(!dupe.ok && dupe.error.code === "DUPLICATE_CODE_VALUE");
  assert.deepEqual(repeated.writes, []);

  const unnamed = putTransport({});
  const blank = await updateCodeDefinition(unnamed as never, { project_id: "p1" } as never, {
    codeId: "D", name: " ", subjectArea: "ACTIVITY", scopeKind: "PROJECT", scopeKey: "p1",
    values: [{ valueId: "CW", value: "Civil works" }],
  });
  assert.ok(!blank.ok && blank.error.code === "P6_CODE_DEFINITION_FIELDS_REQUIRED");
  assert.deepEqual(unnamed.writes, []);
});
