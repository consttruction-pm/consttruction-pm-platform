// Appends the merge-5 section to this unit's summary, in the shape append-summary-merge4.mjs established.
//
// Merge 5 is the fourth time main took a slot under this branch and the first where the collision also broke a
// client fixture, so the section has to carry three separate repairs (the registry resolution, main's own tail
// assertions, CB-37's catalogue literal) plus the instrument bug this line found in itself. Nothing is typed from
// memory: every number is read from a transcript or from git, an input that is missing makes the script refuse,
// and an input that contradicts the story makes it refuse too.
//
// Run: node docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/append-summary-merge5.mjs [--dry]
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
  if (!existsSync(f)) throw new Error(`missing ${rel} — merge 5 or one of its legs has not been measured yet`);
  return readFileSync(f, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};

const chk = need("gates/tools005-merge5-checks.txt");
const carry = need("gates/tools005-merge5-carry.txt");
const clegs = need("gates/tools005-merge5-client-legs.txt");
const red = need("gates/tools005-merge5-client-legs.attempt1-cb37-fixture-red.txt");
const ctests = need("gates/tools005-merge5-client-tests.txt");
const py = need("gates/tools005-merge5-python.txt");
const comp = need("gates/tools005-merge5-compile-sweep.txt");
const run09 = need("gates/tools005-run09-serving.txt");
const run08 = need("gates/tools005-run08-serving.txt");
const png = need("run09-png-md5.txt");
const hunk = need("gates/tools005-merge5-hunkcounts.txt");
const w09 = JSON.parse(need("witness-report-run09.json"));

// --- the merge, as the checks leg recorded it ------------------------------------------------------------
const head = git(["rev-parse", "HEAD"]);
if (!/^bound_head=/m.test(chk)) throw new Error("the merge-5 checks leg is not bound to a head/tree — run tools005-merge3-bind.mjs on it");
const mergeLine = f(chk, /merge_commit=(\w{7,9}) parents=(\w{40}) (\w{40}) subject=([^\n]+)/, "merge_commit line", 0);
const mergeShort = f(chk, /merge_commit=(\w{7,9})/, "merge commit");
const mainNew = f(chk, /merged_main=(\w{7,9}) \(([^\n]*)\)/, "merged main", 0);
const mainCode = f(chk, /code_main=(\w{7,9}) \(([^\n]*)\)/, "code main", 0);
const predPaths = Number(f(chk, /predicted_conflicted_paths=(\d+)/, "predicted_conflicted_paths"));
const predMsgs = Number(f(chk, /predicted_conflict_messages=(\d+)/, "predicted_conflict_messages"));
const hunks = Number(f(chk, /conflict_hunks_in_the_merged_checkout=(\d+) across (\d+) paths/, "hunks"));
const hunkPaths = Number(f(chk, /conflict_hunks_in_the_merged_checkout=(\d+) across (\d+) paths/, "hunk paths", 2));
const hunkSum = hunk.split(/\n/).filter(Boolean).reduce((a, l) => a + Number(l.trim().split(/\s+/)[0]), 0);
const hunkLines = hunk.split(/\n/).filter(Boolean).length;
if (hunkSum !== hunks || hunkLines !== hunkPaths) throw new Error(`the hunk census file says ${hunkSum}/${hunkLines}, the checks leg says ${hunks}/${hunkPaths}`);
const mainPaths = Number(f(chk, /main_paths=(\d+)/, "main_paths"));
const mainMissing = Number(f(chk, /main_paths_missing=(\d+)/, "main_paths_missing"));
if (mainMissing !== 0) throw new Error(`main's merge-base paths went missing: ${mainMissing}`);
const added = f(chk, /added=(\d+) deleted=(\d+) files_with_deletions=(\d+)/, "diffstat", 0);
const differ = Number(f(chk, /byte_identical_to_main=(\d+) of those paths differ/, "paths differing from main"));
const steps = Number(f(chk, /steps=(\d+) contiguous=(\w+)/, "registry steps"));
if (f(chk, /steps=\d+ contiguous=(\w+)/, "contiguity") !== "True") throw new Error("the merged registry is not contiguous");
const markers = Number(f(chk, /markers_in_tracked_files=(\d+)/, "conflict markers"));
if (markers !== 0) throw new Error(`${markers} tracked files still carry conflict markers`);
const tail = f(chk, /tail=([^\n]+)/, "registry tail");
const stepRow = (name) => f(chk, new RegExp(` {2}${name}: count=(\\d+) at \\[([^\\]]*)\\]`), name, 0);
const migLeg = f(chk, /MIGRATIONS_LEG_EXIT=(\d+)/, "migrations leg exit");
if (migLeg !== "0") throw new Error(`the no-DSN migrations leg exited ${migLeg}`);
const migTally = f(chk, /(\d+ passed, \d+ skipped[^\n]*)/, "migrations tally", 0);

