import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  GLOBAL_CHANGE_ENGINE_API_VERSION,
  applyRequestBody,
  applyPreview,
  availabilityDocument,
  conditionDocument,
  copyDefinition,
  copyDefinitionDocument,
  createDefinition,
  definitionDocument,
  deleteDefinition,
  globalChangeDefinitionsPath,
  globalChangeEnginePath,
  listDefinitions,
  loadCatalogue,
  loadRun,
  loadRuns,
  openDefinition,
  parseCatalogue,
  parseDefinition,
  parsePreview,
  parseRun,
  parseRunPlan,
  parseRunReceipt,
  planDefinitionRun,
  previewBodyFromStep,
  previewRequestBody,
  previewStatement,
  recordDefinitionRun,
  runPlanDocument,
  setDefinitionAvailability,
  statementDocument,
  statementsToDrafts,
  updateDefinition,
} from "./global-change-api.js";
import type { GlobalChangeStatementDraft } from "./global-change-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-RPS", revision: 41 };
const REGISTER = "/api/projects/P-RPS/p6/global-change-definitions";
const ENGINE = "/api/projects/P-RPS/p6/global-changes";
const DEFINITION_ID = "gcd-3f2a1b9c4d5e6f70";

type Call = { method: string; path: string; body?: unknown };

/** The house stub: records every request the client issues, answers from the handler. */
function transport(
  handler: (call: Call) => ApiResult<unknown>,
  verbs: readonly string[] = ["get", "post", "put", "delete"],
): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send =
    (method: string) =>
    async (path: string, body?: unknown, _context?: ProjectContext) => {
      // A GET's second positional argument is the project context, not a body,
      // so only the verbs that carry a document record one.
      const call: Call = method === "GET" ? { method, path } : { method, path, body };
      calls.push(call);
      return handler(call);
    };
  const stub: Record<string, unknown> = {};
  for (const verb of verbs) stub[verb] = send(verb.toUpperCase());
  return { calls, transport: stub as unknown as ApiTransport };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const refused = (code: string): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable: false, message_key: `error.global_change.${code.toLowerCase()}`, available_actions: [] },
});

const summary = {
  definition_id: DEFINITION_ID,
  name: "Monsoon duration cap",
  subject: "activities",
  revision: 3,
  available_to: "current-user",
  statement_count: 1,
  updated_at: "2026-03-04T09:00:00+00:00",
  updated_by: "planner-1",
  owned: true,
};

const wireStatement = {
  position: 0,
  subject: "activities",
  digest: "8d1c0b4e2f5a6973",
  filter: {
    match: "all",
    conditions: [
      { field: "status", operator: "equals", value: "Finished" },
      { field: "duration_value", operator: "greater_than", value: 30 },
    ],
  },
  action: {
    kind: "assign",
    assignments: [{ field: "duration_value", operator: "set", value: 30 }],
  },
};

const definitionDocumentPayload = {
  contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  kind: "global_change_definition",
  definition_id: DEFINITION_ID,
  name: summary.name,
  subject: "activities",
  revision: 3,
  available_to: "current-user",
  shared_with: null,
  created_at: "2026-03-01T09:00:00+00:00",
  updated_at: summary.updated_at,
  created_by: "planner-1",
  updated_by: "planner-1",
  statement_count: 1,
  statements: [wireStatement],
  can_edit: true,
};

const draft = (): GlobalChangeStatementDraft => ({
  match: "all",
  conditions: [
    { field: "status", operator: "equals", value: "Finished" },
    { field: "duration_value", operator: "greater_than", value: 30 },
  ],
  assignments: [{ field: "duration_value", operator: "set", value: 30 }],
});

// -- paths ---------------------------------------------------------------

test("the client speaks the two namespaces the routers own", () => {
  assert.equal(globalChangeDefinitionsPath(context), REGISTER);
  assert.equal(globalChangeDefinitionsPath(context, "catalogue"), `${REGISTER}/catalogue`);
  assert.equal(globalChangeDefinitionsPath(context, encodeURIComponent(DEFINITION_ID)), `${REGISTER}/${DEFINITION_ID}`);
  assert.equal(globalChangeEnginePath(context), ENGINE);
  assert.equal(globalChangeEnginePath(context, "/preview"), `${ENGINE}/preview`);
});

