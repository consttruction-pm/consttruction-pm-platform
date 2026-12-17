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
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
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
