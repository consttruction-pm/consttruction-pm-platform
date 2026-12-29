/**
 * CB-36 — Help v26's two enterprise code dictionary windows, and ADM-004p's third.
 *
 * The reference gives the Dictionaries toolbar both rows and says what each one
 * opens (engineering-v26 pages.txt:3535-3543 "Resource Codes … Opens the Resource
 * Codes dialog box … to create, edit, and delete resource codes" and :3564-3575
 * "Project Codes … Opens the Project Codes dialog box … to create, edit, and
 * delete global and project codes and values"), and the user guide gives the
 * procedure both follow (user-guide-v26 pages.txt:3641-3650 "Create project codes",
 * :3662-3668 "Create project code values", :3706-3720 the resource rows).
 *
 * The third window is D-731's, and the last test below reads its pages out of the
 * same committed text the parity register counts rows from: G57535-02 printed
 * pp.145-148 ("Defining Global Activity Codes and Values and Values Colors", the
 * create/colour/edit/delete procedures) with the three privilege boxes at
 * G57530-01 printed p.63 and G57535-02 printed p.483.
 *
 * Every assertion below is over the stored contract that the deployment really
 * has: `p6_code_definition.subject_area` is a free-text column (`subject_area: str`
 * at p6_code_repository.py:136, stored NOT NULL at :219), POST /p6/codes forwards the
 * area and scope the client names (project_lifecycle_routes.py:11089), and the primary
 * key is (tenant_id, project_id, code_id) - per code, not per area
 * (p6_code_repository.py:217-224, PRIMARY KEY at :221).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  CODE_DICTIONARY_DIALOGS,
  CODE_DICTIONARY_SCOPE_FILTERS,
  CODE_DICTIONARY_SCOPE_KIND,
  CODE_DICTIONARY_SUBJECT_AREAS,
  codeEditDraftFromRecord,
  defaultCodeDictionaryState,
  defaultNewCodeDraft,
  describeCodeDictionaryError,
  dictionaryReadResult,
  dictionaryRowsForRender,
  isCodeDictionaryDialog,
  readCodeDraft,
  readCodeEditForm,
  readCodeEditNewValue,
  validateCodeEdit,
  validateNewCode,
  type CodeEditValue,
  type NewCodeDraft,
} from "./workspace-code-dictionary.js";
import {
  codeCeilingFor,
  codeCeilingValue,
  codeHierarchy,
  codeSubjectAreaMatches,
  createCodeDefinition,
  filterCodesBySubjectArea,
  P6_CODE_VALUE_COLOUR_DEFAULT,
  parseP6CodeDefinitions,
  type P6CodeDefinitionRecord,
} from "./workspace-codes.js";
import { codeDictionaryDialogMarkup, type DialogOptions } from "./workspace-dialogs.js";

/**
 * The dictionary as the deployed read returns it. The lowercase "resource" is not
 * invented: the preview runtime writes both spellings into the same column
 * (preview/runtime.py:940 "activity", :1363 "ACTIVITY"), which is why the window
 * filter case-folds instead of comparing to one spelling.
 */
const DICTIONARY_PAYLOAD = {
  contract_version: "p6-code-api.v1",
  codes: [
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
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      code: {
        code_id: "RESP_DEPT",
        name: "Responsible Department",
        subject_area: "resource",
        scope_kind: "GLOBAL",
        scope_key: "t",
        values: [
          { value_id: "ENG", value: "Engineering", description: "Engineering department" },
          { value_id: "PROC", value: "Procurement", description: "" },
        ],
      },
    },
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      scope: { tenant_id: "t", project_id: "preview-rps-01", project_revision: 3 },
      code: {
        code_id: "PROJ_TYPE",
        name: "Project Type",
        subject_area: " PROJECT ",
        scope_kind: "GLOBAL",
        scope_key: "t",
        values: [{ value_id: "EPC", value: "EPC", description: "Engineering, procurement and construction" }],
      },
    },
  ],
};

const RECORDS: readonly P6CodeDefinitionRecord[] = parseP6CodeDefinitions(DICTIONARY_PAYLOAD);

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

function draft(over: Partial<NewCodeDraft> = {}): NewCodeDraft {
  return { ...defaultNewCodeDraft(), codeId: "AREA", name: "Work area", valueId: "STR", value: "Structures", ...over };
}

function options(state: Record<string, unknown>, locale = "en"): DialogOptions {
  return { locale, codeDictionaries: state } as unknown as DialogOptions;
}

test("Help's two windows are two subject areas of one dictionary", () => {
  assert.deepEqual([...CODE_DICTIONARY_DIALOGS], ["resource-codes", "project-codes", "global-codes"]);
  assert.deepEqual(CODE_DICTIONARY_SUBJECT_AREAS, {
    "resource-codes": "RESOURCE",
    "project-codes": "PROJECT",
    // ADM-004p: the third window is the activity family at the tenant scope, not a new family
    // (G57535-02 pp.145-148 title the procedures "Create global activity codes").
    "global-codes": "ACTIVITY",
  });
  // Help's menus are Enterprise > Resource Codes / Enterprise > Project Codes, so the
  // scope the create form records is the enterprise one the column allows
  // (P6CodeDefinition.validate accepts GLOBAL / PROJECT / EPS).
  assert.equal(CODE_DICTIONARY_SCOPE_KIND, "GLOBAL");
  // Only the tenant's own window limits by scope: the two CB-36 windows list their subject
  // area whatever scope the row carries, exactly as they did before this unit.
  assert.deepEqual(CODE_DICTIONARY_SCOPE_FILTERS, {
    "resource-codes": null,
    "project-codes": null,
    "global-codes": "GLOBAL",
  });
  assert.ok(isCodeDictionaryDialog("resource-codes"));
  assert.ok(isCodeDictionaryDialog("project-codes"));
  assert.ok(isCodeDictionaryDialog("global-codes"));
  assert.ok(!isCodeDictionaryDialog("activity-codes"));
  assert.ok(!isCodeDictionaryDialog(null));
});

test("default state separates 'not read yet' from 'read and empty'", () => {
  const resource = defaultCodeDictionaryState("resource-codes");
  assert.equal(resource.subjectArea, "RESOURCE");
  assert.equal(resource.read, false);
  assert.deepEqual(resource.dictionary, []);
  assert.equal(resource.error, null);
  assert.equal(resource.refusal, null);
  assert.equal(resource.storedCodeId, null);
  assert.deepEqual(resource.draft, { codeId: "", name: "", valueId: "", value: "", description: "", colour: "" });
  assert.equal(resource.edit ?? null, null, "no edit block is open until Modify names a row");
  assert.equal(resource.editBlocked, false, "the colour column starts enabled; only a refusal disables it");
  assert.equal(defaultCodeDictionaryState("project-codes").subjectArea, "PROJECT");
});

test("a dictionary read replaces the outcome of the visit before it", () => {
  const stale = {
    ...defaultCodeDictionaryState("resource-codes"),
    dictionary: RECORDS,
    read: true,
    busy: true,
    storedCodeId: "RESP_DEPT",
    refusal: { field: "codeId" as const, code: "CODE_ID_TAKEN_IN_AREA" },
    draft: draft({ codeId: "RESP_DEPT" }),
    error: "REVISION_CONFLICT",
  };
  const ok = dictionaryReadResult("resource-codes", stale, { ok: true, dictionary: RECORDS });
  assert.equal(ok.storedCodeId, null, "a reopened window cannot confirm a code stored in an earlier visit");
  assert.equal(ok.refusal, null, "the refusal sentence belongs to the submit, not to the read");
  assert.equal(ok.error, null);
  assert.deepEqual(ok.draft, defaultNewCodeDraft(), "refused text is not handed back after a read");
  assert.equal(ok.busy, false);
  assert.equal(ok.read, true);
  assert.deepEqual(dictionaryRowsForRender(ok).map((record) => record.codeId), ["RESP_DEPT"]);
  // A failed read keeps the rows the last successful read returned and says what the
  // service answered, so the listing is never replaced by a guess.
  const failed = dictionaryReadResult("resource-codes", stale, { ok: false, error: "AUTHORIZATION_DENIED" });
  assert.equal(failed.error, "AUTHORIZATION_DENIED");
  assert.deepEqual(failed.dictionary, RECORDS);
  assert.equal(failed.read, true, "a window that had read once keeps its listing after a failure");
  const neverRead = dictionaryReadResult("project-codes", undefined, { ok: false, error: "AUTHORIZATION_DENIED" });
  assert.equal(neverRead.read, false, "a window that never read successfully is not marked read");
  assert.equal(neverRead.subjectArea, "PROJECT");
  assert.deepEqual(neverRead.dictionary, []);
});

