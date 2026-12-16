// Docs half of the 55 -> 56 / 56 -> 57 move that merge 5 forced, in the shape patch-tools005-docs-renumber.mjs
// established for merge 4. Same rule as there: only statements about the tree as it is now are rewritten - the
// TOOLS-005 capability row's two citations in the matrix and the two live sentences in summary.md that describe
// where the column and the register are mounted. Historical paragraphs stay as written, because each reports the
// slot a leg measured at the instant it ran, and the merge-5 section of the summary says that out loud instead
// of editing the record.
//
// Nothing here is typed from memory: both migrations.py line numbers are re-measured from the checked-out tree,
// and every anchor must be unique or the script refuses.
import { execSync, execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const DRY = process.argv.includes("--dry");
process.chdir(ROOT);

const lineOf = (re) => {
  const out = execFileSync("git", ["grep", "-n", "-E", re, "--", "src/construction_pm/deployment/migrations.py"], { encoding: "utf8" });
  const hits = out.split(/\r?\n/).filter(Boolean);
  if (hits.length !== 1) throw new Error(`${re}: ${hits.length} hits in migrations.py, expected 1\n${hits.join("\n")}`);
  return Number(hits[0].split(":")[1]);
};
const PERIODS_BODY = lineOf("^def _initialize_summarize_periods\\(");
const REGISTER_STEP = lineOf('MigrationStep\\(57, "project-summary-register"');
const PERIODS_STEP = lineOf('^        "project-administration-summarize-periods",');
const STORE_STEP = lineOf('^        "summarize-store-registers",');

const EDIT = (path, edits) => {
  const raw = readFileSync(path, "utf8");
  const nl = raw.includes("\r\n") ? "\r\n" : "\n";
  let text = raw.replace(/\r\n/g, "\n");
  for (const e of edits) {
    const n = text.split(e.from).length - 1;
    if (n !== 1) throw new Error(`${path}: anchor found ${n}x, expected 1\n  ${e.from.slice(0, 90)}`);
    text = text.replace(e.from, e.to);
  }
  if (text.includes("${")) throw new Error(`${path}: a template placeholder survived the patch — use a template literal or concatenation, never "..." with ${"`"}${"{"}`);
  if (!DRY) writeFileSync(path, text.replace(/\n/g, nl));
  console.log(`${DRY ? "would patch" : "patched"} ${path}: ${edits.length} edits`);
};

EDIT(MATRIX, [
  {
    from: "the missing column added by migration step 55 (`src/construction_pm/deployment/migrations.py:1108`)",
    to: `the missing column added by migration step 56 (\`src/construction_pm/deployment/migrations.py:${PERIODS_BODY}\`)`,
  },
  {
    from: "mounted by step 56 at `src/construction_pm/deployment/migrations.py:1641`",
    to: `mounted by step 57 at \`src/construction_pm/deployment/migrations.py:${REGISTER_STEP}\``,
  },
]);

EDIT(`${BUNDLE}/summary.md`, [
  {
    from: "databases by migration step 55 (`src/construction_pm/deployment/migrations.py:1108`) and validated on",
    to: `databases by migration step 56 (\`src/construction_pm/deployment/migrations.py:${PERIODS_BODY}\`) and validated on`,
  },
  {
    // Instrument defect this repairs: patch-tools005-docs-renumber.mjs wrote this sentence with double quotes
    // around a string that contained ${REGISTER_STEP}, so the placeholder went into summary.md unexpanded and the
    // citation named a shell variable instead of a line of migrations.py (summary.md:39 in 39561ffd3). It stayed
    // invisible because the citation verifier only reads the PLAN it is handed, and that line is not in it. The
    // guard at the bottom of this script is what keeps it from happening again: any written text still holding
    // "${" is refused here, and the verifier now carries the line.
    from: "`summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 56\n  (`src/construction_pm/deployment/migrations.py:" + "$" + "{REGISTER_STEP}`) through",
    to: "`summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 57\n  (`src/construction_pm/deployment/migrations.py:" + REGISTER_STEP + "`) through",
  },
]);

console.log(`measured migrations.py: _initialize_summarize_periods=${PERIODS_BODY} step56_name=${PERIODS_STEP} step55_registration=${STORE_STEP} step57_registration=${REGISTER_STEP}`);
console.log(`head=${execSync("git rev-parse --short HEAD", { encoding: "utf8" }).trim()}`);
