/**
 * Client for the per-relationship "Calendar for scheduling Relationship Lag".
 *
 * Help G57535-02's Schedule Options dialog names four ways to calculate lag
 * (engineering pages.txt:32043-32048): the successor activity's calendar, the
 * predecessor activity's calendar, the 24 Hour Calendar, or the Project Default
 * Calendar. The platform has long stored those four values for the whole project;
 * SCH-003 adds the per-relationship override the calculation core already reads,
 * so this client addresses the relationship's own sub-route rather than the
 * project-wide field.
 *
 * The module keeps the two rules the boundary enforces, because offering a
 * selection the route refuses wastes a round trip and leaves the panel showing a
 * choice that was never stored:
 *
 * - the 24 Hour and Project Default policies are fixed calendars, so they carry no
 *   calendar reference (server: `RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION`);
 * - an override row is revision-guarded, so a write reads the row first and names
 *   the revision it saw (server: `RELATIONSHIP_LAG_STALE_REVISION` on 409).
 */

import type { ApiTransport, ProjectContext } from "./client.js";

export const RELATIONSHIP_LAG_API_VERSION = "p6-relationship-lag-api.v1";

export type RelationshipLagOption =
  | "SUCCESSOR_ACTIVITY_CALENDAR"
  | "PREDECESSOR_ACTIVITY_CALENDAR"
  | "24_HOUR_CALENDAR"
  | "PROJECT_DEFAULT_CALENDAR";

/** Help's own four answers, in the dialog's order. */
export const RELATIONSHIP_LAG_OPTIONS: readonly RelationshipLagOption[] = [
  "SUCCESSOR_ACTIVITY_CALENDAR",
  "PREDECESSOR_ACTIVITY_CALENDAR",
  "24_HOUR_CALENDAR",
  "PROJECT_DEFAULT_CALENDAR",
];

/**
 * The two policies that name a fixed calendar rather than a chosen one, so the
 * reference fields must stay empty. `LAG_CALENDAR_FIXED_REFERENCE_OPTIONS` is the
 * server's constant of the same name.
 */
export const RELATIONSHIP_LAG_FIXED_OPTIONS: readonly RelationshipLagOption[] = [
  "24_HOUR_CALENDAR",
  "PROJECT_DEFAULT_CALENDAR",
];

/** Copy for the select, keyed by the value so the option list cannot drift. */
export const RELATIONSHIP_LAG_LABELS: Record<RelationshipLagOption, { en: string; fa: string }> = {
  SUCCESSOR_ACTIVITY_CALENDAR: { en: "Successor activity calendar", fa: "تقویم فعالیت پس‌نیاز" },
  PREDECESSOR_ACTIVITY_CALENDAR: { en: "Predecessor activity calendar", fa: "تقویم فعالیت پیش‌نیاز" },
  "24_HOUR_CALENDAR": { en: "24 Hour Calendar (continuous)", fa: "تقویم ۲۴ ساعته (مداوم)" },
  PROJECT_DEFAULT_CALENDAR: { en: "Project Default Calendar", fa: "تقویم پیش‌فرض پروژه" },
};

/** A stored override, as the sub-route returns it. */
export type RelationshipLagAssignment = {
  relationshipId: string;
  option: RelationshipLagOption;
  calendarId: string | null;
  calendarVersion: string | null;
  recordRevision: number;
};

/** What the row's editor submits: blank strings mean "not filled in". */
export type RelationshipLagDraft = {
  option: string;
  calendarId: string;
  calendarVersion: string;
};

/** The sentinel that stores no override, so the project-wide option answers again. */
export const RELATIONSHIP_LAG_FOLLOW_PROJECT = "";

export type RelationshipLagRequest = {
  option: RelationshipLagOption;
  calendarId: string | null;
  calendarVersion: string | null;
  expectedRevision: number | null;
};

export type RelationshipLagFailure = { code: string };

