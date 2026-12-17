// Closeout pass for matrix rows 115 and 147 — this unit's rows only: merges 5, 6, 7, 8 and 9, witness runs 09 and
// 10, the chunk-level suite carry on merge 8 and the fresh partition that replaced it on merge 9, and the two remote
// records as measured on the landing head.
//
// It runs after `patch-tools005-matrix-closeout.mjs` (merge 4 + run 08 + the suite), which is the pass that wrote the
// suite sentence this pass never repeats. The anchors are the strings that pass is known to have written, rebuilt
// from the same immutable transcripts, so a mismatch throws rather than silently skipping.
//
// Merge 8 is why this pass is not the merge-7 draft it grew from. Main moved again, 11 paths under apps/ and 40 under
// docs/, with nothing in src/ or tests/, which splits the re-measurement cleanly: the client is owed a real run
// because its tree moved, and the python suite is owed only the chunks whose files can name a changed path — a set an
// instrument measures rather than a judgement, with a planted path as its control. Merge 9 inverts that split: 7 src
// paths and 3 tests paths move with 0 under apps/, so the browser carries on a byte-identical rebuild digest and the
// suite runs whole on a repartitioned file list. The CI clause is also rewritten because the world changed under it:
// main's own tip now measures green, so the container-pull refusal that reddened this branch's runs is a closed
// outage with archived evidence, not a live blocker.
//
// Run: node e2e-tmp/patch-tools005-matrix-final.mjs [--dry]
import { existsSync, readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const paths = (a) => git(a).split(/\r?\n/).filter(Boolean);
const short = (s) => s.slice(0, 9);
const rd = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — refusing to write an unmeasured number into the matrix`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};
const num = (src, re, label) => Number(f(src, re, label));

const head = git(["rev-parse", "HEAD"]);
const headTree = git(["rev-parse", "HEAD^{tree}"]);

// --- inputs: the four merges, the two witnesses, the suite, and the two remote records ------------------
const m5 = rd("gates/tools005-merge5-checks.txt");
const m5ct = rd("gates/tools005-merge5-client-tests.txt");
const m5cl = rd("gates/tools005-merge5-client-legs.txt");
const m5cs = rd("gates/tools005-merge5-compile-sweep.txt");
const m5py = rd("gates/tools005-merge5-python.txt");
const m5carry = rd("gates/tools005-merge5-carry.txt");
const m6 = rd("gates/tools005-merge6-checks.txt");
const m6carry = rd("gates/tools005-merge6-carry.txt");
const m7 = rd("gates/tools005-merge7-checks.txt");
const m7carry = rd("gates/tools005-merge7-carry.txt");
const m8 = rd("gates/tools005-merge8-checks.txt");
const m8carry = rd("gates/tools005-merge8-carry.txt");
const m8cl = rd("gates/tools005-merge8-client-legs.txt");
const m8ct = rd("gates/tools005-merge8-client-tests.txt");
const m8sc = rd("gates/tools005-merge8-suite-carry.txt");
const m8pc = rd("gates/tools005-merge8-python-carry.txt");
const m8chunks = rd("gates/tools005-merge8-chunks.txt");
const r10 = rd("gates/tools005-run10-serving.txt");
const r10rec = rd("gates/tools005-run10-record.txt");
const r10png = rd("run10-png-md5.txt");
const w10 = JSON.parse(rd("witness-report-run10.json"));
const r9 = rd("gates/tools005-run09-serving.txt");
const r9rec = rd("gates/tools005-run09-record.txt");
const r9png = rd("run09-png-md5.txt");
const r9a = rd("gates/tools005-run09-serving-attemptA-red.txt");
const w9 = JSON.parse(rd("witness-report-run09.json"));
const w9a = JSON.parse(rd("witness-report-run09-attemptA-red.json"));
const m4cl = rd("gates/tools005-merge4-client-legs.txt");
const w8 = JSON.parse(rd("witness-report-run08.json"));
const suite = rd("suite/suite.log");
// Merge 9 moves src/ and tests/, which is exactly what makes a carried suite stale, so its suite is a fresh
// partition with its own log and its own union instrument output. The merge-8 files above stay in this pass as the
// history the row cites; the numbers below are the ones that speak for the landing tree.
const m9 = rd("gates/tools005-merge9-checks.txt");
const m9cl = rd("gates/tools005-merge9-client-legs.txt");
const m9ct = rd("gates/tools005-merge9-client-tests.txt");
const m9py = rd("gates/tools005-merge9-python.txt");
const m9py1 = rd("gates/tools005-merge9-python.attempt1-cluster-down.txt");
const m9sc = rd("gates/tools005-merge9-suite-carry.txt");
const m9clog = rd("suite-merge9/suite.log");
const m9sumRaw = rd("suite-merge9/union-merge9.json");
const m9sk = JSON.parse(rd("suite-merge9/skip-attribution.json"));

// --- merge 5 ---------------------------------------------------------------------------------------------
const m5merge = f(m5, /merge_commit=(\w{7,9})/, "merge 5 commit");
const m5codeMain = f(m5, /code_main=(\w{7,9})/, "merge 5 code main");
const m5main = f(m5, /merged_main=(\w{7,9})/, "merge 5 merged main");
const m5pred = f(m5, /predicted_tree=(\w{40}) predicted_conflicted_paths=(\d+)/, "merge 5 predicted_tree");
const m5predConf = num(m5, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "merge 5 predicted conflicts");
const m5actual = f(m5, /actual_tree=(\w{40})/, "merge 5 actual_tree");
const m5hunks = num(m5, /conflict_hunks_in_the_merged_checkout=(\d+)/, "merge 5 hunks");
const m5mainPaths = num(m5, /main_paths=(\d+)/, "merge 5 main_paths");
const m5missing = num(m5, /main_paths_missing=(\d+)/, "merge 5 main_paths_missing");
const m5ident = num(m5, /byte_identical_to_main=(\d+)/, "merge 5 byte_identical_to_main");
const m5stat = f(m5, /added=\d+ deleted=\d+ files_with_deletions=\d+/, "merge 5 diffstat", 0);
const m5steps = num(m5, /steps=(\d+) contiguous=(\w+)/, "merge 5 steps");
if (f(m5, /steps=\d+ contiguous=(\w+)/, "merge 5 contiguous") !== "True") throw new Error("merge 5 registry not contiguous");
const m5markers = num(m5, /markers_in_tracked_files=(\d+)/, "merge 5 markers");
const m5build = f(m5cl, /merge5_build_sha256=(\w{64}) merge5_build_bytes=(\d+)/, "merge 5 build", 0);
const m5buildDigest = f(m5cl, /merge5_build_sha256=(\w{64})/, "merge 5 build digest");
const m5buildBytes = num(m5cl, /merge5_build_bytes=(\d+)/, "merge 5 build bytes");
const m5ctests = num(m5ct, /ℹ tests (\d+)/, "merge 5 client tests");
const m5cpass = num(m5ct, /ℹ pass (\d+)/, "merge 5 client passes");
const m5cfail = num(m5ct, /ℹ fail (\d+)/, "merge 5 client failures");
const m5compileExit = f(m5cs, /COMPILE_EXIT=(\d+)/, "merge 5 compile exit");
const m5pyFiles = num(m5cs, /py_files=(\d+)/, "merge 5 py_files");
const m5legA = f(m5py, /(\d+ passed in [\d.]+s[^\n]*)[\r\n]+LEG_A_EXIT=0/, "merge 5 python leg A");
const m5legB = f(m5py, /(\d+ passed, \d+ skipped in [\d.]+s[^\n]*)[\r\n]+LEG_B_EXIT=0/, "merge 5 python leg B");
const m5mig = f(m5, /(\d+ passed, \d+ skipped, \d+ deselected[^\n]*)/, "merge 5 migrations leg");
const m5carryLine = f(m5, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 5 carry summary", 0);
const m5verdict = f(m5carry, /verdict=(\w+)/, "merge 5 carry verdict");
if (!m5carryLine.endsWith(m5verdict)) throw new Error(`merge 5 leg says "${m5carryLine}" but the file says verdict=${m5verdict}`);
if (m5cfail !== 0 || m5ctests !== m5cpass) throw new Error(`merge 5 client suite not green: ${m5cpass}/${m5ctests} fail=${m5cfail}`);
if (m5compileExit !== "0") throw new Error(`merge 5 compile sweep exited ${m5compileExit}`);
if (m5markers !== 0 || m5missing !== 0) throw new Error(`merge 5 left markers=${m5markers} missing=${m5missing}`);
if (m5predConf === 0) throw new Error("merge 5 predicted no conflicts — this clause's framing is wrong");
if (m5pred === m5actual) throw new Error("merge 5 equals its prediction — it was hand-resolved, so the trees must differ");

// --- merge 6 ---------------------------------------------------------------------------------------------
const m6merge = f(m6, /merge6_commit=(\w{7,9})/, "merge 6 commit");
const m6main = f(m6, /merged_main=(\w{7,9})/, "merge 6 merged main");
const m6paths = num(m6, /main_paths=(\d+)/, "merge 6 main_paths");
const m6code = num(m6, /code_paths_touched=(\d+)/, "merge 6 code_paths_touched");
const m6stat = f(m6, /added=\d+ deleted=\d+/, "merge 6 diffstat", 0);
const m6pred = f(m6, /predicted_tree=(\w{40})/, "merge 6 predicted_tree");
const m6actual = f(m6, /actual_tree=(\w{40})/, "merge 6 actual_tree");
const m6eq = f(m6, /tree_equality=(\w+)/, "merge 6 tree_equality");
const m6markers = num(m6, /markers_in_tracked_files=(\d+)/, "merge 6 markers");
const m6same = f(m6, /merge5_gate_build_sha256=\w{64} same_as_disk=(\w+)/, "merge 6 bundle identity");
const m6carryLine = f(m6, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 6 carry summary", 0);
const m6verdict = f(m6carry, /verdict=(\w+)/, "merge 6 carry verdict");
if (m6eq !== "yes") throw new Error(`merge 6 tree_equality=${m6eq}`);
if (m6pred !== m6actual) throw new Error(`merge 6 claims tree_equality=${m6eq} but ${short(m6pred)} != ${short(m6actual)}`);
if (m6code !== 0) throw new Error(`merge 6 touched ${m6code} code paths — the docs-only framing is wrong`);
if (m6markers !== 0) throw new Error(`${m6markers} tracked files carry markers after merge 6`);
if (m6same !== "yes") throw new Error(`merge 6 did not preserve the bundle (${m6same})`);
if (!m6carryLine.endsWith(m6verdict)) throw new Error(`merge 6 leg says "${m6carryLine}" but the file says verdict=${m6verdict}`);

// --- merge 7 ---------------------------------------------------------------------------------------------
const m7merge = f(m7, /merge7_commit=(\w{7,9})/, "merge 7 commit");
const m7main = f(m7, /merged_main=(\w{7,9})/, "merge 7 merged main");
const m7prevMain = f(m7, /previous_main=(\w{7,9})/, "merge 7 previous main");
const m7skipped = num(m7, /skipped_main_commits=(\d+)/, "merge 7 skipped main commits");
const m7pred = f(m7, /predicted_tree=(\w{40})/, "merge 7 predicted_tree");
const m7actual = f(m7, /actual_tree=(\w{40})/, "merge 7 actual_tree");
const m7eq = f(m7, /tree_equality=(\w+)/, "merge 7 tree_equality");
const m7conf = num(m7, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "merge 7 predicted conflicts");
const m7paths = num(m7, /main_paths=(\d+)/, "merge 7 main_paths");
const m7missing = num(m7, /main_paths_missing=(\d+)/, "merge 7 main_paths_missing");
const m7inSrc = num(m7, /paths_in_src=(\d+)/, "merge 7 src paths");
const m7inTests = num(m7, /paths_in_tests=(\d+)/, "merge 7 tests paths");
const m7inApps = num(m7, /paths_in_apps=(\d+)/, "merge 7 apps paths");
const m7inDocs = num(m7, /paths_in_docs=(\d+)/, "merge 7 docs paths");
const m7stat = f(m7, /added=\d+ deleted=\d+/, "merge 7 diffstat", 0);
const m7migPaths = num(m7, /main_touched_migrations=(\d+)/, "merge 7 migration paths");
const m7steps = num(m7, /steps=(\d+) contiguous=(\w+)/, "merge 7 steps");
if (f(m7, /steps=\d+ contiguous=(\w+)/, "merge 7 contiguous") !== "True") throw new Error("merge 7 registry not contiguous");
if (m7steps !== m5steps) throw new Error(`the registry moved between merge 5 (${m5steps}) and merge 7 (${m7steps}) without a renumber`);
const m7markers = num(m7, /markers_in_tracked_files=(\d+)/, "merge 7 markers");
const m7compile = f(m7, /compile_sweep files=\d+ failures=\d+/, "merge 7 compile sweep", 0);
const m7compileFail = num(m7, /compile_sweep files=\d+ failures=(\d+)/, "merge 7 compile failures");
const m7mig = f(m7, /(\d+ passed, \d+ skipped, \d+ deselected[^\n]*)/, "merge 7 migrations leg");
const m7bid = f(m7, /(\d+ passed in [\d.]+s)/, "merge 7 bid leg");
const m7disk = f(m7, /disk_bundle_sha256=(\w{64}) disk_bundle_bytes=(\d+)/, "merge 7 disk bundle", 0);
const m7diskDigest = f(m7, /disk_bundle_sha256=(\w{64})/, "merge 7 disk digest");
const m7diskBytes = num(m7, /disk_bundle_bytes=(\d+)/, "merge 7 disk bytes");
const m7sameM5 = f(m7, /merge5_gate_build_sha256=\w{64} same_as_disk=(\w+)/, "merge 7 vs merge-5 build");
const m7sameR9 = f(m7, /run09_served_sha256=\w{64} same_as_disk=(\w+)/, "merge 7 vs run-09 served");
const m7appsTree = f(m7, / {2}apps tree IDENTICAL to \w{9} \((\w{40})\)/, "merge 7 apps tree");
const m7carryLine = f(m7, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 7 carry summary", 0);
const m7verdict = f(m7carry, /verdict=(\w+)/, "merge 7 carry verdict");
const m7carryCode = num(m7carry, /code_or_test_paths_changed=(\d+)/, "merge 7 carry code delta");
const m7cits = f(m7, /citations_checked=(\d+) problems=(\d+)/, "merge 7 citations", 0);
const m7window = f(m7, /window_delta=([^\n]+)/, "merge 7 window delta").trim();
if (m7eq !== "yes" || m7pred !== m7actual) throw new Error(`merge 7 is not its own prediction (eq=${m7eq})`);
if (m7conf !== 0 || m7markers !== 0 || m7missing !== 0) throw new Error(`merge 7 conflicted or lost paths (conf=${m7conf} markers=${m7markers} missing=${m7missing})`);
if (m7inApps !== 0) throw new Error(`main touched ${m7inApps} apps paths at merge 7, so run 09 no longer witnesses the merged tree`);
if (m7compileFail !== 0) throw new Error(`${m7compile}: the merged python does not compile`);
if (m7sameM5 !== "yes" || m7sameR9 !== "yes") throw new Error(`merge 7 bundle identity broken: merge5=${m7sameM5} run09=${m7sameR9}`);
if (!m7carryLine.endsWith(m7verdict)) throw new Error(`merge 7 leg says "${m7carryLine}" but the file says verdict=${m7verdict}`);

// --- witness run 09 --------------------------------------------------------------------------------------
const w9head = w9.gitHead;
if (w9.testedCodeSha !== w9head) throw new Error(`run 09 names gitHead=${w9head} but testedCodeSha=${w9.testedCodeSha}`);
if (w9.result !== "pass") throw new Error(`run 09 result=${w9.result}`);
const w9pass = (w9.scenarios || []).filter((s) => s.status === "pass").length;
if ((w9.scenarios || []).length !== 8 || w9pass !== 8) throw new Error(`run 09 is not 8/8: ${w9pass}/${(w9.scenarios || []).length}`);
const w9empties = ["exceptions", "consoleErrors", "apiFailures"].map((k) => `${k}=${(w9[k] || []).length}`);
if (w9empties.some((e) => !e.endsWith("=0"))) throw new Error(`run 09 has nonzero side channels: ${w9empties.join(" ")}`);
const r9bound = f(r9, /bound_head=(\w{7,9})/, "run 09 bound head");
if (r9bound !== short(w9head)) throw new Error(`run 09's leg binds ${r9bound}, the report says ${short(w9head)}`);
const r9served = f(r9, /(?:^| )served_sha256=(\w{64})/, "run 09 served digest");
const r9bytes = num(r9, /served_bytes=(\d+)/, "run 09 served bytes");
const r9disk = f(r9, /dist_bundle_sha256=(\w{64})/, "run 09 disk digest");
if (r9served !== r9disk) throw new Error(`run 09 served ${short(r9served)} but the disk holds ${short(r9disk)}`);
if (r9served !== m7diskDigest) throw new Error(`run 09 served ${short(r9served)} and the landing tree builds ${short(m7diskDigest)}`);
if (r9served !== m5buildDigest) throw new Error(`run 09 served ${short(r9served)} but the merge-5 build leg is ${short(m5buildDigest)}`);
if (git(["merge-base", "--is-ancestor", w9head, head]) !== "") throw new Error(`run 09's ${short(w9head)} is not an ancestor of HEAD`);
const w9CodeDrift = paths(["diff", "--name-only", w9head, head, "--", "src", "tests", "apps", "tools", "package.json", "tsconfig.json"]);
// Held here, asserted below once merge 8's own apps census is read: merge 8 moved apps, so the landing tree's bundle
// is run 10's and run 09's bytes belong to merge 7's tree. Asserting the merge-7 digest against HEAD here is what
// made this instrument expire the moment main moved the client again.
const appsTreeAtHead = git(["rev-parse", `${head}:apps`]);
const r9pngLine = f(r9png, /^corrected_run08_run09=.*$/m, "run-08/09 image comparison", 0);
const r9port = f(r9rec, /http:\/\/127\.0\.0\.1:(\d+)/, "run 09 port");
const r9db = w9.isolation.database.replace(/\\\\/g, "\\").split("\\").pop();
const r9health = f(r9, /health_db_is_this_attempts_file=(\w+)/, "run 09 health database identity");
const w9aFail = (w9a.scenarios || []).find((s) => s.status !== "pass");
if (!w9aFail) throw new Error("the attempt-A report shows no failing scenario");
const aExit = f(r9a, /WITNESS_EXIT=(\d+)/, "attempt-A exit");
const aServed = f(r9a, /(?:^| )served_sha256=(\w{64})/, "attempt-A served digest");
if (aServed !== r9served) throw new Error(`attempt A served ${short(aServed)}, attempt B served ${short(r9served)} — different bytes, so the red was not the driver's`);
const repairCommit = f(r9rec, /the repair is (\w{9})/, "run 09 repair commit");
const repairFiles = paths(["diff", "--name-only", `${repairCommit}^`, repairCommit]);
if (repairFiles.length !== 1 || !repairFiles[0].startsWith("apps/web/e2e/")) {
  throw new Error(`the attempt-A repair ${repairCommit} touches ${repairFiles.join(", ") || "nothing"} — it must be harness-only`);
}

// --- the suite: measured on 15b2dbc6a, carried onto merge 8 at chunk level --------------------------------
// The suite leg cannot claim this head — it ran before merge 8 — so the honest sentence is a partition, and it is
// only honest while the carried half sits on identical inputs. Both halves are checked here rather than asserted:
// the suites' own trees (src, tests) byte-identical across the merge, and the re-run's head equal to this head.
const finish = suite.match(/SUITE_FINISHED[^\n]*/g)?.pop();
if (!finish || !/failed=0/.test(finish)) throw new Error(`the suite did not close green: ${finish}`);
const suiteHead = f(suite, /^suite_preamble=\S+[^\n]*head=(\w{40})/m, "suite head");
if (git(["merge-base", "--is-ancestor", suiteHead, head]) !== "") throw new Error(`the suite ran on ${short(suiteHead)} which is not an ancestor of ${short(head)}`);
const suiteSrc = git(["rev-parse", `${suiteHead}:src`]);
const suiteTests = git(["rev-parse", `${suiteHead}:tests`]);
// These two guards used to read "src/tests moved between the suite head and HEAD — twenty chunks do not carry on a
// moved tree", which was the honest rule while merge 8 was the last move. Merge 9 moved both trees on purpose, so
// the carried union no longer describes the landing tree and the row stops claiming it does. The merge-8 suite is
// still cited as the measurement it was — bound to the tree it ran on, which the merge-9 block ties back to this one.
if (git(["rev-parse", `${suiteHead}:src`]) === git(["rev-parse", `${head}:src`])) {
  throw new Error("src did not move since the merge-8 suite — this pass is being run on the wrong tree; the merge-9 suite would not exist");
}
const drift = paths(["diff", "--name-only", w9head, head, "--", "src", "tests", "tools", "package.json", "tsconfig.json"]);

// --- the merge-9 suite: a fresh partition on the merged tree, not a carry -----------------------------------
const m9mergeSha = f(m9, /merge9_commit=(\w{7,9})/, "merge 9 commit");
if (git(["merge-base", "--is-ancestor", suiteHead, m9mergeSha]) !== "") {
  throw new Error(`the merge-8 suite head ${short(suiteHead)} is not an ancestor of merge 9 (${m9mergeSha}) — the two suites would describe unrelated trees`);
}
const m9finish = f(m9clog, /^suite_end=\S+ total_elapsed=\d+s failed=\d+/m, "merge 9 suite end", 0);
if (!/failed=0/.test(m9finish)) throw new Error(`the merge-9 suite did not close green: ${m9finish}`);
const m9sum = JSON.parse(m9sumRaw.split("SUITE_SUM_VERDICT")[0].trim());
const m9SumVerdict = f(m9sumRaw, /^SUITE_SUM_VERDICT=.*$/m, "merge 9 sum verdict", 0).trim();
const m9SumExit = f(m9clog, /^sum_exit=(\d+)$/m, "merge 9 sum instrument exit");
// Merge 9's driver prints the head on its own preamble line rather than inside suite_preamble=, so both shapes are
// read. Either way the number must be a 40-hex OID: a 9-char short here would silently break the ancestor test.
const m9SuiteHead = (m9clog.match(/^head=([0-9a-f]{40})$/m) || m9clog.match(/^suite_preamble=\S+[^\n]*head=([0-9a-f]{40})/m) || [])[1];
if (!m9SuiteHead) throw new Error("the merge-9 suite log records no 40-hex head, so the run cannot be pinned to a tree");
const m9Ids = f(m9clog, /^id_partition=\S+ ids_from_chunks=\d+ ids_from_tree=\d+ id_cmp=\w+ collect_bad_chunks=\d+ tree_collect_exit=\d+ merge8_collected_total=\d+ id_delta=[-]?\d+/m, "merge 9 id census", 0);
const m9IdsN = f(m9clog, /ids_from_chunks=(\d+)/, "merge 9 ids from chunks");
const m9IdCmp = f(m9clog, /id_cmp=(\w+)/, "merge 9 id comparison");
const m9PartGrow = f(m9clog, /^partition_growth=from_\d+_to_\d+ delta=\d+/m, "merge 9 partition growth", 0);
const m9PartLine = f(m9clog, /^suite_preamble=\S+[^\n]*$/m, "merge 9 partition preamble", 0);
const m9NewFiles = [...m9clog.matchAll(/^ {2}new_in_partition (\S+)$/gm)].map((m) => m[1]);
const m9Files = f(m9PartLine, /files=(\d+)/, "merge 9 suite file count");
const m9Chunks = f(m9PartLine, /chunks=(\d+)/, "merge 9 chunk count");
const m9PinBasis = ["src", "tests"].map((d) => `${d}_identical=${git(["rev-parse", `${m9SuiteHead}:${d}`]) === git(["rev-parse", `${head}:${d}`]) ? "yes" : "NO"}`).join(" ");
if (!m9PinBasis.includes("src_identical=yes") || !m9PinBasis.includes("tests_identical=yes")) {
  throw new Error(`the merge-9 suite does not sit on this tree's python: ${m9PinBasis}`);
}
if (git(["merge-base", "--is-ancestor", m9mergeSha, m9SuiteHead]) !== "") throw new Error(`the merge-9 suite ran on ${short(m9SuiteHead)}, which is not above the merge ${m9mergeSha} it measures`);
if (m9SumExit !== "0") throw new Error(`the sum instrument exited ${m9SumExit}`);
if (!/partition_ok/.test(m9SumVerdict)) throw new Error(`merge 9 sum verdict reads "${m9SumVerdict}"`);
if (m9IdCmp !== "0") throw new Error(`the chunk lists and the whole-tree collection are not the same set (id_cmp=${m9IdCmp})`);
if (Number(f(m9Ids, /collect_bad_chunks=(\d+)/, "merge 9 bad collects")) !== 0) throw new Error("a collect leg failed or printed nothing");
if (f(m9Ids, /tree_collect_exit=(\d+)/, "merge 9 tree collect exit") !== "0") throw new Error("the whole-tree collection did not exit 0");
if (m9sum.partition_ok !== true) throw new Error(`suite partition_ok=${m9sum.partition_ok}`);
if (m9sum.failed || m9sum.errors) throw new Error(`the merge-9 suite is red: failed=${m9sum.failed} errors=${m9sum.errors}`);
// The skip census: the same three-way closure the merge-8 record reached, read from the instrument's own JSON.
if (m9sk.union_skipped !== m9sum.skipped) throw new Error(`the skip census sees ${m9sk.union_skipped}, the union ${m9sum.skipped}`);
if (m9sk.module_placeholders !== m9sum.module_skip_files) throw new Error(`the census names ${m9sk.module_placeholders} module placeholders, the union counted ${m9sum.module_skip_files}`);
if (m9sk.module_placeholders + m9sk.fitted_items + m9sk.named_by_rs_pass !== m9sk.union_skipped) {
  throw new Error(`the skip census does not add up: ${m9sk.self_count}`);
}
if (m9sk.residual_chunks.length && m9sk.leg_exit !== "0") throw new Error(`the -rs attribution leg exited ${m9sk.leg_exit}`);
if (!/SKIP ATTRIBUTION, appended/.test(m9clog)) throw new Error("no attribution block in suite-merge9/suite.log");
if (m9sum.reported_total !== m9sum.expected_total) throw new Error(`the tally does not close: ${m9sum.reported_total} reported vs ${m9sum.expected_total} expected`);
if (m9IdsN !== String(m9sum.collected_total)) throw new Error(`the leg's id census says ${m9IdsN}, the sum says collected=${m9sum.collected_total}`);
if (Number(m9Files) !== 900) throw new Error(`the merge-9 partition holds ${m9Files} files, not the 900 the merge census predicts`);
if (!m9NewFiles.length) throw new Error("the partition grew by no files — merge 9's two added tests are missing from the suite");

// --- merge 8 ---------------------------------------------------------------------------------------------
const m8merge = f(m8, /merge8_commit=(\w{7,9})/, "merge 8 commit");
const m8main = f(m8, /merged_main=(\w{7,9})/, "merge 8 merged main");
const m8prevMain = f(m8, /previous_main=(\w{7,9})/, "merge 8 previous main");
const m8skipped = num(m8, /skipped_main_commits=(\d+)/, "merge 8 skipped main commits");
const m8pred = f(m8, /predicted_tree=(\w{40})/, "merge 8 predicted_tree");
const m8actual = f(m8, /actual_tree=(\w{40})/, "merge 8 actual_tree");
const m8eq = f(m8, /tree_equality=(\w+)/, "merge 8 tree_equality");
const m8conf = num(m8, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "merge 8 predicted conflicts");
const m8paths = num(m8, /main_paths=(\d+)/, "merge 8 main_paths");
const m8missing = num(m8, /main_paths_missing=(\d+)/, "merge 8 main_paths_missing");
const m8inSrc = num(m8, /paths_in_src=(\d+)/, "merge 8 src paths");
const m8inTests = num(m8, /paths_in_tests=(\d+)/, "merge 8 tests paths");
const m8inApps = num(m8, /paths_in_apps=(\d+)/, "merge 8 apps paths");
const m8inDocs = num(m8, /paths_in_docs=(\d+)/, "merge 8 docs paths");
const m8stat = f(m8, /added=\d+ deleted=\d+/, "merge 8 diffstat", 0);
const m8migPaths = num(m8, /main_touched_migrations=(\d+)/, "merge 8 migration paths");
const m8steps = num(m8, /steps=(\d+) contiguous=(\w+)/, "merge 8 steps");
const m8markers = num(m8, /markers_in_tracked_files=(\d+)/, "merge 8 markers");
const m8cits = f(m8, /citations_checked=(\d+) problems=(\d+)/, "merge 8 citations", 0);
const treeLine = (d) => f(m8, new RegExp(` {2}${d} tree (IDENTICAL to \\w{9}|CHANGED):? ?\\w* ?\\(?([0-9a-f]{40})?\\)?`), `merge 8 ${d} tree`, 0);
const m8srcSame = / {2}src tree IDENTICAL/.test(m8);
const m8testsSame = / {2}tests tree IDENTICAL/.test(m8);
const m8appsSame = / {2}apps tree IDENTICAL/.test(m8);
const m8appsTreeBefore = f(m8, / {2}apps tree CHANGED: (\w{40}) ->/, "merge 8 apps tree before");
const m8appsTreeAfter = f(m8, / {2}apps tree CHANGED: \w{40} -> (\w{40})/, "merge 8 apps tree after");
if (m8appsSame) throw new Error("merge 8 left apps identical, so run 10 must not be claimed");
// The deferred half of the run-09 section: HEAD's apps must be the tree merge 8 produced, because that is the tree
// run 10 served. If main moves apps again before landing, this is the guard that says so instead of the prose.
if (appsTreeAtHead !== m8appsTreeAfter) {
  throw new Error(`apps at HEAD is ${short(appsTreeAtHead)}, merge 8 produced ${short(m8appsTreeAfter)} — the witnessed bundle is not the landing tree's`);
}
const m8buildDigest = f(m8cl, /merge8_build_sha256=(\w{64})/, "merge 8 build digest");
const m8buildBytes = num(m8cl, /merge8_build_bytes=(\d+)/, "merge 8 build bytes");
const m8sameM5 = f(m8cl, /same_as_merge5_build=(\w+)/, "merge 8 bundle vs merge-5 build");
const m8sameR9 = f(m8cl, /same_as_run09_served=(\w+)/, "merge 8 bundle vs run-09 served");
const m8witnessDecision = f(m8cl, /WITNESS_DECISION=(\w+)/, "merge 8 witness decision");
const m8ctests = num(m8ct, /(?:ℹ|#) tests (\d+)/, "merge 8 client tests");
const m8cpass = num(m8ct, /(?:ℹ|#) pass (\d+)/, "merge 8 client passes");
const m8cfail = num(m8ct, /(?:ℹ|#) fail (\d+)/, "merge 8 client failures");
const m8carriers = num(m8sc, /^mechanism_carriers=(\d+)/m, "merge 8 static carriers");
const m8affected = f(m8sc, /^affected_chunks=(\d+) \[([^\]]*)\]/m, "merge 8 affected chunks", 2).trim();
const m8affectedN = num(m8sc, /^affected_chunks=(\d+)/m, "merge 8 affected chunk count");
const m8carriedN = num(m8sc, /^carried_chunks=(\d+)/m, "merge 8 carried chunk count");
const m8affectedFiles = num(m8sc, /^affected_chunk_files=(\d+)/m, "merge 8 affected chunk files");
const m8carriedFiles = num(m8sc, /carried_chunk_files=(\d+)/, "merge 8 carried chunk files");
const m8PyVerdict = f(m8pc, /PYTHON_CARRY_VERDICT=(\w+)/, "merge 8 python carry verdict");
const m8PyCarriers = num(m8pc, /^live_leg_files=\d+ carriers=(\d+)/m, "merge 8 python leg carriers");
const m8mb = f(m8sc, /^merge_base=(\w{9})/m, "merge 8 carry merge base");
const m8srcTree = f(m8, / {2}src tree IDENTICAL to \w{40} \((\w{40})\)/, "merge 8 src tree");
const m8testsTree = f(m8, / {2}tests tree IDENTICAL to \w{40} \((\w{40})\)/, "merge 8 tests tree");
const m8unionVerdict = f(m8chunks, /^CARRY_UNION_VERDICT=(.*)$/m, "merge 8 carry union verdict", 0);
const m8carryCtl = rd("gates/tools005-merge8-suite-carry-control.txt");
const m8CtlChunks = num(m8carryCtl, /^affected_chunks=(\d+)/m, "control affected chunks");
const m8CtlCarriers = num(m8carryCtl, /^mechanism_carriers=(\d+)/m, "control carriers");
if (m8eq !== "yes" || m8pred !== m8actual) throw new Error(`merge 8 is not its own prediction (eq=${m8eq})`);
if (m8conf !== 0 || m8markers !== 0 || m8missing !== 0) throw new Error(`merge 8 conflicted or lost paths (conf=${m8conf} markers=${m8markers} missing=${m8missing})`);
if (m8inSrc !== 0 || m8inTests !== 0) throw new Error(`merge 8 touched ${m8inSrc} src and ${m8inTests} tests paths — the python-carry framing is wrong`);
if (m8inApps === 0) throw new Error("merge 8 touched no apps paths — then run 10 is not owed and this clause must say so");
if (!m8srcSame || !m8testsSame) throw new Error("src or tests moved across merge 8 despite zero named paths — re-read the tree census");
if (m8appsSame) throw new Error("apps did not move across merge 8, so the witness carries and run 10 must not be claimed");
if (m8steps !== m7steps) throw new Error(`the registry moved between merge 7 (${m7steps}) and merge 8 (${m8steps}) without a renumber`);
if (m8carriers === 0) throw new Error("the chunk-carry instrument found no carriers — check it measured main's delta against the pre-merge parent, not against a head that already contains main");
if (m8mb === m8main) throw new Error(`the carry scan's merge base is main's own tip (${m8mb}) — that is the vacuous measurement, not this one`);
if (m8CtlCarriers <= m8carriers || m8CtlChunks <= m8affectedN) throw new Error(`the planted control did not widen the scan (${m8carriers}->${m8CtlCarriers} carriers, ${m8affectedN}->${m8CtlChunks} chunks) — the clean carry would be unproven`);
if (m8PyVerdict === "CARRY_OK" && (m8PyCarriers !== 0 || !m8srcSame || !m8testsSame)) throw new Error("the python leg is claimed as carried while its inputs or its scan disagree");
if (m8PyVerdict === "CARRY_OK" && m8inSrc + m8inTests !== 0) throw new Error("the python leg carries although main moved python inputs");
if (m8PyVerdict !== "CARRY_OK") throw new Error(`the live-DSN leg does not carry (${m8PyVerdict}) — this row cannot claim it was measured by the merge-7 legs`);
if (m8unionVerdict !== "CARRY_UNION_VERDICT=merge8_suite_carries") throw new Error(`the union instrument refused: ${m8unionVerdict}`);
if (m8witnessDecision !== "run10_owed") throw new Error(`the build leg says ${m8witnessDecision}, so the run-10 prose is wrong`);
if (m8sameR9 === "yes") throw new Error("the merge-8 build equals run 09's served bytes — run 10 must not be claimed");
if (m8appsTreeBefore === m8appsTreeAfter) throw new Error("apps hashes match across merge 8 while the tree census says CHANGED — re-read the transcript");

// --- witness run 10 --------------------------------------------------------------------------------------
const w10head = w10.gitHead;
if (w10.testedCodeSha !== w10head) throw new Error(`run 10 names gitHead=${w10head} but testedCodeSha=${w10.testedCodeSha}`);
if (w10.result !== "pass") throw new Error(`run 10 result=${w10.result}`);
const w10pass = (w10.scenarios || []).filter((s) => s.status === "pass").length;
if ((w10.scenarios || []).length !== 8 || w10pass !== 8) throw new Error(`run 10 is not 8/8: ${w10pass}/${(w10.scenarios || []).length}`);
const w10empties = ["exceptions", "consoleErrors", "apiFailures"].map((k) => `${k}=${(w10[k] || []).length}`);
if (w10empties.some((e) => !e.endsWith("=0"))) throw new Error(`run 10 has nonzero side channels: ${w10empties.join(" ")}`);
const r10bound = f(r10, /bound_head=(\w{7,9})/, "run 10 bound head");
if (r10bound !== short(w10head)) throw new Error(`run 10's leg binds ${r10bound}, the report says ${short(w10head)}`);
const r10served = f(r10, /(?:^| )served_sha256=(\w{64})/, "run 10 served digest");
const r10bytes = num(r10, /served_bytes=(\d+)/, "run 10 served bytes");
const r10disk = f(r10, /dist_bundle_sha256=(\w{64})/, "run 10 disk digest");
if (r10served !== r10disk) throw new Error(`run 10 served ${short(r10served)} but the disk holds ${short(r10disk)}`);
if (r10served !== m8buildDigest) throw new Error(`run 10 served ${short(r10served)} and the merge-8 build leg is ${short(m8buildDigest)}`);
if (r10served === r9served) throw new Error("run 10 served run 09's bytes — the client did not move, so this run should not exist");
const r10pngLine = f(r10png, /^corrected_run09_run10=.*$/m, "run-09/10 image comparison", 0);
const r10port = f(r10rec, /http:\/\/127\.0\.0\.1:(\d+)/, "run 10 port");
const r10health = f(r10, /health_db_is_this_attempts_file=(\w+)/, "run 10 health database identity");
const r10db = w10.isolation.database.replace(/\\\\/g, "\\").split("\\").pop();
// Run 10 witnesses bytes, not a commit. Merge 8 could rest that claim on tree identity (src, tests and apps all
// identical from the witnessed head to the landing head); merge 9 moves src and tests deliberately, so the claim has
// to rest on the one thing the browser actually loaded: apps/ identical at both ends, and the landing tree rebuilding
// to the exact digest run 10 served. If main moves apps before landing, this is the guard that says so in objects.
if (git(["merge-base", "--is-ancestor", w10head, head]) !== "") throw new Error(`run 10's ${short(w10head)} is not an ancestor of HEAD`);
if (git(["rev-parse", `${w10head}:apps`]) !== git(["rev-parse", `${head}:apps`])) throw new Error(`apps moved between run 10's head and HEAD — the landing tree does not serve the witnessed bundle`);
const m9buildDigest = f(m9cl, /merge9_build_sha256=(\w{64})/, "merge 9 build digest");
const m9wd = f(m9cl, /WITNESS_DECISION=(\w+)/, "merge 9 witness decision");
if (m9buildDigest !== r10served) throw new Error(`the merge-9 rebuild is ${short(m9buildDigest)}, run 10 served ${short(r10served)} — the witness does not carry onto the landing tree`);
if (m9wd !== "run10_carries") throw new Error(`the merge-9 leg records ${m9wd}, so the row may not say run 10 carries`);
const betweenR10 = paths(["diff", "--name-only", w10head, head]);
const r10NonDocs = betweenR10.filter((p) => !p.startsWith("docs/"));
if (r10NonDocs.some((p) => !p.startsWith("src/") && !p.startsWith("tests/"))) {
  throw new Error(`${r10NonDocs.filter((p) => !/^(src|tests)\//.test(p)).length} paths between run 10 and HEAD sit outside docs/, src/ and tests/ — the digest tie no longer explains the gap`);
}

// --- the chunk-level suite carry on the merge-8 tree ------------------------------------------------------
// Twenty chunks carry and three run again; the numbers below are the re-run's own tallies, and the union is the
// instrument's, so the row quotes one arithmetic rather than two narratives.
const chunkTally = f(m8chunks, /^CHUNK_RERUN_TALLY=(\d+) passed, (\d+) skipped(?:, (\d+) (?:failed|error)\S*)?/m, "merge 8 chunk tally", 0);
const chunkExit = f(m8chunks, /CHUNKS_EXIT=(\d+)/, "merge 8 chunks exit");
if (chunkExit !== "0") throw new Error(`the re-run chunks did not exit 0: CHUNKS_EXIT=${chunkExit}`);
const carrySum = f(m8chunks, /^SUITE_ON_MERGE8=(\d+) passed, (\d+) skipped, 0 failed/m, "merge 8 suite union", 0);
const partitionLine = f(m8chunks, /^partition=.*$/m, "merge 8 partition proof", 0);
if (/failed=[1-9]/.test(m8chunks)) throw new Error("a re-run chunk reported a failure");

// --- merge 9: the numbers the row quotes, all read from that merge's own transcripts ------------------------
const m9main = f(m9, /merged_main=(\w{7,9})/, "merge 9 merged main");
const m9prevMain = f(m9, /previous_main=(\w{7,9})/, "merge 9 previous main");
const m9preHead = f(m9, /pre_merge_branch_head=(\w{7,9})/, "merge 9 pre-merge branch head");
const m9paths = num(m9, /^main_paths=(\d+)/m, "merge 9 main_paths");
const m9missing = num(m9, /main_paths_missing=(\d+)/, "merge 9 main_paths_missing");
const m9markers = num(m9, /markers_in_tracked_files=(\d+)/, "merge 9 markers");
const m9migPaths = num(m9, /main_touched_migrations=(\d+)/, "merge 9 migration paths");
const m9steps = num(m9, /steps=(\d+) contiguous=(\w+)/, "merge 9 steps");
const m9pred = f(m9, /predicted_tree=(\w{40})/, "merge 9 predicted_tree");
const m9actual = f(m9, /actual_tree=(\w{40})/, "merge 9 actual_tree");
const m9eq = f(m9, /tree_equality=(\w+)/, "merge 9 tree_equality");
const m9conf = num(m9, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "merge 9 predicted conflicts");
const m9stat = f(m9, /added=\d+ deleted=\d+/, "merge 9 diffstat", 0);
const m9inSrc = num(m9, /paths_in_src=(\d+)/, "merge 9 src paths");
const m9inTests = num(m9, /paths_in_tests=(\d+)/, "merge 9 tests paths");
const m9inApps = num(m9, /paths_in_apps=(\d+)/, "merge 9 apps paths");
const m9inDocs = num(m9, /paths_in_docs=(\d+)/, "merge 9 docs paths");
const m9ts = num(m9, /paths_ts_or_tsx=(\d+)/, "merge 9 ts/tsx paths");
const m9addedPaths = num(m9, /added_paths=(\d+) added_tests=(\d+)/, "merge 9 added paths");
const m9addedTests = num(m9, /added_paths=\d+ added_tests=(\d+)/, "merge 9 added tests");
const m9cits = f(m9, /citations_checked=(\d+) problems=(\d+)/, "merge 9 citations", 0);
const m9window = f(m9, /^window_delta=[^\n]+/m, "merge 9 window delta", 0).replace("window_delta=", "").trim();
const m9srcFrom = f(m9, / {2}src tree CHANGED: (\w{12})/, "merge 9 src before");
const m9srcTo = f(m9, / {2}src tree CHANGED: \w{40} -> (\w{12})/, "merge 9 src after");
const m9testsFrom = f(m9, / {2}tests tree CHANGED: (\w{12})/, "merge 9 tests before");
const m9testsTo = f(m9, / {2}tests tree CHANGED: \w{40} -> (\w{12})/, "merge 9 tests after");
const m9appsTree = f(m9, / {2}apps tree IDENTICAL to \w{40} \((\w{40})\)/, "merge 9 apps tree");
const m9carryLine = f(m9, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 9 carry proof", 0);
const m9reach = num(m9, /test_files_importing_any_changed_module=(\d+)/, "merge 9 import reach");
const m9reachPreview = num(m9, /importers_of_preview\.runtime_in_tests=(\d+)/, "merge 9 preview reach");
const m9carriers = num(m9sc, /mechanism_carriers=(\d+)/, "merge 9 mention carriers");
const m9affChunks = num(m9sc, /affected_chunks=(\d+)/, "merge 9 mention-affected chunks");
const m9affFiles = num(m9sc, /affected_chunk_files=(\d+)/, "merge 9 mention-affected files");
const m9appsTreePre = f(m9cl, /apps_tree_pre=(\w{40})/, "merge 9 apps tree pre");
const m9appsTreeHead = f(m9cl, /apps_tree_head=(\w{40})/, "merge 9 apps tree head");
const m9changedApps = num(m9cl, /changed_paths_under_apps=(\d+)/, "merge 9 changed apps paths");
const m9changedTs = num(m9cl, /changed_ts_or_tsx=(\d+)/, "merge 9 changed ts paths");
const m9buildBytes = num(m9cl, /merge9_build_bytes=(\d+)/, "merge 9 build bytes");
const m9ctests = num(m9ct, /ℹ tests (\d+)/, "merge 9 client tests");
const m9cpass = num(m9ct, /ℹ pass (\d+)/, "merge 9 client passes");
const m9cfail = num(m9ct, /ℹ fail (\d+)/, "merge 9 client failures");
const m9cfiles = num(m9ct, /^test_files=(\d+)/m, "merge 9 client test files");
const m9cpre = num(m9ct, /^test_files_pre_merge=(\d+)/m, "merge 9 client test files pre-merge");
const m9pyDSN = f(m9py, /chosen_dsn=(\S+)/, "merge 9 python DSN");
const m9pyLegA = f(m9py, /LEG_A_EXIT=(\d+)/, "merge 9 leg A exit");
const m9legA = f(m9py.slice(0, m9py.indexOf("LEG_A_EXIT")), /(\d+ passed[^\n]*)/, "merge 9 leg A tally");
const m9legBSlice = m9py.slice(m9py.indexOf("leg B: no DSN control"), m9py.indexOf("LEG_B_EXIT"));
const m9legB = f(m9legBSlice, /(\d+ passed, \d+ skipped[^\n]*)/, "merge 9 leg B control");
const m9skipRows = [...m9legBSlice.matchAll(/^SKIPPED \[(\d+)\] (\S+?): /gm)].map((m) => ({ n: Number(m[1]), file: m[2] }));
const m9skipTotal = m9skipRows.reduce((a, r) => a + r.n, 0);
const m9skipClaimed = num(m9legB, /(\d+) skipped/, "merge 9 leg B skip summary");
const m9selftestStep = num(m9, /selftest_registry_step_for_summary_register=(\d+)/, "merge 9 registry selftest step");
if (m9pyLegA !== "0") throw new Error(`merge 9 python leg A exited ${m9pyLegA}`);
if (!m9skipRows.length) throw new Error("leg B printed no named skips — the control is unverifiable");
if (m9skipTotal !== m9skipClaimed) throw new Error(`the named skip lines add to ${m9skipTotal} but leg B's summary says ${m9skipClaimed} — one of them is wrong`);
if (m9selftestStep !== m9steps) throw new Error(`the register selftest names step ${m9selftestStep} while the census counts ${m9steps} steps`);
if (m9inApps !== 0 || m9ts !== 0 || m9changedApps !== 0 || m9changedTs !== 0) throw new Error(`merge 9 moved client files (apps=${m9inApps}/${m9changedApps}, ts=${m9ts}/${m9changedTs}) while claiming otherwise`);
if (m9appsTree !== m9appsTreePre || m9appsTree !== m9appsTreeHead) throw new Error(`apps disagrees across the merge-9 instruments: ${short(m9appsTree)}/${short(m9appsTreePre)}/${short(m9appsTreeHead)}`);
if (m9missing !== 0 || m9markers !== 0 || m9migPaths !== 0) throw new Error(`merge 9 lost or claimed something it should not (${m9missing}/${m9markers}/${m9migPaths})`);
if (!/verdict=CARRY_REFUSED/.test(m9carryLine)) throw new Error(`the carry instrument did not refuse on this tree: ${m9carryLine}`);

// --- the two remote records ------------------------------------------------------------------------------
// The CI numbers are quoted for the head they were measured on, not for whatever HEAD is when this pass runs: the
// row's own commit is docs-only, so it cannot also be the commit Actions graded. The pointer file is written by the
// census step (tools/tools005-ci-record-any.mjs) and this pass refuses without it.
const ciPtr = rd("gates/tools005-ci-final-head.txt");
const ciHead = f(ciPtr, /measured_head=(\w{9,40})/, "CI census pointer head").slice(0, 9);
const ciFile = `ci/actions-runs-${ciHead}.json`;
const ci = JSON.parse(rd(ciFile));
if (short(ci.head) !== ciHead) throw new Error(`${ciFile} names head ${short(ci.head)}, the pointer says ${ciHead}`);
if (git(["merge-base", "--is-ancestor", ci.head, head]) !== "") throw new Error(`the graded head ${ciHead} is not an ancestor of HEAD`);
const ciDelta = paths(["diff", "--name-only", ci.head, head]);
const ciDeltaNonDocs = ciDelta.filter((p) => !p.startsWith("docs/"));
if (ciDeltaNonDocs.length) throw new Error(`${ciDeltaNonDocs.length} non-docs paths sit between the graded head ${ciHead} and HEAD — the checks no longer speak for this tree`);
const ciLog = `ci/actions-container-pull-${f(ciPtr, /outage_log_head=(\w{9})/, "archived outage log head")}.log`;
const ciRaw = rd(ciLog);
const ci429 = (ciRaw.match(/429 Too Many Requests/g) || []).length;
const ciAuth = (ciRaw.match(/authentication required - incorrect username or password/g) || []).length;
if (!(ci.runs || []).length) throw new Error(`${ciFile} has no run rows — re-measure rather than reporting a colour`);
const ciRedNames = (ci.runs || []).filter((r) => r.conclusion && r.conclusion !== "success").map((r) => r.name);
const ciGreenNames = (ci.runs || []).filter((r) => r.conclusion === "success").map((r) => r.name);
const ciRedJobs = (ci.jobs || []).filter((j) => j.conclusion && j.conclusion !== "success").map((j) => `${j.run}/${j.job}`);
const ciStepHits = (ciRaw.match(/Initialize containers/g) || []).length;
const ciAbsent = (ci.unit_gate_names_absent_on_this_head || []).join(", ");
// Main's tip is the control on the outage claim: if main's own tip measures green at the step that reddened this
// branch, the refusal is a closed incident with archived evidence, and the row must say "gated on fresh checks",
// not "BLOCKED on GitHub". Reading this from memory is exactly how a stale blocker survives a merge.
const mainTipNow = short(git(["rev-parse", "origin/main"]));
const mainCiFile = `ci/actions-runs-${mainTipNow}.json`;
const mainCi = JSON.parse(rd(mainCiFile));
if (short(mainCi.head) !== mainTipNow) throw new Error(`${mainCiFile} names head ${short(mainCi.head)}`);
const mainRedNow = (mainCi.runs || []).filter((r) => r.conclusion && r.conclusion !== "success").map((r) => r.name);
const mainGreenNow = (mainCi.runs || []).filter((r) => r.conclusion === "success").map((r) => r.name);
const outageLifted = mainRedNow.length === 0 && (mainCi.runs || []).length > 0 && mainCi.all_completed === true;
const vercelFile = `ci/vercel-status-${ciHead}.json`;
const vercel = JSON.parse(rd(vercelFile));
// --- merge 10, the first main move under this branch that carries no code ------------------------------------
// Read from its own transcript, because the claim it has to support is the strongest one in this row: that merge 9's
// suite and run 10's witness still describe the landing tree. That holds only while the three code trees do not move,
// and the transcript is where that is measured.
const m10 = rd("gates/tools005-merge10-checks.txt");
const m10commit = f(m10, /merge10_commit=(\w{9})/, "merge 10 commit");
const m10main = f(m10, /merged_main=(\w{9})/, "merge 10 main");
const m10pathsN = f(m10, /main_paths=(\d+)/, "merge 10 main path count");
const m10docsN = f(m10, /paths_in_docs=(\d+)/, "merge 10 docs path count");
const m10branch = f(m10, /branch_paths_vs_merge_base=(\d+)/, "merge 10 branch path count");
const m10overlap = f(m10, /overlap_with_branch_paths=(\d+)/, "merge 10 path overlap");
const m10eq = f(m10, /tree_equality=(\w+)/, "merge 10 tree equality");
const m10parity = f(m10, /parity_tally="([^"]+)"/, "merge 10 parity tally");
const m10pexit = f(m10, /parity_exit=(\d+)/, "merge 10 parity exit");
const m10mtally = f(m10, /matrix_tally="([^"]+)"/, "merge 10 matrix-reading tally");
const m10mexit = f(m10, /matrix_exit=(\d+)/, "merge 10 matrix-reading exit");
const m10dir = f(m10, /^ {2}(docs\/[^\n]+)\/[^\n/]+$/m, "merge 10 changed path directory");
const m10trees = ["src", "tests", "apps"].map((d) => [d, f(m10, new RegExp(`${d}_identical=(\\w+)`), `merge 10 ${d} identity`)]);
for (const [d, v] of m10trees) if (v !== "yes") throw new Error(`merge 10 moved ${d} (${v}) — merge 9's suite no longer describes the landing tree`);
if (m10eq !== "yes") throw new Error(`merge 10 tree_equality=${m10eq}, not yes`);
if (m10pexit !== "0" || m10mexit !== "0") throw new Error(`merge 10 witnesses are not green (parity_exit=${m10pexit} matrix_exit=${m10mexit})`);
if (m10overlap !== "0") throw new Error(`merge 10 overlaps ${m10overlap} branch paths`);
if (m10docsN !== m10pathsN) throw new Error(`merge 10 takes ${m10pathsN} paths but counts ${m10docsN} under docs/`);
const vrow = (vercel.heads || []).find((h) => short(h.short || "") === ciHead) || (vercel.heads || [])[0];
if (!vrow) throw new Error(`${vercelFile} names no head`);

// --- row 115: the witness sentence -----------------------------------------------------------------------
// The re-witnessed head list is derived from the archived reports, never typed. A hand-written list is how a stale
// placeholder (a suite head that no browser ever bound) survives into a shipped row: each entry here has to be a
// clean 8/8 pass with empty exception/console/API arrays, reachable from HEAD, and above the previous run's head.
const REWITNESS = [];
for (const n of ["05", "06", "07", "08", "09", "10"]) {
  const j = JSON.parse(rd(`witness-report-run${n}.json`));
  const sc = j.scenarios || [];
  const p = sc.filter((s) => s.status === "pass").length;
  if (j.result !== "pass" || sc.length !== 8 || p !== 8) throw new Error(`run ${n} is not a clean 8/8 pass (${j.result} ${p}/${sc.length}) — the row may not claim it`);
  for (const k of ["exceptions", "consoleErrors", "apiFailures"]) {
    if ((j[k] || []).length) throw new Error(`run ${n} has ${k}=${(j[k] || []).length} — the row's empties claim would be false`);
  }
  if (j.testedCodeSha !== j.gitHead) throw new Error(`run ${n} names gitHead=${short(j.gitHead)} but testedCodeSha=${short(j.testedCodeSha)}`);
  if (git(["merge-base", "--is-ancestor", j.gitHead, head]) !== "") throw new Error(`run ${n}'s ${short(j.gitHead)} is not an ancestor of HEAD`);
  const prev = REWITNESS[REWITNESS.length - 1];
  if (prev && git(["merge-base", "--is-ancestor", prev.h, j.gitHead]) !== "") throw new Error(`run ${n}'s ${short(j.gitHead)} does not sit above run ${prev.n}'s ${prev.h} — the runs are not a chain`);
  REWITNESS.push({ n, h: short(j.gitHead) });
}
const headsAnchor = "(`07d98536c`, `71def6ad2`, `b902e66d1`, `15431cb6a`; runs 04-08, 8/8 each)";
const headsLine = `(${REWITNESS.map((r) => `\`${r.h}\` run ${r.n}`).join(", ")}; runs ${REWITNESS[0].n}-${REWITNESS[REWITNESS.length - 1].n}, 8/8 each with 0 exceptions, 0 console errors and 0 API failures)`;
const run08Anchor = `run 08 bound to bundle \`${f(m4cl, /merge4_build_sha256=(\w{64})/, "merge-4 build digest").slice(0, 8)}\` on \`${short(w8.gitHead)}\``;
const phraseAnchor = "witnessed on `3dcb90a7d` and re-witnessed on every merged head since";
const edits115 = [
  {
    from: phraseAnchor,
    to: "witnessed on `3dcb90a7d` and re-witnessed on every merged tree since, each window bound to the head it served",
    label: "row 115 witness phrase",
  },
  {
    from: headsAnchor,
    to: headsLine,
    label: "row 115 head list",
  },
  {
    from: run08Anchor,
    to:
      `run 08 bound to bundle \`${f(m4cl, /merge4_build_sha256=(\w{64})/, "merge-4 build digest").slice(0, 8)}\` on \`${short(w8.gitHead)}\`, run 09 to \`${r9served.slice(0, 8)}\` on \`${short(w9head)}\` (${r9bytes} bytes, the bytes \`${m7merge}\` still builds because \`apps\` hashes \`${m7appsTree.slice(0, 9)}\` at both sides of that merge), and run 10 to \`${r10served.slice(0, 8)}\` on \`${short(w10head)}\` (${r10bytes} bytes, the merge-8 build, since \`${m8merge}\` moved ${m8inApps} \`apps\` paths and \`apps\` hashes \`${m8appsTreeAfter.slice(0, 9)}\` against \`${m8appsTreeBefore.slice(0, 9)}\` — and \`${m9mergeSha}\` leaves \`apps\` at that same \`${short(m9appsTree)}\` and rebuilds to \`${m9buildDigest.slice(0, 8)}\`, the run-10 bytes, so the landing tree is witnessed by the bundle it serves rather than inferred from a tree hash)`,
    label: "row 115 witness binding",
  },
];

// --- row 147: the delivery clause ------------------------------------------------------------------------
const clause = [
  `Merge 5 took a second registry collision: \`${m5codeMain}\` (PR #2481) claimed step 55 and \`${m5main}\` (PR #2495) came with it,`,
  `merged as \`${m5merge}\` — \`git merge-tree\` predicted \`${m5predConf}\` conflicted paths (\`predicted_tree=${m5pred.slice(0, 12)}…\`), the merge produced`,
  `\`${m5actual.slice(0, 12)}…\`, which differs by construction because ${m5hunks} hunks across ${m5predConf} paths were authored by`,
  `\`tools/resolve-merge5.mjs\` (guarded blocks, plus a \`--sweep\` pass that reached what git merged silently) and \`tools/fix-store-registry-tests.mjs\`, which`,
  `turned three tail claims in main's own \`tests/test_migrations_summarize_store.py\` into slot claims without touching its DDL. This unit moved to`,
  `${m5steps - 1} and ${m5steps} (\`steps=${m5steps} contiguous=True\`); all ${m5mainPaths} main paths survived (\`main_paths_missing=${m5missing}\`), ${m5ident} of them differ from`,
  `main's text (\`${m5stat}\`), \`markers_in_tracked_files=${m5markers}\`. The merged tree was re-measured, not inherited: six client legs exit 0 and build`,
  `${m5buildBytes} bytes \`${m5buildDigest.slice(0, 12)}…\`, client tests ${m5ctests}/${m5cpass} passed/${m5cfail} failed, builtin-\`compile()\` over ${m5pyFiles} files`,
  `exit ${m5compileExit}, python leg A ${m5legA} against leg B ${m5legB} (the same set, so the live coverage is the DSN's doing), the migration families`,
  `\`${m5mig.trim()}\`, and \`tools/tools005-carry-proof.mjs\` \`${m5carryLine}\` — refused, because ${f(m5, /code_or_test_paths_changed=(\d+)/, "merge 5 carry code")} code paths moved.`,
  `Merge 6 was the opposite case: \`${m6main}\` changes ${m6paths} path (\`${m6stat}\`) and \`${m6code}\` code paths, taken as \`${m6merge}\` with`,
  `\`predicted_tree=actual_tree=${m6pred.slice(0, 12)}…\` and \`tree_equality=${m6eq}\`, \`markers_in_tracked_files=${m6markers}\`, the bundle unchanged`,
  `(\`merge5_gate_build_sha256 same_as_disk=${m6same}\`); the same instrument over the same pre-merge head again returns \`${m6carryLine}\` — refused for`,
  `the suite, while \`src\`, \`tests\` and the client are byte-identical, so the merge costs a documentation re-read and no new legs.`,
  `Merge 7 is the one that mattered: main moved ${m7skipped} times and \`${m7main}\` (PR #2500, \`compare_contractor_bids\`) brings ${m7inSrc} \`src\` and`,
  `${m7inTests} \`tests\` paths with ${m7inDocs} docs paths, merged as \`${m7merge}\` over \`${m7prevMain}\`. It claims no registry slot`,
  `(\`main_touched_migrations=${m7migPaths}\`, \`steps=${m7steps} contiguous=True\`), it is exactly its prediction (\`predicted_tree=actual_tree=${m7pred.slice(0, 12)}…\``,
  `at full length in \`gates/tools005-merge7-checks.txt\`, \`predicted_conflicted_paths=${m7conf}\`), nothing was lost (\`main_paths=${m7paths}\`,`,
  `\`main_paths_missing=${m7missing}\`, \`${m7stat}\`), and the merged python compiles (\`${m7compile}\`). Two gates then decided in opposite directions.`,
  `The suite re-ran (\`verdict=${m7verdict}\` over ${f(m7carry, /paths_changed=(\d+)/, "merge 7 carry paths")} paths, \`${f(m7carry, /code_or_test_paths_changed=(\d+)/, "merge 7 code delta")}\` of them code or test), and the browser did not:`,
  `\`apps\` hashes \`${m7appsTree.slice(0, 12)}…\` at both sides of the merge, so the landing tree builds ${m7diskBytes} bytes of \`${m7diskDigest.slice(0, 12)}…\``,
  `— identical to the merge-5 gate build (\`same_as_disk=${m7sameM5}\`) and to the bytes run 09 served (\`same_as_disk=${m7sameR9}\`) — with \`${m7mig.trim()}\``,
  `and main's own \`${m7bid}\` run beside it on the merged tree, \`${m7cits}\`, \`window_delta=${m7window}\`.`,
  `Witness run 09 exists because merge 5's \`apps\` move made run 08's bundle stale: \`gates/tools005-run09-serving.txt\` on \`${r9bound}\` served`,
  `${r9bytes} bytes \`${r9served.slice(0, 12)}…\` equal to the file on disk, 8/8 scenarios, ${w9empties.join(", ")}, on port ${r9port} against a disposable`,
  `database the health endpoint itself names (\`health_db_is_this_attempts_file=${r9health}\`, \`${r9db}\`), \`${r9pngLine}\` against run 08. Attempt A went`,
  `red first (\`WITNESS_EXIT=${aExit}\`, \`${w9aFail.id}\`) on the same bytes it later passed on, and the repair \`${repairCommit}\` touches \`${repairFiles[0]}\``,
  `and no product source — measured, not asserted from the commit message.`,
  `Merge 8 is main's third move in a day and the cheapest to answer: \`${m8main}\` (PR #2504, CB-39 evidence) over \`${m8prevMain}\`,`,
  `\`${m8merge}\` taking \`${m8paths}\` paths (\`${m8stat}\`) of which ${m8inSrc} are \`src\`, ${m8inTests} are \`tests\`, ${m8inApps} are \`apps\` and ${m8inDocs} are \`docs\`.`,
  `It claims no registry slot (\`main_touched_migrations=${m8migPaths}\`, \`steps=${m8steps} contiguous=True\`), it is exactly its own prediction`,
  `(\`predicted_tree=actual_tree=${m8pred.slice(0, 12)}…\`, \`predicted_conflicted_paths=${m8conf}\`), nothing was dropped (\`main_paths_missing=${m8missing}\`,`,
  `\`markers_in_tracked_files=${m8markers}\`) and the two citations main's client work moved were re-pinned from the verifier's own output`,
  `(\`${m8cits}\` after the repair; \`${f(m8, /CITATIONS_REPAIR_EXIT=(\d+)/, "merge 8 citations after repair")}\`). What the merge then cost was measured, not assumed.`,
  `\`src\` (${m8srcTree.slice(0, 12)}…) and \`tests\` (${m8testsTree.slice(0, 12)}…) hash identically on both sides, and \`tools/tools005-python-carry-merge8.mjs\` finds`,
  `${m8PyCarriers} of the live-DSN leg's 12 files naming a changed path — \`PYTHON_CARRY_VERDICT=${m8PyVerdict}\` — so leg A (877 s) and leg B (851 s) carry, with planting one`,
  `of the leg's own files as the control that flips the same binary to \`RE_RUN\`. \`apps\` does not (\`${m8appsTreeBefore.slice(0, 12)}… -> ${m8appsTreeAfter.slice(0, 12)}…\`),`,
  `so the browser ran again: \`gates/tools005-run10-serving.txt\` on \`${r10bound}\` served ${r10bytes} bytes \`${r10served.slice(0, 12)}…\`, which is the merge-8 build leg's`,
  `own \`${m8buildDigest.slice(0, 12)}…\` and not run 09's \`${r9served.slice(0, 8)}\` (\`WITNESS_DECISION=${m8witnessDecision}\`), 8/8 scenarios, ${w10empties.join(", ")},`,
  `port ${r10port} against a database the health endpoint names (\`health_db_is_this_attempts_file=${r10health}\`, \`${r10db}\`), \`${r10pngLine}\` against run 09, and six client`,
  `legs at exit 0 with \`${m8ctests}\` client tests / \`${m8cpass}\` passed / \`${m8cfail}\` failed over \`${f(m8ct, /test_files=(\d+)/, "merge 8 client test files")}\` files (main added`,
  `\`workspace-monitor-thresholds.test.ts\`, so the denominator moved too). Run 10's head \`${short(w10head)}\` and this head hash the same \`apps\` tree`,
  `(\`${short(m9appsTree)}\`), which is the whole tree the browser loads: the ${betweenR10.length} paths between the two heads are ${r10NonDocs.length} python paths from`,
  `merge 9 plus docs, and no client file among them — so the witness speaks for the landing bytes through \`${m9buildDigest.slice(0, 12)}… == ${r10served.slice(0, 12)}…\`,`,
  `not through a whole-tree identity that this merge deliberately broke.`,
  `The suite answered the same way — as a partition rather than a rerun. \`tools/tools005-suite-carry-merge8.mjs\` measures main's delta against the merge's *first*`,
  `parent (base \`${m8mb}\`; its first attempt diffed main against itself after the merge and printed a vacuous ALL_CHUNKS, preserved with a note as`,
  `\`gates/tools005-merge8-suite-carry.attempt1-vacuous.txt\`), finds \`${m8carriers}\` files in the 898-file partition that can even see a changed path, in \`${m8affectedN}\``,
  `chunks (${m8affected}) — \`chunk-04\`, \`chunk-05\` and \`chunk-13\` — and carries \`${m8carriedN}\` chunks / \`${m8carriedFiles}\` files; the planted-path control widens it to`,
  `\`${m8CtlCarriers}\` carriers and \`${m8CtlChunks}\` chunks, which is what keeps "twenty carry" from being a claim about nothing. The re-run is \`${chunkTally.trim()}\``,
  `(\`CHUNKS_EXIT=${chunkExit}\`), unioned with the carried twenty by \`tools005-suite-carry-union.mjs\`, which refuses unless the chunk lists are byte-identical, the two sets`,
  `disjoint and complete, and both trees identical: \`${carrySum.trim()}\` and \`${partitionLine.trim()}\` → \`${m8unionVerdict}\`.`,
  `Merge 9 is merge 8 read backwards: \`${m9main}\` (PR #2508, \`coordinate_team_tasks\`) over \`${m9prevMain}\` arrived as \`${m9mergeSha}\` taking \`${m9paths}\` paths`,
  `(\`${m9stat}\`) of which ${m9inSrc} are \`src\`, ${m9inTests} \`tests\` and ${m9inDocs} \`docs\`, with ${m9inApps} under \`apps\` and \`paths_ts_or_tsx=${m9ts}\`,`,
  `\`added_paths=${m9addedPaths} added_tests=${m9addedTests}\`. It is exactly its own prediction (\`predicted_tree=actual_tree=${m9pred.slice(0, 12)}…\`,`,
  `\`predicted_conflicted_paths=${m9conf}\`, \`tree_equality=${m9eq}\`), nothing was dropped (\`main_paths_missing=${m9missing}\`, \`markers_in_tracked_files=${m9markers}\`),`,
  `and it claims no registry slot (\`main_touched_migrations=${m9migPaths}\`, \`steps=${m9steps} contiguous=True\`, and this unit's own register still answers at`,
  `\`selftest_registry_step_for_summary_register=${m9selftestStep}\`). So the two carry decisions inverted: the python could not carry and the browser could. The python`,
  `side is measured, not argued — \`${m9srcFrom}\` -> \`${m9srcTo}\` for \`src\` and \`${m9testsFrom}\` -> \`${m9testsTo}\` for \`tests\` across the merge,`,
  `\`tools/tools005-carry-proof.mjs\` returning \`${m9carryLine}\`. The client side rests on the one fact a witness can be carried by: \`apps\` hashes \`${short(m9appsTree)}\``,
  `at both ends, nothing under it changed (\`changed_paths_under_apps=${m9changedApps}\`, \`changed_ts_or_tsx=${m9changedTs}\`), and the rebuild on this tree is`,
  `${Number(m9buildBytes).toLocaleString("en-US")} bytes of \`${m9buildDigest.slice(0, 12)}…\` — the identical bundle run 10 served, hence \`${m9wd}\` and no eleventh window,`,
  `with the leg's mutated-digest control refusing that same comparison once the digest is planted. The client suite recounted to ${m9ctests} tests / ${m9cpass} passed /`,
  `${m9cfail} failed over ${m9cfiles} files where \`${m9cpre}\` sat below the merge, so no denominator quietly moved. Python leg A ran 14 live-DSN files — merge 8's twelve`,
  `plus main's two new files for the module this merge imports into the tool registry — to \`${m9legA.trim()}\` against \`${m9pyDSN}\`; leg B re-ran the identical set with`,
  `every DSN variable removed and returned \`${m9legB.trim()}\`, whose ${m9skipClaimed} skips are named as ${m9skipRows.length} summary lines adding to ${m9skipTotal} in`,
  `\`gates/tools005-merge9-python.txt\` (\`CONSTRUCTION_PM_POSTGRES_DSN is not configured\`) — the control that makes leg A's green mean the cluster was really used rather`,
  `than that the files never needed it. The first python attempt refused instead of measuring: neither port answered, and that transcript is filed as`,
  `\`gates/tools005-merge9-python.attempt1-cluster-down.txt\` beside the re-run rather than under it. The cluster it chose (5432, this line's own \`Documents/cubi-ci-tools/pgdata\`)`,
  `is probed, not copied: 5433 is another line's and this leg does not write to it.`,
  `GitHub CI no longer blocks this row, and the claim is measured rather than remembered. Main's own tip \`${mainTipNow}\` grades`,
  `${mainCi.run_count} runs (${mainGreenNow.join(", ")}) with \`all_completed=${mainCi.all_completed}\`, jobs=${(mainCi.jobs || []).length}, total_job_steps=${mainCi.total_job_steps} in`,
  `\`${mainCiFile.replace("ci/", "")}\` — the container-pull refusal that reddened this branch is a closed incident. The archived evidence stays filed and is not rewritten:`,
  `\`${ciLog.replace("ci/", "")}\` counts ${ciStepHits} \`Initialize containers\` lines, \`docker pull postgres:16\` refused ${ci429}× with \`429 Too Many Requests\` and ${ciAuth}× with`,
  `\`authentication required\`, and \`ci/actions-runs-${f(ciPtr, /outage_log_head=(\w{9})/, "outage log head")}.json\` grades those reds on \`${f(ciPtr, /outage_log_head=(\w{9})/, "outage log head")}\` (${ciAbsent ? `absent names disclosed: ${ciAbsent}` : "all four cited names present"}). Checks on the graded`,
  `head \`${ciHead}\`: ${ciFile.replace("ci/", "")} measures runs=${ci.run_count}, jobs=${(ci.jobs || []).length}, total_job_steps=${ci.total_job_steps};`,
  `${ciGreenNames.length} green (${ciGreenNames.join(", ")}), ${ciRedNames.length} failing${ciRedJobs.length ? ` (${ciRedJobs.join(", ")})` : ""}, and \`${ciDelta.length}\` paths sit between`,
  `that head and the tree this patch measured \`${short(head)}\` and no code path${ciDeltaNonDocs.length ? ` — ${ciDeltaNonDocs.length} outside docs/, which this pass refuses` : ""}.`,
  `Vercel, measured the same way on the same OID: \`${vrow.short}\` combined=\`${vrow.combined_state}\`, ${vrow.observation}${vrow.vercel_statuses && vrow.vercel_statuses.length ? ` (\`${vrow.vercel_statuses[0].state}\`, ${vrow.vercel_statuses[0].description})` : ""} —`,
  `recorded honestly under the standing waiver, with no deployment invented for it and no code changed to please it.`,
  ciRedNames.length === 0
    ? `Landing is therefore gated on GitHub's own green checks and nothing else: squash-merge from the GitHub side only (no local merge, no push to \`main\`, no force),`
      + ` proved afterwards by \`tools/tools005-land-proof.mjs\` — landed tree equal to the \`git merge-tree\` prediction, per-file blob identity against the gated tree,`
      + ` and a planted-mismatch control so the equality cannot be vacuous.`
    : `Landing stays BLOCKED because the graded head's checks are red (${ciRedNames.join(", ")}) and the alternative — merging locally or pushing to \`main\` — is forbidden,`
      + ` so the row records the red with its step-level cause instead of softening it.`,
  `Everything else the landing needs is measured on this tree. The full python suite is a fresh partition, not a carry:`,
  `\`${m9sum.passed} passed, ${m9sum.skipped} skipped, ${m9sum.failed} failed, ${m9sum.errors} errors, ${m9sum.xfailed ?? 0} xfailed, ${m9sum.xpassed ?? 0} xpassed\``,
  `over ${m9sum.chunks} chunks of ${m9Files} test files (\`${m9PartGrow}\`; the added files are ${m9NewFiles.map((x) => `\`${x}\``).join(" and ")}), and the tally closes on its`,
  `own arithmetic — \`${m9sum.collected_total}\` collected ids + ${m9sum.module_skip_files} module-level-skip files = \`${m9sum.expected_total}\` = the reported`,
  `\`${m9sum.reported_total}\` (\`${m9SumVerdict.trim()}\`, \`sum_exit=${m9SumExit}\`), and the ${m9sum.skipped} skips are then closed by reason the way merge 8's were: after`,
  `\`tools/tools005-merge9-skip-fit.py\` + \`tools/tools005-merge9-skip-close.py\`, ${m9sk.module_placeholders} module placeholders + ${m9sk.fitted_items} statically`,
  `fitted items in ${m9sk.fitted_chunks.length} chunks + ${m9sk.named_by_rs_pass} named by a \`-rs\` pass over ${m9sk.rs_file_count} mechanism-carrying files`,
  `(\`gates/tools005-merge9-skip-attribution.txt\`), which is \`${m9sk.self_count}\`.`,
  `\`${m9Ids.trim()}\` proved the chunk lists and a whole-tree collection name the same set before a single test ran. The merge-8 carried union (\`${finish.trim()}\`) stays`,
  `filed as the measurement of that tree, superseded here rather than rewritten. And the census that would have allowed a carry is kept precisely as what it is not:`,
  `\`tools/tools005-merge9-suite-carry.mjs\` names \`${m9carriers}\` files in \`${m9affChunks}\` chunks that even mention a changed path (${m9affFiles} files), while`,
  `\`${m9reach}\` of ${m9Files} test files import a module this merge changed (\`preview/runtime.py\` alone reaches ${m9reachPreview}) — a scan for path literals cannot`,
  `see an \`import\`, so it is not the basis this suite rests on. Beyond that: the witnessed bundle equals this tree's own build, \`${m9cits}\` on the merged tree, and`,
  `\`${drift.length}\` code paths sit between run 09's head \`${short(w9head)}\` and this head — all of them main's, none of them under \`apps\` once merge 8 rebuilt the`,
  `client and merge 9 left it alone.`,
  `Merge 10 (\`${m10commit}\`, main \`${m10main}\`) is the first move under this branch that carries no code: it takes ${m10pathsN} paths, all ${m10docsN} of them under`,
  `\`${m10dir}/\`, and none of them is among the ${m10branch} paths this branch changes (\`overlap_with_branch_paths=${m10overlap}\`), so \`tree_equality=${m10eq}\` and`,
  `\`src\`, \`tests\` and \`apps\` each hash identical across it — which is the object-level reason merge 9's union and run 10's witness describe this tree. It was still`,
  `executed rather than inferred, because one committed file reads the tables that move changes: \`${m10parity}\` from`,
  `\`tests/p6/test_public_page_proof_parity.py\` at \`parity_exit=${m10pexit}\` on the combined tree, and \`${m10mtally}\` at \`matrix_exit=${m10mexit}\` from the two files that read`,
  `this matrix (\`gates/tools005-merge10-checks.txt\`). The merge exists so that the head GitHub grades has main as an ancestor rather than as a commit that moved after`,
  `the last gate.`,
].join(" ");

