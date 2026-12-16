// Generates the run-09 ledger prose from the transcripts and refuses if the run is not green. Same discipline as
// the run-07 and run-08 records: no hand-typed figures, every number read from the report, the serving
// transcript, the build leg or the image digest list.
//
// What has to agree for merge 5: the served bytes must equal what the merge-5 build leg recorded, and they must
// NOT equal the bundle run 08 witnessed (370134c4…, 5,633,735 bytes). That inequality is the reason the browser
// ran a ninth time — main's CB-37 rewrote dialog-open code under apps/web/src and this unit's renumbering moved
// two comments in workspace-administration.ts — so both sides of it are asserted here rather than narrated.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const splitLines = (s) => s.split(String.fromCharCode(10));

const report = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/witness-report-run09.json`, "utf8"));
const serving = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-run09-serving.txt`, "utf8").replace(/\r/g, "");
const pngs = readFileSync(`${ROOT}/${BUNDLE}/run09-png-md5.txt`, "utf8").replace(/\r/g, "");
const legs = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-merge5-client-legs.txt`, "utf8").replace(/\r/g, "");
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
expect(typeof iso.database === "string" && /tools005-run9/.test(iso.database), `isolation.database=${iso.database}`);
// The port comes from the driver's own line, so an attempt that had to move ports still gets an honest check.
const line = (re, src = serving) => (splitLines(src).find((l) => re.test(l)) || "").trim();
const startLine = line(/starting preview on /);
const port = (startLine.match(/preview on (\d+)/) || [])[1];
expect(port, "the serving transcript does not say which port the preview took");
expect(report.baseUrl === `http://127.0.0.1:${port}`, `baseUrl=${report.baseUrl} != the port the driver started (${port})`);

const dist = line(/dist_bundle_sha256=/).match(/dist_bundle_sha256=([0-9a-f]{64})/);
const served = line(/served_sha256=/).match(/served_sha256=([0-9a-f]{64})/);
const gate = line(/merge5_build_leg_sha256=/).match(/merge5_build_leg_sha256=([0-9a-f]{64})/);
const built = (legs.match(/([0-9a-f]{64})\s+\*?dist\/web\/src\/main\.bundle\.js/g) || []).pop();
const builtDigest = built ? built.match(/[0-9a-f]{64}/)[0] : null;
expect(dist && served && dist[1] === served[1], "served bundle digest does not equal the digest on disk");
expect(builtDigest, "the merge-5 build leg recorded no bundle digest");
expect(gate && gate[1] === builtDigest, `run-09 transcript gate digest ${gate && gate[1]} != build leg ${builtDigest}`);
expect(dist && dist[1] === builtDigest, `witnessed bundle ${dist && dist[1]} is not the merge-5 gate build ${builtDigest}`);
const distBytes = line(/dist_bundle_bytes=/).match(/dist_bundle_bytes=(\d+)/);
const servedBytes = line(/served_bytes=(\d+)/).match(/served_bytes=(\d+)/);
expect(distBytes && servedBytes && distBytes[1] === servedBytes[1], "bundle byte sizes differ");
expect(line(/styles_/).includes("match=yes"), "served stylesheet does not match the file on disk");
expect(line(/health_db_is_this_attempts_file=yes/).length > 0, "the driver did not prove the preview belongs to this attempt");
const run08Digest = "370134c40a5bd20f2d562886b553e7ac5ae40873c9e1e298a4d90f6eb8e05ca9";
expect(dist && dist[1] !== run08Digest, "run 09 would witness the same bytes as run 08 — the run is not needed");

const imageLines = splitLines(pngs).filter((l) => /^[0-9a-f]{32}\s/.test(l));
const cmpLine = splitLines(pngs).find((l) => l.startsWith("corrected_run08_run09=")) || "overlap not recorded";

// The head this run witnesses is a chain, not a single merge, and the prose has to say which commits are in it.
// Merge 5 moved the registry under this branch; merge 6 was a clean docs-only main move; the code head between them
// carries the CB-37 fixture repair. All four are read from git here — a record that names 0529ba6fc as the branch
// head after merge 6 existed would be a stale citation, which is the defect the citation verifier exists to catch.
const mergeOids = git(["rev-list", "--merges", "-n", "2", "HEAD"]).split(/\s+/).filter(Boolean);
const mergeInfo = (ref) => ({
  short: git(["rev-parse", "--short", ref]),
  parents: git(["rev-list", "--parents", "-n", "1", ref]).split(/\s+/).slice(1).map((p) => p.slice(0, 9)),
  subject: git(["log", "-1", "--format=%s", ref]),
});
const M5 = mergeInfo(mergeOids[1]);
const M6 = mergeInfo(mergeOids[0]);
if (!/origin\/main/.test(M5.subject) || !/origin\/main/.test(M6.subject)) {
  throw new Error(`the two newest merge commits are not the expected pair: ${M5.subject} / ${M6.subject}`);
}
const FIX = git(["rev-list", "--max-count=1", `${M5.short}..${M6.short}`, "--", "apps/web/src/workspace-dialog-open-state.test.ts"]);
if (!FIX) throw new Error("no commit between merge 5 and merge 6 repairs CB-37's fixture — where did that repair land?");
const HUNKS = splitLines(readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-merge5-hunkcounts.txt`, "utf8"));
const hunkSum = HUNKS.filter((l) => /^\d+\s/.test(l)).reduce((a, l) => a + Number(l.trim().split(/\s+/)[0]), 0);
const hunkPaths = HUNKS.filter((l) => /^\d+\s/.test(l)).length;
expect(splitLines(pngs).some((l) => l.startsWith("corrected_run08_run09=")), "the corrected overlap line is missing — run tools005-run09-imagecmp.mjs");
expect(imageLines.length === 9, `run09 has ${imageLines.length} images, expected 9`);
expect(line(/WITNESS_EXIT=/).includes("WITNESS_EXIT=0"), line(/WITNESS_EXIT=/) || "no WITNESS_EXIT line");
expect(line(/report_archived=/).includes("report_archived=yes"), "the run-09 report was not archived");
expect(line(/preview_stopped=/).length > 0, "the preview process stop was not recorded");
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run09-serving.txt.done`), "no .done marker for the run-09 window");
expect(serving.includes("bound_head="), "the transcript is not bound — run tools005-merge3-bind.mjs on it");

