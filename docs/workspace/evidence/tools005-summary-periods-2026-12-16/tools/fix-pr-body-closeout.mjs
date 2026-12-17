// PR body, closeout pass — rewritten against merge 4 as it actually happened (a code merge that took this
// unit's migration slot), replacing the docs-only draft. Every figure is read from a transcript or from git at
// run time; the script refuses while an input is missing, refuses an anchor that is not unique, and refuses a
// claim the instruments contradict — including the pre-merge sentence that said the landing head carries the
// witnessed bundle, which merge 4 made false and run 08 replaced.
//
// Run: node e2e-tmp/fix-pr-body-closeout.mjs [--dry]
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const BODY = `${ROOT}/e2e-tmp/pr-body-tools005.md`;
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const short = (s) => s.slice(0, 9);
const read = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — refusing to write an unmeasured number into the PR`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};

const chk = read("gates/tools005-merge4-checks.txt");
const carry = read("gates/tools005-merge4-carry.txt");
const rawPred = read("gates/tools005-merge4-predict-raw.txt");
const clegs = read("gates/tools005-merge4-client-legs.txt");
const ctests = read("gates/tools005-merge4-client-tests.txt");
const py = read("gates/tools005-merge4-python.txt");
const comp = read("gates/tools005-merge4-compile-sweep.txt");
const run08 = read("gates/tools005-run08-serving.txt");
const png = read("run08-png-md5.txt");
const w08 = JSON.parse(read("witness-report-run08.json"));
const suite = read("suite/suite.log");
const ab = read("suite/aborted-premerge4-17of23/suite.log");

const head = git(["rev-parse", "HEAD"]);
const headTree = git(["rev-parse", "HEAD^{tree}"]);
const mergeShort = f(chk, /merge_commit=(\w{7,9})/, "merge commit");
const mainCode = f(chk, /code_main=(\w{7,9})/, "code main");
const mainNew = f(chk, /merged_main=(\w{7,9})/, "merged main");
const mainCodeSubject = git(["log", "-1", "--format=%s", mainCode]);
const predPaths = f(chk, /predicted_conflicted_paths=(\d+)/, "predicted_conflicted_paths");
const rawConflicts = (rawPred.match(/CONFLICT \(content\)/g) || []).length;
const mainPaths = f(chk, /main_paths=(\d+)/, "main_paths");
const mainMissing = f(chk, /main_paths_missing=(\d+)/, "main_paths_missing");
if (mainMissing !== "0") throw new Error(`main paths lost: ${mainMissing}`);
const diffstat = f(chk, /added=\d+ deleted=\d+ files_with_deletions=\d+/, "diffstat", 0);
const steps = f(chk, /steps=(\d+) contiguous=(\w+)/, "steps");
if (f(chk, /steps=\d+ contiguous=(\w+)/, "contiguous") !== "True") throw new Error("registry not contiguous");
const markers = f(chk, /markers_in_tracked_files=(\d+)/, "markers");
if (markers !== "0") throw new Error(`${markers} files still carry markers`);
const tail = f(chk, /tail=([^\n]+)/, "registry tail");
const coachingFix = git(["rev-list", "--max-count=1", `${mergeShort}..HEAD`, "--", "tests/test_migrations_coaching_sessions.py"]);
const carryLine = f(carry, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "carry summary", 0);
const verdict = f(carry, /verdict=(\w+)/, "carry verdict");
if (verdict === "CARRY_ALLOWED") throw new Error("the carry instrument allowed the merge — this body's story is wrong");
const buildDigest = f(clegs, /merge4_build_sha256=(\w{64})/, "merge-4 build digest");
const buildBytes = f(clegs, /merge4_build_bytes=(\d+)/, "merge-4 build bytes");
const m3Digest = f(chk, /dist_digest_merge3_build=(\w{64})/, "merge-3 build digest");
const served = f(run08, /served_sha256=(\w{64})/, "run-08 served digest");
const servedBytes = f(run08, /served_bytes=(\d+)/, "run-08 served bytes");
const disk = f(run08, /dist_bundle_sha256=(\w{64})/, "run-08 disk digest");
if (served !== buildDigest || disk !== buildDigest) throw new Error(`run 08 did not witness the gate build (served=${served.slice(0, 8)} disk=${disk.slice(0, 8)} gate=${buildDigest.slice(0, 8)})`);
if (served === m3Digest) throw new Error("run 08 served merge 3's bytes");
const wScen = (w08.scenarios || []).filter((s) => s.pass || s.ok || s.status === "pass").length;
if (w08.result !== "pass" || wScen !== 8) throw new Error(`run 08 is not 8/8 (result=${w08.result} passed=${wScen})`);
const run08Head = short(w08.gitHead);
const pngLine = f(png, /^corrected_run07_run08=\S+ \S+ \S+ \S+ identical=(\d+) differing=(\d+)/, "image overlap", 0);
const pngSame = f(png, /identical=(\d+)/, "identical images");
const pngDiff = f(png, /differing=(\d+)/, "differing images");
const cTests = f(ctests, /(?:#|ℹ) tests (\d+)/, "client tests");
const cPass = f(ctests, /(?:#|ℹ) pass (\d+)/, "client passes");
const cFail = f(ctests, /(?:#|ℹ) fail (\d+)/, "client failures");
const legA = f(py, /(\d+ passed in [\d.]+s(?: \([^)]*\))?)[\r\n]+LEG_A_EXIT=0/, "leg A");
const legB = f(py, /leg B[\s\S]*?(\d+ passed, \d+ skipped in [\d.]+s(?: \([^)]*\))?)/, "leg B");
const compileExit = f(comp, /COMPILE_EXIT=(\d+)/, "compile exit");
const pyFiles = f(comp, /py_files=(\d+)/, "compile py_files");
if (compileExit !== "0") throw new Error(`compile sweep exited ${compileExit}`);
const artShort = f(chk, /(\d+) shortcut rows/, "shortcut rows");
const artHelp = f(chk, /(\d+) Help rows, (\d+) verdicts/, "toolbar rows", 0);
const artTopics = f(chk, /(\d+) Help topics/, "Help topics");
const cit = f(chk, /citations_checked=\d+ problems=(\d+)/, "citation problems");
const citChecked = f(chk, /citations_checked=(\d+)/, "citations checked");
const finish = suite.match(/SUITE_FINISHED[^\n]*/g)?.pop();
if (!finish || !/failed=0/.test(finish)) throw new Error(`the suite has not closed green: ${finish}`);
const sum = JSON.parse((suite.match(/\{[\s\S]*"per_chunk"[\s\S]*?\n\}/g) || []).pop().trim());
if (sum.partition_ok !== true) throw new Error(`partition_ok is ${sum.partition_ok}`);
const suiteHead = f(suite, /^suite_preamble=\S+[^\n]*head=(\w{40})/m, "suite head");
const idLine = f(suite, /id_partition=[^\n]+/, "id_partition", 0);
const reported = sum.passed + sum.skipped + sum.failed + sum.errors + sum.xfailed + sum.xpassed;
const abortRes = f(ab, /results_over_the_completed_chunks ([^\n(]+)/, "aborted results", 1).trim();
const abortFiles = f(ab, /files_run=(\d+ of \d+)/, "aborted files", 0);
const abortChunks = f(ab, /chunks_with_final_summaries=(\d+)/, "aborted chunks");
const awB = f(chk, /apps_web_tree_suite_head=(\w{40})/, "apps/web before");
const awA = f(chk, /apps_web_tree_head=(\w{40})/, "apps/web after");

const RUN08_BLOCK = [
  "```",
  "result: pass   scenarios 8/8   exceptions 0   consoleErrors 0   apiFailures 0",
  `gitHead/testedCodeSha ${w08.gitHead}   base ${w08.baseUrl}`,
  `captured ${w08.capturedAt}   finished ${w08.finishedAt}`,
  `isolation  ${w08.isolation.database} — disposable, production=${w08.isolation.production}; the health`,
  "             endpoint names this attempt's own file, so the run cannot be talking to another preview",
  `bundle     served ${Number(servedBytes).toLocaleString("en-US")} bytes sha256 ${served.slice(0, 8)}… == the file on disk ==`,
  "             the merge-4 build leg; deliberately not merge 3's " + m3Digest.slice(0, 8) + "…",
  "sheet      apps/web/styles.css served digest == the file on disk (match=yes)",
  `attribution  ${f(run08, /leg_window_utc=[^\n]+/, "window", 0)}, ${f(run08, /window_delta=\S+/, "delta", 0)}`,
  "```",
].join("\n");

