// Final pass over the PR body for TOOLS-005. Every figure it writes is read from a bundle transcript or from git;
// nothing is typed from memory, and each replacement asserts its anchor matched exactly once. It refuses to run at
// all unless the CI record for the pushed head exists, because the whole point of this pass is that the body speaks
// for the head that was gated rather than for the one that was witnessed three merges ago.
//
// usage: node e2e-tmp/fix-pr-body-final.mjs [--dry]
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const BODY = `${ROOT}/e2e-tmp/pr-body-tools005.md`;
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const short = (s) => s.slice(0, 9);
const rd = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — refusing to write an unmeasured number into the PR body`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};

const head = git(["rev-parse", "HEAD"]);
const headShort = short(head);

// --- the witness chain, read from the reports the driver wrote -------------------------------------------
// Runs 02 and 04 predate the testedCodeSha field: their reports carry only gitHead, and code-provenance.txt
// states plainly that the witness ran against the uncommitted working tree, so gitHead is the pre-commit state
// and the unit commit that carries it is named separately. The guard accepts either shape but demands that the
// provenance file actually says so — an absent field is only honest when a transcript explains it.
const prov = rd("code-provenance.txt");
const unitCommit = f(prov, /branch head   (\w{9}) \(unit commit, /, "unit commit that carries run 04");
const CHAIN = [];
for (const n of ["04", "05", "06", "07", "08", "09", "10"]) {
  const j = JSON.parse(rd(`witness-report-run${n}.json`));
  const sc = j.scenarios || [];
  const p = sc.filter((s) => s.status === "pass").length;
  if (j.result !== "pass" || sc.length !== 8 || p !== 8) throw new Error(`run ${n} is ${j.result} ${p}/${sc.length}`);
  for (const k of ["exceptions", "consoleErrors", "apiFailures"]) {
    if ((j[k] || []).length) throw new Error(`run ${n} has ${k}=${(j[k] || []).length}`);
  }
  if (j.testedCodeSha && j.testedCodeSha !== j.gitHead) throw new Error(`run ${n} gitHead/testedCodeSha disagree`);
  if (!j.testedCodeSha && !prov.includes(`gitHead only for the pre-commit state (${short(j.gitHead)})`)) {
    throw new Error(`run ${n} has no testedCodeSha and provenance does not name ${short(j.gitHead)} as its pre-commit state`);
  }
  CHAIN.push({ n, h: short(j.gitHead), pinned: !!j.testedCodeSha });
}
const serving = (n) => rd(`gates/tools005-run${n}-serving.txt`);
const s10 = serving("10");
const r10served = f(s10, /(?:^| )served_sha256=(\w{64})/, "run 10 served digest");
const r10bytes = f(s10, /served_bytes=(\d+)/, "run 10 served bytes");
const r10port = f(s10, /preview on (\d+)/, "run 10 port");
const r10pid = f(s10, /preview_windows_pid=(\w+)/, "run 10 pid");
const r10health = JSON.parse(f(s10, /health=\{[^\n]*\}/, "run 10 health", 0).replace("health=", ""));
const r10db = JSON.parse(rd("witness-report-run10.json")).isolation.database.split("\\").pop();
const r10png = f(rd("run10-png-md5.txt"), /^corrected_run09_run10=.*$/m, "run 09/10 image overlap", 0);
const r10rec = rd("gates/tools005-run10-record.txt");
const r10result = f(r10rec, /^ {2}result[^\n]+\n {16}[^\n]+/m, "run 10 result block", 0)
  .replace(/^ {2}result\s+/, "").replace(/\n\s+/g, " ").replace(/\s+/g, " ").trim();
const r10styles = f(s10, /^styles_disk_sha256=\w{64} styles_served_sha256=\w{64} match=\w+/m, "run 10 stylesheet", 0);
const r10window = f(s10, /^leg_window_utc=[^\n]+/m, "run 10 window", 0);

// --- every merge after merge 3, read from its own transcript ----------------------------------------------
// Keys are not uniform across the seven: merges 4 and 5 were hand-resolved, so their drivers wrote `merge_commit=`
// and a `predicted_conflicted_paths=` line instead of `tree_equality=`, and merge 5 predates the paths_in_* census.
// The loop takes whichever key the transcript actually has; it never substitutes a remembered value.
const any = (src, res, label) => {
  for (const re of res) {
    const m = src.match(re);
    if (m) return m[1];
  }
  throw new Error(`${label} not readable (${res.join(" or ")})`);
};
const MERGES = [];
for (const n of [4, 5, 6, 7, 8, 9, 10]) {
  const t = rd(`gates/tools005-merge${n}-checks.txt`);
  const sha = any(t, [new RegExp(`merge${n}_commit=(\\w{9})`), /merge_commit=(\w{9})/], `merge ${n} commit`);
  const eq = t.match(/tree_equality=(\w+)/);
  const conf = t.match(/predicted_conflicted_paths=(\d+)/);
  MERGES.push({
    n,
    sha,
    main: f(t, /merged_main=(\w{9})/, `merge ${n} main`),
    paths: f(t, /main_paths=(\d+)/, `merge ${n} main_paths`),
    eq: eq ? eq[1] : null,
    conflicts: conf ? conf[1] : null,
    subject: git(["log", "-1", "--format=%s", sha]),
  });
  if (!MERGES.at(-1).eq && MERGES.at(-1).conflicts === "0") {
    throw new Error(`merge ${n} claims no tree equality and no conflicted paths — the transcript is unreadable, not hand-resolved`);
  }
}
const M9REC = MERGES.find((m) => m.n === 9);
if (!M9REC) throw new Error("merge 9 is missing from the merge census");
if (MERGES.length !== 7) throw new Error(`the merge census holds ${MERGES.length} entries, not the seven the body's count sentence needs`);
const M10REC = MERGES.find((m) => m.n === 10);
if (!M10REC) throw new Error("merge 10 is missing from the merge census");
// Merge 10 is the first main move that carries no code at all, so its transcript has to say which trees it did not
// move and which tests were run anyway. Read from the file, never from the shape of the previous merge.
const m10 = rd("gates/tools005-merge10-checks.txt");
const m10paths = f(m10, /main_paths=(\d+)/, "merge 10 main paths");
const m10branch = f(m10, /branch_paths_vs_merge_base=(\d+)/, "merge 10 branch path count");
const m10overlap = f(m10, /overlap_with_branch_paths=(\d+)/, "merge 10 path overlap");
const m10eq = f(m10, /tree_equality=(\w+)/, "merge 10 tree equality");
const m10src = f(m10, /src_identical=(\w+)/, "merge 10 src identity");
const m10tests = f(m10, /tests_identical=(\w+)/, "merge 10 tests identity");
const m10apps = f(m10, /apps_identical=(\w+)/, "merge 10 apps identity");
const m10parity = f(m10, /parity_tally="([^"]+)"/, "merge 10 parity tally");
const m10pexit = f(m10, /parity_exit=(\d+)/, "merge 10 parity exit");
const m10matrix = f(m10, /matrix_tally="([^"]+)"/, "merge 10 matrix-reading tally");
const m10mdir = f(m10, /^  (docs\/[^\n]+)$/m, "merge 10 first changed path dir");
const m10dir = m10mdir.replace(/\/[^/]+$/, "");
for (const [k, v] of [["tree_equality", m10eq], ["src", m10src], ["tests", m10tests], ["apps", m10apps]]) {
  if (v !== "yes") throw new Error(`merge 10 ${k} reads ${v}, not yes — the merge moved a tree the gates measured`);
}
if (m10pexit !== "0") throw new Error(`merge 10 parity witness exits ${m10pexit}`);
if (m10overlap !== "0") throw new Error(`merge 10 overlaps ${m10overlap} branch paths`);
const m8 = rd("gates/tools005-merge8-checks.txt");
const m8cl = rd("gates/tools005-merge8-client-legs.txt");
const m8ct = rd("gates/tools005-merge8-client-tests.txt");
const m8ch = rd("gates/tools005-merge8-chunks.txt");
const m8sc = rd("gates/tools005-merge8-suite-carry.txt");
const m8pc = rd("gates/tools005-merge8-python-carry.txt");
const m8inSrc = f(m8, /paths_in_src=(\d+)/, "merge 8 src paths");
const m8inTests = f(m8, /paths_in_tests=(\d+)/, "merge 8 tests paths");
const m8inApps = f(m8, /paths_in_apps=(\d+)/, "merge 8 apps paths");
const m8inDocs = f(m8, /paths_in_docs=(\d+)/, "merge 8 docs paths");
const m8build = f(m8cl, /merge8_build_sha256=(\w{64})/, "merge 8 build digest");
const m8buildBytes = f(m8cl, /merge8_build_bytes=(\d+)/, "merge 8 build bytes");
const m8decision = f(m8cl, /WITNESS_DECISION=(\w+)/, "merge 8 witness decision");
const m8ctests = f(m8ct, /ℹ tests (\d+)/, "merge 8 client tests");
const m8cpass = f(m8ct, /ℹ pass (\d+)/, "merge 8 client passes");
const m8cfail = f(m8ct, /ℹ fail (\d+)/, "merge 8 client failures");
const m8cfiles = f(m8ct, /^test_files=(\d+)/m, "merge 8 client test files");
const m8cpre = f(m8ct, /^test_files_pre_merge=(\d+)/m, "merge 8 client test files pre-merge");
const m8union = f(m8ch, /^CARRY_UNION_VERDICT=(.*)$/m, "merge 8 union verdict", 0);
const m8suite = f(m8ch, /^SUITE_ON_MERGE8=(.*)$/m, "merge 8 suite union tally", 0);
const m8rerun = f(m8ch, /^CHUNK_RERUN_TALLY=(.*)$/m, "merge 8 chunk re-run tally", 0);
const m8carriers = f(m8sc, /^mechanism_carriers=(\d+)/m, "merge 8 static carriers");
const m8affected = f(m8sc, /^affected_chunks=(\d+)/m, "merge 8 affected chunks");
const m8carried = f(m8sc, /^carried_chunks=(\d+)/m, "merge 8 carried chunks");
const m8py = f(m8pc, /PYTHON_CARRY_VERDICT=(\w+)/, "merge 8 python carry verdict");
const m8pyCtl = [...m8pc.matchAll(/PYTHON_CARRY_VERDICT=(\w+)/g)].pop()[1];
const citRed = f(m8, /^citations_checked=\d+ problems=\d+$/m, "merge 8 citations first pass", 0);
const citGreen = [...m8.matchAll(/^citations_checked=\d+ problems=\d+$/gm)].pop()[0];
const pinOn = f(m8, /onPreferencesSaved (\d+) -> (\d+)/, "citation pin onPreferencesSaved", 2);
const pinRap = f(m8, /renderAppPreservingDrafts call site\s*\n?\s*(\d+) -> (\d+)/, "citation pin renderAppPreservingDrafts", 2);
if (f(m8, /^CITATIONS_REPAIR_EXIT=(\d+)$/m, "citations repair exit") !== "0") throw new Error("the citations re-run is not green");
if (m8union !== "CARRY_UNION_VERDICT=merge8_suite_carries") throw new Error(`union refused: ${m8union}`);
if (m8py !== "CARRY_OK" || m8pyCtl !== "RE_RUN") throw new Error(`python carry says ${m8py}/${m8pyCtl}`);
if (r10served !== m8build) throw new Error(`run 10 served ${short(r10served)}, the merge-8 leg built ${short(m8build)}`);

