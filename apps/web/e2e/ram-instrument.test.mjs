// CI wrapper: run the PR #2513 RAM-sensitivity instrument's own proof on a GitHub-hosted runner.
//
// The instrument measured a memory-starvation question on one 2-core Windows host, so its non-vacuity proof has
// to survive leaving that host. This file adds nothing to the logic it runs: it execs
// docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/tools/ram-instrument.test.mjs, records the
// assertion lines that tool printed, and refuses if any of them is missing or not PASS. Exit code zero alone is
// not accepted, because a silent runner is indistinguishable from a vacuous one here.
//
// The two Windows-only host-read assertions are recorded as SKIP off a Windows runner and are deliberately not
// part of the required set; the free-RAM grant that funded the real gate is a property of the instrumented host,
// which the instrument itself prints as LOCAL_RESOURCE_GATE=not_proven_here.
//
// A third test reads the bundle's threshold disclosure and requires every quoted block to appear in the archived
// logs. That is the one check this file owns rather than delegates, and it is why a runner that never saw the host
// can still catch a quote that was written rather than measured.
//
// Named budget, so a slow host is not mistaken for a hung leg: measured 2026-12-28 at `f8b044d77` on the 2-core
// Windows development host, `node --test e2e/ram-instrument.test.mjs` finished 3/3 green in 472.7 s - 198.9 s for
// the comparison-block proof, 271.9 s for the shell-side controls and both single-guard mutants, 69 ms for the
// disclosure scan - printing `assertions=17 pass=15 fail=0 skip=2` (the two skips are the host-read pair named
// above: this wrapper asks the instrument for no host read, so it takes its `host read not requested` branch) and
// `RAM_CONTROLS verdict=PASS`, `DISCLOSURE_QUOTES quoted=18 missing=0 control=planted_mismatch_detected(1) logs=27`.
// Nothing in this file sets a timeout, so `node --test` waits as long as the host needs; a wrapper that cuts the
// run at two minutes stops a leg that was still measuring, which is the only way this file was ever red here.
// Running it costs 473 s of a 2-core host and writes nothing into this checkout. The scratch is in the OS temp
// dir: `mkdtempSync(os.tmpdir(), "cubi-ram-ci-")` here (:43, not removed) and eleven `.sh` replays under the
// instrument's own `ram-instr-*` (tools/ram-instrument.test.mjs:37, which a completed run removes at :342).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
// apps/web/e2e -> repo root
const REPO = path.resolve(HERE, "../../..");
const asPosix = (p) => p.replace(/\\/g, "/");
const BUNDLE = path.join(REPO, "docs/workspace/evidence/assistant-native-browser-witness-2026-12-17");
const INSTRUMENT_TEST = path.join(BUNDLE, "tools/ram-instrument.test.mjs");
const CONTROLS_SH = path.join(BUNDLE, "tools/assistant-ram-controls.sh");
const TMP = mkdtempSync(path.join(os.tmpdir(), "cubi-ram-ci-"));

const REQUIRED_ASSERTS = [
  "printf_v_assigns",
  "expanded_name_form_leaves_unset",
  "unset_state_refused_68",
  "matching_pair_pass",
  "pass_line_quotes_numbers",
  "pass_line_wording_exact",
  "window_flag_recorded",
  "differing_pair_refused",
  "starved_summary_refused",
  "missing_duration_refused_69",
  "nonzero_leg_exit_refused",
  "red_counts_refused",
  "counts_guard_mutant_falsely_passes",
  "duration_guard_mutant_falsely_passes",
  "both_guards_mutant_falsely_passes",
];

test("the RAM instrument's comparison-block proof runs and records its assertions off the instrumented host", () => {
  const out = path.join(TMP, "ram-instrument-ci.jsonl");
  const r = spawnSync(process.execPath, [INSTRUMENT_TEST, "--jsonl", out], {
    encoding: "utf8",
    cwd: REPO,
    maxBuffer: 32 * 1024 * 1024,
  });
  const text = `${r.stdout || ""}${r.stderr || ""}`;
  writeFileSync(path.join(TMP, "ram-instrument-ci.log"), text, "utf8");
  assert.equal(r.status, 0, `ram-instrument.test.mjs exited ${r.status}:\n${text.slice(-2000)}`);
  assert.match(text, /RAM_CI_VERDICT=PASS/, "no PASS verdict line was printed");
  assert.match(text, /LOCAL_RESOURCE_GATE=not_proven_here/, "the rollup must not claim a local RAM gate");
  for (const id of REQUIRED_ASSERTS) {
    const line = text.split("\n").find((l) => l.startsWith(`ASSERT id=${id} `));
    assert.ok(line, `assertion ${id} produced no recorded line`);
    assert.match(line, /result=PASS/, `assertion ${id} recorded: ${line.trim().slice(0, 200)}`);
  }
  const failed = text.split("\n").filter((l) => /^ASSERT id=.+ result=(FAIL|ERROR)/.test(l));
  assert.equal(failed.length, 0, `recorded failures: ${failed.join(" | ").slice(0, 500)}`);
  const summary = (text.match(/RAM_CI head=\S+.*assertions=\d+ pass=\d+ fail=\d+ skip=\d+ missing=\S+/) || [""])[0];
  console.log(`RAM_WRAPPER platform=${process.platform} ${summary}`);
});

