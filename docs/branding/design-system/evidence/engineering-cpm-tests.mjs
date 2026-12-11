/* ==========================================================================
   CUBI prototype — CPM logic tests (no browser, no install)
   Run with:  node docs/branding/design-system/evidence/engineering-cpm-tests.mjs
   Writes engineering-cpm-tests-2026-12-05.json next to this file and exits
   non-zero if any case fails. These are the *logic* tests: they exercise the
   pure engine directly, separately from the in-page UI checks (A84+).
   ========================================================================== */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  addWork, addCal, workdaysBetween, nextWorkday,
  computeSchedule, validateLink, reaches, logicReport,
} from "../../../../design/cubi-prototype/assets/js/cpm.js";
import { activities, links } from "../../../../design/cubi-prototype/assets/js/data.js";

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

const A = (id, duration) => ({ id, duration });
const L = (from, to, type = "FS", lag = 0, cal = "project") => ({ from, to, type, lag, cal });

check("C01", "FS: successor starts the next working day after the finish", () => {
  const s = computeSchedule([A("A", 3), A("B", 2)], [L("A", "B")], { start: "2026-09-21" });
  eq(s.byId.A.ef, "2026-09-23", "A.EF");
  eq(s.byId.B.es, "2026-09-24", "B.ES");
  eq(s.byId.B.ef, "2026-09-25", "B.EF");
  return "A 09-21→09-23, B 09-24→09-25";
});

check("C02", "FS +2 lag skips two more working days", () => {
  const s = computeSchedule([A("A", 3), A("B", 2)], [L("A", "B", "FS", 2)], { start: "2026-09-21" });
  eq(s.byId.B.es, "2026-09-28", "B.ES");
  return "B.ES=09-28 (Mon)";
});

check("C03", "FS −1 lead lets the successor start on the predecessor's finish day", () => {
  const s = computeSchedule([A("A", 3), A("B", 2)], [L("A", "B", "FS", -1)], { start: "2026-09-21" });
  eq(s.byId.B.es, "2026-09-23", "B.ES");
  return "B.ES=09-23";
});

check("C04", "SS +2 ties the successor start to the predecessor start", () => {
  const s = computeSchedule([A("A", 5), A("B", 2)], [L("A", "B", "SS", 2)], { start: "2026-09-21" });
  eq(s.byId.B.es, "2026-09-23", "B.ES");
  return "B.ES=09-23";
});

check("C05", "FF 0 ties the successor finish to the predecessor finish", () => {
  const s = computeSchedule([A("A", 3), A("B", 2)], [L("A", "B", "FF", 0)], { start: "2026-09-21" });
  eq(s.byId.A.ef, "2026-09-23", "A.EF");
  eq(s.byId.B.ef, "2026-09-23", "B.EF");
  eq(s.byId.B.es, "2026-09-22", "B.ES");
  return "B 09-22→09-23 ends with A";
});

check("C06", "SF 0 ties the successor finish to the predecessor start", () => {
  const s = computeSchedule([A("A", 3), A("B", 2)], [L("A", "B", "SF", 0)], { start: "2026-09-21" });
  eq(s.byId.B.ef, "2026-09-21", "B.EF");
  eq(s.byId.B.es, "2026-09-18", "B.ES");
  return "B ends on A's start (09-18→09-21)";
});

check("C07", "Backward pass: free branch carries float, the driving chain is critical", () => {
  const s = computeSchedule(
    [A("A", 2), A("B", 2), A("C", 1), A("D", 2)],
    [L("A", "B"), L("B", "D"), L("A", "C")],
    { start: "2026-09-21" },
  );
  eq(s.byId.D.ef, "2026-09-28", "D.EF");
  eq(s.byId.C.tf, 3, "C.TF");
  eq(s.byId.C.critical, false, "C.critical");
  eq(s.byId.B.tf, 0, "B.TF");
  eq(s.byId.A.critical, true, "A.critical");
  return "C float=3, A/B/D critical";
});

check("C15", "Backward pass honours an SS bound on the predecessor's late finish", () => {
  const s = computeSchedule([A("A", 4), A("B", 4)], [L("A", "B", "SS", 2)], { start: "2026-09-21" });
  eq(s.byId.B.es, "2026-09-23", "B.ES");
  eq(s.byId.A.lf, "2026-09-24", "A.LF");
  eq(s.byId.A.ls, "2026-09-21", "A.LS");
  eq(s.byId.A.tf, 0, "A.TF");
  return "A late window 09-21→09-24, float 0";
});

check("C08", "A cycle is reported instead of a schedule", () => {  const s = computeSchedule([A("A", 1), A("B", 1)], [L("A", "B"), L("B", "A")], { start: "2026-09-21" });
  eq(s.ok, false, "ok");
  if (!s.cycle.includes("A") || !s.cycle.includes("B")) throw new Error(`cycle=${s.cycle}`);
  return `cycle=${s.cycle.join("→")}`;
});

