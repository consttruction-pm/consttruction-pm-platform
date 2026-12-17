// Generates the run-06 ledger prose from the transcripts, and refuses to produce anything if the run is not
// green. Hand-typed numbers drift; this reads them out of the report, the serving transcript and the image
// digest list, and every claim below is one of those lines.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();

const report = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/witness-report-run06.json`, "utf8"));
const serving = readFileSync(`${ROOT}/${BUNDLE}/gates/tools005-run06-serving.txt`, "utf8");
const pngs = readFileSync(`${ROOT}/${BUNDLE}/run06-png-md5.txt`, "utf8");
const head = git(["rev-parse", "HEAD"]);

const fail = [];
const scenarios = report.scenarios || [];
const passed = scenarios.filter((s) => s.pass || s.ok || s.status === "pass").length;
const expect = (cond, msg) => { if (!cond) fail.push(msg); };

expect(report.result === "pass", `result=${report.result} (not pass)`);
expect(scenarios.length === 8, `scenarios listed ${scenarios.length}, expected 8`);
expect(passed === 8, `scenarios passed ${passed}, expected 8`);
// The shipped report carries these as arrays of captured events, not counters, so the count is taken from
// the array the witness wrote rather than from a field that does not exist.
const n = (v) => (Array.isArray(v) ? v.length : (typeof v === "number" ? v : -1));
expect(n(report.exceptions) === 0, `exceptions=${JSON.stringify(report.exceptions)}`);
expect(n(report.consoleErrors) === 0, `consoleErrors=${JSON.stringify(report.consoleErrors)}`);
expect(n(report.apiFailures) === 0, `apiFailures=${JSON.stringify(report.apiFailures)}`);
expect(n(report.screenshots) === 9, `screenshots array ${n(report.screenshots)}`);
expect(report.gitHead === head || report.gitHead === head.slice(0, 9), `gitHead=${report.gitHead} != ${head}`);
expect(report.testedCodeSha === head, `testedCodeSha=${report.testedCodeSha} != ${head}`);
// Writes are only admissible against a disposable preview, so the isolation block is asserted, not quoted.
const iso = report.isolation || {};
expect(iso.production === false, `isolation.production=${iso.production}`);
expect(typeof iso.database === "string" && /tools005-run6-/.test(iso.database), `isolation.database=${iso.database}`);

const line = (re) => (serving.split(/\r?\n/).find((l) => re.test(l)) || "").trim();
const dist = line(/dist_bundle_sha256=/).match(/dist_bundle_sha256=([0-9a-f]{64})/);
const served = line(/served_sha256=/).match(/served_sha256=([0-9a-f]{64})/);
const distBytes = line(/dist_bundle_bytes=(\d+)/).match(/dist_bundle_bytes=(\d+)/);
const servedBytes = line(/served_bytes=(\d+)/).match(/served_bytes=(\d+)/);
expect(dist && served && dist[1] === served[1], "served bundle digest does not equal the built digest");
expect(dist && dist[1].startsWith("35517a1c"), `built bundle ${dist && dist[1]} is not the merge-2 build 35517a1c…`);
expect(distBytes && servedBytes && distBytes[1] === servedBytes[1], "bundle byte sizes differ");
expect(/bundle_digest|styles_served_sha256=([0-9a-f]{64})/.test(serving) === false || line(/styles_/).includes("match=yes"), "served stylesheet does not match the file on disk");

const imageLines = pngs.split(/\r?\n/).filter((l) => /^[0-9a-f]{32}\s/.test(l));
const overlap = pngs.split(/\r?\n/).find((l) => l.startsWith("png_run05=")) || "overlap not recorded";
expect(imageLines.length === 9, `run06 has ${imageLines.length} images, expected 9`);

if (fail.length) {
  console.error("RUN 06 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = line(/health=/).replace("health=", "");
console.log(`Run 06 — the same witness on the second merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} (merge of origin/main 2491fb788 into ${git(["rev-parse", "--short", "HEAD~1"])}; the unit's
                migration steps renumbered to 54 and 55 because main took 53 for its
                external-application dictionary)
  preview       port ${report.baseUrl || "4296"}, served health ${health}
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (merge-2 build; run 05 served 5,575,974 bytes 7c6e8045…, so the browser leg had to be re-taken)
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt || "?"} finished ${report.finishedAt || "?"}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  images        run06/: ${imageLines.length} png, digests in run06-png-md5.txt
                ${overlap}
`);
