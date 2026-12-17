// Generates the run-10 ledger prose from the transcripts and refuses if the run is not green. Same discipline as
// the run-07, run-08 and run-09 records: no hand-typed figures, every number read from the report, the serving
// transcript, the build leg, or the image digest list.
//
// What has to agree for merge 8: the served bytes must equal what the merge-8 build leg recorded, and they must NOT
// equal the bundle run 09 witnessed (adc18fe2…, 5,635,316 bytes). That inequality is the reason a tenth browser run
// exists at all — merge 8 took main's monitor-thresholds work, 11 paths under apps/ — so both sides are asserted here
// rather than narrated. The record also proves the witness still speaks for the landing tree: src, tests and apps
// must hash identically between the head this run bound to and HEAD, which licenses the docs-only commits stacked on
// top of it without re-running the browser.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const splitLines = (s) => s.split(String.fromCharCode(10));
const rd = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — refusing to write an unmeasured number into the ledger`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};

const report = JSON.parse(rd("witness-report-run10.json"));
const serving = rd("gates/tools005-run10-serving.txt");
const pngs = rd("run10-png-md5.txt");
const legs = rd("gates/tools005-merge8-client-legs.txt");
// Why the run is owed, taken from the merge-8 checks leg rather than from a sentence: main's delta lands on apps/ and
// nothing on src/ or tests/, so the client moved and the python half is measured separately by the carry instruments.
const m8checks = rd("gates/tools005-merge8-checks.txt");
const m8appsPaths = Number((m8checks.match(/paths_in_apps=(\d+)/) || [])[1] || 0);
const head = git(["rev-parse", "HEAD"]);

const fail = [];
const scenarios = report.scenarios || [];
const passed = scenarios.filter((s) => s.pass || s.ok || s.status === "pass").length;
const n = (v) => (Array.isArray(v) ? v.length : typeof v === "number" ? v : -1);
const expect = (cond, msg) => { if (!cond) fail.push(msg); };
const line = (re, src = serving) => (splitLines(src).find((l) => re.test(l)) || "").trim();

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
expect(typeof iso.database === "string" && /tools005-run10/.test(iso.database), `isolation.database=${iso.database}`);
const startLine = line(/starting preview on /);
const port = (startLine.match(/preview on (\d+)/) || [])[1];
expect(port, "the serving transcript does not say which port the preview took");
expect(report.baseUrl === `http://127.0.0.1:${port}`, `baseUrl=${report.baseUrl} != the port the driver started (${port})`);

const dist = line(/dist_bundle_sha256=/).match(/dist_bundle_sha256=([0-9a-f]{64})/);
const served = line(/served_sha256=/).match(/served_sha256=([0-9a-f]{64})/);
const gate = line(/merge8_build_leg_sha256=/).match(/merge8_build_leg_sha256=([0-9a-f]{64})/);
const builtDigest = (legs.match(/merge8_build_sha256=(\w{64})/) || [])[1] || null;
const builtBytes = Number((legs.match(/merge8_build_bytes=(\d+)/) || [])[1] || 0);
expect(dist && served && dist[1] === served[1], "served bundle digest does not equal the digest on disk");
expect(builtDigest, "the merge-8 build leg recorded no bundle digest");
expect(gate && gate[1] === builtDigest, `run-10 transcript gate digest ${gate && gate[1]} != build leg ${builtDigest}`);
expect(dist && dist[1] === builtDigest, `witnessed bundle ${dist && dist[1]} is not the merge-8 gate build ${builtDigest}`);
const distBytes = line(/dist_bundle_bytes=/).match(/dist_bundle_bytes=(\d+)/);
const servedBytes = line(/served_bytes=/).match(/served_bytes=(\d+)/);
expect(distBytes && servedBytes && distBytes[1] === servedBytes[1], "bundle byte sizes differ");
expect(Number(servedBytes && servedBytes[1]) === builtBytes, `served ${servedBytes && servedBytes[1]} bytes, the build leg recorded ${builtBytes}`);
expect(line(/styles_/).includes("match=yes"), "served stylesheet does not match the file on disk");
expect(line(/health_db_is_this_attempts_file=yes/).length > 0, "the driver did not prove the preview belongs to this attempt");