// -- register list -------------------------------------------------------

test("the register list sends the one query parameter the route reads", async () => {
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_list",
    limit: 50,
    definitions: [summary],
  }));
  const result = await listDefinitions(stub.transport, context);
  assert.deepEqual(stub.calls, [{ method: "GET", path: `${REGISTER}?limit=50` }]);
  assert.ok(result.ok);
  assert.equal(result.data.definitions.length, 1);
  assert.equal(result.data.query, null);
  assert.equal(result.data.page_size, 1);
});

test("the list limit is clamped to the register's own maximum", async () => {
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_list",
    limit: 200,
    definitions: [],
  }));
  await listDefinitions(stub.transport, context, { limit: 5000 });
  assert.equal(stub.calls[0].path, `${REGISTER}?limit=200`);
  await listDefinitions(stub.transport, context, { limit: 0 });
  assert.equal(stub.calls[1].path, `${REGISTER}?limit=1`);
});

test("a name query filters the returned page and reports that it did", async () => {
  const second = { ...summary, definition_id: "gcd-2", name: "Winter shift" };
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_list",
    limit: 50,
    definitions: [summary, second],
  }));
  const result = await listDefinitions(stub.transport, context, { q: "  winter " });
  assert.ok(result.ok);
  // The route's parser reads `limit` only, so no invented `q` parameter is sent.
  assert.equal(stub.calls[0].path, `${REGISTER}?limit=50`);
  assert.equal(result.data.query, "winter");
  assert.equal(result.data.page_size, 2);
  assert.deepEqual(result.data.definitions.map((row) => row.definition_id), ["gcd-2"]);
});

test("a list document of another shape is refused instead of guessed", async () => {
  const stub = transport(() => ok({ contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION, kind: "global_change_definition_list" }));
  const result = await listDefinitions(stub.transport, context);
  assert.equal(result.ok, false);
  assert.ok(!result.ok && result.error.code === "INVALID_GLOBAL_CHANGE_RESPONSE");
});

test("the server's own refusal reaches the window untouched", async () => {
  const stub = transport(() => refused("SESSION_REQUIRED"));
  const result = await listDefinitions(stub.transport, context);
  assert.equal(result.ok, false);
  assert.ok(!result.ok);
  assert.equal(result.error.code, "SESSION_REQUIRED");
  assert.equal(result.error.message_key, "error.global_change.session_required");
});

// -- catalogue -----------------------------------------------------------

const cataloguePayload = {
  contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  kind: "global_change_definitions_catalogue",
  subjects: ["activities"],
  subjects_named_in_help: ["activities", "activity-resource-assignments", "project-expenses"],
  available_to: ["current-user", "all-users", "another-user"],
  default_available_to: "current-user",
  max_statements: 20,
  max_name_chars: 64,
  fields: [
    {
      name: "status", kind: "enum", filterable: true, assignable: true,
      filter_operators: ["equals", "not_equals", "in", "not_in"],
      assignment_operators: ["set"],
      enum_values: ["Not Started", "In Progress", "Finished"],
    },
    {
      name: "activity_id", kind: "text", filterable: true, assignable: false,
      filter_operators: ["equals", "not_equals", "in", "not_in"],
      assignment_operators: [],
      enum_values: null,
    },
  ],
  assignment_fields: ["status"],
  enum_backed_fields: ["status"],
  not_supported: {
    else_assignments: true,
    text_concatenation: true,
    functions: ["substring", "round"],
    blank_field_search: true,
    // Served on purpose: the register carried this ceiling until CB-68 implemented Help p.19
    // step 5. The client must drop a retired flag rather than re-learn it from an old register.
    row_selection_in_apply: true,
  },
};

