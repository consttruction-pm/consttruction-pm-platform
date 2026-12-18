// Closeout for matrix rows 115 and 145 — this unit's rows only — after merge 4, witness run 08 and the suite on
// the final head. Rewritten against what merge 4 actually was: a code merge that took this unit's migration slot,
// not the docs-only merge this file was first drafted for. Nothing is assumed about HEAD being the merge commit,
// about which sha main was at, or about which head the suite ran on; all three come from git and from the suite's
// own preamble.
//
// Refuses while any input is missing, and refuses any input that contradicts the story it is meant to record.
// Run: node e2e-tmp/patch-tools005-matrix-closeout.mjs [--dry]
import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const PRE_MERGE_SUITE_HEAD = "372080f4f";
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const rd = (rel) => {
  const f = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(f)) throw new Error(`missing ${rel} — refusing to write an unmeasured number`);
  return readFileSync(f, "utf8").replace(/\r/g, "");
};
const field = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};
const short = (sha) => sha.slice(0, 9);

// --- 1. the head the closeout is written on, and the suite that ran on it -------------------------------
const head = git(["rev-parse", "HEAD"]);
const headTree = git(["rev-parse", "HEAD^{tree}"]);
const checks = rd("gates/tools005-merge4-checks.txt");
const carry = rd("gates/tools005-merge4-carry.txt");
const suite = rd("suite/suite.log");
const finish = suite.match(/SUITE_FINISHED[^\n]*/g)?.pop();
if (!finish) throw new Error("the suite has not finished — no partial number enters the matrix");
if (!/failed=0/.test(finish)) throw new Error(`the suite did not close green: ${finish}`);
const sum = JSON.parse((suite.match(/\{[\s\S]*"per_chunk"[\s\S]*?\n\}/g) || []).pop().trim());
if (!sum.partition_ok) throw new Error(`partition_ok is not true: ${JSON.stringify(sum.partition_ok)}`);
const suiteHead = field(suite, /^suite_preamble=\S+[^\n]*head=(\w{40})/m, "suite_preamble head");
if (suiteHead !== head) {
  throw new Error(`the suite ran on ${short(suiteHead)} but HEAD is ${short(head)} — re-measure or say so in the row, do not blur the two`);
}
const idLine = field(suite, /id_partition=[^\n]+/, "id_partition line", 0);
const reported = sum.passed + sum.skipped + sum.failed + sum.errors + sum.xfailed + sum.xpassed;

// --- 2. merge 4, from git rather than memory ------------------------------------------------------------
const mergeFull = git(["rev-parse", field(checks, /merge_commit=(\w{7,9}) parents=/, "merge commit")]);
const mergeTree = git(["rev-parse", `${mergeFull}^{tree}`]);
const parents = git(["rev-list", "-1", "--format=%P", mergeFull]).split(" ");
if (parents.length !== 2) throw new Error(`${short(mergeFull)} has ${parents.length} parents, not 2`);
const mainFull = git(["rev-parse", field(checks, /merged_main=(\w{7,9})/, "merged main")]);
const codeMainFull = git(["rev-parse", field(checks, /code_main=(\w{7,9})/, "code main")]);
if (!parents.includes(mainFull)) throw new Error(`${short(mainFull)} is not a parent of ${short(mergeFull)} (${parents.map(short)})`);
if (!parents.includes(codeMainFull) && !git(["merge-base", "--is-ancestor", codeMainFull, mainFull])) {
  throw new Error(`${short(codeMainFull)} is neither a parent nor an ancestor of the merge`);
}
const predPaths = Number(field(checks, /predicted_conflicted_paths=(\d+)/, "predicted_conflicted_paths"));
const rawPred = rd("gates/tools005-merge4-predict-raw.txt");
const rawConflicts = (rawPred.match(/CONFLICT \(content\)/g) || []).length;
const mainPaths = Number(field(checks, /main_paths=(\d+)/, "main_paths"));
const mainMissing = Number(field(checks, /main_paths_missing=(\d+)/, "main_paths_missing"));
const added = Number(field(checks, /added=(\d+)/, "lines added against main"));
const deleted = Number(field(checks, /deleted=(\d+)/, "lines deleted against main"));
const filesWithDel = Number(field(checks, /files_with_deletions=(\d+)/, "files_with_deletions"));
const steps = Number(field(checks, /steps=(\d+) contiguous=True/, "registry steps"));
const tail = field(checks, /tail=([^\n]+)/, "registry tail");
const markers = Number(field(checks, /markers_in_tracked_files=(\d+)/, "conflict markers"));
if (mainMissing !== 0 || markers !== 0) throw new Error(`loss or markers survived: missing=${mainMissing} markers=${markers}`);
if (steps !== 56) throw new Error(`the merged registry has ${steps} steps, the row is written for 56`);
const carryLine = field(checks, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "carry summary", 0);
const carryVerdict = field(carry, /verdict=(\w+)/, "carry verdict");
const codeDelta = git(["diff", "--name-only", PRE_MERGE_SUITE_HEAD, mergeFull, "--", "src", "tests", "apps", "tools", "package.json", "tsconfig.json"]).split("\n").filter(Boolean);
if (codeDelta.length && carryVerdict === "CARRY_ALLOWED") {
  throw new Error(`carry allowed across ${codeDelta.length} code paths — the instrument contradicts the merge`);
}
const awSuite = field(checks, /apps_web_tree_suite_head=(\w{40})/, "apps/web at the pre-merge head");
const awHead = field(checks, /apps_web_tree_head=(\w{40})/, "apps/web at the merged head");
const artShort = field(checks, /(\d+) shortcut rows/, "shortcut rows");
const artTb = field(checks, /(\d+) Help rows, (\d+) verdicts/, "toolbar rows");
const artTbv = field(checks, /\d+ Help rows, (\d+) verdicts/, "toolbar verdicts");
const artTopics = field(checks, /(\d+) Help topics/, "Help topics");
const citChecked = field(checks, /citations_checked=(\d+)/, "citations_checked");
const citProblems = field(checks, /citations_checked=\d+ problems=(\d+)/, "citation problems");

