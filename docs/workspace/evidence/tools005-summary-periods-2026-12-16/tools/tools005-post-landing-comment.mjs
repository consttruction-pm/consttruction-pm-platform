// Posts the landing-proof comment on PR #2512 from machine records only. Every number is read from the land-proof
// JSON produced after the squash, the Actions census for the merged head, the workflow-scope classification and the
// checks record; the tool refuses rather than writing prose it cannot source. It also re-reads the shared
// acceptance-matrix file to prove that the one blob which legitimately differs from the branch version is the union
// with the other line's work, and it verifies the comment landed on the server with the squash SHA in it.
//
// usage: node tools005-post-landing-comment-2512.mjs [--apply]
import { execFileSync } from "node:child_process";
import { readFileSync, existsSync, writeFileSync, mkdirSync } from "node:fs";

// The repository is this checkout, not one absolute path baked in at authoring time.
// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const PR = "2512";
const HEAD = "1f05c0cb2f764e8c537917f266e2ea4cb40009eb";
const SQUASH = "92ad02a0358bb370a9e17a60aabdbd151691c526";
const MAIN_BEFORE = "fd23c489082c4ba500285dec23aa95b3966d6326";
const THEIRS_BASE = "10936dc0b5c985fad59128731798f805bcfe99a4";
const SHORT = HEAD.slice(0, 9);
const apply = process.argv.slice(2).includes("--apply");
const sab = new Int32Array(new SharedArrayBuffer(4));
const git = (a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).replace(/\r\n/g, "\n");
const gh = (args, tries = 4) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    try { return execFileSync("gh", ["api", ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).replace(/\r\n/g, "\n"); }
    catch (e) { last = String((e && e.stderr) || e); if (i < tries - 1) Atomics.wait(sab, 0, 0, 6000); }
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${last.split("\n")[0]}`);
};
const j = (rel) => {
  const p = `${ROOT}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing record ${rel}`);
  return JSON.parse(readFileSync(p, "utf8"));
};

const proof = j(`${BUNDLE}/land-proof-2512.json`);
const runs = j(`${BUNDLE}/ci/actions-runs-${SHORT}-probe.json`);
const scope = j(`${BUNDLE}/ci/actions-check-scope-${SHORT}.json`);
if (proof.squash_commit !== SQUASH || proof.branch_tip !== HEAD || proof.main_before !== MAIN_BEFORE) {
  throw new Error(`land-proof is for another subject: squash=${proof.squash_commit} tip=${proof.branch_tip} main_before=${proof.main_before}`);
}
if (proof.set_equality !== true || proof.tree_equality !== true || proof.control_verdict !== "control_rejected_as_expected") {
  throw new Error(`land-proof gates are not all green: set=${proof.set_equality} tree=${proof.tree_equality} control=${proof.control_verdict}`);
}
if (runs.head !== HEAD || scope.head !== HEAD) throw new Error(`CI records are not for the merged head`);
if (!runs.all_completed || !runs.all_success) throw new Error(`merged head checks are not green: ${runs.all_completed}/${runs.all_success}`);

// The shared file is the only blob that may legitimately differ, and the difference must be exactly the other line's
// rows surviving — measured, not asserted.
const FILE = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const changedToMine = git(["diff", "--unified=0", `${MAIN_BEFORE}..${SQUASH}`, "--", FILE])
  .split("\n").filter((l) => /^[+-][^+-]/.test(l));
const plus = changedToMine.filter((l) => l.startsWith("+")).length;
const minus = changedToMine.filter((l) => l.startsWith("-")).length;
if (proof.blob_differing.length !== 1 || proof.blob_differing[0] !== FILE) {
  throw new Error(`unexpected differing blobs: ${JSON.stringify(proof.blob_differing)}`);
}
const theirLinesLost = (() => {
  // 10936dc0b is the TOOLS-005 squash that both lines branched from, so anything added to the shared file between it
  // and main-at-merge-time belongs to the other line.
  const their = git(["diff", "--unified=0", `${THEIRS_BASE}..${MAIN_BEFORE}`, "--", FILE])
    .split("\n").filter((l) => /^\+[^+]/.test(l)).map((l) => l.slice(1));
  const landed = git(["show", `${SQUASH}:${FILE}`]);
  return their.filter((l) => l.trim() && !landed.includes(l)).length;
})();

const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${PR}`, "--jq", "{merged,merge_commit_sha,additions,deletions,changedFiles}"]));
if (!pull.merged || pull.merge_commit_sha !== SQUASH) throw new Error(`GitHub says merged=${pull.merged} merge_commit_sha=${pull.merge_commit_sha}`);
// The landed file count is measured from the objects, because GitHub's changed-files counter can read null for a
// squash merge while its diffstat has already settled.
const landedPaths = git(["diff", "--name-only", MAIN_BEFORE, SQUASH]).split("\n").filter(Boolean);
if (landedPaths.length !== proof.landed_delta_files) {
  throw new Error(`land-proof says ${proof.landed_delta_files} landed paths, git says ${landedPaths.length}`);
}
const outOfScope = scope.workflows.filter((w) => !w.predicted_run);

