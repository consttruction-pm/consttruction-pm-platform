import assert from "node:assert/strict";
import { test } from "node:test";

import {
  defaultReportBatchesDraft,
  defaultReportGroupsDraft,
  groupDepth,
  parseReportBatch,
  parseReportBatchRun,
  parseReportBatches,
  parseReportGroup,
  parseReportGroups,
  readReportBatchesForm,
  readReportGroupsForm,
  sortedGroupsForRender,
} from "./workspace-report-organizations.js";

const VERSION = "p6-report-api.v1";

test("group records parse from the stored contract and reject wrong shapes", () => {
  const group = parseReportGroup({
    contract_version: VERSION,
    group_id: "GRP-1",
    name: "Progress",
    parent_id: null,
    position: 2,
    revision: 1,
  });
  assert.equal(group.groupId, "GRP-1");
  assert.equal(group.parentId, null);
  assert.equal(group.position, 2);
  assert.equal(group.revision, 1);

  const nested = parseReportGroup({
    contract_version: VERSION,
    group_id: "GRP-2",
    name: "Piles",
    parent_id: "GRP-1",
    position: 0,
    revision: 3,
  });
  assert.equal(nested.parentId, "GRP-1");

  assert.throws(() => parseReportGroup({ ...{ contract_version: "other" } }), /INVALID_REPORT_RESPONSE/);
  assert.throws(
    () => parseReportGroup({ contract_version: VERSION, group_id: "GRP-1", name: "", position: 0, revision: 1 }),
    /INVALID_REPORT_ORGANIZATION_RECORD/,
  );
  assert.throws(
    () => parseReportGroup({ contract_version: VERSION, group_id: "GRP-1", name: "x", position: -1, revision: 1 }),
    /INVALID_REPORT_ORGANIZATION_RECORD/,
  );
  assert.throws(
    () => parseReportGroup({ contract_version: VERSION, group_id: "GRP-1", name: "x", position: 0, revision: 0 }),
    /INVALID_REPORT_ORGANIZATION_RECORD/,
  );
});

test("group lists reject duplicate ids and parents the server does not serve", () => {
  const list = {
    contract_version: VERSION,
    groups: [
      { contract_version: VERSION, group_id: "GRP-1", name: "Progress", parent_id: null, position: 0, revision: 1 },
      { contract_version: VERSION, group_id: "GRP-2", name: "Piles", parent_id: "GRP-1", position: 1, revision: 1 },
    ],
  };
  assert.equal(parseReportGroups(list).length, 2);
  assert.throws(
    () =>
      parseReportGroups({
        contract_version: VERSION,
        groups: [
          list.groups[0],
          { contract_version: VERSION, group_id: "GRP-2", name: "Piles", parent_id: "GRP-MISSING", position: 1, revision: 1 },
        ],
      }),
    /INVALID_REPORT_ORGANIZATION_LIST/,
  );
  assert.throws(
    () => parseReportGroups({ contract_version: VERSION, groups: [list.groups[0], list.groups[0]] }),
    /INVALID_REPORT_ORGANIZATION_LIST/,
  );
});

test("batches parse with members and reject an empty or malformed member list", () => {
  const batch = parseReportBatch({
    contract_version: VERSION,
    batch_id: "BAT-1",
    name: "Monthly",
    report_ids: ["RPT-1", "RPT-2"],
    revision: 2,
  });
  assert.deepEqual(batch.reportIds, ["RPT-1", "RPT-2"]);
  assert.throws(
    () => parseReportBatch({ contract_version: VERSION, batch_id: "BAT-1", name: "x", report_ids: [], revision: 1 }),
    /INVALID_REPORT_ORGANIZATION_RECORD/,
  );
  assert.throws(
    () => parseReportBatch({ contract_version: VERSION, batch_id: "BAT-1", name: "x", report_ids: ["RPT-1", 5], revision: 1 }),
    /INVALID_REPORT_ORGANIZATION_RECORD/,
  );
  const rawBatch = {
    contract_version: VERSION,
    batch_id: "BAT-1",
    name: "Monthly",
    report_ids: ["RPT-1", "RPT-2"],
    revision: 2,
  };
  assert.equal(parseReportBatches({ contract_version: VERSION, batches: [rawBatch] }).length, 1);
  assert.throws(
    () => parseReportBatches({ contract_version: VERSION, batches: [rawBatch, { ...rawBatch }] }),
    /INVALID_REPORT_ORGANIZATION_LIST/,
  );
});

