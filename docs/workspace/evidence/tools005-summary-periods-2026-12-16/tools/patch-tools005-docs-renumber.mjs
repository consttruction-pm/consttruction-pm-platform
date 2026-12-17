// Docs half of the 54 -> 55 / 55 -> 56 move that merge 4 forced. Only statements about the tree as it is now
// are rewritten: the "what this unit changes" list in summary.md and the two citations in the matrix's
// TOOLS-005 capability row. Every historical paragraph stays as written, because it reports the slot a leg
// measured at the time it ran (the merge-2 section already says so out loud), and a note is appended in the
// merge-4 section instead of editing those sentences. Line numbers are re-measured from the merged
// migrations.py at run time, and the script refuses if an anchor is not unique.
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
const REGISTER_STEP = lineOf('MigrationStep\\(56, "project-summary-register"');
const PERIODS_STEP = lineOf('^        "project-administration-summarize-periods",');

const EDIT = (path, edits) => {
  const raw = readFileSync(path, "utf8");
  const nl = raw.includes("\r\n") ? "\r\n" : "\n";
  let text = raw.replace(/\r\n/g, "\n");
  for (const e of edits) {
    const n = text.split(e.from).length - 1;
    if (n !== 1) throw new Error(`${path}: anchor found ${n}x, expected 1\n  ${e.from.slice(0, 90)}`);
    text = text.replace(e.from, e.to);
  }
  if (!DRY) writeFileSync(path, text.replace(/\n/g, nl));
  console.log(`${DRY ? "would patch" : "patched"} ${path}: ${edits.length} edits`);
};

EDIT(MATRIX, [
  {
    from: "the missing column added by migration step 54 (`src/construction_pm/deployment/migrations.py:1108`)",
    to: `the missing column added by migration step 55 (\`src/construction_pm/deployment/migrations.py:${PERIODS_BODY}\`)`,
  },
  {
    from: "mounted by step 55 at `src/construction_pm/deployment/migrations.py:1610`",
    to: `mounted by step 56 at \`src/construction_pm/deployment/migrations.py:${REGISTER_STEP}\``,
  },
]);

EDIT(`${BUNDLE}/summary.md`, [
  {
    from: "databases by migration step 54 (`src/construction_pm/deployment/migrations.py:1108`) and validated on",
    to: `databases by migration step 55 (\`src/construction_pm/deployment/migrations.py:${PERIODS_BODY}\`) and validated on`,
  },
  {
    from: "`summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 55\n  (`src/construction_pm/deployment/migrations.py:1610`) through",
    to: "`summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 56\n  (`src/construction_pm/deployment/migrations.py:${REGISTER_STEP}`) through",
  },
]);

console.log(`measured migrations.py: _initialize_summarize_periods=${PERIODS_BODY} step55_name=${PERIODS_STEP} step56_registration=${REGISTER_STEP}`);
console.log(`head=${execSync("git rev-parse --short HEAD", { encoding: "utf8" }).trim()}`);