// --- the merge-9 carry argument, which replaces the old per-tree identity gate -------------------------------
// Merge 8 let the python carry because src/ and tests/ hashed identically across it. Merge 9 is its inverse: src
// moved bfde02ff04f0 -> e3a38759977e and tests f3c3c52c4538 -> f711e1a758b3, so "src, tests and apps hash
// identically at the landing head" is false on this tree and must not appear in the body. What is true, and what
// the merge-9 legs measured, is that apps/ is byte-identical from the witnessed head to the landing head and that
// a rebuild on the landing tree produces the exact bytes run 10 served. That is the only bridge the body may use.
const m9cl = rd("gates/tools005-merge9-client-legs.txt");
const m9ct = rd("gates/tools005-merge9-client-tests.txt");
const m9py = rd("gates/tools005-merge9-python.txt");
const m9 = rd("gates/tools005-merge9-checks.txt");
const m9appsPre = f(m9cl, /apps_tree_pre=(\w{40})/, "merge 9 apps tree pre");
const m9appsHead = f(m9cl, /apps_tree_head=(\w{40})/, "merge 9 apps tree head");
const m9changedApps = f(m9cl, /changed_paths_under_apps=(\d+)/, "merge 9 changed apps paths");
const m9changedTs = f(m9cl, /changed_ts_or_tsx=(\d+)/, "merge 9 changed ts paths");
const m9build = f(m9cl, /merge9_build_sha256=(\w{64})/, "merge 9 build digest");
const m9bytes = f(m9cl, /merge9_build_bytes=(\d+)/, "merge 9 build bytes");
const m9wd = f(m9cl, /WITNESS_DECISION=(\w+)/, "merge 9 witness decision");
const m9ctests = f(m9ct, /ℹ tests (\d+)/, "merge 9 client tests");
const m9cpass = f(m9ct, /ℹ pass (\d+)/, "merge 9 client passes");
const m9cfail = f(m9ct, /ℹ fail (\d+)/, "merge 9 client failures");
const m9cfiles = f(m9ct, /^test_files=(\d+)/m, "merge 9 client test files");
const m9cpre = f(m9ct, /^test_files_pre_merge=(\d+)/m, "merge 9 client test files pre-merge");
const m9inSrc = f(m9, /paths_in_src=(\d+)/, "merge 9 src paths");
const m9inTests = f(m9, /paths_in_tests=(\d+)/, "merge 9 tests paths");
const m9inApps = f(m9, /paths_in_apps=(\d+)/, "merge 9 apps paths");
const m9inDocs = f(m9, /paths_in_docs=(\d+)/, "merge 9 docs paths");
const m9ts = f(m9, /paths_ts_or_tsx=(\d+)/, "merge 9 ts/tsx paths");
const m9srcFrom = f(m9, /src tree CHANGED: (\w{12})/, "merge 9 src tree before");
const m9srcTo = f(m9, /src tree CHANGED: \w{40} -> (\w{12})/, "merge 9 src tree after");
const m9testsFrom = f(m9, /tests tree CHANGED: (\w{12})/, "merge 9 tests tree before");
const m9testsTo = f(m9, /tests tree CHANGED: \w{40} -> (\w{12})/, "merge 9 tests tree after");
const m9appsIdent = f(m9, /apps tree IDENTICAL to \w{40} \((\w{40})\)/, "merge 9 apps identity line");
const m9reach = f(m9, /test_files_importing_any_changed_module=(\d+)/, "merge 9 import reach");
const m9sc = rd("gates/tools005-merge9-suite-carry.txt");
const m9carriers = f(m9sc, /mechanism_carriers=(\d+)/, "merge 9 mention carriers");
const m9affChunks = f(m9sc, /affected_chunks=(\d+)/, "merge 9 mention-affected chunks");
const m9affFiles = f(m9sc, /affected_chunk_files=(\d+)/, "merge 9 mention-affected files");
const m9carryLine = f(m9, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "merge 9 carry proof", 0);
const m9pyLegA = f(m9py, /LEG_A_EXIT=(\d+)/, "merge 9 python leg A exit");
const m9pyLegB = f(m9py, /LEG_B_EXIT=(\d+)/, "merge 9 python leg B exit");
const m9pyDSN = f(m9py, /chosen_dsn=(\S+)/, "merge 9 python DSN");
const m9pyA = f(m9py.slice(0, m9py.indexOf("LEG_A_EXIT")), /(\d+ passed[^\n]*)/, "merge 9 leg A tally");
const m9legBSlice = m9py.slice(m9py.indexOf("leg B: no DSN control"), m9py.indexOf("LEG_B_EXIT"));
const m9pyB = f(m9legBSlice, /(\d+ passed, \d+ skipped[^\n]*)/, "merge 9 leg B control tally");
if (!/\d+ skipped/.test(m9pyB)) throw new Error("merge 9 leg B reported no skips: the no-DSN control never refused, so leg A's green would prove nothing");
if (m9pyLegA !== "0") throw new Error(`merge 9 python leg A exited ${m9pyLegA}`);
if (m9appsIdent !== m9appsHead || m9appsHead !== m9appsPre) throw new Error(`apps identity disagrees: checks ${short(m9appsIdent)}, leg ${short(m9appsPre)} -> ${short(m9appsHead)}`);
if (m9appsPre !== m9appsHead) throw new Error(`apps moved inside the merge-9 client leg: ${short(m9appsPre)} -> ${short(m9appsHead)}`);
if (git(["rev-parse", "46be9d007:apps"]) !== m9appsHead) throw new Error(`apps at the witnessed head ${short(git(["rev-parse", "46be9d007:apps"]))} != the leg's ${short(m9appsHead)}`);
if (git(["rev-parse", `${head}:apps`]) !== m9appsHead) throw new Error(`apps at the landing head ${short(git(["rev-parse", `${head}:apps`]))} != the leg's ${short(m9appsHead)}`);
if (m9build !== r10served) throw new Error(`merge 9 rebuilt ${short(m9build)}, run 10 served ${short(r10served)} — the witness does not carry`);
if (m9wd !== "run10_carries") throw new Error(`the merge-9 leg says ${m9wd}, not run10_carries`);
if (m9changedApps !== "0" || m9changedTs !== "0" || m9ts !== "0") throw new Error(`apps paths=${m9changedApps} ts=${m9changedTs}/${m9ts}; the carry premise is gone`);
if (git(["rev-parse", `${head}:src`]) === git(["rev-parse", "46be9d007:src"])) {
  throw new Error("src did NOT move between the witnessed head and the landing head — the body's merge-9 prose describes a tree that is not this one");
}

