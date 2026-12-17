#!/usr/bin/env node
/**
 * Row-34 precision fix: the draft said CUBI has "no job name, no schedule and no queue", which is
 * wrong — a job-service mechanism does exist for scheduling (unit TOOLS-004, NOT_AUDITED). What is
 * true is that none of its service types calls the summarizer, verified by grepping
 * scheduling_job_api.py / scheduling_job_executor.py / scheduling_job_lifecycle.py for "summar"
 * (only an execution-summary method matches).
 */

import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";
const OLD = "and CUBI has no job name, no schedule and no queue: the rollup runs synchronously when the administrator clicks, and the register stores the rows and stamp a run wrote, not a job's lifecycle.";
const NEW = "and CUBI's rollup is not one of those jobs: a job-service mechanism exists for scheduling (src/construction_pm/scheduling_job_api.py, src/construction_pm/scheduling_job_executor.py, src/construction_pm/scheduling_job_lifecycle.py, carried unmeasured as unit TOOLS-004) but no service type in it calls the summarizer, so a roll-up only happens when the administrator clicks and the register keeps the rows and stamp that click wrote rather than a job's name, trigger and run history.";

const raw = readFileSync(PATH, "utf8");
const eol = raw.includes("\r\n") ? "\r\n" : "\n";
const lines = raw.split(/\r?\n/);
let hits = 0;
lines.forEach((line, index) => {
  const fields = line.split("\t");
  if (fields.length < 6 || fields[2] !== "Summary Service" || fields[0] !== "11 Tools") return;
  if (!fields[5].includes(OLD)) throw new Error(`anchor missing in row ${index + 1}`);
  fields[5] = fields[5].split(OLD).join(NEW);
  lines[index] = fields.join("\t");
  hits += 1;
});
if (hits !== 1) throw new Error(`expected one row, replaced ${hits}`);
writeFileSync(PATH, lines.join(eol), "utf8");
console.log(`row-34 clause replaced in ${hits} row`);
