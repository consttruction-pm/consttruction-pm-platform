import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { DictionaryEntry } from "./workspace-administration.js";
import {
  createNotebookNote,
  filterNotebookTopics,
  loadNotebookNotes,
  modifyNotebookNote,
  parseNotebookNote,
  parseNotebookNotes,
  removeNotebookNote,
} from "./workspace-notebook.js";

const CONTEXT: ProjectContext = { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 3 };
const BASE = "/api/projects/preview-rps-01/administration/notebook/notes";

/** One DTO exactly as the administration API answers it (contract p6-administration-api.v1). */
function rowDto(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: "p6-administration-api.v1",
    note_id: "note-1",
    entity_kind: "activity",
    entity_id: "A-1000",
    topic_code: "SAFETY",
    body: "Crane inspection: http://intranet/inspection/2026",
    author: "preview-admin",
    created_at: "2026-10-05T09:12:00Z",
    revision: 2,
    updated_at: "2026-10-06T14:03:00Z",
    updated_by: "preview-planner",
    ...overrides,
  };
}

function entryDto(
  entryId: string,
  attributes: Record<string, boolean>,
  isActive = true,
): DictionaryEntry {
  return {
    dictionaryCode: "notebook_topic",
    entryId,
    label: entryId,
    sequence: 0,
    isActive,
    parentEntryId: null,
    attributes,
    revision: 1,
    updatedAt: null,
    updatedBy: null,
  };
}

type Call = { method: string; path: string; body?: unknown };

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const fail = (code: string): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable: false, message_key: "error.admin.notebook", available_actions: [] },
});

/** Records every request the client makes, and answers with whatever the leg is measuring. */
function fakeTransport(respond: (call: Call) => ApiResult<unknown>) {
  const calls: Call[] = [];
  // GET carries its subject in the query string, so only the three writes get a body recorded.
  const read = async (path: string): Promise<ApiResult<unknown>> => {
    const call: Call = { method: "GET", path };
    calls.push(call);
    return respond(call);
  };
  const send = (method: string) => async (path: string, body?: unknown): Promise<ApiResult<unknown>> => {
    const call: Call = { method, path, body };
    calls.push(call);
    return respond(call);
  };
  const transport = {
    get: read,
    post: send("POST"),
    put: send("PUT"),
    delete: send("DELETE"),
  } as unknown as ApiTransport;
  return { calls, transport };
}

test("the notebook DTO is read on the administration contract and refused off it", () => {
  const note = parseNotebookNote(rowDto());
  assert.equal(note.noteId, "note-1");
  assert.equal(note.entityKind, "activity");
  assert.equal(note.topicCode, "SAFETY");
  assert.equal(note.revision, 2, "the revision the next write must carry");
  assert.equal(note.updatedBy, "preview-planner", "who last edited it, beside who wrote it");

  // A row from another contract is not this row: the tab would otherwise paint a shape it has not
  // read, and the optimistic-concurrency stamp would come from the wrong envelope.
  assert.throws(() => parseNotebookNote(rowDto({ contract_version: "p6-administration-api.v0" })), /INVALID_NOTEBOOK_RESPONSE/);
  assert.throws(() => parseNotebookNote(rowDto({ entity_kind: "resource" })), /INVALID_NOTEBOOK_RECORD/);
  assert.throws(() => parseNotebookNote(rowDto({ body: "  " })), /INVALID_NOTEBOOK_RECORD/);
  assert.throws(() => parseNotebookNote(rowDto({ revision: 0 })), /INVALID_NOTEBOOK_RECORD/);
  assert.throws(() => parseNotebookNote(rowDto({ note_id: null })), /INVALID_NOTEBOOK_RECORD/);

  const listed = parseNotebookNotes({
    contract_version: "p6-administration-api.v1",
    notes: [rowDto(), rowDto({ note_id: "note-2" })],
  });
  assert.deepEqual(listed.map((row) => row.noteId), ["note-1", "note-2"]);
  assert.throws(
    () => parseNotebookNotes({ contract_version: "p6-administration-api.v1", notes: "none" }),
    /INVALID_NOTEBOOK_RESPONSE/,
  );
});

