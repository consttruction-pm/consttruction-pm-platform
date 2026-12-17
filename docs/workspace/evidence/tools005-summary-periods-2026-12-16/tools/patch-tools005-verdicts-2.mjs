#!/usr/bin/env node
/**
 * Second pass over the three TOOLS-005 parity rows: every source anchor in the first draft was
 * re-checked against the tree and several were wrong (there is no administration_preferences.py or
 * administration_store.py, migrations.py lives under deployment/, the client section is in
 * workspace-administration.ts / workspace-dialogs.ts rather than main.ts, and the write rule is the
 * "Edit Admin Preferences" privilege rather than "Administrator only"). This pass keeps the audit's
 * original Help quote bytes untouched on row 31 and replaces only the state sentences.
 */

import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";

const ROW31 = {
  key: ["12 Administration", "Defining Administrative Preferences (P6 Professional Only)", "Set global summarization options (P6 Professional Only)", "461"],
  marker: "CUBI Engineering stores the section",
  tail: "CUBI Engineering stores the section as durable project state. The four controls are the ``SummarizePeriods`` record (src/construction_pm/p6_summarize_periods.py:152-159) whose defaults are the ones Help prints for this tab - By calendar marked, WBS Level and Resource/Role Assignment Level both month, By financial period cleared (src/construction_pm/p6_summarize_periods.py:85-89, and the same sentence at ch.14 register p.108, pages.txt:33585-33634, which is also the field list _initialize_summarize_periods cites) - carried on the preferences row's own JSON cell (column DDL src/construction_pm/administration_persistence.py:1714, absent on a deployed database until migration step 53, src/construction_pm/deployment/migrations.py:1108), validated on write (:686, errors INVALID_ADMIN_SUMMARIZE_PERIODS at src/construction_pm/p6_summarize_periods.py:179,:395) and returned to the client with the modes it implies (:720-721). Reading rides the project-read scope and editing needs the Edit Admin Preferences privilege (src/construction_pm/administration_api.py:210 and _require_preference_write at :1606-1621, which enforces G57530-01 s4 p.36 through the privileges named at pp.61 and 66); the HTTP pair is GET/PUT .../administration/preferences (src/construction_pm/http/project_lifecycle_routes.py:7315,:7323). Tools > Admin Preferences paints the section with Help's own labels and rules (apps/web/src/workspace-administration.ts:4836-4855) and Tools > Summarize runs against the stored modes instead of a caller-supplied period: summarize_project hands them to rollup_periods (src/construction_pm/summarize.py:624,:665-671,:382-410), the rows land in project_summary_periods (relations at src/construction_pm/summarize_persistence.py:70,:91,:112; Postgres DDL src/construction_pm/summarize_postgres.py:51-84, mounted by migration step 54 at src/construction_pm/deployment/migrations.py:1419), and the same dialog prints the stored rows back (apps/web/src/workspace-dialogs.ts:2674). Still missing, so PARTIAL rather than MATCH: Help's p.41 sentence that clearing By calendar leaves the old spreads to remove by hand is inverted - a run replaces only the modes it rolled, modes_replaced at src/construction_pm/summarize_persistence.py:352 through apply_period_rows (:357) - and a By-financial-period choice with an empty dictionary downgrades to a note (SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY, src/construction_pm/summarize.py:93,:437) instead of refusing, with periods outside the dictionary dropped silently (:94,:606). Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 scenarios green on head 84198e7c9, runs 2 and 4 against separate disposable SQLite databases, records in docs/workspace/evidence/tools005-summary-periods-2026-12-16/. GAP stood from the 2026-12-05 s4 row-set correction until 2026-12-16; the spread-from-payload code it named is pre-existing main and is now at src/construction_pm/http/project_lifecycle_routes.py:9265 and src/construction_pm/p6_resource_spread_repository.py:62,:77. Row added 2026-12-05 by the s4 row-set correction: the topic is in G57530-01's contents (p.4) and in G57535-02 ch.12 s4, but this ledger never carried it, so it was never audited or counted (closure s8.3). Row corrected 2026-12-16 by TOOLS-005.",
};

