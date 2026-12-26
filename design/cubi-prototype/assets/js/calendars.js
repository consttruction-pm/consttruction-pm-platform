/* ==========================================================================
   CUBI prototype — calendars (Help v26 G57535-02, Chapter 3 "Defining
   Calendars", p.159–170, and Chapter 3 "Defining Resources and Roles",
   p.173–174 for resource calendars)
   --------------------------------------------------------------------------
   Pure model + working-date math, no DOM and no state mutation. Help puts the
   three scopes on one window — "Choose Enterprise, Calendars, then choose
   Project" (p.161), "...then choose Global" (p.164), resource calendars
   (p.166–169) — and gives each calendar:
     · a standard workweek: which weekdays are working days (p.162);
     · default hours per day, and hours per week/month as the conversion factor
       for durations entered in units other than hours (p.160);
     · dated exceptions, edited through "Detailed work hours/day" (p.162);
     · "Holidays and Exceptions from Global Calendar", which inherits the dated
       exceptions of one global calendar without taking its workweek (p.162);
     · a Default flag, "the default global calendar for activities and
       resources" (p.165).
   Deleting offers to keep the record or to "move its assignments to a calendar
   you select" (p.163, p.165, p.169), so assignment counting lives here too.
   `calendarBook()` is what cpm.js asks for the working-day rule of the calendar
   assigned to an activity, so Duration / Start / Finish follow the assignment.
   Writes happen in app.js behind the session write contract (D-42): a reload
   returns the shipped calendars.
   ========================================================================== */

export const DAY_MS = 86400000;
export const toTs = (s) => Date.parse(`${s}T00:00:00Z`);
export const toIso = (t) => new Date(t).toISOString().slice(0, 10);
export const addDays = (iso, n) => toIso(toTs(iso) + n * DAY_MS);
export const weekdayOf = (iso) => new Date(toTs(iso)).getUTCDay();

export const CAL_SCOPES = ["global", "project", "resource"];
export const EX_TYPES = ["nonwork", "work", "custom"];

/* The shipped prototype rule, used when a calendar is missing: Mon–Fri. */
const fallbackWork = (iso) => { const d = weekdayOf(iso); return d !== 0 && d !== 6; };
const FALLBACK_HOURS = 8;

/** Own exceptions first (they win), then the exceptions of the inherited base. */
function exceptionList(cal, byId, seen = new Set()) {
  if (!cal || seen.has(cal.id)) return [];
  seen.add(cal.id);
  const own = (cal.exceptions || []).map((ex) => ({ ...ex, from: ex.from || ex.date, to: ex.to || ex.date, inherited: false }));
  const base = cal.base && byId.has(cal.base) ? exceptionList(byId.get(cal.base), byId, seen) : [];
  return [...base.map((ex) => ({ ...ex, inherited: true })), ...own];
}

function exceptionOn(cal, iso, byId) {
  for (const ex of exceptionList(cal, byId)) {
    if (ex.from && ex.to && toTs(iso) >= toTs(ex.from) && toTs(iso) <= toTs(ex.to)) return ex;
  }
  return null;
}

export function exceptionIdOf(cal) {
  const used = new Set((cal.exceptions || []).map((x) => x.id));
  let n = 1;
  while (used.has(`X${n}`)) n += 1;
  return `X${n}`;
}

/** Work status and hours for one date: exception wins, then the weekly workweek. */
export function dayState(cal, iso, byId) {
  if (!cal) return { work: fallbackWork(iso), hours: FALLBACK_HOURS, source: "default", type: fallbackWork(iso) ? "work" : "nonwork" };
  const ex = exceptionOn(cal, iso, byId);
  const weekly = Array.isArray(cal.workweek) ? Boolean(cal.workweek[weekdayOf(iso)]) : true;
  const perDay = Number.isFinite(Number(cal.hoursPerDay)) ? Number(cal.hoursPerDay) : FALLBACK_HOURS;
  if (ex) {
    if (ex.type === "nonwork") return { work: false, hours: 0, source: "exception", type: "nonwork", exception: ex };
    if (ex.type === "custom") return { work: Number(ex.hours) > 0, hours: Number(ex.hours) || 0, source: "exception", type: "custom", exception: ex };
    return { work: true, hours: Number(ex.hours ?? perDay), source: "exception", type: "work", exception: ex };
  }
  return { work: weekly, hours: weekly ? perDay : 0, source: "workweek", type: weekly ? "work" : "nonwork" };
}
const monthBounds = (iso) => {
  const d = new Date(toTs(iso));
  return [toIso(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1)), toIso(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0))];
};
/** Monday-first index of a date, i.e. its column in the month grid. */
export const weekColumn = (iso) => (weekdayOf(iso) + 6) % 7;
export const weekStart = (iso) => addDays(iso, -weekColumn(iso));
/* The demo's working-week anchor: the Data Date shipped in data.js. */
export const DEMO_ANCHOR = "2026-11-20";
const fallbackCal = () => ({ id: null, scope: "project", workweek: [false, true, true, true, true, true, false], hoursPerDay: FALLBACK_HOURS, exceptions: [] });

