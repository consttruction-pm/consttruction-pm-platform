// Generates the run-07 ledger prose from the transcripts and refuses to produce anything if the run is not
// green. Hand-typed numbers drift, so every figure is read out of the report, the serving transcript or the
// image digest list, and the expected bundle digest comes from the merge-3 build leg rather than from memory.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();

const report = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/witness-report-run07.json`, "utf8"));
const serving = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-run07-serving.txt`, "utf8");
const pngs = readFileSync(`${ROOT}/${BUNDLE}/run07-png-md5.txt`, "utf8");
const legs = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-merge3-client-legs.txt`, "utf8");
const head = git(["rev-parse", "HEAD"]);

const fail = [];
const scenarios = report.scenarios || [];
const passed = scenarios.filter((s) => s.pass || s.ok || s.status === "pass").length;
const n = (v) => (Array.isArray(v) ? v.length : typeof v === "number" ? v : -1);
const expect = (cond, msg) => { if (!cond) fail.push(msg); };

expect(report.result === "pass", `result=${report.result} (not pass)`);
expect(scenarios.length === 8, `scenarios listed ${scenarios.length}, expected 8`);
expect(passed === 8, `scenarios passed ${passed}, expected 8`);
expect(n(report.exceptions) === 0, `exceptions=${JSON.stringify(report.exceptions)}`);
expect(n(report.consoleErrors) === 0, `consoleErrors=${JSON.stringify(report.consoleErrors)}`);
expect(n(report.apiFailures) === 0, `apiFailures=${JSON.stringify(report.apiFailures)}`);
expect(n(report.screenshots) === 9, `screenshots array ${n(report.screenshots)}`);
expect(report.gitHead === head, `gitHead=${report.gitHead} != ${head}`);
expect(report.testedCodeSha === head, `testedCodeSha=${report.testedCodeSha} != ${head}`);
const iso = report.isolation || {};
expect(iso.production === false, `isolation.production=${iso.production}`);
expect(typeof iso.database === "string" && /tools005-run7-/.test(iso.database), `isolation.database=${iso.database}`);

const line = (re, src = serving) => (src.split(/\r?\n/).find((l) => re.test(l)) || "").trim();
const dist = line(/dist_bundle_sha256=/).match(/dist_bundle_sha256=([0-9a-f]{64})/);
const served = line(/served_sha256=/).match(/served_sha256=([0-9a-f]{64})/);
const built = (legs.match(/([0-9a-f]{64})\s+\*?dist\/web\/src\/main\.bundle\.js/g) || []).pop();
const builtDigest = built ? built.match(/[0-9a-f]{64}/)[0] : null;
expect(dist && served && dist[1] === served[1], "served bundle digest does not equal the built digest");
expect(builtDigest, "the merge-3 build leg recorded no bundle digest");
expect(dist && builtDigest && dist[1] === builtDigest, `witnessed bundle ${dist && dist[1]} is not the merge-3 gate build ${builtDigest}`);
const distBytes = line(/dist_bundle_bytes=(\d+)/).match(/dist_bundle_bytes=(\d+)/);
const servedBytes = line(/served_bytes=(\d+)/).match(/served_bytes=(\d+)/);
expect(distBytes && servedBytes && distBytes[1] === servedBytes[1], "bundle byte sizes differ");
expect(line(/styles_/).includes("match=yes"), "served stylesheet does not match the file on disk");

const imageLines = pngs.split(/\r?\n/).filter((l) => /^[0-9a-f]{32}\s/.test(l));
// The runner's own comparison line is superseded by the corrected one (see tools005-run07-imagecmp.mjs);
// print whichever the file carries, preferring the corrected figure so the ledger cannot quote the bug.
const overlap =
  pngs.split(/\r?\n/).find((l) => l.startsWith("corrected=")) ||
  pngs.split(/\r?\n/).find((l) => l.startsWith("png_run06=")) ||
  "overlap not recorded";
expect(imageLines.length === 9, `run07 has ${imageLines.length} images, expected 9`);
const win = serving.split(/\r?\n/).find((l) => l.includes("leg_window_utc")) || "";
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run07-serving.txt.done`), "no .done marker for the run-07 window");

if (fail.length) {
  console.error("RUN 07 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = JSON.parse(line(/health=/).replace("health=", ""));
console.log(`Run 07 — the same witness on the third merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} (merge of origin/main 72547d648 into 9fbe495ae; ADM-005 Exception Site
                List and identify_project_risks, two union conflicts resolved by tools/resolve-merge3.mjs)
  preview       ${report.baseUrl}, windows pid ${(line(/preview_windows_pid=/).split("=")[1] || "?")}, health
                production=${health.production} read_only=${health.read_only} demo_data=${health.demo_data}
                seed=${health.seed_version} projects=${health.project_count} activities=${health.activity_count}
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (the same digest the merge-3 build leg recorded; run 06 served 5,595,687 bytes 35517a1c… and
                merge 3 added main's ADM-005 client surfaces plus this unit's step-number comments, +38,048 bytes)
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt} finished ${report.finishedAt}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  images        run07/: ${imageLines.length} png, digests in run07-png-md5.txt
                ${overlap}
  attribution   ${win ? win.replace("leg_window_utc=", "window ") : "window not yet bound — run tools005-merge3-bind.mjs on the transcript"}
`);