test("the catalogue arrives with the vocabulary the window builds its selects from", async () => {
  const stub = transport(() => ok(cataloguePayload));
  const result = await loadCatalogue(stub.transport, context);
  assert.deepEqual(stub.calls, [{ method: "GET", path: `${REGISTER}/catalogue` }]);
  assert.ok(result.ok);
  assert.deepEqual(result.data.subjects, ["activities"]);
  assert.deepEqual(result.data.available_to, ["current-user", "all-users", "another-user"]);
  assert.equal(result.data.max_statements, 20);
  assert.equal(result.data.fields[1].assignable, false);
  assert.deepEqual(result.data.fields[1].enum_values, null);
  assert.deepEqual([...result.data.not_supported.functions], ["substring", "round"]);
  assert.equal(result.data.not_supported.else_assignments, true);
  // CB-68: apply takes a row selection now, so the client must not surface the retired ceiling
  // even though the payload above still carries it.
  assert.equal("row_selection_in_apply" in result.data.not_supported, false);
});

test("a catalogue without the field table is refused", () => {
  assert.equal(parseCatalogue({ ...cataloguePayload, fields: [{ name: "status" }] }), null);
  assert.equal(parseCatalogue({ ...cataloguePayload, contract_version: "p6-global-change-definitions.v2" }), null);
});

// -- document builders ---------------------------------------------------

test("a definition document carries the register's envelope and block names", () => {
  const body = definitionDocument({
    name: summary.name,
    subject: "activities",
    available_to: "current-user",
    statements: [draft()],
  });
  assert.equal(body.contract_version, GLOBAL_CHANGE_DEFINITIONS_API_VERSION);
  assert.equal(body.kind, "global_change_definition_document");
  assert.equal(body.name, "Monsoon duration cap");
  assert.equal(body.available_to, "current-user");
  assert.deepEqual(body.statements, [{
    filter: {
      match: "all",
      conditions: [
        { field: "status", operator: "equals", value: "Finished" },
        { field: "duration_value", operator: "greater_than", value: 30 },
      ],
    },
    action: { kind: "assign", assignments: [{ field: "duration_value", operator: "set", value: 30 }] },
  }]);
  // The register rejects an unexpected `shared_with` for a self-only audience.
  assert.equal("shared_with" in body, false);
  assert.equal("revision" in body, false);
  assert.equal("definition_id" in body, false);
});

test("an update document names the row and the revision it was read at", () => {
  const body = definitionDocument(
    { name: summary.name, subject: "activities", available_to: "another-user", shared_with: "planner-2", statements: [draft()] },
    { definitionId: DEFINITION_ID, revision: 3 },
  );
  assert.equal(body.definition_id, DEFINITION_ID);
  assert.equal(body.revision, 3);
  assert.equal(body.shared_with, "planner-2");
});

test("the audience, copy and run-plan documents name their own kinds", () => {
  assert.equal(copyDefinitionDocument("Monsoon cap (copy)").kind, "global_change_definition_copy");
  assert.deepEqual(availabilityDocument({ available_to: "all-users", revision: 3 }), {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_availability",
    available_to: "all-users",
    revision: 3,
  });
  assert.deepEqual(runPlanDocument(41, 50), {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_run_plan",
    // `/run-plan` reuses the field name for the *project* revision it stamps
    // into every plan body, never the specification's own revision.
    revision: 41,
    preview_limit: 50,
  });
  assert.equal("preview_limit" in runPlanDocument(41), false);
});

test("a value-less operator keeps its key off the wire", () => {
  assert.deepEqual(conditionDocument({ field: "percent_complete_type", operator: "is_true", value: null }), {
    field: "percent_complete_type",
    operator: "is_true",
  });
  assert.deepEqual(conditionDocument({ field: "status", operator: "in", value: ["Finished", "In Progress"] }), {
    field: "status",
    operator: "in",
    value: ["Finished", "In Progress"],
  });
});

