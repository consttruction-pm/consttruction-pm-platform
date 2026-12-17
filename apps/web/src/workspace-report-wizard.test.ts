import assert from "node:assert/strict";
import test from "node:test";

import {
  REPORT_API_VERSION,
} from "./workspace-reports.js";
import {
  REPORT_WIZARD_STEPS,
  REPORT_WIZARD_UNEVALUATED,
  defaultReportWizardDraft,
  editReportWizardColumns,
  isReportWizardStep,
  loadReportWizardModel,
  parseReportParameterCatalogue,
  parseReportWizardEntries,
  reportWizardCatalogueParameters,
  reportWizardCreatePayload,
  reportWizardDefinitionLines,
  reportWizardDraftFromEntry,
  reportWizardRunParameters,
  reportWizardStepLabel,
  readReportWizardForm,
  runReportWizard,
  storeReportWizard,
  setReportWizardBinding,
  setReportWizardSubject,
  validateReportWizardDraft,
  type ReportWizardCatalogue,
} from "./workspace-report-wizard.js";

const catalogue: ReportWizardCatalogue = {
  subjects: [
    {
      subject: "activities",
      label: "Activities",
      fields: [
        { key: "activity_id", label: "Activity ID", dataType: "string" },
        { key: "name", label: "Activity Name", dataType: "string" },
        { key: "status", label: "Status", dataType: "enum" },
        { key: "actual_start", label: "Actual Start", dataType: "date" },
      ],
    },
    {
      subject: "risks",
      label: "Risks",
      fields: [
        { key: "risk_id", label: "Risk ID", dataType: "string" },
        { key: "title", label: "Title", dataType: "string" },
        { key: "status", label: "Status", dataType: "enum" },
      ],
    },
  ],
  parameters: [
    {
      subject: "activities",
      parameters: [
        { key: "status", label: "Status", dataType: "enum", choices: ["Not Started", "In Progress", "Finished"] },
        { key: "actual_start_from", label: "Actual Start From", dataType: "date", choices: [] },
      ],
    },
    {
      subject: "risks",
      parameters: [
        { key: "status", label: "Status", dataType: "enum", choices: ["Open", "Closed"] },
        { key: "min_score", label: "Minimum Score", dataType: "integer", choices: [] },
      ],
    },
  ],
};

test("the wizard walks the Reporting Guide's prompts in order", () => {
  assert.deepEqual(
    REPORT_WIZARD_STEPS.map((step) => step.id),
    ["subject", "fields", "filter", "finish"],
  );
  assert.equal(reportWizardStepLabel("fields").en, "Fields");
  assert.equal(isReportWizardStep("filter"), true);
  assert.equal(isReportWizardStep("preview"), false, "an unknown step must not be accepted");
  assert.equal(isReportWizardStep(undefined), false);
});

test("grouping, value basis and column size are stated, not offered as dead controls", () => {
  assert.ok(REPORT_WIZARD_UNEVALUATED.length >= 3);
  for (const entry of REPORT_WIZARD_UNEVALUATED) {
    assert.ok(entry.en.length > 20 && entry.fa.length > 10, "each note must explain itself in both languages");
  }
});

test("the parameter catalogue keeps the server's subject grouping", () => {
  const parsed = parseReportParameterCatalogue([
    { subject: "activities", parameters: [{ key: "status", label: "Status", data_type: "enum", choices: ["Open"] }] },
    { subject: "risks", parameters: [{ key: "status", label: "Status", data_type: "enum", choices: ["Open"] }] },
  ]);
  assert.deepEqual(parsed.map((entry) => entry.subject), ["activities", "risks"]);
  assert.deepEqual(
    reportWizardCatalogueParameters(catalogue, "risks").map((spec) => spec.key),
    ["status", "min_score"],
    "activities' actual_start_from must not leak into the risks filter",
  );
  assert.deepEqual(reportWizardCatalogueParameters(catalogue, ""), []);
});