test("a submit that names no code field cannot wipe what the operator typed", () => {
  const previous = draft({ codeId: "AREA", description: "Bridge works" });
  // Close/Reload submits carry only their own action button.
  assert.deepEqual(readCodeDraft(form({ codeDictionaryAction: "reload" }), previous), previous);
  const touched = readCodeDraft(form({ codeId: " ZONE ", valueId: "SUB" }), previous);
  assert.equal(touched.codeId, "ZONE");
  assert.equal(touched.valueId, "SUB");
  assert.equal(touched.name, previous.name, "an untouched field keeps its value");
  assert.equal(touched.description, previous.description);
});

test("the window filter folds the deployment's two spellings of one area", () => {
  assert.ok(codeSubjectAreaMatches({ subjectArea: " activity " }, "ACTIVITY"));
  assert.ok(!codeSubjectAreaMatches({ subjectArea: "activity" }, "RESOURCE"));
  assert.deepEqual(filterCodesBySubjectArea(RECORDS, "ACTIVITY").map((r) => r.codeId), ["DISCIPLINE"]);
  assert.deepEqual(filterCodesBySubjectArea(RECORDS, "RESOURCE").map((r) => r.codeId), ["RESP_DEPT"]);
  // The stored area arrives padded (" PROJECT "); the window still lists it.
  const state = { ...defaultCodeDictionaryState("project-codes"), dictionary: RECORDS, read: true };
  assert.deepEqual(dictionaryRowsForRender(state).map((r) => r.codeId), ["PROJ_TYPE"]);
});

test("validateNewCode points at the field it refuses", () => {
  const dictionary = RECORDS;
  for (const field of ["codeId", "name", "valueId", "value"] as const) {
    const verdict = validateNewCode(draft({ [field]: "  " }), dictionary, "RESOURCE");
    assert.ok(!verdict.ok);
    if (!verdict.ok) assert.deepEqual([verdict.field, verdict.code], [field, "FIELD_REQUIRED"]);
  }
  // Same id, same area: the row the window already lists.
  const sameArea = validateNewCode(draft({ codeId: "resp_dept" }), dictionary, "RESOURCE");
  assert.ok(!sameArea.ok && sameArea.code === "CODE_ID_TAKEN_IN_AREA");
  // Same id, other area: the primary key is per code, not per area
  // (p6_code_repository.py:221), so this is a collision too.
  const otherArea = validateNewCode(draft({ codeId: "discipline" }), dictionary, "PROJECT");
  assert.ok(!otherArea.ok && otherArea.code === "CODE_ID_TAKEN_IN_OTHER_AREA");
  // The service keys a value by value_id and prints `value`; a pair that differs
  // only by case stores two spellings of one thing.
  const caseOnly = validateNewCode(draft({ valueId: "str", value: "STR" }), dictionary, "RESOURCE");
  assert.ok(!caseOnly.ok && caseOnly.code === "CODE_VALUE_ID_MATCHES_VALUE");
});

test("an accepted draft posts the enterprise row Help's menu describes", async () => {
  const verdict = validateNewCode(
    draft({ codeId: " WORK_AREA ", name: " Work area ", valueId: "STR", value: "Structures", description: " Bridges " }),
    RECORDS,
    "RESOURCE",
  );
  assert.ok(verdict.ok, "the draft is accepted");
  const writer = postTransport({ contract_version: "p6-code-api.v1", kind: "p6_code" });
  const created = await createCodeDefinition(
    writer as never,
    { project_id: "preview-rps-01", tenant_id: "tenant-1" } as never,
    {
      codeId: verdict.payload.codeId,
      name: verdict.payload.name,
      subjectArea: verdict.payload.subjectArea,
      scopeKind: CODE_DICTIONARY_SCOPE_KIND,
      scopeKey: "tenant-1",
      values: verdict.payload.values,
    },
  );
  assert.ok(created.ok);
  assert.equal(writer.writes.length, 1);
  assert.equal(writer.writes[0]?.path, "/api/projects/preview-rps-01/p6/codes");
  assert.deepEqual(writer.writes[0]?.body, {
    code_id: "WORK_AREA",
    name: "Work area",
    subject_area: "RESOURCE",
    scope_kind: "GLOBAL",
    scope_key: "tenant-1",
    // ADM-004q: a create that names no colour sends null and the server files Help's blue.
    values: [{ value_id: "STR", value: "Structures", description: "Bridges", colour: null }],
  });
});

test("the client refuses what the repository would reject, without writing", async () => {
  // P6CodeDefinition.validate rejects a blank SUBJECT_AREA and a repeated value id
  // or value (p6_code_repository.py:141-160).
  const noArea = postTransport({});
  const blank = await createCodeDefinition(noArea as never, { project_id: "p1" } as never, {
    codeId: "X", name: "X", subjectArea: "   ", values: [{ valueId: "A", value: "a" }],
  });
  assert.ok(!blank.ok && blank.error.code === "P6_CODE_DEFINITION_FIELDS_REQUIRED");
  assert.deepEqual(noArea.writes, []);

  const noValues = postTransport({});
  const empty = await createCodeDefinition(noValues as never, { project_id: "p1" } as never, {
    codeId: "X", name: "X", subjectArea: "RESOURCE", values: [],
  });
  assert.ok(!empty.ok && empty.error.code === "P6_CODE_DEFINITION_FIELDS_REQUIRED");
  assert.deepEqual(noValues.writes, []);

  const dupe = postTransport({});
  const repeated = await createCodeDefinition(dupe as never, { project_id: "p1" } as never, {
    codeId: "X", name: "X", subjectArea: "RESOURCE",
    values: [{ valueId: "A", value: "one" }, { valueId: "B", value: "one" }],
  });
  assert.ok(!repeated.ok && repeated.error.code === "DUPLICATE_CODE_VALUE");
  assert.deepEqual(dupe.writes, [], "a refused pair never reaches the dictionary");
});

test("the window lists only its own area, with the stored scope beside it", () => {
  const state = { ...defaultCodeDictionaryState("resource-codes"), dictionary: RECORDS, read: true };
  const markup = codeDictionaryDialogMarkup(options({ "resource-codes": state }), "resource-codes");
  assert.match(markup, /data-desktop-dialog="resource-codes"/);
  assert.match(markup, /data-code-row="RESP_DEPT"/);
  assert.doesNotMatch(markup, /data-code-row="PROJ_TYPE"/, "the project window's row stays out of this one");
  assert.doesNotMatch(markup, /data-code-row="DISCIPLINE"/, "activity codes stay on the Details tab");
  assert.match(markup, /GLOBAL/);
  assert.match(markup, /data-code-value="ENG"/);
  assert.match(markup, /data-code-value="ENG">Engineering /);
  assert.match(markup, /Engineering department/);
  // A value with no stored description prints its value alone, not a dangling dash.
  const procRow = markup.slice(markup.indexOf('data-code-value="PROC"'));
  const procCell = procRow.slice(0, procRow.indexOf("</div>") + 6);
  assert.match(procCell, />Procurement</);
  assert.ok(!procCell.includes("—"), "an empty description adds no separator");
});

test("unread, empty and stored are three different sentences", () => {
  const unread = codeDictionaryDialogMarkup(options({ "project-codes": defaultCodeDictionaryState("project-codes") }), "project-codes");
  assert.match(unread, /has not been read from the project service/);
  assert.doesNotMatch(unread, /No project codes are stored/);
  const empty = codeDictionaryDialogMarkup(
    options({ "project-codes": { ...defaultCodeDictionaryState("project-codes"), read: true } }),
    "project-codes",
  );
  // The window's own words, matched up to the apostrophe the escaper turns into an entity.
  assert.match(empty, /No project codes are stored in this project/);
  assert.match(empty, /dictionary yet/);
  assert.doesNotMatch(empty, /has not been read/);
  const stored = codeDictionaryDialogMarkup(
    options({ "project-codes": { ...defaultCodeDictionaryState("project-codes"), dictionary: RECORDS, read: true, storedCodeId: "PROJ_TYPE" } }),
    "project-codes",
  );
  assert.match(stored, /data-code-dictionary-notice/);
  assert.match(stored, /Stored the project code PROJ_TYPE/);
  assert.doesNotMatch(stored, /data-code-dictionary-empty/);
});

