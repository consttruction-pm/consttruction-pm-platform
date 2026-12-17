// Corrects the STOPPED_AT annotation in suite/suite.log. That line was written the moment the driver was
// stopped and guessed two things wrong: it said 15 chunks were complete (16 exit lines were already recorded)
// and that chunk 16 was still in flight (its pytest child outlived the stopped driver and finished on its
// own). Every number here is recomputed from the chunk transcripts at run time, and the script refuses if a
// transcript shows a failure, so the archived partial carries a measured record rather than an estimate.
import { appendFileSync, readFileSync, statSync, existsSync } from "node:fs";

const SUITE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/suite/";
const LOG = SUITE + "suite.log";
const want = ["00", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "13", "14", "15", "16"];

let passed = 0, skipped = 0, subtests = 0, failed = 0, lines = 0, chunk16Line = "";
const perChunk = [];
for (const c of want) {
  const f = `${SUITE}logs/chunk-${c}.txt`;
  if (!existsSync(f)) throw new Error(`chunk-${c} transcript missing`);
  const text = readFileSync(f, "utf8").replace(/\r/g, "");
  const last = text.split("\n").filter((l) => /^\d+ passed/.test(l)).pop();
  if (!last) throw new Error(`chunk-${c}: no pytest summary line (run did not finish)`);
  if (/\b\d+ failed\b|\b\d+ error/.test(last)) throw new Error(`chunk-${c}: ${last}`);
  const p = Number(last.match(/(\d+) passed/)[1]);
  const s = Number((last.match(/(\d+) skipped/) || [0, 0])[1]);
  const t = Number((last.match(/(\d+) subtests passed/) || [0, 0])[1]);
  passed += p; skipped += s; subtests += t; lines += 1;
  perChunk.push(`${c}:${p}+${s}${t ? `+${t}sub` : ""}`);
  if (c === "16") chunk16Line = last;
  failed += (text.match(/^FAILED /gm) || []).length;
}
if (failed) throw new Error(`FAILED lines=${failed}`);

// Files, from the partition lists the driver actually fed to pytest.
const lists = SUITE + "lists/";
const count = (name) => readFileSync(lists + name, "utf8").replace(/\r/g, "").split("\n").filter(Boolean).length;
const runFiles = want.reduce((a, c) => a + count(`chunk-${c}`), 0);
const allFiles = count("all.txt");

const finished = statSync(`${SUITE}logs/chunk-16.txt`).mtime.toISOString().replace(/\.\d+Z$/, "Z");
const logText = readFileSync(LOG, "utf8");
const exitLines = (logText.match(/chunk=\d\d_exit=0/g) || []).length;
// The collect-only listing the driver partitioned on, straight from its own log lines.
const collected = [...logText.matchAll(/^collect_chunk=(\d\d) exit=0 ids=(\d+)$/gm)]
  .filter((m) => want.includes(m[1]))
  .reduce((a, m) => a + Number(m[2]), 0);

const block = [
  `CORRECTION_AT=${new Date().toISOString().replace(/\.\d+Z$/, "Z")} measured_from=suite/logs/chunk-00..16.txt re-measured_by=e2e-tmp/append-suite-correction.mjs`,
  `correction=the STOPPED_AT line above was written the instant the driver was stopped and guessed two numbers: chunks_complete=15 while 16 exit lines were already recorded, and chunk_16_in_flight=yes while that chunk's pytest child was not killed with the driver (Stop-Process targeted the driver pid only, no -Force) and ran to completion on its own`,
  `chunks_with_final_summaries=${lines} exit_lines_recorded_in_log=${exitLines} chunk16_finished_unsupervised_at=${finished} chunk16_summary="${chunk16Line}"`,
  `per_chunk_passed_plus_skipped=${perChunk.join(" ")}`,
  `results_over_the_completed_chunks passed=${passed} skipped=${skipped} subtests=${subtests} failed=${failed} results=${passed + skipped} (the chunks are a partition of the tree: partition_cmp=0, dupes=0, so summing them is not double counting)`,
  `files_run=${runFiles} of ${allFiles} unrun_files=${allFiles - runFiles} unrun_chunks=17..22`,
  `collect_delta=the same ${lines} chunks report ${passed + skipped} results against ${collected} collect-only ids (+${passed + skipped - collected}, concentrated in chunks 01-05, no deselected footer in any collect transcript); the run summaries are the quoted numbers, the collect listing is the partition instrument`,
  `main_moved_again=f30c00432 (PR #2492, line-3 ledger reconciliation, 33 paths, docs-only) landed after this run was stopped; merge 4 takes it, its migration tail is still step 54, so the 54->55 / 55->56 renumber plan is unchanged`,
  `verdict=this run stays an aborted partial (17 of 23 chunks, 0 failures) and is not the suite gate; the suite number is measured on the merged head`,
].join("\n") + "\n";

appendFileSync(LOG, block);
console.log(block.replace(/ = /g, "="));
console.log(`appended_bytes=${Buffer.byteLength(block)}`);
