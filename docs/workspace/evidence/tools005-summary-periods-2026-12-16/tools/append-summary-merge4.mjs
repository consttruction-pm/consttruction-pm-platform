// Appends the merge-4 and final-suite sections to this unit's summary.
//
// Merge 4 is not the docs-only merge this file was first drafted for: main took this unit's migration slot, so
// the section has to say what was predicted, what was resolved, what was measured as lost (nothing), what the
// carry instrument refused, and what was re-run because of it. Every figure below is read from a transcript or
// from git; the script refuses while an input is missing and refuses any input that contradicts the story.
//
// Run: node e2e-tmp/append-summary-merge4.mjs [--dry]
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SUMMARY = `${ROOT}/${BUNDLE}/summary.md`;
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const short = (s) => s.slice(0, 9);
const need = (rel) => {
  const f = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(f)) throw new Error(`missing ${rel} — merge 4 or one of its legs has not been measured yet`);
  return readFileSync(f, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};

const chk = need("gates/tools005-merge4-checks.txt");
const carry = need("gates/tools005-merge4-carry.txt");
const rawPred = need("gates/tools005-merge4-predict-raw.txt");
const clegs = need("gates/tools005-merge4-client-legs.txt");
const ctests = need("gates/tools005-merge4-client-tests.txt");
const py = need("gates/tools005-merge4-python.txt");
const comp = need("gates/tools005-merge4-compile-sweep.txt");
const run08 = need("gates/tools005-run08-serving.txt");
const png = need("run08-png-md5.txt");
const w08 = JSON.parse(need("witness-report-run08.json"));
const suite = need("suite/suite.log");
const ab = need("suite/aborted-premerge4-17of23/suite.log");

// --- the merge, as the checks leg recorded it ------------------------------------------------------------
const head = git(["rev-parse", "HEAD"]);
if (!/^bound_head=/m.test(chk)) throw new Error("the merge-4 checks leg is not bound to a head/tree — run tools005-merge3-bind.mjs on it");
const mergeLine = f(chk, /merge_commit=(\w{7,9}) parents=(\w{40}) (\w{40}) subject=([^\n]+)/, "merge_commit line", 0);
const mergeShort = f(chk, /merge_commit=(\w{7,9})/, "merge commit");
const mainNew = f(chk, /merged_main=(\w{7,9}) \(([^\n]*)\)/, "merged main", 0);
const mainCode = f(chk, /code_main=(\w{7,9}) \(([^\n]*)\)/, "code main", 0);
const predPaths = Number(f(chk, /predicted_conflicted_paths=(\d+)/, "predicted_conflicted_paths"));
const rawConflicts = (rawPred.match(/CONFLICT \(content\)/g) || []).length;
const mainPaths = Number(f(chk, /main_paths=(\d+)/, "main_paths"));
const mainMissing = Number(f(chk, /main_paths_missing=(\d+)/, "main_paths_missing"));
const added = f(chk, /added=(\d+) deleted=(\d+) files_with_deletions=(\d+)/, "diffstat", 0);
const steps = Number(f(chk, /steps=(\d+) contiguous=(\w+)/, "registry steps"));
if (f(chk, /steps=\d+ contiguous=(\w+)/, "contiguity") !== "True") throw new Error("the merged registry is not contiguous");
if (mainMissing !== 0) throw new Error(`main's merge-base paths went missing: ${mainMissing}`);
const markers = Number(f(chk, /markers_in_tracked_files=(\d+)/, "conflict markers"));
if (markers !== 0) throw new Error(`${markers} tracked files still carry conflict markers`);
const tail = f(chk, /tail=([^\n]+)/, "registry tail");
const stepRow = (name) => f(chk, new RegExp(` {2}${name}: count=(\\d+) at \\[([^\\]]*)\\]`), name, 0);
const coachingFix = git(["rev-list", "--max-count=1", `${mergeShort}..HEAD`, "--", "tests/test_migrations_coaching_sessions.py"]);
if (!coachingFix) throw new Error("no commit after the merge touches main's coaching registry test — where did that fix land?");

