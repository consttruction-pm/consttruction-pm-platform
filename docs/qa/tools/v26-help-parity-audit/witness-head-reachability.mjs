#!/usr/bin/env node
// CB-58c instrument: is every CI-witnessed line-5 register row resting on a commit that is on main?
//
// Why this exists. The register cites witnesses as `github-actions run <id> (line5-browser-witness)`, and the run's
// own report records `gitHead == testedCodeSha == <head>`. Measured on 953d1c073 (2026-12-21) twelve of the fourteen
// rows the closure census pins as line-5 VERIFIED named a head that is not an ancestor of origin/main: the five
// CB-58 rows (4dd84a996), WS-009 (911e67f80), the five CB-53 rows (94bb52f2c) and wbs-cut-copy-paste (cac67b4aa).
// Under this repo's squash-merge workflow that is normal — a PR head never becomes an ancestor of main — but it
// means the commit a claim rests on may not exist in a fresh clone, so nobody can check the witness out, re-run the
// harness on it, or compare its tree. CB-58b/CB-58c re-witness each row on a head that IS on main; this file is the
// guard that makes a row drifting back to an unreachable head loud instead of quiet.
//
// Usage:
//   node witness-head-reachability.mjs [--register=<path>] [--main=<ref|sha>]
//   node witness-head-reachability.mjs --control=1        # plant falsifications, prove each is refused
//
// Exit codes: 0 all rows reachable, 1 a row is not, 2 the instrument's own inputs are missing (never a pass).
//
// Run it on a full clone (as the closure census is run), not inside a shallow CI checkout: a row whose witness
// commit was not fetched reads as commit_absent, which is an infrastructure answer to a documentation question.
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

const argv = process.argv.slice(2);
const arg = (name, dflt) => {
  const hit = argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.slice(name.length + 3) : dflt;
};
const CONTROL = arg("control", "") === "1";
const repo = execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim();
const REGISTER = path.join(repo, arg("register", "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"));
const MAIN = arg("main", "refs/remotes/origin/main");
const CI_EVIDENCE = /^github-actions run (\d+) \(line5-browser-witness\)$/;
const HEAD_IN_NOTE = /\bon ([0-9a-f]{7,40})\b/;

