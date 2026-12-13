/* ==========================================================================
   CUBI prototype — resources, roles and assignments (Help v26 G57535-02,
   Chapter 3 "Defining Resources and Roles" p.170–186, Chapter 5 "Assigning
   Resources and Roles to Activities" p.219–224, Chapter 6 "Leveling Resources"
   p.298–302)
   --------------------------------------------------------------------------
   Pure model + arithmetic, no DOM and no state mutation. What the Help states
   and this file implements:

     · "Resources include the personnel and equipment that perform work on
       activities"; Labor and Nonlabor are time-based, Material uses a unit of
       measure (p.171, p.177–178) → `type`, `uom`, `perTimeUnit`.
     · "For each resource, set availability limits, unit prices, and a calendar
       to define its standard worktime" (p.171) → `limits`, `rates`, `calendar`,
       and the working-day count comes from calendars.js, so a calendar change
       moves resource units and cost the same way it moves activity dates.
     · Units for a time-based assignment = units/time × the working days the
       assignment spans (p.180 "8.00h/d" over the activity duration).
     · "The total cost for a resource assignment takes into consideration any
       changes in the price/unit over the course of the activity" (p.181), with
       the worked example 16 h × $10 + 8 h × $30 = $400 → cost is summed day by
       day at the price effective on each working day, not units × start price.
     · A ^ in Price/Unit marks the project default price, an * marks a
       time-varying rate or shift calendar inside the assignment, *^ marks both
       (p.221) → `priceFlags`.
     · Rate Source is Resource, Role or Override, and "if only a resource is
       assigned to an activity, the rate source must be Resource or Override"
       (p.222) → `validateRow`.
     · Leveling compares demand with "the resource's Max Units/Time value in the
       Units & Prices tab" (p.299) → `usage` against `capacity`; this prototype
       detects and reports the overload, it does not move work (D-39 boundary).
     · "P6 Professional does not include expenses when leveling resources"
       (p.171), so a resource roll-up is never presented as the activity budget.

   Writes go through app.js under the session contract (D-42): a reload restores
   the shipped pool.
   ========================================================================== */

import { DAY_MS, toTs, toIso, weekStart, calendarBook } from "./calendars.js";

export const RES_TYPES = ["labor", "nonlabor", "material"];
export const RES_TYPE_LABEL = { labor: "eng.resTypeLabor", nonlabor: "eng.resTypeNonlabor", material: "eng.resTypeMaterial" };
export const RATE_TYPES = ["standard", "overtime", "contract"];
export const RATE_SOURCES = ["resource", "role", "override"];
export const PROFICIENCY_LEVELS = ["Master", "Expert", "Skilled", "Proficient", "Inexperienced"];

const isMaterial = (r) => r && r.type === "material";

/** The price series that applies on a date, for a resource or a role. */
function rateRow(list, iso) {
  let chosen = null;
  for (const row of list || []) {
    if (toTs(row.from) <= toTs(iso) && (!chosen || toTs(row.from) >= toTs(chosen.from)) && (!chosen || toTs(row.from) <= toTs(iso))) {
      if (!chosen || toTs(row.from) > toTs(chosen.from)) chosen = row;
    }
  }
  return chosen || (list || [])[0] || null;
}

/** Limit (units/time available) that applies on a date. */
function limitAt(list, iso) {
  let chosen = null;
  for (const row of list || []) {
    if (toTs(row.from) <= toTs(iso) && (!chosen || toTs(row.from) >= toTs(chosen.from))) chosen = row;
  }
  return chosen ? Number(chosen.max) : 0;
}

export function resourceIdOf(list) {
  const used = new Set(list.map((r) => r.id));
  let n = 1;
  while (used.has(`RES-NEW-${n}`)) n += 1;
  return `RES-NEW-${n}`;
}

export function roleIdOf(list) {
  const used = new Set(list.map((r) => r.id));
  let n = 1;
  while (used.has(`ROL-NEW-${n}`)) n += 1;
  return `ROL-NEW-${n}`;
}