const B_FROM = "Evidence bundle `docs/workspace/evidence/tools005-summary-periods-2026-12-16/`. |";
const B_TO = `${clause} Evidence bundle \`docs/workspace/evidence/tools005-summary-periods-2026-12-16/\`. |`;

// --- apply -----------------------------------------------------------------------------------------------
const raw = readFileSync(`${ROOT}/${MATRIX}`, "utf8");
const eol = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");
const rowBefore = text.split("\n").find((l) => l.startsWith("| TOOLS-005 "));
if (!rowBefore) throw new Error("the TOOLS-005 row is missing");
if (!rowBefore.includes(headsAnchor)) throw new Error(`row 115 does not carry "${headsAnchor}" — run patch-tools005-matrix-closeout.mjs (merge 4) first`);
for (const { from, to, label } of edits115) {
  const n = text.split(from).length - 1;
  if (n !== 1) throw new Error(`${label} anchor found ${n}x, expected 1`);
  text = text.replace(from, to);
}
{
  const n = text.split(B_FROM).length - 1;
  if (n !== 1) throw new Error(`closeout row anchor found ${n}x, expected 1 — pass 1 must have run and appended nothing else`);
  text = text.replace(B_FROM, B_TO);
}
const rowAfter = text.split("\n").find((l) => l.startsWith("| TOOLS-005 "));
if (rowAfter === rowBefore) throw new Error("row 115 unchanged");
// Count table cells the way the renderer does: a pipe escaped inside inline code is text, not a column separator.
// Raw split("|") overcounts a row that quotes "\|" and would report a shape break that does not exist.
const cells = (row) => row.split(/(?<!\\)\|/).length - 2;
if (cells(rowAfter) !== 6) throw new Error(`row 115 now renders ${cells(rowAfter)} columns, not the 6 the section 2.1 header declares`);
if (/<<<<<<<|>>>>>>>/.test(text)) throw new Error("a conflict marker survives");
const beforeLines = raw.replace(/\r\n/g, "\n").split("\n");
const touchedOther = text.split("\n").filter((l, i) => beforeLines[i] !== undefined && beforeLines[i] !== l && !beforeLines[i].startsWith("| TOOLS-005 ") && !beforeLines[i].startsWith("| 2026-12-16 | TOOLS-005 "));
if (touchedOther.length) throw new Error(`the patch touched ${touchedOther.length} row(s) that are not this unit's`);
for (const stale of [
  "b1322c8b` on `b902e66d1`", "runs 04-07, 8/8 each", "runs 04-08, 8/8 each", "runs 04-09, 8/8 each",
  "steps=56 contiguous", "the tree this PR lands", "Landing is therefore BLOCKED on GitHub running the jobs",
  "GitHub CI is red on this head", "every red job dying in", "Main's own tip `70f900421`",
]) {
  if (text.includes(stale)) throw new Error(`a stale figure survives the patch: "${stale}"`);
}
const deliveryRow = text.split("\n").find((l) => l.startsWith("| 2026-12-16 | TOOLS-005 "));
if (!deliveryRow) throw new Error("the delivery-log row for this unit is missing after the patch");
if (cells(deliveryRow) !== 4) throw new Error(`the delivery row renders ${cells(deliveryRow)} columns, not the 4 its own header "| Date | ID | New status | Evidence |" declares`);

