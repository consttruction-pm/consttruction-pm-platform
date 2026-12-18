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
const rows = [];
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
console.log(red === 0
  ? "VERDICT ok artifacts=" + rows.length + " red=0 expect=" + (expectArg ? expectArg.slice(0, 9) : "(not given)")
  : "VERDICT refused red=" + red + " of " + rows.length + " artifacts");
process.exit(red === 0 ? 0 : 1);
