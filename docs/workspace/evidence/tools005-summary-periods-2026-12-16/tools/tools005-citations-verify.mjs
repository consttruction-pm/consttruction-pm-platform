// Every path:line this unit's evidence cites, re-read from the tree that is actually checked out.
//
// Merges move line numbers: merge 2 shifted the administration routes and merge 3 shifted more. A citation
// that points at the wrong line is worse than no citation, so the ledger, the summary and the PR body are
// written from this output rather than from memory. Each entry names the string the line must contain;
// anything else is reported as a problem and the script exits 1.
import { existsSync, readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/";
const PLAN = [
  ["src/construction_pm/deployment/migrations.py", 1108, "def _initialize_summarize_periods"],
  ["src/construction_pm/deployment/migrations.py", 1439, "def _initialize_summary_register"],
  // The three registry-tail citations moved when merge 4 renumbered this unit's steps 54/55 to 55/56; the
  // verifier's own "first occurrence at" line is the source of these numbers, not memory.
  ["src/construction_pm/deployment/migrations.py", 1625, "external-application-dictionary"],
  ["src/construction_pm/deployment/migrations.py", 1637, "project-administration-summarize-periods"],
  ["src/construction_pm/deployment/migrations.py", 1641, "project-summary-register"],
  ["src/construction_pm/administration_persistence.py", 686, "self.summarize_periods.validate"],
  ["src/construction_pm/administration_persistence.py", 1714, "summarize_periods text not null default"],
  ["src/construction_pm/summarize.py", 382, "def rollup_periods"],
  ["src/construction_pm/summarize.py", 93, "note"],
  ["src/construction_pm/summarize.py", 437, "note"],
  ["src/construction_pm/summarize.py", 606, "note"],
  ["src/construction_pm/summarize_persistence.py", 314, "def write_period_rows"],
  ["src/construction_pm/summarize_persistence.py", 324, "overwrite the selected modes"],
  ["src/construction_pm/summarize_persistence.py", 336, "delete from project_summary_periods"],
  ["src/construction_pm/summarize_persistence.py", 286, "def bind_period_rows"],
  ["src/construction_pm/summarize_postgres.py", 113, "class PostgresProjectSummaryStore"],
  ["src/construction_pm/summarize_postgres.py", 438, "def summarize_register_status"],
  ["src/construction_pm/p6_summarize_periods.py", 153, "class SummarizePeriods"],
  ["src/construction_pm/p6_summarize_periods.py", 85, "DEFAULT"],
  ["src/construction_pm/administration_api.py", 77, "global.edit_admin_preferences"],
  ["src/construction_pm/administration_api.py", 214, "self._require_preference_write"],
  ["src/construction_pm/administration_api.py", 1717, "def _require_preference_write"],
  ["src/construction_pm/http/project_lifecycle_routes.py", 924, "PROJECT_READ"],
  ["src/construction_pm/http/project_lifecycle_routes.py", 7625, 'parts == ["preferences"]'],
  ["src/construction_pm/http/project_lifecycle_routes.py", 7633, 'parts == ["preferences"]'],
  ["src/construction_pm/http/project_lifecycle_routes.py", 7656, "def _stored_summarize_periods"],
  ["apps/web/src/workspace-administration.ts", 474, "export function parseSummarizePeriods"],
  ["apps/web/src/workspace-administration.ts", 5163, "summarizePeriods"],
  ["apps/web/src/workspace-administration.ts", 5195, "select summarization periods"],
  ["src/construction_pm/http/project_lifecycle_routes.py", 7750, "SummarizePeriods.merged"],
  ["apps/web/src/workspace-administration.ts", 7849, "Preferences saved."],
  ["apps/web/src/workspace-dialogs.ts", 2674, "summariz"],
  ["apps/web/src/workspace-summarize.ts", 788, "summariz"],
  ["apps/web/styles.css", 3953, "summarize"],
  ["apps/web/public/styles.css", 3953, "summarize"],
  ["apps/web/src/main.ts", 7099, "onPreferencesSaved"],
  ["apps/web/src/main.ts", 7470, "renderAppPreservingDrafts"],
];

const problems = [];
let checked = 0;
for (const [path, line, needle] of PLAN) {
  const file = ROOT + path;
  if (!existsSync(file)) {
    problems.push(`${path}: MISSING FILE`);
    continue;
  }
  const lines = readFileSync(file, "utf8").split(/\r?\n/);
  const text = (lines[line - 1] || "").toLowerCase();
  checked += 1;
  if (!text.includes(needle.toLowerCase())) {
    problems.push(`${path}:${line} does not contain "${needle}" — reads: ${(lines[line - 1] || "<empty>").trim().slice(0, 90)}`);
    // Show where the needle actually lives so the repair is a lookup, not a hunt.
    const at = lines.findIndex((l) => l.toLowerCase().includes(needle.toLowerCase()));
    if (at >= 0) problems.push(`    first occurrence at ${path}:${at + 1}: ${lines[at].trim().slice(0, 90)}`);
    else problems.push(`    no occurrence of "${needle}" anywhere in ${path}`);
  }
}
console.log(`citations_checked=${checked} problems=${problems.length}`);
for (const p of problems) console.log("  " + p);
process.exit(problems.length ? 1 : 0);
