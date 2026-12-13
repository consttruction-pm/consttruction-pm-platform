/* ==========================================================================
   CUBI prototype — Resources / Roles / Assignments model tests (no browser)
   Run with:  node docs/branding/design-system/evidence/engineering-resource-tests.mjs
   Writes engineering-resource-tests-2026-12-05.json next to this file and exits
   non-zero if any case fails.

   These are the *arithmetic* tests for the resource model
   (design/cubi-prototype/assets/js/resources.js), the same role the CPM suite
   plays for scheduling. The UI behaviour is evidenced separately by the in-page
   checks (A109+) in engineering-prototype-checks.js; a matrix row is only
   VERIFIED when one of those passed.

   Every expectation cites the Help v26 (G57535-02) rule it comes from:
     p.171 types/limits/prices/calendars · p.177–178 type and unit of measure
     p.180 multiple prices over time · p.181 cost across a rate change
     p.183–184 role proficiency, rates, limits · p.185 role↔resource links
     p.219–223 assignment, rate type, rate source · p.299 demand vs max units/time
   ========================================================================== */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { resourceBook } from "../../../../design/cubi-prototype/assets/js/resources.js";
import { calendarBook } from "../../../../design/cubi-prototype/assets/js/calendars.js";
import * as D from "../../../../design/cubi-prototype/assets/js/data.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const cases = [];

function check(id, name, fn) {
  try {
    const detail = fn();
    cases.push({ id, name, pass: detail !== false, detail: typeof detail === "string" ? detail : "ok" });
  } catch (err) {
    cases.push({ id, name, pass: false, detail: `error: ${err.message}` });
  }
}
const eq = (a, b, label) => {
  if (a !== b) throw new Error(`${label}: expected ${b}, got ${a}`);
  return `${label}=${a}`;
};

/** The shipped demo pool, exactly as the prototype loads it. */
const demo = resourceBook({
  resources: D.resources,
  roles: D.roles,
  assignments: D.resourceAssignments,
  activities: D.activities,
  calendars: D.calendars,
  defaultCalendar: D.DEFAULT_PROJECT_CALENDAR,
  dataDate: D.DEMO_DATA_DATE,
  defaultPrice: D.DEFAULT_RESOURCE_PRICE_PER_UNIT,
});

const act = (id) => D.activities.find((a) => a.id === id);
const cal = calendarBook(D.calendars, D.activities);
const row = (activity, ref) => D.resourceAssignments.find((r) => r.activity === activity && r.ref === ref);

/* ------------------------------------------------------- the pool (p.170–178) */

check("R01", "Resource types are Labor, Nonlabor and Material, and material carries a unit of measure (p.177-178)", () => {
  eq(JSON.stringify(resourceBook({}).list()), "[]", "empty pool");
  const types = new Set(Demo_types());
  ["labor", "nonlabor", "material"].forEach((t) => {
    if (!types.has(t)) throw new Error(`no ${t} resource in the demo pool`);
  });
  const materials = demo.list().filter((r) => r.type === "material");
  if (!materials.length) throw new Error("no material resource");
  materials.forEach((m) => eq(m.uom ? true : false, true, `${m.id} has uom`));
  demo.list().filter((r) => r.type !== "material").forEach((r) => {
    if (!r.perTimeUnit) throw new Error(`${r.id} has no units/time`);
  });
  return `types=${[...types].join(",")} material uom=${materials.map((m) => m.uom).join(",")}`;
});
function Demo_types() { return demo.list().map((r) => r.type); }

check("R02", "The pool is a hierarchy; a node rolls up its children and carries no assignments (p.171-172)", () => {
  const node = demo.of("RES-CIV");
  eq(node.node, true, "RES-CIV is a node");
  eq(demo.assignmentsOf("RES-CIV").length, 0, "node assignments");
  const kids = demo.list().filter((r) => r.parent === "RES-CIV").map((r) => r.id);
  if (kids.length < 3) throw new Error(`children=${kids.length}`);
  const tree = demo.view("hierarchy");
  const flat = demo.view("list");
  eq(tree.length, flat.length, "every resource appears in both views");
  eq(tree[0].depth, 0, "first row is a root");
  if (!tree.some((r) => r.depth === 1)) throw new Error("no child rows in hierarchy view");
  return `${tree.length} rows, ${kids.length} children under RES-CIV`;
});