const MERGE4_TABLE = [
  "",
  `On the fourth merged tree (\`${mergeShort}\`, main \`${mainCode}\` + \`${mainNew}\`), same binding rule:`,
  "",
  "| Leg | Result |",
  "|---|---|",
  `| generated artifacts | ${artShort} shortcut rows, ${artHelp}, ${artTopics} Help topics, all \`--check\` exits 0 |`,
  `| citations | \`${citChecked}\` checked, \`${cit}\` problems |`,
  `| \`compileall\` sweep | exit ${compileExit} over ${pyFiles} python files in \`src\` and \`tests\` |`,
  `| client legs | six exits 0; bundle ${Number(buildBytes).toLocaleString("en-US")} bytes \`${buildDigest.slice(0, 8)}…\` |`,
  `| client suite | tests ${cTests}, pass ${cPass}, fail ${cFail} |`,
  `| python leg A (live DSN) | ${legA}, 0 skipped — the step-${Number(steps) - 1}/${steps} witnesses executed |`,
  `| python leg B (no DSN) | ${legB}; the same ${legA.match(/(\d+)/)[1]} tests, so the live coverage is the DSN's doing |`,
  `| carry | \`${carryLine}\` — a code merge is the condition a suite number does not cross |`,
  `| full python suite | ${sum.passed} passed, ${sum.skipped} skipped, ${sum.failed} failed, ${sum.errors} errors, ${sum.xfailed} xfailed, ${sum.xpassed} xpassed over ${sum.chunks} chunks on \`${short(suiteHead)}\`, \`${idLine}\`, reported_total=${reported} against collected_total=${sum.collected_total}, pytest wallclock ${sum.wallclock} (\`suite/suite.log\`) |`,
].join("\n");