test("a malformed parameter catalogue is refused instead of half-rendered", () => {
  assert.throws(() => parseReportParameterCatalogue({ subject: "activities" }), /INVALID_REPORT_PARAMETER_CATALOGUE/);
  assert.throws(
    () => parseReportParameterCatalogue([{ subject: "activities", parameters: [{ label: "No key" }] }]),
    /INVALID_REPORT_PARAMETER_CATALOGUE/,
  );
  assert.throws(
    () => parseReportParameterCatalogue([{ subject: "warehouses", parameters: [] }]),
    /INVALID_REPORT_PARAMETER_CATALOGUE/,
    "a subject the client cannot name is not a filter set",
  );
  assert.throws(
    () =>
      parseReportParameterCatalogue([
        { subject: "activities", parameters: [] },
        { subject: "activities", parameters: [] },
      ]),
    /INVALID_REPORT_PARAMETER_CATALOGUE/,
  );
});

test("stored reports are parsed fail-closed for the modify path", () => {
  const ok = {
    contract_version: REPORT_API_VERSION,
    reports: [
      {
        report_id: "r-1",
        name: "Late activities",
        subject: "activities",
        columns: ["activity_id", "name"],
        record_revision: 3,
        parameters: [{ key: "status", label: "Status", data_type: "enum", required: false, default: "In Progress" }],
      },
    ],
  };
  const [entry] = parseReportWizardEntries(ok);
  assert.equal(entry.revision, 3);
  assert.deepEqual(entry.bindings, [{ key: "status", required: false, defaultValue: "In Progress" }]);
  const draft = reportWizardDraftFromEntry(entry);
  assert.equal(draft.modifyReportId, "r-1");
  assert.deepEqual(draft.columns, ["activity_id", "name"], "modifying starts from the stored order");

  assert.throws(() => parseReportWizardEntries({ contract_version: "other", reports: [] }), /INVALID_REPORT_LIST/);
  assert.throws(
    () => parseReportWizardEntries({ contract_version: REPORT_API_VERSION, reports: [{ report_id: "a", name: "A", subject: "widgets", columns: [], record_revision: 1 }] }),
    /INVALID_REPORT_REPORT/,
  );
  assert.throws(
    () => parseReportWizardEntries({ contract_version: REPORT_API_VERSION, reports: [{ report_id: "a", name: "A", subject: "risks", columns: ["title"], record_revision: 0 }] }),
    /INVALID_REPORT_REPORT/,
    "revision zero is not a stored revision",
  );
});

test("choosing another subject drops columns and bindings that cannot survive it", () => {
  const draft = setReportWizardSubject(
    { ...defaultReportWizardDraft("x"), subject: "activities", columns: ["activity_id"], bindings: [{ key: "status", required: false, defaultValue: "In Progress" }] },
    "risks",
  );
  assert.equal(draft.subject, "risks");
  assert.deepEqual(draft.columns, []);
  assert.deepEqual(draft.bindings, []);
  assert.equal(setReportWizardSubject(draft, "risks"), draft, "the same subject is a no-op");
});