/** Refuse locally what the route would refuse, before the network is touched. */
export function validateRelationshipLagDraft(
  draft: RelationshipLagDraft,
): { ok: true; request: RelationshipLagRequest } | { ok: false; code: string } {
  const option = draft.option.trim().toUpperCase();
  if (!option) return { ok: false, code: "RELATIONSHIP_LAG_OPTION_REQUIRED" };
  if (!(RELATIONSHIP_LAG_OPTIONS as readonly string[]).includes(option)) {
    return { ok: false, code: `RELATIONSHIP_LAG_UNKNOWN_OPTION:${draft.option.trim()}` };
  }
  const calendarId = draft.calendarId.trim() || null;
  const calendarVersion = draft.calendarVersion.trim() || null;
  const fixed = (RELATIONSHIP_LAG_FIXED_OPTIONS as readonly string[]).includes(option);
  if (fixed && (calendarId !== null || calendarVersion !== null)) {
    return { ok: false, code: `RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:${option}` };
  }
  if ((calendarId === null) !== (calendarVersion === null)) {
    return { ok: false, code: "RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE" };
  }
  return {
    ok: true,
    request: {
      option: option as RelationshipLagOption,
      calendarId,
      calendarVersion,
      expectedRevision: null,
    },
  };
}

/** The sub-route, with both identifiers escaped so an id cannot escape its segment. */
export function relationshipLagPath(projectId: string, relationshipId: string): string {
  return (
    `/api/projects/${encodeURIComponent(projectId)}/p6/relationships/` +
    `${encodeURIComponent(relationshipId)}/lag-calendar`
  );
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

/**
 * Read one assignment row out of a payload.
 *
 * The shape is pinned rather than trusted: an option outside Help's four words is
 * treated as no override, because the panel has no label to show for it and a
 * silent "unknown" select would offer a write the server refuses.
 */
function parseLagRow(value: unknown): RelationshipLagAssignment | null {
  if (typeof value !== "object" || value === null) return null;
  const row = value as Record<string, unknown>;
  const option = text(row.option);
  if (option === null || !(RELATIONSHIP_LAG_OPTIONS as readonly string[]).includes(option)) {
    return null;
  }
  const revision = Number(row.record_revision);
  return {
    relationshipId: text(row.relationship_id) ?? "",
    option: option as RelationshipLagOption,
    calendarId: text(row.calendar_id),
    calendarVersion: text(row.calendar_version),
    recordRevision: Number.isSafeInteger(revision) && revision > 0 ? revision : 0,
  };
}

/** The GET envelope: `{ relationship_id, assignment: <dto | null> }`. */
export function parseRelationshipLag(payload: unknown): RelationshipLagAssignment | null {
  if (typeof payload !== "object" || payload === null) return null;
  const envelope = payload as { assignment?: unknown };
  if (typeof envelope.assignment !== "object" || envelope.assignment === null) return null;
  return parseLagRow((envelope.assignment as { assignment?: unknown }).assignment);
}

/** The POST DTO: `{ kind, scope, assignment: <row> }`. */
export function parseRelationshipLagDto(payload: unknown): RelationshipLagAssignment | null {
  if (typeof payload !== "object" || payload === null) return null;
  return parseLagRow((payload as { assignment?: unknown }).assignment);
}

export type RelationshipLagWriteResult =
  | { ok: true; assignment: RelationshipLagAssignment | null }
  | { ok: false; code: string };

async function readAssignment(
  transport: ApiTransport,
  projectId: string,
  relationshipId: string,
  context: ProjectContext,
): Promise<RelationshipLagAssignment | null> {
  const result = await transport.get<unknown>(
    relationshipLagPath(projectId, relationshipId),
    context,
  );
  if (!result.ok) return null;
  return parseRelationshipLag(result.data);
}

/**
 * Store the draft, naming the revision the row already carries.
 *
 * A missing row is created with no `expected_revision`; an existing one must be
 * written under the revision this call just read, so a concurrent edit surfaces as
 * `RELATIONSHIP_LAG_STALE_REVISION` instead of being overwritten.
 */
export async function saveRelationshipLag(
  transport: ApiTransport,
  projectId: string,
  relationshipId: string,
  draft: RelationshipLagDraft,
  context: ProjectContext,
): Promise<RelationshipLagWriteResult> {
  const validated = validateRelationshipLagDraft(draft);
  if (!validated.ok) return { ok: false, code: validated.code };
  const current = await readAssignment(transport, projectId, relationshipId, context);
  const body: Record<string, unknown> = {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: validated.request.option,
  };
  if (validated.request.calendarId !== null) body.calendar_id = validated.request.calendarId;
  if (validated.request.calendarVersion !== null) {
    body.calendar_version = validated.request.calendarVersion;
  }
  if (current !== null && current.recordRevision > 0) {
    body.expected_revision = current.recordRevision;
  }
  const response = await transport.post<Record<string, unknown>, unknown>(
    relationshipLagPath(projectId, relationshipId),
    body,
    context,
  );
  if (!response.ok) return { ok: false, code: response.error.code };
  const stored = parseRelationshipLagDto(response.data);
  return { ok: true, assignment: stored };
}

/**
 * Remove the override so the project-wide option decides this relationship again.
 *
 * Clearing a relationship that has no override is not a failure worth a request:
 * the route would answer `deleted: false`, so the client reports the same thing
 * without spending a write.
 */
export async function clearRelationshipLag(
  transport: ApiTransport,
  projectId: string,
  relationshipId: string,
  context: ProjectContext,
): Promise<RelationshipLagWriteResult> {
  if (!transport.delete) return { ok: false, code: "DELETE_TRANSPORT_UNAVAILABLE" };
  const current = await readAssignment(transport, projectId, relationshipId, context);
  if (current === null) return { ok: false, code: "RELATIONSHIP_LAG_NO_OVERRIDE" };
  const response = await transport.delete<{ expected_revision: number }, unknown>(
    relationshipLagPath(projectId, relationshipId),
    { expected_revision: current.recordRevision },
    context,
  );
  if (!response.ok) return { ok: false, code: response.error.code };
  const receipt = response.data as { deleted?: unknown };
  if (receipt?.deleted !== true) return { ok: false, code: "RELATIONSHIP_LAG_NOT_DELETED" };
  return { ok: true, assignment: null };
}

/**
 * Refusal copy for the row's notice line.
 *
 * Only the codes the sub-route can answer are named here; anything else falls back
 * to the shared relationship-failure copy so a new server code never renders as a
 * blank paragraph.
 */
export function relationshipLagCopy(code: string): { en: string; fa: string } {
  if (code === "RELATIONSHIP_LAG_STALE_REVISION") {
    return {
      en: "The lag calendar changed in another session. Reopen the row and try again.",
      fa: "تقویم وقفه در نشست دیگری تغییر کرده است. ردیف را دوباره باز کنید.",
    };
  }
  if (code === "RELATIONSHIP_LAG_MODE_UNSUPPORTED") {
    return {
      en: "This project schedules in working time, where Help gives lag one calendar for every relationship.",
      fa: "این پروژه بر پایهٔ زمان کاری زمان‌بندی می‌شود؛ در آن حالت وقفه برای همهٔ روابط یک تقویم دارد.",
    };
  }
  if (code === "RELATIONSHIP_LAG_AMBIGUOUS_PAIR") {
    return {
      en: "Two relationships join the same pair of activities, so the override cannot say which one to change.",
      fa: "دو رابطه یک جفت فعالیت را به هم وصل می‌کنند، بنابراین مشخص نیست کدام تغییر کند.",
    };
  }
  if (code === "RELATIONSHIP_LAG_NO_OVERRIDE") {
    return {
      en: "This relationship has no override; the project option already decides its lag calendar.",
      fa: "این رابطه جایگزینی ندارد؛ گزینهٔ کل پروژه تقویم وقفه‌اش را تعیین می‌کند.",
    };
  }
  if (
    code.startsWith("RELATIONSHIP_LAG_CALENDAR_NOT_FOUND") ||
    code.startsWith("RELATIONSHIP_LAG_CALENDAR_SNAPSHOT_NOT_FOUND")
  ) {
    return {
      en: "That calendar version is not published, so the lag could not be calculated against it.",
      fa: "این نسخهٔ تقویم منتشر نشده است، بنابراین وقفه بر پایهٔ آن محاسبه نمی‌شود.",
    };
  }
  if (code.startsWith("RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION")) {
    return {
      en: "The 24 Hour and Project Default calendars are fixed, so they take no calendar selection.",
      fa: "تقویم ۲۴ ساعته و تقویم پیش‌فرض پروژه ثابت‌اند و انتخاب تقویم نمی‌پذیرند.",
    };
  }
  if (code === "RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND") {
    return {
      en: "The relationship was deleted. Reload the Logic panel and try again.",
      fa: "رابطه حذف شده است. پنل منطق را دوباره بارگذاری کنید.",
    };
  }
  return {
    en: "The lag calendar could not be saved.",
    fa: "تقویم وقفه ذخیره نشد.",
  };
}

/** The submit body, without the fields the route does not take. */
export function relationshipLagPayload(request: RelationshipLagRequest): Record<string, unknown> {
  const body: Record<string, unknown> = {
    contract_version: RELATIONSHIP_LAG_API_VERSION,
    option: request.option,
  };
  if (request.calendarId !== null) body.calendar_id = request.calendarId;
  if (request.calendarVersion !== null) body.calendar_version = request.calendarVersion;
  if (request.expectedRevision !== null) body.expected_revision = request.expectedRevision;
  return body;
}

/** The register sub-route: every override of the project in one read. */
export function relationshipLagRegisterPath(projectId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/p6/relationships/lag-calendar`;
}

export type RelationshipLagRegister = ReadonlyMap<string, RelationshipLagAssignment>;

/**
 * Read `{ assignments: <dto>[] }`.
 *
 * A row the client cannot name, or whose option is not one of Help's four, is
 * dropped rather than guessed at: the panel then shows the project-wide answer for
 * that relationship, which is what an unreadable row cannot override anyway.
 */
export function parseRelationshipLagRegister(payload: unknown): RelationshipLagRegister {
  const register = new Map<string, RelationshipLagAssignment>();
  if (typeof payload !== "object" || payload === null) return register;
  const rows = (payload as { assignments?: unknown }).assignments;
  if (!Array.isArray(rows)) return register;
  for (const entry of rows) {
    const assignment = parseRelationshipLagDto(entry);
    if (assignment === null || !assignment.relationshipId) continue;
    register.set(assignment.relationshipId, assignment);
  }
  return register;
}

/** An unreadable register is empty, never an error the Logic panel cannot render. */
export async function loadRelationshipLagRegister(
  transport: ApiTransport,
  projectId: string,
  context: ProjectContext,
): Promise<RelationshipLagRegister> {
  const result = await transport.get<unknown>(relationshipLagRegisterPath(projectId), context);
  return result.ok ? parseRelationshipLagRegister(result.data) : new Map();
}

/** The relationship fields the Logic panel needs; the ids are the register's keys. */
export type RelationshipLagRow = {
  id: string;
  lagCalendarOption?: string | null;
  lagCalendarId?: string | null;
  lagCalendarVersion?: string | null;
};

/**
 * Stamp the register onto the rows the read model returned.
 *
 * Rows with no override are written as an explicit null rather than left undefined:
 * a re-render after a clear has to show the cleared state, not the row's previous
 * value carried over from the last stamp.
 */
export function applyRelationshipLagRegister<Row extends RelationshipLagRow>(
  rows: readonly Row[],
  register: RelationshipLagRegister,
): Row[] {
  return rows.map((row) => {
    const assignment = register.get(row.id) ?? null;
    return Object.freeze({
      ...row,
      lagCalendarOption: assignment?.option ?? null,
      lagCalendarId: assignment?.calendarId ?? null,
      lagCalendarVersion: assignment?.calendarVersion ?? null,
    });
  });
}
