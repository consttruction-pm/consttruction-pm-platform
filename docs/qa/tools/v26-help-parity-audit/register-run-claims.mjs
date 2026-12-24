#!/usr/bin/env node
/**
 * HS-016 - read the register's own run citations back from Actions.
 *
 * The register (`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`) is the line's attestation surface: 136 rows, each
 * saying how many scenarios passed and which Actions run says so. Until today nothing asked the second half of that
 * question. `scenario-register-row-sync.mjs` scores an artifact it is handed; no instrument in the tree re-reads a
 * cited run and asks whether it still exists and whether it ended green. So a row can rest on a run that ended
 * `failure`, and a leg going red later would not say so.
 *
 * Measured 2026-12-23 (read-only census, recorded in this unit's witness.md): 131 `run <digits>` citations over 134
 * rows, 95 distinct runs, none missing from Actions. Five rows - `chart-box-v26`, `reports-cascade-v26`,
 * `resource-explorer-v26`, `summarize-v26`, `tools005-summary-periods-v26` - book
 * `github-actions run 50447520244 (line5-browser-witness)` as `verified-ci-witness`, and that run's conclusion is
 * `failure`. Each of those notes already carries the honest form: the scenarios came from the artifact GitHub
 * retained, and the witnessed harness is byte-identical to the one on main. That claim was prose. Here it is a
 * `git diff` against the run's own head.
 *
 * Three modes:
 *   --check   judge the register against a captured run map (default, offline, deterministic)
 *   --fetch   write that map from the Actions API (needs GITHUB_TOKEN or `gh`)
 *   --control plant one falsification per claim and refuse if any claim cannot fail
 *
 * The claims are in `PROBLEMS`. A row that cites no run at all is not a problem: 48 rows were booked before the
 * witness leg existed and their `evidence_source` says so (`isolated-log`, `spec re-run (isolated runtime)`, an
 * evidence directory). This gate judges the claims a row makes; it does not rewrite history it never claimed.
 * The tool reads and reports; it never edits the register.
 */

import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

// Resolved from where this file sits, so the gate runs on any host (tests/test_qa_tools_host_paths.py):
// HERE is docs/qa/tools/v26-help-parity-audit, four levels below the checkout root.
const HERE = dirname(fileURLToPath(import.meta.url));
const repo = resolve(HERE, "..", "..", "..", "..");

const REGISTER = process.env.CUBI_REGISTER_TSV || join(repo, "docs", "qa", "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv");
const RUN_MAP = join(HERE, "register-run-claims.json");
const HARNESS_DIR = "apps/web/e2e";

// The census rule, kept identical so the counts compare: a citation is the word `run` followed by digits.
const CITED = /\bruns?\s+(\d{6,})/gi;
// "github-actions run" with no digits behind it is a CI claim with nothing to resolve, so the phrase is matched
// separately from the id: the rule has to be able to see the case where the id is missing.
const CI_PHRASE = /^github-actions\s+run\b/i;
const CI_SOURCE = /^github-actions\s+run\s+(\d{6,})/i;
const DISCLOSE = /(harvested|retains for run)/i;
const BYTE_IDENTITY = /byte-identical/i;

/** Every claim this tool makes. `--control` plants one falsification for each of these eight. */
const PROBLEMS = {
  "ci-claim-unrunned": "an evidence_source naming github-actions must carry a run id",
  "primary-run-missing": "the run a row books must appear in the captured map",
  "cited-run-missing": "every run a note cites must appear in the captured map",
  "primary-run-not-green": "a VERIFIED row may not rest on a run that did not conclude success",
  "red-run-undisclosed": "a row resting on a red run must name that run and state the retained-artifact harvest",
  "harness-drifted-from-cited-head": "the harness on this head must be the harness the cited run witnessed",
  "harvest-claim-unreadable": "the byte-identity claim must be checkable here, or the exception saves nothing",
  "partial-reason-missing": "a PARTIAL row must say why in its note - the red is the finding, not an accident",
  "verified-with-failures": "a VERIFIED row must carry failed=0",
};

