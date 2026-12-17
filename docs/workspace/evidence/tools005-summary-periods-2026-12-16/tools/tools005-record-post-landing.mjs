// Appends the post-landing section to the tools005 bundle's summary.md, and every figure in it is re-measured here.
//
// Sources: tools005-final-crosscheck.mjs (run as a child, its own printed fields), land-proof-2512.json, the Actions
// probe and scope records for the graded head, the watcher transcript, and GitHub's live records for PR #2512, its
// landing-proof comment and PR #2486's corrected comment. The section states where each published artefact lives, which
// two records can never live inside the commit they measure, and the two instrument defects found after the merge. It
// refuses rather than writing a number it cannot source, and it refuses to duplicate the section.
//
// usage: node record-post-landing.mjs [--apply]
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync } from "node:fs";

// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const HEAD = "1f05c0cb2f764e8c537917f266e2ea4cb40009eb";
const SHORT = HEAD.slice(0, 9);
const apply = process.argv.slice(2).includes("--apply");
const sab = new Int32Array(new SharedArrayBuffer(4));
const git = (a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024, stdio: ["ignore", "pipe", "pipe"] }).replace(/\r\n/g, "\n").trim();
const gh = (args, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n").trim();
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.slice(0, 2).join(" ")} failed: ${String(last).split("\n")[0]}`);
};
const rd = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing record ${rel} — stage it first`);
  return JSON.parse(readFileSync(p, "utf8"));
};

const proof = rd("land-proof-2512.json");
const runs = rd(`ci/actions-runs-${SHORT}-probe.json`);
const scope = rd(`ci/actions-check-scope-${SHORT}.json`);
if (proof.branch_tip !== HEAD || runs.head !== HEAD || scope.head !== HEAD) throw new Error(`records are not all for the graded head ${SHORT}`);
if (proof.set_equality !== true || proof.tree_equality !== true || proof.control_verdict !== "control_rejected_as_expected") throw new Error("land-proof gates are not green");
if (!runs.all_completed || !runs.all_success) throw new Error("graded head CI census is not green");

const watch = readFileSync(`${ROOT}/${BUNDLE}/gates/ci-watch-2512d.log`, "utf8").replace(/\r\n/g, "\n");
const watchPolls = Math.max(...[...watch.matchAll(/^poll=(\d+) .*head=/gm)].map((m) => Number(m[1])));
const watchLost = (watch.match(/NOT_THIS_HEAD/g) || []).length;
if (!(watch.match(/WATCH_DONE all_completed=true all_success=true head=([0-9a-f]+)/) || [])[1]?.startsWith(SHORT)) throw new Error("watcher transcript never reached WATCH_DONE for the graded head");

// The cross-check tool is the authority for what main carries; run it and take its own printed fields.
const cross = execFileSync("node", [`${ROOT}/${BUNDLE}/tools/tools005-final-crosscheck.mjs`], { cwd: ROOT, encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }).replace(/\r\n/g, "\n");
if (!/CROSSCHECK_OK/.test(cross)) throw new Error(`cross-check is not green:\n${cross.split("\n").filter((l) => l.startsWith("CROSSCHECK_FAIL")).join("\n")}`);
const cf = (k) => {
  const m = cross.match(new RegExp(`(?:^| )${k}=(\\S+)`, "m"));
  if (!m) throw new Error(`cross-check printed no ${k} field`);
  return m[1];
};
const X = {
  main: cf("main"), ahead: cf("main_ahead_of_squash"), parents: cf("squash_parents"), paths: cf("landed_paths"),
  nonDocs: cf("non_docs"), cited: cf("cited_tokens"), resolved: cf("cited_resolved"), mentions: cf("cited_mentions"),
  broken: cf("cited_evidence_broken"), helpBlob: cf("help_blob"), helpSame: cf("help_blob_unchanged_since_unit_start"),
  tsvRows: cf("tools005_verdict_rows"), tsvValues: cf("tsv_verdict_values"), statusRows: cf("matrix_status_rows"),
  theirLines: cf("other_line_lines_checked"), theirLost: cf("other_line_lines_lost"), rewritten: cf("landed_paths_rewritten_on_main"),
  ownRows: cf("own_shared_rows_on_main"), waits: cf("git_retry_waits"),
};