check("R03", "A resource has availability limits, prices over time and its own calendar (p.171)", () => {
  const pile = demo.of("RES-PILE");
  eq(pile.maxPerTime, 48, "RES-PILE max units/time");
  eq(pile.perTimeUnit, "h/d", "RES-PILE units/time");
  eq(pile.calendar, "CAL-R-1", "RES-PILE resource calendar");
  eq(pile.rates.length, 2, "RES-PILE price rows");
  eq(demo.effectiveCalendar(pile).id, "CAL-R-1", "effective calendar");
  // p.172: a limit of 0 before the resource is available keeps it out of the schedule.
  const inactive = demo.of("RES-INACT");
  eq(inactive.active, false, "RES-INACT cleared Active instead of deleted (p.176)");
  eq(demo.limitAt("RES-INACT", "2026-11-20"), 0, "limit row of 0 keeps the resource out of the schedule (p.172)");
  eq(demo.profile("RES-INACT").every((p) => p.capacity === 0), true, "no capacity while the limit is 0");
  return `RES-PILE 48h/d on CAL-R-1 with ${pile.rates.length} price rows`;
});

/* -------------------------------------------------- units and cost (p.180–181) */

check("R04", "Units of a time-based assignment = units/time × the working days it spans (p.180)", () => {
  const a = act("A220");
  eq(demo.workdays(a), 40, "A220 working days");
  eq(demo.unitsOf(row("A220", "RES-PILE")), 48 * 40, "RES-PILE units on A220");
  eq(demo.unitsOf(row("A220", "RES-RIG")), 8 * 40, "RES-RIG units on A220");
  // a resource on a shorter personal calendar spans fewer working days (p.174)
  const eng = demo.of("RES-ENG");
  eq(eng.calendar, "CAL-R-2", "RES-ENG has a personal calendar");
  const daysEng = demo.resourceDays(eng, a.start, a.finish);
  const daysPile = demo.resourceDays(demo.of("RES-PILE"), a.start, a.finish);
  if (!(daysEng < daysPile)) throw new Error(`personal calendar not applied: ${daysEng} vs ${daysPile}`);
  return `A220 ${daysPile} days on the crew calendar, ${daysEng} on the engineer's personal calendar`;
});

check("R05", "Material units are the quantity, priced per unit in its own unit of measure (p.178, p.181)", () => {
  const r = row("A220", "RES-CONC");
  eq(demo.of("RES-CONC").type, "material", "RES-CONC is material");
  eq(demo.unitsOf(r), 1480, "concrete quantity");
  eq(demo.costOf(r), 1480 * 96, "quantity × price/unit");
  eq(demo.unitLabel(demo.of("RES-CONC")), "m³", "material unit");
  eq(demo.unitLabel(demo.of("RES-PILE")), "h", "time-based unit");
  return `1480 m³ × 96 = ${demo.costOf(r)}`;
});

check("R06", "Cost across a price change is summed per day, not units × start price (p.180-181)", () => {
  const r = row("A230", "RES-UTIL");          // 2026-11-02 → 2027-01-08, crosses the 01-Dec rate
  const a = act("A230");
  let before = 0;
  let after = 0;
  for (let t = Date.parse(`${a.start}T00:00:00Z`); t <= Date.parse(`${a.finish}T00:00:00Z`); t += 86400000) {
    const iso = new Date(t).toISOString().slice(0, 10);
    if (!cal.isWork("CAL-R-1", iso)) continue;      // the resource's own calendar decides
    if (iso < "2026-12-01") before += 1; else after += 1;
  }
  const daySplit = 24 * (before * 88 + after * 96);
  eq(demo.costOf(r), daySplit, "day-by-day cost");
  if (demo.costOf(r) === 24 * (before + after) * 88) throw new Error("cost ignored the price change");
  eq(demo.unitsOf(r), 24 * (before + after), "units = units/time × working days");
  eq(demo.priceFlags(r), "*", "time-varying rate flagged (p.221)");
  return `${before} days at 88 + ${after} days at 96 = ${daySplit}`;
});