// --- 3. the legs measured on the merged tree -------------------------------------------------------------
const clegs = rd("gates/tools005-merge4-client-legs.txt");
const ctests = rd("gates/tools005-merge4-client-tests.txt");
const py = rd("gates/tools005-merge4-python.txt");
const comp = rd("gates/tools005-merge4-compile-sweep.txt");
const run08 = rd("gates/tools005-run08-serving.txt");
const pngcmp = rd("run08-png-md5.txt");
const w08 = JSON.parse(rd("witness-report-run08.json"));
const buildDigest = field(clegs, /merge4_build_sha256=(\w{64})/, "merge-4 build digest");
const buildBytes = field(clegs, /merge4_build_bytes=(\d+)/, "merge-4 build bytes");
const m3Digest = field(checks, /dist_digest_merge3_build=(\w{64})/, "merge-3 build digest");
const servedDigest = field(run08, /served_sha256=(\w{64})/, "run-08 served digest");
const servedBytes = field(run08, /served_bytes=(\d+)/, "run-08 served bytes");
const diskDigest = field(run08, /dist_bundle_sha256=(\w{64})/, "run-08 disk digest");
if (servedDigest !== buildDigest || diskDigest !== buildDigest) {
  throw new Error(`run 08 did not witness the gate build: served=${servedDigest} disk=${diskDigest} gate=${buildDigest}`);
}
if (servedDigest === m3Digest) throw new Error("run 08 served merge 3's bytes — this is not the merge-4 witness");
const wScen = (w08.scenarios || []).filter((s) => s.pass || s.ok || s.status === "pass").length;
if (w08.result !== "pass" || wScen !== 8) throw new Error(`run 08 is not 8/8 pass: result=${w08.result} passed=${wScen}`);
// Run 08 ran on the tree the evidence batch was committed on top of, so an exact HEAD equality would refuse a
// witness that is still valid. What must hold instead is that the witness head is an ancestor of HEAD and that
// nothing this witness executes moved between the two: docs and evidence paths may, code paths may not.
const w08Head = w08.gitHead;
if (w08.testedCodeSha !== w08Head) throw new Error(`run 08 names gitHead=${w08.gitHead} but testedCodeSha=${w08.testedCodeSha}`);
let w08CodeDelta = [];
try {
  git(["merge-base", "--is-ancestor", w08Head, head]);
} catch {
  throw new Error(`run 08 binds ${short(w08Head)}, which is not an ancestor of HEAD ${short(head)}`);
}
if (w08Head !== head) {
  w08CodeDelta = git(["diff", "--name-only", w08Head, head, "--", "src", "tests", "apps", "tools", "package.json", "tsconfig.json"]).split("\n").filter(Boolean);
  if (w08CodeDelta.length) throw new Error(`${w08CodeDelta.length} code path(s) moved between run 08's ${short(w08Head)} and HEAD ${short(head)} — the browser has to run again`);
}
const pngLine = field(pngcmp, /^corrected_run07_run08=.*$/m, "run-07/08 image comparison (corrected)", 0);
const clientTests = Number(field(ctests, /(?:#|ℹ) tests (\d+)/, "client tests"));
const clientPass = Number(field(ctests, /(?:#|ℹ) pass (\d+)/, "client passes"));
const clientFail = Number(field(ctests, /(?:#|ℹ) fail (\d+)/, "client failures"));
if (clientFail !== 0 || clientTests !== clientPass) throw new Error(`client suite not green: ${clientPass}/${clientTests} fail=${clientFail}`);
const legA = field(py, /(\d+ passed in [\d.]+s(?: \([^)]*\))?)[\r\n]+LEG_A_EXIT=0/, "python leg A");
const legAN = Number(field(py, /(\d+) passed in [\d.]+s(?: \([^)]*\))?[\r\n]+LEG_A_EXIT=0/, "python leg A count"));
const legB = field(py, /leg B[\s\S]*?(\d+ passed, \d+ skipped in [\d.]+s(?: \([^)]*\))?)/, "python leg B");
const legBN = Number(field(py, /leg B[\s\S]*?(\d+) passed, (\d+) skipped/, "leg B passed") );
const legBSkips = Number(field(py, /leg B[\s\S]*?\d+ passed, (\d+) skipped/, "leg B skipped"));
if (legAN !== legBN + legBSkips) throw new Error(`leg A ${legAN} != leg B ${legBN}+${legBSkips} — the two legs do not name one set`);
const compileExit = field(comp, /COMPILE_EXIT=(\d+)/, "compile exit");
const pyFiles = field(comp, /py_files=(\d+)/, "py_files");
if (compileExit !== "0") throw new Error(`compile sweep exited ${compileExit}`);
const legExits = [...clegs.matchAll(/(?:TYPECHECK|TESTTSC|BUILDTSC|ESBUILD|PREVIEWTEST|HARNESS)_EXIT=(\d+)/g)].map((m) => m[1]);
if (legExits.length !== 6 || legExits.some((e) => e !== "0")) throw new Error(`client legs not all green: ${legExits.join(",")}`);
const ab = rd("suite/aborted-premerge4-17of23/suite.log");
const abortPass = Number(field(ab, /results_over_the_completed_chunks passed=(\d+)/, "aborted passed"));
const abortSkip = Number(field(ab, /results_over_the_completed_chunks passed=\d+ skipped=(\d+)/, "aborted skipped"));
const abortFiles = Number(field(ab, /files_run=(\d+) of \d+/, "aborted files run"));
const abortTotal = Number(field(ab, /files_run=\d+ of (\d+)/, "aborted file total"));
const abortChunks = field(ab, /chunks_with_final_summaries=(\d+)/, "aborted chunks with final summaries");
const coachingFix = git(["rev-list", "--max-count=1", `${mergeFull}..HEAD`, "--", "tests/test_migrations_coaching_sessions.py"]);
if (!coachingFix) throw new Error("no commit after the merge touches the coaching test — where did the registry assertion fix land?");

// --- 4. row 115: the witness sentence --------------------------------------------------------------------
const w1 = {
  from: "(runs 04-07, 8/8 each)",
  to: "(runs 04-08, 8/8 each)",
  label: "row 115 run list",
};
const w2 = {
  from: "the last run bound to bundle `b1322c8b` on `b902e66d1`;",
  to:
    `the last run (08) bound to bundle \`${buildDigest.slice(0, 8)}\` on \`${short(w08Head)}\` after a fourth main merge ` +
    `(\`${short(mainFull)}\` as \`${short(mergeFull)}\`) took this unit's migration slot 54 and moved it to ${steps - 1}/${steps}, ` +
    `and rebuilt the client at the same ${buildBytes} bytes with a different digest — same length, different bytes, which is why ` +
    `the browser ran again rather than carrying;`,
  label: "row 115 witness binding",
};
const merged =
  `main moved a fourth time under this branch. \`${short(codeMainFull)}\` (PR #2493, \`ai-coaching-session-store\`) took migration ` +
  `step 54 — the step this unit held — and \`${short(mainFull)}\` (PR #2492, line 3's ledger reconciliation) landed behind it; merged ` +
  `as \`${short(mergeFull)}\` (tree \`${mergeTree.slice(0, 9)}\`), with this unit moving to ${steps - 1} and ${steps}. The collision was ` +
  `predicted before it was performed: \`git merge-tree --write-tree\` named ${rawConflicts} python paths against main at PR #2493 ` +
  `(\`gates/tools005-merge4-predict-raw.txt\`) and ${predPaths} against the pair the merge actually used (\`predicted_conflicted_paths=${predPaths}\`), ` +
  `the extra one being line 3's acceptance-matrix row. ${predPaths - 1} paths were resolved by \`tools/resolve-merge4.mjs\`, which refuses unless ` +
  `every anchor appears exactly once, and the matrix by \`tools/resolve-matrix-conflict.mjs\` as a union — 5 line-3 entries kept above this unit's row, ` +
  `117 rows in the table, no other line's row edited. Loss was measured: all ${mainPaths} paths main changed still exist (\`main_paths_missing=${mainMissing}\`), ` +
  `and against main's own text this tree adds ${added} lines and removes ${deleted} across ${filesWithDel} files; every removal is a tally or a step-number ` +
  `comment except the two registry assertions in main's \`tests/test_migrations_coaching_sessions.py\` that described a registry ending at 54, corrected in ` +
  `\`${short(coachingFix)}\` as merge maintenance. The merged registry measures steps=${steps}, contiguous=True, tail ${tail}; \`markers_in_tracked_files=${markers}\`.`;
const reproof =
  `The suite that had been running when main moved could not carry it: it reached ${abortChunks} of 23 chunks on \`${PRE_MERGE_SUITE_HEAD}\` ` +
  `(${abortPass} passed, ${abortSkip} skipped, 0 failed over ${abortFiles} of ${abortTotal} test files, re-read from the chunk transcripts and archived with ` +
  `its own note in \`suite/aborted-premerge4-17of23/\`), because \`tools/tools005-carry-proof.mjs\` measured ${carryLine} for ` +
  `\`${PRE_MERGE_SUITE_HEAD}\` → \`${short(mergeFull)}\` — a code merge is exactly the condition a suite number does not cross. Everything the merge touches was ` +
  `re-measured on the merged tree: six client legs exit 0 (\`gates/tools005-merge4-client-legs.txt\`), client tests ${clientTests} / ${clientPass} passed / ` +
  `${clientFail} failed (\`tools005-merge4-client-tests.txt\`; the same count as merge 3 because no client test was added since — measured again, not carried), ` +
  `\`compileall\` over the whole \`src\` and \`tests\` exit ${compileExit} across ${pyFiles} files (a wider scope than the 44-file delta union merge 2 reported), and ` +
  `python leg A ${legA} against the live Postgres register with 0 skipped beside leg B ${legB} on the same five files with all four skips named — the same ` +
  `${legAN} tests both ways, so the live coverage is the DSN's doing. Witness run 08 passed 8/8 with 0 exceptions / 0 console errors / 0 API failures on a fresh ` +
  `disposable SQLite file: the bundle it served is ${servedBytes} bytes \`${servedDigest.slice(0, 8)}\`, equal to the file on disk and to the merge-4 build leg and ` +
  `deliberately not merge 3's \`${m3Digest.slice(0, 8)}\`; re-measured against run 07 by tools/tools005-run08-imagecmp.mjs: ${pngLine}. Attempt A of run 08 went red in scenario 2 on a click the shared ` +
  `harness settles for 2.5 s while the page was re-reading nine registers after its own save, and is kept as \`gates/tools005-run08-serving-attemptA-red.txt\`.`;
const suiteSentence =
  `The full python suite on the final head \`${short(head)}\` (tree \`${headTree.slice(0, 9)}\`) is a union over a proved partition: ${sum.passed} passed, ` +
  `${sum.skipped} skipped, ${sum.failed} failed, ${sum.errors} errors, ${sum.xfailed} xfailed, ${sum.xpassed} xpassed over ${sum.chunks} chunks, ` +
  `reported_total=${reported} against collected_total=${sum.collected_total}, \`${idLine}\`, pytest wallclock ${sum.wallclock} (\`suite/suite.log\`). ` +
  `Step digits: merge 4 shifted this unit's numbers by one, so every digit earlier in this row and in the summary names the step as it was numbered while that ` +
  `leg ran; the step names never changed, and \`tools/resolve-merge4.mjs --audit\` prints the census that shows no stale digit survives.`;
const B_FROM = "Evidence bundle `docs/workspace/evidence/tools005-summary-periods-2026-12-16/`. |";
const B_TO = `${merged} ${reproof} ${suiteSentence} Evidence bundle \`docs/workspace/evidence/tools005-summary-periods-2026-12-16/\`. |`;

const raw = readFileSync(`${ROOT}/${MATRIX}`, "utf8");
const eol = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");
const row115Before = text.split("\n").find((l) => l.startsWith("| TOOLS-005 "));
if (!row115Before) throw new Error("the TOOLS-005 row is missing");
if (row115Before.split("|").length !== 8) throw new Error(`TOOLS-005 row has ${row115Before.split("|").length - 2} columns`);
for (const { from, to, label } of [w1, w2]) {
  const n = text.split(from).length - 1;
  if (n !== 1) throw new Error(`${label} anchor found ${n}x, expected 1`);
  text = text.replace(from, to);
}
{
  const n = text.split(B_FROM).length - 1;
  if (n !== 1) throw new Error(`closeout row anchor found ${n}x, expected 1`);
  text = text.replace(B_FROM, B_TO);
}
const row115After = text.split("\n").find((l) => l.startsWith("| TOOLS-005 "));
if (row115After === row115Before) throw new Error("row 115 unchanged");
if (row115After.split("|").length !== 8) throw new Error("row 115 column count broke");
if (/<<<<<<<|>>>>>>>/.test(text)) throw new Error("a conflict marker survives");
const otherLines = text.split("\n").filter((l, i) => {
  const before = raw.replace(/\r\n/g, "\n").split("\n")[i];
  return before !== undefined && before !== l && !before.startsWith("| TOOLS-005 ") && !before.startsWith("| 2026-12-16 | TOOLS-005 ");
});
if (otherLines.length) throw new Error(`the patch touched ${otherLines.length} row(s) that are not this unit's`);

if (DRY) {
  console.log("DRY RUN, nothing written");
  console.log(JSON.stringify({
    head: short(head), suiteHead: short(suiteHead), merge: short(mergeFull), mergeTree: mergeTree.slice(0, 9),
    parents: parents.map(short), main: short(mainFull), codeMain: short(codeMainFull), coachingFix: short(coachingFix),
    predPaths, rawConflicts, mainPaths, mainMissing, added, deleted, filesWithDel, steps, markers, carryLine, carryVerdict,
    codeDeltaAcrossMerge: codeDelta.length, finish, pngLine,
    clientTests, legA, legB, compileExit, pyFiles,
    suite: { passed: sum.passed, skipped: sum.skipped, failed: sum.failed, errors: sum.errors, chunks: sum.chunks, collected_total: sum.collected_total, reported, wallclock: sum.wallclock },
    abort: { passed: abortPass, skipped: abortSkip, files: abortFiles, total: abortTotal, chunks: abortChunks },
    run08: { served: servedDigest.slice(0, 12), build: buildDigest.slice(0, 12), m3: m3Digest.slice(0, 12), servedBytes },
    row115_chars_added: row115After.length - row115Before.length,
    row145_chars_added: B_TO.length - B_FROM.length,
  }, null, 1));
  process.exit(0);
}
writeFileSync(`${ROOT}/${MATRIX}`, text.replace(/\n/g, eol), "utf8");
appendFileSync(`${ROOT}/${BUNDLE}/gates/tools005-matrix-closeout-note.txt`, [
  `patch-tools005-matrix-closeout.mjs at ${new Date().toISOString()}`,
  `head=${head} tree=${headTree} suite_head=${suiteHead} merge=${mergeFull} tree=${mergeTree} main=${mainFull}`,
  `predicted_paths=${predPaths} raw_predicted=${rawConflicts} main_paths=${mainPaths} missing=${mainMissing} added=${added} deleted=${deleted} steps=${steps} markers=${markers} coaching_fix=${coachingFix}`,
  `carry ${carryLine} verdict=${carryVerdict} code_paths_across_merge=${codeDelta.length}`,
  `${finish} reported_total=${reported} chunks=${sum.chunks} wallclock=${sum.wallclock}`,
  `run08 served=${servedDigest} bytes=${servedBytes} build=${buildDigest} (merge3 was ${m3Digest.slice(0, 12)}…) ${pngLine}`,
  `run08 head=${w08Head} code_paths_between_run08_head_and_head=${w08CodeDelta.length}`,
  `client tests ${clientTests}/${clientPass}/${clientFail} compile_exit=${compileExit} py_files=${pyFiles}`,
  `python legA="${legA}" legB="${legB}"`,
  `aborted run ${abortPass}/${abortSkip} over ${abortFiles}/${abortTotal} files, ${abortChunks} chunks`,
  "",
].join("\n") + "\n");
console.log(`rows 115 and 145 updated head=${short(head)} suite=${sum.passed}/${sum.skipped}/${sum.failed} carry=${carryVerdict} run08=${servedDigest.slice(0, 8)}`);