test("the create form is inside data-dialog-apply and a busy window disables it", () => {
  const idle = codeDictionaryDialogMarkup(options({ "resource-codes": defaultCodeDictionaryState("resource-codes") }), "resource-codes");
  for (const name of ["codeId", "name", "valueId", "value", "description"]) {
    assert.ok(idle.includes(`name="${name}"`), `the form carries ${name}`);
  }
  assert.match(idle, /data-dialog-apply/);
  assert.match(idle, /name="codeDictionaryAction" value="create"/);
  assert.match(idle, /name="codeDictionaryAction" value="reload"/);
  assert.doesNotMatch(idle, /data-code-dictionary-busy/);
  const busy = codeDictionaryDialogMarkup(
    options({ "resource-codes": { ...defaultCodeDictionaryState("resource-codes"), busy: true } }),
    "resource-codes",
  );
  assert.match(busy, /data-code-dictionary-busy/);
  assert.equal((busy.match(/name="codeDictionaryAction"[^>]*disabled/g) ?? []).length, 2);
});

test("a refusal, a transport error and Help's un-persistable controls are each said", () => {
  const refused = codeDictionaryDialogMarkup(
    options({ "project-codes": { ...defaultCodeDictionaryState("project-codes"), dictionary: RECORDS, read: true, refusal: { field: "codeId", code: "CODE_ID_TAKEN_IN_OTHER_AREA" }, draft: draft({ codeId: "discipline" }) } }),
    "project-codes",
  );
  assert.match(refused, /data-code-dictionary-refusal/);
  assert.match(refused, /belongs to another subject area/);
  // The typed row survives so the operator can correct it.
  assert.match(refused, /name="codeId" value="discipline"/);
  const failed = codeDictionaryDialogMarkup(
    options({ "project-codes": { ...defaultCodeDictionaryState("project-codes"), error: "IMMUTABLE_CODE_DEFINITION" } }),
    "project-codes",
  );
  assert.match(failed, /data-code-dictionary-error/);
  assert.match(failed, /already stores a code with that definition/);
  // Help draws Max Length, Shift Up/Down and Delete; this contract stores none of
  // that, so the window names the gap instead of drawing controls that lie.
  for (const markup of [refused, failed]) {
    assert.match(markup, /data-code-dictionary-limits/);
    assert.match(markup, /Max Length, Shift Up\/Down and Delete/);
    assert.doesNotMatch(markup, /name="maxLength"/);
    assert.doesNotMatch(markup, /value="delete"/);
  }
});

test("the Persian window is the same contract in the other language", () => {
  const state = { ...defaultCodeDictionaryState("resource-codes"), dictionary: RECORDS, read: true, storedCodeId: "RESP_DEPT" };
  const markup = codeDictionaryDialogMarkup(options({ "resource-codes": state }, "fa"), "resource-codes");
  assert.match(markup, /data-locale="fa"/);
  assert.match(markup, /کدهای منابع/);
  assert.match(markup, /کد منبع «RESP_DEPT» ذخیره شد/);
  assert.match(markup, /افزودن کد منبع/);
});

test("every error the deployed routes answer has its own sentence", () => {
  const revision = describeCodeDictionaryError("REVISION_CONFLICT");
  assert.match(revision[0], /^Another session advanced/);
  assert.ok(revision[1].startsWith("نشست"), "the Persian half is prose, not the code");
  const fallback = describeCodeDictionaryError("SOMETHING_NEW");
  assert.match(fallback[0], /SOMETHING_NEW/);
  assert.match(fallback[1], /SOMETHING_NEW/);
  // The codes the client itself raises are covered too, so no path prints a raw token.
  for (const code of ["FIELD_REQUIRED", "CODE_ID_TAKEN_IN_AREA", "CODE_ID_TAKEN_IN_OTHER_AREA", "CODE_VALUE_ID_MATCHES_VALUE", "DUPLICATE_CODE_VALUE", "P6_CODE_DEFINITION_FIELDS_REQUIRED", "P6_CODE_REQUEST_INVALID", "IMMUTABLE_CODE_DEFINITION", "AUTHORIZATION_DENIED"]) {
    const pair = describeCodeDictionaryError(code);
    assert.ok(pair[0].length > 20 && pair[1].length > 20, `${code} is spelled for the form`);
    assert.ok(!pair[0].includes(code), `${code} is not echoed as its own explanation`);
  }
});

/**
 * ADM-004d — the stored Code Separator gives a code value its hierarchy levels, and the
 * Data Limits tab bounds how far each of the five code trees may reach.
 *
 * G57530-01 §4 p. 38 / G57535-02 ch. 12 printed p. 5: "The global code separator is the
 * character that separates cost account and activity codes to indicate hierarchy levels",
 * repeated as the dialog's own field note at G57535-02 ch. 14 printed p. 72, and ch. 14
 * printed pp. 44-45 state the five *Code tree maximum levels* ceilings. The corpus leg at
 * the end of this file reads both pages back from the archived text. The server applies that pair at
 * src/construction_pm/p6_code_api.py:143-149 over GeneralSettings.code_segments
 * (p6_general_settings.py), so the legs below measure the same value the same way and
 * prove the window cannot state a rule the write path contradicts. The five tests are
 * the client half of tests/test_p6_code_separator_v26.py, which drives the HTTP routes.
 */
test("the separator is what turns a value into levels, and nothing else is", () => {
  // An unset General tab leaves every value one segment at level 1, which is what
  // p6_general_settings.code_depth returns for the same empty separator.
  assert.deepEqual(codeHierarchy("CW", ""), { segments: ["CW"], depth: 1 });
  assert.deepEqual(codeHierarchy("A.B.C", "."), { segments: ["A", "B", "C"], depth: 3 });
  // The server splits the stored text after trimming it, so the client trims too.
  assert.equal(codeHierarchy("  A.B  ", ".").depth, 2);
  // An empty piece between two separator characters is still a level: the Help defines
  // levels by the separator, not by whether the piece carries text.
  assert.equal(codeHierarchy("A..B", ".").depth, 3);
  assert.equal(codeHierarchy("A", ".").depth, 1, "a value the separator never splits stays level 1");
  assert.equal(codeHierarchy("", ".").depth, 1, "an empty value is not zero levels");
});

test("each subject area knows the Data Limits field that bounds its tree", () => {
  // Mirrors CODE_CEILING_KIND_FOR_SUBJECT_AREA (p6_general_settings.py:172-178), which
  // is the table p6_code_api.py consults before it refuses.
  assert.deepEqual(
    ["activity", "RESOURCE", " project ", "assignment", "Role"].map(
      (area) => codeCeilingFor(area)?.kind,
    ),
    [
      "activity_code_levels",
      "resource_code_levels",
      "project_code_levels",
      "assignment_code_levels",
      "role_code_levels",
    ],
  );
  // Cost accounts are absent because their tree is measured by parent links against
  // cost_account_levels; a second measurement would refuse one write twice.
  assert.equal(codeCeilingFor("cost account"), null);
  assert.equal(codeCeilingFor(""), null);
  const limits = { activityCodeLevels: 2, resourceCodeLevels: null, projectCodeLevels: 4 };
  assert.equal(codeCeilingValue("ACTIVITY", limits), 2);
  // A blank cell is "not stored", which DataLimits.check reads as unbounded
  // (p6_data_limits.py:326-328), not as a tree of zero levels.
  assert.equal(codeCeilingValue("RESOURCE", limits), null);
  assert.equal(codeCeilingValue("PROJECT", null), null);
  assert.equal(codeCeilingValue("cost account", limits), null);
});