check("R07", "The Help worked example: 16 h × $10 + 8 h × $30 = $400 (p.181)", () => {
  const mini = resourceBook({
    resources: [{
      id: "R1", type: "labor", name: { en: "Crew", fa: "گروه" }, maxPerTime: 8, perTimeUnit: "h/d",
      calendar: "", rates: [{ from: "2026-08-01", price: { standard: 10 } }, { from: "2026-08-12", price: { standard: 30 } }],
      limits: [{ from: "2026-08-01", max: 8 }], roles: [],
    }],
    roles: [],
    assignments: [{ activity: "X1", kind: "resource", ref: "R1", perTime: 8, rateType: "standard", rateSource: "resource" }],
    activities: [{ id: "X1", start: "2026-08-10", finish: "2026-08-12", duration: 3, calendar: "CAL-P-1" }],
    calendars: D.calendars,
    defaultCalendar: D.DEFAULT_PROJECT_CALENDAR,
    defaultPrice: 0,
  });
  const r = { activity: "X1", kind: "resource", ref: "R1", perTime: 8, rateType: "standard", rateSource: "resource" };
  eq(mini.workdays(act0()), 3, "3 working days");
  eq(mini.unitsOf(r), 24, "24 hours");
  eq(mini.costOf(r), 16 * 10 + 8 * 30, "Help's $400 total");
  eq(mini.costOf(r), 400, "$400");
  function act0() { return { start: "2026-08-10", finish: "2026-08-12", calendar: "CAL-P-1" }; }
  return "16 h at $10 + 8 h at $30 = 400";
});

check("R08", "A row with no defined rate prints the project default and is flagged ^ (p.221)", () => {
  const mini = resourceBook({
    resources: [{ id: "R9", type: "labor", name: { en: "Unpriced", fa: "بی‌نرخ" }, maxPerTime: 8, perTimeUnit: "h/d", rates: [], limits: [], roles: [] }],
    roles: [],
    assignments: [{ activity: "X1", kind: "resource", ref: "R9", perTime: 8, rateType: "standard", rateSource: "resource" }],
    activities: [{ id: "X1", start: "2026-08-10", finish: "2026-08-11", duration: 2, calendar: "CAL-P-1" }],
    calendars: D.calendars, defaultCalendar: D.DEFAULT_PROJECT_CALENDAR, defaultPrice: 45,
  });
  const r = { activity: "X1", kind: "resource", ref: "R9", perTime: 8, rateSource: "resource" };
  eq(mini.priceOn(r, "2026-08-10").defaultUsed, true, "default in effect");
  eq(mini.priceFlags(r), "^", "caret flag");
  eq(mini.costOf(r), 2 * 8 * 45, "costed at the project default");
  return "2 days × 8 h × 45 = " + mini.costOf(r);
});

/* ------------------------------------------------------------ roles (p.182–186) */

check("R09", "Roles have five pre-defined proficiency levels and a primary role per resource (p.183, p.185)", () => {
  eq(D.PROFICIENCY_LEVELS.join(","), "Master,Expert,Skilled,Proficient,Inexperienced", "levels");
  const pile = demo.of("RES-PILE");
  eq(pile.roles[0].role, "ROL-PIL", "RES-PILE role");
  eq(pile.roles.filter((x) => x.primary).length, 1, "one primary role");
  const bad = demo.validateRoleLink(pile, { role: "ROL-PIL", proficiency: "Expert" });
  eq(bad.error, "duplicate", "same role twice");
  eq(demo.validateRoleLink(pile, { role: "ROL-ENG", proficiency: "Wizard" }).error, "proficiency", "unknown proficiency");
  eq(demo.validateRoleLink(pile, { role: "ROL-ENG", primary: true }).error, "primary", "second primary role");
  eq(demo.validateRoleLink(pile, { role: "ROL-ENG", proficiency: "Skilled" }).ok, true, "valid link");
  eq(demo.rolePool("ROL-PIL").map((r) => r.id).join(","), "RES-PILE", "resources that fulfil ROL-PIL");
  return "4 refusals + 1 accept; ROL-PIL pool = RES-PILE";
});

