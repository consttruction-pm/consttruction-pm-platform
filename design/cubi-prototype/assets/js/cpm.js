/* ==========================================================================
   CUBI prototype — deterministic CPM (critical-path) calculation
   --------------------------------------------------------------------------
   Pure functions: no DOM, no state. The Engineering workspace uses this to
   answer two questions from the link table alone:
     · what does the logic allow (earliest/latest start and finish, total float)?
     · does the stored schedule contradict that logic?
   Calendars: the project runs a 5-day workweek; a relationship may carry its
   own lag calendar ("project" = working days, "24h" = calendar days), which is
   what Help p.296 describes for relationship lag.
   Durations are inclusive working days; a milestone (duration 0) starts and
   finishes on the same day. Not a progress-aware scheduler: actuals and
   constraints belong to the product engine (recorded as a prototype limit).
   ========================================================================== */

const DAY = 86400000;
const toTs = (s) => Date.parse(`${s}T00:00:00Z`);
const toIso = (t) => new Date(t).toISOString().slice(0, 10);
const weekday = (s) => new Date(toTs(s)).getUTCDay();
const isWorkday = (s) => { const d = weekday(s); return d !== 0 && d !== 6; };
const int = (v) => Math.trunc(Number(v) || 0);
/* An optional calendar view (calendars.js → calendarBook().view) overrides the working-day test.
   Without one, or with the shipped 5-day project calendar, the arithmetic is unchanged: the model is
   exercised against addWork/nextWorkday/prevWorkday/workdaysBetween over 6 anchors × 71 offsets. */
const work = (iso, v) => (v ? Boolean(v.isWork(iso)) : isWorkday(iso));

/** Move by n working days (n may be negative); never lands on a non-working day. */
export function addWork(iso, n, v = null) {
  let t = toTs(iso);
  const dir = n < 0 ? -1 : 1;
  let left = Math.abs(n);
  while (left > 0) {
    t += dir * DAY;
    if (work(toIso(t), v)) left -= 1;
  }
  return toIso(t);
}

/** Move by n calendar days. */
export function addCal(iso, n) { return toIso(toTs(iso) + n * DAY); }

/** Normalise to the next working day (a 24h lag can land on a non-working day). */
export function nextWorkday(iso, v = null) {
  let d = iso;
  while (!work(d, v)) d = addCal(d, 1);
  return d;
}

/** Normalise back to the previous working day. */
export function prevWorkday(iso, v = null) {
  let d = iso;
  while (!work(d, v)) d = addCal(d, -1);
  return d;
}

/** Signed working days from a to b (0 when b is on or before a's day). */
export function workdaysBetween(a, b, v = null) {
  let n = 0;
  let d = a;
  if (toTs(b) >= toTs(a)) {
    while (toTs(d) < toTs(b)) { d = addCal(d, 1); if (work(d, v)) n += 1; }
    return n;
  }
  d = b;
  while (toTs(d) < toTs(a)) { d = addCal(d, 1); if (work(d, v)) n += 1; }
  return -n;
}

const shift = (iso, n, cal, v = null) => (cal === "24h" ? addCal(iso, n) : addWork(iso, n, v));

export const LINK_TYPES = ["FS", "SS", "FF", "SF"];
export const LAG_CALENDARS = ["project", "24h"];
export const LAG_LIMIT = 365;

/** Validate a proposed link against the existing table. Returns { ok, error }. */
export function validateLink(links, { from, to, type = "FS", lag = 0, cal = "project" }) {
  if (!from || !to) return { ok: false, error: "invalid" };
  if (from === to) return { ok: false, error: "self" };
  if (!LINK_TYPES.includes(type)) return { ok: false, error: "type" };
  const n = Number(lag);
  if (!Number.isInteger(n) || Math.abs(n) > LAG_LIMIT) return { ok: false, error: "lag" };
  if (!LAG_CALENDARS.includes(cal)) return { ok: false, error: "calendar" };
  if (links.some((l) => l.from === from && l.to === to)) return { ok: false, error: "duplicate" };
  if (reaches(links, to, from)) return { ok: false, error: "cycle" };
  return { ok: true, error: null };
}

/** Does a directed path from → to exist in the current link table? */
export function reaches(links, from, to) {
  if (from === to) return true;
  const seen = new Set();
  const stack = [from];
  while (stack.length) {
    const cur = stack.pop();
    if (seen.has(cur)) continue;
    seen.add(cur);
    for (const l of links) if (l.from === cur) {
      if (l.to === to) return true;
      stack.push(l.to);
    }
  }
  return false;
}

/** Topological order, or the ids that form a cycle. */
export function topoOrder(ids, links) {
  const indeg = new Map(ids.map((id) => [id, 0]));
  const out = new Map(ids.map((id) => [id, []]));
  for (const l of links) {
    if (!indeg.has(l.from) || !indeg.has(l.to)) continue;
    indeg.set(l.to, indeg.get(l.to) + 1);
    out.get(l.from).push(l.to);
  }
  const queue = ids.filter((id) => indeg.get(id) === 0);
  const order = [];
  while (queue.length) {
    const id = queue.shift();
    order.push(id);
    for (const next of out.get(id)) {
      indeg.set(next, indeg.get(next) - 1);
      if (indeg.get(next) === 0) queue.push(next);
    }
  }
  if (order.length !== ids.length) {
    return { order, cycle: ids.filter((id) => !order.includes(id)) };
  }
  return { order, cycle: [] };
}

