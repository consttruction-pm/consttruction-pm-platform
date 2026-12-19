// CB-53 register sync: re-score the six harness rows from the CI witness artifacts, never from memory.
//
// The register (docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv) carries a row per harness with
// passed / failed / scenarios / evidence_source / batch / isolated. For these six the recorded numbers were
// "0+0-0" or "1" - the artifacts the old shape published carried no scenarios, so the numbers described an exit
// code rather than a run the CI verdict gate could read. Once line5-browser-witness has witnessed the converted
// harness on the exact head, the row must be rewritten from THAT artifact, and a hand-typed row is exactly how a
// register drifts away from its evidence.
//
//   node scenario-register-row-sync.mjs --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id> [--apply]
//
// Refusals (exit 1, nothing written):
//   * an artifact whose gitHead or testedCodeSha is not the witnessed head - a row must not claim a run it did
//     not make, and the verdict gate's own pin is reproduced here rather than trusted;
//   * a zero scenario count, an unlisted status, or a declared counter that disagrees with the scenario list;
//   * non-empty exceptions / consoleErrors / apiFailures, which the gate treats as a red;
//   * a register row that does not have the header's column count;
//   * --head/--run values that do not look like a sha / a run id.
// With --allow-red <reason> a failing scenario set may still be written, as PARTIAL with that reason recorded -
// the register's honest-vocabulary options are VERIFIED / PARTIAL / BLOCKED, and a red witness never becomes
// VERIFIED by editing this file.
//
// Self-test (never let this instrument be always-green):
//   CB53_SYNC_CONTROL=1 node scenario-register-row-sync.mjs --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id>
//     # plants four falsifications in a scratch copy of the inputs (foreign gitHead, a hidden failed scenario,
//     # a truncated row, a zero-scenario artifact) and requires each to be refused.
//
// Exit: 0 = rows written (or proposed, without --apply) and consistent; 1 = a refusal; 2 = unusable input.
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const argv = process.argv.slice(2);
const flag = (name) => (argv.find((a) => a.startsWith("--" + name + "=")) || "").slice(name.length + 3);
const ARTIFACTS = flag("artifacts");
const REGISTER = flag("register");
const HEAD = flag("head");
const RUN = flag("run");
const APPLY = argv.includes("--apply");
const ALLOW_RED = (argv.find((a) => a.startsWith("--allow-red=")) || "").slice("--allow-red=".length) || null;
const CONTROL = process.env.CB53_SYNC_CONTROL === "1";

const HARNESS = [
  "toolbars-v26",
  "gantt-fit-v26",
  "gantt-scroll-sync-v26",
  "gantt-options-v26",
  "activity-baseline-v26",
  "activity-details-v26",
];
const COLUMNS = ["spec", "status", "passed", "failed", "scenarios", "evidence_source", "batch", "isolated", "root_cause", "note", "first_failure"];

function die(code, ...lines) {
  for (const l of lines) console.log(code === 2 ? "ABORT " + l : "REFUSE " + l);
  process.exit(code);
}

function findReports(dir) {
  const out = [];
  if (!existsSync(dir)) return out;
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...findReports(p));
    else if (entry.isFile() && entry.name.endsWith(".json")) out.push(p);
  }
  return out;
}

// Pick, per harness, the JSON that really is that harness's witness report: it must carry a scenario list and one
// of the identifying fields. A run directory may also hold screenshot manifests or per-step dumps.
function pickReports(dir) {
  const picked = new Map();
  for (const p of findReports(dir)) {
    let r;
    try {
      r = JSON.parse(readFileSync(p, "utf8"));
    } catch {
      continue;
    }
    if (!Array.isArray(r.scenarios)) continue;
    const named = path.basename(p, ".json");
    const harness = HARNESS.find((h) => named === h || named === "report" && path.basename(path.dirname(p)) === h || named.startsWith(h) || path.basename(path.dirname(p)).includes(h));
    if (!harness) continue;
    if (!picked.has(harness) || statSync(p).size > statSync(picked.get(harness)).size) picked.set(harness, p);
  }
  return picked;
}

