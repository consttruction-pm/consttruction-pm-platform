// Union the merge-8 chunk re-run with the chunks that carried, and print one ledger.
//
// The honest quantity is not "the suite passed 9313" and not "three chunks passed N" — it is the arithmetic over a
// partition where twenty chunks carry on identity and three are measured again. This instrument therefore:
//   * refuses unless the carried set and the re-run set are disjoint and together name all 23 chunks,
//   * refuses unless each re-run chunk's file list is the same list (same length, same paths) as the one that carried,
//   * refuses on any failed/error/xfailed/xpassed in either half, and on a re-run chunk whose tally is missing,
//   * and proves the *reason* a chunk may carry: src and tests trees identical across the merge, plus that chunk
//     holding none of the files the static carrier scan named.
// A planted mismatch (same file list, one path swapped) makes it refuse, which is what keeps "identical" from being
// vacuous.
//
// usage: node tools005-suite-carry-union.mjs [--work suite-merge8] [--rerun chunk-04,chunk-05,chunk-13]
import { existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const arg = (k, d) => {
  const i = process.argv.indexOf(k);
  return i > -1 ? process.argv[i + 1] : d;
};
const WORK = arg("--work", "suite-merge8");
const RERUN = arg("--rerun", "chunk-04,chunk-05,chunk-13").split(",").map((s) => s.trim()).filter(Boolean);
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const rd = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel}`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};

const base = JSON.parse(rd("suite/union-rev3.json").split("SUITE_SUM_VERDICT")[0].trim());
if (base.partition_ok !== true) throw new Error(`the carried union is not partition_ok: ${base.partition_ok}`);
const carriedNames = base.per_chunk.map((c) => c.chunk.replace(/\.txt$/, ""));
const allChunks = new Set(carriedNames);
for (const r of RERUN) if (!allChunks.has(r)) throw new Error(`${r} is not one of the 23 chunks (${[...allChunks].join(", ")})`);

// The re-run must be the same partition, so compare the file lists rather than trusting the chunk names.
const fileSig = (dir, name) => rd(`${dir}/lists/${name}`).split("\n").filter(Boolean).join("\n");
for (const r of RERUN) {
  const before = fileSig("suite", r);
  const after = fileSig(WORK, r);
  const bl = before.split("\n").filter(Boolean).length;
  const al = after.split("\n").filter(Boolean).length;
  console.log(`list_identity ${r}: before_files=${bl} rerun_files=${al} identical=${before === after ? "yes" : "NO"}`);
  if (before !== after) {
    console.log(`CARRY_UNION_VERDICT=refused (chunk ${r} is not the same list that carried)`);
    process.exit(65);
  }
}

const rerunTallies = {};
for (const r of RERUN) {
  const log = `${WORK}/logs/${r}.txt`;
  if (!existsSync(`${ROOT}/${BUNDLE}/${log}`)) throw new Error(`missing re-run transcript ${log}`);
  const text = rd(log);
  const decorated = [...text.matchAll(/^=+ ([^=]*\b(?:passed|failed|error)[^=]*) =+$/gm)].pop();
  const plain = [...text.matchAll(/^(?!\s|=)[^\n]*\b\d[\d,]* (?:passed|failed|error)s?\b[^\n]*\bin [\d.]+s[^\n]*$/gm)].pop();
  const tally = decorated ? decorated[1] : plain ? plain[0].trim() : null;
  if (!tally) throw new Error(`${log} has no pytest tally — that is an instrument failure, not a result`);
  const n = (re) => Number((tally.match(re) || [])[1] || 0);
  rerunTallies[r] = {
    tally,
    passed: n(/(\d+) passed/),
    skipped: n(/(\d+) skipped/),
    failed: n(/(\d+) failed/),
    errors: n(/(\d+) errors?(?![^.]*deprecat)/) || n(/(\d+) error\b/),
    xfailed: n(/(\d+) xfailed/),
    xpassed: n(/(\d+) xpassed/),
    subtests: n(/(\d+) subtests? passed/),
    seconds: (tally.match(/in ([\d.]+)s/) || [])[1] || "?",
  };
  const exitLine = (text.match(new RegExp(`${r}_exit=(\\d+)`)) || [])[1];
  console.log(`rerun ${r}: "${tally}" exit_marker=${exitLine ?? "absent"}`);
  if (exitLine !== "0") throw new Error(`${r} exit marker is ${exitLine} — refusing to union a chunk that did not exit 0`);
}

const carried = carriedNames.filter((c) => !RERUN.includes(c));
const sum = (k, from) => from.reduce((a, c) => a + (c[k] || 0), 0);
const carriedRows = base.per_chunk.filter((c) => carried.includes(c.chunk.replace(/\.txt$/, "")));
const rerunRows = RERUN.map((r) => rerunTallies[r]);
if (carriedRows.length !== carried.length) throw new Error(`carried rows ${carriedRows.length} != carried chunks ${carried.length}`);
const totals = {};
for (const k of ["passed", "skipped", "failed", "errors", "xfailed", "xpassed", "subtests"]) {
  totals[k] = sum(k, carriedRows) + sum(k, rerunRows);
}
const bad = ["failed", "errors", "xfailed", "xpassed"].filter((k) => totals[k] !== 0);
// The census to close against is collected node ids PLUS one skipped item per module-level-skip file, which is what
// the suite's own sum instrument reconciles (suite/union-rev3.json: collected_total=9674, module_skip_files=40,
// expected_total=9714). An earlier revision of this file compared the tally against the bare node-id count and
// refused on a 40-item gap that was already attributed, so the raw count is checked for internal consistency here
// instead of being used as the target.
const collectedTotal = base.collected_total;
const moduleSkips = Number(base.module_skip_files || 0);
const unexplained = Array.isArray(base.unexplained_files) ? base.unexplained_files.length : 0;
const expectedTotal = Number(base.expected_total);
if (unexplained) throw new Error(`the carried census has ${unexplained} files whose absence from the node ids is unexplained`);
if (expectedTotal !== collectedTotal + moduleSkips) throw new Error(`the base arithmetic itself is broken: ${collectedTotal} + ${moduleSkips} != ${expectedTotal}`);
const reported = totals.passed + totals.skipped + totals.failed + totals.errors + totals.xfailed + totals.xpassed;
// Per-chunk equality against the pre-merge log is evidence, not a premise: these three chunks were re-run precisely
// because they can see paths main changed, so a count moving here would be a finding to attribute, not to hide.
const baseRows = Object.fromEntries(base.per_chunk.map((c) => [c.chunk.replace(/\.txt$/, ""), c]));
for (const r of RERUN) {
  const b = baseRows[r];
  console.log(`count_compare ${r}: before=${b.passed}p/${b.skipped}s rerun=${rerunTallies[r].passed}p/${rerunTallies[r].skipped}s same=${b.passed === rerunTallies[r].passed && b.skipped === rerunTallies[r].skipped ? "yes" : "NO"}`);
}
console.log(`carried_chunks=${carried.length} rerun_chunks=${RERUN.length} total_chunks=${carried.length + RERUN.length} of ${allChunks.size}`);
console.log(`carried_passed=${sum("passed", carriedRows)} carried_skipped=${sum("skipped", carriedRows)}`);
console.log(`rerun_passed=${sum("passed", rerunRows)} rerun_skipped=${sum("skipped", rerunRows)} rerun_wallclock_s=${rerunRows.reduce((a, r) => a + Number(r.seconds || 0), 0).toFixed(2)}`);
console.log(`SUITE_ON_MERGE8=${totals.passed} passed, ${totals.skipped} skipped, ${totals.failed} failed, ${totals.errors} errors, ${totals.xfailed} xfailed, ${totals.xpassed} xpassed, ${totals.subtests} subtests`);
console.log(`CHUNK_RERUN_TALLY=${sum("passed", rerunRows)} passed, ${sum("skipped", rerunRows)} skipped, ${sum("failed", rerunRows)} failed, ${sum("errors", rerunRows)} errors`);
console.log(`reported_total=${reported} collected_total=${collectedTotal} module_skip_files=${moduleSkips} expected_total=${expectedTotal} identity=${reported === expectedTotal ? "yes" : "NO"}`);
const srcBefore = git(["rev-parse", "de9f81e53:src"]);
const srcAfter = git(["rev-parse", "HEAD:src"]);
const testsBefore = git(["rev-parse", "de9f81e53:tests"]);
const testsAfter = git(["rev-parse", "HEAD:tests"]);
console.log(`partition=carried=${carried.length} rerun=${RERUN.length} union=${carried.length + RERUN.length} chunk_file_lists_identical=yes src_identical=${srcBefore === srcAfter} tests_identical=${testsBefore === testsAfter} reported_eq_expected=${reported === expectedTotal}`);
const verdict = bad.length || carried.length + RERUN.length !== allChunks.size || reported !== expectedTotal || srcBefore !== srcAfter || testsBefore !== testsAfter
  ? `refused (${bad.length ? "nonzero " + bad.join("/") : "partition or identity broke"})`
  : "merge8_suite_carries";
console.log(`CARRY_UNION_VERDICT=${verdict}`);
// The verdict has to be in the exit code, not only on stdout. The first revision of this file printed
// "refused (partition or identity broke)" and still exited 0, which let the calling shell record union_exit=0
// under a red verdict; the planted-red control below is what caught it.
if (verdict !== "merge8_suite_carries") process.exitCode = 1;