// --- the refusal, and what it refuses --------------------------------------------------------------------
const carryLine = f(carry, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "carry summary", 0);
const verdict = f(carry, /verdict=(\w+)/, "carry verdict");
// The carry names its own endpoints in its header; the section quotes those rather than assuming which ref the
// script was handed, because the leg runs after the repairs land on top of the merge.
const carryFrom = short(f(carry, /before_full=(\w{40})/, "carry from"));
const carryTo = short(f(carry, /after_full=(\w{40})/, "carry to"));
if (verdict === "CARRY_ALLOWED") throw new Error("the carry instrument allowed this merge — the section's premise is wrong, re-read it");
if (carryFrom !== "372080f4f") throw new Error(`the carry is measured from ${carryFrom}, not from the suite head 372080f4f`);
if (git(["merge-base", "--is-ancestor", carryTo, head]) !== "") throw new Error(`the carry's target ${carryTo} is not an ancestor of HEAD ${short(head)}`);

// --- the three repairs, each located in git rather than remembered ---------------------------------------
const fixtureFix = git(["rev-list", "--max-count=1", `${mergeShort}..HEAD`, "--", "apps/web/src/workspace-dialog-open-state.test.ts"]);
if (!fixtureFix) throw new Error("no commit after the merge touches CB-37's fixture — where did that repair land?");
const storeFix = git(["rev-list", "--max-count=1", `${mergeShort}..HEAD`, "--", "tests/test_migrations_summarize_store.py"]);
const resolverTouched = f(chk, /resolved_by_this_unit=([^,]+),/, "resolved paths", 0);
// Each leg is bound to the head it measured by the stamp at the top of its own transcript, and what makes it speak
// for the head that lands is sub-tree identity, measured rather than asserted. `src` has to match the python stamp;
// `tests` may differ only by paths this section names as its repairs. `apps` may differ from the client stamp only
// by test files, and the built bundle has to hash the same now as when that leg ran — which is the difference
// between "the repair is test-only" as a claim and as a measurement.
const pyHead = f(py, /^head=(\w{40})/m, "python legs head");
const clHead = f(clegs, /^head=(\w{40})/m, "client legs head");
const treeOf = (ref, d) => git(["rev-parse", `${ref}:${d}`]);
const isAncestor = (ref) => git(["merge-base", "--is-ancestor", ref, head]) === "";
for (const [label, ref] of [["python", pyHead], ["client", clHead]]) {
  if (!isAncestor(ref)) throw new Error(`${label} legs are stamped ${short(ref)}, which is not an ancestor of HEAD ${short(head)}`);
}
if (treeOf(pyHead, "src") !== treeOf(head, "src")) {
  throw new Error(`src moved between the python stamp ${short(pyHead)} and HEAD — that leg no longer measures this head`);
}
const pyTestsDelta = git(["diff", "--name-only", `${pyHead}`, `${head}`, "--", "tests"]);
if (pyTestsDelta && !storeFix) throw new Error(`tests moved after the python stamp (${pyTestsDelta.split("\n").length} paths) with no repair commit to attribute them to`);
const appsDelta = git(["diff", "--name-only", `${clHead}`, `${head}`, "--", "apps"]);
const appsPaths = appsDelta.split("\n").filter(Boolean);
// Two kinds of path may sit above the client stamp without invalidating it: a `*.test.ts`, which the client suite
// executes and the bundle build does not read, and a driver under `apps/web/e2e/`, which the build does not read and
// no served page imports. The second class is not a loophole — the witness that follows has to hash the same bundle
// as the build leg, and the digest equality at `served === buildDigest` below is what makes it a measurement.
const appsTestFiles = appsPaths.filter((p) => p.endsWith(".test.ts"));
const appsDriverFiles = appsPaths.filter((p) => p.startsWith("apps/web/e2e/"));
const nonTestApps = appsPaths.filter((p) => !p.endsWith(".test.ts") && !p.startsWith("apps/web/e2e/"));
if (nonTestApps.length) throw new Error(`apps moved under the client legs by non-test, non-driver paths: ${nonTestApps.join(", ")}`);

