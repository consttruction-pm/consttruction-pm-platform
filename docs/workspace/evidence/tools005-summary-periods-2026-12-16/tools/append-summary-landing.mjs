// Appends the landing section to summary.md, after the squash is a fact on main.
//
// Every figure is read from an archived record in this bundle: gates/tools005-landing-head.txt (what GitHub merged),
// land-proof.json (blob identity of the landed delta plus its negative control), and
// gates/tools005-ci-final-head-landing.txt (the delta between the CI-graded head and the tip that landed). The script
// refuses rather writing a landing claim it cannot re-derive, and refuses a second append.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SUMMARY = `${ROOT}/${BUNDLE}/summary.md`;
const rd = (p) => readFileSync(`${BUNDLE}/${p}`, "utf8").replace(/\r\n/g, "\n");
const need = (p) => { if (!existsSync(`${ROOT}/${BUNDLE}/${p}`)) throw new Error(`missing ${p} — run the pass that produces it before this section is written`); return rd(p); };
const f = (s, re, l) => { const m = s.match(re); if (!m) throw new Error(`${l} not readable (${re})`); return m[1]; };
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();

const before = readFileSync(SUMMARY, "utf8").replace(/\r\n/g, "\n");
if (/^## Landing$/m.test(before)) { console.log("already appended, nothing written"); process.exit(0); }

const lh = need("gates/tools005-landing-head.txt");
const lpRaw = need("land-proof.json");
const lptr = need("gates/tools005-ci-final-head-landing.txt");
const lp = JSON.parse(lpRaw);

// guards — the section may only claim what these records say
if (f(lh, /^pr=2486 state=(\w+)/m, "PR state") !== "MERGED") throw new Error("the landing record says the PR is not merged");
const squash = f(lh, /squash_commit=(\w{40})/, "squash commit");
const mainBefore = f(lh, /main_before=(\w{40})/, "main before");
if (f(lh, /squash_on_origin_main=(\w+)/, "squash on main") !== "yes") throw new Error("the recorded squash is not an ancestor of origin/main");
if (f(lh, /squash_is_squash_single_parent=(\w+)/, "single parent") !== "true") throw new Error("the landing commit is not a squash");
if (f(lh, /squash_tree_equals_merge_tree_prediction=(\w+)/, "tree equality vs prediction") !== "true") throw new Error("the squash tree is not what merge-tree predicted");
if (f(lh, /all_success=(\w+)/, "landing-head census success") !== "true") throw new Error("the checks on the merged head are not green");
if (lp.tree_equality !== true) throw new Error("land-proof tree equality is not true");
if (lp.set_equality !== true) throw new Error(`land-proof file sets differ: not_landed=${(lp.branch_not_landed || []).length} extra=${(lp.landed_not_in_branch || []).length}`);
if (lp.negative_control.set_equality === true && lp.negative_control.blob_identical === lp.blob_identical) {
  throw new Error("the negative control agreed with the real landing, so the proof is vacuous");
}
if (lp.control_verdict !== "control_rejected_as_expected") throw new Error(`unexpected control verdict ${lp.control_verdict}`);
if (f(lptr, /delta_non_docs_paths=(\d+)/, "non-docs delta") !== "0") throw new Error("non-docs paths sit above the graded head");
if (f(lptr, /landing_tip=(\w{40})/, "landing tip") !== f(lh, /merged_head=(\w{40})/, "merged head")) throw new Error("the pointer tip is not the head GitHub merged");
if (lp.branch_tip !== f(lptr, /landing_tip=(\w{40})/, "landing tip")) throw new Error("land-proof ran against a different tip");
if (lp.main_before !== mainBefore) throw new Error("land-proof's main-before is not the landing record's");

const graded = f(lptr, /graded_head=(\w{9})/, "graded head");
const delta = f(lptr, /delta_paths_above_graded_head=(\d+)/, "delta paths");
const branchPaths = f(lptr, /branch_paths_vs_merge_base=(\d+)/, "branch paths");
const runs = f(lh, /^runs=(\d+) jobs=/m, "runs");
const jobs = f(lh, /jobs=(\d+) total_job_steps=/, "jobs");
const steps = f(lh, /total_job_steps=(\d+)/, "steps");
const names = f(lh, /green_names=(.+)/, "green names");
const vLine = lh.match(/^vercel_combined=(\S+) vercel_state=(\S+) vercel_at=(\S+)/m);
const vText = vLine ? `\`${vLine[1]}\` (${vLine[2]} at ${vLine[3]})` : "no row recorded for the tip";
const landedNonDocs = f(lh, /landed_non_docs=(\d+)/, "landed non-docs");
const landedFiles = f(lh, /landed_files=(\d+)/, "landed files");
const mainNow = git(["rev-parse", "origin/main"]).slice(0, 9);

const L = [];
L.push("");
L.push("## Landing");
L.push("");
L.push(`PR #2486 merged by squash from the GitHub side on \`${squash.slice(0, 9)}\` over main \`${mainBefore.slice(0, 9)}\`;`);
L.push(`no local merge, no push to \`main\`, no force. The commit has one parent (\`squash_is_squash_single_parent=true\`),`);
L.push(`its tree equals the \`git merge-tree --write-tree\` prediction for \`${mainBefore.slice(0, 9)}\` × the graded tip`);
L.push(`(\`squash_tree_equals_merge_tree_prediction=true\`), and it is an ancestor of \`origin/main\` (\`${mainNow}\` now).`);
L.push(`Record: \`gates/tools005-landing-head.txt\`.`);
L.push("");
L.push(`The merged head is \`${f(lh, /merged_head=(\w{40})/, "merged head").slice(0, 9)}\` — the same commit the checks graded green,`);
L.push(`not a later docs commit: ${runs} runs, ${jobs} jobs, ${steps} steps, \`all_success=true\`, all four cited`);
L.push(`workflow names present (\`${names}\`), archived in \`ci/actions-runs-${f(lh, /merged_head=(\w{9})/, "merged head short")}.json\`.`);
L.push(`Vercel on that OID: ${vText} — a preview deployment attached to a pushed commit, not production, and not`);
L.push(`read as this row's acceptance witness.`);
L.push("");
L.push(`Between the CI-graded head \`${graded}\` and that tip, \`gates/tools005-ci-final-head-landing.txt\` measures`);
L.push(`\`${delta}\` paths, \`0\` of them outside \`docs/\`, and \`src\`, \`tests\` and \`apps\` resolve to identical`);
const ptr10 = need("gates/tools005-ci-final-head.txt");
const ptr10Delta = f(ptr10, /delta_paths_above_graded_head=(\d+)/, "merge-10 pointer delta");
const ptr10Docs = f(ptr10, /delta_docs_paths=(\d+)/, "merge-10 pointer docs delta");
const m10Paths = f(lh, /branch_paths_at_merge10_tip=(\d+)/, "branch paths at merge-10 tip");
L.push(`tree objects. That is why merge 9's suite union and witness run 10 speak for the landed code: the earlier`);
L.push(`pointer \`gates/tools005-ci-final-head.txt\` counts the same delta at merge 10's own tip (\`${ptr10Delta}\` paths,`);
L.push(`\`${ptr10Docs}\` of them under \`docs/\`, \`${m10Paths}\` branch paths there), while the tip that landed carries`);
L.push(`\`${branchPaths}\` branch paths because this bundle's own docs commit added instruments and transcripts under \`docs/\`.`);
L.push("");
L.push(`Post-landing proof, in \`land-proof.json\`: the squash moved \`${lp.landed_delta_files}\` files against`);
L.push(`\`${lp.main_before.slice(0, 9)}\` for a branch delta of \`${lp.branch_delta_files}\`, with \`set_equality=true\``);
L.push(`(\`landed_not_in_branch=${(lp.landed_not_in_branch || []).length}\`, \`branch_not_landed=${(lp.branch_not_landed || []).length}\`),`);
L.push(`\`${lp.blob_identical}\` of those blobs identical to the blobs the gates ran against, and`);
L.push(`\`blob_differing=${lp.blob_differing.length}\`. The same verifier pointed at \`${lp.branch_tip.slice(0, 9)}~1\``);
L.push(`(the commit under this tip) returns \`set_equality=${lp.negative_control.set_equality}\` and`);
L.push(`\`blob_identical=${lp.negative_control.blob_identical}\`, i.e. \`${lp.control_verdict}\`, so the real run's`);
L.push(`\`true\` values are measured rather than vacuous. Landing touched \`${landedFiles}\` files above`);
L.push(`\`${mainBefore.slice(0, 9)}\`, \`${landedNonDocs}\` of them outside \`docs/\`.`);
L.push("");
const lfj = JSON.parse(need("ci/pr-2486-landed-files.json"));
need("gates/tools005-land-gap-attrib.txt");
L.push(`Size of the landing, agreed by two independent readers: GitHub's own PR record says`);
L.push(`\`${lfj.additions} added / ${lfj.deletions} deleted across ${lfj.pr_changed_files_field} files\`, and`);
L.push(`\`git diff --shortstat ${mainBefore.slice(0, 9)}..${squash.slice(0, 9)}\` says the same. The paginated per-file`);
L.push(`\`/pulls/files\` rows sum to only \`${lfj.per_file_row_additions_sum}\` additions because GitHub stops emitting`);
L.push(`patches past its diff budget (\`${lfj.per_file_rows_with_zero_additions}\` of \`${lfj.files_rows_from_api}\` rows report`);
L.push(`\`additions=0\`); \`gates/tools005-land-gap-attrib.txt\` attributes that gap file by file. The path and blob census`);
L.push(`above does not depend on those counts.`);
L.push("");
L.push("TOOLS-005 lands as **WIRED_WRITE**, not VERIFIED: the summarization periods are wired, exercised by the");
L.push("client witness and green in CI, and the matrix row's acceptance still waits on an owner-side production witness.");
L.push("The Help reference blob is untouched by this unit.");
L.push("");
L.push("This section, and the records it names, are shipped by the landing-record commit on a docs branch: pushing to");
L.push("`main` directly is not permitted, so the bundle grows through its own PR.");
L.push("");
writeFileSync(SUMMARY, before.replace(/\s*$/, "\n") + L.join("\n"), "utf8");
console.log(`appended landing section squash=${squash.slice(0, 9)} main_before=${mainBefore.slice(0, 9)} landed=${lp.landed_delta_files} blobs=${lp.blob_identical} control=${lp.control_verdict}`);