export const isWorkDay = (cal, iso, byId) => dayState(cal, iso, byId).work;

/** First working date on or after iso (dir −1: on or before). Guarded so an
    all-nonwork calendar cannot spin. */
export function edgeWorkDay(cal, iso, byId, dir = 1) {
  if (!cal) return fallbackWork(iso) ? iso : addDays(iso, dir);
  let d = iso;
  let guard = 0;
  while (!isWorkDay(cal, d, byId) && guard < 400) { d = addDays(d, dir); guard += 1; }
  return isWorkDay(cal, d, byId) ? d : null;
}

/** n working days from iso, inclusive of the start date's week (n may be negative). */
export function addWorkDays(cal, iso, n, byId) {
  const start = edgeWorkDay(cal, iso, byId, n < 0 ? -1 : 1);
  if (!start) return null;
  if (!n) return start;
  const dir = n < 0 ? -1 : 1;
  let d = start;
  let left = Math.abs(n);
  let guard = 0;
  while (left > 0 && guard < 20000) {
    d = addDays(d, dir);
    if (isWorkDay(cal, d, byId)) left -= 1;
    guard += 1;
  }
  return left ? null : d;
}

/** Finish of a duration-inclusive activity: 0 duration is a milestone. */
export function finishFor(cal, start, duration, byId) {
  const first = edgeWorkDay(cal, start, byId, 1);
  if (!first) return null;
  const d = Math.max(0, Math.trunc(Number(duration) || 0));
  return d ? addWorkDays(cal, first, d - 1, byId) : first;
}

/** Signed working days from a to b; 0 when the two dates are the same day. */
export function workdaysBetween(cal, a, b, byId) {
  if (toTs(b) === toTs(a)) return 0;
  const up = toTs(b) > toTs(a);
  let d = a;
  let n = 0;
  let guard = 0;
  while (toTs(d) !== toTs(b) && guard < 20000) {
    d = addDays(d, up ? 1 : -1);
    if (isWorkDay(cal, d, byId)) n += 1;
    guard += 1;
  }
  return up ? n : -n;
}

/** Working days and hours actually available in a closed date range. */
export function hoursIn(cal, from, to, byId) {
  let days = 0;
  let hours = 0;
  let d = from;
  let guard = 0;
  while (toTs(d) <= toTs(to) && guard < 4000) {
    const st = dayState(cal, d, byId);
    if (st.work) { days += 1; hours += st.hours; }
    d = addDays(d, 1);
    guard += 1;
  }
  return { days, hours };
}

/** Help p.160: the default hours per time period are the conversion factor for
    durations that are not entered in hours. Day is the calendar's own figure;
    week and month are counted on the real dates so exceptions show up. */
export function hoursPer(cal, byId, unit, anchor) {
  const ref = anchor || DEMO_ANCHOR;
  if (!cal) {
    if (unit === "day") return { day: FALLBACK_HOURS };
    if (unit === "week") return hoursIn(fallbackCal(), weekStart(ref), addDays(weekStart(ref), 6), byId);
    const [m0, m1] = monthBounds(ref);
    return hoursIn(fallbackCal(), m0, m1, byId);
  }
  if (unit === "day") return { day: Number(cal.hoursPerDay) || 0 };
  if (unit === "week") { const s = weekStart(ref); return hoursIn(cal, s, addDays(s, 6), byId); }
  const [m0, m1] = monthBounds(ref);
  return hoursIn(cal, m0, m1, byId);
}