/**
 * Forward + backward pass.
 * @param {Array<{id,duration}>} activities
 * @param {Array<{from,to,type,lag,cal}>} links
 * @param {{start:string, anchors?:Object<string,string>, calOf?:Function, lagCal?:Object}} opts
 *   anchors: start for activities with no predecessor (default: opts.start)
 *   calOf: (activity) => calendar view | null — the calendar assigned to that activity
 *   lagCal: calendar view used when a relationship lag is on the project calendar (Help p.296)
 */
export function computeSchedule(activities, links, { start, anchors = {}, calOf = null, lagCal = null } = {}) {
  const ids = activities.map((a) => a.id);
  const { order, cycle } = topoOrder(ids, links);
  if (cycle.length) return { ok: false, cycle, byId: {}, order: [], projectFinish: null };

  const byId = new Map();
  for (const a of activities) {
    const d = Math.max(0, int(a.duration));
    byId.set(a.id, { id: a.id, duration: d, es: null, ef: null, ls: null, lf: null, tf: 0, critical: false });
  }
  const incoming = new Map(ids.map((id) => [id, []]));
  const outgoing = new Map(ids.map((id) => [id, []]));
  for (const l of links) {
    if (!incoming.has(l.from) || !incoming.has(l.to)) continue;
    incoming.get(l.to).push(l);
    outgoing.get(l.from).push(l);
  }

  const src = new Map(activities.map((a) => [a.id, a]));
  const viewOf = (id) => (calOf ? calOf(src.get(id)) || null : null);

  for (const id of order) {
    const a = byId.get(id);
    const av = viewOf(id);
    const ins = incoming.get(id);
    let es = ins.length ? null : (anchors[id] || start);
    for (const l of ins) {
      const p = byId.get(l.from);
      if (!p || !p.es) continue;
      const lag = int(l.lag);
      const cal = l.cal === "24h" ? "24h" : "project";
      const lv = cal === "24h" ? null : (lagCal || av);
      let cand;
      if (l.type === "SS") cand = nextWorkday(shift(p.es, lag, cal, lv), av);
      else if (l.type === "FF") cand = nextWorkday(addWork(shift(p.ef, lag, cal, lv), -(a.duration - 1), av), av);
      else if (l.type === "SF") cand = nextWorkday(addWork(shift(p.es, lag, cal, lv), -(a.duration - 1), av), av);
      else cand = nextWorkday(shift(p.ef, 1 + lag, cal, lv), av);
      if (!es || toTs(cand) > toTs(es)) es = cand;
    }
    a.es = nextWorkday(es, av);
    a.ef = a.duration ? addWork(a.es, a.duration - 1, av) : a.es;
    a.cal = av && av.id ? av.id : null;
  }

  const projectFinish = activities.length ? order.reduce((m, id) => {
    const ef = byId.get(id).ef;
    return !m || toTs(ef) > toTs(m) ? ef : m;
  }, null) : null;

  for (let i = order.length - 1; i >= 0; i -= 1) {
    const id = order[i];
    const a = byId.get(id);
    const av = viewOf(id);
    const outs = outgoing.get(id);
    let lf = outs.length ? null : projectFinish;
    for (const l of outs) {
      const s = byId.get(l.to);
      if (!s || !s.lf) continue;
      const sv = viewOf(l.to);
      const lag = int(l.lag);
      const cal = l.cal === "24h" ? "24h" : "project";
      const lv = cal === "24h" ? null : (lagCal || sv);
      let cand;
      /* Backward rules are stated on LF: an SS/SF bound on the successor's start moves the
         predecessor's late *finish* by the predecessor's own duration. */
      if (l.type === "SS") cand = prevWorkday(addWork(shift(s.ls, -lag, cal, lv), a.duration - 1, av), av);
      else if (l.type === "SF") cand = prevWorkday(addWork(shift(s.lf, -lag, cal, lv), a.duration - 1, av), av);
      else if (l.type === "FF") cand = prevWorkday(shift(s.lf, -lag, cal, lv), av);
      else cand = prevWorkday(shift(s.ls, -(1 + lag), cal, lv), av);
      if (!lf || toTs(cand) < toTs(lf)) lf = cand;
    }
    a.lf = prevWorkday(lf || projectFinish, av);
    a.ls = a.duration ? addWork(a.lf, -(a.duration - 1), av) : a.lf;
    a.tf = Math.max(0, workdaysBetween(a.es, a.ls, av));
    a.critical = a.tf === 0;
  }

  return { ok: true, cycle: [], order, byId: Object.fromEntries(byId), projectFinish };
}

/**
 * Compare the stored schedule with what the logic allows.
 * A conflict is an activity planned to start before its earliest logical start.
 */
export function logicReport(schedule, activities, { calOf = null } = {}) {
  if (!schedule.ok) return { conflicts: [], deviations: 0, checked: 0 };
  const conflicts = [];
  let deviations = 0;
  let checked = 0;
  for (const a of activities) {
    const c = schedule.byId[a.id];
    if (!c || !a.start) continue;
    checked += 1;
    const delta = workdaysBetween(c.es, a.start, calOf ? calOf(a) : null); // >0 = planned later than logic allows
    if (delta !== 0) deviations += 1;
    if (delta < 0) conflicts.push({ id: a.id, start: a.start, earliest: c.es, days: -delta });
  }
  return { conflicts, deviations, checked };
}
