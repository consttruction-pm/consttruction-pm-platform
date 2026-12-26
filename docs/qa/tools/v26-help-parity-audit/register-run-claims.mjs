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
 *   --fetch   write that map from the Actions API (needs GITHUB_TOKEN or `gh`); `--fetch=<path>` overrides the
 *             tracked map, which is what a bare `--fetch` refreshes since HS-022
 *   --control plant one falsification per claim and refuse if any claim cannot fail
 *
 * The claims are in `PROBLEMS`. A row that cites no run at all is not a problem: 48 rows were booked before the
 * witness leg existed and their `evidence_source` says so (`isolated-log`, `spec re-run (isolated runtime)`, an
 * evidence directory). This gate judges the claims a row makes; it does not rewrite history it never claimed.
 * The tool reads and reports; it never edits the register.
 */

import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";

// The non-CI citation classifier lives in the tool that rewrites it, so the census and the resolver cannot drift into
// two different meanings of "this row names a file". Importing it costs nothing at runtime for a CI-citing row.
import { judge as judgeCitation, trackedByName } from "./register-evidence-resolve.mjs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

// Resolved from where this file sits, so the gate runs on any host (tests/test_qa_tools_host_paths.py):
// HERE is docs/qa/tools/v26-help-parity-audit, four levels below the checkout root.
const HERE = dirname(fileURLToPath(import.meta.url));
const repo = resolve(HERE, "..", "..", "..", "..");

const REGISTER = process.env.CUBI_REGISTER_TSV || join(repo, "docs", "qa", "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv");
const RUN_MAP = join(HERE, "register-run-claims.json");
const EVIDENCE_BASELINE_PATH = join(HERE, "register-evidence-kinds.json");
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
  "evidence-citation-unresolvable": "a non-CI row that names an artifact must name one the index can still find",
  "evidence-citation-ambiguous": "a named basename must resolve to one tracked file, not to a guess",
  "evidence-phrase-only-grew": "a row booked without any named artifact may not join the 24 already in that class",
  "evidence-baseline-stale": "the phrase-only set must be the pinned one; a swap hides a regression behind a count, and a shrink is honest but has to be re-pinned so the floor cannot silently refill",
  "evidence-baseline-missing": "the evidence census needs its baseline file, or it is judging nothing",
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
 * `same` | `changed` | `no-head` (this clone holds full history but not that commit) | `no-file` (this checkout has no
 * such harness) | `shallow` (the commit is absent AND this clone cannot see history, so there is no subject here to
 * re-measure - an environment fact, not a register defect).
 *
 * Order matters and is the part that was wrong. Asking the shallow question first excused a shallow job that could
 * have answered: `fetch-depth: 0` clones are shallow-flagged only by their missing objects, and a witness run on the
 * checkout's own tip is diffable in any clone depth. So the commit is looked for first; only a commit that is not
 * there gets attributed to the clone's depth, and a full clone missing it keeps the refusal.
 */
function harvestState(claim, head, gitDir) {
  if (!existsSync(join(gitDir, claim.harness))) return "no-file";
  if (!head) return "no-head";
  try {
    execFileSync("git", ["-C", gitDir, "cat-file", "-e", `${head}^{commit}`], { stdio: "ignore" });
  } catch {
    return shallowClone(gitDir) ? "shallow" : "no-head";
  }
  try {
    execFileSync("git", ["-C", gitDir, "diff", "--quiet", head, "--", claim.harness], { stdio: "ignore" });
    return "same";
  } catch {
    return "changed";
  }
}

/**
 * `actions/checkout` defaults to depth 1, so the commit a witness run tested is simply absent from a CI leg.
 * `harvestState` returns `shallow` for that case alone - a commit missing in a clone that can see no history - and
 * `judgeRow` reports it as a count rather than a refusal, because every row would otherwise fail for a reason the
 * register did not cause. The softening is loud, not silent: `main` prints the affected specs on the census line.
 * `CUBI_GATE_REQUIRE_HISTORY=1` turns it back into `harvest-claim-unreadable`, which is what a workstation - or any
 * job that fetches the history the claim is about - is judged by.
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
  if (harvest === "no-head" || harvest === "no-file") problems.push("harvest-claim-unreadable", "primary-run-not-green");
  if (harvest === "same") notes.push("red-run-disclosed-and-verified");
  // Not a problem id, and deliberately not a silence either: the row's byte-identity claim is true or false against a
  // commit this checkout cannot open. `harvest_not_remeasured` carries it to the census line, where a reader sees
  // which rows the environment declined to check. Measured on PR #2847: the twelve disclosed rows are exactly this set
  // in a depth-1 leg and all answer `same` in a full clone.
  if (harvest === "shallow") notes.push("harvest-not-remeasured-in-this-clone");
  return { problems, notes, harvest };
}

/**
 * One non-CI row's evidence claim, judged against the tracked index.
 * `evidence` is { index, baseline }: the index comes from `git ls-files`, the baseline from
 * `register-evidence-kinds.json`. Rows that cite an Actions run belong to `judgeRow` and are skipped here, so the two
 * instruments never book the same claim twice.
 */
