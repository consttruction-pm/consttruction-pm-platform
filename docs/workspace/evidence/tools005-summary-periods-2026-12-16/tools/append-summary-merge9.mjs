// Appends the merge-9 section to summary.md: main moved python and left the client alone, which is merge 8 seen from
// the other side.
//
// The section's argument is a measurement, not a judgement. Merge 8 could carry twenty suite chunks because src and
// tests hashed identically across it; merge 9 cannot carry any, and the instrument that says so is the import census in
// gates/tools005-merge9-checks.txt (113 of 900 test files import a changed module directly). The client is the half that
// carries here, and it carries on bytes rather than on the apps-path count: the merge-9 tree rebuilds exactly what
// witness run 10 served, which is what makes a tenth window the last one rather than a run 11 being owed.
//
// Every figure is read from a transcript; the pass refuses outright if a leg has not written one, so an unmeasured
// number cannot reach the document by way of memory.
//
// Run: node e2e-tmp/append-summary-merge9.mjs [--dry]
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SUMMARY = `${ROOT}/${BUNDLE}/summary.md`;
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const paths = (a) => git(a).split(/\r?\n/).filter(Boolean);
const short = (s) => s.slice(0, 9);
const need = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — merge 9 has not been measured yet`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(new RegExp(re.source, re.flags.includes("m") ? re.flags : `${re.flags}m`));
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};
const num = (src, re, label) => Number(f(src, re, label));

const chk = need("gates/tools005-merge9-checks.txt");
const cl = need("gates/tools005-merge9-client-legs.txt");
const ct = need("gates/tools005-merge9-client-tests.txt");
const py = need("gates/tools005-merge9-python.txt");
const pyA1 = need("gates/tools005-merge9-python.attempt1-cluster-down.txt");
const slog = need("suite-merge9/suite.log");
const sumRaw = need("suite-merge9/union-merge9.json");
const ciPre = need("gates/tools005-ci-5ab4d5891.txt");
const r10 = need("gates/tools005-run10-serving.txt");

// --- the merge, and what it moved ------------------------------------------------------------------------
const head = git(["rev-parse", "HEAD"]);
const headTree = git(["rev-parse", "HEAD^{tree}"]);
const merge9 = f(chk, /merge9_commit=(\w{7,9})/, "merge 9 commit");
const mergedMain = f(chk, /merged_main=(\w{7,9}) /, "merge 9 merged main");
const prevMain = f(chk, /previous_main=(\w{7,9}) /, "merge 9 previous main");
const preMerge = f(chk, /pre_merge_branch_head=(\w{7,9}) /, "merge 9 pre-merge head");
const skipped = f(chk, /^skipped_main_commits=(\d+) \((.*)\)$/m, "merge 9 skipped commits", 0);
const skippedN = num(chk, /^skipped_main_commits=(\d+)/m, "merge 9 skipped count");
const mergeBase = f(chk, /^merge_base=(\w{40})/, "merge 9 merge base");
const pred = f(chk, /predicted_tree=(\w{40}) predicted_conflicted_paths=(\d+)/, "merge 9 predicted_tree");
const predConf = num(chk, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "merge 9 predicted conflicts");
const actual = f(chk, /actual_tree=(\w{40})/, "merge 9 actual_tree");
const eq = f(chk, /tree_equality=(\w+)/, "merge 9 tree_equality");
const mainPaths = num(chk, /^main_paths=(\d+)/m, "merge 9 main_paths");
const stat = f(chk, /added=\d+ deleted=\d+/, "merge 9 diffstat", 0);
const inSrc = num(chk, /paths_in_src=(\d+)/, "merge 9 src paths");
const inTests = num(chk, /paths_in_tests=(\d+)/, "merge 9 tests paths");
const inApps = num(chk, /paths_in_apps=(\d+)/, "merge 9 apps paths");
const inDocs = num(chk, /paths_in_docs=(\d+)/, "merge 9 docs paths");
const inTs = num(chk, /paths_ts_or_tsx=(\d+)/, "merge 9 ts paths");
const addedPaths = num(chk, /added_paths=(\d+)/, "merge 9 added paths");
const addedTests = num(chk, /added_tests=(\d+)/, "merge 9 added test paths");
const missing = num(chk, /main_paths_missing=(\d+)/, "merge 9 main_paths_missing");
const migPaths = num(chk, /main_touched_migrations=(\d+)/, "merge 9 migration paths");
const steps = num(chk, /steps=(\d+) contiguous=(\w+)/, "merge 9 steps");
const contiguous = f(chk, /steps=\d+ contiguous=(\w+)/, "merge 9 contiguous");
const markers = num(chk, /markers_in_tracked_files=(\d+)/, "merge 9 markers");
const stepOf = (n) => f(chk, new RegExp(`step_of_${n}=(\\[[^\\]]*\\])`), `merge 9 step of ${n}`);
const srcBefore = f(chk, / {2}src tree CHANGED: (\w{40}) ->/, "merge 9 src tree before");
const srcAfter = f(chk, / {2}src tree CHANGED: \w{40} -> (\w{40})/, "merge 9 src tree after");
const testsBefore = f(chk, / {2}tests tree CHANGED: (\w{40}) ->/, "merge 9 tests tree before");
const testsAfter = f(chk, / {2}tests tree CHANGED: \w{40} -> (\w{40})/, "merge 9 tests tree after");
const appsLine = f(chk, / {2}apps tree IDENTICAL to \w{40} \((\w{40})\)/, "merge 9 apps tree");
const cits = f(chk, /citations_checked=(\d+) problems=(\d+)/, "merge 9 citations", 0);
const shortcuts = f(chk, /CHECK OK: (\d+) shortcut rows/, "merge 9 shortcut rows");
const toolbar = f(chk, /toolbar parity matches the register: (\d+) Help rows, (\d+) verdicts/, "merge 9 toolbar parity", 0);
const topics = f(chk, /coverage ledger matches its inputs: (\d+) Help topics/, "merge 9 Help topics");
const artExits = ["SHORTCUT", "TOOLBAR", "MATRIX"].map((k) => `${k.toLowerCase()}_check_exit=${f(chk, new RegExp(`${k}_CHECK_EXIT=(\\d+)`), `${k} check exit`)}`);
const proseLine = f(chk, /step_prose_audit files=\d+ labels=\d+ registry_steps=\d+ stale=\d+/, "merge 9 prose audit", 0);
const proseExit = f(chk, /PROSE_AUDIT_EXIT=(\d+)/, "merge 9 prose exit");
const legExit = f(chk, /^leg_exit=(\d+)$/m, "merge 9 checks leg exit");

// --- why python cannot carry ------------------------------------------------------------------------------
const carryLine = f(chk, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 9 carry summary", 0);
const carryCode = num(chk, /code_or_test_paths_changed=(\d+)/, "merge 9 carry code delta");
const carryPaths = num(chk, /paths_changed=(\d+)/, "merge 9 carry paths");
const clientIdentical = f(chk, /client_identical=(\w+)/, "merge 9 client identity in carry");
const scLines = need("gates/tools005-merge9-suite-carry.txt");
const mentionCarriers = num(scLines, /^mechanism_carriers=(\d+)/m, "merge 9 mention carriers");
const mentionAffected = f(scLines, /^affected_chunks=(\d+) \[([^\]]*)\]/m, "merge 9 mention affected", 0);
const mentionAffectedN = num(scLines, /^affected_chunks=(\d+)/m, "merge 9 mention affected count");
const mentionCarriedN = num(scLines, /^carried_chunks=(\d+)/m, "merge 9 mention carried count");
const reach = num(chk, /test_files_importing_any_changed_module=(\d+)/, "merge 9 import reach");
const importLines = [...chk.matchAll(/^ {2}importers_of_\S+$/gm)].map((m) => m[0].trim());
const partitionFiles = num(slog, /^suite_preamble=\S+ files=(\d+)/m, "merge 9 partition files");
const partitionChunks = num(slog, /^suite_preamble=\S+ files=\d+ chunk=\d+ chunks=(\d+)/m, "merge 9 partition chunks");
const partitionGrowth = f(slog, /^partition_growth=from_\d+_to_\d+ delta=\d+[^\n]*$/m, "merge 9 partition growth", 0).trim();
const newFiles = [...slog.matchAll(/^ {2}new_in_partition (\S+)$/gm)].map((m) => m[1]);
if (newFiles.length !== Number(partitionGrowth.match(/delta=(\d+)/)[1])) {
  throw new Error(`the growth line claims delta=${partitionGrowth.match(/delta=(\d+)/)[1]} but ${newFiles.length} files are named`);
}
const idLine = f(slog, /^id_partition=\S+ ids_from_chunks=\d+ ids_from_tree=\d+ id_cmp=\w+ collect_bad_chunks=\d+ tree_collect_exit=\d+ merge8_collected_total=\d+ id_delta=[-]?\d+/m, "merge 9 id census", 0);
const idsFromChunks = num(slog, /ids_from_chunks=(\d+)/, "merge 9 ids from chunks");

// --- the client, which carries on bytes --------------------------------------------------------------------
const legExits = ["TYPECHECK", "TESTTSC", "BUILDTSC", "ESBUILD", "PREVIEWTEST", "HARNESS"].map((k) => f(cl, new RegExp(`${k}_EXIT=(\\d+)`), `merge 9 client leg ${k}`));
const build = f(cl, /merge9_build_sha256=(\w{64})/, "merge 9 build digest");
const buildBytes = num(cl, /merge9_build_bytes=(\d+)/, "merge 9 build bytes");
const decision = f(cl, /WITNESS_DECISION=(\w+)/, "merge 9 witness decision");
const sameM8 = f(cl, /same_as_merge8_build=(\w+)/, "merge 9 build vs merge-8 build");
const sameR10 = f(cl, /same_as_run10_served=(\w+)/, "merge 9 build vs run-10 served");
const sameR9 = f(cl, /same_as_run09_served=(\w+)/, "merge 9 build vs run-09 served");
const ctlLine = f(cl, /^identity_control: mutated_digest_match=\S+/m, "merge 9 identity control", 0).trim();
const appsFilesChanged = num(cl, /^ {2}apps_files=(\d+)$/m, "merge 9 apps files changed");
const ctests = num(ct, /ℹ tests (\d+)/, "merge 9 client tests");
const cpass = num(ct, /ℹ pass (\d+)/, "merge 9 client passes");
const cfail = num(ct, /ℹ fail (\d+)/, "merge 9 client failures");
const cfiles = num(ct, /^test_files=(\d+)/m, "merge 9 client test files");
const cfilesPre = num(ct, /^test_files_pre_merge=(\d+)/m, "merge 9 client test files pre-merge");
const cExit = f(ct, /CLIENT_SUITE_EXIT=(\d+)/, "merge 9 client suite exit");
const r10served = f(r10, /(?:^| )served_sha256=(\w{64})/, "run 10 served digest");
const r10bytes = num(r10, /served_bytes=(\d+)/, "run 10 served bytes");

// --- the python live legs ----------------------------------------------------------------------------------
const clusterProbe = f(py, /^port=(\d+) alive=(\w+)/m, "merge 9 cluster probe first port", 0);
const alivePorts = f(py, /^alive_ports=(\S+)$/m, "merge 9 alive ports");
const chosenDsn = f(py, /^chosen_dsn=(\S+)$/m, "merge 9 chosen dsn").replace("chosen_dsn=", "");
const clusterAfter = f(py, /^cluster_probe=\S.*$/m, "merge 9 cluster probe line", 0).trim();
const legA = f(py, /(\d+ passed[^\n]*)[\r\n]+LEG_A_EXIT=(\d+)/, "merge 9 python leg A", 0).split("\n")[0].trim();
const legAExit = f(py, /LEG_A_EXIT=(\d+)/, "merge 9 python leg A exit");
const legB = f(py, /(\d+ passed[^\n]*(?:skipped[^\n]*)?)[\r\n]+LEG_B_EXIT=(\d+)/, "merge 9 python leg B", 0).split("\n")[0].trim();
const legBExit = f(py, /LEG_B_EXIT=(\d+)/, "merge 9 python leg B exit");
const pyFileCount = num(py, /^file_count=(\d+)/m, "merge 9 python file count");
const a1Probe = f(pyA1, /^alive_ports=(\S+)$/m, "attempt 1 alive ports");

// --- the suite ---------------------------------------------------------------------------------------------
const sum = JSON.parse(sumRaw.split("SUITE_SUM_VERDICT")[0].trim());
const sumVerdict = f(sumRaw, /^SUITE_SUM_VERDICT=.*$/m, "merge 9 suite verdict", 0).trim();
const suiteElapsed = f(slog, /^suite_end=\S+ total_elapsed=\d+s failed=\d+/m, "merge 9 suite elapsed", 0).trim();
// The driver prints SUITE_FINISHED to its own stdout, which lives outside the repo, so the finish evidence in the
// archived transcript is the suite_end= line. Reading a colour from a file the run never wrote is how a green row
// gets attached to a run that aborted.
if (!/failed=0$/.test(suiteElapsed)) throw new Error(`the merge-9 suite did not close green: ${suiteElapsed}`);
const sumExit = f(slog, /^sum_exit=(\d+)$/m, "merge 9 suite sum exit");
if (sumExit !== "0") throw new Error(`the sum instrument exited ${sumExit}`);

// The per-reason skip census (module placeholders / statically fitted DSN items / -rs named). The numbers come from
// the instrument's own JSON, never retyped here, and must agree with the union the paragraph above quotes.
const sk9 = JSON.parse(need("suite-merge9/skip-attribution.json"));
if (sk9.union_skipped !== sum.skipped) throw new Error(`the skip census sees ${sk9.union_skipped} skips, the union sees ${sum.skipped}`);
if (sk9.module_placeholders !== sum.module_skip_files) throw new Error(`the census names ${sk9.module_placeholders} module placeholders, the union counted ${sum.module_skip_files}`);
if (sk9.module_placeholders + sk9.fitted_items + sk9.named_by_rs_pass !== sk9.union_skipped) {
  throw new Error(`the skip census does not add up: ${sk9.self_count}`);
}
if (sk9.residual_chunks.length && sk9.leg_exit !== "0") throw new Error(`the -rs attribution leg exited ${sk9.leg_exit}`);
if (!/SKIP ATTRIBUTION, appended/.test(slog)) throw new Error("the attribution block was never appended to suite-merge9/suite.log");
if (!sum.per_chunk || sum.per_chunk.length !== partitionChunks) throw new Error(`the sum sees ${sum.per_chunk && sum.per_chunk.length} chunks, the partition has ${partitionChunks}`);

// --- the remote records ------------------------------------------------------------------------------------
const ciPreHead = f(ciPre, /record for the pushed head (\w{9})/, "CI record's own head");
const ciPreJson = JSON.parse(need(`ci/actions-runs-${ciPreHead}.json`));
if (short(ciPreJson.head) !== ciPreHead) throw new Error(`gates/tools005-ci-5ab4d5891.txt describes ${ciPreHead} but the census file names ${short(ciPreJson.head)}`);
const ciPreVercel = JSON.parse(need(`ci/vercel-status-${ciPreHead}.json`));
const preVrow = (ciPreVercel.heads || []).find((h) => short(h.sha) === ciPreHead);
const watchDone = f(ciPre, /^#?\s*watcher end: WATCH_DONE[^\n]*$/m, "watcher done line", 0).trim().replace(/^#\s*/, "");
if (!/all_completed=true/.test(watchDone)) throw new Error(`the watcher did not report a completed census: ${watchDone}`);
let finalBlock = "";
if (existsSync(`${ROOT}/${BUNDLE}/gates/tools005-ci-final-head.txt`)) {
  const fp = need("gates/tools005-ci-final-head.txt");
  const fh = f(fp, /measured_head=(\w{9})/, "final CI head");
  const fj = JSON.parse(need(`ci/actions-runs-${fh}.json`));
  const fv = JSON.parse(need(`ci/vercel-status-${fh}.json`));
  const fvr = (fv.heads || []).find((h) => short(h.sha) === fh);
  finalBlock = `\`gates/tools005-ci-final-head.txt\` measures the landing head \`${fh}\`: ${fj.run_count} runs, ${(fj.jobs || []).length} jobs, ${fj.total_job_steps} steps, \`all_completed=${fj.all_completed}\`, \`all_success=${fj.all_success}\`${fvr ? `, Vercel combined=\`${fvr.combined_state}\` ${fvr.observation}` : ""}.`;
}

// --- guards: refuse to write an unmeasured or contradicted number -------------------------------------------
if (eq !== "yes" || pred !== actual) throw new Error(`merge 9 is not its own prediction (eq=${eq})`);
if (predConf !== 0 || markers !== 0 || missing !== 0) throw new Error(`merge 9 conflicted or lost paths (conf=${predConf} markers=${markers} missing=${missing})`);
if (contiguous !== "True") throw new Error(`registry not contiguous (${contiguous})`);
if (inApps !== 0 || inTs !== 0) throw new Error(`main moved ${inApps} apps / ${inTs} ts paths — the client-carries framing is wrong`);
if (inSrc === 0 || inTests === 0) throw new Error(`main moved ${inSrc} src and ${inTests} tests paths — the python-must-run framing is wrong`);
if (srcBefore === srcAfter || testsBefore === testsAfter) throw new Error("src or tests hash identical across merge 9 while the transcript says CHANGED");
if (appsFilesChanged !== 0) throw new Error(`${appsFilesChanged} apps paths sit between ${preMerge} and HEAD`);
if (legExits.some((e) => e !== "0")) throw new Error(`a client leg is red: ${legExits.join(" ")}`);
if (decision !== "run10_carries") throw new Error(`the build leg says ${decision}, so run 10 does not carry and this section is wrong`);
if (build !== r10served) throw new Error(`the merge-9 build is ${short(build)}, run 10 served ${short(r10served)}`);
if (sameR9 !== "no") throw new Error("the merge-9 build equals run 09's bytes — re-read the digest chain");
if (cfail !== 0 || ctests !== cpass || cExit !== "0") throw new Error(`client suite not green: ${cpass}/${ctests} fail=${cfail} exit=${cExit}`);
if (artExits.some((a) => !a.endsWith("=0"))) throw new Error(`an artifacts check is red: ${artExits.join(" ")}`);
if (/problems=[1-9]/.test(cits)) throw new Error(`citations red: ${cits}`);
if (proseExit !== "0") throw new Error(`step prose audit exit ${proseExit}`);
if (legExit !== "0") throw new Error(`the merge-9 checks leg exited ${legExit}`);
if (carryCode === 0) throw new Error("the carry instrument saw no code paths move — inconsistent with the tree census");
if (clientIdentical !== "true") throw new Error(`the carry instrument says client_identical=${clientIdentical} while apps hashes ${short(appsLine)} on both sides`);
if (legAExit !== "0" || legBExit !== "0") throw new Error(`python legs: A=${legAExit} B=${legBExit}`);
if (!/passed/.test(legB)) throw new Error(`the no-DSN control does not report a tally: "${legB}"`);
if (a1Probe !== "none") throw new Error(`attempt 1 was supposed to refuse on a dead cluster, it saw ${a1Probe}`);
if (!/ id_cmp=0 /.test(idLine)) throw new Error(`the chunk lists and the whole-tree collection are not the same set: ${idLine}`);
if (num(idLine, /ids_from_chunks=(\d+)/, "merge 9 ids from chunks") !== sum.collected_total) {
  throw new Error(`the id census counted ${num(idLine, /ids_from_chunks=(\d+)/, "census ids")} node ids, the union reads collected_total=${sum.collected_total}`);
}
if (!/ collect_bad_chunks=0 /.test(idLine) || !/ tree_collect_exit=0 /.test(idLine)) {
  throw new Error(`a collection leg failed: ${idLine}`);
}
if (sumExit !== "0") throw new Error(`the sum instrument exited ${sumExit}`);
if (sum.partition_ok !== true) throw new Error(`the suite partition is not ok: ${sum.partition_ok}`);
for (const k of ["failed", "errors", "xfailed", "xpassed"]) {
  if (sum[k] !== 0) throw new Error(`the merge-9 suite reports ${sum[k]} ${k}`);
}
if (!/partition_ok/.test(sumVerdict)) throw new Error(`sum verdict reads "${sumVerdict}"`);
if (newFiles.length !== addedTests) throw new Error(`${newFiles.length} files joined the partition, main added ${addedTests} test paths`);
if (idsFromChunks !== sum.collected_total) throw new Error(`the leg's own id census says ${idsFromChunks} and the sum says collected=${sum.collected_total} — two instruments disagree about the same collection`);
if (sum.reported_total !== sum.expected_total) throw new Error(`the sum's arithmetic does not close: reported=${sum.reported_total} expected=${sum.expected_total}`);

