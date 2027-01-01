// Verdict gate for a committed/CI v26 witness artifact, usable by .github/workflows/line5-browser-witness.yml
// and by hand. It exists because the evidence JSONs in docs/workspace/evidence do NOT agree on a schema:
// `status` is spelled "pass"/"passed"/"fail"/"failed"/"harness-error" across harnesses, the numeric counters
// are missing from older reports, and at least one committed artifact carries gitHead != testedCodeSha
// (docs/workspace/evidence/workspace-canonical-v26-audit-2026-12-01-qoder-iso = e7840f424 vs c7d356ee0).
// A CI step that only prints those fields would call all of them a pass, so this script decides instead:
// exit 0 means "this artifact proves a green witness on <expected sha>", anything else is a refusal.
//
//   node ci-witness-verdict.mjs <artifact-dir-or-json> [--expect=<sha|prefix>]
//
// Portable by design: no absolute paths, no dependency on the checkout's directory name, and the repo root is
// derived from this file's own location so the same file runs on a runner and on every line's clone.
import { readFileSync, existsSync, statSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join, basename } from "node:path";

const PASS_STATUS = new Set(["passed", "pass"]);
const FAIL_STATUS = new Set(["failed", "fail", "harness-error", "error", "blocked", "skipped"]);

const args = process.argv.slice(2);
const target = args.find((a) => !a.startsWith("--"));
const expectArg = (args.find((a) => a.startsWith("--expect=")) || "").slice("--expect=".length);
if (!target) {
  console.log("USAGE node ci-witness-verdict.mjs <artifact-dir-or-json> [--expect=<sha>]");
  console.log("VERDICT refused reason=no_target");
  process.exit(2);
}

function candidates(p) {
  if (!existsSync(p)) return [];
  if (statSync(p).isFile()) return [p];
  const out = [];
  for (const e of readdirSync(p, { withFileTypes: true })) {
    if (e.isFile() && e.name.endsWith(".json")) out.push(join(p, e.name));
  }
  return out.sort();
}

const files = candidates(target);
if (files.length === 0) {
  console.log("VERDICT refused reason=no_evidence_json path=" + target);
  console.log("HINT the harness never reached its report step (or wrote elsewhere); an empty artifact is not a witness.");
  process.exit(1);
}

const selfPath = fileURLToPath(import.meta.url);
console.log("instrument " + basename(selfPath) + " root=" + dirname(dirname(dirname(dirname(dirname(selfPath))))) + " files=" + files.length);

let red = 0;
let reports = 0;
const skipped = [];
const rows = [];
// A witness directory holds the harness's own inputs too: apps/web/e2e/artifacts/global-change-v26 carries
// foreign.json (scenario 6's decoy) and reimport-same-name.json (scenario 5's export), and run 50321104344
// showed what happens when those are judged as reports -- the browser leg finished 14 scenarios green with
// gitHead == testedCodeSha, and the gate still refused the run "red=2 of 3 artifacts". Refusing is right when
// a report is missing or broken, wrong when a file never claimed to be one, so a file is judged only if it
// carries a witness-report key, and every file that is passed over is named in the output.
const looksLikeReport = (r) => Boolean(r) && typeof r === "object" && !Array.isArray(r)
  && (Array.isArray(r.scenarios) || typeof r.gitHead === "string"
    || typeof r.testedCodeSha === "string" || typeof r.status === "string" || typeof r.contract === "string");