/** One calendar against the current session list. */
export function calendarBook(list, acts, res) {
  const byId = new Map((list || []).map((c) => [c.id, c]));
  const resList = res || [];
  const of = (ref) => (ref && typeof ref === "object" ? ref : byId.get(ref) || null);
  const scoped = (scope) => (list || []).filter((c) => c.scope === scope);
  const defaultCal = (scope) => scoped(scope).find((c) => c.default) || scoped(scope)[0] || null;
  const forActivity = (a) => of(a?.calendar) || defaultCal("project") || defaultCal("global");

  /* The view handed to cpm.js: the same helpers, closed over one calendar. */
  const view = (ref) => {
    const cal = of(ref);
    return {
      id: cal ? cal.id : null,
      name: cal ? cal.name : null,
      isWork: (iso) => (cal ? isWorkDay(cal, iso, byId) : fallbackWork(iso)),
      hours: (iso) => dayState(cal, iso, byId).hours,
      edge: (iso, dir = 1) => edgeWorkDay(cal, iso, byId, dir),
      add: (iso, n) => addWorkDays(cal, iso, n, byId),
      finish: (start, duration) => finishFor(cal, start, duration, byId),
      between: (a, b) => workdaysBetween(cal, a, b, byId),
    };
  };

  const assignmentsOf = (ref) => {
    const cal = of(ref);
    if (!cal) return [];
    return (acts || []).filter((a) => (a.calendar || null) === cal.id || (!a.calendar && (defaultCal("project") || {}).id === cal.id));
  };

  /** p.166–169 — resources that name this calendar in their own Calendar field. Resources with no
      field set are scheduled on the project calendar, so they are not counted as an assignment here;
      `assignmentsOf` stays activity-only because `reschedule()` works out finishes from it. */
  const assignedResources = (ref) => resList.filter((r) => (r.calendar || null) === ref);

  const wouldDelete = (ref) => ({ keep: assignmentsOf(ref).map((a) => a.id), resources: assignedResources(ref).map((r) => r.id) });

  const validate = (cal, { id = null } = {}) => {
    if (!cal || !String(cal.name?.en || "").trim()) return { ok: false, error: "name" };
    if (!Number.isFinite(Number(cal.hoursPerDay)) || Number(cal.hoursPerDay) < 0 || Number(cal.hoursPerDay) > 24) return { ok: false, error: "hours" };
    if (cal.base && (!byId.has(cal.base) || byId.get(cal.base).scope !== "global" || cal.base === id)) return { ok: false, error: "base" };
    if ((list || []).some((c) => c.id !== id && c.scope === cal.scope && String(c.name?.en).trim().toLowerCase() === String(cal.name.en).trim().toLowerCase())) return { ok: false, error: "duplicate" };
    if (Array.isArray(cal.workweek) && !cal.workweek.some(Boolean) && !(cal.exceptions || []).some((x) => x.type === "work" || x.type === "custom")) return { ok: false, error: "noworkday" };
    return { ok: true, error: null };
  };

  const nextId = (scope) => {
    const prefix = `CAL-${scope[0].toUpperCase()}-`;
    let n = 1;
    while ((list || []).some((c) => c.id === `${prefix}${n}`)) n += 1;
    return `${prefix}${n}`;
  };

  /** The schedule impact Help describes when a calendar changes: recompute the
      finish of every activity that uses it. Returns the rows whose dates moved. */
  const reschedule = (ref, { durField = "duration", startField = "start" } = {}) => {
    const cal = of(ref);
    if (!cal) return [];
    const moved = [];
    for (const a of assignmentsOf(cal)) {
      const next = finishFor(cal, a[startField], a[durField], byId);
      if (next && next !== a.finish) moved.push({ id: a.id, from: a.finish, to: next });
    }
    return moved;
  };

  return {
    list: list || [], byId, of, scoped, defaultCal, forActivity, view,
    calFor: (a) => view(forActivity(a)),
    projectCal: () => view(defaultCal("project") || defaultCal("global")),
    isWork: (ref, iso) => isWorkDay(of(ref), iso, byId),
    dayState: (ref, iso) => dayState(of(ref), iso, byId),
    exceptions: (ref) => (of(ref) ? exceptionList(of(ref), byId) : []),
    addWork: (ref, iso, n) => addWorkDays(of(ref), iso, n, byId),
    edge: (ref, iso, dir) => edgeWorkDay(of(ref), iso, byId, dir),
    finish: (ref, start, duration) => finishFor(of(ref), start, duration, byId),
    between: (ref, a, b) => workdaysBetween(of(ref), a, b, byId),
    hoursIn: (ref, a, b) => hoursIn(of(ref), a, b, byId),
    hoursPer: (ref, unit, anchor) => hoursPer(of(ref), byId, unit, anchor),
    assignmentsOf, assignedResources, wouldDelete, validate, nextId, reschedule,
  };
}