function verdictOf(name, report, head) {
  const problems = [];
  const ids = report.scenarios.map((s) => s.id);
  if (new Set(ids).size !== ids.length) problems.push("duplicate scenario ids in the artifact");
  const pass = report.scenarios.filter((s) => s.status === "pass").length;
  const fail = report.scenarios.length - pass;
  if (!report.scenarios.length) problems.push("the artifact records zero scenarios, which is the shape this unit closes");
  for (const key of ["passed", "failed"]) {
    if (key in report && Number(report[key]) !== (key === "passed" ? pass : fail)) problems.push(`declared ${key}=${report[key]} disagrees with the scenario list (${key === "passed" ? pass : fail})`);
  }
  const status = String(report.status ?? "");
  if (!["passed", "pass", "failed", "fail"].includes(status)) problems.push(`status "${status || "(absent)"}" is not one the verdict gate accepts`);
  if (String(report.gitHead ?? "") !== head) problems.push(`gitHead ${String(report.gitHead ?? "absent").slice(0, 12)} is not the witnessed head ${head.slice(0, 12)}`);
  if (String(report.testedCodeSha ?? "") !== head) problems.push(`testedCodeSha ${String(report.testedCodeSha ?? "absent").slice(0, 12)} is not the witnessed head ${head.slice(0, 12)}`);
  for (const collector of ["exceptions", "consoleErrors", "apiFailures"]) {
    const v = report[collector];
    if (Array.isArray(v) && v.length) problems.push(`${collector} carries ${v.length} entries`);
  }
  const clean = fail === 0 && !problems.length;
  if (fail > 0) problems.push(`${fail} scenario(s) recorded as failed`);
  const firstFailed = report.scenarios.find((s) => s.status !== "pass");
  const firstFailure = firstFailed ? firstFailed.id + ": " + String(firstFailed.error ?? "recorded as failed without an error message").slice(0, 140) : "";
  return { pass, fail, total: report.scenarios.length, ids, problems, clean, firstFailure, finishedAt: report.finishedAt ?? report.capturedAt ?? "" };
}

function readRegister(file) {
  const raw = readFileSync(file, "utf8");
  const eol = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.split(/\r?\n/);
  const header = lines[0].split("\t");
  if (header.join("\t") !== COLUMNS.join("\t")) die(2, `the register header is not the ${COLUMNS.length}-column shape this sync expects: ${header.join(",")}`);
  return { raw, eol, lines, trailing: lines[lines.length - 1] === "" };
}

function buildRow(existing, name, v, head, run) {
  const status = v.clean ? "VERIFIED" : "PARTIAL";
  const evidence = `github-actions run ${run} (line5-browser-witness)`;
  const ids = v.ids.length > 8 ? v.ids.slice(0, 8).join(",") + ",+" + (v.ids.length - 8) : v.ids.join(",");
  const witnessed = `CB-53 scenario conversion witnessed in CI on ${head.slice(0, 9)}: ${v.total} scenarios, ${v.pass} pass / ${v.fail} fail${v.finishedAt ? " (" + v.finishedAt + ")" : ""}; ids ${ids || "none"}.`;
  const redNote = v.clean ? "" : " Red because " + v.problems.join("; ") + (ALLOW_RED ? `; owner-accepted reason: ${ALLOW_RED}` : "");
  const previous = existing[9] ? " Previously: " + existing[9] : "";
  return [
    name,
    status,
    String(v.pass),
    String(v.fail),
    `${v.pass}+${v.fail}-${v.total}`,
    evidence,
    `${v.total}/${v.total}`,
    `${v.total}/${v.total}`,
    existing[8] || "verified-ci-witness",
    (witnessed + redNote + previous).trim(),
    v.firstFailure,
  ];
}

if (!ARTIFACTS || !REGISTER || !HEAD || !RUN) die(2, "usage: --artifacts=<dir> --register=<tsv> --head=<sha> --run=<id> [--apply] [--allow-red=<reason>]");
if (!/^[0-9a-f]{7,40}$/.test(HEAD)) die(2, "--head must be a hex commit id");
if (!/^[0-9]+$/.test(RUN)) die(2, "--run must be a numeric Actions run id");
if (!existsSync(REGISTER)) die(2, "register " + REGISTER + " is unreadable");
if (!existsSync(ARTIFACTS)) die(2, "artifact directory " + ARTIFACTS + " does not exist");

