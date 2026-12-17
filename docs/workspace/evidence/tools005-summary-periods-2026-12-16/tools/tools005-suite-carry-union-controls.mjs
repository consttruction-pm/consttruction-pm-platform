// Negative controls for tools005-suite-carry-union.mjs, so that a green "merge8_suite_carries" cannot mean the
// instrument simply prints whatever it is handed. Two ways this union could be vacuous, both planted here against
// copies of the real re-run transcripts:
//
//   1. listswap — one path in chunk-04's re-run list is replaced by another real file name. The union must notice
//      that the re-run partition is not the partition that carried and refuse (exit 65).
//   2. redtally — chunk-05's re-run tally is rewritten to carry two failures. The union must refuse on nonzero
//      failures *and exit nonzero*, which is the bug this file was written to keep fixed: the first revision printed
//      "refused (nonzero failed)" while exiting 0, so the calling shell logged union_exit=0 under a red verdict.
//
// The scratch copies are removed at the end; the transcripts stay in gates/.
//
// Run: node docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/tools005-suite-carry-union-controls.mjs
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const RERUN = ["chunk-04", "chunk-05", "chunk-13"];
const UNION = `${BUNDLE}/tools/tools005-suite-carry-union.mjs`;
const lines = (s) => s.split(/\r?\n/).filter(Boolean);

const run = (work) => {
  const r = spawnSync(process.execPath, [UNION, "--work", work, "--rerun", RERUN.join(",")], {
    cwd: ROOT, encoding: "utf8",
  });
  return { code: r.status, out: `${r.stdout ?? ""}${r.stderr ?? ""}` };
};
const verdictOf = (out) => (lines(out).find((l) => l.startsWith("CARRY_UNION_VERDICT=")) || "ABSENT").replace(/^CARRY_UNION_VERDICT=/, "").trim();

const stage = (dir, mutate) => {
  rmSync(`${ROOT}/${BUNDLE}/${dir}`, { recursive: true, force: true });
  mkdirSync(`${ROOT}/${BUNDLE}/${dir}/lists`, { recursive: true });
  mkdirSync(`${ROOT}/${BUNDLE}/${dir}/logs`, { recursive: true });
  for (const c of RERUN) {
    copyFileSync(`${ROOT}/${BUNDLE}/suite-merge8/lists/${c}`, `${ROOT}/${BUNDLE}/${dir}/lists/${c}`);
    copyFileSync(`${ROOT}/${BUNDLE}/suite-merge8/logs/${c}.txt`, `${ROOT}/${BUNDLE}/${dir}/logs/${c}.txt`);
  }
  return mutate(dir);
};

// --- control 1: the re-run list is not the list that carried -----------------------------------------------
let plantedSwap = "";
stage("suite-merge8-ctl", (dir) => {
  const p = `${ROOT}/${BUNDLE}/${dir}/lists/chunk-04`;
  const list = lines(readFileSync(p, "utf8"));
  const other = lines(readFileSync(`${ROOT}/${BUNDLE}/suite-merge8/lists/chunk-05`, "utf8"));
  const swap = other.find((o) => !list.includes(o));
  if (!swap) throw new Error("could not find a path in chunk-05 that is absent from chunk-04 — the control would be vacuous");
  list[0] = swap;
  writeFileSync(p, list.join("\n") + "\n");
  plantedSwap = `${RERUN[0]}: ${swap} substituted for the first real path (list length held at ${list.length})`;
});
const c1 = run("suite-merge8-ctl");

// --- control 2: a re-run chunk goes red ---------------------------------------------------------------------
let plantedRed = "";
stage("suite-merge8-ctl2", (dir) => {
  const p = `${ROOT}/${BUNDLE}/${dir}/logs/chunk-05.txt`;
  const t = readFileSync(p, "utf8");
  const held = t.replace("310 passed, 29 skipped", "2 failed, 308 passed, 29 skipped");
  if (held === t) throw new Error("chunk-05 tally line not found — the control would be vacuous");
  writeFileSync(p, held);
  plantedRed = "chunk-05: '310 passed, 29 skipped' rewritten to '2 failed, 308 passed, 29 skipped' with the lists left byte-identical";
});
const c2 = run("suite-merge8-ctl2");

rmSync(`${ROOT}/${BUNDLE}/suite-merge8-ctl`, { recursive: true, force: true });
rmSync(`${ROOT}/${BUNDLE}/suite-merge8-ctl2`, { recursive: true, force: true });

const fails = [];
if (!verdictOf(c1.out).startsWith("refused")) fails.push(`list-swap control did not refuse: ${verdictOf(c1.out)}`);
if (c1.code === 0) fails.push("list-swap control exited 0");
if (!verdictOf(c2.out).startsWith("refused")) fails.push(`red-tally control did not refuse: ${verdictOf(c2.out)}`);
if (c2.code === 0) fails.push(`red-tally control printed ${verdictOf(c2.out)} and exited 0 — the verdict is not in the exit code`);

console.log(`# planted controls against tools005-suite-carry-union.mjs (real transcripts copied, then deleted)`);
console.log(`control=listswap planted="${plantedSwap}"`);
console.log(c1.out.trim().split("\n").map((l) => "  " + l).join("\n"));
console.log(`control=listswap exit=${c1.code} verdict="${verdictOf(c1.out)}"`);
console.log(`control=redtally planted="${plantedRed}"`);
console.log(c2.out.trim().split("\n").map((l) => "  " + l).join("\n"));
console.log(`control=redtally exit=${c2.code} verdict="${verdictOf(c2.out)}"`);
console.log(fails.length ? `UNION_CONTROLS_VERDICT=FAILED ${fails.join("; ")}` : "UNION_CONTROLS_VERDICT=both_controls_refused_and_exited_nonzero");
process.exit(fails.length ? 1 : 0);