check("R10", "Role limits and prices are dated, and a role without limits falls back to its primary resource (p.184)", () => {
  const qc = demo.role("ROL-QC");
  eq(qc.limits.length, 2, "ROL-QC limit rows");
  eq(demo.roleLimit("ROL-QC", "2027-02-01"), 16, "limit before the step");
  eq(demo.roleLimit("ROL-QC", "2027-03-01"), 24, "limit after the step");
  const synth = resourceBook({
    resources: [{ id: "RS", type: "labor", name: { en: "Solo", fa: "تک" }, maxPerTime: 20, perTimeUnit: "h/d", rates: [], limits: [{ from: "2026-01-01", max: 20 }], roles: [{ role: "RL", primary: true }] }],
    roles: [{ id: "RL", name: { en: "Lead", fa: "سرپرست" }, rates: [], limits: [] }],
    assignments: [], activities: D.activities, calendars: D.calendars, defaultCalendar: D.DEFAULT_PROJECT_CALENDAR,
  });
  eq(synth.roleLimit("RL", "2026-11-20"), 20, "role limit from the primary resource");
  return `ROL-QC 16 → 24 h/d; role with no limits = ${synth.roleLimit("RL", "2026-11-20")} h/d from its primary resource`;
});

/* ----------------------------------------------- assignment rules (p.219–223) */

check("R11", "Rate Source must match what is assigned to the activity (p.222)", () => {
  // A100 has resources only, A310 has a role only, A300 has both.
  eq(demo.rowsOf("A100").every((r) => r.kind === "resource"), true, "A100 resources only");
  eq(demo.validateRow({ activity: "A100", kind: "resource", ref: "RES-ENG", rateSource: "role" }).ok, false, "role source with no role assigned");
  eq(demo.validateRow({ activity: "A100", kind: "resource", ref: "RES-ENG", rateSource: "resource" }).ok, true, "resource source");
  eq(demo.validateRow({ activity: "A100", kind: "resource", ref: "RES-ENG", rateSource: "override" }).ok, true, "override");
  eq(demo.validateRow({ activity: "A310", kind: "role", ref: "ROL-QC", rateSource: "resource" }).ok, false, "resource source with no resource assigned");
  eq(demo.validateRow({ activity: "A300", kind: "role", ref: "ROL-QC", rateSource: "role" }).ok, true, "role source where both exist");
  return "3 accepts, 2 refusals";
});

check("R12", "Rate Type picks the price column and Override keeps its own price (p.221-222)", () => {
  const std = row("A510", "RES-MEP");
  eq(std.rateType, "overtime", "A510 uses the overtime rate");
  const overtime = demo.priceOn(std, "2027-05-01").price;
  const standard = demo.priceOn({ ...std, rateType: "standard" }, "2027-05-01").price;
  if (overtime <= standard) throw new Error(`overtime ${overtime} not above standard ${standard}`);
  const over = demo.priceOn({ activity: "A510", kind: "resource", ref: "RES-MEP", perTime: 8, rateSource: "override", overridePrice: 137 }, "2027-05-01");
  eq(over.price, 137, "override price");
  eq(over.source, "override", "override source");
  eq(demo.priceOn(row("A230", "RES-RIG"), "2026-11-02").rateType, "contract", "contract rate type on A230");
  return `standard ${standard}, overtime ${overtime}, override 137`;
});

check("R13", "Assignment cost rolls up by kind with expenses kept out (p.171, p.223)", () => {
  const t = demo.totalsOf("A220");
  eq(t.rows, 3, "rows on A220");
  eq(t.byKind.labor, demo.costOf(row("A220", "RES-PILE")), "labor roll-up");
  eq(t.byKind.nonlabor, demo.costOf(row("A220", "RES-RIG")), "nonlabor roll-up");
  eq(t.byKind.material, demo.costOf(row("A220", "RES-CONC")), "material roll-up");
  eq(t.cost, t.byKind.labor + t.byKind.nonlabor + t.byKind.material + t.byKind.role, "total cost");
  eq(Object.keys(t.byUnit).sort().join(","), "h,m³", "units kept per unit of measure");
  const roleOnly = demo.totalsOf("A310");
  eq(roleOnly.byKind.role, demo.costOf(row("A310", "ROL-QC")), "role-only activity costs as role");
  return `A220 ${t.rows} rows, cost ${t.cost}, units ${JSON.stringify(t.byUnit)}`;
});

