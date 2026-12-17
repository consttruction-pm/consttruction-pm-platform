// Writes the landing sentences into this unit's two matrix rows: the capability row (115, 6 cells) and the
// delivery-log row (147, 4 cells).
//
// Like the other matrix passes in this bundle, the text is generated from the archived records, never typed:
// gates/tools005-landing-head.txt for the squash and its checks, land-proof.json for the blob identity of what
// actually moved, gates/tools005-ci-final-head-landing.txt for the delta between the graded head and the tip, and
// gates/tools005-ci-web-flake-4a55965b2.txt for the one check that needed a rerun. Each row is counted the way the
// renderer counts (escaped pipes are text), and the three committed readers run before the pass reports success.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const FILE = `${ROOT}/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`;
const rd = (p) => readFileSync(`${ROOT}/${BUNDLE}/${p}`, "utf8").replace(/\r\n/g, "\n");
const need = (p) => { if (!existsSync(`${ROOT}/${BUNDLE}/${p}`)) throw new Error(`missing ${p}`); return rd(p); };
const f = (s, re, l) => { const m = s.match(re); if (!m) throw new Error(`${l} not readable (${re})`); return m[1]; };

const lh = need("gates/tools005-landing-head.txt");
const lp = JSON.parse(need("land-proof.json"));
const lptr = need("gates/tools005-ci-final-head-landing.txt");
const flake = need("gates/tools005-ci-web-flake-4a55965b2.txt");

if (f(lh, /^pr=2486 state=(\w+)/m, "PR state") !== "MERGED") throw new Error("PR #2486 is not recorded as merged");
if (f(lh, /squash_on_origin_main=(\w+)/, "on main") !== "yes") throw new Error("the landing commit is not on main");
if (f(lh, /squash_is_squash_single_parent=(\w+)/, "single parent") !== "true") throw new Error("the landing commit is not a squash");
if (f(lh, /all_success=(\w+)/, "census success") !== "true") throw new Error("checks on the merged head are not green");
if (lp.set_equality !== true || lp.tree_equality !== true) throw new Error("land-proof does not show an exact landing");
if (lp.control_verdict !== "control_rejected_as_expected") throw new Error(`vacuous control: ${lp.control_verdict}`);
if (f(lptr, /delta_non_docs_paths=(\d+)/, "delta") !== "0") throw new Error("code sits above the graded head");
if (f(flake, /rerun_conclusion=(\w+)/, "rerun conclusion") !== "success") throw new Error("the web rerun is not green, so the checks are not green");

const squash = f(lh, /squash_short=(\w{9})/, "squash short");
const mainBefore = f(lh, /main_before_short=(\w{9})/, "main before short");
const mergedHead = f(lh, /merged_head=(\w{40})/, "merged head");
const runs = f(lh, /^runs=(\d+) jobs=/m, "runs");
const jobs = f(lh, /jobs=(\d+) total_job_steps=/, "jobs");
const steps = f(lh, /total_job_steps=(\d+)/, "steps");
const measured = (lh.match(/measured_utc=(\S+)/) || [null, "unset"])[1];
const landed = String(lp.landed_delta_files);
const blobs = String(lp.blob_identical);
const graded = f(lptr, /graded_head=(\w{9})/, "graded head");
const delta = f(lptr, /delta_paths_above_graded_head=(\d+)/, "delta paths");
const branchPaths = f(lptr, /branch_paths_vs_merge_base=(\d+)/, "branch paths");
const m10Paths = f(lh, /branch_paths_at_merge10_tip=(\d+)/, "branch paths at merge-10 tip");
const controlTip = `${lp.branch_tip.slice(0, 9)}~1`;
const attempt = f(flake, /attempt_now=(\d+)/, "rerun attempt");

const SHARED =
  `Landed by squash as \`${squash}\` over main \`${mainBefore}\` from the merged head \`${mergedHead.slice(0, 9)}\`, ` +
  `which is the head the checks graded green (${runs} runs, ${jobs} jobs, ${steps} steps, \`all_success=true\`, measured ${measured}), ` +
  `so no commit moved after the last gate. `;

const CAP =
  `The \`web\` leg needed one rerun of the same commit (attempt ${attempt}) after \`WAIT_TIMEOUT: schedule flyout opens\` ` +
  `on a byte-identical \`apps\` tree; \`gates/tools005-ci-web-flake-4a55965b2.txt\` attributes it, and no code changed to chase it; and `;

const DEL =
  `Proof in \`land-proof.json\`: ${landed} landed files equal the branch delta with \`set_equality=true\` and ${blobs} blobs ` +
  `byte-identical to the trees the gates ran against, while the same verifier pointed at \`${controlTip}\` returns ` +
  `\`${lp.control_verdict}\` rather than agreeing. Between the CI-graded head \`${graded}\` and the tip that landed, ` +
  `\`gates/tools005-ci-final-head-landing.txt\` measures \`${delta}\` paths with \`0\` outside \`docs/\` ` +
  `(\`${branchPaths}\` branch paths against the merge base, where the merge-10 pointer counted \`${m10Paths}\`), and \`src\`, \`tests\` ` +
  `and \`apps\` hash identical across that span. `;