test("the column editor keeps only catalogue keys in the order the operator set", () => {
  const seed = { ...defaultReportWizardDraft("x"), subject: "activities" as const };
  const added = editReportWizardColumns(seed, catalogue, { kind: "add", key: "name" });
  assert.deepEqual(added.columns, ["name"]);
  const twice = editReportWizardColumns(added, catalogue, { kind: "add", key: "name" });
  assert.deepEqual(twice.columns, ["name"], "a field is never listed twice");
  const more = editReportWizardColumns(twice, catalogue, { kind: "add", key: "activity_id" });
  assert.deepEqual(more.columns, ["name", "activity_id"]);
  const up = editReportWizardColumns(more, catalogue, { kind: "up", key: "activity_id" });
  assert.deepEqual(up.columns, ["activity_id", "name"]);
  assert.deepEqual(editReportWizardColumns(up, catalogue, { kind: "up", key: "activity_id" }).columns, ["activity_id", "name"], "the first column cannot move up");
  assert.deepEqual(editReportWizardColumns(up, catalogue, { kind: "remove", key: "name" }).columns, ["activity_id"]);
  assert.deepEqual(editReportWizardColumns(up, catalogue, { kind: "all" }).columns, ["activity_id", "name", "status", "actual_start"]);
  assert.deepEqual(editReportWizardColumns(up, catalogue, { kind: "none" }).columns, []);
  assert.deepEqual(
    editReportWizardColumns({ ...up, columns: ["ghost"] }, catalogue, { kind: "add", key: "name" }).columns,
    ["name"],
    "a key the catalogue does not declare is dropped, not kept",
  );
  assert.deepEqual(editReportWizardColumns(up, catalogue, { kind: "add", key: "invented" }).columns, up.columns);
});

test("a binding with no value is unbound unless the operator marked it required", () => {
  const spec = { key: "status", label: "Status", dataType: "enum", choices: ["Open", "Closed"] };
  const bound = setReportWizardBinding({ ...defaultReportWizardDraft("x"), subject: "activities" }, spec, "Open", false);
  assert.deepEqual(bound.bindings, [{ key: "status", required: false, defaultValue: "Open" }]);
  const cleared = setReportWizardBinding(bound, spec, "", false);
  assert.deepEqual(cleared.bindings, [], "an empty value removes the binding");
  const kept = setReportWizardBinding(bound, spec, "  ", true);
  assert.deepEqual(kept.bindings, [{ key: "status", required: true, defaultValue: "" }]);
  const replaced = setReportWizardBinding(bound, spec, "Closed", false);
  assert.equal(replaced.bindings.length, 1);
  assert.equal(replaced.bindings[0].defaultValue, "Closed");
});

test("Finish refuses a draft the server would reject, with the server's own reasons", () => {
  assert.deepEqual(validateReportWizardDraft(defaultReportWizardDraft("x"), catalogue), [
    "WIZARD_SUBJECT_REQUIRED",
    "WIZARD_COLUMNS_REQUIRED",
    "WIZARD_NAME_REQUIRED",
  ]);
  const good = {
    ...defaultReportWizardDraft("x"),
    subject: "activities" as const,
    columns: ["activity_id"],
    name: "Late work",
    reportId: "late-work",
  };
  assert.deepEqual(validateReportWizardDraft(good, catalogue), []);
  assert.deepEqual(
    validateReportWizardDraft({ ...good, columns: ["secret_field"] }, catalogue).includes("WIZARD_COLUMN_UNKNOWN"),
    true,
  );
  assert.deepEqual(validateReportWizardDraft({ ...good, reportId: "  " }, catalogue).includes("WIZARD_ID_INVALID"), true);
  assert.deepEqual(
    validateReportWizardDraft({ ...good, bindings: [{ key: "min_score", required: false, defaultValue: "3" }] }, catalogue).includes("WIZARD_BINDING_UNKNOWN"),
    true,
    "activities has no min_score parameter",
  );
  assert.deepEqual(
    validateReportWizardDraft({ ...good, bindings: [{ key: "status", required: false, defaultValue: "Paused" }] }, catalogue).includes("WIZARD_BINDING_CHOICE_INVALID"),
    true,
    "an enum outside the catalogue choices is refused before the request",
  );
  assert.deepEqual(
    validateReportWizardDraft({ ...good, bindings: [{ key: "actual_start_from", required: false, defaultValue: "1403/01/01" }] }, catalogue).includes("WIZARD_BINDING_DATE_INVALID"),
    true,
  );
});