test("printed p. 50 is the offer: only an active topic ticked for this view survives", () => {
  const entries = [
    entryDto("SAFETY", { activity: true, wbs: true }),
    entryDto("WBS_ONLY", { wbs: true }),
    entryDto("RETIRED", { activity: true }, false),
    entryDto("STRUNG", { activity: "yes" as unknown as boolean }),
    entryDto("UNTICKED", {}),
  ];
  assert.deepEqual(
    filterNotebookTopics(entries, "activity").map((entry) => entry.entryId),
    ["SAFETY"],
    "a switched-off topic, one marked for another view only, and one whose column is not a tick "
      + "are all answers the tab must not offer",
  );
  assert.deepEqual(
    filterNotebookTopics(entries, "wbs").map((entry) => entry.entryId),
    ["SAFETY", "WBS_ONLY"],
    "the same dictionary answers a different question per view",
  );
  assert.deepEqual(filterNotebookTopics([], "activity"), []);
});

test("each printed gesture writes the register the tab reads", async () => {
  const { calls, transport } = fakeTransport((call) =>
    call.method === "GET"
      ? ok({ contract_version: "p6-administration-api.v1", notes: [rowDto()] })
      : call.method === "DELETE"
        ? ok({ contract_version: "p6-administration-api.v1", deleted: true, note_id: "note-1" })
        : ok(rowDto({ body: "Written" })));

  const listed = await loadNotebookNotes(transport, CONTEXT, { entityKind: "activity", entityId: "A-1000" });
  assert.ok(listed.ok);
  assert.deepEqual(listed.data.map((note) => note.noteId), ["note-1"]);

  const added = await createNotebookNote(transport, CONTEXT, {
    entityKind: "activity", entityId: "A-1000", topicCode: "SAFETY", body: "New entry",
  });
  assert.ok(added.ok && added.data.body === "Written");

  const edited = await modifyNotebookNote(transport, CONTEXT, "note-1", {
    topicCode: "SAFETY", body: "Edited", expectedRevision: 2,
  });
  assert.ok(edited.ok && edited.data.revision === 2);

  const removed = await removeNotebookNote(transport, CONTEXT, "note-1", 2);
  assert.ok(removed.ok && removed.data.noteId === "note-1");

  assert.deepEqual(calls, [
    { method: "GET", path: `${BASE}?entity_kind=activity&entity_id=A-1000` },
    {
      method: "POST",
      path: BASE,
      body: { entity_kind: "activity", entity_id: "A-1000", topic_code: "SAFETY", body: "New entry" },
    },
    {
      method: "PUT",
      path: `${BASE}/note-1`,
      body: { topic_code: "SAFETY", body: "Edited", expected_revision: 2 },
    },
    { method: "DELETE", path: `${BASE}/note-1`, body: { expected_revision: 2 } },
  ], "the notebook rides the administration route, with the revision that makes two editors visible");
});

test("a refusal keeps the server's code, and a delete that did not say so is not success", async () => {
  const refused = await createNotebookNote(
    fakeTransport(() => fail("ADMIN_PERMISSION_DENIED")).transport,
    CONTEXT,
    { entityKind: "activity", entityId: "A-1000", topicCode: "SAFETY", body: "x" },
  );
  assert.ok(!refused.ok);
  if (!refused.ok) assert.equal(refused.error.code, "ADMIN_PERMISSION_DENIED");

  const matrix = await loadNotebookNotes(
    fakeTransport(() => fail("NOTEBOOK_TOPIC_NOT_IN_VIEW")).transport,
    CONTEXT,
    { entityKind: "activity", entityId: "A-1000" },
  );
  assert.ok(!matrix.ok);
  if (!matrix.ok) {
    assert.equal(matrix.error.code, "NOTEBOOK_TOPIC_NOT_IN_VIEW", "the tab can name the repair");
  }

  // An envelope that answers a delete without saying it deleted is not a deletion.
  const silent = fakeTransport(() => ok({ contract_version: "p6-administration-api.v1", note_id: "note-1" }));
  const unclear = await removeNotebookNote(silent.transport, CONTEXT, "note-1", 1);
  assert.ok(!unclear.ok);
  if (!unclear.ok) assert.equal(unclear.error.code, "INVALID_NOTEBOOK_RESPONSE");

  // Nothing is sent when the subject is not there: an unread notebook is not an empty one, and a
  // blank subject must not become a query the server answers with someone else's rows.
  const quiet = fakeTransport(() => ok({}));
  const blank = await loadNotebookNotes(quiet.transport, CONTEXT, { entityKind: "activity", entityId: "  " });
  assert.ok(!blank.ok);
  if (!blank.ok) assert.equal(blank.error.code, "INVALID_NOTEBOOK_SUBJECT");
  assert.equal(quiet.calls.length, 0, "no request left the client for a subject that is not there");
});
