#!/usr/bin/env node
/**
 * Acceptance-matrix row TOOLS-005: NOT_AUDITED -> WIRED_WRITE, with the baseline half of the row's
 * own claim left explicitly unproven (it becomes unit TOOLS-005b) and the "Not VERIFIED" sentence in
 * the house form. Field 6 of the pipe-split line is the status cell.
 */

import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const NEW_STATUS = ` WIRED_WRITE (TOOLS-005, witnessed on \`84198e7c9\`): the Options-tab section is durable project state - \`SummarizePeriods\` on the preferences row (\`src/construction_pm/p6_summarize_periods.py:152-159\`, defaults at :85-89), the missing column added by migration step 53 (\`src/construction_pm/deployment/migrations.py:1108\`), validated on write and returned with the modes it implies (\`src/construction_pm/administration_persistence.py:686,:720-721\`) through the \`administration/preferences\` pair (\`src/construction_pm/http/project_lifecycle_routes.py:7315,:7323\`), readable on the project-read scope and editable only with the Edit Admin Preferences privilege (\`src/construction_pm/administration_api.py:210,:1606-1621\`, which is what Help's "if you have administrator rights" names) - painted in Tools > Admin Preferences with Help's own labels (\`apps/web/src/workspace-administration.ts:4836-4855\`) and honoured by a run, which buckets its time-phased rows through \`rollup_periods\` into \`project_summary_periods\` on both stores (SQLite \`src/construction_pm/summarize_persistence.py:112\`, Postgres DDL \`src/construction_pm/summarize_postgres.py:51-84\` mounted by step 54 at \`src/construction_pm/deployment/migrations.py:1419\`) and prints them back in the same dialog (\`apps/web/src/workspace-dialogs.ts:2674\`). **Not VERIFIED:** the baseline half of this row's claim is unproven - "select the baseline you want to use to summarize baseline project data" (printed page 11 of 31, register page 433) has no summarizer path and is carried as unit TOOLS-005b - the run stays synchronous because no job service type calls the summarizer (unit TOOLS-004), and clearing By calendar does not leave the old spreads as G57530-01 p. 41 describes. Witness \`apps/web/e2e/tools005-summary-periods-v26.mjs\`: 8/8 scenarios on two separate disposable SQLite databases, \`docs/workspace/evidence/tools005-summary-periods-2026-12-16/\`. `;

const raw = readFileSync(PATH, "utf8");
const eol = raw.includes("\r\n") ? "\r\n" : "\n";
const lines = raw.split(/\r?\n/);
const hits = lines
  .map((line, index) => ({ line, index }))
  .filter(({ line }) => line.startsWith("| TOOLS-005 "));
if (hits.length !== 1) throw new Error(`expected one TOOLS-005 row, found ${hits.length}`);

const cells = hits[0].line.split("|");
if (cells.length !== 8) throw new Error(`unexpected column count ${cells.length - 2}`);
const before = cells[6];
if (!before.trim().startsWith("NOT_AUDITED")) throw new Error(`status cell is not NOT_AUDITED: ${before.slice(0, 60)}`);
if (!before.includes("summarize.py:70")) throw new Error("expected the stale summarize.py:70 claim in the cell");
cells[6] = NEW_STATUS;
const after = cells.join("|");
if (after.includes("\r")) throw new Error("stray CR");
lines[hits[0].index] = after;
writeFileSync(PATH, lines.join(eol), "utf8");
console.log(`row ${hits[0].index + 1} status: NOT_AUDITED -> WIRED_WRITE (${before.length} -> ${NEW_STATUS.length} chars)`);