const ROW34 = {
  key: ["11 Tools", "Summary Service", "Summary Service", "431"],
  verdict: "PARTIAL",
  whole: "Summaries are computed on read: group and WBS summary rows derive from the activity rows (apps/web/src/workspace-wbs-display.ts; apps/web/src/workspace-presentation.ts) and WBS-002 exercises rollup display (22/22). A stored rollup sits beside it: Tools > Summarize posts to /api/projects/<project>/p6/summarize and the store keeps the rolled rows, the Project Details > Settings state, and the spread rows in project_summary_rollup, project_summarize_state and project_summary_periods (src/construction_pm/summarize_persistence.py:70,:91,:112; Postgres src/construction_pm/summarize_postgres.py:51-84), bucketed by the summarization periods the administrator stored (TOOLS-005, src/construction_pm/summarize.py:624,:665-671). Missing part: Help makes the rollup an automation - 'Job services let you automate certain functions in P6 Professional. You can apply actuals, run a batch report, export projects, schedule projects, and summarize projects. Set up jobs in the Job Services dialog box by entering a job name, selecting a service type, and specifying when to run the job' (G57535-02 ch.11 register pp.434-436, pages.txt:23537-23543) - and CUBI has no job name, no schedule and no queue: the rollup runs synchronously when the administrator clicks, and the register stores the rows and stamp a run wrote, not a job's lifecycle. Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 green on head 84198e7c9, docs/workspace/evidence/tools005-summary-periods-2026-12-16/. PARTIAL stands; the evidence line was stale against main and was refreshed 2026-12-16 by TOOLS-005.",
};

const ROW35 = {
  key: ["11 Tools", "Summary Service", "Rolling up data with the summary service", "432"],
  verdict: "PARTIAL",
  whole: "Help ch.11 register p.432 walks the roll-up this procedure performs. The sentence that set GAP here - 'no job store, schedule or CLI/route rolls summaries in the background (search finds only reference-catalogue prose), so this procedure has no contract' - was already stale against main before this unit: the /api/projects/<project>/p6/summarize route, summarize_project's SQLite register and the client flow predate TOOLS-005, and help-toolbar-parity.tsv rows 127-129 already record Summarize, All Projects and Open Projects as MATCH witnessed by apps/web/e2e/summarize-v26.mjs on e79f1f220 (2026-12-13). What TOOLS-005 adds is the period half of the procedure, which is the part the topic is about: the run reads the stored 'Select summarization periods' section instead of a caller-supplied period key, buckets time-phased rows through rollup_periods keyed on mode, subject kind, interval and metric (src/construction_pm/summarize.py:382-410,:624,:665-671), replaces only the modes it rolled (src/construction_pm/summarize_persistence.py:352,:357), and the dialog prints the stored rows back (apps/web/src/workspace-dialogs.ts:2674). Still open, so PARTIAL rather than MATCH: no schedule or job store (ch.11 register pp.434-436), clearing By calendar does not remove the old spreads the way G57530-01 p.41 says it should, an empty financial-period dictionary downgrades to a note (src/construction_pm/summarize.py:93,:437) and out-of-range periods are dropped (src/construction_pm/summarize.py:94,:606), and 'In the Project Baseline field, select the baseline you want to use to summarize baseline project data' (ch.11 register p.433, pages.txt:23527-23532) has no summarizer path - carried as unit TOOLS-005b. Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 green on head 84198e7c9, runs 2 and 4 on separate disposable SQLite databases, docs/workspace/evidence/tools005-summary-periods-2026-12-16/. GAP corrected to PARTIAL 2026-12-16 by TOOLS-005.",
};

function patch() {
  const raw = readFileSync(PATH, "utf8");
  const eol = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.split(/\r?\n/);
  const trailer = lines[lines.length - 1] === "" ? lines.pop() : null;
  for (const spec of [ROW31, ROW34, ROW35]) {
    const hits = [];
    lines.forEach((line, index) => {
      const fields = line.split("\t");
      if (fields.length >= 6 && spec.key.every((value, i) => fields[i] === value)) hits.push(index);
    });
    if (hits.length !== 1) throw new Error(`row lookup failed for ${JSON.stringify(spec.key)}: ${hits.length}`);
    const fields = lines[hits[0]].split("\t");
    if (spec.marker) {
      const at = fields[5].indexOf(spec.marker);
      if (at < 0) throw new Error(`marker missing in row ${hits[0] + 1}`);
      fields[5] = fields[5].slice(0, at) + spec.tail;
    } else {
      fields[5] = spec.whole;
    }
    if (fields[5].includes("\t")) throw new Error("tab inside new evidence");
    const bad = [...new Set([...fields[5]].filter((ch) => ch.charCodeAt(0) > 127).map((ch) => `U+${ch.codePointAt(0).toString(16)}`))];
    if (spec.marker) console.log(`row ${hits[0] + 1} kept prefix of ${at_len(fields, spec)} chars; non-ascii codepoints in row: ${bad.join(" ") || "none"}`);
    else console.log(`row ${hits[0] + 1} rewritten; non-ascii codepoints: ${bad.join(" ") || "none"}`);
    fields[4] = spec.verdict ?? fields[4];
    lines[hits[0]] = fields.join("\t");
  }
  if (trailer !== null) lines.push(trailer);
  writeFileSync(PATH, lines.join(eol), "utf8");
  console.log(`pass 2 done, rows=${[ROW31, ROW34, ROW35].length}, eol=${JSON.stringify(eol)}`);
}

function at_len(fields, spec) {
  return fields[5].indexOf(spec.marker);
}

patch();
