import { REPORT_API_VERSION } from "./workspace-reports.js";
import { parseReportList } from "./workspace-reports.js";
import type { ApiTransport, ProjectContext } from "./client.js";
import type { ReportDefinition } from "./workspace-reports.js";

/**
 * Report Groups and Batch Reports (Help v26 p.16 Tools > Reports; the Report
 * Groups dialog p.34616+ and the Batch Reports dialog p.29445+ of pages.txt).
 *
 * Both dialogs talk to the stored `p6-report-api.v1` organization contract:
 * groups are a named outline (unlimited levels through parent_id) and batches
 * are an ordered list of register reports run as one unit. Nothing here derives
 * organization facts in the browser; every row is parsed from a server answer.
 */

export type ReportGroupRecord = {
  groupId: string;
  name: string;
  parentId: string | null;
  position: number;
  revision: number;
};

export type ReportBatchRecord = {
  batchId: string;
  name: string;
  reportIds: string[];
  revision: number;
};

export type ReportBatchMemberResult = {
  reportId: string;
  status: "stored" | "error";
  runId: string | null;
  rowCount: number | null;
  errorCode: string | null;
};

export type ReportBatchRunResult = {
  batchId: string;
  batchRevision: number;
  results: ReportBatchMemberResult[];
};

export type ReportGroupsDraft = {
  groupId: string;
  name: string;
  parentId: string;
  position: number;
  /** The group being renamed or re-parented; empty means the draft creates. */
  editing: string;
};

export type ReportGroupsDialogState = {
  groups: ReportGroupRecord[];
  draft: ReportGroupsDraft;
  busy: boolean;
  error: string | null;
  loaded: boolean;
};

export type ReportBatchesDraft = {
  batchId: string;
  name: string;
  reportIds: string[];
  /** The batch being edited; empty means the draft creates a new batch. */
  editing: string;
};

export type ReportBatchesDialogState = {
  batches: ReportBatchRecord[];
  /** The register definitions a batch may draw members from. */
  reports: ReportDefinition[];
  draft: ReportBatchesDraft;
  /** The per-member outcome of the last Run, or null before the first run. */
  results: ReportBatchRunResult | null;
  busy: boolean;
  error: string | null;
  loaded: boolean;
};

export type ReportGroupsAction =
  | "reload"
  | "create"
  | "update"
  | "delete"
  | "move-up"
  | "move-down"
  | "rename"
  | "cancel-edit";

export type ReportBatchesAction =
  | "reload"
  | "create"
  | "save"
  | "delete"
  | "run"
  | "member-add"
  | "member-remove"
  | "member-up"
  | "member-down"
  | "rename"
  | "cancel-edit";

const GROUP_ACTIONS: readonly ReportGroupsAction[] = [
  "reload",
  "create",
  "update",
  "delete",
  "move-up",
  "move-down",
  "rename",
  "cancel-edit",
];

const BATCH_ACTIONS: readonly ReportBatchesAction[] = [
  "reload",
  "create",
  "save",
  "delete",
  "run",
  "member-add",
  "member-remove",
  "member-up",
  "member-down",
  "rename",
  "cancel-edit",
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredText(value: unknown, error: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(error);
  return value;
}

export function readReportGroupsAction(value: unknown): ReportGroupsAction | null {
  return typeof value === "string" && (GROUP_ACTIONS as readonly string[]).includes(value)
    ? (value as ReportGroupsAction)
    : null;
}

export function readReportBatchesAction(value: unknown): ReportBatchesAction | null {
  return typeof value === "string" && (BATCH_ACTIONS as readonly string[]).includes(value)
    ? (value as ReportBatchesAction)
    : null;
}

function parseRevision(value: unknown): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1) {
    throw new Error("INVALID_REPORT_ORGANIZATION_RECORD");
  }
  return value;
}

export function parseReportGroup(value: unknown): ReportGroupRecord {
  if (!isRecord(value)) throw new Error("INVALID_REPORT_ORGANIZATION_RECORD");
  if (value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_RESPONSE");
  }
  return {
    groupId: requiredText(value.group_id, "INVALID_REPORT_ORGANIZATION_RECORD"),
    name: requiredText(value.name, "INVALID_REPORT_ORGANIZATION_RECORD"),
    parentId:
      value.parent_id === null || value.parent_id === undefined || value.parent_id === ""
        ? null
        : requiredText(value.parent_id, "INVALID_REPORT_ORGANIZATION_RECORD"),
    position: typeof value.position === "number" && Number.isInteger(value.position) && value.position >= 0
      ? value.position
      : (() => {
          throw new Error("INVALID_REPORT_ORGANIZATION_RECORD");
        })(),
    revision: parseRevision(value.revision),
  };
}