test("the create payload matches the contract the route reads", () => {
  const payload = reportWizardCreatePayload({
    ...defaultReportWizardDraft("x"),
    subject: "activities",
    reportId: " late-work ",
    name: " Late work ",
    description: "Help p.7",
    columns: ["activity_id", "name"],
    bindings: [
      { key: "status", required: false, defaultValue: "In Progress" },
      { key: "actual_start_from", required: true, defaultValue: "" },
    ],
  });
  assert.deepEqual(payload, {
    report_id: "late-work",
    name: "Late work",
    description: "Help p.7",
    subject: "activities",
    columns: ["activity_id", "name"],
    parameters: [
      { key: "actual_start_from", required: true, default: null },
      { key: "status", required: false, default: "In Progress" },
    ],
  });
});

test("the finish step reads the definition back in field order", () => {
  const draft = {
    ...defaultReportWizardDraft("x"),
    subject: "activities" as const,
    columns: ["name", "activity_id"],
    bindings: [{ key: "status", required: false, defaultValue: "In Progress" }],
  };
  const [subject, columns, filter, id] = reportWizardDefinitionLines(draft, catalogue, "en");
  assert.equal(subject, "Subject: Activities");
  assert.equal(columns, "Columns (2): Activity Name, Activity ID");
  assert.equal(filter, "Filter: Status = In Progress");
  assert.match(id, /^Report ID: wizard/);
  const fa = reportWizardDefinitionLines({ ...draft, columns: [] }, catalogue, "fa");
  assert.match(fa[1], /ستون‌ها \(0\): هیچ/);
});

test("the model reads both report endpoints and surfaces the server's own error code", async () => {
  const calls: string[] = [];
  const transport = {
    async get(path: string) {
      calls.push(path);
      if (path.endsWith("/reports")) {
        return {
          ok: true,
          data: {
            contract_version: REPORT_API_VERSION,
            catalogue: catalogue.subjects.map((entry) => ({
              subject: entry.subject,
              label: entry.label,
              fields: entry.fields.map((field) => ({ key: field.key, label: field.label, data_type: field.dataType })),
            })),
            reports: [
              { report_id: "r-1", name: "Late activities", subject: "activities", columns: ["activity_id"], record_revision: 2, parameters: [] },
            ],
          },
        };
      }
      return {
        ok: true,
        data: {
          contract_version: REPORT_API_VERSION,
          parameters: [
            { subject: "activities", parameters: [{ key: "status", label: "Status", data_type: "enum", choices: ["Open"] }] },
          ],
        },
      };
    },
  };
  const loaded = await loadReportWizardModel(transport as never, { project_id: "preview-rps-01" } as never);
  assert.equal(loaded.ok, true);
  if (!loaded.ok) throw new Error("unreachable");
  assert.deepEqual(calls, ["/api/projects/preview-rps-01/reports", "/api/projects/preview-rps-01/reports/catalogue"]);
  assert.equal(loaded.reports[0].reportId, "r-1");
  assert.equal(loaded.catalogue.subjects.length, 2);
  assert.deepEqual(loaded.catalogue.parameters[0].parameters.map((spec) => spec.key), ["status"]);

  const failing = await loadReportWizardModel(
    { get: async () => ({ ok: false, error: { code: "REPORT_FORBIDDEN", retryable: false, message_key: "x", available_actions: [] } }) } as never,
    { project_id: "p" } as never,
  );
  assert.deepEqual(failing, { ok: false, error: "REPORT_FORBIDDEN" });
});

/**
 * CB-15 host-side operations: the wizard must send exactly what the report
 * contract accepts, and must refuse to send what it does not.
 */