/* --------------------------------------------------- usage and leveling (p.299) */

check("R14", "Leveling compares demand with Max Units/Time per period (p.299)", () => {
  const nov = demo.profile("RES-PILE").find((p) => p.month === "2026-11");
  eq(nov.workdays, 21, "November working days");
  eq(nov.units, 48 * 21, "demand at 48h/d");
  eq(nov.capacity, 48 * 21, "capacity from the limit");
  eq(nov.over, 0, "fully booked is not over-allocated");
  const rig = demo.profile("RES-RIG").find((p) => p.month === "2026-11");
  eq(rig.capacity, 8 * 21, "rig capacity 8h/d");
  eq(rig.over, rig.units - rig.capacity, "rig over-allocation");
  if (rig.over <= 0) throw new Error("expected an over-allocated month for RES-RIG");
  const over = demo.overloaded();
  if (!over.some((o) => o.id === "RES-RIG")) throw new Error("RES-RIG missing from the overload list");
  return `RES-PILE 1008/1008 over 0; RES-RIG ${rig.units}/${rig.capacity} over ${rig.over}`;
});

check("R15", "Material demand is a quantity over time, never a units/time overload (p.171, p.299)", () => {
  const conc = demo.profile("RES-CONC");
  const total = conc.reduce((a, p) => a + p.units, 0);
  eq(Math.round(total), 1480, "all concrete units are booked across the buckets");
  if (conc.some((p) => p.over > 0)) throw new Error("material reported as over-allocated");
  if (conc.some((p) => p.capacity !== null)) throw new Error("material has a units/time capacity");
  const spread = conc.filter((p) => p.units > 0).length;
  if (spread < 2) throw new Error("quantity did not spread across the activity duration");
  return `1480 m³ spread over ${spread} buckets, no overload reported`;
});

check("R16", "The resource calendar drives availability, so a calendar change moves demand (p.161-163, p.174)", () => {
  const pile = demo.of("RES-PILE");
  const before = demo.profile("RES-PILE").find((p) => p.month === "2026-11");
  const switched = resourceBook({
    resources: D.resources.map((r) => (r.id === "RES-PILE" ? { ...r, calendar: "CAL-R-2" } : r)),
    roles: D.roles, assignments: D.resourceAssignments, activities: D.activities,
    calendars: D.calendars, defaultCalendar: D.DEFAULT_PROJECT_CALENDAR, defaultPrice: D.DEFAULT_RESOURCE_PRICE_PER_UNIT,
  }).profile("RES-PILE").find((p) => p.month === "2026-11");
  if (switched.workdays >= before.workdays) throw new Error(`personal 4-day calendar did not reduce availability: ${switched.workdays} vs ${before.workdays}`);
  eq(switched.capacity, pile.maxPerTime * switched.workdays, "capacity follows the new calendar");
  return `5-day crew calendar ${before.workdays} days → 4-day personal calendar ${switched.workdays} days in Nov`;
});

check("R17", "Usage spreadsheet uses one price per window; the Resources tab sums rates over time (p.181 note)", () => {
  const u = demo.usage(["RES-PILE"], { granularity: "month" });
  const nov = u.rows[0].cells.find((c) => c.month === "2026-11");
  eq(nov.units, 1008, "November units");
  eq(nov.cost, 1008 * 72, "spreadsheet price at the window start");
  const weeks = demo.usage(["RES-PILE"], { granularity: "week" }).buckets.length;
  const months = u.buckets.length;
  if (!(weeks > months)) throw new Error(`week buckets ${weeks} not finer than month ${months}`);
  const util = row("A230", "RES-UTIL");
  if (demo.costOf(util) === demo.unitsOf(util) * 88) throw new Error("assignment cost ignored the rate change");
  const dec = demo.usage(["RES-UTIL"], { granularity: "month" }).rows[0].cells.find((c) => c.month === "2026-12");
  eq(dec.cost, dec.units * 96, "the spreadsheet uses the December price for the whole bucket");
  return `${months} month buckets, ${weeks} week buckets; assignment cost ${demo.costOf(util)} ≠ units × start price; Dec bucket ${dec.units} × 96`;
});