test("the form refuses the level the project service refuses", () => {
  const dictionary = RECORDS;
  const ok = validateNewCode(draft({ value: "A.B" }), dictionary, "RESOURCE", {
    separator: ".",
    ceiling: 2,
  });
  assert.ok(ok.ok, "two segments under a ceiling of two is the ceiling, not past it");
  const deep = validateNewCode(draft({ value: "A.B.C" }), dictionary, "RESOURCE", {
    separator: ".",
    ceiling: 2,
  });
  assert.ok(!deep.ok);
  if (!deep.ok) assert.deepEqual([deep.field, deep.code], ["value", "CODE_VALUE_LEVEL_LIMIT_REACHED"]);
  // No separator means nothing to measure, so the ceiling cannot bite - the same state
  // tests/test_p6_code_separator_v26.py proves over HTTP.
  assert.ok(validateNewCode(draft({ value: "A.B.C" }), dictionary, "RESOURCE", { separator: "", ceiling: 2 }).ok);
  assert.ok(validateNewCode(draft({ value: "A.B.C" }), dictionary, "RESOURCE", { separator: ".", ceiling: null }).ok);
  // The platform-owner session is exempt from every ceiling (p6_data_limits.py:413-429),
  // so the form must not predict a refusal the server would not produce.
  assert.ok(
    validateNewCode(draft({ value: "A.B.C" }), dictionary, "RESOURCE", {
      separator: ".",
      ceiling: 2,
      ownerExempt: true,
    }).ok,
    "an exempt account is not refused locally",
  );
  // A tree the tab names no field for arrives with a null ceiling, which is what
  // p6_data_limits.py:326-328 reads as unbounded - cost accounts are measured by their
  // parent links on the server, not by the separator.
  assert.equal(codeCeilingValue("COST ACCOUNT", { resourceCodeLevels: 1, costAccountLevels: 1 }), null);
  assert.ok(
    validateNewCode(draft({ value: "A.B.C" }), dictionary, "COST ACCOUNT", {
      separator: ".",
      ceiling: codeCeilingValue("COST ACCOUNT", { resourceCodeLevels: 1 }),
    }).ok,
    "the ceiling the form applies is the one the area actually has",
  );
  // A caller that never read the preferences row sends no limits at all, and the server
  // stays the authority.
  assert.ok(validateNewCode(draft({ value: "A.B.C" }), dictionary, "RESOURCE").ok);
});

test("the window states the levels the stored separator gives the typed value", () => {
  const base = { ...defaultCodeDictionaryState("resource-codes"), dictionary: RECORDS, read: true };
  const unset = codeDictionaryDialogMarkup(options({ "resource-codes": base }), "resource-codes");
  assert.match(unset, /data-code-dictionary-hierarchy/);
  assert.match(unset, /No code separator is stored on the General tab/);
  assert.match(unset, /five code trees may reach/);

  const deep = codeDictionaryDialogMarkup(
    options({ "resource-codes": { ...base, separator: ".", levelCeiling: 2, draft: draft({ value: "A.B.C" }) } }),
    "resource-codes",
  );
  assert.match(deep, /data-code-dictionary-hierarchy/);
  assert.match(deep, /splits this value into 3 levels/);
  assert.match(deep, /allows 2 levels for this code tree/);
  assert.match(deep, /refused by the project service/);
  // The exemption is stated so the sentence is true for the owner session too.
  assert.match(deep, /platform owner/);

  const level1 = codeDictionaryDialogMarkup(
    options({ "resource-codes": { ...base, separator: ".", levelCeiling: 2 } }),
    "resource-codes",
  );
  assert.match(level1, /this one is level 1/);
  assert.doesNotMatch(level1, /splits this value into/);

  const persian = codeDictionaryDialogMarkup(
    options({ "resource-codes": { ...base, separator: ".", levelCeiling: 2, draft: draft({ value: "A.B.C" }) } }, "fa"),
    "resource-codes",
  );
  assert.match(persian, /جداکنندهٔ کد ذخیره‌شده/);
  assert.match(persian, /سطح می‌شکافد/);
  assert.match(persian, /مالک سامانه/);
});

test("the level codes the service answers are spelled for the form", () => {
  for (const code of [
    "CODE_VALUE_LEVEL_LIMIT_REACHED",
    "ACTIVITY_CODE_LEVEL_LIMIT_REACHED",
    "RESOURCE_CODE_LEVEL_LIMIT_REACHED",
    "PROJECT_CODE_LEVEL_LIMIT_REACHED",
    "ASSIGNMENT_CODE_LEVEL_LIMIT_REACHED",
    "ROLE_CODE_LEVEL_LIMIT_REACHED",
  ]) {
    const pair = describeCodeDictionaryError(code);
    assert.ok(pair[0].length > 20 && pair[1].length > 20, `${code} is spelled for the form`);
    assert.ok(!pair[0].includes(code), `${code} is not echoed as its own explanation`);
    assert.ok(pair[1].includes("سطح") || pair[1].includes("سقف"), `${code} explains the ceiling in Persian`);
  }
  // A 400 from the dictionary reaches the same sentence the window prints.
  const failed = codeDictionaryDialogMarkup(
    options({ "resource-codes": { ...defaultCodeDictionaryState("resource-codes"), error: "RESOURCE_CODE_LEVEL_LIMIT_REACHED", separator: ".", levelCeiling: 2 } }),
    "resource-codes",
  );
  assert.match(failed, /data-code-dictionary-error/);
  assert.match(failed, /resource code tree may reach/);
});