/** "Choose Enterprise, Resources" — the pool, its hierarchy and its arithmetic. */
export function resourceBook(input) {
  const list = input.resources || [];
  const roleList = input.roles || [];
  const rows = input.assignments || [];
  const acts = input.activities || [];
  const calById = new Map((input.calendars || []).map((c) => [c.id, c]));
  const book = calendarBook(input.calendars || [], acts);
  const byId = new Map(list.map((r) => [r.id, r]));
  const roleById = new Map(roleList.map((r) => [r.id, r]));
  const actById = new Map(acts.map((a) => [a.id, a]));
  const dataDate = input.dataDate || "2026-11-20";
  /** Project Details → Calculations, "Default Price/Unit for activities without
      resource or role Price/Units" (p.221 note). Prints as ^ in the Resources tab. */
  const defaultPrice = Number(input.defaultPrice || 0);

  const ref = (row) => (row.kind === "role" ? roleById.get(row.ref) : byId.get(row.ref));
  const calOf = (r) => (r && r.calendar ? calById.get(r.calendar) : null);
  /** Calendar that gives a row its working days: the resource's own when it has
      one, else the project default (p.171 "a calendar to define its standard worktime"). */
  const calFor = (o) => (o && o.calendar ? o.calendar : input.defaultCalendar);

  /** Working days an activity spans on the calendar assigned to it (p.201, p.162). */
  const workdays = (a) => (a ? book.hoursIn(a.calendar || input.defaultCalendar, a.start, a.finish).days : 0);

  /** Working days of one resource inside a date window, on that resource's calendar. */
  const resourceDays = (o, from, to) => book.hoursIn(calFor(o), from, to).days;

  /** Budgeted units: quantity for material, units/time × resource working days otherwise. */
  function unitsOf(row) {
    const a = actById.get(row.activity);
    const o = ref(row);
    if (!a || !o) return 0;
    if (isMaterial(o) || row.units != null) return Number(row.units || 0);
    return Math.round(Number(row.perTime || 0) * resourceDays(o, a.start, a.finish) * 100) / 100;
  }

  const rateTypeOf = (row) => (row.rateType && RATE_TYPES.includes(row.rateType) ? row.rateType : "standard");

  /** Price/unit in effect for a row on one date, and where it came from (p.221–222). */
  function priceOn(row, iso) {
    const type = rateTypeOf(row);
    if (row.rateSource === "override") {
      const price = Number(row.overridePrice || 0);
      return { price, source: "override", rateType: type, defaultUsed: !price };
    }
    const o = ref(row);
    if (!o) return { price: defaultPrice, source: "none", rateType: type, defaultUsed: true };
    const own = rateRow(o.rates, iso);
    const ownPrice = own ? Number((own.price || {})[type] || 0) : 0;
    const roleRow = row.role ? roleById.get(row.role) : null;
    const roleSeries = roleRow ? roleRow.rates : [];
    const rolePrice = roleRow ? Number((rateRow(roleSeries, iso) || {}).price[type] || 0) : 0;
    const useRole = row.rateSource === "role" ? Boolean(rolePrice) : !ownPrice && Boolean(rolePrice);
    const series = useRole ? roleSeries : o.rates;
    const price = useRole ? rolePrice : ownPrice;
    return {
      price,
      source: row.rateSource || (useRole ? "role" : ownPrice ? "resource" : "default"),
      roleSource: useRole ? "role" : "resource",
      rateType: type,
      defaultUsed: !price,
      // An asterisk marks "multiple, time-varying resource rates or shift calendars
      // will be applied during the duration of the activity" (p.221), which is a
      // property of the span, not of one date — profile() and priceFlags() read it.
      series,
    };
  }

  /** Cost of a row: quantity × price for material, day-by-day for time-based rows (p.181). */
  function costOf(row) {
    const a = actById.get(row.activity);
    const o = ref(row);
    if (!a || !o) return 0;
    const priceAt = (iso) => {
      const p = priceOn(row, iso);
      return p.defaultUsed ? defaultPrice : p.price;
    };
    if (isMaterial(o) || row.units != null) return Math.round(Number(row.units || 0) * priceAt(a.start));
    const perTime = Number(row.perTime || 0);
    const calId = calFor(o);
    let total = 0;
    for (let t = toTs(a.start); t <= toTs(a.finish); t += DAY_MS) {
      const iso = toIso(t);
      if (!book.isWork(calId, iso)) continue;
      total += perTime * priceAt(iso);
    }
    return Math.round(total);
  }

  /** p.221 — ^ for the project default price, * for a time-varying rate inside the span. */
  function priceFlags(row) {
    const a = actById.get(row.activity);
    const o = ref(row);
    if (!a || !o) return "";
    const calId = calFor(o);
    const seen = new Set();
    let firstDefault = false;
    let any = false;
    for (let t = toTs(a.start); t <= toTs(a.finish); t += DAY_MS) {
      const iso = toIso(t);
      if (!book.isWork(calId, iso)) continue;
      const p = priceOn(row, iso);
      const price = p.defaultUsed ? defaultPrice : p.price;
      if (!any) firstDefault = p.defaultUsed;
      any = true;
      seen.add(price);
    }
    return `${seen.size > 1 ? "*" : ""}${firstDefault ? "^" : ""}`;
  }

  const rowsOf = (activityId) => rows.filter((x) => x.activity === activityId);
  const assignmentsOf = (id) => rows.filter((x) => x.ref === id);

  /** Resources that fulfil a role — the Assign-by-Role picker (p.219). */
  const rolePool = (roleId) => list.filter((r) => !r.node && (r.roles || []).some((x) => x.role === roleId));

  /** Time buckets the demo spans, from the data date to the project finish.
      "month" for the Level Resources profile, "week"/"day" for Resource Usage. */
  function buckets(granularity = "month", from = null, to = null) {
    const out = [];
    const endTs = toTs(to || acts.reduce((m, a) => (a.finish > m ? a.finish : m), dataDate));
    const startTs = toTs(from || acts.reduce((m, a) => (a.start < m ? a.start : m), dataDate));
    let t = startTs;
    let guard = 0;
    while (t <= endTs && guard < 4000) {
      const iso = toIso(t);
      let label;
      let next;
      if (granularity === "day") {
        label = iso;
        next = t + DAY_MS;
      } else if (granularity === "week") {
        label = weekStart(iso);
        next = toTs(label) + 7 * DAY_MS;
      } else {
        const month = iso.slice(0, 7);
        label = month;
        const start = toTs(`${month}-01`);
        // Date.UTC months are 0-based, so the next month is Date.UTC(y, mm, 1).
        next = toTs(toIso(new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 1))));
        t = Math.max(t, start);
      }
      out.push({ label, month: label, from: toIso(t), to: toIso(Math.min(next - DAY_MS, endTs)) });
      t = next;
      guard += 1;
    }
    return out;
  }

  /** Demand (units and cost) for one resource or role inside one window (p.299, p.181). */
  function demandIn(o, b) {
    let units = 0;
    let cost = 0;
    const priceOf = (row, iso) => {
      const p = priceOn(row, iso);
      return p.defaultUsed ? defaultPrice : p.price;
    };
    for (const row of rows.filter((x) => x.ref === o.id)) {
      const a = actById.get(row.activity);
      if (!a) continue;
      const from = a.start > b.from ? a.start : b.from;
      const to = a.finish < b.to ? a.finish : b.to;
      if (toTs(to) < toTs(from)) continue;
      const inside = resourceDays(o, from, to);
      if (isMaterial(o) || row.units != null) {
        const share = inside / Math.max(1, resourceDays(o, a.start, a.finish));
        units += Number(row.units || 0) * share;
        cost += Number(row.units || 0) * share * priceOf(row, from);
      } else {
        const perTime = Number(row.perTime || 0);
        units += perTime * inside;
        // "Multiple resource rates are not reflected in the Activity Usage Spreadsheet or
        // Resource Usage Spreadsheet" (p.181) — the usage spread uses one price per window,
        // while the assignment cost in the Resources tab is summed day by day (costOf).
        cost += perTime * inside * priceOf(row, from);
      }
    }
    return { units: Math.round(units * 10) / 10, cost: Math.round(cost) };
  }

  /** Demand and capacity per bucket for one resource or role (p.299, p.377-384 semantics). */
  function profile(id, granularity = "month") {
    const o = byId.get(id) || roleById.get(id);
    if (!o) return [];
    return buckets(granularity).map((b) => {
      const { units, cost } = demandIn(o, b);
      const days = resourceDays(o, b.from, b.to);
      // A dated Limits row wins over the default Max Units/Time, including when the
      // row is 0 — that is how a limit keeps a resource out of the schedule (p.172).
      const hasLimits = Array.isArray(o.limits) && o.limits.length > 0;
      const limitPerTime = byId.has(id)
        ? (hasLimits ? limitAt(o.limits, b.to) : Number(o.maxPerTime || 0))
        : roleLimit(id, b.to);
      // Materials have no units/time limit to exceed, so leveling never reports them
      // as over-allocated (p.171, p.299); capacity is null instead of zero demand.
      const capacity = isMaterial(o) ? null : Math.round(limitPerTime * days * 10) / 10;
      return {
        label: b.label,
        month: b.label,
        from: b.from,
        to: b.to,
        units,
        cost,
        perTime: days ? Math.round((units / days) * 100) / 100 : 0,
        limit: limitPerTime,
        capacity,
        over: capacity === null ? 0 : Math.round(Math.max(0, units - capacity) * 10) / 10,
        workdays: days,
      };
    });
  }

  const overallocations = (id, granularity = "month") => profile(id, granularity).filter((p) => p.over > 0);

  /** Every resource or role that is over-demanded in the window (Level Resources, p.299). */
  function overloaded(ids = null, granularity = "month") {
    const pool = ids || [...list.map((r) => r.id), ...roleList.map((r) => r.id)];
    const out = [];
    for (const id of pool) {
      for (const p of profile(id, granularity)) {
        if (p.over > 0) out.push({ id, name: (byId.get(id) || roleById.get(id) || {}).name, ...p });
      }
    }
    return out.sort((a, b) => b.over - a.over);
  }

  /** Resource Usage spreadsheet: time-phased demand for a set of resources and roles (p.360–371). */
  function usage(ids, opts = {}) {
    const { granularity = "week", from = null, to = null, field = "units" } = opts;
    const bs = buckets(granularity, from, to);
    const rows = ids.map((id) => {
      const o = byId.get(id) || roleById.get(id);
      const cells = bs.map((b) => {
        const d = o ? demandIn(o, b) : { units: 0, cost: 0 };
        return { ...b, ...d, value: field === "cost" ? d.cost : d.units };
      });
      const t = cells.reduce((m, c) => ({ units: m.units + c.units, cost: m.cost + c.cost }), { units: 0, cost: 0 });
      return {
        id, name: o ? o.name : { en: id, fa: id }, kind: byId.has(id) ? "resource" : "role",
        type: o ? o.type : "", uom: o ? o.perTimeUnit || o.uom || "" : "",
        cells, units: Math.round(t.units * 10) / 10, cost: t.cost,
      };
    });
    return { buckets: bs, field, rows, units: Math.round(totals(rows.map((r) => r.units)) * 10) / 10, cost: totals(rows.map((r) => r.cost)) };
  }

  function totals(xs) { return xs.reduce((a, b) => a + b, 0); }

  /** Resource-shift validity (p.173): total 24 hours, each segment ≥ 1 hour, start on the hour. */
  function validateShift(shift) {
    const segs = shift?.segments || [];
    const hours = segs.reduce((a, s) => a + Number(s.hours || 0), 0);
    if (!String(shift?.name?.en || "").trim()) return { ok: false, error: "name", hours };
    if (!segs.length) return { ok: false, error: "segments", hours };
    if (segs.some((s) => Number(s.hours) < 1)) return { ok: false, error: "segmentHours", hours };
    if (segs.some((s) => !/^\d{2}:00$/.test(String(s.start || "")))) return { ok: false, error: "segmentStart", hours };
    if (hours !== 24) return { ok: false, error: "hours", hours };
    return { ok: true, error: null, hours };
  }

  /** p.184 tip — a role's limit defaults to the limit of its primary resource. */
  function roleLimit(roleId, iso) {
    const role = roleById.get(roleId);
    if (!role) return 0;
    const own = limitAt(role.limits, iso);
    if ((role.limits || []).length) return own;
    const primary = list.find((r) => (r.roles || []).some((x) => x.role === roleId && x.primary));
    return Number(primary?.maxPerTime || 0);
  }

  /** p.185 — the Roles tab refuses a duplicate role and a second primary role. */
  function validateRoleLink(resource, entry) {
    if (!entry || !roleById.get(entry.role)) return { ok: false, error: "role" };
    if ((resource.roles || []).some((x) => x.role === entry.role)) return { ok: false, error: "duplicate" };
    if (entry.proficiency && !PROFICIENCY_LEVELS.includes(entry.proficiency)) return { ok: false, error: "proficiency" };
    if (entry.primary && (resource.roles || []).some((x) => x.primary)) return { ok: false, error: "primary" };
    return { ok: true, error: null };
  }

  /** p.171–178 — the fields the Add Resource dialog requires and refuses. */
  function validateResource(r, { id = null } = {}) {
    if (!r) return { ok: false, error: "empty" };
    if (!String(r.id || "").trim()) return { ok: false, error: "resId" };
    if (!String(r.name?.en || "").trim()) return { ok: false, error: "name" };
    if (list.some((x) => x.id !== id && x.id.toLowerCase() === String(r.id).trim().toLowerCase())) return { ok: false, error: "duplicate" };
    if (!RES_TYPES.includes(r.type)) return { ok: false, error: "type" };
    const limit = Number(r.maxPerTime);
    if (!Number.isFinite(limit) || limit < 0 || limit > 9999) return { ok: false, error: "max" };
    if (r.type === "material" && !String(r.uom || "").trim()) return { ok: false, error: "uom" };
    if (r.type !== "material" && !r.perTimeUnit) return { ok: false, error: "perTimeUnit" };
    if (r.parent && !byId.has(r.parent)) return { ok: false, error: "parent" };
    if (r.parent === (id || r.id)) return { ok: false, error: "parent" };
    for (const row of r.rates || []) {
      if (!row.from) return { ok: false, error: "rateDate" };
      if (Object.values(row.price || {}).some((v) => Number(v) < 0)) return { ok: false, error: "ratePrice" };
    }
    const dated = (r.rates || []).map((x) => x.from).sort();
    if (dated.some((x, i) => i && x === dated[i - 1])) return { ok: false, error: "rateDate" };
    return { ok: true, error: null };
  }

  /** p.182–184 — the Roles dialog fields. */
  function validateRole(r, { id = null } = {}) {
    if (!r) return { ok: false, error: "empty" };
    if (!String(r.id || "").trim()) return { ok: false, error: "resId" };
    if (!String(r.name?.en || "").trim()) return { ok: false, error: "name" };
    if (roleList.some((x) => x.id !== id && x.id.toLowerCase() === String(r.id).trim().toLowerCase())) return { ok: false, error: "duplicate" };
    for (const row of r.limits || []) if (!row.from || !Number.isFinite(Number(row.max)) || Number(row.max) < 0) return { ok: false, error: "limit" };
    for (const row of r.rates || []) if (!row.from) return { ok: false, error: "rateDate" };
    return { ok: true, error: null };
  }

  /** What is lost when a resource or role is deleted (p.176, p.185). */
  function wouldDelete(id) {
    const rs = assignmentsOf(id);
    return {
      assignments: rs.length,
      activities: [...new Set(rs.map((r) => r.activity))],
      cost: Math.round(totals(rs.map(costOf))),
      children: list.filter((r) => r.parent === id).map((r) => r.id),
      roles: (byId.get(id) || {}).roles || [],
    };
  }

  /** p.219 — the primary resource of an activity drives the activity's own resource fields. */
  const primaryResource = (activityId) => rowsOf(activityId).find((r) => r.primary) || rowsOf(activityId).find((r) => r.kind === "resource") || null;

  /** Rate types offered in the Resources tab, with the project default (p.192, p.221). */
  const rateTypeFor = (row) => rateTypeOf(row);

  /** p.222 — a role-only activity cannot take a Resource rate source, and vice versa. */
  function validateRow(row) {
    const present = rowsOf(row.activity);
    // The row under test satisfies its own kind: assigning the first role is how a role row is
    // created (p.219), so p.222 only refuses a source the activity can never provide.
    const hasResource = present.some((x) => x.kind === "resource") || row.kind === "resource";
    const hasRole = present.some((x) => x.kind === "role") || row.kind === "role";
    if (!hasResource && row.rateSource === "resource") return { ok: false, message: "eng.resRateNoResource" };
    if (!hasRole && row.rateSource === "role") return { ok: false, message: "eng.resRateNoRole" };
    if (!byId.get(row.ref) && !roleById.get(row.ref)) return { ok: false, message: "eng.resRefMissing" };
    return { ok: true, message: "" };
  }

  /** The unit a row's demand is expressed in — never summed across UoMs (p.178). */
  function unitLabel(o) {
    if (!o) return "";
    if (isMaterial(o)) return o.uom || "unit";
    return o.perTimeUnit === "d/d" ? "d" : "h";
  }

  /** Cost roll-up for the Costs tab; expenses stay outside it (p.171). */
  function totalsOf(activityId) {
    const rs = rowsOf(activityId);
    const byKind = { labor: 0, nonlabor: 0, material: 0, role: 0 };
    const byUnit = {};
    for (const row of rs) {
      const o = ref(row);
      const c = costOf(row);
      if (row.kind === "role") byKind.role += c;
      else if (isMaterial(o)) byKind.material += c;
      else if (o && o.type === "nonlabor") byKind.nonlabor += c;
      else byKind.labor += c;
      const k = unitLabel(o);
      byUnit[k] = Math.round(((byUnit[k] || 0) + unitsOf(row)) * 10) / 10;
    }
    return { rows: rs.length, cost: byKind.labor + byKind.nonlabor + byKind.material + byKind.role, byKind, byUnit };
  }

  /** p.171–172 — a node is a grouping, so its figures come from the resources under it. */
  function descendants(id) {
    const out = [];
    const walk = (parent) => { for (const r of list.filter((x) => (x.parent || null) === parent)) { out.push(r.id); walk(r.id); } };
    walk(id);
    return out;
  }

  /** The rows behind a figure: one resource, or a node and everything below it. */
  const poolOf = (id) => {
    const r = byId.get(id);
    if (!r) return [];
    return r.node ? [id, ...descendants(id)] : [id];
  };

  /** Units, cost and activity count for a resource or a grouping node (p.171, p.180–181). */
  function rollup(id) {
    const pool = new Set(poolOf(id));
    const mine = rows.filter((x) => pool.has(x.ref));
    const units = mine.reduce((a, x) => a + unitsOf(x), 0);
    const cost = mine.reduce((a, x) => a + costOf(x), 0);
    return {
      units: Math.round(units * 10) / 10,
      cost: Math.round(cost),
      assignments: mine.length,
      activities: [...new Set(mine.map((x) => x.activity))],
      children: descendants(id),
    };
  }

  /** Hierarchy rows for the Resources window, in list or hierarchy view (p.171–172). */
  function view(mode, filter) {
    const needle = (filter || "").trim().toLowerCase();
    const keep = (r) => !needle || `${r.id} ${r.name.en}`.toLowerCase().includes(needle);
    if (mode === "list") return list.filter(keep).map((r) => ({ res: r, depth: 0 }));
    const out = [];
    const walk = (parent, depth) => {
      for (const r of list.filter((x) => (x.parent || null) === parent)) {
        if (keep(r)) out.push({ res: r, depth });
        walk(r.id, depth + 1);
      }
    };
    walk(null, 0);
    return out;
  }

  return {
    list: () => list.slice(),
    roles: () => roleList.slice(),
    of: (id) => byId.get(id) || null,
    role: (id) => roleById.get(id) || null,
    any: (id) => byId.get(id) || roleById.get(id) || null,
    rows: () => rows.slice(),
    rowsOf,
    assignmentsOf,
    rolePool,
    unitsOf,
    costOf,
    priceOn,
    priceFlags,
    profile,
    usage,
    overloaded,
    demandIn,
    validateShift,
    roleLimit,
    validateRoleLink,
    validateResource,
    validateRole,
    wouldDelete,
    primaryResource,
    rateTypeFor,
    overallocations,
    validateRow,
    totalsOf,
    unitLabel,
    limitAt: (id, iso) => limitAt((byId.get(id) || roleById.get(id) || {}).limits, iso),
    workdays,
    resourceDays,
    buckets,
    view,
    rollup,
    poolOf,
    descendants,
    calendarOf: (r) => (r && r.calendar ? book.of(r.calendar) : null),
    calFor,
    effectiveCalendar: (r) => book.of(calFor(r)),
    sharedCalendars: () => (input.calendars || []).filter((c) => c.scope === "resource" && c.shared),
    defaultPrice: () => defaultPrice,
    nextResourceId: () => resourceIdOf(list),
    nextRoleId: () => roleIdOf(roleList),
  };
}