/* ------------------------------------------------------------- validation (p.171-176) */

check("R18", "Add Resource refuses a duplicate ID, a missing name, a bad type and a material without a unit (p.171, p.177-178)", () => {
  const base = { id: "RES-Z", name: { en: "Survey Crew", fa: "نقشه‌برداری" }, type: "labor", perTimeUnit: "h/d", maxPerTime: 8, rates: [], limits: [], roles: [] };
  eq(demo.validateResource(base).ok, true, "valid new resource");
  eq(demo.validateResource({ ...base, id: "res-pile" }).error, "duplicate", "duplicate id (case-insensitive)");
  eq(demo.validateResource({ ...base, id: "" }).error, "resId", "blank id");
  eq(demo.validateResource({ ...base, name: { en: " ", fa: " " } }).error, "name", "blank name");
  eq(demo.validateResource({ ...base, type: "vendor" }).error, "type", "unknown type");
  eq(demo.validateResource({ ...base, type: "material", perTimeUnit: "" }).error, "uom", "material without a unit of measure");
  eq(demo.validateResource({ ...base, maxPerTime: -1 }).error, "max", "negative limit");
  eq(demo.validateResource({ ...base, parent: "NOPE" }).error, "parent", "unknown parent");
  eq(demo.validateResource({ ...base, rates: [{ price: { standard: 5 } }] }).error, "rateDate", "price row without an effective date");
  return "9 of 10 refused";
});

check("R19", "Delete Resource reports the assignments and the cost that move to the parent (p.176, p.185)", () => {
  const w = demo.wouldDelete("RES-PILE");
  eq(w.assignments, 1, "RES-PILE assignments");
  eq(w.activities.join(","), "A220", "activities affected");
  eq(w.cost, demo.costOf(row("A220", "RES-PILE")), "cost that moves");
  eq(demo.wouldDelete("RES-CIV").children.sort().join(","), D.resources.filter((r) => r.parent === "RES-CIV").map((r) => r.id).sort().join(","), "node children");
  const role = demo.wouldDelete("ROL-QC");
  if (!role.assignments) throw new Error("role deletion reports nothing to merge");
  return `RES-PILE: ${w.assignments} assignment on ${w.activities.join(",")} worth ${w.cost}; ROL-QC: ${role.assignments}`;
});

check("R20", "A resource shift must total 24 hours with hourly segments of at least one hour (p.173)", () => {
  eq(demo.validateShift(D.resourceShifts[0]).ok, true, "shipped day shift");
  eq(D.resourceShifts.reduce((a, s) => a + s.segments.reduce((x, y) => x + y.hours, 0), 0), 48, "both shipped shifts total 24h");
  eq(demo.validateShift({ name: { en: "Short" }, segments: [{ start: "08:00", hours: 16 }, { start: "00:00", hours: 7 }] }).error, "hours", "23 hours refused");
  eq(demo.validateShift({ name: { en: "Half" }, segments: [{ start: "08:30", hours: 24 }] }).error, "segmentStart", "half-hour start refused");
  eq(demo.validateShift({ name: { en: "Tiny" }, segments: [{ start: "08:00", hours: 0.5 }, { start: "09:00", hours: 23.5 }] }).error, "segmentHours", "sub-hour segment refused");
  eq(demo.validateShift({ name: { en: "Empty" }, segments: [] }).error, "segments", "no segments");
  eq(demo.validateShift({ name: { en: "" }, segments: [{ start: "00:00", hours: 24 }] }).error, "name", "no name");
  return "6 refusals + 2 accepts";
});