export function parseReportGroups(value: unknown): ReportGroupRecord[] {
  if (!isRecord(value)) throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  if (value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_RESPONSE");
  }
  if (!Array.isArray(value.groups)) throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  const groups = value.groups.map((entry) => parseReportGroup(entry));
  const ids = new Set(groups.map((item) => item.groupId));
  if (ids.size !== groups.length) throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  // A parent the server does not serve cannot be rendered as an outline row.
  for (const group of groups) {
    if (group.parentId !== null && !ids.has(group.parentId)) {
      throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
    }
  }
  return groups;
}

export function parseReportBatch(value: unknown): ReportBatchRecord {
  if (!isRecord(value)) throw new Error("INVALID_REPORT_ORGANIZATION_RECORD");
  if (value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_RESPONSE");
  }
  const reportIds = value.report_ids;
  if (
    !Array.isArray(reportIds) ||
    !reportIds.length ||
    reportIds.some((item) => typeof item !== "string" || !item)
  ) {
    throw new Error("INVALID_REPORT_ORGANIZATION_RECORD");
  }
  return {
    batchId: requiredText(value.batch_id, "INVALID_REPORT_ORGANIZATION_RECORD"),
    name: requiredText(value.name, "INVALID_REPORT_ORGANIZATION_RECORD"),
    reportIds: reportIds as string[],
    revision: parseRevision(value.revision),
  };
}

export function parseReportBatches(value: unknown): ReportBatchRecord[] {
  if (!isRecord(value)) throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  if (value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_RESPONSE");
  }
  if (!Array.isArray(value.batches)) throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  const batches = value.batches.map((entry) => parseReportBatch(entry));
  if (new Set(batches.map((item) => item.batchId)).size !== batches.length) {
    throw new Error("INVALID_REPORT_ORGANIZATION_LIST");
  }
  return batches;
}

export function parseReportBatchRun(value: unknown): ReportBatchRunResult {
  if (!isRecord(value)) throw new Error("INVALID_REPORT_BATCH_RUN");
  if (value.contract_version !== REPORT_API_VERSION) {
    throw new Error("INVALID_REPORT_RESPONSE");
  }
  if (!Array.isArray(value.results)) throw new Error("INVALID_REPORT_BATCH_RUN");
  const results = value.results.map((entry): ReportBatchMemberResult => {
    if (!isRecord(entry)) throw new Error("INVALID_REPORT_BATCH_RUN");
    const status = entry.status;
    if (status !== "stored" && status !== "error") throw new Error("INVALID_REPORT_BATCH_RUN");
    const runId = entry.run_id;
    const rowCount = entry.row_count;
    const errorCode = entry.error_code;
    if (status === "stored") {
      if (typeof runId !== "string" || !runId) throw new Error("INVALID_REPORT_BATCH_RUN");
      if (typeof rowCount !== "number" || !Number.isInteger(rowCount) || rowCount < 0) {
        throw new Error("INVALID_REPORT_BATCH_RUN");
      }
      return {
        reportId: requiredText(entry.report_id, "INVALID_REPORT_BATCH_RUN"),
        status,
        runId,
        rowCount,
        errorCode: null,
      };
    }
    if (typeof errorCode !== "string" || !errorCode) throw new Error("INVALID_REPORT_BATCH_RUN");
    return {
      reportId: requiredText(entry.report_id, "INVALID_REPORT_BATCH_RUN"),
      status,
      runId: null,
      rowCount: null,
      errorCode,
    };
  });
  return {
    batchId: requiredText(value.batch_id, "INVALID_REPORT_BATCH_RUN"),
    batchRevision: parseRevision(value.batch_revision),
    results,
  };
}

export function defaultReportGroupsDraft(): ReportGroupsDraft {
  return { groupId: "", name: "", parentId: "", position: 0, editing: "" };
}

export function defaultReportBatchesDraft(): ReportBatchesDraft {
  return { batchId: "", name: "", reportIds: [], editing: "" };
}