function readTsv(path) {
  const text = readFileSync(path, "utf8").replace(/^\uFEFF/, "");
  const lines = text.replace(/\r\n/g, "\n").split("\n").filter((line) => line.trim() !== "");
  const header = lines[0].split("\t");
  return lines.slice(1).map((line) => {
    const cells = line.split("\t");
    const row = {};
    header.forEach((key, i) => { row[key] = (cells[i] ?? "").trim(); });
    return row;
  });
}

/** One row's claims: the run it books, the runs its prose cites, and the file that must still be the witnessed one. */
export function rowClaims(row) {
  const blob = [row.note, row.first_failure, row.root_cause].filter(Boolean).join(" ");
  const cited = [...new Set([...blob.matchAll(CITED)].map((m) => m[1]))];
  const source = (row.evidence_source || "").match(CI_SOURCE);
  const primary = source ? source[1] : (cited[0] ?? null);
  if (source && !cited.includes(source[1])) cited.push(source[1]);
  return {
    spec: row.spec,
    status: row.status,
    failed: row.failed,
    primary,
    cited,
    ciSource: CI_PHRASE.test(row.evidence_source || ""),
    note: row.note || "",
    harness: `${HARNESS_DIR}/${row.spec}.mjs`,
  };
}

/**
 * Does the tree still hold the harness the note claims, against the cited run's own head?
 * `same` | `changed` | `no-head` (that commit is not in this clone) | `no-file` (this checkout has no such harness)
 * | `shallow` (the clone cannot see any history, which is an environment fact and not a register defect).
 */
function harvestState(claim, head, gitDir) {
  if (!existsSync(join(gitDir, claim.harness))) return "no-file";
  if (!head) return "no-head";
  if (shallowClone(gitDir)) return "shallow";
  try {
    execFileSync("git", ["-C", gitDir, "cat-file", "-e", `${head}^{commit}`], { stdio: "ignore" });
  } catch {
    return "no-head";
  }
  try {
    execFileSync("git", ["-C", gitDir, "diff", "--quiet", head, "--", claim.harness], { stdio: "ignore" });
    return "same";
  } catch {
    return "changed";
  }
}

/**
 * `actions/checkout` defaults to a shallow clone, so the commit a 2026-12-19 run tested is simply absent. Reporting
 * that as a register defect would make every CI leg red for a reason the register did not cause, so the rule records
 * it as unreadable instead - and `CUBI_GATE_REQUIRE_HISTORY=1` turns the soft answer back into a refusal, which is
 * what a full clone (a workstation, or a job that sets fetch-depth: 0) should be judged by.
 */
const shallowCache = new Map();
function shallowClone(gitDir) {
  if (process.env.CUBI_GATE_REQUIRE_HISTORY === "1") return false;
  if (!shallowCache.has(gitDir)) {
    let answer = false;
    try {
      answer = execFileSync("git", ["-C", gitDir, "rev-parse", "--is-shallow-repository"], { encoding: "utf8" }).trim() === "true";
    } catch {
      answer = false;
    }
    shallowCache.set(gitDir, answer);
  }
  return shallowCache.get(gitDir);
}

/** Judge one row against the run map. Returns the problems it refuses on and the notes that explain the verdict. */
export function judgeRow(claim, runs, gitDir = repo) {
  const problems = [];
  const notes = [];
  if (claim.ciSource && !claim.primary) problems.push("ci-claim-unrunned");
  if (claim.status === "PARTIAL" && !claim.note.trim()) problems.push("partial-reason-missing");
  if (claim.status === "VERIFIED" && Number(claim.failed || 0) !== 0) problems.push("verified-with-failures");
  if (!claim.primary) return { problems, notes, harvest: "not-applicable" };
  const run = runs[claim.primary];
  if (!run) problems.push("primary-run-missing");
  for (const id of claim.cited) if (!runs[id] && id !== claim.primary) problems.push("cited-run-missing");
  if (!run) return { problems, notes, harvest: "not-applicable" };

  const green = run.status === "completed" && run.conclusion === "success";
  if (green) return { problems, notes, harvest: "not-applicable" };
  if (claim.status === "PARTIAL") {
    notes.push("red-run-booked-partial");
    return { problems, notes, harvest: "not-applicable" };
  }
  const disclosed = new RegExp(`\\bruns?\\s+${claim.primary}\\b`, "i").test(claim.note)
    && DISCLOSE.test(claim.note) && BYTE_IDENTITY.test(claim.note);
  if (!disclosed) {
    problems.push("primary-run-not-green", "red-run-undisclosed");
    return { problems, notes, harvest: "not-applicable" };
  }
  const harvest = harvestState(claim, run.head_sha, gitDir);
  notes.push(`harvest:${harvest}`);
  if (harvest === "changed") problems.push("harness-drifted-from-cited-head", "primary-run-not-green");
  if (harvest === "no-head" || harvest === "no-file" || harvest === "shallow") {
    problems.push("harvest-claim-unreadable", "primary-run-not-green");
  }
  if (harvest === "same") notes.push("red-run-disclosed-and-verified");
  return { problems, notes, harvest };
}