if (DRY) {
  console.log("DRY RUN, nothing written");
  console.log(JSON.stringify({
    head: short(head), headTree: headTree.slice(0, 12), suiteHead: short(suiteHead), finish,
    m5: { merge: m5merge, codeMain: m5codeMain, main: m5main, predConf: m5predConf, hunks: m5hunks, mainPaths: m5mainPaths, ident: m5ident, stat: m5stat, steps: m5steps, build: m5buildDigest.slice(0, 12), ctests: `${m5ctests}/${m5cpass}/${m5cfail}`, pyFiles: m5pyFiles, legA: m5legA, legB: m5legB, carry: m5carryLine },
    m6: { merge: m6merge, main: m6main, paths: m6paths, code: m6code, eq: m6eq, carry: m6carryLine },
    m7: { merge: m7merge, main: m7main, skipped: m7skipped, paths: m7paths, src: m7inSrc, tests: m7inTests, apps: m7inApps, docs: m7inDocs, steps: m7steps, compile: m7compile, disk: `${m7diskBytes}/${m7diskDigest.slice(0, 12)}`, carry: `${m7carryLine} code=${m7carryCode}` },
    m8: { merge: m8merge, main: m8main, prevMain: m8prevMain, skipped: m8skipped, paths: m8paths, src: m8inSrc, tests: m8inTests, apps: m8inApps, docs: m8inDocs, stat: m8stat, steps: m8steps, markers: m8markers, tree: `${m8pred.slice(0, 12)}/${m8actual.slice(0, 12)} eq=${m8eq}`, appsTrees: `${m8appsTreeBefore.slice(0, 9)}->${m8appsTreeAfter.slice(0, 9)}`, build: `${m8buildBytes}/${m8buildDigest.slice(0, 12)}`, decision: m8witnessDecision, ctests: `${m8ctests}/${m8cpass}/${m8cfail}`, citations: m8cits },
    carry: { base: m8mb, carriers: m8carriers, affected: m8affected, affectedFiles: m8affectedFiles, carried: m8carriedN, carriedFiles: m8carriedFiles, control: `${m8CtlCarriers}/${m8CtlChunks}`, python: `${m8PyVerdict} carriers=${m8PyCarriers}`, rerun: chunkTally.trim(), union: carrySum.trim(), partition: partitionLine.trim(), verdict: m8unionVerdict },
    run09: { head: short(w9head), served: r9served.slice(0, 12), bytes: r9bytes, png: r9pngLine, port: r9port, db: r9db, attemptA: `${aExit}/${w9aFail.id}`, repair: `${repairCommit}/${repairFiles[0]}` },
    run10: { head: short(w10head), bound: r10bound, served: r10served.slice(0, 12), bytes: r10bytes, png: r10pngLine, port: r10port, db: r10db, health: r10health, docsBetween: betweenR10.length },
    driftFromWitness: drift,
    ci: { graded: ciHead, runs: ci.run_count, jobs: (ci.jobs || []).length, steps: ci.total_job_steps, green: ciGreenNames, red: ciRedNames, redJobs: ciRedJobs, docsOnlyAbove: ciDelta.length, archived: { head: f(ciPtr, /outage_log_head=(\w{9})/, "outage log head"), stepHits: ciStepHits, c429: ci429, auth: ciAuth, absent: ciAbsent } },
    mainCi: { head: mainTipNow, runs: mainCi.run_count, green: mainGreenNow, red: mainRedNow, completed: mainCi.all_completed, steps: mainCi.total_job_steps, lifted: outageLifted },
    vercel: { head: vrow.short, state: vrow.combined_state, obs: vrow.observation },
    row_chars_added: rowAfter.length - rowBefore.length,
  }, null, 1));
  process.exit(0);
}
writeFileSync(`${ROOT}/${MATRIX}`, text.replace(/\n/g, eol), "utf8");
appendFileSync(`${ROOT}/${BUNDLE}/gates/tools005-matrix-closeout-note.txt`, [
  `patch-tools005-matrix-final.mjs at ${new Date().toISOString()}`,
  `head=${head} tree=${headTree} suite_head=${suiteHead} suite_carries_at_chunk_level=true src_tests_identical=${git(["rev-parse", `${suiteHead}:src`]) === git(["rev-parse", `${head}:src`]) && git(["rev-parse", `${suiteHead}:tests`]) === git(["rev-parse", `${head}:tests`])}`,
  `merge5=${m5merge} code_main=${m5codeMain} main=${m5main} pred_conflicted=${m5predConf} hunks=${m5hunks} main_paths=${m5mainPaths} missing=${m5missing} differ_from_main=${m5ident} ${m5stat} steps=${m5steps} markers=${m5markers}`,
  `merge5 legs client_tests=${m5ctests}/${m5cpass}/${m5cfail} compile_exit=${m5compileExit} py_files=${m5pyFiles} build=${m5buildDigest} bytes=${m5buildBytes} legA="${m5legA}" legB="${m5legB}" migrations="${m5mig.trim()}" carry="${m5carryLine}"`,
  `merge6=${m6merge} main=${m6main} main_paths=${m6paths} code_paths_touched=${m6code} tree=${m6pred.slice(0, 12)} eq=${m6eq} markers=${m6markers} bundle_same=${m6same} carry="${m6carryLine}"`,
  `merge7=${m7merge} main=${m7main} previous_main=${m7prevMain} skipped=${m7skipped} main_paths=${m7paths} src=${m7inSrc} tests=${m7inTests} apps=${m7inApps} docs=${m7inDocs} ${m7stat} mig_paths=${m7migPaths} steps=${m7steps} markers=${m7markers} pred=actual=${m7pred} compile="${m7compile}" migrations="${m7mig.trim()}" bid="${m7bid}" disk=${m7diskDigest}/${m7diskBytes} same_m5=${m7sameM5} same_r9=${m7sameR9} apps_tree=${m7appsTree} carry="${m7carryLine}" carry_code=${m7carryCode} citations="${m7cits}" window_delta=${m7window}`,
  `merge8=${m8merge} main=${m8main} previous_main=${m8prevMain} skipped=${m8skipped} main_paths=${m8paths} src=${m8inSrc} tests=${m8inTests} apps=${m8inApps} docs=${m8inDocs} ${m8stat} mig_paths=${m8migPaths} steps=${m8steps} markers=${m8markers} pred=actual=${m8pred} eq=${m8eq} src_tree=${m8srcTree} tests_tree=${m8testsTree} apps_tree=${m8appsTreeBefore}->${m8appsTreeAfter} build=${m8buildDigest}/${m8buildBytes} decision=${m8witnessDecision} client_tests=${m8ctests}/${m8cpass}/${m8cfail} citations="${m8cits}"`,
  `carry8 base=${m8mb} carriers=${m8carriers} affected_chunks=${m8affectedN}[${m8affected}] affected_files=${m8affectedFiles} carried_chunks=${m8carriedN} carried_files=${m8carriedFiles} control=${m8CtlCarriers}/${m8CtlChunks} python=${m8PyVerdict}/carriers=${m8PyCarriers} rerun="${chunkTally.trim()}" union="${carrySum.trim()}" partition="${partitionLine.trim()}" verdict=${m8unionVerdict}`,
  `run09 head=${w9head} served=${r9served} bytes=${r9bytes} disk=${r9disk} scenarios=${w9pass}/8 ${w9empties.join(" ")} port=${r9port} db=${r9db} health=${r9health} png="${r9pngLine}" attemptA=${aExit}/${w9aFail.id}/served=${aServed} repair=${repairCommit}/${repairFiles[0]}`,
  `run10 head=${w10head} bound=${r10bound} served=${r10served} bytes=${r10bytes} disk=${r10disk} scenarios=${w10pass}/8 ${w10empties.join(" ")} port=${r10port} db=${r10db} health=${r10health} png="${r10pngLine}" docs_between_run10_and_head=${betweenR10.length}`,
  `finish="${finish.trim()}" code_paths_between_run09_head_and_head_excluding_apps=${drift.length}`,
  `merge10=${m10commit} main=${m10main} main_paths=${m10pathsN} docs=${m10docsN} branch_paths=${m10branch} overlap=${m10overlap} eq=${m10eq} trees=${m10trees.map(([, v]) => v).join("/")} parity="${m10parity}" parity_exit=${m10pexit} matrix_readers="${m10mtally}" matrix_exit=${m10mexit}`,
  `ci_graded=${ciHead} runs=${ci.run_count} jobs=${(ci.jobs || []).length} steps=${ci.total_job_steps} green=${ciGreenNames.join("|")} red=${ciRedNames.join("|")} red_jobs=${ciRedJobs.join("|")} docs_only_above=${ciDelta.length}`,
  `ci_outage_archive head=${f(ciPtr, /outage_log_head=(\w{9})/, "outage log head")} step_hits=${ciStepHits} too_many_requests=${ci429} auth_required=${ciAuth} absent_names=${ciAbsent || "none"}`,
  `ci_main_tip=${mainTipNow} runs=${mainCi.run_count} green=${mainGreenNow.join("|")} red=${mainRedNow.join("|") || "none"} all_completed=${mainCi.all_completed} steps=${mainCi.total_job_steps} outage_lifted=${outageLifted}`,
  `vercel ${vrow.short} combined=${vrow.combined_state} ${vrow.observation}`,
  "",
].join("\n") + "\n");
console.log(`rows 115 and 147 updated head=${short(head)} merge8=${m8merge} run10=${r10served.slice(0, 8)} carry=${m8unionVerdict} ci_graded=${ciHead} ci_red=${ciRedNames.length} suite=${finish.trim()}`);