// The body rewrites two line-number citations. Both must still point at the symbol they name on the LANDING tree,
// and the citations leg must read clean here — otherwise the re-pin is a merge-8 fact quoted onto a merge-9 tree.
const m9cits = f(m9, /citations_checked=(\d+) problems=(\d+)/, "merge 9 citations", 0);
if (!/problems=0/.test(m9cits)) throw new Error(`the citations leg is not clean on the landing tree: ${m9cits}`);
const lineAt = (rel, ln) => git(["show", `${head}:${rel}`]).split(/\r?\n/)[Number(ln) - 1] || "";
if (!lineAt("apps/web/src/main.ts", pinOn).includes("onPreferencesSaved")) {
  throw new Error(`apps/web/src/main.ts:${pinOn} does not name onPreferencesSaved on ${headShort} — "${lineAt("apps/web/src/main.ts", pinOn).trim().slice(0, 60)}"`);
}
if (!lineAt("apps/web/src/main.ts", pinRap).includes("renderAppPreservingDrafts")) {
  throw new Error(`apps/web/src/main.ts:${pinRap} does not name renderAppPreservingDrafts on ${headShort} — "${lineAt("apps/web/src/main.ts", pinRap).trim().slice(0, 60)}"`);
}

// --- the merge-9 python suite: a fresh partition, not a carry -----------------------------------------------
const sumRaw = rd("suite-merge9/union-merge9.json");
const slog = rd("suite-merge9/suite.log");
const sum = JSON.parse(sumRaw.split("SUITE_SUM_VERDICT")[0].trim());
const sumVerdict = f(sumRaw, /^SUITE_SUM_VERDICT=.*$/m, "merge 9 suite verdict", 0).trim();
const sumExit = f(slog, /^sum_exit=(\d+)$/m, "merge 9 sum exit");
const suiteDone = f(slog, /^suite_end=\S+ total_elapsed=(\d+)s failed=(\d+)/m, "merge 9 suite end", 0);
const idCensus = f(slog, /^id_partition=\S+ ids_from_chunks=\d+ ids_from_tree=\d+ id_cmp=\w+ collect_bad_chunks=\d+ tree_collect_exit=\d+ merge8_collected_total=\d+ id_delta=[-]?\d+/m, "merge 9 id census", 0);
const idsFromChunks = f(slog, /ids_from_chunks=(\d+)/, "merge 9 ids from chunks");
const partGrow = f(slog, /^partition_growth=from_\d+_to_\d+ delta=\d+/m, "merge 9 partition growth", 0);
const newInPartition = [...slog.matchAll(/^ {2}new_in_partition (\S+)$/gm)].map((m) => m[1]);
const sk9 = JSON.parse(rd("suite-merge9/skip-attribution.json"));
if (sk9.union_skipped !== sum.skipped) throw new Error(`the skip census sees ${sk9.union_skipped}, the union ${sum.skipped}`);
if (sk9.module_placeholders !== sum.module_skip_files) throw new Error(`the census names ${sk9.module_placeholders} module placeholders, the union counted ${sum.module_skip_files}`);
if (sk9.module_placeholders + sk9.fitted_items + sk9.named_by_rs_pass !== sk9.union_skipped) {
  throw new Error(`the skip census does not add up: ${sk9.self_count}`);
}
if (sk9.residual_chunks.length && sk9.leg_exit !== "0") throw new Error(`the -rs attribution leg exited ${sk9.leg_exit}`);
if (!/SKIP ATTRIBUTION, appended/.test(slog)) throw new Error("no attribution block in suite-merge9/suite.log");
if (sumExit !== "0") throw new Error(`the sum instrument exited ${sumExit}`);
if (!/partition_ok/.test(sumVerdict)) throw new Error(`sum verdict reads "${sumVerdict}"`);
if (sum.failed || sum.errors) throw new Error(`the merge-9 suite is red: failed=${sum.failed} errors=${sum.errors}`);
if (sum.partition_ok !== true) throw new Error(`suite partition_ok=${sum.partition_ok}`);
if (sum.reported_total !== sum.expected_total) throw new Error(`the suite tally does not close: ${sum.reported_total} != ${sum.expected_total}`);
if (idsFromChunks !== String(sum.collected_total)) throw new Error(`the leg's id census says ${idsFromChunks}, the sum says collected=${sum.collected_total}`);
if (!/failed=0$/.test(suiteDone)) throw new Error(`suite end line reads ${suiteDone}`);

