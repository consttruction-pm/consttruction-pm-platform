#!/usr/bin/env node
/**
 * TOOLS-005 third pass: two ch.11 topics that sat as AREA_REVIEWED under the "WBS" area and were
 * therefore never measured for summarization (the same defect the row-34/35 correction reported).
 * Now that the summarizer stores its periods and register, both topics have real evidence, so they
 * get explicit verdict rows. Keys are copied byte-for-byte from help-coverage-matrix.tsv rows 797
 * and 798 so the builder matches them instead of leaving the area fallback in place.
 */

import { readFileSync, writeFileSync } from "node:fs";

const AUDIT = "docs/qa/tools/v26-help-parity-audit/";
const MATRIX = AUDIT + "help-coverage-matrix.tsv";
const VERDICTS = AUDIT + "help-topic-verdicts.tsv";

const matrix = readFileSync(MATRIX, "utf8").replace(/\r/g, "").split("\n").filter(Boolean).map((line) => line.split("\t"));
const WIT = "Witness: apps/web/e2e/tools005-summary-periods-v26.mjs, 8/8 scenarios green on head 84198e7c9 (runs 2 and 4 on separate disposable SQLite databases), docs/workspace/evidence/tools005-summary-periods-2026-12-16/.";

const PROJECT = {
  title: "Set a project's summarization options",
  verdict: "PARTIAL",
  evidence: "Help ch.11 register p.432 (footer p.8 of 31, pages.txt:23413-23419) reads: 'In the Summarized Data section, type the maximum WBS level to which the project can be summarized in the Summarize to WBS Level field ... The Last Summarized On field displays the last time data were summarized for the project.' CUBI keeps both values as the project's summarization state and the run honours and moves them: a request that omits the ceiling takes it from the stored state (src/construction_pm/http/project_lifecycle_routes.py:1110-1112) and applies it to the rollup (src/construction_pm/summarize.py:202,:258-259), the stamp is stored per run and read back for display (apps/web/src/workspace-summarize.ts:788-789). Documented divergence, not a gap in the field: Help reaches the pair through Enterprise, Projects, Project Details, Settings, while CUBI mounts them on the Tools > Summarize dialog - the ceiling is editable there because a run stores it and the stamp is read-only because only a run moves it (apps/web/src/workspace-dialogs.ts:2500-2506, field at :2733, and the dialog itself names the Help path in its note at :2742). PARTIAL rather than MATCH because no witness has yet edited the ceiling and read it back through a second run: TOOLS-005's witness exercises the stored periods, the rollup and the register rows. Row added 2026-12-16 by TOOLS-005; the topic previously inherited area \"WBS\" evidence, which measured nothing about summarization.",
};

const GLOBAL = {
  title: "Set global summarization options (P6 Professional Only)",
  verdict: "PARTIAL",
  evidence: "Help ch.11 register p.432 (footer p.9 of 31, pages.txt:23424-23446) is the same 'Select summarization periods' section that ch.12 carries, introduced here with 'In addition to specifying summarization options per project (Project Details, Settings tab), if you have administrator rights, you can specify global summarization options for storing resource spreads at the activity and resource levels.' Implemented as recorded on the ch.12 row: the section is a SummarizePeriods record with Help's defaults (src/construction_pm/p6_summarize_periods.py:85-89,:152-159) on the preferences row's own JSON cell (src/construction_pm/administration_persistence.py:1714, added to deployed databases by migration step 53 at src/construction_pm/deployment/migrations.py:1108), gated on the Edit Admin Preferences privilege, which is what 'administrator rights' names here (src/construction_pm/administration_api.py:210,:1606-1621), painted with Help's labels in Tools > Admin Preferences (apps/web/src/workspace-administration.ts:4836-4855) and honoured by a run through rollup_periods (src/construction_pm/summarize.py:624,:665-671,:382-410). PARTIAL for the same two reasons as that row: a run replaces only the modes it rolled, so clearing By calendar does not leave the old spreads for hand removal the way G57530-01 p.41 says (src/construction_pm/summarize_persistence.py:352,:357), and a By-financial-period choice with no dictionary is a note rather than a refusal (src/construction_pm/summarize.py:93,:437). " + WIT + " Row added 2026-12-16 by TOOLS-005; the topic previously inherited area \"WBS\" evidence, which measured nothing about summarization.",
};

function insertAfterAnchor(spec) {
  const raw = readFileSync(VERDICTS, "utf8");
  const eol = raw.includes("\r\n") ? "\r\n" : "\n";
  const lines = raw.split(/\r?\n/);
  const trailer = lines[lines.length - 1] === "" ? lines.pop() : null;

  const source = matrix.find((row) => row[2] === spec.title && row[0].startsWith("11 Tools"));
  if (!source) throw new Error(`matrix row not found for ${spec.title}`);
  const key = [source[0], source[1], source[2], source[4]];
  if (lines.some((line) => {
    const f = line.split("\t");
    return f.length >= 6 && key.every((value, i) => f[i] === value);
  })) {
    console.log(`row already present for ${JSON.stringify(key.slice(2))}`);
    return;
  }

  const anchor = lines.findIndex((line) => {
    const f = line.split("\t");
    return f.length >= 6 && f[0] === "11 Tools" && f[2] === "Rolling up data with the summary service";
  });
  if (anchor < 0) throw new Error("anchor row missing");
  const evidence = spec.evidence;
  if (evidence.includes("\t")) throw new Error("tab in evidence");
  const bad = [...new Set([...evidence].filter((ch) => ch.charCodeAt(0) > 127).map((ch) => `U+${ch.codePointAt(0).toString(16)}`))];
  if (bad.length) console.log(`non-ascii codepoints in ${spec.title}: ${bad.join(" ")}`);
  lines.splice(anchor + 1, 0, [...key, spec.verdict, evidence].join("\t"));
  if (trailer !== null) lines.push(trailer);
  writeFileSync(VERDICTS, lines.join(eol), "utf8");
  console.log(`inserted after row ${anchor + 1}: ${key[2]} (pg ${key[3]}) -> ${spec.verdict}`);
}

insertAfterAnchor(PROJECT);
insertAfterAnchor(GLOBAL);