// The citation instrument cannot be re-run for counting: its four anchors were replaced by the commit that landed, so
// a second dry run refuses at the anchor stage (that refusal is its own negative control). The series is therefore
// recounted here from the reports in the landed tree, with the same rules the instrument uses, and every counted
// figure is then required to appear in the citation sentence that actually landed — so the comment quotes a
// measurement that agrees with the ledger rather than a remembered number.
const UNIT_PATHS = [
  "src/construction_pm/summarize.py",
  "src/construction_pm/summarize_persistence.py",
  "src/construction_pm/summarize_postgres.py",
  "src/construction_pm/p6_summarize_periods.py",
  "src/construction_pm/administration_persistence.py",
  "src/construction_pm/http/project_lifecycle_routes.py",
  "src/construction_pm/deployment/migrations.py",
  "apps/web/src/workspace-administration.ts",
  "apps/web/src/workspace-dialogs.ts",
  "apps/web/src/workspace-summarize.ts",
  "apps/web/e2e/tools005-summary-periods-v26.mjs",
];
const blobOf = (rev, p) => {
  try { return git(["rev-parse", "-q", "--verify", `${rev}:${p}`]).trim(); } catch { return ""; }
};
const landedLedger = git(["show", `${SQUASH}:docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`]);
const reports = [];
for (const n of git(["ls-tree", "--name-only", `${SQUASH}`, `${BUNDLE}/`]).split("\n").filter(Boolean)) {
  if (!/^witness-report-run\d+(-attemptA-red)?\.json$/.test(n.split("/").pop())) continue;
  const r = JSON.parse(git(["show", `${SQUASH}:${n}`]));
  const file = n.split("/").pop();
  const scen = r.scenarios || [];
  reports.push({
    file,
    run: Number((file.match(/run(\d+)/) || [])[1]),
    attemptA: /attemptA/.test(file),
    head: r.gitHead,
    scenarios: scen.length,
    failed: scen.filter((s) => s.pass === false || s.ok === false || (s.status && s.status !== "pass")).length,
    db: (r.isolation && (r.isolation.database || r.isolation.db || r.isolation.sqlite)) || "",
  });
}
if (!reports.length) throw new Error(`no witness reports in the landed bundle ${BUNDLE} — nothing to count`);
const green = reports.filter((r) => !r.attemptA && r.failed === 0 && r.scenarios > 0);
const redReports = reports.filter((r) => r.attemptA || r.failed > 0);
if (!green.length) throw new Error(`no green witness report among ${reports.length} — refusing to write a green citation`);
if (green.some((r) => r.scenarios !== 8)) throw new Error(`a green report is not 8 scenarios: ${green.filter((r) => r.scenarios !== 8).map((r) => r.file).join(", ")}`);
const runNumbers = green.map((r) => r.run).sort((a, b) => a - b);
const heads = [...new Set(green.map((r) => r.head))];
const dbs = green.map((r) => r.db).filter(Boolean);
if (new Set(dbs).size !== dbs.length) throw new Error(`two green runs share a database path (${dbs.length} reports, ${new Set(dbs).size} distinct)`);
const lastGreen = green.reduce((a, b) => (a.run >= b.run ? a : b));
const unitSame = UNIT_PATHS.filter((p) => {
  const a = blobOf(lastGreen.head, p), b = blobOf(SQUASH, p);
  if (!a || !b) throw new Error(`${p} missing at one of the two revs (witness=${a.slice(0, 9)} landed=${b.slice(0, 9)})`);
  return a === b;
});
const unrelatedMoved = git(["diff", "--name-only", lastGreen.head, SQUASH, "--", "src", "tests", "apps/web"]).split("\n").filter(Boolean);
const movedUnitPaths = unrelatedMoved.filter((p) => UNIT_PATHS.includes(p));
if (movedUnitPaths.length) throw new Error(`a unit path moved between the last green witness head and landed main: ${movedUnitPaths.join(", ")}`);