test("the shell hands the window the separator it read, not one it invents", () => {
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  // Both fields come off the one preferences read the Online Help pair already makes, and
  // the separator is the stored text trimmed - the window has no separator control of its
  // own, which is what the Admin Preferences gate in the server test protects.
  assert.match(
    main,
    /typeof result\.data\.codeSeparator === "string" \? result\.data\.codeSeparator\.trim\(\) : ""/,
    "the separator is read, never typed in the dictionary window",
  );
  assert.ok(
    main.includes("const nextLimits = { ...(result.data.dataLimits ?? {}) };"),
    "the ceilings come from the same preferences read, not from a second request",
  );
  // A ceiling that moved has to repaint, exactly as an abbreviation that moved does.
  assert.match(main, /const codeHierarchyChanged = activeCodeHierarchyProjectId !== projectId/);
  // ADM-004h appended a further clause for the stored industry, so the pattern names all three
  // fields this read carries instead of demanding the last one sit against the closing brace.
  assert.match(
    main,
    /&& !abbrevChanged\s+&& !codeHierarchyChanged\s+&& !industryChanged\s*\n\s*\) \{/,
    "the loader's early return obeys the new fields, so a saved separator reaches the open window",
  );
  // The dialog state is refreshed from that cache before every render.
  assert.match(main, /const ceiling = codeCeilingValue\(shown\.subjectArea, activeCodeLimits\);/);
  assert.match(main, /storeCodeDictionary\(name, \{ separator: activeCodeSeparator, levelCeiling: ceiling \}\)/);
  // And the refusal is measured with it, including the account the service exempts.
  assert.match(
    main,
    /validateNewCode\(draft, current\.dictionary, current\.subjectArea, \{[\s\S]{0,240}?separator: current\.separator \?\? activeCodeSeparator,[\s\S]{0,140}?ceiling: current\.levelCeiling \?\? null,[\s\S]{0,140}?ownerExempt: isPlatformOwner\(activeWorkspaceRoles\),/,
    "the form refuses against the stored pair and the exempt session",
  );
  // Switching projects drops the cache instead of reusing the previous project's row. The block is
  // matched on its statements: ADM-004h writes its rationale between them, and a comment must never
  // be the reason a guard passes or fails. Comments stripped, the measured gaps are 46, 35 and 80.
  const resetBlock = main.replace(/^[ \t]*\/\/.*$/gm, "");
  assert.match(
    resetBlock,
    /activeCodeHierarchyProjectId = null;[\s\S]{0,60}activeCodeSeparator = "";[\s\S]{0,60}activeCodeLimits = \{\};[\s\S]{0,100}void loadActiveOnlineHelpPreference\(/,
    "a project switch re-reads rather than inheriting",
  );
  // The clear itself is pinned by position in the industry suite, not by this budget.
  assert.match(main, /isPlatformOwner,/, "the exemption predicate is imported, not re-derived");
});

test("both Admin Preferences notices state the pairing this unit wires", () => {
  const admin = readFileSync(new URL("./workspace-administration.ts", import.meta.url), "utf8");
  assert.match(
    admin,
    /the five \*Code tree maximum levels\* fields of the Data Limits tab have a hierarchy to measure/,
    "the General tab names the consumer the separator now has",
  );
  assert.match(admin, /p6_code_api\.py counts the segments it produces and refuses a value past the ceiling/);
  assert.match(admin, /پنج خانهٔ «حداکثر سطوح درخت کد» در برگهٔ Data Limits/, "and says it in Persian too");
  // The copy-baseline field is stated by where its ceiling actually binds, which the
  // scenario service has done since the reflection copy was wired.
  assert.match(admin, /All thirteen reach a write\./);
  assert.match(admin, /has no project-copy operation in CUBI, so its ceiling binds the nearest write/);
  assert.match(admin, /scenario_api\.py:917-944/);
  assert.match(admin, /هر سیزده خانه به یک نوشتار می‌رسد/, "and says it in Persian too");
  assert.doesNotMatch(admin, /Two of the thirteen|One of the thirteen/, "no notice claims a stored field is dead");
});

/**
 * The page numbers the window prints are read back from the archived corpus, from the page
 * whose own footer names it. `pages.txt` splits on a form feed, one chunk per PDF page: the
 * Administration Guide's §4 procedure page carries the footer "Page 3 of 7", the engineering
 * guide's ch. 12 page "Page 5 of 49", and the Data Limits dialog spans the ch. 14 pages whose
 * footers read "Page 44 of 187" and "Page 45 of 187".
 */
test("the Help pages this window cites really carry the sentences it states", () => {
  const flat = (chunk: string) => chunk.replace(/\s+/g, " ");
  const page = (file: string, footer: string): string => {
    const chunks = readFileSync(new URL(file, import.meta.url), "utf8").split("");
    const hits = chunks.filter((chunk) => chunk.includes(footer));
    assert.equal(hits.length, 1, `${footer}: ${hits.length} chunks in ${file}`);
    return flat(hits[0]);
  };
  const adminProcedure = page(
    "../../../docs/reference/help/administration-v26/pages.txt",
    "Page 3 of 7",
  );
  assert.match(adminProcedure, /type a new code separator character in the Code Separator section/);
  assert.match(adminProcedure, /Specify the number of hierarchy levels each hierarchy may have/);
  assert.match(
    adminProcedure,
    /If you change maximum hierarchy level settings, your change only applies when you add new elements or edit existing elements/,
    "the Note the notice paraphrases is printed on the same page",
  );
  const engineeringProcedure = page(
    "../../../docs/reference/help/engineering-v26/pages.txt",
    "Page 5 of 49",
  );
  assert.match(
    engineeringProcedure,
    /The global code separator is the character that separates cost account and activity codes to indicate hierarchy levels/,
    "p. 5 is the page the dictionary window cites for the separator",
  );
  const limits = page("../../../docs/reference/help/engineering-v26/pages.txt", "Page 45 of 187");
  for (const area of ["Activity", "Resource", "Project", "Assignment", "Role"]) {
    assert.ok(
      limits.includes(
        `${area} Code tree maximum levels: Specify the maximum number of levels for ${area.toLowerCase()} codes. Valid values are 1-25.`,
      ),
      `the ${area.toLowerCase()} code tree ceiling is printed with its own range`,
    );
  }
  assert.match(
    page("../../../docs/reference/help/engineering-v26/pages.txt", "Page 72 of 187"),
    /Code Separator: The character that separates cost account and activity codes to indicate hierarchy levels\. You can type a new character\./,
    "the dialog page the notices cite is the one that defines the field",
  );
});

/**
 * The citation the last test reads is only worth anything if the number the window *prints* is the
 * number the corpus carries. This test reads the page out of the rendered sentence and finds the
 * chunk whose own footer says that number, so a note cannot cite a page that holds something else.
 *
 * It exists because of a measured defect: the hierarchy note printed "(Help p. 38)" for the
 * separator while the Persian half of the same sentence printed "(Help ص ۵)". Engineering-v26's
 * footer-named page 38 is the Consent Notice tab and never mentions a separator, and the Admin
 * Preferences General tab notice in the same build cites ch. 14 printed p. 72 for the same clause
 * (workspace-administration.ts:6128). Both halves now cite p. 72, the page whose "Code Separator:"
 * entry defines the field, and this test is what keeps them there: reverting either number to 38 or
 * 5 fails on the footer lookup, and mutating the corpus sentence fails on the carrier count.
 */
test("the separator page each half of the note prints is the page whose footer names it", () => {
  const chunks = readFileSync(
    new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url),
    "utf8",
  ).split(String.fromCharCode(12));
  const carriers = chunks.filter((chunk) =>
    /Code Separator: The character that separates cost account and activity codes/.test(chunk));
  assert.equal(carriers.length, 1, `${carriers.length} pages define the separator field`);
  const footers = [...carriers[0].matchAll(/Page (\d+) of \d+/g)].map((match) => match[1]);
  assert.deepEqual(footers, ["72"], `the carrier page's own footers: ${JSON.stringify(footers)}`);

  const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
  const toLatin = (text: string) => [...text].map((char) => {
    const index = PERSIAN_DIGITS.indexOf(char);
    return index === -1 ? char : String(index);
  }).join("");
  const base = { ...defaultCodeDictionaryState("project-codes"), dictionary: RECORDS, read: true };
  const states: Record<string, unknown> = {
    "unset separator": base,
    "measured levels": { ...base, separator: ".", levelCeiling: 2, draft: draft({ value: "A.B.C" }) },
    "level one with a separator": { ...base, separator: ".", levelCeiling: 2, draft: draft({ value: "A" }) },
  };
  const cited = new Map<string, string[]>();
  for (const [branch, state] of Object.entries(states)) {
    // Each locale renders only its own half of the sentence, so the two numbers can be compared
    // only by rendering the same state twice.
    const noteIn = (locale: "en" | "fa") => {
      const markup = codeDictionaryDialogMarkup(options({ "project-codes": state }, locale), "project-codes");
      const start = markup.indexOf("data-code-dictionary-hierarchy");
      assert.ok(start !== -1, `${branch} (${locale}): no hierarchy note was rendered`);
      return markup.slice(start, markup.indexOf("</p>", start));
    };
    const english = [...noteIn("en").matchAll(/\(Help p\. (\d+)\)/g)].map((match) => match[1]);
    const persian = [...toLatin(noteIn("fa")).matchAll(/\(Help ص (\d+)\)/g)].map((match) => match[1]);
    assert.ok(english.length >= 1, `${branch}: the English half cites no page for the separator`);
    assert.deepEqual(persian, english,
      `${branch}: the two halves print different pages (${JSON.stringify({ english, persian })})`);
    cited.set(branch, english);
  }
  // The separator clause is the first citation in each branch; the ceiling clause keeps its own
  // printed pp. 44-45, which the test above pins to the chunks that list the five code trees.
  for (const [branch, numbers] of cited) {
    assert.equal(numbers[0], footers[0], `${branch} cites p. ${numbers[0]} for the separator`);
    const carrier = chunks.find((chunk) => chunk.includes(`Page ${numbers[0]} of 187`));
    assert.ok(carrier !== undefined, `${branch}: no chunk carries the footer the note prints`);
    assert.match(carrier, /Code Separator|code separator/, `${branch}: the cited page never names the separator`);
  }
});

/**
 * ADM-004p's two extra rows. RISK_TYPE is the activity family at the tenant scope, written
 * with lowercase labels - which is what a stored row keeps, because the repository stores the
 * `scope_kind` and `subject_area` the write carried (p6_code_repository.py:136-137) and only the
 * route folds them for its own decision (project_lifecycle_routes.py:11079). SHIFT is the
 * other family at project scope, so it belongs to the resource window even though that window
 * does not filter by scope at all.
 */
const TENANT_RECORDS: readonly P6CodeDefinitionRecord[] = parseP6CodeDefinitions({
  contract_version: "p6-code-api.v1",
  codes: [
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      code: {
        code_id: "RISK_TYPE",
        name: "Risk Type",
        subject_area: "activity",
        scope_kind: "global",
        scope_key: "t",
        values: [{ value_id: "SAFETY", value: "Safety", description: "Safety risk" }],
      },
    },
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      code: {
        code_id: "SHIFT",
        name: "Shift Pattern",
        subject_area: "RESOURCE",
        scope_kind: "PROJECT",
        scope_key: "preview-rps-01",
        values: [{ value_id: "D", value: "Day", description: "" }],
      },
    },
  ],
});