export function judgeRegister(rows, runs, gitDir = repo) {
  const perRow = rows.map((row) => {
    const claim = rowClaims(row);
    const { problems, notes, harvest } = judgeRow(claim, runs, gitDir);
    return { ...claim, problems, notes, harvest };
  });
  const flagged = perRow.filter((r) => r.problems.length);
  return {
    rows: perRow.length,
    citations: perRow.reduce((n, r) => n + r.cited.length, 0),
    cited_runs: [...new Set(perRow.flatMap((r) => r.cited))].sort(),
    rows_without_citation: perRow.filter((r) => !r.cited.length).map((r) => r.spec),
    green_resting_on_red: perRow.filter((r) => r.notes.includes("red-run-disclosed-and-verified")).map((r) => r.spec),
    booked_partial_on_red: perRow.filter((r) => r.notes.includes("red-run-booked-partial")).map((r) => r.spec),
    problems: flagged.map((r) => ({
      spec: r.spec, status: r.status, primary: r.primary, problems: r.problems, harvest: r.harvest,
    })),
    counts: flagged.reduce((acc, r) => {
      r.problems.forEach((p) => { acc[p] = (acc[p] ?? 0) + 1; });
      return acc;
    }, {}),
    refusing: flagged.length,
  };
}

// ── --fetch: the run map, from the API this register already points at ────────────────────────────
async function apiGet(path, token) {
  if (token) {
    const res = await fetch(`https://api.github.com${path}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "User-Agent": "cubi-register-gate" },
    });
    if (!res.ok) throw new Error(`GET ${path} -> ${res.status}`);
    return res.json();
  }
  return JSON.parse(execFileSync("gh", ["api", path], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 }));
}

async function fetchRuns(ids, ownerRepo) {
  const token = process.env.GITHUB_TOKEN || process.env.GH_TOKEN || "";
  const map = {};
  for (const id of ids) {
    try {
      const run = await apiGet(`/repos/${ownerRepo}/actions/runs/${id}`, token);
      map[id] = {
        name: run.name, status: run.status, conclusion: run.conclusion, head_sha: run.head_sha,
        event: run.event, created_at: run.created_at, html_url: run.html_url,
      };
      process.stderr.write(`  run ${id} ${map[id].status}|${map[id].conclusion}\n`);
    } catch (error) {
      map[id] = { status: "error", conclusion: String(error).slice(0, 140), head_sha: null };
      process.stderr.write(`  run ${id} unreadable: ${error}\n`);
    }
  }
  return map;
}

// ── --control: one planted falsification per claim ────────────────────────────────────────────────
// A gate nobody has seen fail is a decoration. Each entry is the clean fixture plus the single edit that is supposed
// to break it; the run refuses if the named problems do not appear, so a claim that was deleted or weakened cannot
// pass --control by passing everything else. The `harvest` pair is the interesting one: it plants a real git
// repository, so the drift rule is tested against a commit rather than against a string. Both scratch repositories
// are removed when the verdict is written - a control that litters the host temp dir is not a control anyone can run
// twice.
const HARNESS_BODY = "export const witnessed = 1;\n";
const HARNESS_PATCHED = "export const witnessed = 2;\n";
const planted = [];

function plantRepo(body) {
  const dir = mkdtempSync(join(tmpdir(), "cubi-harvest-"));
  planted.push(dir);
  const git = (...args) => execFileSync("git", ["-C", dir, ...args], { stdio: "ignore" });
  git("init", "-q");
  git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "commit", "-q", "--allow-empty", "-m", "seed");
  mkdirSync(join(dir, HARNESS_DIR), { recursive: true });
  writeFileSync(join(dir, "apps", "web", "e2e", "widget-v26.mjs"), body);
  git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "add", "-A");
  git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "commit", "-q", "-m", "harness witnessed");
  const head = execFileSync("git", ["-C", dir, "rev-parse", "HEAD"], { encoding: "utf8" }).trim();
  return { dir, head };
}

const CLEAN_ROW = {
  spec: "widget-v26",
  status: "VERIFIED",
  failed: "0",
  evidence_source: "github-actions run 50000000001 (line5-browser-witness)",
  root_cause: "verified-ci-witness",
  note: "Scenario conversion witnessed in CI on abc1234: 4 scenarios, 4 pass / 0 fail; run 50000000001.",
  first_failure: "",
};
const GREEN_RUNS = { "50000000001": { status: "completed", conclusion: "success", head_sha: null } };
const RED_RUN = (head) => ({ "50000000001": { status: "completed", conclusion: "failure", head_sha: head } });
const HARVEST_NOTE = "Harvested from the artifact GitHub still retains for run 50000000001: 4 scenarios, "
  + "4 pass / 0 fail; the harness on main is byte-identical to the witnessed file.";

function controlCases() {
  const honest = plantRepo(HARNESS_BODY);
  const moved = plantRepo(HARNESS_BODY);
  writeFileSync(join(moved.dir, "apps", "web", "e2e", "widget-v26.mjs"), HARNESS_PATCHED);
  return [
    { claim: "clean-fixture", row: CLEAN_ROW, runs: GREEN_RUNS, gitDir: honest.dir, want: [] },
    { claim: "ci-claim-unrunned", row: { ...CLEAN_ROW, evidence_source: "github-actions run (line5-browser-witness)", note: "Scenario conversion witnessed in CI on abc1234: 4 scenarios, 4 pass / 0 fail." }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["ci-claim-unrunned"] },
    { claim: "primary-run-missing", row: CLEAN_ROW, runs: {}, gitDir: honest.dir, want: ["primary-run-missing"] },
    { claim: "cited-run-missing", row: { ...CLEAN_ROW, note: `${CLEAN_ROW.note} An earlier leg used run 50000000009.` }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["cited-run-missing"] },
    { claim: "primary-run-not-green", row: CLEAN_ROW, runs: RED_RUN(honest.head), gitDir: honest.dir, want: ["primary-run-not-green", "red-run-undisclosed"] },
    { claim: "red-run-undisclosed", row: { ...CLEAN_ROW, note: CLEAN_ROW.note.replace("run 50000000001.", "the leg was green.") }, runs: RED_RUN(honest.head), gitDir: honest.dir, want: ["primary-run-not-green", "red-run-undisclosed"] },
    { claim: "harness-drifted-from-cited-head", row: { ...CLEAN_ROW, note: HARVEST_NOTE }, runs: RED_RUN(moved.head), gitDir: moved.dir, want: ["harness-drifted-from-cited-head", "primary-run-not-green"] },
    { claim: "harvest-claim-unreadable", row: { ...CLEAN_ROW, note: HARVEST_NOTE }, runs: RED_RUN("0000000000000000000000000000000000000000"), gitDir: honest.dir, want: ["harvest-claim-unreadable", "primary-run-not-green"] },
    { claim: "harvest-exception-holds", row: { ...CLEAN_ROW, note: HARVEST_NOTE }, runs: RED_RUN(honest.head), gitDir: honest.dir, want: [] },
    { claim: "partial-reason-missing", row: { ...CLEAN_ROW, status: "PARTIAL", note: "" }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["partial-reason-missing"] },
    { claim: "verified-with-failures", row: { ...CLEAN_ROW, failed: "2" }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["verified-with-failures"] },
  ];
}

function control(gitDir) {
  const cases = controlCases();
  const results = [];
  const covered = new Set();
  let ok = true;
  for (const testCase of cases) {
    const dir = existsSync(testCase.gitDir) ? testCase.gitDir : gitDir;
    const verdict = judgeRegister([testCase.row], testCase.runs, dir);
    const seen = verdict.problems[0]?.problems ?? [];
    const flipped = testCase.want.every((p) => seen.includes(p))
      && (testCase.want.length > 0 || seen.length === 0);
    testCase.want.forEach((p) => covered.add(p));
    if (!flipped) ok = false;
    results.push({ claim: testCase.claim, want: testCase.want, seen, flipped });
  }
  const unguarded = Object.keys(PROBLEMS).filter((p) => !covered.has(p));
  const unfixed = results.filter((r) => !r.flipped).map((r) => r.claim);
  if (unguarded.length || unfixed.length) ok = false;
  for (const dir of planted.splice(0)) {
    try {
      rmSync(dir, { recursive: true, force: true, maxRetries: 3 });
    } catch {
      /* a host temp dir this run could not clear is not a register verdict */
    }
  }
  return { ok, unguarded, unfixed, results, claims: Object.keys(PROBLEMS).length };
}

// ── main ─────────────────────────────────────────────────────────────────────────────────────────
function arg(name, fallback = null) {
  const i = process.argv.indexOf(`--${name}`);
  if (i < 0) return fallback;
  const next = process.argv[i + 1];
  return next && !next.startsWith("--") ? next : true;
}

async function main() {
  const gitDir = resolve(String(arg("git", repo)));
  if (arg("control")) {
    const verdict = control(gitDir);
    process.stdout.write(`${JSON.stringify(verdict, null, 2)}\n`);
    if (arg("json")) writeFileSync(String(arg("json")), JSON.stringify(verdict, null, 2));
    if (!verdict.ok) {
      if (verdict.unguarded.length) process.stderr.write(`no planted falsification covers: ${verdict.unguarded.join(", ")}\n`);
      if (verdict.unfixed.length) process.stderr.write(`planted falsifications that did not refuse: ${verdict.unfixed.join(", ")}\n`);
      process.exit(1);
    }
    return;
  }
  const rows = readTsv(String(arg("register", REGISTER)));
  const ids = [...new Set(rows.map(rowClaims).flatMap((c) => c.cited))].sort();
  const outFile = arg("fetch");
  if (outFile) {
    const ownerRepo = String(arg("repo", "consttruction-pm/consttruction-pm-platform"));
    process.stderr.write(`fetching ${ids.length} distinct runs from ${ownerRepo}\n`);
    const map = await fetchRuns(ids, ownerRepo);
    writeFileSync(String(outFile), JSON.stringify({ captured_at: new Date().toISOString(), owner_repo: ownerRepo, runs: map }, null, 2));
    process.stderr.write(`wrote ${String(outFile)}\n`);
    return;
  }
  const runFile = String(arg("runs", RUN_MAP));
  if (!existsSync(runFile)) {
    process.stderr.write(`no run map at ${runFile}; make one with --fetch <path>\n`);
    process.exit(2);
  }
  const payload = JSON.parse(readFileSync(runFile, "utf8"));
  const runs = payload.runs ?? payload;
  const verdict = judgeRegister(rows, runs, gitDir);
  verdict.captured_at = payload.captured_at ?? null;
  if (arg("json")) writeFileSync(String(arg("json")), JSON.stringify(verdict, null, 2));
  const uncovered = verdict.cited_runs.filter((id) => !runs[id]);
  process.stdout.write(
    `register ${verdict.rows} rows, ${verdict.citations} citations, ${verdict.cited_runs.length} distinct runs, `
    + `${verdict.rows_without_citation.length} rows cite no run, ${uncovered.length} cited runs absent from the map\n`,
  );
  if (verdict.green_resting_on_red.length) process.stdout.write(`disclosed red-run harvests: ${verdict.green_resting_on_red.join(", ")}\n`);
  if (verdict.booked_partial_on_red.length) process.stdout.write(`booked PARTIAL on a red run: ${verdict.booked_partial_on_red.join(", ")}\n`);
  for (const row of verdict.problems) process.stdout.write(`  ${row.spec} [${row.status}] run ${row.primary}: ${row.problems.join(", ")}\n`);
  process.stdout.write(`${Object.keys(PROBLEMS).length} claims, ${verdict.refusing} rows refusing\n`);
  if (verdict.problems.length) process.exit(1);
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  main().catch((error) => { process.stderr.write(`${error.stack}\n`); process.exit(2); });
}
