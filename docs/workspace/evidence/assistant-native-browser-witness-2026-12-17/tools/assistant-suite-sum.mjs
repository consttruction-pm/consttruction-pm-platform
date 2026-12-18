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

// Revision 3. Two things changed after the first green 23-chunk run produced an unusable union.
//
// 1. The tally parser only recognised pytest's decorated "==== N passed in Xs ====" summary, while the partition
//    runner invokes pytest with `-q`, which prints the bare form. Every transcript was labelled "NO SUMMARY LINE"
//    and the union printed zeros over a run whose own per-chunk lines said 249 passed, 138 passed + 19 skipped,
//    … Both forms are read now, decorated first, last match wins.
// 2. executed (9714) exceeded collected (9674) by 40, which the old equality check reported as a broken partition.
//    It is not: a module that skips during import (needs-Postgres live tests, or `pytest.importorskip`) yields no
//    `::` node id for --collect-only but still yields one skipped item at execution. The script now enumerates the
//    chunk-list files that have no collected ids, proves each one really carries a module-level skip, and requires
//    collected + those files == executed. A file that is absent from the collection without a module skip is an
//    unexplained difference and the verdict goes red instead of being absorbed into the arithmetic.
//
// The work directory is argv[2] so the parser can be driven against a planted transcript as a negative control.
const WORK = process.argv[2] || "docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/suite";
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
  const decorated = [...text.matchAll(/^=+ ([^=]*\b(?:passed|failed|error)[^=]*) =+$/gm)].pop();
  const plain = [...text.matchAll(/^(?!\s|=)[^\n]*\b\d[\d,]* (?:passed|failed|error)s?\b[^\n]*\bin [\d.]+s[^\n]*$/gm)].pop();
  const tally = decorated ? decorated[1] : plain ? plain[0].trim() : null;
  if (!tally) {
    perChunk.push({ chunk: name, summary: "NO SUMMARY LINE" });
    errors += 1;
    continue;
  }
  const count = (word) => {
    const m = tally.match(new RegExp(`(\\d+) ${word}`));
    return m ? Number(m[1]) : 0;
  };
  const dur = tally.match(/in ([\d.]+)s/);
  const mins = tally.match(/in (\d+):(\d+):(\d+)/);
  const secs = dur ? Number(dur[1]) : mins ? Number(mins[1]) * 3600 + Number(mins[2]) * 60 + Number(mins[3]) : 0;
  const p = count("passed");
  const s = count("skipped");
  const f = count("failed");
  // "2 errors" also matches "(\d+) error", so count the plural first and never add both.
  const e = count("errors") || count("error");
  passed += p;
  skipped += s;
  failed += f;
  errors += e;
  xfailed += count("xfailed");
  xpassed += count("xpassed");
  seconds += secs;
  const st = text.match(/(\d+) subtests? passed/g);
  if (st) subtests += st.reduce((a, m) => a + Number(m.match(/(\d+)/)[1]), 0);
  perChunk.push({ chunk: name, tally, passed: p, skipped: s, failed: f, errors: e, seconds: secs });
}

// The partition runner already paid for a whole-tree --collect-only pass and stored the node ids, so the
// union is cross-checked against that file instead of launching a third heavy collection process on a host
// with one usable RAM window. Only if that file is missing does the script collect again itself.
let collected = null;
let collectedSource = "ids-from-tree.txt";
const idsFile = `${WORK}/lists/ids-from-tree.txt`;
const collectedFiles = new Set();
if (existsSync(idsFile)) {
  for (const line of readFileSync(idsFile, "utf8").split("\n")) {
    if (line.includes("::")) {
      collected = (collected ?? 0) + 1;
      collectedFiles.add(line.split("::")[0].trim());
    }
  }
} else {
  collectedSource = "collect-only";
  try {
    const out = execSync("py -3.13 -m pytest -q --collect-only tests", {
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

// Module-level skips: files the runner handed to pytest that produced no node id. Each is worth exactly one
// skipped item, and only if the file proves it skips on import.
const moduleSkipFiles = [];
const unexplainedFiles = [];
if (collected !== null) {
  const listDir = `${WORK}/lists`;
  for (const name of readdirSync(listDir)) {
    if (!/^chunk-\d+$/.test(name)) continue;
    for (const file of readFileSync(`${listDir}/${name}`, "utf8").split("\n").map((l) => l.trim()).filter(Boolean)) {
      if (collectedFiles.has(file)) continue;
      moduleSkipFiles.push({ chunk: name, file });
      let src = null;
      try {
        src = readFileSync(file, "utf8");
      } catch {
        src = null;
      }
      const proves = src !== null && /allow_module_level=True|pytest\.importorskip\(|pytest\.skip\(.*import/i.test(src);
      if (!proves) unexplainedFiles.push(`${name}:${file}`);
    }
  }
}

const executed = passed + skipped + failed + errors + xfailed + xpassed;
const expected = collected === null ? null : collected + moduleSkipFiles.length;
const partitionOk = collected === null ? "unverified" : expected === executed && unexplainedFiles.length === 0;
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
      collected_source: collectedSource,
      module_skip_files: moduleSkipFiles.length,
      module_skip_examples: moduleSkipFiles.slice(0, 6).map((m) => m.file),
      unexplained_files: unexplainedFiles.length ? unexplainedFiles : undefined,
      expected_total: expected,
      partition_ok: partitionOk,
      per_chunk: perChunk,
    },
    null,
    1,
  ),
);
console.log(
  partitionOk === true
    ? `SUITE_SUM_VERDICT=partition_ok collected=${collected} module_skips=${moduleSkipFiles.length} executed=${executed}`
    : partitionOk === "unverified"
      ? "SUITE_SUM_VERDICT=unverified no collection census was available"
      : `SUITE_SUM_VERDICT=partition_bad collected=${collected} module_skips=${moduleSkipFiles.length} expected=${expected} executed=${executed} unexplained_files=${unexplainedFiles.length}`,
);