/** The read the tenant window is built for: the project's rows and the catalogue's in one list. */
const MERGED_ROWS: readonly P6CodeDefinitionRecord[] = [...RECORDS, ...TENANT_RECORDS];

test("the tenant window is one subject area of the dictionary at one scope", () => {
  const fresh = defaultCodeDictionaryState("global-codes");
  assert.equal(fresh.subjectArea, "ACTIVITY");
  assert.equal(fresh.scopeFilter, "GLOBAL");
  assert.equal(defaultCodeDictionaryState("resource-codes").scopeFilter ?? null, null);
  assert.equal(defaultCodeDictionaryState("project-codes").scopeFilter ?? null, null);

  // The filter is derived from the window, so a read cannot leave a stale state behind that
  // lists the whole merged dictionary: p6_code_api.py:219-224 shadows a catalogue row whose
  // code_id the project already owns, but every other project's rows arrive alongside.
  const lostFilter = { ...fresh, scopeFilter: null };
  const after = dictionaryReadResult("global-codes", lostFilter, { ok: true, dictionary: MERGED_ROWS });
  assert.equal(after.scopeFilter, "GLOBAL", "a read re-derives the scope from the dialog name");
  assert.deepEqual(dictionaryRowsForRender(after).map((r) => r.codeId), ["RISK_TYPE"]);

  // Case-folded on both fields, because the row keeps the label the write carried.
  assert.deepEqual(
    dictionaryRowsForRender({
      dictionary: MERGED_ROWS,
      subjectArea: " activity ",
      scopeFilter: "global",
    }).map((r) => r.codeId),
    ["RISK_TYPE"],
  );

  // CB-36's two windows are untouched by this unit: each still lists its subject area
  // whatever scope the row carries, so the project-scope SHIFT row stays in the resource
  // window and the tenant-scope RESP_DEPT row stays out of this one's way.
  assert.deepEqual(
    dictionaryRowsForRender({ ...defaultCodeDictionaryState("resource-codes"), dictionary: MERGED_ROWS })
      .map((r) => r.codeId),
    ["RESP_DEPT", "SHIFT"],
  );
  assert.deepEqual(
    dictionaryRowsForRender({ ...defaultCodeDictionaryState("project-codes"), dictionary: MERGED_ROWS })
      .map((r) => r.codeId),
    ["PROJ_TYPE"],
  );
});

test("the tenant window names its caption, its scope, and what it cannot do", () => {
  const state = { ...defaultCodeDictionaryState("global-codes"), dictionary: MERGED_ROWS, read: true };
  const markup = codeDictionaryDialogMarkup(options({ "global-codes": state }), "global-codes");
  assert.match(markup, /data-desktop-dialog="global-codes"/);
  assert.match(markup, /Global Activity Codes/);
  assert.match(markup, /type="hidden" name="codeDictionaryArea" value="ACTIVITY"/);
  assert.match(markup, /data-code-row="RISK_TYPE"/);
  assert.match(markup, /activity \/ global/, "the Scope column prints the stored labels");
  assert.doesNotMatch(markup, /data-code-row="DISCIPLINE"/, "a project-scope activity row is not this window's row");
  assert.doesNotMatch(markup, /data-code-row="RESP_DEPT"/, "another family stays out even at global scope");
  assert.match(markup, /data-code-dictionary-scope/);
  assert.match(markup, /stored once for the tenant/);
  assert.match(markup, /p6_code_repository\.py:24/);
  assert.match(markup, /Add global activity code/);
  // Help's window has a Scope picker, Max Length, Shift Up/Down and Delete; the stored
  // contract has no Scope picker, no length column and no delete verb, so the window names
  // those instead of drawing controls for them. The Colour column is no longer one of them -
  // ADM-004q put a stored colour behind it, which the legs at the end of this file pin.
  assert.match(markup, /a Scope picker with EPS/);
  assert.match(markup, /Max Length field/);
  assert.match(markup, /Colour column/);
  assert.doesNotMatch(markup, /name="maxLength"/);
  assert.doesNotMatch(markup, /value="delete"/);

  const empty = codeDictionaryDialogMarkup(
    options({ "global-codes": { ...defaultCodeDictionaryState("global-codes"), read: true } }),
    "global-codes",
  );
  assert.match(empty, /No global activity codes are stored in this tenant/);

  const fa = codeDictionaryDialogMarkup(options({ "global-codes": state }, "fa"), "global-codes");
  assert.match(fa, /کدهای فعالیت سراسری/);
  assert.match(fa, /افزودن کد فعالیت سراسری/);
  assert.match(fa, /یک کد فعالیت سراسری یک بار برای کل مشتری ذخیره می‌شود/);
  const faEmpty = codeDictionaryDialogMarkup(
    options({ "global-codes": { ...defaultCodeDictionaryState("global-codes"), read: true } }, "fa"),
    "global-codes",
  );
  assert.match(faEmpty, /هنوز هیچ کد فعالیت سراسری/);
  assert.match(faEmpty, /کتابخانهٔ سراسری این مشتری/, "the empty sentence names the tenant's own store");

  // The two windows CB-36 shipped keep their own markup byte-for-byte: no scope note, and
  // the sentence the witnessed scenarios match is still their sentence.
  for (const name of ["resource-codes", "project-codes"] as const) {
    const shipped = codeDictionaryDialogMarkup(
      options({ [name]: { ...defaultCodeDictionaryState(name), dictionary: MERGED_ROWS, read: true } }),
      name,
    );
    assert.doesNotMatch(shipped, /data-code-dictionary-scope/, `${name} stayed a CB-36 window`);
    assert.doesNotMatch(shipped, /Global Activity Codes/);
    assert.match(shipped, /Max Length, Shift Up\/Down and Delete/);
  }
});

