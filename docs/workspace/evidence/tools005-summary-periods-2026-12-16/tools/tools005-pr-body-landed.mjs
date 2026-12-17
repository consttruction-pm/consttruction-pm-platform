// Appends the landing section to PR #2512's body and edits the PR. Run after the squash, from the records that tie
// to the final graded head: the measured body produced by tools005-fix-pr-body-2512.mjs is the input, GitHub's own PR
// record supplies merged/merge_commit_sha, git supplies the parent, tree and path count, the probe JSON supplies the
// Actions census, and the issue-comments API supplies the landing-proof comment link. Nothing is typed: a missing or
// disagreeing record stops the tool instead of publishing a remembered number. It also repairs heading spacing so the
// markdown renders (CommonMark needs a blank line before a heading) and refuses to write twice.
//
// usage: node pr-body-2512-landed.mjs [--apply]
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";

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
const apply = process.argv.slice(2).includes("--apply");
const sab = new Int32Array(new SharedArrayBuffer(4));
const git = (a) => execFileSync("git", ["-C", ROOT, ...a], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }).replace(/\r\n/g, "\n").trim();
const gh = (args, tries = 5) => {
  let last = "";
  for (let i = 0; i < tries; i++) {
    const r = spawnSync("gh", ["api", ...args], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
    if (r.status === 0) return r.stdout.replace(/\r\n/g, "\n").trim();
    last = r.stderr;
    Atomics.wait(sab, 0, 0, 5000);
  }
  throw new Error(`gh api ${args.join(" ")} failed: ${String(last).split("\n")[0]}`);
};

const OUT = `${ROOT}/${BUNDLE}/published`;
mkdirSync(OUT, { recursive: true });
const srcFile = `${OUT}/pr-body-2512-measured.md`;
if (!existsSync(srcFile)) throw new Error("run tools005-fix-pr-body-2512.mjs first — no measured body to extend");
let body = readFileSync(srcFile, "utf8").replace(/\r\n/g, "\n").trimEnd();
if (/^## Landed$/m.test(body)) throw new Error("body already carries a Landed section — refusing to duplicate");
// A blank line before every ATX heading, which the section-splicing tool does not guarantee.
body = body.replace(/([^\n])\n(#{1,6} )/g, "$1\n\n$2");
if (!body.includes(HEAD.slice(0, 9))) throw new Error(`measured body does not name the graded head ${HEAD.slice(0, 9)}`);

const pull = JSON.parse(gh([`repos/${SLUG}/pulls/${PR}`, "--jq", "{merged,state,merge_commit_sha,additions,deletions,changedFiles,head_sha:.head.sha}"]));
if (!pull.merged) throw new Error(`PR is not merged (${pull.state}, merged=${pull.merged}) — nothing to record`);
const SQUASH = pull.merge_commit_sha;
if (!/^[0-9a-f]{40}$/.test(SQUASH)) throw new Error(`merge_commit_sha is not a sha: ${SQUASH}`);
if (pull.head_sha !== HEAD) throw new Error(`PR head moved off the graded ${HEAD.slice(0, 9)}: now ${pull.head_sha.slice(0, 9)}`);

const parent = git(["rev-parse", `${SQUASH}^`]);
const parents = git(["rev-list", "--parents", "-n", "1", SQUASH]).split(/\s+/).length - 1;
const tree = git(["rev-parse", `${SQUASH}^{tree}`]);
const paths = git(["diff", "--name-only", parent, SQUASH]).split("\n").filter(Boolean);
const nonDocs = paths.filter((p) => !p.startsWith("docs/"));
if (parents !== 1) throw new Error(`squash should have one parent, measured ${parents}`);
if (nonDocs.length) throw new Error(`${nonDocs.length} landed paths are outside docs/: ${nonDocs.slice(0, 5).join(", ")}`);
// Fetch main before quoting it: a stale local ref would turn "main carries the squash" into a claim about the past.
git(["fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"]);
const mainNow = git(["rev-parse", "origin/main"]);
const aheadOfSquash = Number(git(["rev-list", "--count", `${SQUASH}..origin/main`]));
let mainCarriesSquash = false;
try { git(["merge-base", "--is-ancestor", SQUASH, "origin/main"]); mainCarriesSquash = true; } catch { mainCarriesSquash = false; }
if (!mainCarriesSquash) throw new Error(`origin/main ${mainNow.slice(0, 9)} does not contain the squash ${SQUASH.slice(0, 9)}`);
// The bundle the record lives in must actually be on main, otherwise the PR body would cite files nobody can read.
const bundleOnMain = git(["ls-tree", "-r", "--name-only", `origin/main`, `${BUNDLE}/`]).split("\n").filter(Boolean);
if (!bundleOnMain.length) throw new Error(`the evidence bundle is not on origin/main (${BUNDLE})`);
const recordOnMain = (p) => bundleOnMain.includes(`${BUNDLE}/${p}`);
const citedRecords = [
  `ci/actions-runs-${HEAD.slice(0, 9)}-probe.json`,
  `ci/actions-check-scope-${HEAD.slice(0, 9)}.json`,
  "ci/vercel-env-context-census.json",
  "tools/tools005-land-proof-any.mjs",
  "tools/tools005-fix-witness-citation.mjs",
];
const missingRecords = citedRecords.filter((p) => !recordOnMain(p));

const runs = JSON.parse(readFileSync(`${ROOT}/${BUNDLE}/ci/actions-runs-${HEAD.slice(0, 9)}-probe.json`, "utf8"));
if (runs.head !== HEAD || !runs.all_completed || !runs.all_success) throw new Error(`probe record is not a green census of ${HEAD.slice(0, 9)}: head=${runs.head.slice(0, 9)} completed=${runs.all_completed} success=${runs.all_success}`);
const crs = JSON.parse(gh([`repos/${SLUG}/commits/${HEAD}/check-runs?per_page=50`, "--jq", "[.check_runs[]|{name,status,conclusion}]"]));
const crDirty = crs.filter((c) => !(c.status === "completed" && (c.conclusion === "success" || c.conclusion === null)));
if (!crs.length || crDirty.length) throw new Error(`graded head check runs are not clean: ${JSON.stringify(crDirty).slice(0, 300)}`);

// The landing-proof comment is the machine record for this head; find its server URL by content, not by memory.
const comments = JSON.parse(gh([`repos/${SLUG}/issues/${PR}/comments?per_page=100`, "--jq", "[.[]|{id,html_url,body}]"]));
const proofComment = comments.filter((c) => c.body.includes(SQUASH) && c.body.includes("Landing proof"));
if (proofComment.length !== 1) throw new Error(`expected exactly one landing-proof comment carrying ${SQUASH.slice(0, 9)}, found ${proofComment.length}`);

const section = [
  "",
  "## Landed",
  "",
  `Squash-merged as \`${SQUASH.slice(0, 9)}\` (\`${SQUASH}\`) over the single parent \`${parent.slice(0, 9)}\`, landed tree \`${tree.slice(0, 12)}\`. ` +
  `\`origin/main\` was \`${mainNow.slice(0, 9)}\` when this section was written. ` +
  `${paths.length} paths landed (\`git diff --name-only ${parent.slice(0, 9)} ${SQUASH.slice(0, 9)}\`), ${nonDocs.length} of them outside \`docs/\`; ` +
  `GitHub's own diffstat for the PR at head \`${HEAD.slice(0, 9)}\` reads +${pull.additions}/-${pull.deletions}; its changed-files counter ${pull.changedFiles === null ? "still reads null for this squash" : `reads ${pull.changedFiles}`}. ` +
  `\`origin/main\` is ${aheadOfSquash === 0 ? "exactly this commit" : `${aheadOfSquash} commits ahead of it`}, and \`git merge-base --is-ancestor\` confirms main carries the squash.`,
  "",
  `The head that was graded is the PR head itself, \`${HEAD.slice(0, 9)}\`: ${runs.runs.length} Actions runs ` +
  `(${runs.runs.map((r) => `\`${r.name}\` ${r.conclusion}`).join(", ")}), ${runs.jobs.length} jobs, ${runs.total_job_steps} steps, ` +
  `\`all_completed=${runs.all_completed}\`, \`all_success=${runs.all_success}\`, plus ${crs.length} check runs re-read now and all clean. ` +
  `Its full probe record, the file-set / blob-identity / tree-equality gates and the negative control are in ${proofComment[0].html_url}.`,
  "",
  `Of the ${citedRecords.length} record paths this body and its comment name, ${citedRecords.length - missingRecords.length} are in the bundle on \`origin/main\`` +
  (missingRecords.length
    ? `; ${missingRecords.length} are not — ${missingRecords.map((p) => `\`${p.split("/").pop()}\``).join(", ")} — because a commit cannot carry a measurement of its own CI, so the probe record is pasted as JSON in that comment and the scope record is quoted there one workflow per line.`
    : "."),
  "",
  "TOOLS-005 stays **WIRED_WRITE**, not VERIFIED: the row's acceptance still needs an owner-side production witness, and no `src`, `tests` or `apps` blob moved here.",
  "",
].join("\n");
body = body + "\n" + section;

writeFileSync(`${OUT}/pr-body-2512-final.md`, body, "utf8");
console.log(`squash=${SQUASH.slice(0, 9)} parent=${parent.slice(0, 9)} tree=${tree.slice(0, 12)} paths=${paths.length} non_docs=${nonDocs.length} main_ahead=${aheadOfSquash} records_on_main=${citedRecords.length - missingRecords.length}/${citedRecords.length} runs=${runs.runs.length} jobs=${runs.jobs.length} steps=${runs.total_job_steps} check_runs=${crs.length} proof_comment=${proofComment[0].id} bytes=${body.length} apply=${apply}`);
if (!apply) { console.log("dry run: wrote published/pr-body-2512-final.md"); process.exit(0); }
const r = spawnSync("gh", ["pr", "edit", PR, "--repo", SLUG, "--body-file", `${OUT}/pr-body-2512-final.md`], { cwd: ROOT, encoding: "utf8" });
if (r.status !== 0) throw new Error(`gh pr edit failed: ${String(r.stderr || r.stdout).split("\n").slice(-2).join(" ")}`);
const back = gh([`repos/${SLUG}/pulls/${PR}`, "--jq", ".body"]);
for (const needle of [SQUASH.slice(0, 9), tree.slice(0, 12), proofComment[0].html_url]) {
  if (!back.includes(needle)) throw new Error(`server body is missing "${needle}" after the edit`);
}
console.log(`edited server_bytes=${back.length} contains_squash=true contains_tree=true contains_comment_link=true`);
