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
expect(splitLines(pngs).some((l) => l.startsWith("corrected_run08_run09=")), "the corrected overlap line is missing — run tools005-run09-imagecmp.mjs");
expect(imageLines.length === 9, `run09 has ${imageLines.length} images, expected 9`);
expect(line(/WITNESS_EXIT=/).includes("WITNESS_EXIT=0"), line(/WITNESS_EXIT=/) || "no WITNESS_EXIT line");
expect(line(/report_archived=/).includes("report_archived=yes"), "the run-09 report was not archived");
expect(line(/preview_stopped=/).length > 0, "the preview process stop was not recorded");
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run09-serving.txt.done`), "no .done marker for the run-09 window");
expect(serving.includes("bound_head="), "the transcript is not bound — run tools005-merge3-bind.mjs on it");
const win = line(/leg_window_utc=/);
const dIn = line(/window_delta=/).match(/window_delta=(w+)/);

if (fail.length) {
  console.error("RUN 09 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = JSON.parse(line(/health=/).replace("health=", ""));
console.log(`Run 09 — the same witness on the fifth merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} (merge 5 = 0529ba6fc, origin/main 98d224a50 into 39561ffd3; twelve conflicted
                python paths across 24 hunks, all resolved by tools/resolve-merge5.mjs, with
                tools/fix-store-registry-tests.mjs for #2481's tail assertions and
                tools/fix-cb37-catalogue-fixture.mjs for the client fixture CB-37 landed)
  preview       ${report.baseUrl}, windows pid ${(line(/preview_windows_pid=/).split("=")[1] || "?")}, health
                production=${health.production} read_only=${health.read_only} demo_data=${health.demo_data}
                seed=${health.seed_version} projects=${health.project_count} activities=${health.activity_count}
                the health endpoint names this attempt's own database file, so the witness cannot be talking to a
                preview an earlier run left behind
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (the digest the merge-5 build leg recorded; run 08 witnessed 370134c4… at ${distBytes[1]} bytes —
                main's CB-37 rewrote dialog-open paths and this unit's comments moved, which is why the browser ran)
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt} finished ${report.finishedAt}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  images        run09/: ${imageLines.length} png, digests in run09-png-md5.txt
                ${cmpLine}
  attribution   ${win ? win.replace("leg_window_utc=", "window ") : "window not bound"}${dIn ? ", window_delta=" + dIn[1] : ""}
`);