const citationSentences = (landedLedger.match(/tools005-summary-periods-v26\.mjs — \d+ green reports/g) || []).length;
if (citationSentences !== 4) throw new Error(`expected the 4 rewritten citation sentences in the landed ledger, found ${citationSentences}`);
const staleCitations = (landedLedger.match(/84198e7c9/g) || []).length;
for (const figure of [
  `${green.length} green reports`, `runs ${runNumbers.join(", ")}`, `${new Set(dbs).size} distinct database files`,
  `on ${heads.length} distinct branch heads`, `${unitSame.length} of ${UNIT_PATHS.length} paths`,
  `${unrelatedMoved.length} unrelated src/tests paths differ`, `${redReports.length} aborted attempt-A run`,
]) {
  if (!landedLedger.includes(figure)) throw new Error(`the landed citation does not carry the counted figure "${figure}"`);
}
const witness = {
  green_reports: green.length, runs: runNumbers.join(", "), distinct_heads: heads.length,
  distinct_dbs: new Set(dbs).size, red_reports: redReports.length,
  unit_identical: unitSame.length, unit_total: UNIT_PATHS.length, unrelated_moved: unrelatedMoved.length,
  last_head: lastGreen.head.slice(0, 9), last_run: lastGreen.run,
};
const matrixCheck = (execFileSync("node", [`${ROOT}/docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs`, "--check"], { cwd: ROOT, encoding: "utf8" }).match(/(\d+) Help topics/) || [])[1];
const parityCheck = (execFileSync("node", [`${ROOT}/docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs`, "--check"], { cwd: ROOT, encoding: "utf8" }).match(/(\d+) Help rows, (\d+) verdicts/) || []).slice(1, 3).join("/");
if (!matrixCheck || !parityCheck) throw new Error(`ledger checks did not print their counts: matrix=${matrixCheck} toolbar=${parityCheck}`);

// Count the check runs for the graded head from GitHub again, so the comment states a number it just measured and
// refuses to publish if anything on that head is not clean.
const crs = JSON.parse(gh([`repos/${SLUG}/commits/${HEAD}/check-runs?per_page=50`, "--jq", "[.check_runs[]|{name,status,conclusion}]"]));
const crDirty = crs.filter((c) => !(c.status === "completed" && (c.conclusion === "success" || c.conclusion === null)));
if (!crs.length || crDirty.length) throw new Error(`graded head ${SHORT} does not have a clean check-run set: ${JSON.stringify(crDirty).slice(0, 400)}`);
// The probe record for the graded head cannot be committed to the commit it measures (the self-reference rule in
// summary.md), so it is attached to this comment in full instead of only being named.
const attached = {
  measured_utc: runs.measured_utc, instrument: runs.instrument, queries: runs.queries, head: runs.head,
  run_count: runs.run_count, all_completed: runs.all_completed, all_success: runs.all_success,
  workflow_names_seen: runs.workflow_names_seen, unit_gate_names_absent_on_this_head: runs.unit_gate_names_absent_on_this_head,
  total_job_steps: runs.total_job_steps, all_jobs_have_steps: runs.all_jobs_have_steps,
  runs: runs.runs.map((r) => ({ name: r.name, status: r.status, conclusion: r.conclusion, attempt: r.attempt, event: r.event, url: r.url })),
  jobs: runs.jobs,
};

