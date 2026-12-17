#!/usr/bin/env node
/**
 * Repair the `summary` column of logs/spec-reruns.tsv.
 *
 * run-one-spec.sh used to extract the spec's verdict line with an anchored pattern that no spec
 * satisfies (the line is indented and colour-coded), so every recorded row carried an exit code
 * without the spec's own statement of what that exit measured. build-stage1-doc.mjs quotes that
 * column in the "Re-runs that changed a status" table, which made each claim unverifiable by
 * reading the committed log.
 *
 * This fills EMPTY fields only, and only from a log file that exists in the repository, with the same
 * rule the fixed runner now applies. It never rewrites a recorded summary and never infers a verdict
 * from the exit code.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const NL = String.fromCharCode(10);
const TAB = String.fromCharCode(9);
const HERE = dirname(fileURLToPath(import.meta.url));
const RECORD = join(HERE, "logs/spec-reruns.tsv");

const PASS_FORM = "Scenarios:|[0-9]+/[0-9]+ scenarios passed|All [0-9]+ .*passed|.*scenarios passed|Checks:";
const ANY_FORM = PASS_FORM + "|E2E FAILED|FAILED:|ERROR:";

function lastMatch(log, source) {
  const re = new RegExp("^(" + source + ")");
  const hits = readFileSync(log, "utf8")
    .replace(/\x1b\[[0-9;]*m/g, "")
    .split(/\r?\n/)
    .map((l) => l.replace(/^\s+/, ""))
    .filter((l) => re.test(l));
  return hits.length ? hits[hits.length - 1].slice(0, 160) : "";
}

/* Two specs (workspace-window-tabs-v26, activity-export-assign-v26) print per-scenario PASS lines and
   no aggregate line. Counting the lines the spec itself wrote is still log evidence, so the field
   states that explicitly instead of inventing a "Scenarios:" form the spec never printed. */
function scenarioCounts(log) {
  const text = readFileSync(log, "utf8").replace(/\x1b\[[0-9;]*m/g, "").replace(/\r/g, "");
  const pass = (text.match(/^\s*PASS \d/gm) ?? []).length;
  const fail = (text.match(/^\s*FAIL \d/gm) ?? []).length;
  if (!pass && !fail) return "";
  return pass + " scenario PASS lines, " + fail + " FAIL lines in log (spec prints no aggregate line)";
}

/* A spec can retry an assertion internally and still exit 0 (the exit code is the runner's truth);
   record the passing verdict line for those rows instead of the earlier in-run failure text. */
function summaryFor(log, exitCode) {
  const any = lastMatch(log, ANY_FORM);
  if (String(exitCode) === "0") {
    const pass = lastMatch(log, PASS_FORM);
    if (pass) return pass;
  }
  return any || scenarioCounts(log);
}

const [header, ...body] = readFileSync(RECORD, "utf8").replace(/\r/g, "").split(NL).filter(Boolean);
const cols = header.split(TAB);
const iSummary = cols.indexOf("summary");
const iExit = cols.indexOf("exit");
const iLog = cols.indexOf("log");
if (iSummary < 0 || iExit < 0 || iLog < 0) throw new Error("unexpected header: " + header);

let filled = 0;
let missing = 0;
const REFILLABLE = new Set(["", "(no verdict line in log)", "(log not in repository)"]);
const rows = body.map((line) => {
  const f = line.split(TAB);
  if (!REFILLABLE.has(String(f[iSummary] ?? "").trim())) return line;
  const log = join(HERE, f[iLog]);
  if (!existsSync(log)) {
    missing += 1;
    f[iSummary] = "(log not in repository)";
    filled += 1;
    return f.join(TAB);
  }
  const s = summaryFor(log, f[iExit]);
  f[iSummary] = s || "(no verdict line in log)";
  filled += 1;
  return f.join(TAB);
});

writeFileSync(RECORD, [header, ...rows].join(NL) + NL);
console.log("summary column: filled", filled, "rows; cited log missing for", missing);