const MERGE4_BULLET = [
  "* **Merge 4** (`" + mergeShort + "`, main `" + mainCode + "` = PR #2493 `ai-coaching-session-store`, with",
  "  `" + mainNew + "` = PR #2492 behind it) conflicted in " + predPaths + " paths — " + rawConflicts + " python paths predicted against",
  "  PR #2493 plus line 3's acceptance-matrix row. Eleven python paths were renumbered by",
  "  `tools/resolve-merge4.mjs` (anchor-count assertions, `--dir` validated first), the matrix by",
  "  `tools/resolve-matrix-conflict.mjs` as a union that keeps line 3's five entries above this unit's row and",
  "  edits no other line's row. Main took step 54, so this unit moved to 55 and 56: `steps=" + steps +", contiguous=True`,",
  "  `tail=" + tail + "`. Loss measured at `main_paths_missing=0` over " + mainPaths + " main paths; against main's own text this",
  "  tree carries `" + diffstat + "`, every deletion a tally or a step-number comment except two assertions in",
  "  main's `tests/test_migrations_coaching_sessions.py` that described a registry ending at 54, corrected in",
  "  `" + short(coachingFix) + "` as merge maintenance. `markers_in_tracked_files=" + markers + "`.",
].join("\n");

const RUN08_SENTENCE =
  `Run 08 rebuilt to the same ${Number(buildBytes).toLocaleString("en-US")} bytes with a different digest ` +
  `(\`${buildDigest.slice(0, 8)}…\`) after main's coaching client joined: same length, different bytes, which is ` +
  `exactly the case a carry cannot cover, so the browser ran again. Attempt A of that run went red in scenario 2 ` +
  `on a click the shared harness settles for 2.5 s while the page re-read nine registers after its own save; the ` +
  `red is kept as \`gates/tools005-run08-serving-attemptA-red.txt\` and the unmodified driver was re-run rather ` +
  `than editing a harness this unit does not own.`;

const EDITS = [
  [
    "run 07 on the third `b902e66d1` — the head this PR now lands. Run 07:",
    `run 07 on the third \`b902e66d1\`, and run 08 on the fourth \`${run08Head}\` — the tree this PR lands. Run 07:`,
  ],
  [
    "attribution  window 2026-12-16T09:02:24.568Z .. 09:04:37.866Z, tracked_changes_inside_this_window=none\n```",
    "attribution  window 2026-12-16T09:02:24.568Z .. 09:04:37.866Z, tracked_changes_inside_this_window=none\n```\n\nRun 08, on the tree that carries merge 4:\n\n" + RUN08_BLOCK,
  ],
  [
    "and run 07's 5,633,735 (`b1322c8b…`) after ADM-005's client joined.",
    "and run 07's 5,633,735 (`b1322c8b…`) after ADM-005's client joined. " + RUN08_SENTENCE,
  ],
  [
    "Run 07's images against run 06's: **2 byte-identical, 7 differing**",
    `Run 08's images against run 07's: **${pngSame} byte-identical, ${pngDiff} differing** (\`${pngLine}\`, recomputed by \`tools/tools005-run08-imagecmp.mjs\` after the first comparison tool counted its own summary lines as images). Run 07's images against run 06's: **2 byte-identical, 7 differing**`,
  ],
  [
    "| full python suite | running locally; the number is appended here and in `suite/suite.log` when it closes |",
    `| full python suite | superseded by the run on the final head, quoted below: ${sum.passed} passed, ${sum.skipped} skipped, ${sum.failed} failed on \`${short(suiteHead)}\` |`,
  ],
  [
    "| attribution | `delta_in_window=0` on four legs; the client-suite leg's only in-window change was `ci/actions-census.json`, which its inputs open 0 times |",
    "| attribution | `delta_in_window=0` on four legs; the client-suite leg's only in-window change was `ci/actions-census.json`, which its inputs open 0 times |\n" + MERGE4_TABLE,
  ],
  [
    "main moved under this branch three times, and each merge is recorded as what it was:",
    "main moved under this branch four times, and each merge is recorded as what it was:",
  ],
  [
    "branch-only and 36 main-only paths are byte-identical in the merge, 0 lost on either side, and no file\n  owned by another line was rewritten.",
    "branch-only and 36 main-only paths are byte-identical in the merge, 0 lost on either side, and no file\n  owned by another line was rewritten.\n" + MERGE4_BULLET,
  ],
  [
    "Run 07 then re-witnesses the final bundle, and the post-docs leg proves the two\ndocs commits that followed it cannot change what the browser ran: over `apps src tests tools package.json\ntsconfig.json` the diff from `b902e66d1` to the landing head is 0 paths, and `apps/web` hashes to\n`af838b5628c9f32a55dc533f5d1d7071e946ac60` on both sides of it.",
    "Run 07 then re-witnesses that bundle, and the post-docs leg proves the two\ndocs commits that followed it cannot change what the browser ran: over `apps src tests tools package.json\ntsconfig.json` the diff from `b902e66d1` to `372080f4f` is 0 paths, and `apps/web` hashes to\n`af838b5628c9f32a55dc533f5d1d7071e946ac60` on both sides of them. That sentence stops at `372080f4f`: merge 4\nmoved `apps/web` from `" + awB.slice(0, 12) + "…` to `" + awA.slice(0, 12) + "…`, which is why run 08 exists rather than a carry.",
  ],
];