test("statements round-trip through drafts in stored position order", () => {
  const parsed = parseDefinition(definitionDocumentPayload);
  assert.ok(parsed);
  const drafts = statementsToDrafts(parsed.statements);
  assert.deepEqual(drafts[0].conditions.map((condition) => condition.field), ["status", "duration_value"]);
  assert.deepEqual(drafts[0].assignments, [{ field: "duration_value", operator: "set", value: 30 }]);
  assert.deepEqual(statementDocument(drafts[0]).action, wireStatement.action);
});

// -- register writes -----------------------------------------------------

test("create posts the whole document to the collection", async () => {
  const stub = transport(() => ok(definitionDocumentPayload));
  const result = await createDefinition(stub.transport, context, {
    name: summary.name, subject: "activities", available_to: "current-user", statements: [draft()],
  });
  assert.deepEqual(stub.calls, [{ method: "POST", path: REGISTER, body: definitionDocument({
    name: summary.name, subject: "activities", available_to: "current-user", statements: [draft()],
  }) }]);
  assert.ok(result.ok);
  assert.equal(result.data.definition_id, DEFINITION_ID);
  assert.equal(result.data.statements[0].digest, "8d1c0b4e2f5a6973");
});

test("update uses PUT against the row id and keeps the whole document", async () => {
  const stub = transport(() => ok(definitionDocumentPayload));
  await updateDefinition(stub.transport, context, DEFINITION_ID, {
    name: summary.name, subject: "activities", available_to: "current-user", statements: [draft()],
  }, 3);
  assert.equal(stub.calls[0].method, "PUT");
  assert.equal(stub.calls[0].path, `${REGISTER}/${DEFINITION_ID}`);
  const body = stub.calls[0].body as Record<string, unknown>;
  assert.equal(body.kind, "global_change_definition_document");
  assert.equal(body.revision, 3);
  assert.equal(body.definition_id, DEFINITION_ID);
});

test("a transport without PUT or DELETE says so instead of faking a write", async () => {
  const stub = transport(() => ok(definitionDocumentPayload), ["get", "post"]);
  const updated = await updateDefinition(stub.transport, context, DEFINITION_ID, {
    name: summary.name, subject: "activities", available_to: "current-user", statements: [draft()],
  }, 3);
  const deleted = await deleteDefinition(stub.transport, context, DEFINITION_ID, 3);
  assert.ok(!updated.ok && updated.error.code === "TRANSPORT_UNAVAILABLE");
  assert.ok(!deleted.ok && deleted.error.code === "TRANSPORT_UNAVAILABLE");
  assert.deepEqual(stub.calls, []);
});

test("copy, availability and run-plan post their kinded documents", async () => {
  const stub = transport((call) => call.path.endsWith("/run-plan")
    ? ok({
      contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
      kind: "global_change_definition_run_plan",
      definition: summary,
      plan_id: "gcp-0123456789abcdef",
      project_id: "P-RPS",
      project_scoped: true,
      expected_revision: 41,
      preview_limit: 100,
      statements: [{
        position: 0,
        digest: "8d1c0b4e2f5a6973",
        preview: {
          method: "POST",
          path: `${ENGINE}/preview`,
          body: {
            contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
            subject: "activities",
            filter: wireStatement.filter,
            action: wireStatement.action,
            expected_revision: 41,
            preview_limit: 100,
          },
        },
        apply: {
          method: "POST",
          path: ENGINE,
          body: {
            contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
            kind: "global_change_apply",
            preview_token: "<from the preview response>",
            idempotency_key: "gcp-0123456789abcdef:0",
          },
        },
      }],
      caveats: ["Only activities are evaluated."],
    })
    : ok(definitionDocumentPayload));
  await copyDefinition(stub.transport, context, DEFINITION_ID, "Monsoon cap (copy)");
  await setDefinitionAvailability(stub.transport, context, DEFINITION_ID, { available_to: "all-users", revision: 3 });
  const planned = await planDefinitionRun(stub.transport, context, DEFINITION_ID, { projectRevision: 41 });
  assert.equal(stub.calls[0].path, `${REGISTER}/${DEFINITION_ID}/copy`);
  assert.equal((stub.calls[0].body as Record<string, unknown>).kind, "global_change_definition_copy");
  assert.equal(stub.calls[1].path, `${REGISTER}/${DEFINITION_ID}/availability`);
  assert.equal((stub.calls[1].body as Record<string, unknown>).available_to, "all-users");
  assert.equal(stub.calls[2].path, `${REGISTER}/${DEFINITION_ID}/run-plan`);
  assert.ok(planned.ok);
  assert.equal(planned.data.plan_id, "gcp-0123456789abcdef");
  assert.equal(planned.data.statements[0].apply.body.idempotency_key, "gcp-0123456789abcdef:0");
  assert.deepEqual([...planned.data.caveats], ["Only activities are evaluated."]);
  assert.equal(previewBodyFromStep(planned.data.statements[0], 44).expected_revision, 44);
});

