// Writes gates/tools005-landing-head.txt: the record that PR #2486 landed, from a squash, on the checks this
// branch's own tip was graded green on. Runs after the merge; refuses if the graded head is not the merged head.
//
// The three instruments the closeout chain keeps apart are: gates/tools005-ci-final-head.txt (what Actions graded,
// measured at merge 10's tip), gates/tools005-ci-final-head-landing.txt (the same delta at the pushed tip), and this
// file (the merge GitHub actually performed). A commit cannot name itself, so no earlier file may state the squash sha.
//
// usage: node tools005-landing-head-gen.mjs
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const BRANCH = "tools/tools-005-summary-service";
const GRADED = "bb702fb6c";
const TIP = "4a55965b2";
const OUT = `${ROOT}/${BUNDLE}/gates/tools005-landing-head.txt`;
if (existsSync(OUT)) { console.error(`REFUSE: ${BUNDLE}/gates/tools005-landing-head.txt already exists`); process.exit(65); }

const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const gh = (a) => execFileSync("gh", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const f = (s, re, l) => { const m = s.match(re); if (!m) throw new Error(`${l} not readable (${re})`); return m[1]; };
const rd = (p) => readFileSync(`${ROOT}/${BUNDLE}/${p}`, "utf8").replace(/\r\n/g, "\n");

const landPtr = rd("gates/tools005-ci-final-head-landing.txt");
const tipFull = f(landPtr, /landing_tip=(\w{40})/, "landing tip");
if (tipFull.slice(0, 9) !== TIP) throw new Error(`landing pointer names ${tipFull.slice(0, 9)}, expected ${TIP}`);
if (f(landPtr, /delta_non_docs_paths=(\d+)/, "non-docs delta") !== "0") throw new Error("non-docs paths sit above the graded head");

const census = JSON.parse(rd(`ci/actions-runs-${TIP}.json`));
if (census.head !== tipFull) throw new Error(`census names ${census.head.slice(0, 9)}, not the landing tip`);
if (census.all_completed !== true || census.all_success !== true) throw new Error(`landing tip census is not green (completed=${census.all_completed} success=${census.all_success})`);
if (census.unit_gate_names_absent_on_this_head.length) throw new Error(`a cited workflow never ran on the landing tip: ${census.unit_gate_names_absent_on_this_head.join(", ")}`);

const viewed = JSON.parse(gh(["pr", "view", "2486", "--repo", SLUG, "--json", "state,mergeCommit,mergedAt,headRefOid,baseRefName,title,additions,deletions,changedFiles", "-q", "."]));
const pr = {
  state: viewed.state,
  headRefOid: viewed.headRefOid,
  baseRefName: viewed.baseRefName,
  title: viewed.title,
  merge_commit: viewed.mergeCommit && viewed.mergeCommit.oid,
  merged_at: viewed.mergedAt,
  pr_additions: viewed.additions,
  pr_deletions: viewed.deletions,
  pr_changed_files: viewed.changedFiles,
};
if (pr.state !== "MERGED") throw new Error(`PR #2486 is ${pr.state}, not MERGED`);
if (pr.headRefOid !== tipFull) throw new Error(`the merged PR head ${String(pr.headRefOid).slice(0, 9)} is not the graded tip ${TIP}`);
const squash = pr.merge_commit;
if (!squash) throw new Error("the merged PR carries no merge commit sha");

try {
  git(["-c", "http.version=HTTP/1.1", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=600", "fetch", "origin", "main", "--quiet"]);
} catch (e) {
  // The host drops fetch-pack mid-transfer on this connection. The objects are already local (the squash resolves
  // and reads as a commit below), so a refused fetch may not stand between the record and the proof.
  console.log(`note=fetch origin main failed (${String(e.message).split("\n")[0]}); continuing on the local refs`);
}
if (git(["cat-file", "-t", squash]) !== "commit") throw new Error(`squash ${squash.slice(0, 9)} does not resolve locally`);
const onMain = (() => { try { git(["merge-base", "--is-ancestor", squash, "origin/main"]); return "yes"; } catch { return "no"; } })();
if (onMain !== "yes") throw new Error(`squash ${squash.slice(0, 9)} is not an ancestor of origin/main`);
const mainBefore = git(["rev-parse", `${squash}^`]);
const squashParents = git(["rev-list", "--parents", "-n", "1", squash]).split(/\s+/).slice(1);
if (squashParents.length !== 1) throw new Error(`landing commit has ${squashParents.length} parents, so it is not a squash`);
const predicted = git(["merge-tree", "--write-tree", mainBefore, tipFull]).split(/\r?\n/)[0].trim();
const treeEq = git(["rev-parse", `${squash}^{tree}`]) === predicted;

const vPath = `ci/vercel-status-${TIP}.json`;
let vline = "vercel_record=absent";
if (existsSync(`${ROOT}/${BUNDLE}/${vPath}`)) {
  const vc = JSON.parse(rd(vPath));
  const row = (vc.heads || []).find((h) => (h.short || "").slice(0, 9) === TIP);
  const st = row && (row.vercel_statuses || [])[0];
  vline = row && st ? `vercel_combined=${row.combined_state} vercel_state=${st.state} vercel_at=${st.created_at} vercel_target=${st.target_url}` : "vercel_record=no_row_for_tip";
}

const green = census.runs.filter((r) => r.conclusion === "success").map((r) => r.name);
const L = [];
L.push("# Landing record for PR #2486 (TOOLS-005), generated by tools/tools005-landing-head-gen.mjs");
L.push(`# written ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} - every value read from an archived record or from gh on the merged PR`);
L.push("");
L.push(`pr=2486 state=${pr.state} base=${pr.baseRefName} merged_at=${pr.merged_at} title=${pr.title}`);
L.push(`pr_record_totals=${pr.pr_additions} added / ${pr.pr_deletions} deleted across ${pr.pr_changed_files} files (GitHub's own PR record)`);
L.push(`branch=${BRANCH}`);
L.push(`merged_head=${tipFull}`);
L.push(`squash_commit=${squash}`);
L.push(`squash_short=${squash.slice(0, 9)}`);
L.push(`main_before=${mainBefore}`);
L.push(`main_before_short=${mainBefore.slice(0, 9)}`);
L.push(`main_tip_now=${git(["rev-parse", "origin/main"])}`);
L.push(`squash_is_squash_single_parent=${squashParents.length === 1}`);
L.push(`squash_on_origin_main=${onMain}`);
L.push(`squash_tree_equals_merge_tree_prediction=${treeEq}`);
L.push(`branch_paths_vs_merge_base=${git(["diff", "--name-only", git(["merge-base", mainBefore, tipFull]), tipFull]).split("\n").filter(Boolean).length}`);
const underTip = git(["rev-parse", `${tipFull}~1`]);
const underPaths = git(["diff", "--name-only", mainBefore, underTip]).split("\n").filter(Boolean);
L.push(`merge10_tip=${underTip}`);
L.push(`branch_paths_at_merge10_tip=${underPaths.length}`);
L.push(`branch_paths_at_landing_tip=${git(["diff", "--name-only", mainBefore, tipFull]).split("\n").filter(Boolean).length}`);
L.push("");
L.push("# the checks the merged head carried (archived in ci/actions-runs-" + TIP + ".json)");
L.push(`graded_head=${GRADED} landing_tip=${TIP} delta_non_docs_paths=${f(landPtr, /delta_non_docs_paths=(\d+)/, "delta")}`);
L.push(`runs=${census.run_count} jobs=${census.jobs.length} total_job_steps=${census.total_job_steps} all_completed=${census.all_completed} all_success=${census.all_success} measured_utc=${census.measured_utc}`);
L.push(`green_names=${green.join(", ")}`);
for (const r of census.runs) L.push(`  run name=${r.name} conclusion=${r.conclusion} status=${r.status} run_id=${r.run_id}`);
L.push(vline);
L.push("");
L.push("# what the squash shipped, counted against the merge base GitHub used");
const files = git(["diff", "--name-only", mainBefore, squash]).split("\n").filter(Boolean);
const short = git(["diff", "--shortstat", mainBefore, squash]);
const mAdd = short.match(/(\d+) insertions?\(\+\)/);
const mDel = short.match(/(\d+) deletions?\(-\)/);
const gitShort = [mAdd ? Number(mAdd[1]) : 0, mDel ? Number(mDel[1]) : 0];
const areas = {};
for (const p of files) areas[p.split("/").slice(0, p.startsWith("docs/") ? 4 : 2).join("/")] = (areas[p.split("/").slice(0, p.startsWith("docs/") ? 4 : 2).join("/")] || 0) + 1;
L.push(`landed_files=${files.length}`);
L.push(`landed_non_docs=${files.filter((p) => !p.startsWith("docs/")).length}`);
for (const [k, v] of Object.entries(areas).sort((a, b) => b[1] - a[1]).slice(0, 12)) L.push(`  area ${k}=${v}`);
L.push("");
// cross-check the local measurement against the two independent records written beside it
const landed = existsSync(`${ROOT}/${BUNDLE}/ci/pr-2486-landed-files.json`) ? JSON.parse(rd("ci/pr-2486-landed-files.json")) : null;
if (landed) {
  if (landed.merge_commit_sha !== squash) throw new Error(`the landed-file census names merge commit ${landed.merge_commit_sha}, not ${squash}`);
  if (landed.unique_paths !== files.length) throw new Error(`GitHub's file rows (${landed.unique_paths}) disagree with git (${files.length})`);
  L.push(`api_file_census_paths=${landed.unique_paths} api_census_merge_commit=${String(landed.merge_commit_sha).slice(0, 9)} api_pr_totals=+${landed.additions}/-${landed.deletions} matches_git_shortstat=${landed.additions === gitShort[0] && landed.deletions === gitShort[1]}`);
  L.push(`git_shortstat=${gitShort[0]} added / ${gitShort[1]} deleted across ${files.length} files (git diff --shortstat main-before..squash)`);
}
const lp = existsSync(`${ROOT}/${BUNDLE}/land-proof.json`) ? JSON.parse(rd("land-proof.json")) : null;
if (lp) {
  if (lp.squash_commit !== squash) throw new Error(`land-proof.json names ${lp.squash_commit}, not ${squash}`);
  if (lp.blob_differing.length) throw new Error(`land-proof.json reports ${lp.blob_differing.length} differing blobs`);
  if (lp.control_verdict !== "control_rejected_as_expected") throw new Error(`land-proof control is ${lp.control_verdict}`);
  L.push(`land_proof_blobs=${lp.blob_identical}/${lp.landed_delta_files} land_proof_set_equality=${lp.set_equality} land_proof_tree_equality=${lp.tree_equality} control=${lp.control_verdict}`);
}
L.push("");
L.push("Land-proof for the blob identity of every one of those files, plus a planted-mismatch control, sits in");
L.push("land-proof.json beside this record.");
writeFileSync(OUT, L.join("\n") + "\n", "utf8");
console.log(`wrote=${BUNDLE}/gates/tools005-landing-head.txt squash=${squash.slice(0, 9)} main_before=${mainBefore.slice(0, 9)} on_main=${onMain} tree_eq=${treeEq} landed=${files.length}`);