// The inequality that justifies the run, read from run 09's own archived transcript.
const r9serving = rd("gates/tools005-run09-serving.txt");
// Anchored for the same reason the preflight is: `styles_served_sha256=` ends in the same substring and is the
// stylesheet digest, so an unanchored match would compare CSS bytes to bundle bytes and call the difference a fact.
const r9served = r9serving.match(/(?:^| )served_sha256=([0-9a-f]{64})/)?.[1];
const r9bytes = (r9serving.match(/served_bytes=(\d+)/) || [])[1];
expect(r9served && served && r9served !== served[1], "run 10 served run 09's bytes — the client did not move, so this run should not exist");
expect(line(/differs_from_run10=yes/).length > 0, "the driver did not record the run-09 inequality");
expect(line(/merge8_build_sha256=/, legs).length > 0, "the merge-8 build leg states no digest");
// And the merge-8 leg's own six CI exits, quoted so the row cannot claim a green witness on a red build.
for (const marker of ["TYPECHECK_EXIT", "TESTTSC_EXIT", "BUILDTSC_EXIT", "ESBUILD_EXIT", "PREVIEWTEST_EXIT", "HARNESS_EXIT"]) {
  const v = (legs.match(new RegExp(`${marker}=(\\d+)`)) || [])[1];
  expect(v === "0", `merge-8 client leg ${marker}=${v ?? "absent"}`);
}
expect(serving.includes("bound_head="), "the transcript is not bound — run tools005-merge3-bind.mjs on it");
expect(existsSync(`${ROOT}/${BUNDLE}/gates/tools005-run10-serving.txt.done`), "no .done marker for the run-10 window");
expect(line(/WITNESS_EXIT=/).includes("WITNESS_EXIT=0"), line(/WITNESS_EXIT=/) || "no WITNESS_EXIT line");
expect(line(/report_archived=/).includes("report_archived=yes"), "the run-10 report was not archived");
expect(line(/preview_stopped=/).length > 0, "the preview process stop was not recorded");

const imageLines = splitLines(pngs).filter((l) => /^[0-9a-f]{32}\s/.test(l));
const cmpLine = splitLines(pngs).find((l) => l.startsWith("corrected_run09_run10=")) || "overlap not recorded";
expect(splitLines(pngs).some((l) => l.startsWith("corrected_run09_run10=")), "the corrected overlap line is missing — run tools005-run10-imagecmp.mjs");
expect(imageLines.length === 9, `run10 has ${imageLines.length} images, expected 9`);

// The witness head is a chain again. Merge 8 is the newest merge on this branch, and its second parent must be the
// main tip this unit merged; if origin/main has moved past it, the row has to say which tree was witnessed.
const M8 = git(["rev-list", "--merges", "-n", "1", "HEAD"]);
const m8parents = git(["rev-list", "--parents", "-n", "1", M8]).split(/\s+/).slice(1).map((p) => p.slice(0, 9));
const m8subject = git(["log", "-1", "--format=%s", M8]);
expect(/origin\/main/.test(m8subject), `the newest merge on HEAD is not a main merge: ${m8subject}`);
const mainTip = git(["rev-parse", "--short=9", "origin/main"]);
// src/tests/apps must be identical between the witnessed head and HEAD, or the docs commits on top of run 10 break
// the claim that the landing tree is the witnessed tree.
const witnessedHead = line(/bound_head=/).match(/bound_head=(\w+)/)[1];
for (const d of ["src", "tests", "apps"]) {
  const a = git(["rev-parse", `${report.testedCodeSha}:${d}`]);
  const b = git(["rev-parse", `${head}:${d}`]);
  expect(a === b, `${d} tree differs between the witnessed head ${report.testedCodeSha.slice(0, 9)} and HEAD ${head.slice(0, 9)} (${a.slice(0, 9)} vs ${b.slice(0, 9)}) — the landing tree is not the witnessed tree`);
}
const codeDelta = git(["diff", "--name-only", report.testedCodeSha, head]).split(/\r?\n/).filter(Boolean);
const nonDocs = codeDelta.filter((p) => !p.startsWith("docs/"));
expect(nonDocs.length === 0, `${nonDocs.length} non-docs paths sit between the witnessed head and HEAD: ${nonDocs.slice(0, 5).join(", ")}`);
const aboveM8 = git(["rev-list", "--count", `${M8}..HEAD`]);