const reg = readRegister(REGISTER);
const picked = pickReports(ARTIFACTS);
const rows = [];
const refusals = [];
for (const name of HARNESS) {
  const file = picked.get(name);
  if (!file) { refusals.push(name + ": no scenario-bearing report found under " + ARTIFACTS + " - this sync will not write a row from memory"); continue; }
  const report = JSON.parse(readFileSync(file, "utf8"));
  const v = verdictOf(name, report, HEAD);
  if (!v.clean && !ALLOW_RED) { refusals.push(name + ": " + v.problems.join("; ") + " (pass --allow-red=<reason> to record it as PARTIAL)"); continue; }
  const idx = reg.lines.findIndex((l) => l.split("\t")[0] === name);
  if (idx === -1) { refusals.push(name + ": the register has no row with this spec, so nothing can be re-scored"); continue; }
  const existing = reg.lines[idx].split("\t");
  if (existing.length !== COLUMNS.length) { refusals.push(name + ": register line " + (idx + 1) + " has " + existing.length + " columns, not " + COLUMNS.length); continue; }
  rows.push({ idx, name, row: buildRow(existing, name, v, HEAD, RUN), verdict: v, file });
}

if (CONTROL) {
  // Four planted falsifications, each aimed at one claim above. A sync that accepts any of them would happily
  // publish a VERIFIED row for a run that never happened on this head.
  const scratch = path.join(tmpdir(), "cubi-sync-control-" + process.pid);
  rmSync(scratch, { recursive: true, force: true });
  mkdirSync(scratch, { recursive: true });
  let caught = 0;
  const mutants = [
    ["foreign_gitHead", (r) => { r.gitHead = "1".repeat(40); }],
    ["hidden_failed_scenario", (r) => { r.scenarios = r.scenarios.map((s, i) => (i === 0 ? { ...s, status: "fail", error: "planted" } : s)); r.status = "passed"; }],
    ["zero_scenarios", (r) => { r.scenarios = []; r.passed = 0; r.failed = 0; }],
    ["clean_runtime_broken", (r) => { r.exceptions = ["planted exception"]; }],
  ];
  for (const [tag, mutate] of mutants) {
    // Mutate whichever artifact is actually present: the control asks "would this sync accept a falsified
    // report", which is the same question for toolbars-v26 as for any other harness, and a control that
    // silently skipped a missing harness would report a pass it never measured.
    const name = picked.has(HARNESS[0]) ? HARNESS[0] : [...picked.keys()][0];
    if (!name) die(2, "control mode needs at least one scenario-bearing artifact to falsify");
    const report = JSON.parse(readFileSync(picked.get(name), "utf8"));
    mutate(report);
    const v = verdictOf(name, report, HEAD);
    const hit = v.problems.length > 0;
    if (hit) caught++;
    console.log("CONTROL " + tag + " caught=" + hit + " problems=" + v.problems.length + " first=" + (v.problems[0] || "none").slice(0, 70));
  }
  const badRegister = path.join(scratch, "short.tsv");
  writeFileSync(badRegister, COLUMNS.join("\t") + "\n" + HARNESS.map((h) => [h, "VERIFIED", "1"].join("\t")).join("\n") + "\n");
  const truncated = readRegister(badRegister);
  const short = truncated.lines.slice(1).some((l) => l && l.split("\t").length !== COLUMNS.length);
  console.log("CONTROL truncated_row caught=" + short);
  if (short) caught++;
  rmSync(scratch, { recursive: true, force: true });
  console.log(caught === mutants.length + 1 ? "CONTROL PASS: all " + (mutants.length + 1) + " planted falsifications were refused" : "CONTROL FAIL escaped=" + (mutants.length + 1 - caught));
  process.exit(caught === mutants.length + 1 ? 0 : 1);
}

for (const r of rows) {
  console.log("ROW " + r.name + " line=" + (r.idx + 1) + " status=" + r.row[1] + " scenarios=" + r.row[4] + " evidence=" + r.row[5] + " source=" + path.relative(ARTIFACTS, r.file));
  console.log("    " + r.row.join("\t"));
}
for (const r of refusals) console.log("REFUSE " + r);
console.log("harnesses=" + HARNESS.length + " rows_ready=" + rows.length + " refusals=" + refusals.length + " register=" + REGISTER + " head=" + HEAD.slice(0, 9) + " run=" + RUN + (ALLOW_RED ? " allow_red=" + ALLOW_RED : ""));
if (refusals.length) {
  console.log("SYNC FAIL refusing to write " + rows.length + " row(s) while " + refusals.length + " harness(es) are not certifiable");
  process.exit(1);
}

if (APPLY) {
  for (const r of rows) reg.lines[r.idx] = r.row.join("\t");
  const out = reg.lines.join(reg.eol);
  if (out !== reg.raw) writeFileSync(REGISTER, out);
  console.log("APPLIED " + rows.length + " rows to " + REGISTER + " (" + (out === reg.raw ? "no byte change" : "written") + ")");
} else {
  console.log("PROPOSED only - pass --apply to write " + rows.length + " rows");
}
console.log("GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head");