test("the form read keeps the column order and drops keys the catalogue does not declare", () => {
  const form = new FormData();
  form.set("reportWizardStep", "finish");
  form.set("reportWizardSubject", "activities");
  form.set("reportWizardColumns", "activity_id,name,invented_key");
  form.set("reportWizardParamstatus", "In Progress");
  form.set("reportWizardParamRequiredstatus", "1");
  form.set("reportWizardId", "r-9");
  form.set("reportWizardName", " Late work ");
  form.set("reportWizardRevision", "4");
  form.set("reportWizardTarget", "r-9");
  // The draft being edited is already on this subject: a subject switch resets
  // the definition (asserted separately), so the form read must keep this order.
  const previous = { ...defaultReportWizardDraft("x"), subject: "activities" as const, columns: ["name"] };
  const draft = readReportWizardForm(form, previous, catalogue);
  assert.equal(draft.step, "finish");
  assert.deepEqual(draft.columns, ["activity_id", "name"], "order is the form's, unknown keys are dropped");
  assert.deepEqual(draft.bindings, [{ key: "status", required: true, defaultValue: "In Progress" }]);
  assert.equal(draft.modifyReportId, "r-9");
  assert.equal(draft.modifyRevision, 4);
  assert.equal(draft.reportId, "r-9");
  assert.equal(draft.name, " Late work ", "the title is read as typed and trimmed only at the payload");
});

test("an empty column list stays empty instead of reviving the previous draft", () => {
  const previous = { ...defaultReportWizardDraft("x"), subject: "activities" as const, columns: ["name"] };
  const form = new FormData();
  form.set("reportWizardSubject", "activities");
  form.set("reportWizardColumns", "");
  const cleared = readReportWizardForm(form, previous, catalogue);
  assert.deepEqual(cleared.columns, [], "Remove all then Finish must not silently keep a column");
  const withoutField = new FormData();
  withoutField.set("reportWizardSubject", "activities");
  assert.deepEqual(readReportWizardForm(withoutField, previous, catalogue).columns, ["name"]);
});

test("switching subject in the form resets columns and bindings like the model does", () => {
  const previous = {
    ...defaultReportWizardDraft("x"),
    subject: "activities" as const,
    columns: ["name"],
    bindings: [{ key: "status", required: false, defaultValue: "In Progress" }],
  };
  const form = new FormData();
  form.set("reportWizardSubject", "risks");
  form.set("reportWizardColumns", "name");
  form.set("reportWizardParamstatus", "In Progress");
  const switched = readReportWizardForm(form, previous, catalogue);
  assert.equal(switched.subject, "risks");
  assert.deepEqual(switched.columns, [], "an activities column is not a risks field");
  assert.deepEqual(switched.bindings, [], "and an activities binding is not a risks parameter");
});

test("finish posts a new definition with an idempotency key and patches with the loaded revision", async () => {
  const calls: Array<{ method: string; path: string; body: Record<string, unknown> }> = [];
  const transport = {
    async post(path: string, body: Record<string, unknown>) {
      calls.push({ method: "post", path, body });
      return { ok: true, data: { report_id: "r-new", revision: 1 } };
    },
    async patch(path: string, body: Record<string, unknown>) {
      calls.push({ method: "patch", path, body });
      return { ok: true, data: { report_id: "r-old", revision: 3 } };
    },
  };
  const draft = {
    ...defaultReportWizardDraft("p"),
    subject: "activities" as const,
    reportId: "r-new",
    name: "Late work",
    columns: ["name"],
    bindings: [{ key: "status", required: false, defaultValue: "In Progress" }],
  };
  const created = await storeReportWizard(transport as never, { project_id: "p-1" } as never, draft, catalogue);
  assert.deepEqual(created, { ok: true, reportId: "r-new", revision: 1 });
  assert.equal(calls[0].method, "post");
  assert.equal(calls[0].path, "/api/projects/p-1/reports");
  assert.deepEqual(calls[0].body.columns, ["name"]);
  assert.deepEqual(calls[0].body.parameters, [{ key: "status", required: false, default: "In Progress" }]);
  assert.match(String(calls[0].body.idempotency_key), /^report-r-new-\d+$/);

  const modified = await storeReportWizard(
    transport as never,
    { project_id: "p-1" } as never,
    { ...draft, reportId: "r-old", modifyReportId: "r-old", modifyRevision: 2 },
    catalogue,
  );
  assert.deepEqual(modified, { ok: true, reportId: "r-old", revision: 3 });
  assert.equal(calls[1].method, "patch");
  assert.equal(calls[1].path, "/api/projects/p-1/reports/r-old");
  assert.equal(calls[1].body.expected_revision, 2, "a concurrent edit must conflict instead of overwrite");
});