export function judgeEvidence(row, evidence) {
  if (!evidence) return { kind: "unchecked", problems: [] };
  if (CI_SOURCE.test(row.evidence_source || "")) return { kind: "ci", problems: [] };
  const verdict = judgeCitation(row, evidence.index, evidence.root);
  const problems = [];
  if (verdict.kind === "unresolvable" || verdict.kind === "unresolvable-dir") problems.push("evidence-citation-unresolvable");
  if (verdict.kind === "ambiguous") problems.push("evidence-citation-ambiguous");
  return { kind: verdict.kind, problems, mentions: verdict.mentions || [], dirs: verdict.dirs || [] };
}

export function evidenceCensus(rows, evidence) {
  const judged = rows.map((row) => ({ spec: row.spec, ...judgeEvidence(row, evidence) }));
  const nonCi = judged.filter((r) => r.kind !== "ci" && r.kind !== "unchecked");
  const kinds = {};
  for (const r of nonCi) kinds[r.kind] = (kinds[r.kind] ?? 0) + 1;
  const phraseOnly = nonCi.filter((r) => r.kind === "phrase-only").map((r) => r.spec);
  const problems = [];
  const baseline = evidence?.baseline ?? null;
  if (!baseline && evidence) problems.push("evidence-baseline-missing");
  if (baseline) {
    const pinned = baseline.phrase_only_specs ?? [];
    if (phraseOnly.length > pinned.length) problems.push("evidence-phrase-only-grew");
    // Both directions of mismatch refuse. Growing is the regression; swapping hides one behind a constant count; and a
    // shrink, though it is the honest way down, leaves a committed baseline that no longer describes the register - and
    // a stale-high floor lets the class refill to the old number without anyone re-reading it. Re-pinning a smaller set
    // is a two-line edit justified by the register itself, so the friction is deliberate and cheap.
    else if (phraseOnly.some((spec) => !pinned.includes(spec)) || pinned.some((spec) => !phraseOnly.includes(spec))) {
      problems.push("evidence-baseline-stale");
    }
  }
  return {
    kinds, phrase_only: phraseOnly, problems,
    unresolvable: nonCi.filter((r) => r.problems.includes("evidence-citation-unresolvable")).map((r) => r.spec),
    ambiguous: nonCi.filter((r) => r.problems.includes("evidence-citation-ambiguous")).map((r) => r.spec),
  };
}

