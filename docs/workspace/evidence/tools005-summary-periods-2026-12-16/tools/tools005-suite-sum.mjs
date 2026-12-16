#!/usr/bin/env node
/**
 * Union the chunk transcripts and prove the union is not double-counted.
 *
 * Summing chunk outputs is only honest if the chunks partition the suite, so the script also asks pytest
 * for the repository's total collection count and compares it with the sum of the per-chunk result
 * counts. A mismatch means an overlap or a lost file, and the run reports it instead of a green number.
 */

import { execSync } from "node:child_process";
import { readFileSync, readdirSync, existsSync } from "node:fs";

const WORK = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/suite";
const logs = readdirSync(`${WORK}/logs`).filter((n) => /^chunk-\d+\.txt$/.test(n)).sort();
if (!logs.length) throw new Error("no chunk transcripts to union");

let passed = 0;
let skipped = 0;
let failed = 0;
let errors = 0;
let xfailed = 0;
let xpassed = 0;
let seconds = 0;
let subtests = 0;
const perChunk = [];

for (const name of logs) {
  const text = readFileSync(`${WORK}/logs/${name}`, "utf8");
  const line = [...text.matchAll(/^=+ ([^=]*\b(?:passed|failed|error)[^=]*) =+$/gm)].pop();
  if (!line) {
    perChunk.push({ chunk: name, summary: "NO SUMMARY LINE" });
    errors += 1;
    continue;
  }
  const grab = (word) => Number(text.match(new RegExp(`(\\d+) ${word}`, "g")).at(-1)?.match(/(\d+)/)[1] ?? 0);
  const count = (word) => {
    const m = line[1].match(new RegExp(`(\\d+) ${word}`));
    return m ? Number(m[1]) : 0;
  };
  const dur = line[1].match(/in ([\d.]+)s/);
  const mins = line[1].match(/in (\d+):(\d+):(\d+)/);
  const secs = dur ? Number(dur[1]) : mins ? Number(mins[1]) * 3600 + Number(mins[2]) * 60 + Number(mins[3]) : 0;
  const p = count("passed");
  const s = count("skipped");
  const f = count("failed");
  const e = count("errors") + count("error");
  passed += p;
  skipped += s;
  failed += f;
  errors += e;
  xfailed += count("xfailed");
  xpassed += count("xpassed");
  seconds += secs;
  const st = text.match(/(\d+) subtests? passed/g);
  if (st) subtests += st.reduce((a, m) => a + Number(m.match(/(\d+)/)[1]), 0);
  perChunk.push({ chunk: name, passed: p, skipped: s, failed: f, errors: e, seconds: secs });
}

// The partition runner already paid for a whole-tree --collect-only pass and stored the node ids, so the
// union is cross-checked against that file instead of launching a third heavy collection process on a host
// with one usable RAM window. Only if that file is missing does the script collect again itself.
let collected = null;
let collectedSource = "ids-from-tree.txt";
const idsFile = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/suite/lists/ids-from-tree.txt";
if (existsSync(idsFile)) {
  collected = readFileSync(idsFile, "utf8").split("\n").filter((l) => l.includes("::")).length;
} else {
  collectedSource = "collect-only";
  try {
    const out = execSync("py -3 -m pytest -q --collect-only tests", {
      encoding: "utf8",
      maxBuffer: 256 * 1024 * 1024,
      env: { ...process.env, PYTHONPATH: "src" },
    });
    const m = [...out.matchAll(/(\d+) tests? collected/g)].pop();
    collected = m ? Number(m[1]) : null;
  } catch (err) {
    collected = null;
    console.log(`collect_only_failed=${String(err).slice(0, 120)}`);
  }
}

const executed = passed + skipped + failed + errors + xfailed + xpassed;
console.log(
  JSON.stringify(
    {
      chunks: logs.length,
      passed,
      skipped,
      failed,
      errors,
      xfailed,
      xpassed,
      subtests: subtests || undefined,
      wallclock_seconds: seconds,
      wallclock: `${Math.floor(seconds / 3600)}h${String(Math.floor((seconds % 3600) / 60)).padStart(2, "0")}m`,
      reported_total: executed,
      collected_total: collected,
      partition_ok: collected === null ? "unverified" : collected === executed,
      collected_source: collectedSource,
      per_chunk: perChunk,
    },
    null,
    1,
  ),
);
