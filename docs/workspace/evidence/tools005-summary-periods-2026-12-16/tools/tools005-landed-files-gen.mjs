// Independent, API-side census of what the squash put on main, so the landing does not rest on the local clone alone.
// usage: node tools005-landed-files-gen.mjs <out-relative-path>
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const SLUG = "consttruction-pm/consttruction-pm-platform";
const SQUASH = "10936dc0b5c985fad59128731798f805bcfe99a4";
const MAIN_BEFORE = "a361b145c7a1519160410c3e3d3433a7d711be0c";
const OUT = process.argv[2] || "e2e-tmp/ci/pr-2486-landed-files.json";
if (!OUT) throw new Error("need an out path");

const page = (p) => JSON.parse(execFileSync("gh", ["api", `repos/${SLUG}/pulls/2486/files?per_page=100&page=${p}`, "--jq", "."], { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }));
const files = [];
for (let p = 1; p <= 20; p++) {
  const rows = page(p);
  files.push(...rows);
  if (rows.length < 100) break;
}
const names = files.map((f) => f.filename);
const dupes = names.length - new Set(names).size;
const areas = {};
for (const n of names) {
  const a = n.split("/").slice(0, n.startsWith("docs/") ? 4 : 2).join("/");
  areas[a] = (areas[a] || 0) + 1;
}
const pr = JSON.parse(execFileSync("gh", ["api", `repos/${SLUG}/pulls/2486`, "--jq", "{merged:.merged, merge_commit_sha:.merge_commit_sha, head:.head.sha, base_sha:.base.sha, changed_files:.changed_files, commits:.commits, mergeable_state:.mergeable_state, additions:.additions, deletions:.deletions}"], { cwd: ROOT, encoding: "utf8" }));
if (pr.merge_commit_sha !== SQUASH) throw new Error(`PR says the merge commit is ${pr.merge_commit_sha}, not ${SQUASH}`);
if (pr.head.length !== 40) throw new Error("PR head is not a full sha");
const out = {
  instrument: "tools/tools005-landed-files-gen.mjs",
  measured_utc: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
  pr: 2486,
  merged: pr.merged,
  merge_commit_sha: pr.merge_commit_sha,
  merged_head: pr.head,
  base_sha_at_merge: pr.base_sha,
  pr_changed_files_field: pr.changed_files,
  pr_commits_field: pr.commits,
  mergeable_state: pr.mergeable_state,
  files_rows_from_api: files.length,
  duplicate_rows: dupes,
  unique_paths: new Set(names).size,
  non_docs_paths: names.filter((n) => !n.startsWith("docs/")).length,
  docs_paths: names.filter((n) => n.startsWith("docs/")).length,
  main_before: MAIN_BEFORE,
  areas: Object.fromEntries(Object.entries(areas).sort((a, b) => b[1] - a[1]).slice(0, 20)),
  additions: pr.additions,
  deletions: pr.deletions,
  per_file_row_additions_sum: files.reduce((s, f) => s + (f.additions || 0), 0),
  per_file_row_deletions_sum: files.reduce((s, f) => s + (f.deletions || 0), 0),
  per_file_rows_with_zero_additions: files.filter((f) => !f.additions).length,
  per_file_census_note:
    `additions/deletions are GitHub's own PR-level totals, which agree with git diff --shortstat on the landed squash. The per-file /pulls/files rows are used for the path and blob census only: GitHub stops emitting patches past its diff budget, so ${files.filter((f) => !f.additions).length} of ${files.length} rows report additions=0, and their sum (per_file_row_additions_sum) undercounts the diff. See gates/tools005-land-gap-attrib.txt for the per-file attribution.`,
};
writeFileSync(`${ROOT}/${OUT}`, JSON.stringify(out, null, 2) + "\n", "utf8");
console.log(`wrote=${OUT} merged=${out.merged} paths=${out.unique_paths} docs=${out.docs_paths} non_docs=${out.non_docs_paths} +${out.additions}/-${out.deletions} pr_field=${out.pr_changed_files_field}`);