// --- the legs re-measured on the merged tree -------------------------------------------------------------
const legExits = [...clegs.matchAll(/(?:TYPECHECK|TESTTSC|BUILDTSC|ESBUILD|PREVIEWTEST|HARNESS)_EXIT=(\d+)/g)].map((m) => m[1]);
if (legExits.length !== 6 || legExits.some((e) => e !== "0")) throw new Error(`client legs not all green: ${legExits.join(",")}`);
const buildDigest = f(clegs, /merge5_build_sha256=(\w{64})/, "merge-5 build digest");
const buildBytes = f(clegs, /merge5_build_bytes=(\d+)/, "merge-5 build bytes");
const m4Digest = f(clegs, /merge4_build_sha256=(\w{64})/, "merge-4 build digest");
const m4Bytes = f(clegs, /merge4_build_bytes=(\d+)/, "merge-4 build bytes");
if (buildDigest === m4Digest) throw new Error("the merge-5 build equals merge 4's — then run 09 would not have been needed");
const ts2739 = f(red, /(TS\d{4})/, "the red this repair answers");
if (!/legs_done=1/.test(red)) throw new Error("the archived attempt does not show the legs failing as a unit");
const cTests = f(ctests, /(?:#|ℹ) tests (\d+)/, "client tests");
const cPass = f(ctests, /(?:#|ℹ) pass (\d+)/, "client passes");
const cFail = f(ctests, /(?:#|ℹ) fail (\d+)/, "client failures");
if (cFail !== "0" || cTests !== cPass) throw new Error(`client suite not green: ${cPass}/${cTests} fail=${cFail}`);
const legAExit = f(py, /LEG_A_EXIT=(\d+)/, "leg A exit");
if (legAExit !== "0") throw new Error(`python leg A exited ${legAExit}`);
// Totals, not pass counts: leg A's denominator is passed+failed+error and leg B's is passed+skipped, and the claim
// this supports is that both legs named the same set of tests with only the DSN between them.
const tally = (line) => [...line.matchAll(/(\d+) (?:passed|failed|skipped|error|errors)/g)].reduce((a, m) => a + Number(m[1]), 0);
const legA = f(py, /([^\n]*\d+ passed[^\n]*)[\r\n]+LEG_A_EXIT=0/, "leg A", 0).trim();
const legATotal = tally(legA);
const legBLine = f(py, /leg B[\s\S]*?(\d+ passed[^\n]*)/, "leg B line");
const legBN = Number(f(py, /leg B[\s\S]*?(\d+) passed, (\d+) skipped/, "leg B passed"));
const legBSk = Number(f(py, /leg B[\s\S]*?\d+ passed, (\d+) skipped/, "leg B skipped"));
if (legATotal !== legBN + legBSk) throw new Error(`leg A names ${legATotal} tests, leg B names ${legBN}+${legBSk}=${legBN + legBSk} — the two legs do not name one set`);
const portLine = f(py, /port=(\d+) alive=yes as=(\S+)/, "cluster probe", 0);
const chosenDsn = f(py, /chosen_dsn=(\S+)/, "chosen dsn");
const compileExit = f(comp, /COMPILE_EXIT=(\d+)/, "compile exit");
const pyFiles = f(comp, /py_files=(\d+)/, "compile py_files");
if (compileExit !== "0") throw new Error(`the compile sweep exited ${compileExit}`);
const artShort = f(chk, /(\d+) shortcut rows/, "shortcut rows");
const artHelp = f(chk, /(\d+) Help rows, (\d+) verdicts/, "toolbar rows", 0);
const artTopics = f(chk, /(\d+) Help topics/, "Help topics");
const cit = f(chk, /citations_checked=(\d+) problems=(\d+)/, "citations", 0);
for (const k of ["SHORTCUT_CHECK_EXIT", "TOOLBAR_CHECK_EXIT", "MATRIX_CHECK_EXIT", "CITATIONS_EXIT", "PROSE_SELFTEST_EXIT", "PROSE_AUDIT_EXIT"]) {
  if (f(chk, new RegExp(`${k}=(\\d+)`), k) !== "0") throw new Error(`${k} is not 0 on the merged tree`);
}

// --- the witness that the carry could not spare ----------------------------------------------------------
const served = f(run09, /(^| )served_sha256=(\w{64})/, "run-09 served digest", 2);
const disk = f(run09, /dist_bundle_sha256=(\w{64})/, "run-09 disk digest");
const gate = f(run09, /merge5_build_leg_sha256=(\w{64})/, "run-09 gate digest");
const servedBytes = f(run09, /served_bytes=(\d+)/, "run-09 served bytes");
const run09Port = f(run09, /starting preview on (\d+)/, "run-09 port");
const run09Db = f(run09, /health_db_is_this_attempts_file=yes basename=(\S+)/, "run-09 database");
const run09Window = f(run09, /leg_window_utc=([^\r\n]+)/, "run-09 leg window", 0);
const run09Bound = f(run09, /bound_head=(\w{9})/, "run-09 bound head");
// Attempt A of this run, measured out of its own archives rather than retyped: the head it witnessed, the assertion
// that killed it, and how long the page was still reading after the save that triggered it.
const attemptAReport = JSON.parse(need("witness-report-run09-attemptA-red.json"));
const attemptALog = need("probes/preview-run9-attemptA.log").split(/\r?\n/);
const attemptAPut = attemptALog.findIndex((l) => l.includes("PUT /api/projects/preview-rps-01/administration/preferences"));
const attemptAReqs = attemptALog.slice(attemptAPut + 1).filter((l) => /"(GET|PUT|POST) /.test(l));
const attemptAPaths = new Set(attemptAReqs.map((l) => (l.match(/"(GET|PUT|POST) (\S+) /) || [])[2])).size;
const attemptARed = (attemptAReport.scenarios || []).find((s) => s.status !== "pass") || {};
const driverCommit = short(git(["rev-list", "--max-count=1", "HEAD", "--", "apps/web/e2e/tools005-summary-periods-v26.mjs"]));
if (served !== disk || served !== gate || served !== buildDigest) throw new Error(`run 09 did not witness the gate build: served=${served} disk=${disk} gate=${gate} leg=${buildDigest}`);
const run08Digest = f(run08, /dist_bundle_sha256=(\w{64})/, "run-08 disk digest");
if (served === run08Digest) throw new Error("run 09 served the bytes run 08 already witnessed — the run adds nothing");
const wScen = (w09.scenarios || []).filter((s) => s.pass || s.ok || s.status === "pass").length;
if (w09.result !== "pass" || wScen !== 8) throw new Error(`run 09 is not 8/8: result=${w09.result} passed=${wScen}`);
const pngLine = f(png, /^corrected_run08_run09=.*/m, "run-08/09 image overlap (corrected)", 0);
const awA = f(chk, /apps_web_src_tree_head=(\w{40})/, "apps/web head tree");
const awB = f(chk, /apps_web_src_tree_run08_head=(\w{40})/, "apps/web run-08 head tree");
// The CI note calls the web red a flake; what makes that defensible is that the client tree did not move between
// the green head and the red one, so it is measured here instead of trusted from the note's wording. The comparison
// is between those two heads, not against HEAD: this branch's own witness repair added a driver under
// `apps/web/e2e/`, which is a real movement in `apps` and has nothing to do with the runner that failed.
const APPS_GREEN = "afae6502f";
const APPS_RED = "36a26529f";
const appsGreen = git(["rev-parse", `${APPS_GREEN}:apps`]);
const appsRed = git(["rev-parse", `${APPS_RED}:apps`]);
if (appsGreen !== appsRed) throw new Error(`apps differ between ${APPS_GREEN} (${appsGreen.slice(0, 12)}…) and ${APPS_RED} (${appsRed.slice(0, 12)}…) — the web red is not a flake`);
const appsNow = git(["rev-parse", "HEAD:apps"]);
const appsAboveGreen = git(["diff", "--name-only", APPS_GREEN, "HEAD", "--", "apps"]).split("\n").filter(Boolean);
if (appsAboveGreen.some((p) => !p.endsWith(".test.ts") && !p.startsWith("apps/web/e2e/"))) {
  throw new Error(`apps above ${APPS_GREEN} include served paths: ${appsAboveGreen.join(", ")}`);
}
const ciNote = need("ci/actions-attribution-merge5-6.md");
if (!/WAIT_TIMEOUT/.test(ciNote)) throw new Error("the CI note does not carry the web failure line this section quotes");
const cb37 = f(chk, /cb37_client_commit_landed_under_this_branch=(\w{7,9}) ([^\n]+)/, "CB-37 landing", 0);
const moved = f(clegs, /apps_web_src_files=(\d+) added=(\d+) deleted=(\d+)/, "apps/web movement", 0);
const styles = f(run09, /styles_disk_sha256=(\w{64}) styles_served_sha256=(\w{64}) match=(\w+)/, "styles line", 0);
if (f(run09, /styles_disk_sha256=\w{64} styles_served_sha256=\w{64} match=(\w+)/, "styles match") !== "yes") throw new Error("the served stylesheet is not the file on disk");

const BLOCK = `

## Merge 5: main's summarize-store step, and a client fixture this unit's contract outgrew

\`origin/main\` moved again while merge 4's evidence was being written. \`${f(mainCode, /code_main=(\w{7,9})/, "code main")}\`
landed PR #2481 (*summarize-store-registers*) on migration step 55 — the slot this unit's
\`project-administration-summarize-periods\` held — and three more PRs landed above it, the newest being
\`${f(mainNew, /merged_main=(\w{7,9})/, "merged main")}\`. All of it came in as one commit: \`${mergeLine}\`. The
prediction was made before the merge was performed and matched it: \`git merge-tree --write-tree\` named
${predPaths} conflicted paths with ${predMsgs} \`CONFLICT (content)\` messages, and the checkout produced ${hunks}
hunks across ${hunkPaths} paths (\`gates/tools005-merge5-hunkcounts.txt\`, the census the resolver worked from).
\`${resolverTouched}\` — \`src/construction_pm/deployment/migrations.py\` and eleven \`tests/test_migrations_*.py\` —
were resolved by \`tools/resolve-merge5.mjs\`, which guards every block with a string that must appear in it and
refuses rather than guessing. The acceptance matrix and \`docs/deploy/PRODUCTION_VERCEL.md\` auto-merged this time;
neither was edited by this line, and line 3's #2495 ledger rows sit in the matrix untouched.

Three things had to be repaired after the merge, and only one of them was a conflict.

**This unit's registry move.** Main keeps step 55; this unit's two steps move to 56 and 57, the fourth time the
same rule has applied. The merged registry reads \`steps=${steps} contiguous=True\`, \`tail=${tail}\`, with
\`${stepRow("summarize-store-registers")}\`, \`${stepRow("project-administration-summarize-periods")}\` and
\`${stepRow("project-summary-register")}\`. \`tools/resolve-merge5.mjs --sweep\` then renumbered the prose in ten files
that named the old digits, because a citation pointing at the wrong step is worse than no citation.

**Main's own tail assertions.** \`tests/test_migrations_summarize_store.py\` (#2481's file) claimed its step is the
newest in the ledger, which merge 5 made false without git reporting a conflict. \`tools/fix-store-registry-tests.mjs\`
converts three such claims into slot claims — the register still applies first among the three summarize steps, and
its DDL, checksum and revision are byte-identical to main's. ${storeFix ? `That repair is in \`${short(storeFix)}\`.` : ""}
The precedent is merge 4's coaching-test correction: this line edits another PR's *assertions about position* only
when the merge makes them false, never its behaviour.

**A client fixture this unit's contract outgrew.** CB-37 (#2484) added \`SUMMARIZE_CATALOGUE\` to
\`apps/web/src/workspace-dialog-open-state.test.ts\`, typed as this unit's \`SummarizeCatalogue\` — and TOOLS-005 made
\`periods\`, \`spreads\` and \`spreadsTruncated\` required. Both \`tsc\` legs went red with \`${ts2739}\`
(\`gates/tools005-merge5-client-legs.attempt1-cb37-fixture-red.txt\`). The repair (\`${short(fixtureFix)}\`) is additive:
the fixture carries the empty answer a deployment with no stored periods gives. Relaxing this unit's type to optional
would have deleted a guarantee its own parse and render tests assert, to spare a file that is not this line's to
soften; CB-37's assertion about reopened dialog state is untouched, and the build leg hashed
\`${buildDigest.slice(0, 8)}…\` both before and after the repair, which is what makes the fix test-only rather than a
claim.

An instrument defect of this line's own was found in the same pass: the merge-4 docs patch wrote one sentence with
double quotes around a template placeholder, so \`summary.md\` cited \`\${REGISTER_STEP}\` — a shell variable, not a line
of \`migrations.py\` — and nothing noticed, because the citation verifier only reads the entries it is handed. The
placeholder is repaired, that line is now in the verifier's plan, the writer refuses any text still holding an
unexpanded placeholder, and the sweep of the bundle finds none.

Nothing was carried. \`tools/tools005-carry-proof.mjs\` measured

\`\`\`
${carryLine}
\`\`\`

for \`${carryFrom}\` → \`${carryTo}\`: \`verdict=${verdict}\`. The pre-merge suite is archived under
\`suite/aborted-premerge4-17of23/\` with its own note, and every leg the merge touches was measured again:

| Leg | Result | Transcript |
|---|---|---|
| client legs | six exits 0: typecheck, \`tsc\` test + build, esbuild, preview-server tests, harness selectors; bundle \`${buildDigest.slice(0, 8)}…\` at ${buildBytes} bytes (merge 4's was \`${m4Digest.slice(0, 8)}…\` at ${m4Bytes}) | \`gates/tools005-merge5-client-legs.txt\` |
| client suite | tests ${cTests}, pass ${cPass}, fail ${cFail} | \`gates/tools005-merge5-client-tests.txt\` |
| compile sweep | exit ${compileExit} over ${pyFiles} python files in \`src\` and \`tests\` | \`gates/tools005-merge5-compile-sweep.txt\` |
| python leg A, live DSN | ${legA.trim()} — the step-56/57 witnesses executed against \`${chosenDsn}\` | \`gates/tools005-merge5-python.txt\` |
| python leg B, no DSN | ${legBN} passed, ${legBSk} skipped; ${legATotal} tests in both legs, so the live coverage is the DSN's doing | \`gates/tools005-merge5-python.txt\` |
| migrations family, no DSN | \`${migTally}\`, exit ${migLeg} | \`gates/tools005-merge5-checks.txt\` |
| generated artifacts | ${artShort} shortcut rows, ${artHelp}, ${artTopics} Help topics, all \`--check\` exits 0 | \`gates/tools005-merge5-checks.txt\` |
| citations | \`${cit}\` | \`gates/tools005-merge5-checks.txt\` |
| witness | run 09: ${wScen}/8 scenarios, ${(w09.exceptions || []).length} exceptions, ${(w09.consoleErrors || []).length} console errors, ${(w09.apiFailures || []).length} API failures | \`gates/tools005-run09-serving.txt\` |

Two host facts are measured rather than carried from merge 4's transcript. The throw-away cluster listens on
\`${portLine.split(" ")[0].split("=")[1]}\` now, not 5433 — the postmaster that owns \`Documents/cubi-ci-tools/pgdata\` was
restarted without a \`-p\` override — and the probe answers as this unit's own role and database with zero leftover
\`cubi_*\` schemas before the DSN is trusted, because port is host state and not tree state. And the previews earlier
attempts left behind are still held: \`taskkill\` without \`/F\` was refused and \`/F\` is off limits, so attempt A took
4299, attempt B took \`${run09Port}\`, and each proves ownership through the \`/preview/health\` database name instead of
assuming an orphan is its own (\`health_db_is_this_attempts_file=yes\`, \`${run09Db}\`).

Run 09 took two attempts and the red one is part of the record. Attempt A, on \`${short(attemptAReport.gitHead)}\`,
failed ${attemptARed.id} at ${attemptARed.at} with \`${String(attemptARed.error || "").split("\n")[0]}\`, one image in
\`run09-attemptA-red/\`. The archived access log says why: \`${attemptAReqs.length}\` register requests over
\`${attemptAPaths}\` distinct paths follow the preferences save, because saving invalidates the shell's cached default
duration (\`main.ts:7068\`) and the remounted window re-reads everything, while \`Page.click\` settles for 2.5 s and
the Refresh button only exists in the render that follows the read (\`workspace-administration.ts:6176\` against
\`:6211\`). Run 08's attempt A lost the same click and was recorded there as a window that happened to win a race on
the third try; the driver has not changed between those runs, so the wait is now explicit in \`${driverCommit}\` and a
page stuck in its loading branch fails on a named condition instead. Attempt B served byte-identical bundle
(\`${served.slice(0, 8)}…\`) and passed \`${wScen}/8\`.

The witness ran because the bytes moved, and the movement is attributed. \`apps/web\` is
\`${awB.slice(0, 12)}…\` at run 08's head and \`${awA.slice(0, 12)}…\` here, with \`${moved}\` — and the paths are CB-37's,
not this unit's: \`main.ts\`, \`workspace-summarize.ts\`, \`workspace-portfolio.ts\` and the rest of the dialog-open
rewrite. Run 09 served ${servedBytes} bytes \`${served.slice(0, 8)}…\`, equal to the file on disk and to the build leg,
against a fresh disposable SQLite file whose name the health endpoint printed; ${styles.split(" ").pop() === "match=yes" ? "the served stylesheet matched the file on disk" : "the stylesheet did not match"}.
\`${served.slice(0, 8)}…\` is deliberately not run 08's \`${run08Digest.slice(0, 8)}…\` — a witness is only worth what the
served bundle equals, and re-serving identical bytes would have proved nothing. ${pngLine} against run 08's nine images.
Each transcript is stamped with the head it measured: the python legs \`${short(pyHead)}\`, the client legs
\`${short(clHead)}\`, the browser on \`${short(head)}\`. They describe one deployment because \`src\` hashes identically from
the python stamp to this head and the only \`tests\` paths above that stamp are the three repairs named here, while the
only \`apps\` paths above the client stamp are \`${appsTestFiles.join(", ")}\` — a test file, which the bundle build does
not read and the client suite does execute — and \`${appsDriverFiles.join(", ")}\`, this unit's own witness driver, which
nothing in the built bundle imports; \`${buildDigest.slice(0, 8)}…\` hashing identical to what the build leg recorded
before either path moved is the measurement that says so, and \`apps/web/dist\` still hashes the same. An
attempt that was stopped rather than finished is filed beside the leg that replaced it, not deleted:
\`gates/tools005-merge5-python.attempt2-stopped-before-commit.txt\` is the run that would have carried a head line
contradicting its own content. The canonical \`gates/tools005-merge5-python.txt\` in this section is a copy of
\`gates/tools005-merge5-python.attempt4-green-on-c146e3cba.txt\`, and its PROVENANCE line says so: attempt 4 was first
filed as a no-verdict cut-off, which was wrong — the shell outlived my rename and finished green — so the mislabel,
the paragraph it glued into the log, and the stray \`python_done=0\` that attempt 4 leaked into attempt 5's file are
all explained in \`gates/tools005-merge5-python.attempt4-renaming-incident.txt\`. Attempt 5
(\`gates/tools005-merge5-python.attempt5-stopped-redundant.txt\`) was stopped mid-leg A once attempt 4's verdict was
known, because a second identical leg has no evidential value and the host had another line's suite running.

GitHub ran on both heads this merge produced, and \`ci/actions-attribution-merge5-6.md\` carries the job ids and the
raw log lines. The python red is this unit's, twice over and now closed: on \`${APPS_GREEN}\` the failing assertion is
main's \`assert [55, 56, 57] == [55]\`, and on the next head it is the shape error in this unit's own repair at
\`tests/test_migrations_summarize_store.py:442\`. It is visible in CI at all because \`ci.yml\` exports
\`P6_TEST_POSTGRES_DSN\` for a live \`postgres:16\` service and \`test_migrations_summarize_store.py:288\` aliases it into
\`CONSTRUCTION_PM_POSTGRES_DSN\` — the live half of this file runs there, which is the same reason leg A above is the
leg that matters. The web red is \`WAIT_TIMEOUT: schedule flyout opens\`, a step this unit does not touch, on an
\`apps\` tree that hashes \`${appsGreen.slice(0, 12)}…\` identically on the head that was green (\`${APPS_GREEN}\`) and the
head that was red (\`${APPS_RED}\`), and \`${appsAboveGreen.length}\` \`apps\` paths above the green one, none of them served:
named as a flake by measurement, not by preference.
`;

if (readFileSync(SUMMARY, "utf8").includes("## Merge 5: main's summarize-store step")) {
  console.log("merge-5 section already present, nothing appended");
  process.exit(0);
}
if (DRY) {
  console.log("DRY RUN, nothing appended\n" + BLOCK);
  process.exit(0);
}
const before = readFileSync(SUMMARY, "utf8");
appendFileSync(SUMMARY, BLOCK.replace(/\n/g, before.includes("\r\n") ? "\r\n" : "\n"));
console.log(`appended merge-5 section head=${short(head)} merge=${mergeShort} carry=${verdict} run09=${served.slice(0, 8)} hunks=${hunks}/${hunkPaths} steps=${steps}`);