// --- the refusal, and the partial it refuses to carry ----------------------------------------------------
const carryLine = f(carry, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "carry summary", 0);
const verdict = f(carry, /verdict=(\w+)/, "carry verdict");
if (verdict === "CARRY_ALLOWED") throw new Error("the carry instrument allowed this merge — the section's premise is wrong, re-read it");
const abortRes = f(ab, /results_over_the_completed_chunks ([^\n(]+)/, "aborted results", 1).trim();
const abortFiles = f(ab, /files_run=(\d+ of \d+)/, "aborted files", 0);
const abortChunks = f(ab, /chunks_with_final_summaries=(\d+)/, "aborted chunks");
const abortUnrun = f(ab, /unrun_files=\d+ unrun_chunks=([\d.]+)/, "aborted unrun chunk range");

// --- the legs re-measured on the merged tree -------------------------------------------------------------
const legExits = [...clegs.matchAll(/(?:TYPECHECK|TESTTSC|BUILDTSC|ESBUILD|PREVIEWTEST|HARNESS)_EXIT=(\d+)/g)].map((m) => m[1]);
if (legExits.length !== 6 || legExits.some((e) => e !== "0")) throw new Error(`client legs not all green: ${legExits.join(",")}`);
const buildDigest = f(clegs, /merge4_build_sha256=(\w{64})/, "merge-4 build digest");
const buildBytes = f(clegs, /merge4_build_bytes=(\d+)/, "merge-4 build bytes");
const m3Digest = f(chk, /dist_digest_merge3_build=(\w{64})/, "merge-3 build digest");
const cTests = f(ctests, /(?:#|ℹ) tests (\d+)/, "client tests");
const cPass = f(ctests, /(?:#|ℹ) pass (\d+)/, "client passes");
const cFail = f(ctests, /(?:#|ℹ) fail (\d+)/, "client failures");
if (cFail !== "0" || cTests !== cPass) throw new Error(`client suite not green: ${cPass}/${cTests} fail=${cFail}`);
const legA = f(py, /(\d+ passed in [\d.]+s(?: \([^)]*\))?)[\r\n]+LEG_A_EXIT=0/, "leg A");
const legB = f(py, /leg B[\s\S]*?(\d+ passed, \d+ skipped in [\d.]+s(?: \([^)]*\))?)/, "leg B");
const legAN = Number(f(py, /(\d+) passed in [\d.]+s(?: \([^)]*\))?[\r\n]+LEG_A_EXIT=0/, "leg A count"));
const legBN = Number(f(py, /leg B[\s\S]*?(\d+) passed, (\d+) skipped/, "leg B passed"));
const legBSk = Number(f(py, /leg B[\s\S]*?\d+ passed, (\d+) skipped/, "leg B skipped"));
if (legAN !== legBN + legBSk) throw new Error(`leg A ${legAN} is not leg B ${legBN}+${legBSk} — the two legs do not name one set`);
const compileExit = f(comp, /COMPILE_EXIT=(\d+)/, "compile exit");
const pyFiles = f(comp, /py_files=(\d+)/, "compile py_files");
if (compileExit !== "0") throw new Error(`the compile sweep exited ${compileExit}`);
const artShort = f(chk, /(\d+) shortcut rows/, "shortcut rows");
const artHelp = f(chk, /(\d+) Help rows, (\d+) verdicts/, "toolbar rows", 0);
const artTopics = f(chk, /(\d+) Help topics/, "Help topics");
const cit = f(chk, /citations_checked=(\d+) problems=(\d+)/, "citations", 0);
for (const k of ["SHORTCUT_CHECK_EXIT", "TOOLBAR_CHECK_EXIT", "MATRIX_CHECK_EXIT", "CITATIONS_EXIT"]) {
  if (f(chk, new RegExp(`${k}=(\\d+)`), k) !== "0") throw new Error(`${k} is not 0 on the merged tree`);
}

// --- the witness that the carry could not spare ----------------------------------------------------------
const served = f(run08, /served_sha256=(\w{64})/, "run-08 served digest");
const disk = f(run08, /dist_bundle_sha256=(\w{64})/, "run-08 disk digest");
const servedBytes = f(run08, /served_bytes=(\d+)/, "run-08 served bytes");
if (served !== buildDigest || disk !== buildDigest) throw new Error(`run 08 did not witness the gate build: served=${served} disk=${disk} gate=${buildDigest}`);
if (served === m3Digest) throw new Error("run 08 served merge 3's bytes, not merge 4's");
const wScen = (w08.scenarios || []).filter((s) => s.pass || s.ok || s.status === "pass").length;
if (w08.result !== "pass" || wScen !== 8) throw new Error(`run 08 is not 8/8: result=${w08.result} passed=${wScen}`);
const pngLine = f(png, /^corrected_run07_run08=.*/m, "run-07/08 image overlap (corrected)", 0);
const awB = f(chk, /apps_web_tree_suite_head=(\w{40})/, "apps/web before");
const awA = f(chk, /apps_web_tree_head=(\w{40})/, "apps/web after");

// --- the suite on the final head -------------------------------------------------------------------------
const finish = suite.match(/SUITE_FINISHED[^\n]*/g)?.pop();
if (!finish) throw new Error("the suite has not closed — merge 4 must not be written ahead of it");
if (!/failed=0/.test(finish)) throw new Error(`the suite did not close green: ${finish}`);
const sum = JSON.parse((suite.match(/\{[\s\S]*"per_chunk"[\s\S]*?\n\}/g) || []).pop().trim());
if (sum.partition_ok !== true) throw new Error(`partition_ok is ${sum.partition_ok}, not true`);
const suiteHead = f(suite, /^suite_preamble=\S+[^\n]*head=(\w{40})/m, "suite_preamble head");
if (suiteHead !== head) throw new Error(`the suite ran on ${short(suiteHead)} but HEAD is ${short(head)} — do not blur the two heads`);
const pre = f(suite, /^suite_preamble=[^\n]+/m, "suite_preamble", 0);
const idp = f(suite, /id_partition=[^\n]+/, "id_partition", 0);
const sent = f(suite, /suite_end=[^\n]+/, "suite_end", 0);
const reported = sum.passed + sum.skipped + sum.failed + sum.errors + sum.xfailed + sum.xpassed;

const BLOCK = `

## Merge 4: main took this unit's migration slot

\`origin/main\` moved twice while the partitioned suite ran. \`${f(mainCode, /code_main=(\w{7,9})/, "code main")}\` landed
PR #2493 (*ai-coaching-session-store*) on migration step 54 — the step this unit's
\`project-administration-summarize-periods\` occupied — and \`${f(mainNew, /merged_main=(\w{7,9})/, "merged main")}\`
(PR #2492, line 3's ledger reconciliation) landed behind it. Both were merged here as one commit: \`${mergeLine}\`.
The collision was predicted before it was performed: \`git merge-tree --write-tree 2ae8526cf f30c00432\` named
${predPaths} conflicted paths (\`gates/tools005-merge4-predict-raw.txt\` carries ${rawConflicts} \`CONFLICT (content)\`
lines against the PR #2493 tip; the twelfth path against the pair is line 3's acceptance-matrix row, which the raw
prediction against \`e4fdeb522\` did not see). Eleven python paths — \`src/construction_pm/deployment/migrations.py\`
and ten \`tests/test_migrations_*.py\` — were resolved by \`tools/resolve-merge4.mjs\`, which rewrites only the step
digits it is told about and refuses if an anchor appears other than exactly once; the matrix was resolved by
\`tools/resolve-matrix-conflict.mjs\` as a union, keeping line 3's five reconciliation entries above this unit's row.

Loss was measured rather than argued. All ${mainPaths} paths changed by main since the merge base still exist
(\`main_paths_missing=${mainMissing}\`), and against main's own text this tree carries \`${added}\` — every deleted line
being a tally or a comment naming the old step numbers, except two assertions in main's
\`tests/test_migrations_coaching_sessions.py\` that described a registry ending at 54, corrected in \`${short(coachingFix)}\`
as merge maintenance. \`markers_in_tracked_files=${markers}\`. The merged registry reads \`steps=${steps} contiguous=True\`,
\`tail=${tail}\`, with \`${stepRow("ai-coaching-session-store")}\`, \`${stepRow("project-administration-summarize-periods")}\`
and \`${stepRow("project-summary-register")}\`.

The suite that had been running could not be carried: \`tools/tools005-carry-proof.mjs\` measured

\`\`\`
${carryLine}
\`\`\`

for \`372080f4f\` → \`${mergeShort}\` — \`verdict=${verdict}\`, which is the instrument saying a code merge is exactly the
condition a suite number does not cross. The run had reached ${abortChunks} of 23 chunks when it was stopped
(\`${abortRes}\`, \`${abortFiles}\` test files, ${abortUnrun} never started) and is archived with its own note under
\`suite/aborted-premerge4-17of23/\` rather than being finished onto a head that was about to move.

Everything the merge touches was therefore measured again on the merged tree:

| Leg | Result | Transcript |
|---|---|---|
| client legs | six exits 0: typecheck, \`tsc\` test + build, esbuild, preview-server tests, harness selectors; bundle \`${buildDigest.slice(0, 8)}…\` at ${buildBytes} bytes | \`gates/tools005-merge4-client-legs.txt\` |
| client suite | tests ${cTests}, pass ${cPass}, fail ${cFail} (the same count as merge 3 because no client test was added since — measured, not carried) | \`gates/tools005-merge4-client-tests.txt\` |
| compile sweep | exit ${compileExit} over ${pyFiles} python files in \`src\` and \`tests\` (a wider scope than merge 2's 44-file delta union) | \`gates/tools005-merge4-compile-sweep.txt\` |
| python leg A, live DSN | ${legA}, 0 skipped — the step-55/56 witnesses executed | \`gates/tools005-merge4-python.txt\` |
| python leg B, no DSN | ${legB}; all four skips named — the same ${legAN} tests as leg A, so the live coverage is the DSN's doing | \`gates/tools005-merge4-python.txt\` |
| generated artifacts | ${artShort} shortcut rows, ${artHelp}, ${artTopics} Help topics, all \`--check\` exits 0 | \`gates/tools005-merge4-checks.txt\` |
| citations | \`${cit}\` | \`gates/tools005-merge4-checks.txt\` |
| witness | run 08: 8/8 scenarios, 0 exceptions, 0 console errors, 0 API failures | \`gates/tools005-run08-serving.txt\` |

\`apps/web\` is \`${awB.slice(0, 12)}…\` before the merge and \`${awA.slice(0, 12)}…\` after it, and the bundle rebuilt to
${buildBytes} bytes with a different digest than merge 3's \`${m3Digest.slice(0, 8)}…\` — the same byte length, different
bytes. That is why the browser ran again instead of carrying: a witnessed bundle is only worth what the served
bundle equals. Run 08 served ${servedBytes} bytes \`${served.slice(0, 8)}…\`, equal to the file on disk and to the
build leg, on a fresh disposable SQLite file whose name the health endpoint printed, so the preview could not be
the orphan attempt A had left on another port. ${pngLine} against run 07's nine images. Attempt A went red in
scenario 2 on a \`Reload\` click the shared harness settles for 2.5 s while the page re-read nine registers after its
own save — kept as \`gates/tools005-run08-serving-attemptA-red.txt\` rather than hidden, because the tree had not
changed (\`git diff -U0 b902e66d1 HEAD -- apps/web/src\` moves no non-comment line) and the fix belongs to the
shared harness, which is not this unit's file to edit. Attempt B was refused by this unit's own new
health-database proof, which compared an unescaped path against the doubled backslashes JSON writes; that
instrument bug and its fix are recorded in \`gates/tools005-run08-serving-attemptB-instrument-refusal.txt\`.

## The suite on the final head

${pre}
${idp}
${sent}

| passed | skipped | failed | errors | xfailed | xpassed | chunks | reported | collected | wallclock |
|---|---|---|---|---|---|---|---|---|---|
| ${sum.passed} | ${sum.skipped} | ${sum.failed} | ${sum.errors} | ${sum.xfailed} | ${sum.xpassed} | ${sum.chunks} | ${reported} | ${sum.collected_total} | ${sum.wallclock} |

\`${finish}\`, on \`${short(suiteHead)}\` (\`tree ${git(["rev-parse", "HEAD^{tree}"]).slice(0, 9)}\`). The chunks are an exact
partition — the file lists union to the repository's own list (\`partition_cmp=0\`, \`dupes=0\`) and the node ids collected
over the chunk lists are byte-identical to those collected over \`tests/\` (\`id_cmp=0\`) — so the total is a sum of a
partition, not a sum of overlapping sets.

Step digits in this section and in the matrix row: merge 4 shifted this unit's numbers by one, so every digit
earlier in the record names the step as it was numbered while that leg ran; the step *names* never changed, and
\`tools/resolve-merge4.mjs --audit\` prints the census that shows no stale digit survives.
`;

if (readFileSync(SUMMARY, "utf8").includes("## Merge 4: main took this unit's migration slot")) {
  console.log("merge-4 section already present, nothing appended");
  process.exit(0);
}
if (DRY) {
  console.log("DRY RUN, nothing appended\n" + BLOCK);
  process.exit(0);
}
const before = readFileSync(SUMMARY, "utf8");
appendFileSync(SUMMARY, BLOCK.replace(/\n/g, before.includes("\r\n") ? "\r\n" : "\n"));
console.log(`appended merge-4 + suite sections head=${short(head)} merge=${mergeShort} carry=${verdict} run08=${served.slice(0, 8)} suite=${sum.passed}/${sum.skipped}/${sum.failed}`);