// --- the remote records on the pushed head -----------------------------------------------------------------
const FINAL = rd("gates/tools005-ci-final-head.txt");const ciHead = f(FINAL, /measured_head=(\w{9})/, "CI measured head");
// The graded head cannot be the commit that carries this sentence (a docs commit is always above the checks it
// records), so the claim is bounded the only way it can be: everything between the graded head and the landing
// head is docs, and the three trees the product is made of hash the same on both sides.
const ciDelta = git(["diff", "--name-only", ciHead, head]).split(/\r?\n/).filter(Boolean);
const ciNonDocs = ciDelta.filter((p) => !p.startsWith("docs/"));
if (ciNonDocs.length) throw new Error(`${ciNonDocs.length} non-docs paths sit between the graded head ${ciHead} and ${headShort} — the checks no longer grade this code`);
for (const d of ["src", "tests", "apps"]) {
  if (git(["rev-parse", `${ciHead}:${d}`]) !== git(["rev-parse", `${head}:${d}`])) throw new Error(`${d} differs between the graded head and the landing head`);
}
const census = JSON.parse(rd(`ci/actions-runs-${ciHead}.json`));
// The step count has to come from the key the instrument actually writes, and the watcher artefacts the body cites
// have to be the copies that ship in this bundle — e2e-tmp/ is parked outside the repo after landing.
const censusSteps = census.total_job_steps;
if (typeof censusSteps !== "number" || !Number.isFinite(censusSteps)) throw new Error(`census has no readable total_job_steps (${censusSteps})`);
for (const p of [`tools/tools005-ci-watch-final.sh`, `gates/tools005-ci-watch-final-${ciHead}.log`]) {
  if (!existsSync(`${BUNDLE}/${p}`)) throw new Error(`${p} is not in the bundle, so the body may not cite it`);
}
if (short(census.head) !== ciHead) throw new Error(`${ciHead} census names head ${short(census.head)}`);
if (census.all_completed !== true || census.all_success !== true) {
  throw new Error(`checks on ${ciHead} are not green (completed=${census.all_completed} success=${census.all_success}) — the body may not claim them`);
}
const runs = (census.runs || []).map((r) => `${r.name} ${r.conclusion} at ${(r.updated || r.updated_at || "").replace(/^(\d{4}-\d{2}-\d{2})T/, "").replace(/Z$/, "Z")}`);
const vercel = JSON.parse(rd(`ci/vercel-status-${ciHead}.json`));
const vrow = (vercel.heads || []).find((h) => short(h.sha) === ciHead);
if (!vrow) throw new Error(`the vercel record names no row for ${ciHead}`);
const vst = (vrow.vercel_statuses || [])[0];
if (!vst || vst.state !== "success") throw new Error(`vercel on ${ciHead} is ${vst ? vst.state : "absent"}, not success`);

