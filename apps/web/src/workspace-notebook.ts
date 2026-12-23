import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { ADMIN_API_VERSION, type DictionaryEntry } from "./workspace-administration.js";

/**
 * Notebook client (ADM-005b).
 *
 * G57535-02 ch. 12 printed p. 17 sets the notebook categories up, printed p. 50 marks each topic
 * for the views it belongs to, and ch. 14 printed p. 67 of 68 writes an entry on the record from
 * the tab's Add command. Before this module the tab could only point at
 * `cubi:workspace-comments:v1`, which is one browser's storage; the entries read and written here
 * are project rows served by the administration contract, with the same revision and audit trail
 * as every other administration fact.
 *
 * The view checkbox is the server's rule, not this client's: `attributes` decides which subject a
 * topic may be used on, and a write against a topic that was never marked for it is refused with
 * `NOTEBOOK_TOPIC_NOT_IN_VIEW`. This module only reads the dictionary so the tab can offer what
 * the administrator actually marked.
 */

/** ch. 12 printed p. 50: the four view columns of a notebook topic. */
export const NOTEBOOK_ENTITY_KINDS = ["eps", "project", "wbs", "activity"] as const;

export type NotebookEntityKind = (typeof NOTEBOOK_ENTITY_KINDS)[number];

/** ch. 14 printed p. 67: the tab's two columns, plus the storage stamps the row carries. */
export type NotebookNoteRecord = {
  noteId: string;
  entityKind: string;
  entityId: string;
  topicCode: string;
  body: string;
  author: string;
  createdAt: string;
  revision: number;
  updatedAt: string | null;
  updatedBy: string | null;
};

export type NotebookNoteInput = {
  entityKind: NotebookEntityKind | string;
  entityId: string;
  topicCode: string;
  body: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value;
}

function integerValue(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 1) throw new Error(code);
  return value;
}

function optionalText(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function notebookPath(context: ProjectContext, noteId?: string): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/administration/notebook/notes`;
  return noteId ? `${base}/${encodeURIComponent(noteId)}` : base;
}

export function isNotebookEntityKind(value: unknown): value is NotebookEntityKind {
  return typeof value === "string" && (NOTEBOOK_ENTITY_KINDS as readonly string[]).includes(value);
}

/**
 * ch. 12 printed p. 50: the topics an administrator marked for one view.
 *
 * `notebook_topic` is one dictionary for every view, so the tab's offer is the marking read back -
 * active entries whose column for this subject is ticked. An entry the administrator switched off
 * leaves the list with one unticked, because printed p. 50 gives them two different repairs in
 * Admin Categories; a stored row that keeps a departed topic is handled by the tab's own select,
 * which adds the row's code back so a save cannot silently retag it.
 *
 * This is an offer, never a decision. The service re-asks both questions on every write, so a
 * topic unticked between this read and the click is still refused with its own code.
 */
export function filterNotebookTopics(
  entries: readonly DictionaryEntry[],
  entityKind: NotebookEntityKind,
): DictionaryEntry[] {
  return entries.filter((entry) => entry.isActive && entry.attributes[entityKind] === true);
}

/** One stored row of the tab's grid. The server's DTO is flat, so no envelope is unwrapped. */
export function parseNotebookNote(value: unknown): NotebookNoteRecord {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_NOTEBOOK_RESPONSE");
  }
  const entityKind = requiredText(value.entity_kind, "INVALID_NOTEBOOK_RECORD");
  if (!isNotebookEntityKind(entityKind)) throw new Error("INVALID_NOTEBOOK_RECORD");
  return {
    noteId: requiredText(value.note_id, "INVALID_NOTEBOOK_RECORD"),
    entityKind,
    entityId: requiredText(value.entity_id, "INVALID_NOTEBOOK_RECORD"),
    topicCode: requiredText(value.topic_code, "INVALID_NOTEBOOK_RECORD"),
    body: requiredText(value.body, "INVALID_NOTEBOOK_RECORD"),
    author: requiredText(value.author, "INVALID_NOTEBOOK_RECORD"),
    createdAt: typeof value.created_at === "string" ? value.created_at : "",
    revision: integerValue(value.revision, "INVALID_NOTEBOOK_RECORD"),
    updatedAt: optionalText(value.updated_at),
    updatedBy: optionalText(value.updated_by),
  };
}

export function parseNotebookNotes(value: unknown): NotebookNoteRecord[] {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION || !Array.isArray(value.notes)) {
    throw new Error("INVALID_NOTEBOOK_RESPONSE");
  }
  return value.notes.map(parseNotebookNote);
}

export async function loadNotebookNotes(
  transport: ApiTransport,
  context: ProjectContext,
  subject: { entityKind: NotebookEntityKind | string; entityId: string },
): Promise<ApiResult<NotebookNoteRecord[]>> {
  if (!subject.entityId.trim()) return localError("INVALID_NOTEBOOK_SUBJECT");
  const params = new URLSearchParams({ entity_kind: subject.entityKind, entity_id: subject.entityId });
  const result = await transport.get<unknown>(`${notebookPath(context)}?${params.toString()}`, context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseNotebookNotes(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_NOTEBOOK_RESPONSE");
  }
}

export async function createNotebookNote(
  transport: ApiTransport,
  context: ProjectContext,
  input: NotebookNoteInput,
): Promise<ApiResult<NotebookNoteRecord>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    notebookPath(context),
    {
      entity_kind: input.entityKind,
      entity_id: input.entityId,
      topic_code: input.topicCode,
      body: input.body,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseNotebookNote(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_NOTEBOOK_RESPONSE");
  }
}

/** Modify one entry. `expectedRevision` is what makes two editors visible to each other. */
export async function modifyNotebookNote(
  transport: ApiTransport,
  context: ProjectContext,
  noteId: string,
  input: { topicCode: string; body: string; expectedRevision: number },
): Promise<ApiResult<NotebookNoteRecord>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    notebookPath(context, noteId),
    {
      topic_code: input.topicCode,
      body: input.body,
      expected_revision: input.expectedRevision,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseNotebookNote(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_NOTEBOOK_RESPONSE");
  }
}

export async function removeNotebookNote(
  transport: ApiTransport,
  context: ProjectContext,
  noteId: string,
  expectedRevision: number,
): Promise<ApiResult<{ noteId: string }>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    notebookPath(context, noteId),
    { expected_revision: expectedRevision },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.deleted !== true) {
    return localError("INVALID_NOTEBOOK_RESPONSE");
  }
  return { ok: true, data: { noteId: requiredText(result.data.note_id, "INVALID_NOTEBOOK_RESPONSE") } };
}