test("the third window is wired through the rail, the shell and the Help map", () => {
  const shell = readFileSync(new URL("./workspace-desktop-shell.ts", import.meta.url), "utf8");
  assert.match(shell, /\| "dialog\.global-codes"/, "the command union carries the open command");
  assert.match(shell, /\| "global-codes"/, "and the dialog-name union carries the window");
  assert.match(shell, /case "dialog\.global-codes": return "global-codes";/);

  // main.ts is generic over CODE_DICTIONARY_DIALOGS, which is why adding a window needed no
  // new branch in the open path, the loading flags, or the render pass.
  const main = readFileSync(new URL("./main.ts", import.meta.url), "utf8");
  assert.match(main, /if \(isCodeDictionaryDialog\(name\)\) void openCodeDictionary\(name\);/);
  assert.match(main, /CODE_DICTIONARY_DIALOGS\.map\(\(name\) => \[name, false\]\)/);
  assert.match(main, /CODE_DICTIONARY_DIALOGS\.map\(\(dialog\) => \[dialog, currentCodeDictionaryState\(dialog\)\]\)/);
  assert.match(main, /scopeKind: CODE_DICTIONARY_SCOPE_KIND,/);
  assert.match(main, /scopeKey: state\.context\.tenant_id,/);

  const rail = readFileSync(new URL("./workspace-toolbar-registry.ts", import.meta.url), "utf8");
  assert.match(
    rail,
    /cmd\("dict\.global-codes", \{ en: "Global Activity Codes", fa: "کدهای فعالیت سراسری" \}[\s\S]{0,200}run\("dialog\.global-codes"\)/,
    "the Dictionaries rail row runs the open command",
  );
  const help = readFileSync(new URL("./workspace-command-help.ts", import.meta.url), "utf8");
  assert.match(help, /"dict\.global-codes": "ENG-WS-ACTIVITY-CODES",/);
});

/**
 * The page column of the nine global rows in docs/qa/tools/v26-help-parity-audit/
 * help-topic-verdicts.tsv is the 1-based index into the committed G57535-02 text, so this
 * re-derives it from the text layer: a verdict row that moved to PARTIAL on the strength of
 * these procedures is only worth as much as the procedures being on the pages named.
 */
test("the nine global activity code rows cite pages that really carry their headings", () => {
  const pages = readFileSync(
    new URL("../../../docs/reference/help/engineering-v26/pages.txt", import.meta.url),
    "utf8",
  ).split(String.fromCharCode(12));
  const flat = (chunk: string) => chunk.replace(/\s+/g, " ");
  const rows = readFileSync(
    new URL("../../../docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", import.meta.url),
    "utf8",
  ).split(/\r?\n/).slice(1).filter((line) => line.length > 0).map((line) => line.split("\t"));
  const globals = rows.slice(126, 135);
  assert.equal(globals.length, 9, "the register carries the nine global activity code rows");
  assert.deepEqual(
    globals.map((row) => row[3]),
    ["145", "145", "146", "146", "147", "147", "147", "148", "148"],
    "their printed pages run 145-148",
  );
  for (const [index, row] of globals.entries()) {
    const [title, printed] = [row[2], row[3]];
    const chunk = flat(pages[Number(printed) - 1] ?? "");
    assert.ok(chunk.includes(title), `p.${printed} does not carry the heading "${title}"`);
  }
  // The chapter-relative footers, so the index convention is visible in the file it pins.
  assert.deepEqual(
    [145, 146, 147, 148].map((printed) => flat(pages[printed - 1]).match(/Page \d+ of 66/)?.[0]),
    ["Page 23 of 66", "Page 24 of 66", "Page 25 of 66", "Page 26 of 66"],
  );
  // What the window's scope note rests on: Help scopes the global code to every activity,
  // and the privilege that gates the write is the box this unit's route consults.
  assert.match(flat(pages[144]), /You can assign global activity codes to any activity/);
  assert.match(flat(pages[146]), /The Color column is disabled for Global activity Codes if you do not have the "Edit Global Activity Codes" global privilege/);

  const admin = readFileSync(
    new URL("../../../docs/reference/help/administration-v26/pages.txt", import.meta.url),
    "utf8",
  ).split(String.fromCharCode(12));
  const matrix = flat(admin[62] ?? "");
  assert.match(matrix, /Page 6 of 21/);
  for (const box of ["Add Global Activity Codes", "Edit Global Activity Codes", "Delete Global Activity Codes"]) {
    assert.ok(matrix.includes(box), `the chapter 8 matrix on G57530-01 p.63 has no ${box} row`);
  }
  // G57535-02 p.483 is the page the gate map cites for all three ids, and it is also where
  // Help states the closure: Add selects Edit, Delete selects Add and Edit.
  const privilege = flat(pages[482] ?? "");
  assert.match(privilege, /Add Global Activity Codes option Determines whether the profile will enable users to create global activity codes and code values data/);
  assert.match(privilege, /Delete Global Activity Codes option Determines whether the profile will enable users to remove global activity codes and code values data/);
});

/**
 * ADM-004q - Help's Modify step, its Colour column, and the PUT behind them.
 *
 * Three procedures on one printed page decide the four parity rows this unit moves
 * (G57535-02 p. 147, engineering-v26 pages.txt:8102-8113, :8117-8128, :8132-8159): "Edit global
 * activity codes", "Edit global activity code values" and "Edit color of global activity code
 * value". One verb carries all three - PUT /p6/codes/<code_id> (project_lifecycle_routes.py:11100-11162) -
 * because the stored thing is one row. A row that tries to move between areas or scopes answers
 * IMMUTABLE_CODE_IDENTITY (p6_code_repository.py:413-417), a colour is a hex triplet that defaults
 * to blue (`colour` at :94, normalise_value_colour at :109-128), and the privilege that would have
 * disabled the column outright is the box at G57530-01 printed p. 63. These legs are the client
 * half of tests/test_adm004q_code_edit.py, which drives the same contract through the routes.
 */

/** A submit with repeated control names, because the edit grid is one set of names per row. */
function editForm(entries: readonly (readonly [string, string])[]): FormData {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

/** The same window shape the shipped tests build, with one dictionary state pinned to it. */
function dictionaryState(name: "resource-codes" | "project-codes" | "global-codes", patch: Record<string, unknown> = {}) {
  return { ...defaultCodeDictionaryState(name), dictionary: RECORDS, read: true, ...patch };
}

/**
 * A read from a runtime that stores colours. The three shapes are the three the server can answer
 * after ADM-004q: a chosen colour, white (which p. 147 makes a decision rather than an absence),
 * and an empty string (which normalise_value_colour at p6_code_repository.py:123-125 folds to blue).
 */
const PAINTED_RECORDS: readonly P6CodeDefinitionRecord[] = parseP6CodeDefinitions({
  contract_version: "p6-code-api.v1",
  codes: [
    {
      contract_version: "p6-code-api.v1",
      kind: "p6_code",
      code: {
        code_id: "PROJ_TYPE",
        name: "Project Type",
        subject_area: "PROJECT",
        scope_kind: "PROJECT",
        scope_key: "preview-rps-01",
        values: [
          { value_id: "EPC", value: "EPC", description: "Turnkey", colour: "#00FF00" },
          { value_id: "DB", value: "Design-bid", description: "", colour: "#FFFFFF" },
          { value_id: "OM", value: "O and M", description: "", colour: "" },
        ],
      },
    },
  ],
});

test("the window paints one colour chip per stored value and never invents a chosen one", () => {
  const markup = codeDictionaryDialogMarkup(options({ "project-codes": dictionaryState("project-codes") }), "project-codes");
  assert.match(markup, /<th>Colour<\/th>/, "Help's Color column is drawn");
  // DICTIONARY_PAYLOAD is the preview runtime's pre-D-746 answer, so every chip here is the default.
  assert.equal((markup.match(/class="cp-dialog-code-colour"/g) ?? []).length, 1, "one chip per stored value in this window");
  assert.match(markup, /data-code-colour="EPC" data-code-colour-value="#0000FF"/, "a value with no colour paints blue, not nothing");
  const painted = codeDictionaryDialogMarkup(
    options({ "project-codes": dictionaryState("project-codes", { dictionary: PAINTED_RECORDS }) }),
    "project-codes",
  );
  assert.match(painted, /data-code-colour="EPC" data-code-colour-value="#00FF00" style="background:#00FF00" title="#00FF00"/);
  assert.match(painted, /data-code-colour="DB" data-code-colour-value="#FFFFFF"/, "a removed colour stays white after a reload");
  assert.match(painted, /data-code-colour="OM" data-code-colour-value="#0000FF"/, "an empty answer is the default, not a chosen colour");
  // The Modify control sits beside each stored row and is the row's own submitted name, so one
  // window can offer the step for ten codes without the shell guessing which one was pressed.
  assert.match(painted, /name="editCodeId" value="PROJ_TYPE" data-code-modify="PROJ_TYPE"/);
  const busy = codeDictionaryDialogMarkup(
    options({ "project-codes": dictionaryState("project-codes", { dictionary: PAINTED_RECORDS, busy: true }) }),
    "project-codes",
  );
  assert.match(busy, /data-code-modify="PROJ_TYPE" disabled/, "a write in flight does not open a second block");
});

test("Modify opens the edit block over the row the read returned, with the three columns Help edits", () => {
  const edit = codeEditDraftFromRecord(RECORDS[1]!);
  assert.deepEqual(edit.values.map((value) => value.valueId), ["ENG", "PROC"]);
  assert.equal(edit.values[0].colour, P6_CODE_VALUE_COLOUR_DEFAULT, "a legacy row seeds the grid with blue");
  assert.equal(edit.pending, null, "the Add row starts empty");
  const markup = codeDictionaryDialogMarkup(
    options({ "resource-codes": dictionaryState("resource-codes", { edit }) }),
    "resource-codes",
  );
  assert.match(markup, /data-code-dictionary-edit data-code-edit-target="RESP_DEPT"/, "the block is its own fieldset, not the create editor");
  assert.match(markup, /data-code-edit-target="RESP_DEPT"/);
  assert.match(markup, /<legend>Edit resource code<\/legend>/);
  assert.match(markup, /type="hidden" name="editCodeId" value="RESP_DEPT"/);
  assert.match(markup, /name="editName" value="Responsible Department"/);
  assert.match(markup, /data-code-edit-grid/);
  assert.match(markup, /data-code-edit-row="PROC"/, "every stored value is its own row");
  assert.match(markup, /name="editValue__ENG"/);
  assert.match(markup, /name="editDesc__ENG"/);
  assert.match(markup, /name="editColour__ENG"/);
  assert.match(markup, /data-code-edit-add/);
  assert.match(markup, /name="newValueId"/);
  assert.match(markup, /name="codeDictionaryAction" value="update"/);
  // The identity columns are not inputs: p6_code_repository.py:413-417 refuses a row that moves,
  // so drawing a control that could ask for it would be drawing a control that can only fail.
  assert.doesNotMatch(markup, /name="editSubjectArea"/);
  assert.doesNotMatch(markup, /name="editScopeKind"/);
  assert.doesNotMatch(markup, /name="editScopeKey"/);
  const plain = codeDictionaryDialogMarkup(options({ "resource-codes": dictionaryState("resource-codes") }), "resource-codes");
  assert.doesNotMatch(plain, /data-code-dictionary-edit[ >]/, "the create editor's fieldset is not this block");
});

test("a refusal that names the privilege matrix disables the colour inputs and cites the box", () => {
  const edit = codeEditDraftFromRecord(RECORDS[1]!);
  const blocked = codeDictionaryDialogMarkup(
    options({ "resource-codes": dictionaryState("resource-codes", { edit, editBlocked: true, error: "PRIVILEGE_DENIED" }) }),
    "resource-codes",
  );
  assert.equal((blocked.match(/name="editColour__[^"]*"[^>]*disabled/g) ?? []).length, 2, "one per stored value");
  assert.match(blocked, /name="newValueId"[^>]*disabled/, "and the pending row cannot slip a colour in either");
  assert.match(blocked, /data-code-colour-note/);
  assert.match(blocked, /The Color column is disabled/);
  assert.match(blocked, /G57530-01 p\. 63/, "the rule is cited to the matrix, not asserted");
  const allowed = codeDictionaryDialogMarkup(
    options({ "resource-codes": dictionaryState("resource-codes", { edit }) }),
    "resource-codes",
  );
  assert.doesNotMatch(allowed, /name="editColour__[^"]*"[^>]*disabled/, "nothing is disabled before a refusal says why");
  assert.match(allowed, /Visualizer/, "and the note keeps Help's limit on what the colour paints");
});

test("a read closes the open block; a refusal keeps what was typed in it", () => {
  const stale = dictionaryState("resource-codes", {
    edit: codeEditDraftFromRecord(RECORDS[1]!),
    editBlocked: true,
    refusal: { field: "valueId" as const, code: "DUPLICATE_CODE_VALUE" },
    storedCodeId: "RESP_DEPT",
  });
  // Cancel submits reload, which is a read: the rows on screen are about to be replaced, so the
  // block that edits them goes with them.
  const after = dictionaryReadResult("resource-codes", stale, { ok: true, dictionary: RECORDS });
  assert.equal(after.edit, null, "a reopened window has no edit block over rows it re-read");
  assert.equal(after.refusal, null);
  assert.equal(after.storedCodeId, null);
  assert.equal(after.editBlocked, true, "the matrix answer is not a per-submit fact, so a read keeps it");
});

test("readCodeEditForm keeps the grid order, the unsubmitted colours and the Add row", () => {
  const previous = codeEditDraftFromRecord(RECORDS[1]!);
  const submitted = editForm([
    ["codeDictionaryAction", "update"],
    ["editCodeId", "RESP_DEPT"],
    ["editName", " Responsible Office "],
    ["editRow", "ENG"],
    ["editRow", "PROC"],
    ["editValue__ENG", "Engineering"],
    ["editDesc__ENG", "  "],
    ["editColour__ENG", "#ff0000"],
    ["editValue__PROC", "Procurement"],
    ["newValueId", "QS"],
    ["newValue", "Quantity surveying"],
    ["newColour", "#ffffff"],
  ]);
  const draft = readCodeEditForm(submitted, previous);
  assert.deepEqual(draft?.values.map((value) => value.valueId), ["ENG", "PROC"], "the grid's own order, not getAll's");
  assert.equal(draft?.name, "Responsible Office");
  assert.equal(draft?.values[0].colour, "#FF0000", "the picker's lowercase answer is stored uppercased");
  assert.equal(draft?.values[0].description, "", "a description cleared on screen stays cleared");
  // PROC's colour control was not submitted at all, which is what a disabled input does
  // (`blocked` above). The row keeps the colour it had rather than losing it to the omission.
  assert.equal(draft?.values[1].colour, P6_CODE_VALUE_COLOUR_DEFAULT);
  assert.deepEqual(draft?.pending, { valueId: "QS", value: "Quantity surveying", description: "", colour: "#FFFFFF" });
  // A submit that names no row - Reload, Cancel, Close - keeps the block the operator was typing in.
  assert.deepEqual(readCodeEditForm(form({ codeDictionaryAction: "reload" }), previous), previous);
  assert.equal(readCodeEditForm(form({ codeDictionaryAction: "reload" }), null), null);
  // An empty Add row is nothing typed, not a half-row the validation would have to refuse.
  assert.equal(readCodeEditNewValue(form({ newValueId: "", newValue: "  " })), null);
});

test("validateCodeEdit refuses the edit the route would refuse, and never drops a stored row", () => {
  const base = codeEditDraftFromRecord(RECORDS[1]!);
  const pending = (over: Partial<CodeEditValue> = {}): CodeEditValue => ({
    valueId: "QS", value: "Quantity surveying", description: "", colour: "", ...over,
  });
  assert.ok(validateCodeEdit(base, RECORDS, null).ok, "the row as the read returned it is a valid edit");
  const gone = validateCodeEdit({ ...base, codeId: "NOT_HERE" }, RECORDS, null);
  assert.ok(!gone.ok && gone.field === "codeId" && gone.code === "P6_CODE_NOT_FOUND");
  const unnamed = validateCodeEdit({ ...base, name: "  " }, RECORDS, null);
  assert.ok(!unnamed.ok && unnamed.field === "name" && unnamed.code === "FIELD_REQUIRED");
  // A PUT replaces the value list whole, so a row the client quietly discarded would be a stored
  // value deleted. Both halves of a row are demanded by name instead.
  const noId = validateCodeEdit(base, RECORDS, pending({ valueId: "" }));
  assert.ok(!noId.ok && noId.field === "valueId" && noId.code === "FIELD_REQUIRED");
  const noText = validateCodeEdit(base, RECORDS, pending({ value: "" }));
  assert.ok(!noText.ok && noText.field === "value" && noText.code === "FIELD_REQUIRED");
  const dupe = validateCodeEdit(base, RECORDS, pending({ valueId: "PROC" }));
  assert.ok(!dupe.ok && dupe.code === "DUPLICATE_CODE_VALUE");
  const dupeText = validateCodeEdit(base, RECORDS, pending({ valueId: "QS2", value: "Engineering" }));
  assert.ok(!dupeText.ok && dupeText.code === "DUPLICATE_CODE_VALUE");
  const junk = validateCodeEdit(base, RECORDS, pending({ colour: "red" }));
  assert.ok(!junk.ok && junk.code === "INVALID_CODE_VALUE_COLOUR", "a named colour is not a stored one");
  const tooDeep = validateCodeEdit(base, RECORDS, pending({ value: "A.B.C" }), { separator: ".", ceiling: 2, ownerExempt: false });
  assert.ok(!tooDeep.ok && tooDeep.code === "CODE_VALUE_LEVEL_LIMIT_REACHED");
  const owner = validateCodeEdit(base, RECORDS, pending({ value: "A.B.C" }), { separator: ".", ceiling: 2, ownerExempt: true });
  assert.ok(owner.ok, "the one account the service exempts is exempt here too (p6_data_limits.py:413-429)");
  const accepted = validateCodeEdit({ ...base, codeId: " resp_dept " }, RECORDS, pending({ colour: "#abcdef" }));
  assert.ok(accepted.ok, "an id that differs from the stored row only by case still finds it");
  // The identity travels from the read, never from the form, so no client bug can move a row.
  assert.equal(accepted.payload.codeId, "RESP_DEPT");
  assert.equal(accepted.payload.subjectArea, "resource");
  assert.equal(accepted.payload.scopeKind, "GLOBAL");
  assert.equal(accepted.payload.scopeKey, "t");
  assert.deepEqual(accepted.payload.values.map((value) => value.valueId), ["ENG", "PROC", "QS"]);
  assert.equal(accepted.payload.values[2].colour, "#ABCDEF");
});