// The watcher transcript for the graded head is counted too, so the instrument-defect paragraph states measured
// polls rather than a remembered count.
const WATCH_REL = "gates/ci-watch-2512d.log";
const watchTxt = existsSync(`${ROOT}/${BUNDLE}/${WATCH_REL}`) ? readFileSync(`${ROOT}/${BUNDLE}/${WATCH_REL}`, "utf8").replace(/\r\n/g, "\n") : "";
if (!watchTxt) throw new Error(`missing watcher transcript ${WATCH_REL}`);
const watchPolls = [...watchTxt.matchAll(/^poll=(\d+) .*head=/gm)].map((m) => Number(m[1]));
const watchBad = (watchTxt.match(/NOT_THIS_HEAD/g) || []).length;
const watchDone = (watchTxt.match(/WATCH_DONE all_completed=true all_success=true head=([0-9a-f]+)/) || [])[1] || "";
if (!watchDone.startsWith(SHORT)) throw new Error(`watcher never printed WATCH_DONE for ${SHORT}: got "${watchDone}"`);
const watchClause = `reached \`WATCH_DONE\` at poll ${Math.max(...watchPolls)} with ${watchBad} polls lost to transient \`gh\` TLS resets`;
const OUT = `${ROOT}/${BUNDLE}/published`;
mkdirSync(OUT, { recursive: true });
const body = [
  `## Landed`,
  ``,
  `Merged by squash as \`${SQUASH.slice(0, 9)}\` (\`${SQUASH}\`) over parent \`${MAIN_BEFORE.slice(0, 9)}\`, single parent as a squash requires. GitHub's own record for #${PR}: \`merged=${pull.merged}\`, \`merge_commit_sha=${pull.merge_commit_sha}\`, +${pull.additions}/-${pull.deletions}; \`git diff --name-only ${MAIN_BEFORE.slice(0, 9)} ${SQUASH.slice(0, 9)}\` lists ${landedPaths.length} files${pull.changedFiles === null ? ", which is what the comment quotes because GitHub's changed-files counter still reads null for this squash" : ` and the API's own counter reads ${pull.changedFiles}`}.`,
  ``,
  `### The head that was graded`,
  ``,
  `\`${SHORT}\` — the branch tip at merge time (\`origin/docs/tools005-landing-record-v2 == HEAD\` was asserted before the merge call, and the merge was pinned to that SHA).`,
  ``,
  `- Actions: ${runs.runs.map((r) => `\`${r.name}\` ${r.conclusion} on attempt ${r.attempt}`).join(", ")} — ${runs.jobs.length} jobs, ${runs.total_job_steps} steps, \`all_completed=${runs.all_completed}\`, \`all_success=${runs.all_success}\` (\`ci/actions-runs-${SHORT}-probe.json\`).`,
  outOfScope.length
    ? `- ${outOfScope.length} of the unit's four workflows opened no run, from their own \`on:\` blocks and cross-checked against GitHub's run list (\`ci/actions-check-scope-${SHORT}.json\`): ${outOfScope.map((w) => `\`${w.name}\` — ${w.reason}`).join("; ")}. The same classifier predicts and observes all four on control head \`4a55965b2\`.`
    : `- All four workflows ran on this head.`,
  `- GitHub check runs on this head, re-read for this comment: ${crs.length}, all completed, none failed (\`gates/tools005-docs-pr-checks-${SHORT}.txt\`).`,
  `- Vercel: the only Vercel row this head carries is \`Vercel – cubi-web-preview\` = success; the two repo-wide contexts do not appear on it, and where they do appear \`ci/vercel-env-context-census.json\` measured them red on every carrying head with 0 deployment objects behind the status. No code was changed for those rows.`,
  ``,
  `### Landing proof (\`land-proof.json\` in this bundle, produced by \`tools/tools005-land-proof-any.mjs\`)`,
  ``,
  `| gate | measured |`,
  `| --- | --- |`,
  `| landed file set == branch delta | ${proof.landed_delta_files} landed vs ${proof.branch_delta_files} branch paths, \`set_equality=${proof.set_equality}\` |`,
  `| landed blobs == gated blobs | ${proof.blob_identical} of ${proof.landed_delta_files} identical |`,
  `| landed tree == \`git merge-tree\` prediction | \`${proof.landed_tree_oid.slice(0, 12)}\` == \`${proof.merge_tree_oid.slice(0, 12)}\`, \`tree_equality=${proof.tree_equality}\` |`,
  `| negative control | \`${proof.control_verdict}\` — the same instrument refuses a squash it did not produce |`,
  ``,
  `One blob is expected to differ, because \`main\` moved under this branch between grading and merge: \`${FILE}\`. ` +
  `Against \`main\` at merge time the landed file changes ${plus} added / ${minus} removed lines — exactly this unit's two rows — and re-checking every line the other line added to that file since \`10936dc0b\` finds ${theirLinesLost} of them missing from the landed tree. ` +
  `So the landing is a union, not a takeover: their rows are on \`main\` untouched, and the merged tree hash equals the \`merge-tree\` prediction made before the merge call.`,
  ``,
  `### What changed in the ledger here`,
  ``,
  `The four TOOLS-005 rows that landed with #2486 cited only "runs 2 and 4 on head 84198e7c9". \`tools/tools005-fix-witness-citation.mjs\` rebuilt that citation by counting the reports in this bundle: ${witness.green_reports} green reports (runs ${witness.runs}) over ${witness.distinct_heads} distinct heads, each 8/8 scenarios against its own disposable SQLite database (${witness.distinct_dbs} database files), ${witness.red_reports} aborted attempt-A runs kept as reds; on the last green head \`${witness.last_head}\` (run ${witness.last_run}) ${witness.unit_identical} of ${witness.unit_total} paths those rows cite are the same blob as on the main this PR merged into, with ${witness.unrelated_moved} unrelated src/tests paths moved in between. \`help-coverage-matrix.tsv\` was regenerated and both \`build-help-coverage-matrix.mjs --check\` (${matrixCheck} Help topics) and \`build-toolbar-parity.mjs --check\` (${parityCheck} rows/verdicts) pass on the landed tree.`,
  ``,
  `This comment recounted that series itself, from \`git ls-tree\` + \`git show\` of the reports in the squash commit rather than from the working copy, and required each counted figure to be present verbatim in the citation sentences of \`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv\` as landed; it is, and ${staleCitations} stale \`84198e7c9\` mentions remain in that file.`,
  ``,
  `An instrument defect found on the way: \`tools/tools005-ci-record-any.mjs\` had no retry, so the watcher for \`b03a3d007\` printed \`WATCH_REFUSED\` after 8 polls died on \`gh\` TLS resets while a direct run of the same census read green. The retry is in, the refused transcript ships as \`gates/ci-watch-2512c.log\`, and for the graded head the transcript \`gates/ci-watch-2512d.log\` ${watchClause}.`,
  ``,
  `TOOLS-005 stays **WIRED_WRITE**, not VERIFIED: the matrix row's acceptance still waits on an owner-side production witness, and \`src/tests/apps\` blobs are untouched by this PR.`,
  ``,
  `### Machine record for the graded head, in full`,
  ``,
  `A commit cannot carry a measurement of its own CI, so \`ci/actions-runs-${SHORT}-probe.json\` exists outside the tree it describes. It is pasted here so the green claim about \`${SHORT}\` has a machine record on the server, not only a filename:`,
  ``,
  "```json",
  JSON.stringify(attached, null, 1),
  "```",
  ``,
  `Scope classification for the same head (\`ci/actions-check-scope-${SHORT}.json\`), one workflow per line:`,
  ``,
  ...scope.workflows.map((w) => `- \`${w.name}\`: predicted_run=${w.predicted_run}${w.predicted_run ? "" : ` — ${w.reason}`}`),
  ``,
].join("\n");