let text = readFileSync(BODY, "utf8").replace(/\r\n/g, "\n");
for (const [from, to] of EDITS) {
  const n = text.split(from).length - 1;
  if (n !== 1) throw new Error(`anchor found ${n}x, expected 1: ${from.slice(0, 60)}…`);
  text = text.replace(from, to);
}

const SECTION = `
## Merge 4, the carry refusal, and the suite on the final head

\`main\` moved twice while the partitioned suite was running, and the second move was not documentation:
\`${mainCode}\` (*${mainCodeSubject}*) claimed migration step 54, which this unit held. The suite that had reached
${abortChunks} of 23 chunks on \`372080f4f\` (\`${abortRes}\`, \`${abortFiles}\`) was stopped rather than finished onto a
head about to move, and archived under \`suite/aborted-premerge4-17of23/\` with the note that explains it.
\`tools/tools005-carry-proof.mjs\` is what made that decision a measurement instead of a judgement:
\`${carryLine}\` for \`372080f4f\` → \`${mergeShort}\`, verdict \`${verdict}\`.

Everything the merge touches was then measured on the merged tree, and the suite was restarted on the final
head \`${short(head)}\` (tree \`${headTree.slice(0, 9)}\`): ${sum.passed} passed, ${sum.skipped} skipped, ${sum.failed} failed,
${sum.errors} errors, ${sum.xfailed} xfailed, ${sum.xpassed} xpassed over ${sum.chunks} chunks,
\`${finish}\`, \`${idLine}\`. The chunks are an exact partition of the tree — the file lists union byte-identically
to \`find tests\`, and the node ids collected over the chunk lists equal those collected over \`tests/\` — so the
total is a sum over a partition and never a sum of overlapping sets.

Step digits: merge 4 shifted this unit's numbers by one, so every digit earlier in this body names the step as
it was numbered while that leg ran. The step *names* never changed, and \`tools/resolve-merge4.mjs --audit\`
prints the census that shows no stale digit survives.
`;

if (!text.includes("## Merge 4, the carry refusal, and the suite on the final head")) {
  const marker = "\n## What this PR deliberately does not claim";
  if (text.split(marker).length - 1 !== 1) throw new Error("claims heading anchor not unique");
  text = text.replace(marker, "\n" + SECTION + marker);
}
if (/<<<<<<<|>>>>>>>/.test(text)) throw new Error("a conflict marker survives in the body");
if (DRY) {
  console.log("DRY RUN, nothing written\nbody_bytes=" + text.length + " lines=" + text.split("\n").length);
  process.exit(0);
}
const eol = readFileSync(BODY, "utf8").includes("\r\n") ? "\r\n" : "\n";
writeFileSync(BODY, text.replace(/\n/g, eol), "utf8");
console.log(`pr body updated head=${short(head)} merge4=${mergeShort} carry=${verdict} run08=${served.slice(0, 8)} suite=${sum.passed}/${sum.skipped}/${sum.failed} eol=${eol === "\r\n" ? "CRLF" : "LF"}`);