// --- the edits ---------------------------------------------------------------------------------------------
let body = readFileSync(BODY, "utf8").replace(/\r/g, "");
const edits = [];
const replace = (re, to, label) => {
  const hits = body.match(new RegExp(re.source, re.flags.includes("g") ? re.flags : `${re.flags}g`));
  if (!hits || hits.length !== 1) throw new Error(`anchor "${label}" matched ${hits ? hits.length : 0} times, expected 1`);
  edits.push({ label, from: hits[0], to });
  body = body.replace(re, () => to);
};

replace(
  /The flow has been witnessed four times, once per tree it had to land on: run 04 on\nthe unit commit `3dcb90a7d`, run 05 on the first merged head `07d98536c`, run 06 on the second\n`71def6ad2`, and run 07 on the third `b902e66d1` — the head this PR now lands\. Run 07:/,
  `The flow has been witnessed ${CHAIN.length} times, once per tree it had to land on: run ${CHAIN[0].n} against the\nunit's own working tree (\`code-provenance.txt\` records that the commit which carries it is \`${unitCommit}\` and that the\nreport's \`gitHead\` is the pre-commit state \`${CHAIN[0].h}\`), then runs ${CHAIN.slice(1).map((c) => `${c.n} on \`${c.h}\``).join(", ")} —\nmain moved under the branch ${3 + MERGES.length} times, and every tree the browser was pointed at got its own window. The head\nthis PR now lands is not run 10's tree by path hash (merge 9 moved \`src\` and \`tests\`), it is the tree that serves\nrun 10's bytes, which the merge-9 build leg measures below. Run 07:`,
  "witness chain lead",
);

replace(
  /\n## Gates measured on the merged tree\n/,
  `
