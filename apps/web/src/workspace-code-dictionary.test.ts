/**
 * CB-36 — Help v26's two enterprise code dictionary windows.
 *
 * The reference gives the Dictionaries toolbar both rows and says what each one
 * opens (engineering-v26 pages.txt:3535-3543 "Resource Codes … Opens the Resource
 * Codes dialog box … to create, edit, and delete resource codes" and :3564-3575
 * "Project Codes … Opens the Project Codes dialog box … to create, edit, and
 * delete global and project codes and values"), and the user guide gives the
 * procedure both follow (user-guide-v26 pages.txt:3641-3650 "Create project codes",
 * :3662-3668 "Create project code values", :3706-3720 the resource rows).
 *
 * Every assertion below is over the stored contract that the deployment really
 * has: `p6_code_definition.subject_area` is a free-text column (`subject_area: str`
 * at p6_code_repository.py:33, stored NOT NULL at :78), POST /p6/codes forwards the
 * area and scope the client names (project_lifecycle_routes.py:9825), and the primary
 * key is (tenant_id, project_id, code_id) - per code, not per area
 * (p6_code_repository.py:76-81, PRIMARY KEY at :80).
 */
import assert from "node:assert/strict";
import test from "node:test";

import {
  CODE_DICTIONARY_DIALOGS,
  CODE_DICTIONARY_SCOPE_KIND,
  CODE_DICTIONARY_SUBJECT_AREAS,
  defaultCodeDictionaryState,
  defaultNewCodeDraft,
  describeCodeDictionaryError,
  dictionaryReadResult,
  dictionaryRowsForRender,
  isCodeDictionaryDialog,
  readCodeDraft,
  validateNewCode,
  type NewCodeDraft,
} from "./workspace-code-dictionary.js";
import {
  codeSubjectAreaMatches,
  createCodeDefinition,
  filterCodesBySubjectArea,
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
  assert.deepEqual([...CODE_DICTIONARY_DIALOGS], ["resource-codes", "project-codes"]);
  assert.deepEqual(CODE_DICTIONARY_SUBJECT_AREAS, { "resource-codes": "RESOURCE", "project-codes": "PROJECT" });
  // Help's menus are Enterprise > Resource Codes / Enterprise > Project Codes, so the
  // scope the create form records is the enterprise one the column allows
  // (P6CodeDefinition.validate accepts GLOBAL / PROJECT / EPS).
  assert.equal(CODE_DICTIONARY_SCOPE_KIND, "GLOBAL");
  assert.ok(isCodeDictionaryDialog("resource-codes"));
  assert.ok(isCodeDictionaryDialog("project-codes"));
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
  assert.deepEqual(resource.draft, { codeId: "", name: "", valueId: "", value: "", description: "" });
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
  // (p6_code_repository.py:80), so this is a collision too.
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
    values: [{ value_id: "STR", value: "Structures", description: "Bridges" }],
  });
});

test("the client refuses what the repository would reject, without writing", async () => {
  // P6CodeDefinition.validate rejects a blank SUBJECT_AREA and a repeated value id
  // or value (p6_code_repository.py:43-56).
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
  assert.match(failed, /cannot be changed after it exists/);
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