/* The Resources window shows one roll-up per row, so a node has to add up its subtree (p.171-172). */
check("R21", "rollup() adds the subtree: a node reports its children's units, cost and activities (p.171-172)", () => {
  const civ = demo.rollup("RES-CIV");
  const kids = demo.descendants("RES-CIV");
  if (kids.length < 3) throw new Error(`descendants=${kids.length}`);
  const own = D.resources.filter((r) => !r.node && kids.includes(r.id))
    .reduce((m, r) => { const x = demo.rollup(r.id); return { units: m.units + x.units, cost: m.cost + x.cost }; }, { units: 0, cost: 0 });
  eq(Math.round(civ.units), Math.round(own.units), "node units = children units");
  eq(civ.cost, own.cost, "node cost = children cost");
  eq(demo.rollup("RES-CIV").assignments, 0 + kids.reduce((a, id) => a + demo.assignmentsOf(id).length, 0), "subtree assignment count");
  const leaf = demo.rollup("RES-PILE");
  eq(leaf.units, demo.unitsOf(row("A220", "RES-PILE")), "leaf roll-up is its own row");
  eq(demo.rollup("NOPE").units, 0, "unknown id is empty, not an error");
  return `RES-CIV ${civ.units} units / ${civ.cost} across ${kids.length} children`;
});

/* The Details → Resources tab is the assignment table itself, so an Add/Remove has to move the
   activity totals with it (p.219-224). Same write path the page performs on the shipped array. */
check("R22", "Add / Remove Resource moves the activity totals by exactly the row it adds or drops (p.219-224)", () => {
  const before = demo.totalsOf("A220");
  const shippedRows = demo.rowsOf("A220").length;
  const shipped = D.resourceAssignments.slice();
  const added = { activity: "A220", kind: "resource", ref: "RES-CRANE", perTime: 6, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "even" };
  if (!demo.validateRow(added).ok) throw new Error("the crane row is refused by the rate-source rule");
  if (demo.rowsOf("A220").some((x) => x.ref === "RES-CRANE")) throw new Error("RES-CRANE is already on A220 in the shipped data");
  D.resourceAssignments.push(added);
  const grown = resourceBook({
    resources: D.resources, roles: D.roles, assignments: D.resourceAssignments, activities: D.activities,
    calendars: D.calendars, defaultCalendar: D.DEFAULT_PROJECT_CALENDAR,
    dataDate: D.DEMO_DATA_DATE, defaultPrice: D.DEFAULT_RESOURCE_PRICE_PER_UNIT,
  });
  const craneRow = grown.rowsOf("A220").find((x) => x.ref === "RES-CRANE");
  const workdays = grown.workdays(act("A220"));
  const after = grown.totalsOf("A220");
  const grownCount = grown.rowsOf("A220").length;
  eq(grownCount, shippedRows + 1, "row count");
  eq(grown.unitsOf(craneRow), 6 * workdays, "crane units = units/time × the activity's working days");
  eq(after.byUnit.h - before.byUnit.h, 6 * workdays, "hours roll-up grows by the row");
  eq(after.cost - before.cost, Math.round(grown.costOf(craneRow)), "cost roll-up grows by the row");
  eq(after.byKind.nonlabor - before.byKind.nonlabor, Math.round(grown.costOf(craneRow)), "and lands in the Nonlabor kind");
  /* Removing it again returns every figure, which is what Undo has to be able to prove. */
  const at = D.resourceAssignments.indexOf(added);
  D.resourceAssignments.splice(at, 1);
  eq(D.resourceAssignments.length, shipped.length, "assignment table restored");
  eq(demo.totalsOf("A220").cost, before.cost, "cost after the row count");
  return `A220 ${shippedRows}→${grownCount} rows on ${workdays} working days: +${grown.unitsOf(craneRow)} h / +${Math.round(grown.costOf(craneRow))}`;
});

/* p.223 — removing a resource from an activity leaves the rest of the rows and their cost. */
check("R23", "Removing one assignment row leaves the other rows' units and cost untouched (p.223)", () => {
  const all = demo.totalsOf("A230");
  const kept = demo.rowsOf("A230").filter((r) => r.ref !== "RES-RIG");
  const sum = kept.reduce((m, r) => ({ units: m.units + demo.unitsOf(r), cost: m.cost + Math.round(demo.costOf(r)) }), { units: 0, cost: 0 });
  const dropped = demo.rowsOf("A230").find((r) => r.ref === "RES-RIG");
  eq(Math.round(sum.cost) + Math.round(demo.costOf(dropped)), all.cost, "remaining + removed = the activity cost");
  eq(Math.round((sum.units + demo.unitsOf(dropped)) * 10) / 10, all.byUnit.h, "remaining + removed = the activity hours");
  return `A230 ${all.rows} rows: RES-RIG carries ${demo.unitsOf(dropped)} h / ${Math.round(demo.costOf(dropped))}, the rest ${sum.units} h / ${sum.cost}`;
});

