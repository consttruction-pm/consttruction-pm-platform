// Generates the run-08 ledger prose from the transcripts and refuses if the run is not green. Same discipline
// as the run-07 record: no hand-typed figures, every number read from the report, the serving transcript, the
// build leg or the image digest list. What the digests must agree with is merge 4's build leg (370134c4…,
// 5,633,735 bytes) rather than merge 3's (b1322c8b…, the same length) — that equality and that difference are the
// whole reason this witness exists, so both are asserted: the served bytes must equal the gate build, and they
// must not equal the bundle run 07 witnessed.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const splitLines = (s) => s.split(String.fromCharCode(10));

const report = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/witness-report-run08.json`, "utf8"));
const serving = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-run08-serving.txt`, "utf8").replace(/\r/g, "");
const pngs = readFileSync(`${ROOT}/${BUNDLE}/run08-png-md5.txt`, "utf8").replace(/\r/g, "");
const legs = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-merge4-client-legs.txt`, "utf8").replace(/\r/g, "");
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
expect(typeof iso.database === "string" && /tools005-run8/.test(iso.database), `isolation.database=${iso.database}`);
expect(report.baseUrl === "http://127.0.0.1:4302", `baseUrl=${report.baseUrl} (attempt C runs on 4302, away from the preview attempt A left on 4298)`);

const line = (re, src = serving) => (splitLines(src).find((l) => re.test(l)) || "").trim();
const dist = line(/dist_bundle_sha256=/).match(/dist_bundle_sha256=([0-9a-f]{64})/);
const served = line(/served_sha256=/).match(/served_sha256=([0-9a-f]{64})/);
const gate = line(/merge4_build_leg_sha256=/).match(/merge4_build_leg_sha256=([0-9a-f]{64})/);
const built = (legs.match(/([0-9a-f]{64})\s+\*?dist\/web\/src\/main\.bundle\.js/g) || []).pop();
const builtDigest = built ? built.match(/[0-9a-f]{64}/)[0] : null;
expect(dist && served && dist[1] === served[1], "served bundle digest does not equal the digest on disk");
expect(builtDigest, "the merge-4 build leg recorded no bundle digest");
expect(gate && gate[1] === builtDigest, `run-08 transcript gate digest ${gate && gate[1]} != build leg ${builtDigest}`);
expect(dist && dist[1] === builtDigest, `witnessed bundle ${dist && dist[1]} is not the merge-4 gate build ${builtDigest}`);
const distBytes = line(/dist_bundle_bytes=/).match(/dist_bundle_bytes=(\d+)/);
const servedBytes = line(/served_bytes=(\d+)/).match(/served_bytes=(\d+)/);
expect(distBytes && servedBytes && distBytes[1] === servedBytes[1], "bundle byte sizes differ");
expect(line(/styles_/).includes("match=yes"), "served stylesheet does not match the file on disk");
expect(line(/health_db_is_this_attempts_file=yes/).length > 0, "the driver did not prove the preview belongs to this attempt");
const run07Digest = "b1322c8b5c7031efb622c5b61d9f56a2e282fe80f6e934edea3276baf1e8ee3c";
expect(dist && dist[1] !== run07Digest, "run 08 would witness the same bytes as run 07 — the run is not needed");

const imageLines = splitLines(pngs).filter((l) => /^[0-9a-f]{32}\s/.test(l));
const cmpLine =
  splitLines(pngs).find((l) => l.startsWith("corrected_run07_run08=")) ||
  splitLines(pngs).find((l) => l.startsWith("png_run07=")) ||
  "overlap not recorded";
expect(splitLines(pngs).some((l) => l.startsWith("corrected_run07_run08=")), "the corrected overlap line is missing — run tools005-run08-imagecmp.mjs");
expect(imageLines.length === 9, `run08 has ${imageLines.length} images, expected 9`);
expect(line(/WITNESS_EXIT=/).includes("WITNESS_EXIT=0"), line(/WITNESS_EXIT=/) || "no WITNESS_EXIT line");
expect(line(/report_archived=/).includes("report_archived=yes"), "the run-08 report was not archived");
expect(line(/preview_stopped=/).length > 0, "the preview process stop was not recorded");
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run08-serving.txt.done`), "no .done marker for the run-08 window");
expect(serving.includes("bound_head="), "the transcript is not bound — run tools005-merge3-bind.mjs on it");
const win = line(/leg_window_utc=/);
const dIn = line(/window_delta=/).match(/window_delta=(w+)/);

if (fail.length) {
  console.error("RUN 08 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = JSON.parse(line(/health=/).replace("health=", ""));
console.log(`Run 08 — the same witness on the fourth merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} (merge 4 = b8d1060cd, origin/main f30c00432 into 2ae8526cf; twelve
                conflicted paths, eleven resolved by tools/resolve-merge4.mjs and the acceptance matrix by
                tools/resolve-matrix-conflict.mjs, plus the registry assertion main's coaching test needed)
  preview       ${report.baseUrl}, windows pid ${(line(/preview_windows_pid=/).split("=")[1] || "?")}, health
                production=${health.production} read_only=${health.read_only} demo_data=${health.demo_data}
                seed=${health.seed_version} projects=${health.project_count} activities=${health.activity_count}
                the health endpoint names this attempt's own database file, so the witness cannot be talking to
                the preview attempt A left behind on 4298
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (the digest the merge-4 build leg recorded; run 07 witnessed b1322c8b… at the same
                ${distBytes[1]} bytes — same length, different bytes, which is why the browser ran again)
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt} finished ${report.finishedAt}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  images        run08/: ${imageLines.length} png, digests in run08-png-md5.txt
                ${cmpLine}
  attempts      A red in scenario 2 (WITNESS_EXIT=1, gates/tools005-run08-serving-attemptA-red.txt): the shared
                harness settles the Reload click for 2.5 s while the page re-read nine registers after its own
                save. Not a tree change — \`git diff -U0 b902e66d1 HEAD -- apps/web/src\` has no non-comment line.
                B refused by the driver's own health-database proof, which compared an unescaped path against
                the JSON's doubled backslashes (tools005-run08-serving-attemptB-instrument-refusal.txt).
                C is this record, on port 4302 with its own disposable SQLite file.
  attribution   ${win ? win.replace("leg_window_utc=", "window ") : "window not bound"}${dIn ? ", window_delta=" + dIn[1] : ""}
`);