if (fail.length) {
  console.error("RUN 10 NOT RECORDABLE:\n  " + fail.join("\n  "));
  process.exit(1);
}

const health = JSON.parse(line(/health=/).replace("health=", ""));
console.log(`Run 10 — the same witness on the eighth merged tree
-------------------------------------------------------------
  branch head   ${head.slice(0, 9)} — ${aboveM8} commit${aboveM8 === "1" ? "" : "s"} of this unit's own evidence above ${M8.slice(0, 9)}
  witnessed     ${report.testedCodeSha.slice(0, 9)} (bound_head=${witnessedHead}); src, tests and apps hash identically at both
                heads${codeDelta.length ? ` and the ${codeDelta.length} paths between them are ${nonDocs.length ? "NOT" : "all"} docs,` : " and no path at all sits between them,"} so the landing tree
                is the witnessed tree rather than an inference from it
  merged chain  ${M8.slice(0, 9)} (merge 8: origin/main ${m8parents[1]} over ${m8parents[0]}; ${mainTip === m8parents[1] ? "main's tip at measurement time" : "main has since moved past the merged parent"})
  preview       ${report.baseUrl}, windows pid ${(line(/preview_windows_pid=/).split("=")[1] || "?")}, health
                production=${health.production} read_only=${health.read_only} demo_data=${health.demo_data}
                seed=${health.seed_version} projects=${health.project_count} activities=${health.activity_count}
                the health endpoint names this attempt's own database file, so the witness cannot be talking to a
                preview an earlier run left behind
  served bundle apps/web/dist/web/src/main.bundle.js ${servedBytes[1]} bytes sha256 ${served[1]}
                (the digest the merge-8 build leg recorded: \`merge8_build_sha256=${builtDigest}\`); run 09 served
                ${r9bytes} bytes of ${r9served.slice(0, 12)}… — merge 8 moved ${m8appsPaths} apps paths
                (${legs.match(/apps_files=\d+ added=\d+ deleted=\d+/)?.[0] || "numstat unrecorded"}), which is why the browser ran a tenth time
                GET from the preview returned the same digest and size, so the witnessed bytes are the built bytes
  ${line(/styles_disk_sha256=/)}
  result        ${report.result}, ${passed}/${scenarios.length} scenarios, ${n(report.exceptions)} exceptions,
                ${n(report.consoleErrors)} console errors, ${n(report.apiFailures)} API failures
                captured ${report.capturedAt} finished ${report.finishedAt}
                gitHead=${report.gitHead} testedCodeSha=${report.testedCodeSha}
                isolation production=${iso.production} database=${iso.database}
  images        run10/: ${imageLines.length} png, digests in run10-png-md5.txt
                ${cmpLine}
  client legs   ${["TYPECHECK", "TESTTSC", "BUILDTSC", "ESBUILD", "PREVIEWTEST", "HARNESS"].map((k) => `${k}=${(legs.match(new RegExp(`${k}_EXIT=(\\d+)`)) || [])[1]}`).join(" ")} on ${M8.slice(0, 9)}, plus client suite ${rd("gates/tools005-merge8-client-tests.txt").match(/ℹ tests (\d+)/)?.[1]} tests / ${rd("gates/tools005-merge8-client-tests.txt").match(/ℹ pass (\d+)/)?.[1]} pass / ${rd("gates/tools005-merge8-client-tests.txt").match(/ℹ fail (\d+)/)?.[1]} fail over ${rd("gates/tools005-merge8-client-tests.txt").match(/test_files=(\d+)/)?.[1]} files
  attribution   ${line(/leg_window_utc=/) || "window not bound"}${line(/window_delta=/) ? ", " + line(/window_delta=/) : ""}
`);