const EDITS = [
  { anchor: "the Postgres half is proven by the live pytest legs, not the browser, `docs/workspace/evidence/tools005-summary-periods-2026-12-16/`. |", add: SHARED + CAP },
  { anchor: "Evidence bundle `docs/workspace/evidence/tools005-summary-periods-2026-12-16/`. |", add: SHARED + DEL },
];

let src = readFileSync(FILE, "utf8").replace(/\r\n/g, "\n");
const already = src.includes(`Landed by squash as \`${squash}\``);
if (!already) {
  if ((src.match(/Landed by squash as/g) || []).length) throw new Error("a landing sentence exists with a different sha — re-read the row before appending");
  for (const e of EDITS) {
    const hits = src.split("\n").filter((l) => l.includes(e.anchor)).length;
    if (hits !== 1) throw new Error(`anchor must sit on exactly one line, found ${hits} for "${e.anchor.slice(0, 46)}…"`);
    src = src.replace(e.anchor, e.add + e.anchor);
  }
  writeFileSync(FILE, src, "utf8");
} else {
  // Re-running the pass must still measure the rows and refresh the witness; only the write is skipped.
  console.log("rows already carry the landing sentences — verifying and rewriting the witness only");
}

const lines = src.split("\n");
const cells = (l) => (l.match(/(?<!\\)\|/g) || []).length - 1;
const shape = [];
for (const e of EDITS) {
  // locate by the whole inserted text: the two rows share a preamble, so a prefix match found row 115 twice and
  // never measured the delivery row. tools/tools005-matrix-landing-validate.mjs repeats this check independently.
  const hits = lines.map((l, i) => [l, i]).filter(([l]) => l.includes(e.add)).map(([, i]) => i);
  if (hits.length !== 1) throw new Error(`inserted text must sit on exactly one line, found ${hits.length}`);
  const idx = hits[0];
  let sep = -1;
  for (let i = idx; i >= 0; i--) if (/^\|[\s:|-]+$/.test(lines[i])) { sep = i; break; }
  if (sep < 0) throw new Error(`no separator above the patched row on line ${idx + 1}`);
  const rc = cells(lines[idx]), hc = cells(lines[sep - 1]), sc = cells(lines[sep]);
  if (rc !== hc || rc !== sc) throw new Error(`row ${idx + 1} renders ${rc} cells vs header ${hc} / separator ${sc}`);
  shape.push({ line: idx + 1, cells: rc });
}
if (new Set(shape.map((s) => s.line)).size !== shape.length) throw new Error("two patched rows resolved to the same line");
const tableLines = lines.filter((l) => l.trim().startsWith("|")).length;
const markers = lines.filter((l) => /^(<<<<<<<|=======$|>>>>>>>)/.test(l)).length;
if (markers) throw new Error(`${markers} conflict markers left in the file`);

let pytestExit = 0, tally = "";
try {
  const o = execFileSync("py", ["-3", "-m", "pytest", "-q", "-p", "no:randomly",
    "tests/p6/test_public_page_proof_parity.py", "tests/test_tracking_layout_model.py", "tests/test_tracking_layout_store.py"],
    { cwd: ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  tally = (o.match(/\d+ passed[^\r\n]*/) || ["unparsed"])[0];
} catch (e) {
  pytestExit = e.status || 1;
  tally = (String(e.stdout || "").match(/\d+ passed[^\r\n]*|\d+ failed[^\r\n]*/) || ["unparsed"])[0];
}

const note = [
  "# Landing patch witness for the acceptance matrix, generated by tools/patch-tools005-matrix-landing.mjs",
  `written=${new Date().toISOString().replace(/\.\d+Z$/, "Z")}`,
  `squash=${squash} main_before=${mainBefore} merged_head=${mergedHead}`,
  `landing_files=${landed} blob_identical=${blobs} set_equality=${lp.set_equality} tree_equality=${lp.tree_equality}`,
  `control=${lp.control_verdict} control_branch_tip=${controlTip}`,
  `graded_head=${graded} delta_paths=${delta} delta_non_docs=0 branch_paths=${branchPaths}`,
  `web_rerun_attempt=${attempt} web_rerun_conclusion=${f(flake, /rerun_conclusion=(\w+)/, "rerun")}`,
  `patched_rows=${shape.map((s) => `line${s.line}:${s.cells}cells`).join(", ")} table_lines=${tableLines} conflict_markers=${markers}`,
  `tally="${tally}" pytest_exit=${pytestExit}`,
  "",
].join("\n");
writeFileSync(`${ROOT}/${BUNDLE}/gates/tools005-matrix-landing-patch.txt`, note, "utf8");
console.log(`patched ${shape.length} rows ${shape.map((s) => s.line + "/" + s.cells).join(" ")} table_lines=${tableLines} pytest_exit=${pytestExit} tally="${tally}"`);
if (pytestExit !== 0) process.exit(66);
