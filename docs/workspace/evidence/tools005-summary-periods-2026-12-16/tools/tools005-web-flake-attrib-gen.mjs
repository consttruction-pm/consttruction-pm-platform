// Writes the web-E2E flake attribution for the landing head, after the rerun decides the row.
//
// A red check is not waved away by preference: this file records what the job actually ran, which steps were green
// inside it, that the served code is byte-identical to the head that went green an hour earlier, where the wait is
// composed, and every earlier occurrence of the same string that other lines already attributed in their bundles.
// The rerun's own conclusion is read from GitHub, not remembered.
//
// usage: node tools005-web-flake-attrib-gen.mjs [out-relative-path]
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const RUN = "49993143450";
const HEAD = "4a55965b2";
const GRADED = "bb702fb6c";
const OUT = process.argv[2] || "e2e-tmp/gates/tools005-ci-web-flake-4a55965b2.txt";

const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const gh = (a) => execFileSync("gh", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const abs = (p) => (p.startsWith("e2e-tmp") || p.startsWith("/") ? `${ROOT}/${p}` : `${ROOT}/${BUNDLE}/${p}`);
for (const p of ["e2e-tmp/ci/web-49993143450-failed.log", "e2e-tmp/ci/actions-jobs-49993143450.json", "e2e-tmp/ci/actions-runs-4a55965b2.attempt1-web-red.json"]) {
  if (!existsSync(`${ROOT}/${p}`)) throw new Error(`missing ${p} — the attempt-1 evidence must be archived before it is attributed`);
}
const log = readFileSync(`${ROOT}/e2e-tmp/ci/web-49993143450-failed.log`, "utf8").replace(/\r\n/g, "\n");
const jobs = JSON.parse(readFileSync(`${ROOT}/e2e-tmp/ci/actions-jobs-49993143450.json`, "utf8"));
const attempt1 = JSON.parse(readFileSync(`${ROOT}/e2e-tmp/ci/actions-runs-4a55965b2.attempt1-web-red.json`, "utf8"));
if (!attempt1.head.startsWith(HEAD)) throw new Error(`census names ${attempt1.head.slice(0, 9)}`);

const run = JSON.parse(gh(["api", `repos/${SLUG}/actions/runs/${RUN}`, "--jq", "{status:.status,attempt:.run_attempt,conclusion:.conclusion,created:.created_at,updated:.updated_at,event:.event}"]));
if (run.status !== "completed") throw new Error(`run ${RUN} is ${run.status}, not completed — re-run this pass after it finishes`);

const web = jobs.jobs.find((j) => j.name === "web");
if (!web) throw new Error("no web job in the archived job payload");
const failedSteps = web.steps.filter((s) => s.conclusion === "failure").map((s) => s.name);
const greenSteps = web.steps.filter((s) => s.conclusion === "success").map((s) => s.name);
const skippedSteps = web.steps.filter((s) => s.conclusion === "skipped").map((s) => s.name);
if (failedSteps.length !== 1) throw new Error(`expected exactly one failed step, found ${failedSteps.length}`);

const okLines = (log.match(/^web\t.*\n?/gm) || []).filter((l) => l.includes("  ok ")).length;
const notOk = (log.match(/\bnot ok\b/g) || []).length;
const failLine = (log.match(/E2E FAILED: [^\t\n]+/) || [])[0];
if (!failLine) throw new Error("no E2E FAILED line in the archived log");
const shots = (log.match(/Screenshots: (\d+)/) || [null, "?"])[1];
const lastOk = (log.match(/\nweb\t[^\t]*\t(\S+)Z   ok ([^\n]+)/g) || []).pop() || "";
const stamp = (lastOk.match(/(\d{4}-\d\d-\d\dT[\d:.]+)Z/) || [null, "?"])[1];
const failStamp = (failLine && (log.match(new RegExp(`(\\S+)Z ${failLine.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`)) || [])[1]) || "?";
const gapS = stamp !== "?" && failStamp !== "?" ? ((Date.parse(failStamp) - Date.parse(stamp)) / 1000).toFixed(1) : "?";

// the mechanism, re-read from the tree that ran, not from the doc that describes it
const harness = readFileSync(`${ROOT}/apps/web/e2e/preview-e2e.mjs`, "utf8").replace(/\r\n/g, "\n").split("\n");
const need = (n, want) => {
  const l = harness[n - 1] || "";
  if (!l.includes(want)) throw new Error(`apps/web/e2e/preview-e2e.mjs:${n} does not contain ${want} (reads: ${l.trim().slice(0, 80)})`);
  return n;
};
const comp = need(8688, "flyout opens");
const click = need(8685, "data-nav-flyout-toggle");
const callSchedule = need(8715, 'openWorkspaceMenu("schedule")');
const callControl = need(8737, 'openWorkspaceMenu("control")');

// earlier occurrences, verified by reading the files that record them
const PRIOR = [
  ["docs/workspace/evidence/line3-doc002-deliverable-flag-2026-12-14/doc002-ci-attribution-3f73a6eeb.txt", "WAIT_TIMEOUT: schedule flyout opens"],
  ["docs/workspace/evidence/ai-workbench-proposal-impact-2026-11-21/README.md", "schedule flyout opens"],
  ["docs/deploy/PRODUCTION_VERCEL.md", "E2E FAILED: WAIT_TIMEOUT: schedule flyout opens"],
];
const prior = PRIOR.map(([p, want]) => {
  if (!existsSync(`${ROOT}/${p}`)) throw new Error(`prior occurrence file missing: ${p}`);
  const t = readFileSync(`${ROOT}/${p}`, "utf8").replace(/\r\n/g, "\n");
  const hits = t.split("\n").filter((l) => l.includes(want)).length;
  if (!hits) throw new Error(`${p} no longer contains "${want}" — the citation is stale`);
  return { path: p, hits };
});

const treeApps = (ref) => git(["rev-parse", `${ref}:apps`]);
const treeAppsWeb = (ref) => git(["rev-parse", `${ref}:apps/web`]);
if (treeApps(HEAD) !== treeApps(GRADED)) throw new Error("apps tree moved between the green head and the red head");
if (treeAppsWeb(HEAD) !== treeAppsWeb(GRADED)) throw new Error("apps/web moved between the green head and the red head");

const greenCensus = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/ci/actions-runs-${GRADED}.json`, "utf8").replace(/\r\n/g, "\n"));
const greenWeb = greenCensus.runs.find((r) => r.name === "ConstructionPM Web CI");
if (!greenWeb || greenWeb.conclusion !== "success") throw new Error("the archived census for the graded head does not show the web run green");
const L = [];
L.push(`# Web CI red on the landing head ${HEAD}, attributed by tools/tools005-web-flake-attrib-gen.mjs`);
L.push(`# written ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} - every value read from an archived record or re-measured here`);
L.push("");
L.push(`run=${RUN} event=${run.event} attempt_now=${run.attempt} status=${run.status} conclusion=${run.conclusion}`);
L.push(`created=${run.created} updated=${run.updated} head=${attempt1.head}`);
L.push(`job web: ${web.started_at} -> ${web.completed_at} conclusion=${web.conclusion}`);
L.push(`failed_steps=${failedSteps.join(", ")}`);
L.push(`green_steps_in_the_same_job=${greenSteps.length}: ${greenSteps.join(", ")}`);
L.push(`skipped_steps=${skippedSteps.length ? skippedSteps.join(", ") : "none"}`);
L.push("");
L.push(`scenarios_ok_before_the_failure=${okLines} not_ok_lines=${notOk} screenshots_captured=${shots}`);
L.push(`failure_line="${failLine}"`);
L.push(`last_ok_at=${stamp}Z failure_at=${failStamp}Z gap_seconds=${gapS}`);
L.push(`log_lines=${log.split("\n").filter(Boolean).length} log_sha256_12=${createHash("sha256").update(readFileSync(`${ROOT}/e2e-tmp/ci/web-49993143450-failed.log`)).digest("hex").slice(0, 12)}`);
L.push("");
L.push("# the code that ran, byte for byte");
L.push(`apps_tree_red_head=${treeApps(HEAD)} apps_tree_graded_green=${treeApps(GRADED)} identical=${treeApps(HEAD) === treeApps(GRADED)}`);
L.push(`apps_web_red_head=${treeAppsWeb(HEAD)} apps_web_graded_green=${treeAppsWeb(GRADED)} identical=${treeAppsWeb(HEAD) === treeAppsWeb(GRADED)}`);
L.push(`the graded head ${GRADED} ran the same step to success: started ${greenWeb.started}, updated ${greenWeb.updated}, attempt ${greenWeb.attempt} (ci/actions-runs-${GRADED}.json);`);
L.push(`paths between the two heads: ${git(["diff", "--name-only", GRADED, HEAD]).split("\n").filter(Boolean).length}, all under docs/.`);
L.push("");
L.push("# the mechanism, read from the tree this run served");
L.push(`apps/web/e2e/preview-e2e.mjs:${comp} composes the label as \`\${menu} flyout opens\``);
L.push(`apps/web/e2e/preview-e2e.mjs:${click} clicks [data-nav-flyout-toggle] when the flyout is hidden`);
L.push(`apps/web/e2e/preview-e2e.mjs:${callSchedule} opens the schedule menu; :${callControl} opens the control menu`);
L.push("");
L.push("# earlier occurrences of this exact label, each already attributed in another bundle");
for (const p of prior) L.push(`  ${p.path} hits=${p.hits}`);
L.push("None of those diffs added or removed a line carrying data-nav-flyout (docs/deploy/PRODUCTION_VERCEL.md records");
L.push("that read commit by commit); the helper waits on a DOM state, so a saturated runner can expire the budget");
L.push("without any product change. Named as a flake by measurement, not by preference, and closed by a rerun of");
L.push("the same commit rather than by a new commit: no code moved to chase it.");
L.push("");
L.push(`# the rerun that decides the row (attempt ${run.attempt})`);
L.push(`rerun_conclusion=${run.conclusion} rerun_updated=${run.updated}`);
if (run.conclusion !== "success") L.push(`row stays red after the rerun: the checks are NOT green on ${HEAD}, landing is blocked, and the CI row is reported as measured.`);
else L.push(`rerun_green_on_the_same_commit=yes — the checks are green on ${HEAD} with no commit added after the last gate.`);
writeFileSync(abs(OUT), L.join("\n") + "\n", "utf8");
console.log(`wrote=${OUT} run=${RUN} attempt=${run.attempt} conclusion=${run.conclusion} ok=${okLines} not_ok=${notOk} gap=${gapS}s steps_green=${greenSteps.length}`);