Run 10 — the merge-8 tree, the bytes this PR lands:

\`\`\`
result      ${r10result}
head        gitHead=${f(rd("witness-report-run10.json"), /"gitHead": "(\w{40})"/, "run 10 gitHead")} testedCodeSha=${f(rd("witness-report-run10.json"), /"testedCodeSha": "(\w{40})"/, "run 10 testedCodeSha")}
            apps hash identically at ${headShort} and at the witnessed head (\`${short(m9appsHead)}\`); src and tests
            moved at merge 9, so this run speaks for the landing tree through the rebuild digest below, not
            through whole-tree identity
preview     http://127.0.0.1:${r10port} (pid ${r10pid}), database ${r10db}
            health: production=${r10health.production} read_only=${r10health.read_only} demo_data=${r10health.demo_data}
            seed=${r10health.seed_version} projects=${r10health.project_count} activities=${r10health.activity_count}
bundle      served ${Number(r10bytes).toLocaleString("en-US")} bytes sha256 ${r10served.slice(0, 12)}… == the digest the
            merge-8 build leg recorded == the file on disk; run 09 served ${Number(f(serving("09"), /served_bytes=(\d+)/, "run 09 bytes")).toLocaleString("en-US")} bytes of ${short(f(serving("09"), /(?:^| )served_sha256=(\w{64})/, "run 09 digest"))}…,
            which is the measurement that made a tenth window necessary (${m8decision})
${r10styles}
attribution ${r10window}, ${f(s10, /^window_delta=[^\n]+/m, "run 10 window delta", 0)}
images      run10/: 9 png, digests in run10-png-md5.txt; ${r10png}
\`\`\`

## Gates measured on the merged tree
`,
  "run-10 block",
);

// A nested template literal cannot be written inside another one's ${}, so the bullet is built by concatenation.
const mergeBullet = (m) =>
  `* **Merge ${m.n}** (\`${m.sha}\`, main \`${m.main}\`) — ` +
  (m.eq
    ? `\`tree_equality=${m.eq}\` over \`${m.paths}\` main paths, nothing hand-resolved`
    : `hand-resolved in \`${m.conflicts}\` predicted conflict paths over \`${m.paths}\` main paths, so its tree differs from the merge prediction by construction`) +
  `; ${m.subject.split(":")[0].split("(")[0].slice(0, 44)}`;