test("an invalid draft never reaches the server and the error names the rule", async () => {
  let touched = 0;
  const transport = { async post() { touched += 1; return { ok: true, data: {} }; } };
  const stored = await storeReportWizard(transport as never, { project_id: "p-1" } as never, { ...defaultReportWizardDraft("x"), subject: "" as const, columns: [], name: "" }, catalogue);
  assert.equal(stored.ok, false);
  assert.equal(touched, 0, "no request for a definition the server would reject");
  if (stored.ok) throw new Error("unreachable");
  assert.match(stored.error, /WIZARD_SUBJECT_REQUIRED/);
  assert.match(stored.error, /WIZARD_COLUMNS_REQUIRED/);
  assert.match(stored.error, /WIZARD_NAME_REQUIRED/);
});

test("run sends bound values only and returns the server's rows", async () => {
  const calls: Array<{ path: string; body: Record<string, unknown> }> = [];
  const transport = {
    async post(path: string, body: Record<string, unknown>) {
      calls.push({ path, body });
      return {
        ok: true,
        data: {
          contract_version: REPORT_API_VERSION,
          run_id: "run-1",
          report_id: "r-1",
          report_revision: 2,
          project_revision: 7,
          subject: "activities",
          columns: ["name"],
          row_count: 2,
          generated_at: "2026-12-07T10:00:00Z",
          generated_by: "planner",
          rows: [{ name: "Dig" }, { name: "Pour" }],
        },
      };
    },
  };
  const draft = {
    ...defaultReportWizardDraft("x"),
    reportId: "r-1",
    modifyReportId: "r-1",
    subject: "activities" as const,
    columns: ["name"],
    bindings: [
      { key: "status", required: false, defaultValue: "In Progress" },
      { key: "actual_start_from", required: false, defaultValue: "" },
    ],
  };
  const run = await runReportWizard(transport as never, { project_id: "p-1" } as never, "r-1", reportWizardRunParameters(draft));
  assert.equal(run.ok, true);
  assert.equal(calls[0].path, "/api/projects/p-1/reports/r-1/run");
  assert.deepEqual(calls[0].body, { parameters: { status: "In Progress" } }, "an unbound parameter is not sent");
  if (!run.ok) throw new Error("unreachable");
  assert.deepEqual(run.preview.rows, [{ name: "Dig" }, { name: "Pour" }]);
  assert.equal(run.preview.rowCount, 2);
  assert.equal(run.preview.revision, 2, "the run reports the definition revision it executed");
});

test("a server error on run or store surfaces as the server's code, not a success", async () => {
  const transport = {
    async post() { return { ok: false, error: { code: "REPORT_NOT_FOUND", message: "gone" } }; },
    async patch() { return { ok: false, error: { code: "REPORT_REVISION_CONFLICT", message: "stale" } }; },
  };
  const run = await runReportWizard(transport as never, { project_id: "p-1" } as never, "r-1", {});
  assert.deepEqual(run, { ok: false, error: "REPORT_NOT_FOUND" });
  const stored = await storeReportWizard(
    transport as never,
    { project_id: "p-1" } as never,
    { ...defaultReportWizardDraft("x"), subject: "activities" as const, reportId: "r-1", modifyReportId: "r-1", modifyRevision: 1, name: "N", columns: ["name"] },
    catalogue,
  );
  assert.deepEqual(stored, { ok: false, error: "REPORT_REVISION_CONFLICT" });
});
