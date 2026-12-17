#!/usr/bin/env node
/**
 * Footer correction for the two ch.11 rows just added. pages.txt carries the printed footers at
 * lines 23333 (Page 7 of 31), 23382 (Page 8), 23438 (Page 9) and 23498 (Page 10), so the text between
 * 23382 and 23438 is printed page 9: "Set a project's summarization options" (23413) is on page 9, not
 * page 8, and "Set global summarization options" (23424) starts on page 9 and runs onto page 10.
 */

import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";
const FIXES = [
  ["Help ch.11 register p.432 (footer p.8 of 31, pages.txt:23413-23419)", "Help ch.11 register p.432 (printed page 9 of 31, pages.txt:23413-23419)"],
  ["Help ch.11 register p.432 (footer p.9 of 31, pages.txt:23424-23446)", "Help ch.11 register p.432 (printed pp.9-10 of 31, pages.txt:23424-23446)"],
];

const raw = readFileSync(PATH, "utf8");
const eol = raw.includes("\r\n") ? "\r\n" : "\n";
const lines = raw.split(/\r?\n/);
let applied = 0;
for (const [from, to] of FIXES) {
  const hits = lines.map((line, i) => [line, i]).filter(([line]) => line.includes(from));
  if (hits.length !== 1) throw new Error(`anchor "${from.slice(0, 40)}" matched ${hits.length} lines, expected 1`);
  lines[hits[0][1]] = hits[0][0].split(from).join(to);
  applied += 1;
  console.log(`line ${hits[0][1] + 1}: corrected footer citation`);
}
writeFileSync(PATH, lines.join(eol), "utf8");
console.log(`footer corrections applied: ${applied}`);