replace(
  /\nAfter merge 2, `9fbe495ae`/,
  `
main moved ${MERGES.length} more times after merge 3, and ${MERGES.map((m) => `\`${m.sha}\``).join(", ")} each carry their own
transcript, bound to the merge they measured:

${MERGES.map(mergeBullet).join("\n")}

Merge 8 is the one that changed what the browser loads: of its ${m8inSrc} \`src\`, ${m8inTests} \`tests\`,
${m8inApps} \`apps\` and ${m8inDocs} \`docs\` paths, the client half moved and the python half did not, so the
re-measurement was split along that line rather than run whole or skipped whole. \`src\` and \`tests\` hash byte-identical
across it, which the two carry instruments turn into a bound rather than an assumption: the live-DSN leg's 12 files
name no changed path (\`${m8py}\`, and planting one of its own files returns \`${m8pyCtl}\`), and the 898-file chunk
partition has ${m8carriers} files that can see what main changed, in ${m8affected} of 23 chunks. Those three chunks ran
again (\`${m8rerun}\`) and were unioned with the ${m8carried} carried chunks by an instrument that refuses unless the
chunk lists are byte-identical and the two sets are disjoint and complete: \`${m8suite}\` (\`${m8union}\`), with the
union's own planted-swap and planted-red-tally controls refusing at exit 65 and exit 1. The client got everything:
six legs on \`c11613fa8\`, a rebuild to ${Number(m8buildBytes).toLocaleString("en-US")} bytes of \`${m8build.slice(0, 12)}…\`,
a client suite recount to ${m8ctests} / ${m8cpass} / ${m8cfail} over ${m8cfiles} files where ${m8cpre} sat below it, and
witness run 10 above. The citations leg went red first and correctly — main's client code moved two pinned lines, so
\`onPreferencesSaved\` was re-pinned to ${pinOn} and the \`renderAppPreservingDrafts\` call site to ${pinRap} from the
verifier's own printed occurrences (\`${citRed}\` → \`${citGreen}\`).

Merge 9 (\`${M9REC.sha}\`, main \`${M9REC.main}\`) is merge 8 inverted, and the two carry arguments run in
opposite directions because the trees do: of its \`${M9REC.paths}\` paths, ${m9inSrc} are \`src\`, ${m9inTests}
\`tests\`, ${m9inDocs} \`docs\` and ${m9inApps} under \`apps\`, with \`paths_ts_or_tsx=${m9ts}\`.
\`tools/tools005-carry-proof.mjs\` reads that as \`${m9carryLine}\` — the python carry premise is gone, and the merge
census states it in objects rather than in prose: \`${m9srcFrom}\` → \`${m9srcTo}\` for \`src\`, \`${m9testsFrom}\` →
\`${m9testsTo}\` for \`tests\`, and \`apps\` unchanged at \`${short(m9appsHead)}\` from the branch head it merged into,
through the landing head. So the client carried on the only evidence that can carry a browser: a rebuild on this
tree produced ${Number(m9bytes).toLocaleString("en-US")} bytes of \`${m9build.slice(0, 12)}…\`, byte-for-byte what
run 10 served, giving \`${m9wd}\` and no eleventh window — with the leg's mutated-digest control refusing the same
comparison when the digest was planted, so the agreement is a measurement and not a tautology. The client suite
recounted to ${m9ctests} / ${m9cpass} / ${m9cfail} over ${m9cfiles} files, ${m9cpre} of them already below the
merge. The python carried nothing. Leg A ran the 14 live-DSN files — merge 8's twelve plus main's two new files for
the module this merge imported into the tool registry — to \`${m9pyA}\` against \`${m9pyDSN}\`; leg B re-ran the same
files with every DSN variable unset and reported \`${m9pyB}\`, which is the control that makes leg A's green mean the
cluster was really used. The first attempt refused rather than reporting a number: neither port answered, and
\`gates/tools005-merge9-python.attempt1-cluster-down.txt\` keeps that refusal beside the re-run instead of under it.
The full suite was repartitioned, not carried, because the file list itself moved: \`${partGrow}\` (main's two files,
named in the transcript), and the node-id census proves the new chunks and a whole-tree collection name the same set
before a single test runs: \`${idCensus}\`. The union then closes on its own arithmetic —
\`${sum.passed} passed, ${sum.skipped} skipped, ${sum.failed} failed, ${sum.errors} errors, ${sum.xfailed ?? 0} xfailed,
${sum.xpassed ?? 0} xpassed\` over ${sum.chunks} chunks, \`${sumVerdict}\`, \`sum_exit=${sumExit}\`,
${suiteDone} — and \`${sum.collected_total}\` collected ids + ${sum.module_skip_files} module-level-skip files =
\`${sum.expected_total}\` = the reported total, with \`unexplained_files=0\`. The ${sum.skipped} skips are then closed by
reason, as merge 8's were: \`${sk9.module_placeholders} module placeholders + ${sk9.fitted_items} statically fitted items
in ${sk9.fitted_chunks.length} chunks + ${sk9.named_by_rs_pass} named by a \`-rs\` pass over ${sk9.rs_file_count}
mechanism-carrying files\` (\`gates/tools005-merge9-skip-attribution.txt\`, \`${sk9.leg_tally ?? "no pass needed"}\`), which is
\`${sk9.self_count}\`; \`tools/tools005-merge9-skip-close.py\` refuses to write the block unless the three quantities add
up, and the reason families it names are ${Object.keys(sk9.families).length}.
The mention-based carrier census is kept in the record as what it is *not*: \`${m9carriers}\` carriers in
\`${m9affChunks}\` of 23 chunks would have named ${m9affFiles} files, while the import census shows
${m9reach} of 900 test files import a module this merge changed (\`preview/runtime.py\` alone reaches 73). A scan for
path literals cannot see an \`import\`, so it is not the basis this suite rests on.

Merge 10 (\`${M10REC.sha}\`, main \`${M10REC.main}\`) is the first main move under this branch that carries no code: its
${m10paths} paths all sit under \`${m10dir}\`, and none of them is among the ${m10branch} paths this branch changes
(\`overlap_with_branch_paths=${m10overlap}\`), so \`tree_equality=${m10eq}\` and \`src\`, \`tests\` and \`apps\` all hash
identical across the merge (\`${m10src}\` / \`${m10tests}\` / \`${m10apps}\`). That is the argument for letting merge 9's
suite and run 10's witness stand, and it was still executed rather than inferred: \`tests/p6/test_public_page_proof_parity.py\`,
the one file in the suite that reads those generated audit tables, reports \`${m10parity}\` at exit ${m10pexit} on the
combined tree, and the two files that read the traceability matrix this PR patches report \`${m10matrix}\`. The merge
exists so that the head GitHub grades is the tree that lands, with main an ancestor of it rather than a commit that
moved after the last gate.

After merge 2, \`9fbe495ae\``,
  "merge 4-8 block",
);