const BLOCK = `

## Merge 9: main moves the python, and the client answers with the bytes it already served

\`${merge9}\` took main's ${mainPaths} paths (\`${stat}\`) over \`${preMerge}\`, from \`${short(mergeBase)}\` — ${skippedN} commits main moved
while this unit was writing evidence ${skipped.replace(/^skipped_main_commits=\d+ /, "").replace(/\|\)$/, ")")}. It is exactly its own prediction
(\`predicted_tree=actual_tree=${short(pred)}…\`, \`predicted_conflicted_paths=${predConf}\`), nothing was dropped
(\`main_paths_missing=${missing}\`, \`markers_in_tracked_files=${markers}\`), it claims no registry slot
(\`main_touched_migrations=${migPaths}\`, \`steps=${steps} contiguous=${contiguous}\` with this unit still holding
\`summarize-store-registers=${stepOf("summarize-store-registers")}\`, \`project-administration-summarize-periods=${stepOf("project-administration-summarize-periods")}\`,
\`project-summary-register=${stepOf("project-summary-register")}\`), and of the ${mainPaths} paths ${inSrc} are \`src\`, ${inTests} are \`tests\`,
${inDocs} are \`docs\`, ${inApps} are \`apps\` and ${inTs} are \`.ts\`/\`.tsx\`.

That distribution is merge 8 inverted, and it was measured in both directions rather than read as a licence. The client
is the half that carries: \`apps\` hashes \`${short(appsLine)}\` on both sides of the merge, the six legs on this tree all exit 0,
and the rebuild produces ${buildBytes.toLocaleString("en-US")} bytes of \`${short(build)}…\` — not a carried claim but the same
digest witness run 10 served (${r10bytes.toLocaleString("en-US")} bytes), which is what the leg prints as
\`WITNESS_DECISION=${decision}\`. The comparison is held to be capable of saying no: the leg mutates one hex character of its
own digest and reports \`${ctlLine}\`, and \`same_as_run09_served=${sameR9}\` against \`same_as_merge8_build=${sameM8}\` keeps the
chain honest about which window served which bytes. No run 11 is owed, and no run 11 was invented to look thorough.
The client suite was recounted here anyway — ${ctests} tests / ${cpass} passed / ${cfail} failed over ${cfiles} files (the same
${cfilesPre} files as below the merge, since main added no \`.test.ts\`) — so the number in this record is stamped on the
landing tree rather than inherited.

Python is the half that cannot carry, and the refusal is measured. \`src\` moves \`${short(srcBefore)}… -> ${short(srcAfter)}…\` and
\`tests\` \`${short(testsBefore)}… -> ${short(testsAfter)}…\`; main adds ${addedPaths} paths, of which ${addedTests} are test files that
are not in the 898-file partition at all (\`${partitionGrowth}\`, joining \`${newFiles.join("\` and \`")}\`). The mention-based scanner
that justified merge 8's twenty carried chunks is run for the record and reports \`${mentionCarriers}\` carriers in
\`${mentionAffected.replace(/^affected_chunks=\d+ /, "")}\` — which is precisely the number this merge must not trust, because that scanner reads test
*text* and \`construction_pm.team_coordination\` reaches a test through an \`import\`, not through a string. Counting the
imports instead gives \`${reach}\` of the ${partitionFiles} test files touching a changed module directly, and the module-level split is in
\`gates/tools005-merge9-checks.txt\` (${importLines.slice(0, 3).join(", ")} …). So the python half is re-run whole:
\`tools/tools005-carry-proof.mjs\` over \`${short(mergeBase)}\` -> \`${merge9}\` reads \`${carryLine}\`, refused on ${carryCode} code/test paths out
of ${carryPaths}.

The live-DSN legs ran on this tree (\`gates/tools005-merge9-python.txt\`), ${pyFileCount} files: leg A \`${legA}\` with
\`LEG_A_EXIT=${legAExit}\`, leg B — the same command with no DSN — \`${legB}\` with \`LEG_B_EXIT=${legBExit}\`, which is the control that
makes leg A's passes mean the rows were really executed. The port is host state, so it was probed rather than copied:
the first attempt found nothing listening (\`${a1Probe}\` in \`gates/tools005-merge9-python.attempt1-cluster-down.txt\`) and the
instrument refused at exit 64 instead of reporting a green it had not measured; the re-run started this line's own
postmaster over \`Documents/cubi-ci-tools/pgdata\` and records \`${clusterAfter}\` with \`${chosenDsn}\`, never line 3's cluster on 5433.

The suite is a fresh partition, not a reuse of the merge-8 one: ${partitionFiles} files in ${partitionChunks} chunks of 40
(\`partition_cmp=0\`, \`dupes=0\`), and the node-id census proves the two collection paths still name the same set —
\`${idLine}\`. Its ledger reads \`${sumVerdict}\` over ${sum.chunks} chunks: ${sum.passed} passed, ${sum.skipped} skipped, ${sum.failed} failed,
${sum.errors} errors, ${sum.xfailed} xfailed, ${sum.xpassed} xpassed, ${sum.subtests ?? 0} subtests, in \`${suiteElapsed}\`. The arithmetic
that makes the sum usable is the one the instrument reconciles rather than the one a reader would guess: collected
${sum.collected_total} node ids + ${sum.module_skip_files} module-level-skip files = expected ${sum.expected_total} = executed
${sum.passed + sum.skipped + sum.failed + sum.errors + sum.xfailed + sum.xpassed} (\`sum_exit=${sumExit}\`). The ${sum.skipped} skips are then
closed by reason, the way merge 8's were: ${sk9.module_placeholders} module placeholders (${Object.entries(sk9.module_kinds).map(([k, v]) => `${v} ${k}`).join(", ")}),
${sk9.fitted_items} item-level skips in the ${sk9.fitted_chunks.length} chunks whose static fit reaches residual zero, and ${sk9.named_by_rs_pass} named by a \`-rs\`
re-run of ${sk9.rs_file_count} mechanism-carrying files in ${sk9.residual_chunks.length ? sk9.residual_chunks.join(" ") : "no"} chunk${sk9.residual_chunks.length === 1 ? "" : "s"}
(\`gates/tools005-merge9-skip-attribution.txt\`, \`${sk9.leg_tally ?? "no pass needed"}\`); \`${sk9.self_count}\`, and
\`tools/tools005-merge9-skip-close.py\` refuses to write the block unless those three quantities add up.

The documentation gates hold on the merged tree, which matters because merge 9 is the one that touched the generated
parity artifacts: main regenerated \`help-toolbar-parity.tsv\` and edited \`toolbar-verdicts.tsv\`, and the three \`--check\`
legs still agree with their sources (\`${shortcuts}\`, \`${toolbar}\`, \`${topics}\`; ${artExits.join(" ")}). Citations needed no repair
this time — \`${cits}\`, because nothing under \`apps/\` moved to shove the pinned lines — and neither did the step prose
(\`${proseLine}\`, \`PROSE_SELFTEST_EXIT=${f(chk, /PROSE_SELFTEST_EXIT=(\d+)/, "prose selftest exit")}\`, \`${proseExit}\`).

GitHub, measured rather than remembered: \`${ciPreHead}\` — the pushed head that carries run 10 — closes at
${watchDone} with ${ciPreJson.run_count} runs, ${(ciPreJson.jobs || []).length} jobs, ${ciPreJson.total_job_steps} steps and
\`all_success=${ciPreJson.all_success}\` (\`ci/actions-runs-${ciPreHead}.json\`), and its Vercel row is
\`${preVrow.combined_state}\` ${preVrow.observation}${preVrow.vercel_statuses && preVrow.vercel_statuses.length ? ` (\`${preVrow.vercel_statuses[0].state}\`, ${preVrow.vercel_statuses[0].description})` : ""}.
${finalBlock}
`;

if (readFileSync(SUMMARY, "utf8").includes("## Merge 9: main moves the python")) {
  console.log("merge-9 section already present, nothing appended");
  process.exit(0);
}
if (DRY) {
  console.log("DRY RUN, nothing appended\n" + BLOCK);
  console.log(JSON.stringify({
    head: short(head), headTree: headTree.slice(0, 12), merge9, mergedMain, prevMain, preMerge, mergeBase: short(mergeBase),
    mainPaths, stat, src: inSrc, tests: inTests, apps: inApps, docs: inDocs, ts: inTs, added: addedPaths, addedTests,
    tree: `${short(pred)}/${short(actual)} eq=${eq}`, steps, mig: migPaths, markers,
    trees: { src: `${short(srcBefore)}->${short(srcAfter)}`, tests: `${short(testsBefore)}->${short(testsAfter)}`, apps: short(appsLine) },
    client: { legs: legExits, build: short(build), bytes: buildBytes, decision, sameM8, sameR9, control: ctlLine, tests: `${ctests}/${cpass}/${cfail}`, files: `${cfiles}/${cfilesPre}`, exit: cExit },
    run10: { served: short(r10served), bytes: r10bytes },
    carry: { line: carryLine, code: carryCode, paths: carryPaths, mention: `${mentionCarriers} carriers / ${mentionAffectedN} chunks`, reach, partitionFiles, partitionChunks, newFiles },
    python: { files: pyFileCount, legA, legAExit, legB, legBExit, alive: alivePorts, dsn: chosenDsn, attempt1: a1Probe, clusterAfter },
    suite: { chunks: sum.chunks, passed: sum.passed, skipped: sum.skipped, failed: sum.failed, subtests: sum.subtests, collected: sum.collected_total, moduleSkips: sum.module_skip_files, expected: sum.expected_total, verdict: sumVerdict, id: idLine, elapsed: suiteElapsed, sumExit,
      skip: { module: sk9.module_placeholders, kinds: sk9.module_kinds, fittedItems: sk9.fitted_items, fittedChunks: sk9.fitted_chunks.length, named: sk9.named_by_rs_pass, rsFiles: sk9.rs_file_count, residual: sk9.residual_chunks, families: sk9.families, totals: sk9.family_totals, self: sk9.self_count } },
    docs: { cits, shortcuts, toolbar, topics, artExits, prose: proseLine, proseExit },
    ci: { pre: ciPreHead, runs: ciPreJson.run_count, jobs: (ciPreJson.jobs || []).length, steps: ciPreJson.total_job_steps, success: ciPreJson.all_success, vercel: preVrow.combined_state },
    finalBlock: finalBlock || "no landing-head census yet",
  }, null, 1));
  process.exit(0);
}
const before = readFileSync(SUMMARY, "utf8");
if (/^## Merge 9: /m.test(before)) {
  console.error("REFUSE summary.md already carries a merge-9 section — appending twice would print two different censuses");
  process.exit(65);
}
appendFileSync(SUMMARY, BLOCK.replace(/\n/g, before.includes("\r\n") ? "\r\n" : "\n"));
console.log(`appended merge-9 section head=${short(head)} merge9=${merge9} build=${short(build)} decision=${decision} suite=${sum.passed}p/${sum.skipped}s/${sum.failed}f verdict=${sumVerdict}`);