test("the shell-side RAM controls run their replays and both single-guard mutants", () => {
  const bash = os.platform() === "win32" ? "bash" : "/bin/bash";
  const probe = spawnSync(bash, ["-c", "command -v bash && bash --version | head -1"], { encoding: "utf8" });
  assert.equal(probe.status, 0, "bash is required for the shell controls; skipping is not a pass");
  const out = path.join(TMP, "ram-control-H6.log");
  const r = spawnSync(bash, [asPosix(CONTROLS_SH)], {
    encoding: "utf8",
    cwd: REPO,
    maxBuffer: 32 * 1024 * 1024,
    env: { ...process.env, ROOT: asPosix(REPO), OUT: asPosix(out), ROUND: "6" },
  });
  const text = `${r.stdout || ""}${r.stderr || ""}`;
  assert.equal(r.status, 0, `assistant-ram-controls.sh exited ${r.status}:\n${text.slice(-2500)}`);
  for (const marker of [
    "RAM_CONTROL_VERDICT=PASS",
    "control=block_unset verdict=REFUSED_AS_EXPECTED (exit 68 counts_missing)",
    "control=block_no_duration verdict=REFUSED_AS_EXPECTED (exit 69 duration_missing)",
    "control=mutant_counts verdict=FALSIFIED_WITHOUT_GUARD",
    "control=mutant_duration verdict=FALSIFIED_WITHOUT_GUARD",
  ]) {
    assert.ok(text.includes(marker), `controls did not record ${marker}`);
  }
  console.log(`RAM_CONTROLS platform=${process.platform} verdict=PASS log=${out}`);
});

const walkFiles = (dir) =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walkFiles(path.join(dir, e.name)) : [path.join(dir, e.name)]);

// Every indented block in the disclosure is a line copied out of a run log, so it has to be findable there
// byte-for-byte. The haystack is deliberately limited to logs/: the same strings also occur inside the scripts
// that produce them, and matching those would certify a quote the instrument never printed.
const fencedLines = (md) =>
  [...md.matchAll(/```[^\n]*\n([\s\S]*?)```/g)]
    .flatMap((m) => m[1].split("\n"))
    .map((l) => l.replace(/\r$/, ""))
    .filter((l) => l.trim().length > 0);

test("the RAM disclosure quotes only lines its own archived logs contain", () => {
  const mdPath = path.join(BUNDLE, "assistant-ram-threshold-disclosure.md");
  assert.ok(existsSync(mdPath), "the disclosure document is missing from the bundle");
  const logs = walkFiles(path.join(BUNDLE, "logs"));
  assert.ok(logs.length > 0, "the bundle ships no logs, so a quote check here would be vacuous");
  const hay = logs.map((f) => readFileSync(f, "utf8")).join("\n");
  const md = readFileSync(mdPath, "utf8");
  const quotes = fencedLines(md);
  assert.ok(quotes.length >= 10, `only ${quotes.length} quoted lines extracted - the block scan is not working`);
  const missing = quotes.filter((q) => !hay.includes(q));
  assert.deepEqual(missing, [], `quoted lines absent from any archived log: ${missing.join(" | ").slice(0, 600)}`);

  // Negative control: a tally edited in the prose must stop matching the log. Without this, an over-broad
  // haystack or a broken block scan would pass a fabricated quote exactly as happily as a real one.
  const mutated = md.replace("78 passed, 188 skipped", "79 passed, 188 skipped");
  assert.notEqual(mutated, md, "the planted mismatch did not change the disclosure");
  const planted = fencedLines(mutated).filter((q) => !hay.includes(q));
  assert.ok(planted.length >= 1, "the planted tally mismatch slipped through the quote check");
  console.log(
    `DISCLOSURE_QUOTES quoted=${quotes.length} missing=0 control=planted_mismatch_detected(${planted.length}) logs=${logs.length}`,
  );
});
