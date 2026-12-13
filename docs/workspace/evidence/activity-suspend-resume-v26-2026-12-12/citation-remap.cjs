#!/usr/bin/env node
/**
 * Exact citation remapper.
 *
 * Anchor-text search is unsafe for a TypeScript module: lines like `];` or `const gantt = ...` repeat, so a
 * "found similar text" answer can point at the wrong function. This script instead reads the real diff between
 * main and the unit head (`git diff -U0 -- <file>`), builds the line-offset function that diff implies, maps each
 * cited base range through it, and then asserts that the base text and the mapped current text are byte-equal.
 * A range whose own lines were edited by the unit cannot be mapped mechanically, so it is reported as EDITED and
 * has to be re-cited by hand.
 */
const { execFileSync } = require("child_process");
const fs = require("fs");

const repo = process.argv[2];
const base = process.argv[3];
const target = process.argv[4];
const docs = process.argv.slice(5);

const split = (text) => text.replace(/\r/g, "").split("\n");
const current = split(fs.readFileSync(`${repo}/${target}`, "utf8"));
const baseLines = split(execFileSync("git", ["show", `${base}:${target}`], { cwd: repo, maxBuffer: 64 << 20 }).toString("utf8"));

// hunks: [baseStart, baseCount, newStart, newCount]
const diff = execFileSync("git", ["diff", "-U0", `${base}..HEAD`, "--", target], { cwd: repo, maxBuffer: 64 << 20 }).toString("utf8");
const hunks = [...diff.matchAll(/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/gm)]
  .map((m) => ({ b: Number(m[1]), bc: Number(m[2] ?? 1), n: Number(m[3]), nc: Number(m[4] ?? 1) }));

/** Maps a base line number to its current line number, or null when the line falls inside an edited hunk. */
function mapLine(line) {
  let offset = 0;
  for (const h of hunks) {
    const hEnd = h.b + h.bc - 1;
    if (line < h.b) break;
    if (line >= h.b && line <= hEnd) return null; // edited region
    if (line > hEnd) offset += h.nc - h.bc;
  }
  return line + offset;
}

const seen = new Map();
for (const doc of docs) {
  const raw = split(fs.readFileSync(`${repo}/${doc}`, "utf8")).join("\n");
  const re = new RegExp(`${target.replace(/[.]/g, "\\.")}:(\\d+(?:-\\d+)?(?:,\\d+(?:-\\d+)?)*)`, "g");
  for (const match of raw.matchAll(re)) {
    for (const part of match[1].split(",")) if (!seen.has(part)) seen.set(part, doc);
  }
}

const rows = [];
for (const part of [...seen.keys()].sort((x, y) => Number(x.split("-")[0]) - Number(y.split("-")[0]))) {
  const [from, to = from] = part.split("-").map(Number);
  const a = mapLine(from);
  const b = mapLine(to);
  if (a === null || b === null) { rows.push({ part, state: "EDITED by this unit - re-cite by hand" }); continue; }
  const same = baseLines.slice(from - 1, to).join("\n") === current.slice(a - 1, a - 1 + (to - from + 1)).join("\n");
  rows.push({ part, state: same ? `${a}${b !== a ? `-${b}` : ""}${a === from ? "" : `  (shift ${a - from >= 0 ? "+" : ""}${a - from})`}` : "MISMATCH - verify manually" });
}
console.log(`## ${target}  base ${base}  head ${execFileSync("git", ["rev-parse", "--short", "HEAD"], { cwd: repo }).toString().trim()}`);
for (const row of rows) console.log(`  ${row.part.padEnd(12)} ${row.state}`);