test("batch run results parse stored and error members strictly", () => {
  const run = parseReportBatchRun({
    contract_version: VERSION,
    batch_id: "BAT-1",
    batch_revision: 1,
    results: [
      { report_id: "RPT-1", status: "stored", run_id: "RUN-9", row_count: 14 },
      { report_id: "RPT-2", status: "error", error_code: "REPORT_NOT_FOUND" },
    ],
  });
  assert.equal(run.results[0].reportId, "RPT-1");
  assert.equal(run.results[0].status, "stored");
  assert.equal(run.results[0].runId, "RUN-9");
  assert.equal(run.results[0].rowCount, 14);
  assert.equal(run.results[0].errorCode, null);
  assert.equal(run.results[1].errorCode, "REPORT_NOT_FOUND");
  assert.throws(
    () =>
      parseReportBatchRun({
        contract_version: VERSION,
        batch_id: "BAT-1",
        batch_revision: 1,
        results: [{ report_id: "RPT-1", status: "stored", row_count: 3 }],
      }),
    /INVALID_REPORT_BATCH_RUN/,
  );
  assert.throws(
    () =>
      parseReportBatchRun({
        contract_version: VERSION,
        batch_id: "BAT-1",
        batch_revision: 1,
        results: [{ report_id: "RPT-2", status: "error" }],
      }),
    /INVALID_REPORT_BATCH_RUN/,
  );
});

test("the group form read-back keeps typed values and the editing marker", () => {
  const form = new FormData();
  form.set("reportGroupId", "GRP-EX");
  form.set("reportGroupName", "Excavation");
  form.set("reportGroupParent", "");
  form.set("reportGroupPosition", "3");
  form.set("reportGroupEditing", "");
  const draft = readReportGroupsForm(form, defaultReportGroupsDraft());
  assert.deepEqual(draft, { groupId: "GRP-EX", name: "Excavation", parentId: "", position: 3, editing: "" });

  form.set("reportGroupEditing", "GRP-EX");
  form.set("reportGroupPosition", "not-a-number");
  const editing = readReportGroupsForm(form, draft);
  assert.equal(editing.editing, "GRP-EX");
  // A position the form cannot parse falls back to the previous draft value
  // instead of silently writing NaN into the contract.
  assert.equal(editing.position, 3);
});

test("the batch form read-back de-duplicates the member list", () => {
  const form = new FormData();
  form.set("reportBatchId", "BAT-M");
  form.set("reportBatchName", "Monthly");
  form.set("reportBatchMembers", "RPT-1, RPT-2, RPT-1,");
  form.set("reportBatchEditing", "");
  const draft = readReportBatchesForm(form, defaultReportBatchesDraft());
  assert.deepEqual(draft.reportIds, ["RPT-1", "RPT-2"]);
  assert.equal(draft.batchId, "BAT-M");
});

test("the outline orders parents before children and reports depth", () => {
  const groups = parseReportGroups({
    contract_version: VERSION,
    groups: [
      { contract_version: VERSION, group_id: "B", name: "Root B", parent_id: null, position: 1, revision: 1 },
      { contract_version: VERSION, group_id: "A", name: "Root A", parent_id: null, position: 0, revision: 1 },
      { contract_version: VERSION, group_id: "A1", name: "Child", parent_id: "A", position: 0, revision: 1 },
      { contract_version: VERSION, group_id: "A1b", name: "Grandchild", parent_id: "A1", position: 0, revision: 1 },
    ],
  });
  assert.deepEqual(
    sortedGroupsForRender(groups).map((item) => item.groupId),
    ["A", "A1", "A1b", "B"],
  );
  assert.equal(groupDepth(groups, "A1b"), 2);
  assert.equal(groupDepth(groups, "B"), 0);
});