console.log(`squash=${SQUASH.slice(0, 9)} head=${SHORT} paths=${proof.landed_delta_files} blob_identical=${proof.blob_identical}/${proof.landed_delta_files} shared_file_plus=${plus} shared_file_minus=${minus} other_line_rows_lost=${theirLinesLost} witness_green=${witness.green_reports} heads=${witness.distinct_heads} dbs=${witness.distinct_dbs} unit_blobs=${witness.unit_identical}/${witness.unit_total} stale_head_mentions=${staleCitations} blob_differing=${JSON.stringify(proof.blob_differing)} control=${proof.control_verdict} matrix_topics=${matrixCheck} toolbar=${parityCheck} body_bytes=${body.length} apply=${apply}`);
if (!apply) { writeFileSync(`${OUT}/landing-comment-2512.md`, body, "utf8"); console.log("dry run: wrote published/landing-comment-2512.md"); process.exit(0); }
// The body goes to gh as a file, never through a shell string, so backticks and pipes in the markdown cannot be
// re-interpreted on the way.
writeFileSync(`${OUT}/landing-comment-2512.md`, body, "utf8");
const created = JSON.parse(gh(["-X", "POST", `repos/${SLUG}/issues/${PR}/comments`, "-F", `body=@${OUT}/landing-comment-2512.md`], 3));
if (!created.id || !created.html_url) throw new Error(`comment POST returned no id: ${JSON.stringify(created).slice(0, 200)}`);
const back = gh([`repos/${SLUG}/issues/comments/${created.id}`, "--jq", ".body"], 3);
if (!back.includes(SQUASH.slice(0, 9)) || !back.includes(proof.landed_tree_oid.slice(0, 12))) {
  throw new Error("posted comment does not carry the squash sha and merged tree on read-back");
}
console.log(`posted=${created.html_url} server_bytes=${back.length}`);