test("delete sends the bare revision the route reads", async () => {
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_deleted",
    definition_id: DEFINITION_ID,
    deleted: true,
  }));
  const result = await deleteDefinition(stub.transport, context, DEFINITION_ID, 3);
  assert.deepEqual(stub.calls, [{ method: "DELETE", path: `${REGISTER}/${DEFINITION_ID}`, body: { revision: 3 } }]);
  assert.ok(result.ok);
  assert.equal(result.data.deleted, true);
});

test("a revision-less delete answer is not read as a deletion", async () => {
  const stub = transport(() => ok({ definition_id: DEFINITION_ID, deleted: true }));
  const result = await deleteDefinition(stub.transport, context, DEFINITION_ID, 3);
  assert.equal(result.ok, false);
});

test("opening a specification reads the row it names", async () => {
  const stub = transport(() => ok(definitionDocumentPayload));
  const result = await openDefinition(stub.transport, context, DEFINITION_ID);
  assert.deepEqual(stub.calls, [{ method: "GET", path: `${REGISTER}/${DEFINITION_ID}` }]);
  assert.ok(result.ok);
  assert.equal(result.data.can_edit, true);
  assert.equal(result.data.shared_with, null);
});

test("a specification row whose statement blocks are malformed is refused", () => {
  assert.equal(parseDefinition({ ...definitionDocumentPayload, statements: [{ position: 0 }] }), null);
  assert.equal(
    parseDefinition({ ...definitionDocumentPayload, statements: [{
      ...wireStatement,
      action: { kind: "assign", assignments: [{ field: "duration_value", operator: "multiplied_by", value: 2 }] },
    }] }),
    null,
    "an operator the engine does not define must not reach the grid",
  );
});

// -- engine --------------------------------------------------------------

test("the preview body carries the v1 contract and the capped row limit", () => {
  const body = previewRequestBody(draft(), { expectedRevision: 41, previewLimit: 5000 });
  assert.equal(body.contract_version, GLOBAL_CHANGE_ENGINE_API_VERSION);
  assert.equal(body.subject, "activities");
  assert.equal(body.preview_limit, 100);
  assert.deepEqual(body.filter.conditions, draft().conditions);
  assert.equal(body.action.kind, "assign");
});

test("preview posts to the engine's preview route and parses the rows", async () => {
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_preview",
    run_id: null,
    preview_token: "pv-77ab",
    expires_at: "2026-03-04T10:00:00+00:00",
    project_revision: 41,
    matched_count: 2,
    unchanged_count: 1,
    affected_count: 1,
    rows: [{
      activity_id: "A1200",
      label: "Pour foundation",
      before: { duration_value: "33" },
      after: { duration_value: "30" },
      record_revision: 4,
    }],
    truncated: false,
    unsupported: [],
  }));
  const result = await previewStatement(stub.transport, context, previewRequestBody(draft(), { expectedRevision: 41 }));
  assert.deepEqual(stub.calls.map((call) => [call.method, call.path]), [["POST", `${ENGINE}/preview`]]);
  assert.ok(result.ok);
  assert.equal(result.data.preview_token, "pv-77ab");
  assert.equal(result.data.rows[0].before.duration_value, "33");
  assert.equal(result.data.truncated, false);
});