export function defaultReportGroupsState(): ReportGroupsDialogState {
  return { groups: [], draft: defaultReportGroupsDraft(), busy: false, error: null, loaded: false };
}

export function defaultReportBatchesState(): ReportBatchesDialogState {
  return {
    batches: [],
    reports: [],
    draft: defaultReportBatchesDraft(),
    results: null,
    busy: false,
    error: null,
    loaded: false,
  };
}

/**
 * The state a *read* of the group outline leaves behind - opening the window or pressing
 * Reload, the two moments the register is re-declared.
 *
 * `draft.editing` names the row the operator had double-clicked to rename (Help p.127: "To
 * change a report group name, double-click it") and `draft.name` is the text typed into that
 * inline editor. Both describe a visit that has ended: reopened on a read, the outline Help
 * documents is the register, never a half-typed rename aimed at a row this read may no longer
 * return. The rows themselves follow the other half of the rule - a failed read says what the
 * service answered and keeps the outline the operator could already see, so a transport blip
 * never empties a register. Same contract the code dictionaries ship (`dictionaryReadResult`).
 */
export function reportGroupsReadResult(
  previous: ReportGroupsDialogState,
  outcome: { ok: true; groups: readonly ReportGroupRecord[] } | { ok: false; error: string },
): ReportGroupsDialogState {
  const cleared = { ...previous, draft: defaultReportGroupsDraft(), busy: false };
  return outcome.ok
    ? { ...cleared, groups: [...outcome.groups], loaded: true, error: null }
    : { ...cleared, loaded: false, error: outcome.error };
}

/**
 * The state a *read* of the batch register leaves behind.
 *
 * `draft.editing` is the batch whose members were being rearranged and `results` is the
 * per-member outcome of one specific Run (the type comment says as much). Both are one-shot
 * facts about the action that produced them, so a read replaces them exactly as the outline
 * does; `batches` and `reports` follow the last-good rule.
 */
export function reportBatchesReadResult(
  previous: ReportBatchesDialogState,
  outcome:
    | { ok: true; batches: readonly ReportBatchRecord[]; reports: readonly ReportDefinition[] }
    | { ok: false; error: string },
): ReportBatchesDialogState {
  const cleared = { ...previous, draft: defaultReportBatchesDraft(), results: null, busy: false };
  return outcome.ok
    ? { ...cleared, batches: [...outcome.batches], reports: [...outcome.reports], loaded: true, error: null }
    : { ...cleared, loaded: false, error: outcome.error };
}

/**
 * Controls whose value the outline's own draft owns, for both report families.
 *
 * Help p.127 documents a group rename as a double-click on a row of the register ("To change a
 * report group name, double-click it") and p.27 words the batch rename the same way, so text typed
 * into these controls belongs to the visit that typed it - the same conclusion the two read
 * results above reach by replacing `draft` outright, and the reason `readReportGroupsForm` folds
 * the whole form back into the draft on every action so no re-render can lose a typed name through
 * the model. The DOM is therefore never the authority for these names, which is why the host that
 * mirrors DOM values across a re-render has to skip them: without the exemption the render that
 * follows a read re-draws the half-typed name from the element the read had just cleared, which is
 * exactly what the CB-37 witness measured on run 4 when a reopened Report Groups window still held
 * the abandoned rename.
 *
 * The hidden carry-overs (`reportGroupEditing`, `reportGroupId`, `reportBatchEditing`,
 * `reportBatchMembers`) and the two submit buttons are deliberately absent - the host never mirrors
 * a hidden or a button value, so they need no exemption.
 */
export const REPORT_ORGANIZATION_DRAFT_FIELDS: readonly string[] = [
  "reportGroupIdDraft",
  "reportGroupName",
  "reportGroupParent",
  "reportGroupPosition",
  "reportBatchId",
  "reportBatchName",
];

/**
 * The outline reads the whole form back on every action, so a typed name is
 * never lost by a re-render. The hidden `editing` field distinguishes an edit
 * of a stored group from a create; the parent select offers only stored ids
 * plus "no parent", and the position is a plain non-negative integer.
 */