// Attempt A of this same run is part of the record: a green second attempt only means something if the red first
// one is filed, named, and attributed to the line that failed. Every figure below is read from those archives.
const attemptA = `${ROOT}/${BUNDLE}/gates/tools005-run09-serving-attemptA-red.txt`;
const attemptAReport = `${ROOT}/${BUNDLE}/witness-report-run09-attemptA-red.json`;
expect(existsSync(attemptA), "attempt A's serving transcript is not archived");
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run09-attemptA-rootcause.md`), "attempt A has no root-cause note");
expect(existsSync(`${ROOT}/${BUNDLE}/probes/preview-run9-attemptA.log`), "attempt A's preview access log is not archived");
const aServing = existsSync(attemptA) ? readFileSync(attemptA, "utf8").replace(/\r/g, "") : "";
const aReport = existsSync(attemptAReport) ? JSON.parse(readFileSync(attemptAReport, "utf8")) : { scenarios: [] };
const aPass = (aReport.scenarios || []).filter((s) => s.status === "pass").length;
const aRed = (aReport.scenarios || []).find((s) => s.status !== "pass") || {};
expect(line(/WITNESS_EXIT=/, aServing).includes("WITNESS_EXIT=1"), "archived attempt A is not a failing run");
expect(aRed.id === "S2", `archived attempt A failed in ${aRed.id}, not S2`);
const DRIVER = "apps/web/e2e/tools005-summary-periods-v26.mjs";
const driverFix = git(["rev-list", "--max-count=1", "HEAD", "--", DRIVER]);
expect(driverFix, `no commit touches ${DRIVER} — the wait the repair note describes is not in the tree`);
const driverFiles = git(["show", "--format=", "--name-only", driverFix]).split(/\r?\n/).filter(Boolean);
expect(driverFiles.length === 1 && driverFiles[0] === DRIVER, `the repair commit carries ${driverFiles.length} files: ${driverFiles.join(", ")}`);
const win = line(/leg_window_utc=/);
const dIn = line(/window_delta=/).match(/window_delta=(w+)/);

if (fail.length) {
  console.error("RUN 09 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = JSON.parse(line(/health=/).replace("health=", ""));
// Run 08's own transcript is the source of its bundle size; typing 5,633,735 here would be a remembered number.
const run08Serving = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-run08-serving.txt`, "utf8").replace(/\r/g, "");
const run08Bytes = line(/dist_bundle_bytes=/, run08Serving).match(/dist_bundle_bytes=(\d+)/);
if (!run08Bytes) throw new Error("run 08's transcript states no bundle size");
const aboveMerge = git(["rev-list", "--count", `${M6.short}..HEAD`]);
console.log(`Run 09 — the same witness on the sixth merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} — ${aboveMerge} commit${aboveMerge === "1" ? "" : "s"} of this unit's own evidence
                and the witness repair above ${M6.short}
  merged chain  ${M6.short} (merge 6: origin/main ${M6.parents[1]} over ${M6.parents[0]}, one
                deploy document, no conflicted path) over ${FIX.slice(0, 9)} (the CB-37 catalogue fixture repair
                this unit's required SummarizeCatalogue fields forced) over ${M5.short} (merge 5: origin/main
                ${M5.parents[1]} into ${M5.parents[0]} — ${hunkPaths} conflicted python paths across ${hunkSum}
                hunks, resolved by tools/resolve-merge5.mjs, with tools/fix-store-registry-tests.mjs for
                #2481's tail assertions)
  preview       ${report.baseUrl}, windows pid ${(line(/preview_windows_pid=/).split("=")[1] || "?")}, health
                production=${health.production} read_only=${health.read_only} demo_data=${health.demo_data}
                seed=${health.seed_version} projects=${health.project_count} activities=${health.activity_count}
                the health endpoint names this attempt's own database file, so the witness cannot be talking to a
                preview an earlier run left behind
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (the digest the merge-5 build leg recorded; run 08 witnessed 370134c4… at ${run08Bytes[1]} bytes —
                main's CB-37 rewrote dialog-open paths and this unit's comments moved, which is why the browser ran)
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt} finished ${report.finishedAt}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  attempts      A: ${line(/WITNESS_EXIT=/, aServing)} with ${aPass} scenario passed; the report lists only the
                ${(aReport.scenarios || []).length} it reached before aborting;
                ${aRed.id} died at ${aRed.at} with ${String(aRed.error || "").split("\n")[0].slice(0, 92)}…
                Archived as gates/tools005-run09-serving-attemptA-red.txt, witness-report-run09-attemptA-red.json,
                run09-attemptA-red/ and probes/preview-run9-attemptA.log; the cause and the repair are measured in
                gates/tools005-run09-attemptA-rootcause.md; the repair is ${driverFix.slice(0, 9)}, which touches
                ${driverFiles.length} file (${driverFiles[0]}) and no product source.
                B: the run above, on port ${port}, because attempt A's preview is still holding 4299.
  images        run09/: ${imageLines.length} png, digests in run09-png-md5.txt
                ${cmpLine}
  attribution   ${win ? win.replace("leg_window_utc=", "window ") : "window not bound"}${dIn ? ", window_delta=" + dIn[1] : ""}
`);