function git(...args) {
  try {
    return { rc: 0, out: execFileSync("git", args, { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim() };
  } catch (e) {
    return { rc: e.status ?? 1, out: String(e.stderr || e.message).trim() };
  }
}

function rows(registerPath) {
  if (!existsSync(registerPath)) {
    console.log("REACHABILITY ABORT: register " + registerPath + " is not on disk");
    process.exit(2);
  }
  if (git("rev-parse", "--verify", "--quiet", MAIN + "^{commit}").rc !== 0) {
    // A missing comparison ref would silently turn "not on main" into "on main". Refuse instead.
    console.log("REACHABILITY ABORT: " + MAIN + " does not resolve to a commit here (fetch it first)");
    process.exit(2);
  }
  const lines = readFileSync(registerPath, "utf8").split(/\r?\n/).filter(Boolean);
  const header = lines[0].split("\t");
  return { header, rows: lines.slice(1).map((l) => l.split("\t")) };
}

// One row -> one verdict. `on_main` is only ever yes after two positive checks: the object exists and the merge-base
// test passes, so an absent object can never read as reachable.
function judge(row) {
  const [name, status, , , , evidence, , , , note] = row;
  if (!CI_EVIDENCE.test(evidence)) return { name, status, skip: "not_a_ci_witness" };
  const run = evidence.match(CI_EVIDENCE)[1];
  const cited = (note || "").match(HEAD_IN_NOTE);
  if (!cited) return { name, status, run, finding: "no_head_cited" };
  const head = cited[1];
  if (git("cat-file", "-e", head + "^{commit}").rc !== 0) return { name, status, run, head, finding: "commit_absent" };
  if (git("merge-base", "--is-ancestor", head, MAIN).rc !== 0) return { name, status, run, head, finding: "not_on_main" };
  return { name, status, run, head, ok: true };
}

function reachability(t) {
  const out = [];
  const perRow = [];
  for (const r of t.rows) {
    const v = judge(r);
    perRow.push(v);
    if (v.finding) out.push("register " + v.name + ": witness head " + (v.head ?? "uncited") + " " + v.finding + " (run " + v.run + ")");
    else if (!v.skip && v.status === "VERIFIED" && !v.ok) out.push("register " + v.name + ": witness head not reachable");
  }
  return { out, perRow };
}

const table = rows(REGISTER);
const judged = reachability(table);

if (CONTROL) {
  // The register is red today, so a control that only asks "did this row produce a finding" passes vacuously. Each
  // case therefore plants on a SCRUBBED clone whose every CI row cites a head known to be on main: the baseline must
  // print zero findings, and a planted row must be the ONLY finding. The second falsification needs a commit that
  // exists but hangs off no ref; `git commit-tree` on git's empty tree writes exactly that - a dangling object, no
  // ref, no branch, no working-tree change - and the case aborts if the object turns out to be reachable anyway.
  const mainTip = git("rev-parse", "--short=9", MAIN + "^{commit}").out;
  const emptyTree = "4b825dc642cb6eb9a060e54bf8d69288fbee4904";
  const orphan = git("commit-tree", emptyTree, "-m", "line5 reachability control (dangling, unref'd)").out;
  if (
    git("cat-file", "-e", orphan + "^{commit}").rc !== 0 ||
    git("merge-base", "--is-ancestor", orphan, MAIN).rc === 0
  ) {
    console.log("CONTROL ABORT: planted orphan " + String(orphan).slice(0, 9) + " is not a usable non-ancestor");
    process.exit(2);
  }
  const ciIndexes = table.rows.map((r, i) => (CI_EVIDENCE.test(r[5] ?? "") ? i : -1)).filter((i) => i >= 0);
  const scrub = () => {
    const clone = structuredClone(table);
    for (const i of ciIndexes) clone.rows[i][9] = clone.rows[i][9].replace(HEAD_IN_NOTE, "on " + mainTip);
    return clone;
  };
  const baseline = reachability(scrub()).out;
  console.log(
    "CONTROL baseline_scrubbed rows=" + ciIndexes.length + " head=" + mainTip +
    " findings=" + baseline.length + (baseline[0] ? " first=" + baseline[0].slice(0, 110) : ""),
  );
  const cases = [
    ["head_object_absent", "commit_absent", (t) => {
      const i = ciIndexes[0];
      t.rows[i][9] = t.rows[i][9].replace(HEAD_IN_NOTE, "on deadbeefdeadbeefdeadbeefdeadbeefdeadbeef");
      return t.rows[i][0];
    }],
    ["head_exists_but_off_main", "not_on_main", (t) => {
      const i = ciIndexes[0];
      t.rows[i][9] = t.rows[i][9].replace(HEAD_IN_NOTE, "on " + orphan.slice(0, 9));
      return t.rows[i][0];
    }],
    ["head_not_named_in_note", "no_head_cited", (t) => {
      const i = ciIndexes[0];
      t.rows[i][9] = t.rows[i][9].replace(HEAD_IN_NOTE, "on the branch");
      return t.rows[i][0];
    }],
  ];
  let caught = 0;
  for (const [tag, expect, mutate] of cases) {
    const clone = scrub();
    const victim = mutate(clone);
    const found = reachability(clone).out;
    const hit = found.length === 1 && found[0].includes(victim) && found[0].includes(expect);
    if (hit) caught++;
    console.log(
      "CONTROL " + tag + " caught=" + hit + " findings=" + found.length +
      " want=" + expect + " first=" + (found[0] || "none").slice(0, 110),
    );
  }
  const green = baseline.length === 0;
  console.log(green && caught === cases.length
    ? "CONTROL PASS: scrubbed baseline green and all " + cases.length + " planted unreachable heads refused"
    : "CONTROL FAIL " + (green ? "escaped=" + (cases.length - caught) : "baseline_not_green"));
  process.exit(green && caught === cases.length ? 0 : 1);
}

let ciRows = 0, ok = 0;
for (const v of judged.perRow) {
  if (v.skip) continue;
  ciRows++;
  if (v.ok) ok++;
  console.log(
    "ROW " + v.name + " run=" + (v.run ?? "-") + " head=" + (v.head ? v.head.slice(0, 9) : "-") +
    " commit=" + (v.finding === "commit_absent" ? "absent" : "present") +
    " on_main=" + (v.ok ? "yes" : "no") + (v.finding ? " finding=" + v.finding : ""),
  );
}
console.log(
  "REACHABILITY ci_rows=" + ciRows + " on_main=" + ok + " unreachable=" + (ciRows - ok) +
  " main=" + MAIN.slice(-9) + " register=" + path.basename(REGISTER),
);
if (judged.out.length) {
  for (const f of judged.out) console.log("FINDING " + f);
  console.log("REACHABILITY RED " + judged.out.length + " row(s) cite a head this checkout cannot place on main");
  process.exit(1);
}
console.log("REACHABILITY GREEN every CI-witnessed row cites a head that is on " + MAIN);