check("C09", "Validation refuses self, duplicate, cycle, bad type, bad lag, bad calendar", () => {
  const base = [L("A", "B")];
  eq(validateLink(base, { from: "A", to: "A" }).error, "self", "self");
  eq(validateLink(base, { from: "A", to: "B" }).error, "duplicate", "duplicate");
  eq(validateLink(base, { from: "B", to: "A" }).error, "cycle", "cycle");
  eq(validateLink(base, { from: "A", to: "C", type: "XX" }).error, "type", "type");
  eq(validateLink(base, { from: "A", to: "C", lag: 366 }).error, "lag", "lag>365");
  eq(validateLink(base, { from: "A", to: "C", lag: 1.5 }).error, "lag", "lag float");
  eq(validateLink(base, { from: "A", to: "C", cal: "moon" }).error, "calendar", "calendar");
  eq(validateLink(base, { from: "A", to: "C" }).ok, true, "valid");
  return "7 refusals + 1 accept";
});

check("C10", "A 24h lag calendar counts calendar days, then the start normalises to a workday", () => {
  const project = computeSchedule([A("A", 2), A("B", 2)], [L("A", "B", "FS", 4, "project")], { start: "2026-09-21" });
  const hours = computeSchedule([A("A", 2), A("B", 2)], [L("A", "B", "FS", 4, "24h")], { start: "2026-09-21" });
  eq(project.byId.B.es, "2026-09-29", "project calendar");
  eq(hours.byId.B.es, "2026-09-28", "24h calendar");
  return `project=09-29, 24h=09-28`;
});

check("C11", "Date helpers stay on the 5-day week and round-trip", () => {
  eq(addWork("2026-09-25", 1), "2026-09-28", "Fri +1");
  eq(addWork("2026-09-28", -1), "2026-09-25", "Mon −1");
  eq(addCal("2026-09-25", 1), "2026-09-26", "Fri +1 calendar");
  eq(nextWorkday("2026-09-27"), "2026-09-28", "Sun → Mon");
  eq(workdaysBetween("2026-09-21", "2026-09-28"), 5, "Mon→Mon");
  return "5 assertions";
});

const anchors = Object.fromEntries(activities.filter((a) => !links.some((l) => l.to === a.id)).map((a) => [a.id, a.start]));
const demo = computeSchedule(activities, links, { start: "2026-09-21", anchors });
const report = logicReport(demo, activities);

check("C12", "Demo project: every activity is scheduled and the start dates are workdays", () => {
  eq(demo.ok, true, "ok");
  eq(Object.keys(demo.byId).length, 17, "activities");
  const weekdays = Object.values(demo.byId).every((c) => nextWorkday(c.es) === c.es && nextWorkday(c.ef) === c.ef);
  eq(weekdays, true, "all starts/finishes on workdays");
  if (!(demo.projectFinish > "2027-01-01")) throw new Error(`projectFinish=${demo.projectFinish}`);
  return `finish=${demo.projectFinish}`;
});

check("C13", "Demo project: the critical chain runs to the milestone and float is consistent", () => {
  const m = demo.byId.M700;
  eq(m.critical, true, "M700 critical");
  eq(m.tf, 0, "M700 float");
  const negative = Object.entries(demo.byId).filter(([, c]) => c.tf < 0);
  eq(negative.length, 0, "no negative float");
  return `critical=${Object.values(demo.byId).filter((c) => c.critical).map((c) => c.id).join(",")}`;
});

check("C14", "Demo project: the stored dates are checked for logic conflicts instead of assumed", () => {
  if (!report.checked) throw new Error("nothing checked");
  if (report.conflicts.length < 3) throw new Error(`expected several stored starts before their logical start, got ${report.conflicts.length}`);
  if (!report.conflicts.some((c) => c.id === "A500")) throw new Error(`A500 not reported: ${report.conflicts.map((c) => c.id).join(",")}`);
  return `conflicts=${report.conflicts.length} (${report.conflicts.map((c) => `${c.id}+${c.days}d`).join(", ")})`;
});

const pass = cases.filter((c) => c.pass).length;
const out = {
  generatedAt: new Date().toISOString(),
  engine: "design/cubi-prototype/assets/js/cpm.js",
  run: "node docs/branding/design-system/evidence/engineering-cpm-tests.mjs",
  pass,
  total: cases.length,
  demo: {
    projectFinish: demo.projectFinish,
    order: demo.order,
    float: Object.fromEntries(Object.entries(demo.byId).map(([id, c]) => [id, { es: c.es, ef: c.ef, ls: c.ls, lf: c.lf, tf: c.tf, critical: c.critical }])),
    logic: report,
  },
  cases,
};
fs.writeFileSync(path.join(here, "engineering-cpm-tests-2026-12-05.json"), JSON.stringify(out, null, 2) + "\n");
for (const c of cases) console.log(`${c.pass ? "pass" : "FAIL"}  ${c.id}  ${c.name} — ${c.detail}`);
console.log(`\n${pass}/${cases.length} CPM logic checks pass`);
process.exit(pass === cases.length ? 0 : 1);