test("apply sends the preview token and the plan-derived idempotency key", async () => {
  const stub = transport(() => ok({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_run",
    run_id: "gcr-1",
    status: "applied",
    actor: "planner-1",
    applied_at: "2026-03-04T10:05:00+00:00",
    project_revision_before: 41,
    project_revision_after: 41,
    plan_sha256: "ab".repeat(32),
    matched_count: 2,
    unchanged_count: 1,
    affected_count: 1,
    entries: [{
      activity_id: "A1200",
      before: { duration_value: "33" },
      after: { duration_value: "30" },
      previous_record_revision: 4,
      new_record_revision: 5,
    }],
    replayed: false,
  }));
  const result = await applyPreview(stub.transport, context, applyRequestBody("pv-77ab", "gcp-1:0"));
  assert.deepEqual(stub.calls[0].body, {
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_apply",
    preview_token: "pv-77ab",
    idempotency_key: "gcp-1:0",
  });
  assert.ok(result.ok);
  assert.equal(result.data.entries[0].new_record_revision, 5);
  assert.equal(result.data.plan, null, "the apply response carries no plan block here");
  assert.equal(applyRequestBody("pv-77ab").idempotency_key, undefined);
});

test("CB-68 the apply body carries the ticked rows, and only when the caller ticked any", () => {
  // Absent key = the pre-CB-68 request = every row of the preview. Emitting `[]` there would
  // turn an old caller's commit into a refusal.
  assert.equal("selected_activity_ids" in applyRequestBody("pv-77ab", "gcp-1:0"), false);
  const subset = applyRequestBody("pv-77ab", "gcp-1:0", ["A140", "A142"]);
  assert.deepEqual([...(subset.selected_activity_ids ?? [])], ["A140", "A142"]);
  assert.ok(Object.isFrozen(subset.selected_activity_ids), "the body is frozen like the rest of the contract");
  // "Nothing ticked" is sent as an empty array so the engine refuses it, rather than degrading
  // into the absent key and writing every row of the report.
  assert.deepEqual([...(applyRequestBody("pv-77ab", "gcp-1:0", []).selected_activity_ids ?? [])], []);
});

test("history reads the run list and a single run", async () => {
  const runPayload = {
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_run",
    run_id: "gcr-9",
    status: "applied",
    actor: "planner-1",
    applied_at: "2026-03-04T10:05:00+00:00",
    project_revision_before: 40,
    project_revision_after: 41,
    plan_sha256: "cd".repeat(32),
    matched_count: 1,
    unchanged_count: 0,
    affected_count: 1,
    entries: [],
  };
  const stub = transport((call) => call.path === `${ENGINE}?limit=10`
    ? ok({
      contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
      kind: "global_change_run_list",
      project_revision: 41,
      runs: [runPayload],
    })
    : ok({ ...runPayload, plan: previewRequestBody(draft(), { expectedRevision: 40 }), idempotency_key: "gcp-1:0" }));
  const list = await loadRuns(stub.transport, context, 10);
  const detail = await loadRun(stub.transport, context, "gcr-9");
  assert.equal(stub.calls[0].path, `${ENGINE}?limit=10`);
  assert.equal(stub.calls[1].path, `${ENGINE}/gcr-9`);
  assert.ok(list.ok);
  assert.ok(detail.ok);
  assert.equal(list.data.runs[0].run_id, "gcr-9");
  assert.equal(list.data.runs[0].idempotency_key, null);
  assert.equal(detail.data.idempotency_key, "gcp-1:0");
  assert.equal(detail.data.plan?.subject, "activities");
});

