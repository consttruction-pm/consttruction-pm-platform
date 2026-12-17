// Corrects the witness citation in the four TOOLS-005 ledger rows of help-topic-verdicts.tsv. The rows shipped
// through #2486 still name only runs 2 and 4 on head 84198e7c9; ten runs were executed and the last green one ran
// against a later head, so the citation understates its own evidence. Every number in the replacement sentence is
// counted here from the committed witness reports and from git, not typed: how many reports are green, how many
// distinct heads they ran on, whether each run used its own disposable database, whether this unit's files are the
// same blobs on the witness head as on landed main, and how many unrelated code paths moved in between.
//
// usage: node tools005-fix-witness-citation.mjs [--apply]
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, readdirSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const LEDGER = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";
const WITNESS_HEAD = "46be9d007f46d4b98f345e7f822073c362e15baf";
const LANDED_MAIN = "10936dc0b5c985fad59128731798f805bcfe99a4";
// The paths the four rows cite as their implementation, so the identity claim covers exactly what the row asserts.
const UNIT_PATHS = [
  "src/construction_pm/summarize.py",
  "src/construction_pm/summarize_persistence.py",
  "src/construction_pm/summarize_postgres.py",
  "src/construction_pm/p6_summarize_periods.py",
  "src/construction_pm/administration_persistence.py",
  "src/construction_pm/http/project_lifecycle_routes.py",
  "src/construction_pm/deployment/migrations.py",
  "apps/web/src/workspace-administration.ts",
  "apps/web/src/workspace-dialogs.ts",
  "apps/web/src/workspace-summarize.ts",
  "apps/web/e2e/tools005-summary-periods-v26.mjs",
];
const apply = process.argv.slice(2).includes("--apply");
const git = (a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8" }).replace(/\r\n/g, "\n").trim();

// --- count the witness series from the reports themselves ----------------------
const reports = [];
const dir = `${ROOT}/${BUNDLE}`;
const names = readdirSync(dir).filter((n) => /^witness-report-run\d+(-attemptA-red)?\.json$/.test(n));
for (const n of names) {
  const j = JSON.parse(readFileSync(`${dir}/${n}`, "utf8"));
  const scen = j.scenarios || [];
  const failed = scen.filter((s) => s.pass === false || s.ok === false || (s.status && s.status !== "pass"));
  reports.push({
    file: n,
    run: (n.match(/run(\d+)/) || [])[1],
    attemptA: /attemptA/.test(n),
    head: j.gitHead,
    scenarios: scen.length,
    failed: failed.length,
    db: (j.isolation && (j.isolation.database || j.isolation.db || j.isolation.sqlite)) || "",
  });
}
if (!reports.length) throw new Error("no witness reports found — nothing to count");
const green = reports.filter((r) => !r.attemptA && r.failed === 0 && r.scenarios > 0);
const reds = reports.filter((r) => r.attemptA || r.failed > 0);
if (!green.length) throw new Error(`no green witness report among ${reports.length} — refusing to write a green citation`);
const runNumbers = green.map((r) => Number(r.run)).sort((a, b) => a - b);
const heads = [...new Set(green.map((r) => r.head))];
const dbs = green.map((r) => r.db).filter(Boolean);
if (new Set(dbs).size !== dbs.length) throw new Error(`two green runs share a database path (${dbs.length} reports, ${new Set(dbs).size} distinct): ${dbs.join(" | ")}`);
if (green.some((r) => r.scenarios !== 8)) throw new Error(`a green report is not 8 scenarios: ${JSON.stringify(green.filter((r) => r.scenarios !== 8).map((r) => r.file))}`);
const last = green.reduce((a, b) => (Number(a.run) >= Number(b.run) ? a : b));

// --- identity of the unit's files between the last witness head and landed main -
const blob = (rev, p) => {
  try { return execFileSync("git", ["-C", ROOT, "rev-parse", "-q", "--verify", `${rev}:${p}`], { encoding: "utf8" }).trim(); }
  catch { return ""; }
};
const same = UNIT_PATHS.filter((p) => {
  const a = blob(WITNESS_HEAD, p), b = blob(LANDED_MAIN, p);
  if (!a || !b) throw new Error(`${p} missing at one of the two revs (witness=${a.slice(0, 9)} landed=${b.slice(0, 9)})`);
  return a === b;
});
const movedCode = git(["diff", "--name-only", WITNESS_HEAD, LANDED_MAIN, "--", "src", "tests", "apps/web"]).split("\n").filter(Boolean);
const movedUnit = movedCode.filter((p) => UNIT_PATHS.includes(p));
if (movedUnit.length) throw new Error(`a unit path moved between the witness head and landed main: ${movedUnit.join(", ")}`);

// --- the replacement sentence --------------------------------------------------
const NEW =
  `Witness: apps/web/e2e/tools005-summary-periods-v26.mjs — ${green.length} green reports (runs ${runNumbers.join(", ")}), ` +
  `each 8/8 scenarios against its own disposable SQLite database (${new Set(dbs).size} distinct database files across them), ` +
  `on ${heads.length} distinct branch heads; the last is run ${last.run} on head ${last.head.slice(0, 9)}, where all ` +
  `${same.length} of ${UNIT_PATHS.length} paths this row cites are the same blob as on the landed main ${LANDED_MAIN.slice(0, 9)} ` +
  `(${movedCode.length} unrelated src/tests paths differ only because main gained other units in between). ` +
  `${reds.length} aborted attempt-A run${reds.length === 1 ? "" : "s"} ${reds.map((r) => `(${r.file.replace("witness-report-", "").replace(".json", "")})`).join(" ")} stay archived as reds rather than deleted. ` +
  `Records in ${BUNDLE}/.`;

// --count-only stops after the measurement. Once the replacement has been applied the anchors are gone by design, so
// without this mode the series cannot be recounted from the committed tool — and a citation that can only be produced
// once is a citation that cannot be audited later.
const countLine = `green_reports=${green.length} runs=${runNumbers.join("/")} distinct_heads=${heads.length} distinct_dbs=${new Set(dbs).size} red_reports=${reds.length} unit_paths_identical=${same.length}/${UNIT_PATHS.length} unrelated_moved=${movedCode.length} last_head=${last.head.slice(0, 9)} last_run=${last.run}`;
if (process.argv.slice(2).includes("--count-only")) { console.log(countLine); process.exit(0); }

const ANCHORS = [
  "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 scenarios green on head 84198e7c9, runs 2 and 4 against separate disposable SQLite databases, records in docs/workspace/evidence/tools005-summary-periods-2026-12-16/.",
  "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 green on head 84198e7c9, docs/workspace/evidence/tools005-summary-periods-2026-12-16/.",
  "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 green on head 84198e7c9, runs 2 and 4 on separate disposable SQLite databases, docs/workspace/evidence/tools005-summary-periods-2026-12-16/.",
  "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 scenarios green on head 84198e7c9 (runs 2 and 4 on separate disposable SQLite databases), docs/workspace/evidence/tools005-summary-periods-2026-12-16/.",
];
const p = `${ROOT}/${LEDGER}`;
let text = readFileSync(p, "utf8").replace(/\r\n/g, "\n");
for (const a of ANCHORS) {
  const hits = text.split(a).length - 1;
  if (hits !== 1) throw new Error(`anchor matched ${hits} times, need exactly 1: ${a.slice(0, 90)}…`);
  text = text.split(a).join(NEW);
}
const staleLeft = (text.match(/84198e7c9/g) || []).length;
console.log(`${countLine} stale_head_mentions_left=${staleLeft} new_len=${NEW.length} apply=${apply}`);
if (!apply) { console.log("dry run; pass --apply to write " + LEDGER); process.exit(0); }
writeFileSync(p, text, "utf8");
console.log(`wrote=${LEDGER}`);
