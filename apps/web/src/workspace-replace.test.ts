import assert from "node:assert/strict";
import test from "node:test";

import { GLOBAL_CHANGE_ENGINE_API_VERSION, type GlobalChangeCatalogue } from "./global-change-api.js";
import {
  REPLACE_PREVIEW_LIMIT,
  replaceApplyBody,
  replaceBlockMarkup,
  replaceBlockReason,
  replaceDialogMarkup,
  replaceErrorText,
  replaceFieldOptions,
  replaceFormMarkup,
  replacePreviewBody,
  replacePreviewMarkup,
  replaceText,
} from "./workspace-replace.js";

/**
 * Help v26 authority for everything asserted here:
 *   pages.txt:3030-3032 — "Replace — Replaces text found in search results with new text you
 *   specify", Edit-toolbar/Find-toolbar family, available in All windows.
 *   pages.txt:5074-5076 — the same sentence against Ctrl+R and Edit > Replace.
 */

function catalogueWith(fields: readonly { name: string; kind?: string; contains?: boolean; replaceText?: boolean }[]): GlobalChangeCatalogue {
  return {
    fields: fields.map((field) => ({
      name: field.name,
      kind: field.kind ?? "text",
      filterable: true,
      assignable: field.kind === undefined || field.kind === "text",
      filter_operators: field.contains === false ? ["equals"] : ["equals", "contains", "not_contains"],
      assignment_operators: field.replaceText === false ? ["set"] : ["set", "replace_text"],
      enum_values: null,
    })),
  } as unknown as GlobalChangeCatalogue;
}

test("the Replace field list comes from the catalogue, not from a constant", () => {
  const fields = replaceFieldOptions(catalogueWith([
    { name: "name" },
    { name: "short_name" },
    { name: "activity_id", contains: false },
    { name: "duration_value", kind: "decimal" },
    { name: "wbs_id", replaceText: false },
  ]));
  assert.deepEqual(fields, ["name", "short_name"]);
});

test("Replace refuses an empty search before it can rewrite every row", () => {
  assert.equal(replaceBlockReason({ find: "", replace: "x", fields: ["name"] }), "blankFind");
  assert.equal(replaceBlockReason({ find: "   ", replace: "x", fields: ["name"] }), "blankFind");
  assert.equal(replaceBlockReason({ find: "a", replace: "", fields: [] }), "noFields");
  assert.equal(replaceBlockReason({ find: "a", replace: "", fields: ["name"] }), null);
  assert.match(replaceBlockMarkup("blankFind", "en"), /never rewrites every row/u);
  assert.equal(replaceBlockMarkup(null, "en"), "");
});

test("one Replace request is one scoped preview body over the searched fields", () => {
  const body = replacePreviewBody({ find: "  pipe 3 ", replace: "conduit", fields: ["name", "short_name"] }, 41);
  assert.equal(body.contract_version, GLOBAL_CHANGE_ENGINE_API_VERSION);
  assert.equal(body.subject, "activities");
  assert.equal(body.expected_revision, 41);
  assert.equal(body.preview_limit, REPLACE_PREVIEW_LIMIT);
  assert.equal(body.filter.match, "any");
  assert.deepEqual(body.filter.conditions, [
    { field: "name", operator: "contains", value: "pipe 3" },
    { field: "short_name", operator: "contains", value: "pipe 3" },
  ]);
  assert.equal(body.action.kind, "assign");
  assert.deepEqual(body.action.assignments.map((assignment) => assignment.operator), ["replace_text", "replace_text"]);
  assert.deepEqual(body.action.assignments[0], {
    field: "name", operator: "replace_text", value: { find: "pipe 3", replace: "conduit" },
  });
  // Both halves matter: the pair has to be on `value`, because that is the key the engine validates,
  // and it must not also ride in `replacement`, because the shape that did is the one the served
  // preview refused with GLOBAL_CHANGE_VALUE_INVALID (CB-66, Actions run 51307016330's diagnosis).
  assert.equal(Object.prototype.hasOwnProperty.call(body.action.assignments[0] ?? {}, "replacement"), false);
  assert.deepEqual(replacePreviewBody({ find: "pipe 3", replace: "conduit", fields: ["name"] }, 41)
    .action.assignments.map((assignment) => assignment.value), [{ find: "pipe 3", replace: "conduit" }]);
});