export function judgeRegister(rows, runs, gitDir = repo, evidence = null) {
  const perRow = rows.map((row) => {
    const claim = rowClaims(row);
    const { problems, notes, harvest } = judgeRow(claim, runs, gitDir);
    const citation = judgeEvidence(row, evidence);
    return { ...claim, problems: [...problems, ...citation.problems], notes, harvest, evidenceKind: citation.kind };
  });
  const flagged = perRow.filter((r) => r.problems.length);
  const evidenceBlock = evidence ? evidenceCensus(rows, evidence) : null;
  return {
    rows: perRow.length,
    evidence: evidenceBlock,
    citations: perRow.reduce((n, r) => n + r.cited.length, 0),
    cited_runs: [...new Set(perRow.flatMap((r) => r.cited))].sort(),
    rows_without_citation: perRow.filter((r) => !r.cited.length).map((r) => r.spec),
    green_resting_on_red: perRow.filter((r) => r.notes.includes("red-run-disclosed-and-verified")).map((r) => r.spec),
    // Disclosed rows whose harness this clone could not re-open. Counted, named, and never folded into `refusing`.
    harvest_not_remeasured: perRow.filter((r) => r.harvest === "shallow").map((r) => r.spec),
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

// A booked non-CI row: no run id anywhere, so `judgeRow` has nothing to say about it and the evidence family owns it.
const EVIDENCE_ROW = {
  spec: "widget-v26",
  status: "VERIFIED",
  failed: "0",
  evidence_source: "isolated-log",
  root_cause: "verified-local",
  note: "9 scenarios passed; the log is at logs/gone-v26.log.",
  first_failure: "",
};
const EVIDENCE_BASELINE = (specs) => ({ phrase_only_specs: specs, kinds: { "phrase-only": specs.length } });

/** Mark an existing planted repository shallow the way `actions/checkout` does: the tip is recorded as a graft. */
function markShallow(dir, head) {
  writeFileSync(join(dir, ".git", "shallow"), `${head}\n`);
  return dir;
}

function controlCases() {
  const honest = plantRepo(HARNESS_BODY);
  const moved = plantRepo(HARNESS_BODY);
  writeFileSync(join(moved.dir, "apps", "web", "e2e", "widget-v26.mjs"), HARNESS_PATCHED);
  // Separate repositories so `shallowCache`, which is keyed by directory, cannot answer for a case it never looked at.
  const blind = plantRepo(HARNESS_BODY);
  markShallow(blind.dir, blind.head);
  const shallowMoved = plantRepo(HARNESS_BODY);
  markShallow(shallowMoved.dir, shallowMoved.head);
  writeFileSync(join(shallowMoved.dir, "apps", "web", "e2e", "widget-v26.mjs"), HARNESS_PATCHED);
  const strict = plantRepo(HARNESS_BODY);
  markShallow(strict.dir, strict.head);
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
    // A shallow clone where the witnessed commit is absent: the claim stays standing, the row is named as unmeasured.
    { claim: "shallow-clone-excuses-an-unmeasured-harvest", row: { ...CLEAN_ROW, note: HARVEST_NOTE },
      runs: RED_RUN("1111111111111111111111111111111111111111"), gitDir: blind.dir, want: [], soft: 1 },
    // The same environment still refuses a row that never disclosed its red leg, so the softening is not an escape hatch.
    { claim: "shallow-clone-still-refuses-an-undisclosed-red", row: CLEAN_ROW,
      runs: RED_RUN("1111111111111111111111111111111111111111"), gitDir: blind.dir, want: ["primary-run-not-green", "red-run-undisclosed"], soft: 0 },
    // Drift a shallow clone CAN see (the head is this repo's own tip) must still refuse: the answer is about the
    // commit's presence, never about the depth flag alone.
    { claim: "shallow-clone-still-refuses-measurable-drift", row: { ...CLEAN_ROW, note: HARVEST_NOTE },
      runs: RED_RUN(shallowMoved.head), gitDir: shallowMoved.dir, want: ["harness-drifted-from-cited-head", "primary-run-not-green"], soft: 0 },
    // The documented strict mode: identical bytes on disk, refusal back.
    { claim: "strict-history-turns-shallow-back-into-a-refusal", row: { ...CLEAN_ROW, note: HARVEST_NOTE },
      runs: RED_RUN("1111111111111111111111111111111111111111"), gitDir: strict.dir, want: ["harvest-claim-unreadable", "primary-run-not-green"],
      env: { CUBI_GATE_REQUIRE_HISTORY: "1" } },
    { claim: "partial-reason-missing", row: { ...CLEAN_ROW, status: "PARTIAL", note: "" }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["partial-reason-missing"] },
    { claim: "verified-with-failures", row: { ...CLEAN_ROW, failed: "2" }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["verified-with-failures"] },
    // The evidence family: same shape, but a non-CI row and a planted index instead of a planted run map.
    { claim: "evidence-citation-unresolvable", row: EVIDENCE_ROW, runs: GREEN_RUNS, gitDir: honest.dir, want: ["evidence-citation-unresolvable"],
      evidence: { root: honest.dir, index: new Map([["other.log", ["docs/qa/tools/v26-help-parity-audit/logs/other.log"]]]), baseline: EVIDENCE_BASELINE([]) } },
    { claim: "evidence-citation-ambiguous", row: { ...EVIDENCE_ROW, note: "The walk is in summary.md, which every evidence directory has." }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["evidence-citation-ambiguous"],
      evidence: { root: honest.dir, index: new Map([["summary.md", ["docs/workspace/evidence/a/summary.md", "docs/workspace/evidence/b/summary.md"]]]), baseline: EVIDENCE_BASELINE([]) } },
    { claim: "evidence-phrase-only-grew", row: { ...EVIDENCE_ROW, note: "9 scenarios passed on a fresh --reset database." }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["evidence-phrase-only-grew"],
      evidence: { root: honest.dir, index: new Map(), baseline: EVIDENCE_BASELINE([]) } },
    { claim: "evidence-baseline-stale", row: { ...EVIDENCE_ROW, note: "9 scenarios passed on a fresh --reset database." }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["evidence-baseline-stale"],
      evidence: { root: honest.dir, index: new Map(), baseline: EVIDENCE_BASELINE(["other-v26"]) } },
    { claim: "evidence-baseline-missing", row: { ...EVIDENCE_ROW, note: "9 scenarios passed on a fresh --reset database." }, runs: GREEN_RUNS, gitDir: honest.dir, want: ["evidence-baseline-missing"],
      evidence: { root: honest.dir, index: new Map(), baseline: null } },
    { claim: "evidence-exception-holds", row: { ...EVIDENCE_ROW, note: "See docs/qa/tools/v26-help-parity-audit/logs/widget-v26.log for the isolated walk." }, runs: GREEN_RUNS, gitDir: honest.dir, want: [],
      evidence: { root: honest.dir, index: new Map([["widget-v26.log", ["docs/qa/tools/v26-help-parity-audit/logs/widget-v26.log"]]]), baseline: EVIDENCE_BASELINE([]) } },
  ];
}

/** The evidence input for a census run: the tracked index, and the pinned phrase-only baseline if it is there. */
function evidenceFrom(gitDir, baselinePath) {
  let index;
  try {
    index = trackedByName(gitDir);
  } catch {
    return null; // not a git checkout (a packaged docs tree): the run census still applies.
  }
  const baseline = existsSync(baselinePath) ? JSON.parse(readFileSync(baselinePath, "utf8")) : null;
  return { root: gitDir, index, baseline, baselinePath };
}

function control(gitDir) {
  const cases = controlCases();
  const results = [];
  const covered = new Set();
  let ok = true;
  for (const testCase of cases) {
    const dir = existsSync(testCase.gitDir) ? testCase.gitDir : gitDir;
    // Per-case environment, restored after the read, so the strict-history plant cannot leak into its neighbours.
    const saved = testCase.env ? Object.entries(testCase.env).map(([k]) => [k, process.env[k]]) : null;
    if (testCase.env) for (const [k, v] of Object.entries(testCase.env)) process.env[k] = v;
    let verdict;
    try {
      verdict = judgeRegister([testCase.row], testCase.runs, dir, testCase.evidence ?? null);
    } finally {
      if (saved) for (const [k, v] of saved) { if (v === undefined) delete process.env[k]; else process.env[k] = v; }
    }
    // Census-level claims (`evidence-phrase-only-grew` and friends) belong to the register, not to a row, so the
    // control reads both lists: a plant that only the census can see still has to refuse.
    const seen = [...(verdict.problems[0]?.problems ?? []), ...(verdict.evidence?.problems ?? [])];
    // `soft` pins the loud half of the shallow rule: the count itself, not just the absence of a refusal.
    const flipped = testCase.want.every((p) => seen.includes(p))
      && (testCase.want.length > 0 || seen.length === 0)
      && (testCase.soft === undefined || verdict.harvest_not_remeasured.length === testCase.soft);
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
  // Both spellings, because `--fetch=path` used to read as "flag absent" and fall through to --check silently: the
  // operator asked for one mode and got another, with a census line that looked like a verdict. Measured 2026-12-24.
  const eq = process.argv.find((a) => a.startsWith(`--${name}=`));
  if (eq !== undefined) return eq.slice(name.length + 3);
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
  // A bare `--fetch` handed the parser's boolean back, so the tool wrote a file named `true` in the current directory
  // and left the pinned map untouched - a refetch that looked like it ran. Measured 2026-12-24 while HS-022 pinned
  // its leg. `--check` already defaults to the tracked map, so `--fetch` now refreshes that same file.
  const target = outFile === true ? String(RUN_MAP) : outFile;
  if (target) {
    const ownerRepo = String(arg("repo", "consttruction-pm/consttruction-pm-platform"));
    process.stderr.write(`fetching ${ids.length} distinct runs from ${ownerRepo}\n`);
    const map = await fetchRuns(ids, ownerRepo);
    // Every run the API could not be read for comes back as `status: "error"`, and `--check` judges a row against
    // whatever the file says. Measured 2026-12-24 while HS-022 pinned its leg: the fetch ran through a TLS outage,
    // 115 of 119 entries were written as transport errors, and the gate then refused 89 rows for a register defect
    // that lived in the network. A pin is a claim, so a fetch that could not read the API is refused here rather than
    // committed as fact; `CUBI_GATE_FETCH_ALLOW_ERRORS=1` writes the map anyway for a reader who wants the census.
    const errored = Object.values(map).filter((r) => r.status === "error").length;
    if (errored && !process.env.CUBI_GATE_FETCH_ALLOW_ERRORS) {
      process.stderr.write(`FETCH ABORTED: ${errored} of ${ids.length} runs unreadable - ${String(target)} left as it was; retry when the API is reachable (or CUBI_GATE_FETCH_ALLOW_ERRORS=1)\n`);
      process.exit(2);
    }
    writeFileSync(String(target), JSON.stringify({ captured_at: new Date().toISOString(), owner_repo: ownerRepo, runs: map }, null, 2));
    process.stderr.write(`wrote ${String(target)}\n`);
    return;
  }
  const runFile = String(arg("runs", RUN_MAP));
  if (!existsSync(runFile)) {
    process.stderr.write(`no run map at ${runFile}; make one with --fetch <path>\n`);
    process.exit(2);
  }
  const payload = JSON.parse(readFileSync(runFile, "utf8"));
  const runs = payload.runs ?? payload;
  const evidence = evidenceFrom(gitDir, String(arg("evidence-baseline", EVIDENCE_BASELINE_PATH)));
  const verdict = judgeRegister(rows, runs, gitDir, evidence);
  verdict.captured_at = payload.captured_at ?? null;
  if (arg("json")) writeFileSync(String(arg("json")), JSON.stringify(verdict, null, 2));
  const uncovered = verdict.cited_runs.filter((id) => !runs[id]);
  process.stdout.write(
    `register ${verdict.rows} rows, ${verdict.citations} citations, ${verdict.cited_runs.length} distinct runs, `
    + `${verdict.rows_without_citation.length} rows cite no run, ${uncovered.length} cited runs absent from the map\n`,
  );
  if (verdict.green_resting_on_red.length) process.stdout.write(`disclosed red-run harvests: ${verdict.green_resting_on_red.join(", ")}\n`);
  if (verdict.harvest_not_remeasured.length) {
    process.stdout.write(
      `harvest NOT RE-MEASURED for ${verdict.harvest_not_remeasured.length} disclosed row(s): `
      + `${verdict.harvest_not_remeasured.join(", ")}\n`
      + `  reason: this checkout is shallow, so the witnessed commits are absent and byte-identity has no subject to `
      + `diff against here - an environment fact, not a verified claim. Re-run in a full clone, or with `
      + `CUBI_GATE_REQUIRE_HISTORY=1, where the same rows are measured (or refuse).\n`,
    );
  }
  if (verdict.booked_partial_on_red.length) process.stdout.write(`booked PARTIAL on a red run: ${verdict.booked_partial_on_red.join(", ")}\n`);
  for (const row of verdict.problems) process.stdout.write(`  ${row.spec} [${row.status}] run ${row.primary}: ${row.problems.join(", ")}\n`);
  process.stdout.write(`${Object.keys(PROBLEMS).length} claims, ${verdict.refusing} rows refusing\n`);
  if (verdict.evidence) {
    const ev = verdict.evidence;
    process.stdout.write(
      `evidence ${Object.values(ev.kinds).reduce((n, k) => n + k, 0)} non-CI rows, `
      + `${ev.kinds["relocatable"] ?? 0} relocate, ${ev.kinds["resolvable"] ?? 0} resolve as written, `
      + `${ev.kinds["dir-only"] ?? 0} cite a directory, ${ev.phrase_only.length} phrase-only against a baseline of `
      + `${evidence.baseline?.phrase_only_specs?.length ?? "none"}, ${ev.unresolvable.length} unresolvable, ${ev.ambiguous.length} ambiguous
`,
    );
    for (const spec of [...ev.unresolvable, ...ev.ambiguous]) process.stdout.write(`  EVIDENCE ${spec}: does not resolve to one tracked file
`);
    for (const problem of ev.problems) process.stdout.write(`  EVIDENCE-CENSUS ${problem}
`);
  }
  if (verdict.problems.length || verdict.evidence?.problems?.length) process.exit(1);
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url))) {
  main().catch((error) => { process.stderr.write(`${error.stack}\n`); process.exit(2); });
}
