#!/usr/bin/env node
/**
 * TOOLS-005 correction pass over help-topic-verdicts.tsv (three rows).
 *
 * Row 31 (ch.12 "Set global summarization options"): the GAP prose named code that this unit replaced,
 * so the anchor list is re-pointed at the current tree and the verdict moves GAP -> PARTIAL.
 * Row 34 ("Summary Service"): PARTIAL stands, but the "missing part" sentence no longer describes main.
 * Row 35 ("Rolling up data with the summary service"): GAP -> PARTIAL, with the pre-existing route,
 * register and 2026-12-13 witness attributed to main rather than claimed by this unit.
 *
 * Field-wise edit: each row is located by (chapter, section, title, printed_page) and asserted unique.
 */

import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";
const WIT = "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 scenarios green on head 84198e7c9, runs 2 and 4 against separate disposable SQLite databases, records in docs/workspace/evidence/tools005-summary-periods-2026-12-16/.";

const ROW31 = {
  key: ["12 Administration", "Defining Administrative Preferences (P6 Professional Only)", "Set global summarization options (P6 Professional Only)", "461"],
  verdict: "PARTIAL",
  headKeep: true, // keep the Help-quote sentence the audit recorded, replace only the state + verdict clauses
  tail: "CUBI Engineering stores the section as durable project state: the summarize_periods object on project administration preferences (migration step 53 _initialize_summarize_periods, src/construction_pm/migrations.py:1108) with the defaults Help states for this tab - By calendar ticked, WBS Level and Resource/Role Assignment Level both month, By financial period cleared (src/construction_pm/administration_preferences.py:143-155; the field list is G57535-02 ch.14 register p.108, pages.txt:33585-33634) - readable and writable only by a project Administrator (src/construction_pm/administration_store.py:155-171, Postgres mirror src/construction_pm/summary_register_postgres.py:283). Tools > Admin Preferences paints the section with Help's own legend and rules (apps/web/src/main.ts:5383-5396, label text from src/construction_pm/summarize.py:160), and Tools > Summarize reads the stored modes, buckets its time-phased rows through rollup_periods and writes them to the summary register (src/construction_pm/summarize.py:534-569, SQLite migration step 54 at src/construction_pm/migrations.py:1419, Postgres src/construction_pm/summarize_postgres.py), which the same dialog prints back (apps/web/src/main.ts:5785). Still missing, so PARTIAL rather than MATCH: Help's p.41 sentence that clearing By calendar leaves the old spreads for the user to remove by hand is inverted - a run replaces only the modes it rolled (src/construction_pm/summarize.py:564-574) - and a By-financial-period choice with an empty dictionary is recorded as a note instead of refusing the run (src/construction_pm/summarize.py:545,551). " + WIT + " GAP stood from the 2026-12-05 s4 row-set correction until 2026-12-16; the spread-from-payload code it cited is pre-existing main and still reads the same at src/construction_pm/p6_resource_spread_repository.py:62,:77 (the src/construction_pm/http/project_lifecycle_routes.py:7235-7242 anchor was re-pointed to the current tree, which has moved since). Row updated 2026-12-16 by TOOLS-005.",
};

const ROW34 = {
  key: ["11 Tools", "Summary Service", "Summary Service", "431"],
  verdict: "PARTIAL",
  replaceWhole: "Summaries are computed on read: group and WBS summary rows derive from the activity rows (apps/web/src/workspace-wbs-display.ts; apps/web/src/workspace-presentation.ts) and WBS-002 exercises rollup display (22/22). A stored rollup exists alongside it: Tools > Summarize posts to /api/projects/<project>/p6/summarize and writes project_summary_register_run plus project_summary_spread (src/construction_pm/summarize.py:825, SQLite migration step 54 at src/construction_pm/migrations.py:1419, Postgres src/construction_pm/summarize_postgres.py), bucketed by the summarization periods the administrator stored (TOOLS-005). Missing part: Help's Summary Service runs as an automation - 'Job services let you automate certain functions in P6 Professional ... and summarize projects. Set up jobs in the Job Services dialog box by entering a job name, selecting a service type, and specifying when to run the job' (G57535-02 ch.11, register pp.434-436, pages.txt:23537-23543) - while CUBI's rollup is synchronous on click, with no job name, no schedule and no queue; the register stores the rows a run wrote, not a job's lifecycle. " + WIT + " PARTIAL stands; the evidence line was stale against main and was refreshed 2026-12-16 by TOOLS-005.",
};