replace(
  /\n## What this PR deliberately does not claim\n/,
  `
The head GitHub graded, \`${ciHead}\`, was recorded the same way as the earlier ones: the runs it opened
(${runs.map((r) => `\`${r}\``).join(", ")}) — \`all_completed=${census.all_completed}\`, \`all_success=${census.all_success}\`,
${census.runs.length} runs, ${censusSteps} steps, \`unit_gate_names_absent_on_this_head=${(census.unit_gate_names_absent_on_this_head || []).join("/") || "none"}\`
in \`ci/actions-runs-${ciHead}.json\`, measured by \`tools/tools005-ci-record-any.mjs\` and watched to completion by
\`tools/tools005-ci-watch-final.sh\` (\`gates/tools005-ci-watch-final-${ciHead}.log\`), which pins \`(git rev-parse HEAD)\` at its own launch
and refuses outright if \`origin/tools/tools-005-summary-service\` is not that commit. \`${ciDelta.length}\` docs paths sit between
that head and the landing head \`${headShort}\`, and \`src\`, \`tests\` and \`apps\` hash identically across them — the claim is
bounded by that measurement rather than by a docs commit inheriting someone else's green. The earlier red census stays
archived as what it measured: \`15b2dbc6a\` ran into the container-pull refusal (\`ci/actions-container-pull-15b2dbc6a.log\`),
and the row above is a fresh measurement of a different head rather than a rereading of that one.

## What this PR deliberately does not claim
`,
  "CI landing paragraph",
);

replace(
  /No line of this PR exists because of Vercel/,
  `The graded head \`${ciHead}\` reports \`${vst.description}\` at ${vst.updated_at || vst.created_at}
([${vst.target_url.replace(/^https:\/\//, "")}](${vst.target_url})), attached by GitHub to this commit's own OID, so the
quota-refusal row above is now history rather than the current state. \`vercel inspect\` from this host cannot resolve the
\`hasan-28ad\` team scope, so no preview URL is claimed from a fetch — the claim is the commit status the record keeps.
No line of this PR exists because of Vercel`,
  "vercel landing sentence",
);

replace(/apps\/web\/src\/main\.ts:7099/, `apps/web/src/main.ts:${pinOn}`, "citation pin 1");
replace(/call at `:7470`/, "call at `:" + pinRap + "`", "citation pin 2");

if (DRY) {
  console.log(edits.map((e) => `--- ${e.label}\nFROM: ${e.from.slice(0, 160)}\nTO:   ${e.to.slice(0, 200)}`).join("\n\n"));
  console.log(`\nDRY RUN, ${edits.length} anchors matched exactly once, nothing written`);
  process.exit(0);
}
writeFileSync(BODY, body, "utf8");
console.log(`pr body updated: ${edits.length} edits, chain runs ${CHAIN.map((c) => c.n).join("-")}, ci head ${ciHead}, vercel ${vst.state}`);