for (const f of files) {
  const problems = [];
  let r = null;
  try {
    r = JSON.parse(readFileSync(f, "utf8"));
  } catch (e) {
    console.log("FILE " + f + " verdict=RED unparseable_json=" + e.message.slice(0, 80));
    red++;
    continue;
  }
  if (!looksLikeReport(r)) {
    skipped.push({ f, keys: Object.keys(r === null || typeof r !== "object" ? { value: typeof r } : r).slice(0, 6).join(",") });
    continue;
  }
  reports++;
  const scenarios = Array.isArray(r.scenarios) ? r.scenarios : null;
  if (!scenarios) problems.push("scenarios_missing_or_not_array");
  const computedPass = scenarios ? scenarios.filter((s) => s && s.status === "pass").length : -1;
  const computedFail = scenarios ? scenarios.filter((s) => s && s.status !== "pass").length : -1;

  if (typeof r.status !== "string" || r.status === "") problems.push("status_absent");
  else if (FAIL_STATUS.has(r.status)) problems.push("status=" + r.status);
  else if (!PASS_STATUS.has(r.status)) problems.push("status_unrecognised=" + r.status);

  if (scenarios && computedFail !== 0) problems.push("scenarios_not_passing fail=" + computedFail);
  if (typeof r.passed === "number" && scenarios && r.passed !== computedPass) {
    problems.push("passed_counter_mismatch declared=" + r.passed + " computed=" + computedPass);
  }
  if (typeof r.failed === "number" && scenarios && r.failed !== computedFail) {
    problems.push("failed_counter_mismatch declared=" + r.failed + " computed=" + computedFail);
  }

  const gh = String(r.gitHead || "");
  const tc = String(r.testedCodeSha || "");
  if (!gh) problems.push("gitHead_absent");
  if (!tc) problems.push("testedCodeSha_absent");
  if (gh && tc && gh !== tc) problems.push("gitHead_not_testedCodeSha " + gh.slice(0, 9) + "!=" + tc.slice(0, 9));
  if (expectArg) {
    if (!gh) problems.push("cannot_compare_absent_gitHead expect=" + expectArg.slice(0, 9));
    else if (gh !== expectArg && !gh.startsWith(expectArg) && !expectArg.startsWith(gh)) {
      problems.push("gitHead_not_tested_ref head=" + gh.slice(0, 9) + " expect=" + expectArg.slice(0, 9));
    }
  }

  for (const key of ["exceptions", "consoleErrors", "apiFailures"]) {
    const v = r[key];
    if (Array.isArray(v) && v.length > 0) problems.push(key + "=" + v.length);
  }
  // WT-002: the shared stamp moves a run's own death out of `scenarios` and into `aborts`, because a crash on the
  // way to the teardown is a fact about the walk and not a clause of the contract it witnesses. The counters above
  // are therefore computed over the legs that actually observed the product, and an artifact can arrive here with a
  // clean leg list over a run that never finished. `status` already refuses that (an abort stamps "failed"); this
  // names it, so the log says why, and catches the two ways an artifact can be written without saying so: records
  // published with a green status, and an `aborted` count that disagrees with the list beside it.
  const aborts = Array.isArray(r.aborts) ? r.aborts : [];
  if (aborts.length > 0) {
    problems.push("aborts=" + aborts.length + " " + aborts.slice(0, 3).map((a) => (a && a.id) || "(unnamed)").join(","));
  }
  if (typeof r.aborted === "number" && r.aborted !== aborts.length) {
    problems.push("aborted_counter_mismatch declared=" + r.aborted + " list=" + aborts.length);
  }
  if (Array.isArray(r.appsWebStatusAtCapture) && r.appsWebStatusAtCapture.length > 0) {
    problems.push("apps_web_dirty_at_capture=" + r.appsWebStatusAtCapture.length);
  }
  const dupes = typeof r.duplicateFrames === "number" ? r.duplicateFrames : null;

  const verdict = problems.length === 0 ? "GREEN" : "RED";
  if (problems.length) red++;
  rows.push({ f, verdict, problems, gh, tc, status: r.status, computedPass, computedFail, n: scenarios ? scenarios.length : "?", capturedAt: r.capturedAt || r.finishedAt || "?", dupes });
}

for (const row of rows) {
  console.log(
    "FILE " + basename(dirname(row.f)) + "/" + basename(row.f) +
    " verdict=" + row.verdict +
    " status=" + row.status +
    " scenarios=" + row.n +
    " pass=" + row.computedPass +
    " fail=" + row.computedFail +
    " gitHead=" + row.gh.slice(0, 9) +
    " testedCodeSha=" + row.tc.slice(0, 9) +
    " capturedAt=" + row.capturedAt +
    (row.dupes === null ? "" : " duplicateFrames=" + row.dupes) +
    (row.problems.length ? " problems=[" + row.problems.join("; ") + "]" : "")
  );
}
for (const s of skipped) {
  console.log("NOT_A_REPORT " + basename(dirname(s.f)) + "/" + basename(s.f) + " keys=" + s.keys);
}
if (reports === 0) {
  console.log("VERDICT refused reason=no_witness_report json_files=" + files.length
    + " skipped=" + skipped.length + " -- a harness fixture is not a witness");
  process.exit(1);
}
console.log(red === 0
  ? "VERDICT ok artifacts=" + reports + " red=0 fixtures_skipped=" + skipped.length
    + " expect=" + (expectArg ? expectArg.slice(0, 9) : "(not given)")
  : "VERDICT refused red=" + red + " of " + reports + " reports (fixtures_skipped=" + skipped.length + ")");
process.exit(red === 0 ? 0 : 1);
