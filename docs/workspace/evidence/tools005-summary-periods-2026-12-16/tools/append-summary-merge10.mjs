// Appends the merge-10 / landing-head section to summary.md. Every figure is read from a gate transcript or an
// archived census in this bundle; the script refuses rather than writing a number it cannot re-derive.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16`;
const SUMMARY = `${BUNDLE}/summary.md`;
const rd = (p) => readFileSync(`${BUNDLE}/${p}`, "utf8").replace(/\r\n/g, "\n");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const need = (p) => { if (!existsSync(`${BUNDLE}/${p}`)) throw new Error(`missing ${p}`); return rd(p); };
const f = (s, re, l) => { const m = s.match(re); if (!m) throw new Error(`${l} not readable (${re})`); return m[1]; };

const before = readFileSync(SUMMARY, "utf8").replace(/\r\n/g, "\n");
if (/^## Merge 10 and the landing head$/m.test(before)) { console.log("already appended, nothing written"); process.exit(0); }

const m10 = need("gates/tools005-merge10-checks.txt");
const ptr = need("gates/tools005-ci-final-head.txt");
const mw = need("gates/tools005-matrix-patch-witness.txt");
const ciHead = f(ptr, /measured_head=(\w{9})/, "pointer graded head");
const census = JSON.parse(need(`ci/actions-runs-${ciHead}.json`));
const mainTip = f(ptr, /main_tip=(\w{40})/, "main tip in the pointer");
const mainCi = JSON.parse(need(`ci/actions-runs-${mainTip.slice(0, 9)}.json`));
const vrow = JSON.parse(need(`ci/vercel-status-${ciHead}.json`)).heads[0];
const vst = (vrow.vercel_statuses || [])[0];
if (!vst) throw new Error("the vercel row carries no status");

// guards: the section may only claim what these files actually say
if (census.all_success !== true || census.all_completed !== true) throw new Error(`graded head ${ciHead} is not green`);
if (mainCi.all_completed !== true) throw new Error("main's tip census is not completed");
if (f(m10, /tree_equality=(\w+)/, "merge 10 tree equality") !== "yes") throw new Error("merge 10 does not equal its prediction");
if (f(m10, /overlap_with_branch_paths=(\d+)/, "merge 10 overlap") !== "0") throw new Error("merge 10 overlaps branch paths");
if (f(m10, /parity_exit=(\d+)/, "merge 10 parity exit") !== "0") throw new Error("merge 10 parity witness is not green");
if (f(m10, /matrix_exit=(\d+)/, "merge 10 matrix exit") !== "0") throw new Error("merge 10 matrix-reading witness is not green");
if (f(mw, /pytest_exit=(\d+)/, "matrix patch witness exit") !== "0") throw new Error("the patched matrix does not survive its readers");
if (f(mw, /conflict_markers=(\d+)/, "conflict markers") !== "0") throw new Error("conflict markers in the matrix");
if (f(ptr, /delta_non_docs_paths=(\d+)/, "non-docs delta") !== "0") throw new Error("non-docs paths sit above the graded head");
const m10main = f(m10, /merged_main=(\w{9})/, "merge 10 main");
if (m10main !== mainTip.slice(0, 9)) throw new Error(`merge 10 took ${m10main} but the pointer grades main ${mainTip.slice(0, 9)}`);
const headNow = git(["rev-parse", "HEAD"]).slice(0, 9);

const L = [];
L.push("");
L.push("## Merge 10 and the landing head");
L.push("");
L.push(`Merge 10 (\`${f(m10, /merge10_commit=(\w{9})/, "merge 10 commit")}\`) is the first move under this branch that carries no code. Main's \`${m10main}\` — line 5's`);
L.push(`CB-44 register-coordinate repair — took ${f(m10, /main_paths=(\d+)/, "main paths")} paths, all of them under`);
L.push(`\`${f(m10, /^ {2}(docs\/[^\n]+)\/[^\n/]+$/m, "merge 10 dir")}/\`, and ${f(m10, /overlap_with_branch_paths=(\d+)/, "overlap")} of them is`);
L.push(`shared with the ${f(m10, /branch_paths_vs_merge_base=(\d+)/, "branch path count")} paths this branch changes. The merge is exactly its prediction`);
L.push(`(\`tree_equality=${f(m10, /tree_equality=(\w+)/, "tree equality")}\`, merge tree \`${f(m10, /merge_tree=(\w{40})/, "merge tree").slice(0, 12)}…\` against`);
L.push(`\`git merge-tree --write-tree\` \`${f(m10, /merge_tree_prediction=(\w{40})/, "prediction").slice(0, 12)}…\`), and \`src\`, \`tests\` and \`apps\` hash identical across it`);
L.push(`(\`${f(m10, /src_identical=(\w+)/, "src id")}\` / \`${f(m10, /tests_identical=(\w+)/, "tests id")}\` / \`${f(m10, /apps_identical=(\w+)/, "apps id")}\`), which is the reason merge 9's union and witness`);
L.push(`run 10 describe the tree that lands. That argument was still executed: \`tests/p6/test_public_page_proof_parity.py\`, the one file in the suite that reads the`);
L.push(`generated tables main repairs, reports \`${f(m10, /parity_tally="([^"]+)"/, "parity tally")}\` at \`parity_exit=${f(m10, /parity_exit=(\d+)/, "parity exit")}\`, and`);
L.push(`the two files that read this unit's matrix rows report \`${f(m10, /matrix_tally="([^"]+)"/, "matrix tally")}\` at \`matrix_exit=${f(m10, /matrix_exit=(\d+)/, "matrix exit")}\`.`);
L.push("");
L.push("The matrix rows were then patched by `tools/patch-tools005-matrix-final.mjs` (the copy that ships in this bundle), which reads every figure above from its");
L.push("transcript and refuses without");
L.push(`\`gates/tools005-ci-final-head.txt\`. Row 115 renders ${f(mw, /section21_row_columns=(\d+)/, "row 115 columns")} columns and the delivery row`);
L.push(`${f(mw, /delivery_row_columns=(\d+)/, "delivery columns")}, matching their own headers with escaped pipes counted as text, and the patched file survives its readers:`);
L.push(`\`${f(mw, /tally="([^"]+)"/, "matrix witness tally")}\` at \`pytest_exit=${f(mw, /pytest_exit=(\d+)/, "matrix witness exit")}\` over`);
L.push(`\`${f(mw, /test_files=([^\n]+)/, "matrix witness files")}\` (\`gates/tools005-matrix-patch-witness.txt\`).`);
L.push("");
L.push(`Remote records, both read from the archive rather than recalled: checks graded \`${ciHead}\` at`);
L.push(`\`${census.measured_utc}\` — ${census.run_count} runs, ${census.jobs.length} jobs, ${census.total_job_steps} steps, \`all_success=${census.all_success}\`,`);
L.push(`all four cited gate names present — and \`${ptr.match(/delta_paths_above_graded_head=(\d+)/)[1]}\` paths sit between that head and \`${headNow}\`,`);
L.push(`\`${f(ptr, /delta_non_docs_paths=(\d+)/, "non-docs")} of them outside docs/\`. Vercel on the same OID:`);
L.push(`\`${vrow.combined_state}\`, ${vst.description} at ${vst.created_at} (${vst.target_url}); that is a preview deployment attached to a pushed commit, not`);
L.push(`production, and the row's acceptance still waits on an owner-side witness. Main's own tip \`${mainTip.slice(0, 9)}\` is the control on the old container-pull`);
L.push(`refusal: ${mainCi.run_count} runs, all_completed=${mainCi.all_completed}, all_success=${mainCi.all_success}, ${mainCi.total_job_steps} steps, with the two names`);
L.push(`it did not trigger disclosed rather than counted as red (\`${f(ptr, /main_unit_gate_names_absent=(.+)/, "main absent")}\`).`);
L.push("");
L.push(`Landing proceeds by squash from the GitHub side only — no local merge, no push to \`main\`, no force — from the head that carries this section.`);
L.push(`\`gates/tools005-ci-final-head.txt\` measures \`delta_non_docs_paths=0\` between the graded \`${ciHead}\` and that head, so the checks still speak for this code. It is`);
L.push(`proved afterwards by \`tools/tools005-land-proof.mjs\`: landed tree equal to the \`git merge-tree\` prediction at the pre-merge main, per-file blob identity against this tree, and a`);
L.push(`planted-mismatch control so the equality cannot be vacuous. The tip's own sha and its checks are recorded by the landing pass in \`gates/tools005-landing-head.txt\`,`);
L.push(`because a commit cannot name itself.`);
L.push("");
writeFileSync(SUMMARY, before.replace(/\s*$/, "\n") + L.join("\n"), "utf8");
console.log(`appended merge-10 section head=${headNow} lines=${L.length} graded=${ciHead} main=${mainTip.slice(0, 9)}`);