test("an engine answer of another contract version is refused", () => {
  assert.equal(parseRun({ run_id: "gcr-1" }), null);
  assert.equal(
    parsePreview({
      contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
      kind: "global_change_preview",
      preview_token: "pv",
      expires_at: "x",
      project_revision: 1,
      matched_count: 0,
      unchanged_count: 0,
      affected_count: 0,
      rows: [],
      truncated: false,
      unsupported: [],
    }),
    null,
  );
  assert.equal(parseRunPlan({ contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION, kind: "global_change_definition_run_plan" }), null);
});

// The receipt bodies below are the ones the live register answered with; see
// docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-live-witness.txt
// step 9 (POST .../run-record -> 201, applied 2, run_ids [GCH-1, GCH-2]).
const receiptBody = {
  contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  kind: "global_change_definition_run_receipt",
  definition_id: DEFINITION_ID,
  plan_id: "gcp-47d0283992e2fac7",
  project_id: "preview-rps-01",
  applied: 2,
  failed: 0,
  skipped: 0,
  reported: 2,
  run_ids: ["GCH-1", "GCH-2"],
};

test("run-record posts the kinded claim the register's _run_record parses", async () => {
  const stub = transport(() => ok(receiptBody));
  const result = await recordDefinitionRun(stub.transport, context, DEFINITION_ID, {
    planId: "gcp-47d0283992e2fac7",
    statementCount: 2,
    results: [
      { position: 0, status: "applied", run_id: "GCH-1" },
      { position: 1, status: "applied", run_id: "GCH-2" },
    ],
  });
  assert.equal(stub.calls[0].method, "POST");
  assert.equal(stub.calls[0].path, `${REGISTER}/${DEFINITION_ID}/run-record`);
  assert.deepEqual(stub.calls[0].body, {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_run_record",
    plan_id: "gcp-47d0283992e2fac7",
    statement_count: 2,
    results: [
      { position: 0, status: "applied", run_id: "GCH-1" },
      { position: 1, status: "applied", run_id: "GCH-2" },
    ],
  });
  assert.ok(result.ok);
  assert.equal(result.data.applied, 2);
  assert.deepEqual([...result.data.run_ids], ["GCH-1", "GCH-2"]);
  assert.equal(result.data.definition_id, DEFINITION_ID);
});

test("a half-driven report keeps its refusals out of the applied count", async () => {
  // The register folds an unrecognised status into `failed`; the client sends the
  // caller's words verbatim so a refusal code survives into the audit detail.
  const stub = transport(() => ok({ ...receiptBody, applied: 1, failed: 1, reported: 2 }));
  const result = await recordDefinitionRun(stub.transport, context, DEFINITION_ID, {
    planId: "gcp-9",
    statementCount: 2,
    results: [
      { position: 0, status: "applied", run_id: "GCH-1" },
      { position: 1, status: "GLOBAL_CHANGE_NO_MATCHES", run_id: null },
    ],
  });
  assert.ok(result.ok);
  const body = stub.calls[0].body as { results: { status: string; run_id: string | null }[] };
  assert.equal(body.results[1].status, "GLOBAL_CHANGE_NO_MATCHES");
  assert.equal(body.results[1].run_id, null);
  assert.equal(result.data.applied, 1);
  assert.equal(result.data.failed, 1);
});

test("a receipt missing its counts or lying about run_ids is not read", () => {
  assert.equal(parseRunReceipt({ ...receiptBody, contract_version: "p6-global-change-api.v1" }), null);
  assert.equal(parseRunReceipt({ ...receiptBody, kind: "global_change_run" }), null);
  assert.equal(parseRunReceipt({ ...receiptBody, applied: "2" }), null);
  assert.equal(parseRunReceipt({ ...receiptBody, plan_id: "  " }), null);
  assert.equal(parseRunReceipt({ ...receiptBody, run_ids: ["GCH-1", 7] }), null);
  // `project_id` is absent on a register-scoped answer; null is the server's own value.
  assert.equal(parseRunReceipt({ ...receiptBody, project_id: 3 }), null);
  const withoutProject = { ...receiptBody } as Record<string, unknown>;
  delete withoutProject.project_id;
  assert.equal(parseRunReceipt(withoutProject)?.project_id, null);
});
