// Scopes two sentences written while merge 10's tip was the branch tip, so they cannot be read as claims about the
// head that landed. 721 was true of `e224d6eca`; the landing tip carries 736, and the difference must be shown to be
// docs-only rather than asserted. Every number here is measured or read from gates/tools005-landing-head.txt.
//
// usage: node tools005-scope-stale-paths.mjs
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = `${ROOT}/docs/workspace/evidence/tools005-summary-periods-2026-12-16`;
const MATRIX = `${ROOT}/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`;
const SUMMARY = `${BUNDLE}/summary.md`;

const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).replace(/\r\n/g, "\n").trim();
const rd = (p) => readFileSync(p, "utf8").replace(/\r\n/g, "\n");
const f = (s, re, l) => {
  const m = s.match(re);
  if (!m) throw new Error(`${l} not readable (${re})`);
  return m[1];
};

const lh = rd(`${BUNDLE}/gates/tools005-landing-head.txt`);
const m10 = f(lh, /branch_paths_at_merge10_tip=(\d+)/, "merge-10 branch paths");
const landing = f(lh, /branch_paths_at_landing_tip=(\d+)/, "landing branch paths");
const m10Tip = f(lh, /merge10_tip=(\w{40})/, "merge-10 tip");
const mainBefore = f(lh, /main_before=(\w{40})/, "main before");
const landingTip = f(lh, /merged_head=(\w{40})/, "merged head");

// The gap must be real and docs-only, measured, not assumed. Set arithmetic, not a raw tip-to-tip count: paths the
// docs commit *modified* (the matrix, the summary, one gate) sit in both branch deltas, so a tip-to-tip diff is
// larger than the census difference and proves nothing on its own.
const setOf = (ref) => new Set(git(["diff", "--name-only", mainBefore, ref]).split("\n").filter(Boolean));
const m10Set = setOf(m10Tip);
const landingSet = setOf(landingTip);
const newPaths = [...landingSet].filter((p) => !m10Set.has(p));
const gonePaths = [...m10Set].filter((p) => !landingSet.has(p));
const between = git(["diff", "--name-only", m10Tip, landingTip]).split("\n").filter(Boolean);
const touchedOutsideDelta = between.filter((p) => !landingSet.has(p));
const nonDocs = between.filter((p) => !p.startsWith("docs/"));
const extra = Number(landing) - Number(m10);
if (newPaths.length !== extra) throw new Error(`${newPaths.length} paths join the branch delta but the census says ${extra}`);
if (gonePaths.length) throw new Error(`${gonePaths.length} paths leave the branch delta between the tips: ${gonePaths.slice(0, 5).join(", ")}`);
if (touchedOutsideDelta.length) throw new Error(`${touchedOutsideDelta.length} tip-to-tip paths sit outside the landed delta: ${touchedOutsideDelta.slice(0, 5).join(", ")}`);
if (nonDocs.length) throw new Error(`${nonDocs.length} non-docs paths sit between merge 10's tip and the landing tip: ${nonDocs.slice(0, 5).join(", ")}`);

// negative control: the same arithmetic against a wrong "merge 10 tip" (one commit earlier) must refuse, so a
// passing run above is measured rather than vacuous.
const controlTip = git(["rev-parse", `${m10Tip}~1`]);
const controlSet = setOf(controlTip);
const controlNew = [...landingSet].filter((p) => !controlSet.has(p));
const controlGone = [...controlSet].filter((p) => !landingSet.has(p));
const controlRefused = controlNew.length !== extra || controlGone.length > 0;
if (!controlRefused) throw new Error("the planted control agreed, so the set arithmetic proves nothing");

const EDITS = [
  {
    file: SUMMARY,
    from: `shared with the 721 paths this branch changes. The merge is exactly its prediction`,
    to: `shared with the ${m10} paths this branch changed at merge 10's tip \`${m10Tip.slice(0, 9)}\` (the tip that landed carries ` +
      `\`${landing}\`, the extra ${extra} all under \`docs/\`). The merge is exactly its prediction`,
  },
  {
    file: MATRIX,
    from: `none of them is among the 721 paths this branch changes (\`overlap_with_branch_paths=0\`)`,
    to: `none of them is among the ${m10} paths this branch changed at merge 10's tip (\`overlap_with_branch_paths=0\`; ` +
      `the tip that landed carries \`${landing}\`, the extra ${extra} all under \`docs/\`)`,
  },
];

const report = [];
for (const e of EDITS) {
  const src = rd(e.file);
  const hits = src.split(e.from).length - 1;
  if (hits !== 1) throw new Error(`anchor must match exactly once, found ${hits} in ${e.file.split("/").pop()}`);
  writeFileSync(e.file, src.replace(e.from, e.to), "utf8");
  const after = rd(e.file);
  if (!after.includes(e.to)) throw new Error(`replacement missing after write in ${e.file}`);
  if (after.includes(e.from)) throw new Error(`the stale sentence survived in ${e.file}`);
  report.push({ file: e.file.split("/").pop(), replaced: 1, file_bytes_before: src.length, file_bytes_after: after.length });
}

const out = [
  "# Stale-path scoping for the landing round, generated by tools/tools005-scope-stale-paths.mjs",
  `written=${new Date().toISOString().replace(/\.\d+Z$/, "Z")}`,
  `merge10_tip=${m10Tip.slice(0, 9)} branch_paths_at_merge10_tip=${m10}`,
  `landing_tip=${landingTip.slice(0, 9)} branch_paths_at_landing_tip=${landing} extra=${extra}`,
  `paths_added_to_the_branch_delta=${newPaths.length} paths_removed_from_it=${gonePaths.length} (set difference of the two branch deltas)`,
  `paths_modified_between_tips=${between.length - newPaths.length} tip_to_tip_paths_outside_the_landed_delta=${touchedOutsideDelta.length}`,
  `paths_between_tips=${between.length} non_docs_between=${nonDocs.length} (measured by git diff --name-only, all under docs/)`,
  `main_before=${mainBefore.slice(0, 9)}`,
  `negative_control_tip=${controlTip.slice(0, 9)} control_added=${controlNew.length} control_removed=${controlGone.length} verdict=${controlRefused ? "control_rejected_as_expected" : "CONTROL_INCONCLUSIVE"}`,
  ...report.map((r) => `replaced ${r.file}: 1 anchor, bytes ${r.file_bytes_before} -> ${r.file_bytes_after}`),
  "",
].join("\n");
writeFileSync(`${BUNDLE}/gates/tools005-scope-stale-paths.txt`, out, "utf8");
console.log(out.split("\n").slice(1, 6).join("\n"));
console.log(`replacements=${report.length}`);