const ROW35 = {
  key: ["11 Tools", "Summary Service", "Rolling up data with the summary service", "432"],
  verdict: "PARTIAL",
  replaceWhole: "Help p.432 walks the roll-up this procedure performs. The sentence that set GAP here - 'no job store, schedule or CLI/route rolls summaries in the background (search finds only reference-catalogue prose)' - was already stale against main before this unit: the /p6/summarize route, summarize_project's SQLite register and the client flow all predate TOOLS-005 and are witnessed by apps/web/e2e/summarize-v26.mjs (help-toolbar-parity.tsv rows 127-129 record Summarize, All Projects and Open Projects as MATCH on e79f1f220, 2026-12-13). What TOOLS-005 adds is the period half of the procedure: the run now reads the stored summarization periods instead of a caller-supplied key, buckets time-phased rows through rollup_periods into project_summary_spread keyed on mode, subject kind, interval and metric (src/construction_pm/summarize.py:534-569, Postgres src/construction_pm/summarize_postgres.py, migration step 54 at src/construction_pm/migrations.py:1419), replaces only the modes it rolled (:564-574), and the dialog prints the stored rows back (:5785 of apps/web/src/main.ts). Still open, so PARTIAL rather than MATCH: no schedule or job store (G57535-02 ch.11 register pp.434-436), clearing By calendar does not remove the old spreads as p.41 of G57530-01 says it should, an empty financial-period dictionary downgrades to a note (src/construction_pm/summarize.py:545,551), and 'select the baseline you want to use to summarize baseline project data' (ch.11 register p.433, pages.txt:23527-23532) has no summarizer path yet - carried as unit TOOLS-005b. " + WIT + " GAP corrected to PARTIAL 2026-12-16 by TOOLS-005.",
};

function patch(rows) {
  const raw = readFileSync(PATH, "utf8");
  const eol = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.split(/\r?\n/);
  const trailer = lines[lines.length - 1] === "" ? lines.pop() : null;
  let touched = 0;
  for (const spec of rows) {
    const hits = [];
    lines.forEach((line, index) => {
      const fields = line.split("\t");
      if (fields.length < 6) return;
      if (spec.key.every((value, i) => fields[i] === value)) hits.push(index);
    });
    if (hits.length !== 1) throw new Error(`expected exactly one row for ${JSON.stringify(spec.key)}, found ${hits.length}`);
    const fields = lines[hits[0]].split("\t");
    const before = { verdict: fields[4], evidence: fields[5] };
    if (spec.replaceWhole) {
      fields[5] = spec.replaceWhole;
    } else if (spec.headKeep) {
      const marker = "CUBI stores spreads against a period";
      const at = before.evidence.indexOf(marker);
      if (at < 0) throw new Error(`anchor not found in row ${hits[0] + 1}`);
      fields[5] = before.evidence.slice(0, at) + spec.tail;
    } else {
      throw new Error("no edit specified");
    }
    if (fields[5].includes("\t")) throw new Error("tab inside new evidence");
    if (!/^[\x20-\x7E -⟿… ]+$/.test(fields[5])) {
      const bad = [...fields[5]].filter((ch) => ch.charCodeAt(0) > 127).map((ch) => `${ch}(U+${ch.codePointAt(0).toString(16)})`);
      console.log(`row ${hits[0] + 1} non-ascii chars: ${[...new Set(bad)].join(" ")}`);
    }
    fields[4] = spec.verdict;
    lines[hits[0]] = fields.join("\t");
    touched += 1;
    console.log(`row ${hits[0] + 1}: ${before.verdict} -> ${spec.verdict}; evidence ${before.evidence.length} -> ${fields[5].length} chars`);
  }
  if (trailer !== null) lines.push(trailer);
  writeFileSync(PATH, lines.join(eol), "utf8");
  console.log(`patched ${touched} rows, eol=${JSON.stringify(eol)}`);
}

patch([ROW31, ROW34, ROW35]);