export function readReportGroupsForm(form: FormData, previous: ReportGroupsDraft): ReportGroupsDraft {
  const editing = String(form.get("reportGroupEditing") ?? "");
  const parentIdValue = String(form.get("reportGroupParent") ?? "");
  const positionValue = String(form.get("reportGroupPosition") ?? "");
  const position = Number.parseInt(positionValue, 10);
  return {
    // The visible ID input carries what the user typed (create) or the stored
    // id while editing (readonly); the hidden field is the state carry-over
    // and only fills in when the visible input is absent.
    groupId: String(form.get("reportGroupIdDraft") ?? "").trim()
      || String(form.get("reportGroupId") ?? "").trim()
      || previous.groupId,
    name: String(form.get("reportGroupName") ?? ""),
    parentId: parentIdValue,
    position: Number.isInteger(position) && position >= 0 ? position : previous.position,
    editing: editing && editing !== previous.editing ? editing : previous.editing,
  };
}

export function readReportBatchesForm(form: FormData, previous: ReportBatchesDraft): ReportBatchesDraft {
  const editing = String(form.get("reportBatchEditing") ?? "");
  const members = String(form.get("reportBatchMembers") ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter((item, index, all) => item && all.indexOf(item) === index);
  return {
    batchId: String(form.get("reportBatchId") ?? "").trim() || previous.batchId,
    name: String(form.get("reportBatchName") ?? ""),
    reportIds: members.length || form.has("reportBatchMembers") ? members : previous.reportIds,
    editing: editing && editing !== previous.editing ? editing : previous.editing,
  };
}

/**
 * Help's outline renders children under their parent, unlimited levels deep.
 * The depth walk guards against a parent cycle by refusing to descend below a
 * group already on the path (the server refuses cycles, so this only bounds a
 * broken read-back).
 */
export function groupDepth(groups: ReportGroupRecord[], groupId: string): number {
  const byId = new Map(groups.map((item) => [item.groupId, item]));
  let depth = 0;
  let walker = byId.get(groupId) ?? null;
  const seen = new Set<string>([groupId]);
  while (walker?.parentId) {
    if (seen.has(walker.parentId)) return depth;
    seen.add(walker.parentId);
    walker = byId.get(walker.parentId) ?? null;
    depth += 1;
  }
  return depth;
}

/**
 * One arrow click, as stored writes. Sibling order is position then id, so
 * the plan has to change the pair's relative order through position alone:
 *
 * - distinct positions: the two rows swap positions and really change places;
 * - equal positions: a copy of the neighbour's position would tie and fall
 *   back to the id order (the arrow could do nothing), so the moved row is
 *   pushed one step past the neighbour;
 * - equal positions on zero, moving up: a negative position is not a stored
 *   value, so the neighbour is pushed below instead.
 *
 * A row at the end of its level has no neighbour and yields no write.
 */
export function planGroupMove(
  groups: ReportGroupRecord[],
  groupId: string,
  direction: "move-up" | "move-down",
): Array<{ row: ReportGroupRecord; position: number }> {
  const stored = groups.find((item) => item.groupId === groupId);
  if (!stored) return [];
  const siblings = groups
    .filter((item) => item.parentId === stored.parentId)
    .sort((a, b) => a.position - b.position || a.groupId.localeCompare(b.groupId));
  const index = siblings.findIndex((item) => item.groupId === groupId);
  const neighbour = direction === "move-up" ? siblings[index - 1] : siblings[index + 1];
  if (!neighbour) return [];
  if (stored.position !== neighbour.position) {
    return [
      { row: neighbour, position: stored.position },
      { row: stored, position: neighbour.position },
    ];
  }
  if (direction === "move-down" || neighbour.position > 0) {
    return [{ row: stored, position: neighbour.position + (direction === "move-down" ? 1 : -1) }];
  }
  return [{ row: neighbour, position: stored.position + 1 }];
}

/** Outline order: parents before children, siblings by position then id. */
export function sortedGroupsForRender(groups: ReportGroupRecord[]): ReportGroupRecord[] {
  const byId = new Map(groups.map((item) => [item.groupId, item]));
  const childrenOf = (parentId: string | null) =>
    groups
      .filter((item) => item.parentId === parentId)
      .sort((a, b) => a.position - b.position || a.groupId.localeCompare(b.groupId));
  const ordered: ReportGroupRecord[] = [];
  const visit = (parentId: string | null) => {
    for (const group of childrenOf(parentId)) {
      if (ordered.some((item) => item.groupId === group.groupId)) continue;
      ordered.push(group);
      visit(group.groupId);
    }
  };
  visit(null);
  // Any group orphaned by a cycle still stays visible after the sound rows.
  for (const group of groups) {
    if (!ordered.includes(group) && !byId.get(group.groupId)?.parentId) ordered.push(group);
  }
  for (const group of groups) {
    if (!ordered.some((item) => item.groupId === group.groupId)) ordered.push(group);
  }
  return ordered;
}

// -- transport ---------------------------------------------------------------

function organizationError(error: unknown): string {
  return error instanceof Error ? error.message : "INVALID_REPORT_ORGANIZATION_RESPONSE";
}

export async function loadReportGroups(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<{ ok: true; groups: ReportGroupRecord[] } | { ok: false; error: string }> {
  const result = await transport.get<unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/groups`,
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, groups: parseReportGroups(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

export async function createReportGroup(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ReportGroupsDraft,
): Promise<{ ok: true; group: ReportGroupRecord } | { ok: false; error: string }> {
  if (!transport.post) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.post<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/groups`,
    {
      group_id: draft.groupId,
      name: draft.name,
      parent_id: draft.parentId || null,
      position: draft.position,
      idempotency_key: `report-group-${draft.groupId}-${Date.now()}`,
    },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, group: parseReportGroup(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

export async function updateReportGroup(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ReportGroupsDraft,
  expectedRevision: number,
): Promise<{ ok: true; group: ReportGroupRecord } | { ok: false; error: string }> {
  if (!transport.patch) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.patch<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/groups/${encodeURIComponent(draft.groupId)}`,
    {
      name: draft.name,
      parent_id: draft.parentId || null,
      position: draft.position,
      expected_revision: expectedRevision,
    },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, group: parseReportGroup(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

export async function deleteReportGroup(
  transport: ApiTransport,
  context: ProjectContext,
  groupId: string,
  expectedRevision: number,
): Promise<{ ok: true } | { ok: false; error: string }> {
  if (!transport.delete) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/groups/${encodeURIComponent(groupId)}`,
    { expected_revision: expectedRevision },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  return { ok: true };
}

export async function loadReportBatchModel(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<
  { ok: true; batches: ReportBatchRecord[]; reports: ReportDefinition[] } | { ok: false; error: string }
> {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/reports`;
  const [list, batches] = await Promise.all([
    transport.get<unknown>(base, context),
    transport.get<unknown>(`${base}/batches`, context),
  ]);
  if (!list.ok) return { ok: false, error: list.error.code };
  if (!batches.ok) return { ok: false, error: batches.error.code };
  try {
    return {
      ok: true,
      batches: parseReportBatches(batches.data),
      reports: parseReportList(list.data).reports,
    };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

function batchPayload(draft: ReportBatchesDraft): Record<string, unknown> {
  return { batch_id: draft.batchId, name: draft.name, report_ids: draft.reportIds };
}

export async function createReportBatch(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ReportBatchesDraft,
): Promise<{ ok: true; batch: ReportBatchRecord } | { ok: false; error: string }> {
  if (!transport.post) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.post<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/batches`,
    { ...batchPayload(draft), idempotency_key: `report-batch-${draft.batchId}-${Date.now()}` },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, batch: parseReportBatch(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

export async function updateReportBatch(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ReportBatchesDraft,
  expectedRevision: number,
): Promise<{ ok: true; batch: ReportBatchRecord } | { ok: false; error: string }> {
  if (!transport.patch) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.patch<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/batches/${encodeURIComponent(draft.batchId)}`,
    { ...batchPayload(draft), expected_revision: expectedRevision },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, batch: parseReportBatch(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}

export async function deleteReportBatch(
  transport: ApiTransport,
  context: ProjectContext,
  batchId: string,
  expectedRevision: number,
): Promise<{ ok: true } | { ok: false; error: string }> {
  if (!transport.delete) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/batches/${encodeURIComponent(batchId)}`,
    { expected_revision: expectedRevision },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  return { ok: true };
}

export async function runReportBatch(
  transport: ApiTransport,
  context: ProjectContext,
  batchId: string,
): Promise<{ ok: true; run: ReportBatchRunResult } | { ok: false; error: string }> {
  if (!transport.post) return { ok: false, error: "TRANSPORT_UNAVAILABLE" };
  const result = await transport.post<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/reports/batches/${encodeURIComponent(batchId)}/run`,
    {},
    context,
  );
  if (!result.ok) return { ok: false, error: result.error.code };
  try {
    return { ok: true, run: parseReportBatchRun(result.data) };
  } catch (error) {
    return { ok: false, error: organizationError(error) };
  }
}
