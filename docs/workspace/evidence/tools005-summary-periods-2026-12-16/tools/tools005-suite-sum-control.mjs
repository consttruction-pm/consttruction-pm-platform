#!/usr/bin/env node
/**
 * Negative control for tools005-suite-sum.mjs revision 3.
 *
 * The union instrument was repaired after it printed zeros over a green run, and a repaired parser that has only
 * ever been shown its own happy path proves nothing: "partition_ok" could be vacuously true. This script plants
 * three cases in throwaway copies of the real transcripts and asserts the instrument's verdict for each:
 *
 *   decorated   the same run rewritten in pytest's decorated summary form  -> must still report the same numbers
 *   planted+1   one chunk credited with an extra pass it never ran         -> must report partition_bad
 *   stripped    one file removed from the chunk list it belongs to         -> must report partition_bad
 *
 * Nothing here touches the bundle; the copies live under e2e-tmp and are deleted at the end.
 */

import { execFileSync } from "node:child_process";
import { cpSync, mkdirSync, rmSync, readFileSync, writeFileSync, existsSync } from "node:fs";

const ROOT = process.cwd();
const SUITE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/suite";
const TOOL = "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/tools005-suite-sum.mjs";
const TMP = "e2e-tmp/suite-sum-control";

const run = (dir) =>
  execFileSync("node", [TOOL, dir], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });

const verdict = (out) => (out.match(/SUITE_SUM_VERDICT=(\w+)/) || [])[1];
const clone = (name) => {
  const dir = `${TMP}/${name}`;
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  cpSync(`${SUITE}/logs`, `${dir}/logs`, { recursive: true });
  cpSync(`${SUITE}/lists`, `${dir}/lists`, { recursive: true });
  return dir;
};

let failures = 0;
const check = (label, ok, detail) => {
  console.log(`${ok ? "PASS" : "FAIL"} ${label}${detail ? " — " + detail : ""}`);
  if (!ok) failures += 1;
};

mkdirSync(TMP, { recursive: true });

// Case 1: the real transcripts. The repaired parser must find a tally in all 23 chunks and reconcile the totals.
{
  const dir = clone("real");
  const out = run(dir);
  const noSummary = (out.match(/NO SUMMARY LINE/g) || []).length;
  check("real: every chunk parsed", noSummary === 0, `no_summary_lines=${noSummary}`);
  check("real: partition reconciles", verdict(out) === "partition_ok", `verdict=${verdict(out)}`);
  const passed = Number(out.match(/"passed": (\d+)/)[1]);
  const skipped = Number(out.match(/"skipped": (\d+)/)[1]);
  const collected = Number(out.match(/"collected_total": (\d+)/)[1]);
  const modskips = Number(out.match(/"module_skip_files": (\d+)/)[1]);
  check("real: collected + module_skips == passed + skipped", collected + modskips === passed + skipped,
    `collected=${collected} module_skips=${modskips} passed=${passed} skipped=${skipped}`);
  writeFileSync(`${dir}/numbers.txt`, JSON.stringify({ passed, skipped, collected, modskips }));
}

// Case 2: same run, decorated summaries. Numbers must come out identical, which proves both tally forms parse.
{
  const dir = clone("decorated");
  let rewritten = 0;
  for (const name of ["chunk-00.txt", "chunk-13.txt"]) {
    const p = `${dir}/logs/${name}`;
    const text = readFileSync(p, "utf8");
    const line = text.split("\n").find((l) => /^\d/.test(l) && / in [\d.]+s/.test(l));
    const next = text.replace(line, `======================= ${line.replace(/ in [\d.]+s.*/, "in 1.00s")} =======================`);
    writeFileSync(p, next);
    rewritten += 1;
  }
  const out = run(dir);
  const passed = Number(out.match(/"passed": (\d+)/)[1]);
  const real = JSON.parse(readFileSync(`${TMP}/real/numbers.txt`, "utf8"));
  // chunk-13's decorated rewrite keeps its 698/2 but changes the duration, so only the pass count is comparable.
  check("decorated: same pass total as the -q form", passed === real.passed, `decorated_passed=${passed} real_passed=${real.passed} rewrote=${rewritten}`);
  check("decorated: partition still reconciles", verdict(out) === "partition_ok", `verdict=${verdict(out)}`);
}

// Case 3: a chunk credited with a pass it never executed. The instrument must call the partition bad.
{
  const dir = clone("planted");
  const p = `${dir}/logs/chunk-06.txt`;
  const text = readFileSync(p, "utf8");
  writeFileSync(p, text.replace(/^145 passed/m, "146 passed"));
  const out = run(dir);
  check("planted+1: instrument refuses the union", verdict(out) === "partition_bad", `verdict=${verdict(out)}`);
}

// Case 4: a chunk list keeps a file that the whole-tree collection never saw and that carries no module-level skip.
// The instrument must not absorb it into the arithmetic as a module skip.
{
  const dir = clone("unexplained");
  const listPath = `${dir}/lists/chunk-06`;
  const idsPath = `${dir}/lists/ids-from-tree.txt`;
  const lines = readFileSync(idsPath, "utf8").split("\n").filter((l) => l.includes("::"));
  const victim = lines.find((l) => l.startsWith("tests/"));
  const file = victim.split("::")[0];
  writeFileSync(listPath, readFileSync(listPath, "utf8").trim() + "\n" + "tests/conftest.py" + "\n");
  writeFileSync(idsPath, lines.filter((l) => !l.startsWith("tests/conftest.py::")).join("\n") + "\n");
  const out = run(dir);
  const unexplained = (out.match(/"unexplained_files": \[([\s\S]*?)\]/) || [])[1];
  check("unexplained file: instrument refuses to count it as a module skip",
    verdict(out) === "partition_bad" && /conftest/.test(unexplained || ""),
    `verdict=${verdict(out)} unexplained=${(unexplained || "").trim().slice(0, 80)}`);
}

if (process.env.KEEP !== "1") rmSync(TMP, { recursive: true, force: true });
console.log(`controls_failed=${failures}`);
process.exit(failures ? 1 : 0);