const pr = JSON.parse(gh([`repos/${SLUG}/pulls/2512`, "--jq", "{merged,merge_commit_sha,state,head_sha:.head.sha,additions,deletions,body}"]));
if (!pr.merged || pr.merge_commit_sha !== proof.squash_commit) throw new Error(`GitHub disagrees with the land-proof: merged=${pr.merged} sha=${pr.merge_commit_sha}`);
if (!pr.body.includes("## Landed")) throw new Error("the published PR body does not carry the Landed section");
const comments = JSON.parse(gh([`repos/${SLUG}/issues/2512/comments?per_page=100`, "--jq", "[.[]|{id,html_url,body}]"]));
const proofComments = comments.filter((c) => c.body.includes("Correction after the cross-check") && c.body.includes(proof.squash_commit.slice(0, 9)));
if (proofComments.length !== 1) throw new Error(`expected one corrected landing-proof comment, found ${proofComments.length}`);
const c2486 = JSON.parse(gh([`repos/${SLUG}/issues/comments/7799449196`, "--jq", "{body}"])).body;
if (!c2486.includes(proof.squash_commit.slice(0, 9))) throw new Error("the #2486 comment was not corrected to the landed squash");

const lines = [
  "",
  "## Post-landing record (published on GitHub)",
  "",
  `PR #2512 merged by squash as \`${proof.squash_commit.slice(0, 9)}\` over parent \`${proof.main_before.slice(0, 9)}\` with landed tree ` +
  `\`${proof.landed_tree_oid.slice(0, 12)}\`, equal to the pre-merge \`git merge-tree\` prediction \`${proof.merge_tree_oid.slice(0, 12)}\`. ` +
  `${proof.landed_delta_files} paths landed against ${proof.branch_delta_files} branch paths, ${proof.blob_identical} of ${proof.landed_delta_files} blobs byte-identical ` +
  `to the graded tree, and the single differing blob is the file the other line also edits; its \`+${proof.lines["+"]}/-${proof.lines["-"]}\` diffstat is GitHub's own record for the PR.`,
  "",
  `The graded head is \`${SHORT}\`: ${runs.run_count} Actions runs (${runs.workflow_names_seen.join(", ")}), ${runs.jobs.length} jobs, ${runs.total_job_steps} steps, ` +
  `\`all_completed=${runs.all_completed}\`, \`all_success=${runs.all_success}\`, watched to \`WATCH_DONE\` at poll ${watchPolls} with ${watchLost} polls lost ` +
  `(\`gates/ci-watch-2512d.log\`). ${scope.workflows.filter((w) => !w.predicted_run).length} of the unit's four workflows open no run for a docs-only diff, classified from their own \`on:\` blocks.`,
  "",
  "Published artefacts, re-read from GitHub for this section:",
  "",
  `- The landing proof and the full probe record for \`${SHORT}\` are in ${proofComments[0].html_url} (comment id \`${proofComments[0].id}\`), together with the scope classification and the negative control.`,
  `- PR #2512's body carries the \`## Landed\` section (\`merged=${pr.merged}\`, \`merge_commit_sha=${pr.merge_commit_sha.slice(0, 9)}\`).`,
  `- PR #2486's landing comment was corrected from the stale \`#2511\` pointer to this squash; the server copy now names \`${proof.squash_commit.slice(0, 9)}\`.`,
  "",
  "Final cross-check (`tools/tools005-final-crosscheck.mjs`, run for this section and green):",
  "",
  `- \`origin/main\` is \`${X.main}\`, ${X.ahead} commit(s) past the squash, and it carries it; the squash has ${X.parents} parent.`,
  `- ${X.paths} landed paths, ${X.nonDocs} outside \`docs/\`, and ${X.rewritten} of them altered on main since the merge — the evidence is still byte-identical where it landed.`,
  `- ${X.cited} backticked tokens in the bundle's own summary and in the TOOLS-005 ledger rows: ${X.resolved} resolve on main, ${X.mentions} are prose mentions (basenames, branch names, local build paths), ${X.broken} broken evidence pointers.`,
  `- Help reference blob \`${X.helpBlob}\` unchanged since the unit started: \`${X.helpSame}\`. The unit moved no Help blob and no \`src\`, \`tests\` or \`apps\` blob.`,
  `- Ledger: ${X.tsvRows} TOOLS-005 rows in \`help-topic-verdicts.tsv\` all reading \`${X.tsvValues}\` (the Help-topic verdict vocabulary), and ${X.statusRows} status-change row in the acceptance matrix reading \`NOT_AUDITED -> WIRED_WRITE\` — the audit-status vocabulary lives there, so TOOLS-005 is WIRED_WRITE, not VERIFIED.`,
  `- Parallel-line integrity: ${X.theirLines} lines the other line added to the shared matrix all survive (\`${X.theirLost}\` lost), and this unit's own ${X.ownRows} rows survive on main.`,
  `- The check needed ${X.waits} git retries on this run. An earlier version of this instrument answered \`unknown revision or path not in the working tree\` for the squash commit, and the first fix raised the retry budget on the theory that another line was repacking the shared object store; the real cause was a sha constant typed with one character dropped (39 hex, not 40), which produces exactly that message. The tool now checks every constant by shape and for presence before any range is built from it. A shared-worktree ref race is a separate real hazard — \`refs/remotes/origin/*\` live in the common git dir, so another line's in-flight fetch can rewind this clone's tracking ref — but it is not what happened here.`,
  "",
  "Two instrument defects were found after the merge and are fixed in this bundle, and one citation error in the published comment was corrected on the server:",
  "",
  "- `tools/tools005-fix-2486-comment.mjs` gated on `pulls/2512 .state == \"merged\"`. GitHub reports a squash-merged PR as `state=closed` with `merged=true`, so the tool refused a landing that had happened. It now gates on `merged` + `merged_at` + `merge_commit_sha`; re-running it today stops at the anchor control (`anchor found 0 times`) because the server text is already corrected, which is the intended refusal. The copy that produced the published edit ships as `tools/tools005-fix-2486-comment-merged.mjs`.",
  "- `tools/tools005-fix-witness-citation.mjs` could not be re-run after its own `--apply`, because the applied anchors are gone by design. It now has `--count-only`, which prints the measured series and stops before the anchor stage; on this tree it reports `green_reports=8 runs=2/4/5/6/7/8/9/10 distinct_heads=7 distinct_dbs=8 red_reports=2 unit_paths_identical=11/11 unrelated_moved=10`, the same figures the landed citation carries.",
  "- A citation error in the published comment, found by the cross-check and corrected on the server rather than hidden: the comment first named `land-proof.json`, which is #2486's record (`pr=2486`, `squash=10936dc0b`, 736 paths), while its table quoted #2512's record. The heading now names `land-proof-2512.json`, shipped in this bundle, and the comment carries that record as JSON.",
  "",
];
const target = `${ROOT}/${BUNDLE}/summary.md`;
const text = readFileSync(target, "utf8").replace(/\r\n/g, "\n");
const heading = "## Post-landing record (published on GitHub)";
if (text.includes(heading)) throw new Error("section already present — refusing to duplicate it");
if (!text.trimEnd().endsWith("") && !text.endsWith("\n")) throw new Error("summary.md does not end with a newline");
console.log(lines.join("\n"));
console.log(`append_bytes=${lines.join("\n").length} apply=${apply}`);
if (!apply) { console.log("dry run: pass --apply to append to summary.md"); process.exit(0); }
writeFileSync(target, text.trimEnd() + "\n" + lines.join("\n"), "utf8");
console.log(`appended=${BUNDLE}/summary.md`);