/* p.219 / p.224 — the Assign-by-Role dialog has to be able to create the *first* role row on an
   activity: the row's own kind is what makes a Role rate source available, so validateRow may not
   require a role row that does not exist yet. p.222 still refuses a source the activity can never
   provide (a resource row pointing at Role on an activity with no roles). */
check("R24", "A first role assignment is accepted and priced from the role's own rate table (p.219, p.224)", () => {
  const roleRow = { activity: "A220", kind: "role", ref: "ROL-QC", perTime: 2, rateType: "standard", rateSource: "role", role: "ROL-QC", curve: "even" };
  eq(demo.validateRow(roleRow).ok, true, "the role row satisfies its own Role rate source");
  eq(demo.validateRow({ activity: "A220", kind: "resource", ref: "RES-PILE", rateSource: "role" }).ok, false, "a resource row still needs an existing role row");
  const qc = D.roles.find((r) => r.id === "ROL-QC");
  if (!qc || !(qc.rates || [])[0]) throw new Error("ROL-QC has no rate table in the shipped data");
  const shipped = D.resourceAssignments.slice();
  D.resourceAssignments.push(roleRow);
  const grown = resourceBook({
    resources: D.resources, roles: D.roles, assignments: D.resourceAssignments, activities: D.activities,
    calendars: D.calendars, defaultCalendar: D.DEFAULT_PROJECT_CALENDAR,
    dataDate: D.DEMO_DATA_DATE, defaultPrice: D.DEFAULT_RESOURCE_PRICE_PER_UNIT,
  });
  const made = grown.rowsOf("A220").find((x) => x.kind === "role" && x.ref === "ROL-QC");
  const workdays = grown.workdays(act("A220"));
  const price = grown.priceOn(made, act("A220").start).price;
  const totals = grown.totalsOf("A220");
  eq(grown.unitsOf(made), 2 * workdays, "role units = units/time × the activity's working days");
  eq(Math.round(grown.costOf(made)), Math.round(2 * workdays * price), "role cost comes from the role's rate table");
  eq(price, qc.rates[0].price.standard, "and it is the role's standard rate, not a resource rate");
  eq(totals.byKind.role, Math.round(grown.costOf(made)), "the role kind in the totals is the role row");
  D.resourceAssignments.splice(D.resourceAssignments.indexOf(roleRow), 1);
  eq(D.resourceAssignments.length, shipped.length, "assignment table restored");
  eq(demo.totalsOf("A220").byKind.role, 0, "A220 has no role cost before the row is added");
  return `A220 +ROL-QC ${2 * workdays} h @ ${price} = ${Math.round(grown.costOf(made))} on ${workdays} working days`;
});

const pass = cases.filter((c) => c.pass).length;
const out = {
  generatedAt: new Date().toISOString(),
  engine: "design/cubi-prototype/assets/js/resources.js",
  run: "node docs/branding/design-system/evidence/engineering-resource-tests.mjs",
  pass,
  total: cases.length,
  demo: {
    resources: D.resources.length,
    roles: D.roles.length,
    assignments: D.resourceAssignments.length,
    overloaded: demo.overloaded().map((o) => ({ id: o.id, month: o.month, units: o.units, capacity: o.capacity, over: o.over })),
    profiles: Object.fromEntries(["RES-PILE", "RES-RIG", "RES-ENG", "ROL-QC", "RES-CONC"].map((id) => [id, demo.profile(id)])),
    a220: demo.totalsOf("A220"),
  },
  cases,
};
fs.writeFileSync(path.join(here, "engineering-resource-tests-2026-12-05.json"), JSON.stringify(out, null, 2) + "\n");
for (const c of cases) console.log(`${c.pass ? "pass" : "FAIL"}  ${c.id}  ${c.name} — ${c.detail}`);
console.log(`\n${pass}/${cases.length} Resources model checks pass`);
process.exit(pass === cases.length ? 0 : 1);