test("the apply half carries only the token its own preview returned", () => {
  const body = replaceApplyBody("GCP-abc", "replace-1");
  assert.equal(body.kind, "global_change_apply");
  assert.equal(body.preview_token, "GCP-abc");
  assert.equal(body.idempotency_key, "replace-1");
});

test("the dialog shows Help's Find/Replace pair and the field it searches", () => {
  const markup = replaceFormMarkup({ find: "pipe", replace: "", fields: ["short_name"] }, ["name", "short_name"], "en");
  assert.match(markup, /Find what/u);
  assert.match(markup, /Replace with/u);
  assert.match(markup, /name="replaceFind" value="pipe"/u);
  assert.match(markup, /<legend>Find in<\/legend>/u);
  assert.match(markup, /value="name">/u);
  assert.match(markup, /value="short_name" checked>/u);
  const persian = replaceFormMarkup({ find: "", replace: "", fields: [] }, ["name"], "fa");
  assert.match(persian, /متن مورد جست‌وجو/u);
  assert.match(persian, /جست‌وجو در/u);
  assert.equal(replaceText("fa", "apply"), "جایگزینی همه");
});

test("the Replace window is titled the way Help names the command", () => {
  const base = { draft: { find: "a", replace: "b", fields: ["name"] }, fields: ["name"] };
  assert.match(replaceDialogMarkup({ ...base, locale: "en" }), /<h2 class="cp-replace-title" data-replace-title>Replace<\/h2>/u);
  assert.match(replaceDialogMarkup({ ...base, locale: "fa" }), /<h2 class="cp-replace-title" data-replace-title>جایگزینی<\/h2>/u);
});

test("the preview region reports the engine's three counts and its rows", () => {
  const preview = {
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_preview" as const,
    run_id: null,
    preview_token: "GCP-1",
    expires_at: "2026-12-10T12:00:00Z",
    project_revision: 41,
    matched_count: 12,
    unchanged_count: 2,
    affected_count: 10,
    truncated: false,
    unsupported: [],
    rows: [{
      activity_id: "A-1",
      label: "Install <pipe>",
      before: { name: "Install pipe" },
      after: { name: "Install conduit" },
      record_revision: 3,
    }],
  };
  const markup = replacePreviewMarkup(preview, "en");
  assert.match(markup, /<output data-replace-matched>12<\/output>/u);
  assert.match(markup, /<output data-replace-changed>10<\/output>/u);
  assert.match(markup, /<output data-replace-unchanged>2<\/output>/u);
  assert.match(markup, /data-replace-row="A-1"/u);
  assert.match(markup, /Install &lt;pipe&gt;/u);
  assert.doesNotMatch(markup, /data-replace-note/u);
  assert.match(replacePreviewMarkup({ ...preview, matched_count: 0, truncated: false }, "fa"), /هیچ ردیفی در پروژه این متن را ندارد/u);
  assert.match(replacePreviewMarkup({ ...preview, truncated: true }, "en"), /Replace All still covers all of them/u);
});

test("the dialog body separates the awaiting, applied and refused states", () => {
  const awaiting = replaceDialogMarkup({ draft: { find: "a", replace: "b", fields: ["name"] }, fields: ["name"], locale: "en" });
  assert.match(awaiting, /data-replace-note="awaiting"/u);
  const applied = replaceDialogMarkup({
    draft: { find: "a", replace: "b", fields: ["name"] },
    fields: ["name"],
    locale: "en",
    appliedCount: 10,
  });
  assert.match(applied, /data-replace-applied/u);
  assert.match(applied, /<output>10<\/output>/u);
  const refused = replaceDialogMarkup({
    draft: { find: "", replace: "b", fields: ["name"] },
    fields: ["name"],
    locale: "en",
    block: "blankFind",
    notice: replaceErrorText("GLOBAL_CHANGE_REVISION_CONFLICT", "en"),
  });
  assert.match(refused, /data-replace-block="blankFind"/u);
  assert.match(refused, /preview again/u);
  assert.equal(replaceErrorText("GLOBAL_CHANGE_NO_MATCHES", "fa"), replaceText("fa", "noneMatched"));
  assert.equal(replaceErrorText("SOMETHING_UNEXPECTED", "en"), "SOMETHING_UNEXPECTED");
});
