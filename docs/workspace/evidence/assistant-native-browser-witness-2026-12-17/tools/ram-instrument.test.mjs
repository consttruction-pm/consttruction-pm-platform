// Portable CI proof for the RAM-sensitivity instrument of PR #2513.
//
// Why this exists: the leg that measures whether the lowered free-RAM grant hides memory starvation ran on one
// Windows host and, in its first version, printed `RAM_SENS_VERDICT=PASS` while every value it compared was
// unset (bash parsed `RAM_SENS_${label}_SUMMARY="..."` as a command, not an assignment). The repair is in
// tools/assistant-ram-sensitivity.sh; this file proves the repair is load-bearing in a way that does not depend
// on this particular machine, its Chrome, or its sibling delivery lines. It runs the instrument's own comparison
// block — extracted read-only, never edited — against documented fixtures, and it carries a mutant for each of
// the block's two guards: delete only the counts guard and the tally-less state falsely passes; delete only the
// duration guard and the unassigned-elapsed-time state falsely passes. Each mutant runs a fixture in which the
// other guard is satisfied, so a false pass is always attributable to the guard that was removed. That is what
// makes the refusals measurements rather than habits.
//
// Scope discipline: nothing here re-derives a host RAM verdict. The two Windows-API assertions (the
// GlobalMemoryStatusEx readout and the instrument's own free_gb shell function) prove the *read path* works off
// this machine; they never assert a floor, a grant, or a sensitivity result. The rollup therefore prints
// LOCAL_RESOURCE_GATE=not_proven_here on any runner other than the instrumented host, because REMOTE_CI_PASS and
// RAM_INSTRUMENT_PASS say nothing about how much RAM the machine that ran the real gate had free.
//
// usage: node ram-instrument.test.mjs [--with-host-read] [--jsonl <path>]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const INSTRUMENT = path.join(HERE, "assistant-ram-sensitivity.sh");
const READOUT = path.join(HERE, "ram-host-readout.ps1");
const args = process.argv.slice(2);
const withHostRead = args.includes("--with-host-read");
const jsonlArg = args.indexOf("--jsonl");
const IS_WIN = process.platform === "win32";
const OUT =
  jsonlArg >= 0 ? args[jsonlArg + 1] : path.join(HERE, `ram-instrument-ci-${process.platform}.jsonl`);
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "ram-instr-"));

const run = (cmd, cmdArgs, opts = {}) => {
  try {
    const stdout = execFileSync(cmd, cmdArgs, { encoding: "utf8", maxBuffer: 32 * 1024 * 1024, ...opts });
    return { rc: 0, out: stdout };
  } catch (e) {
    return { rc: e.status === undefined ? -1 : e.status, out: `${e.stdout || ""}${e.stderr || ""}` };
  }
};
const bash = (script) => run("bash", ["-c", script]);

const records = [];
const expect = (id, detail, predicate, observed) => {
  let ok = false;
  let err = "";
  try {
    ok = Boolean(predicate(observed));
  } catch (e) {
    err = String(e && e.message ? e.message : e);
  }
  records.push({ id, detail, result: ok ? "PASS" : err ? "ERROR" : "FAIL", observed: String(observed).slice(0, 400) });
  console.log(`ASSERT id=${id} result=${ok ? "PASS" : err ? "ERROR" : "FAIL"} detail=${detail} observed=${String(observed).replace(/\s+/g, " ").slice(0, 200)}`);
  return ok;
};
const skip = (id, detail) => {
  records.push({ id, detail, result: "SKIP", observed: "" });
  console.log(`ASSERT id=${id} result=SKIP detail=${detail}`);
};

// --- the instrument's own comparison block, extracted without touching the instrument ---
const src = fs.readFileSync(INSTRUMENT, "utf8").replace(/\r\n/g, "\n").split("\n");
const start = src.findIndex((l) => l === 'say "--- comparison ---"');
if (start < 0) {
  console.log("RAM_CI_REFUSED comparison_block_not_found in tools/assistant-ram-sensitivity.sh");
  process.exit(64);
}
const block = src.slice(start).join("\n");
if (!block.includes("RAM_SENS_REFUSED counts_missing") || !block.includes("RAM_SENS_REFUSED duration_missing") || !block.includes("RAM_SENS_VERDICT=PASS")) {
  console.log("RAM_CI_REFUSED extracted_block_lost_its_markers");
  process.exit(64);
}
fs.writeFileSync(path.join(TMP, "block.sh"), block, { encoding: "utf8" });

const prelude = (vars, over = {}) =>
  [
    "set -u",
    'say() { echo "  replay: $@"; }',
    "in_window() { awk -v a=\"$1\" -v lo=\"$2\" -v hi=\"$3\" 'BEGIN{print (a+0>=lo+0 && a+0<=hi+0)?\"yes\":\"no\"}'; }",
    `HIGHRC=${over.HIGHRC ?? 0} LOWRC=${over.LOWRC ?? 0} LOW_LO=1.45 LOW_HI=1.95`,
    ...Object.entries(vars).map(([k, v]) => `RAM_SENS_${k}='${v}'`),
  ].join("\n") + "\n";
const runReplay = (name, vars, bodyOver, blockText) => {
  const file = path.join(TMP, `${name}.sh`);
  fs.writeFileSync(file, prelude(vars, bodyOver) + "\n" + (blockText ?? block) + "\n", { encoding: "utf8" });
  const r = run("bash", [file.replace(/\\/g, "/")]);
  return { ...r, file };
};

// --- fixtures: the numbers the real host run produced, recorded as data, not as a claim about a runner ---
const H6 = {
  high: { summary: "78 passed, 188 skipped in 59.18s", duration: 63, free: 2.52 },
  low: { summary: "78 passed, 188 skipped in 54.86s", duration: 58, free: 1.78 },
  source: "logs/ram-sensitivity.log at head 98a1efb56e90 (host read, 2026-12-17T18:10:48Z..18:15:26Z)",
};
const both = (a, b) => ({
  high_SUMMARY: a.summary,
  high_DURATION: String(a.duration),
  high_FREE: String(a.free),
  low_SUMMARY: b.summary,
  low_DURATION: String(b.duration),
  low_FREE: String(b.free),
});

console.log(
  `ram_instrument_ci start=${new Date().toISOString()} platform=${process.platform} node=${process.version} ` +
    `instrument=${path.basename(INSTRUMENT)} block_lines=${block.split("\n").length} fixtures=${H6.source}`
);

// 1. The assignment mechanism, old form vs printf -v. This is the defect that made the first verdict vacuous.
const m1 = bash(
  'label=ctl; printf -v "RAM_SENS_${label}_SUMMARY" \'%s\' "7 passed in 1.0s"; [ "${RAM_SENS_ctl_SUMMARY:-}" = "7 passed in 1.0s" ] && echo ASSIGNED'
);
expect("printf_v_assigns", "printf -v with an expanded name really creates the variable", () => m1.rc === 0 && m1.out.includes("ASSIGNED"), `rc=${m1.rc} out=${m1.out.trim()}`);
const m2 = bash(
  'label=ctl; unset RAM_SENS_ctl_SUMMARY 2>/dev/null; { RAM_SENS_${label}_SUMMARY="7 passed in 1.0s"; } 2>/dev/null; [ -z "${RAM_SENS_ctl_SUMMARY:-}" ] && echo STILL_UNSET'
);
expect(
  "expanded_name_form_leaves_unset",
  "the pre-fix assignment form does not assign, so a verdict built on it compares empty strings",
  () => m2.rc === 0 && m2.out.includes("STILL_UNSET"),
  `rc=${m2.rc} out=${m2.out.trim()}`
);

// 2. The comparison block in the state the bug produced.
const u = runReplay("unset", {});
expect(
  "unset_state_refused_68",
  "no parsed counts must exit 68 with RAM_SENS_REFUSED counts_missing, never PASS",
  () => u.rc === 68 && u.out.includes("RAM_SENS_REFUSED counts_missing") && !u.out.includes("RAM_SENS_VERDICT=PASS"),
  `rc=${u.rc} line=${(u.out.match(/RAM_SENS_[A-Z_]+[^]*/) || [""])[0]}`
);

// 3. A matching pair, taken from the recorded host run, must pass and must quote its numbers.
const g = runReplay("match", both(H6.high, H6.low));
const gPass = (g.out.match(/RAM_SENS_VERDICT=PASS.*/) || [""])[0];
expect(
  "matching_pair_pass",
  "identical parsed counts with no failures and both legs exiting 0 must pass",
  () => g.rc === 0 && gPass.startsWith("RAM_SENS_VERDICT=PASS"),
  `rc=${g.rc}`
);
expect(
  "pass_line_quotes_numbers",
  "the PASS line must carry the tallies it was handed (78 passed, 188 skipped) and both free-RAM reads",
  () =>
    gPass.includes("identical counts (78 passed, 188 skipped, no failures)") &&
    gPass.includes("free_gb=2.52") &&
    gPass.includes("free_gb=1.78") &&
    gPass.includes("durations 63s vs 58s"),
  gPass.slice(0, 260)
);
expect(
  "pass_line_wording_exact",
  "the verdict text must not duplicate a unit word, the defect the replay control caught",
  () => !/(passed|skipped)\s+\1/.test(gPass) && (gPass.match(/passed/g) || []).length === 1 && (gPass.match(/skipped/g) || []).length === 1,
  `passed_word=${(gPass.match(/passed/g) || []).length} skipped_word=${(gPass.match(/skipped/g) || []).length}`
);
expect(
  "window_flag_recorded",
  "the low pass must state whether its free-RAM read landed inside the armed window",
  () => gPass.includes("low pass inside the 1.45-1.95 window: yes"),
  `has_window_clause=${gPass.includes("window:")}`
);

// 4. The states that must NOT pass.
const d = runReplay("differ", both(H6.high, { ...H6.low, summary: "77 passed, 189 skipped in 54.86s" }));
expect(
  "differing_pair_refused",
  "one differing count must refuse",
  () => d.rc === 66 && d.out.includes("RAM_SENS_VERDICT=REFUSED"),
  `rc=${d.rc} verdict=${(d.out.match(/RAM_SENS_VERDICT=[A-Z]+/g) || []).join(",")}`
);
const s = runReplay("starved", both(H6.high, { summary: "none", duration: 71, free: 1.6 }));
expect(
  "starved_summary_refused",
  "a leg that lost its summary line (the script's own NO_SUMMARY_LINE path records none) must refuse, not pass",
  () => s.rc === 68 && s.out.includes("counts_missing"),
  `rc=${s.rc}`
);
// 4b. The state the second guard owns: tallies parsed perfectly, elapsed-time variables never assigned. This is
// the same expanded-name bug arriving through another field, and it must be refused by its own code, not by 68.
const durVars = both(H6.high, H6.low);
durVars.high_DURATION = "na";
const q = runReplay("no-duration", durVars);
expect(
  "missing_duration_refused_69",
  "valid counts with an unassigned duration must exit 69 with RAM_SENS_REFUSED duration_missing, never PASS",
  () => q.rc === 69 && q.out.includes("RAM_SENS_REFUSED duration_missing") && !q.out.includes("RAM_SENS_VERDICT=PASS"),
  `rc=${q.rc} line=${(q.out.match(/RAM_SENS_[A-Z_]+[^\n]*/g) || [""])[0]}`
);
const x = runReplay("failed_exit", both(H6.high, H6.low), { HIGHRC: 1, LOWRC: 0 });
expect(
  "nonzero_leg_exit_refused",
  "matching counts cannot rescue a pass whose pytest exit was non-zero",
  () => x.rc === 66 && x.out.includes("RAM_SENS_VERDICT=REFUSED"),
  `rc=${x.rc}`
);
const reds = runReplay("failures", both({ ...H6.high, summary: "74 passed, 4 failed, 188 skipped in 59.18s" }, { ...H6.low, summary: "74 passed, 4 failed, 188 skipped in 54.86s" }));
expect(
  "red_counts_refused",
  "identical-but-red tallies must refuse; agreement is not the whole verdict",
  () => reds.rc === 66 && reds.out.includes("RAM_SENS_VERDICT=REFUSED"),
  `rc=${reds.rc}`
);

// 5. Controls against the instrument's own defence in depth. Two guards stand between a broken measurement and a
// verdict, and each owns a distinct trigger state, so each is condemned alone: mutant A deletes only the counts
// guard and runs a state in which the durations are fine; mutant B deletes only the duration guard and runs a
// state in which the counts are fine. Neither refusal can be blamed on the surviving guard, which is what makes
// each mutant a statement about its own guard. A control that cannot be broken is decoration.
const GUARD_COUNTS = /if \[ "\$\{H_HAS:-0\}" -eq 0 \][\s\S]*?\nfi\n/;
const GUARD_DURATION = /if \[ -z "\$DH" \][\s\S]*?\nfi\n/;
const dropOnce = (text, re, label) => {
  if (!re.test(text)) {
    expect(`self_mutant_${label}_built`, `${label} must be removable so the control can be built`, () => false, "anchor_not_found");
    return null;
  }
  return text.replace(re, "");
};
const falsePass = (r) => r.rc === 0 && /RAM_SENS_VERDICT=PASS/.test(r.out);
const verdictLine = (r) => (r.out.match(/RAM_SENS_VERDICT=[A-Z_]+[^\n]*/) || [""])[0].slice(0, 160);

const mA = dropOnce(block, GUARD_COUNTS, "counts");
if (mA) {
  const a = runReplay("mutant-a", { ...both(H6.high, H6.low), high_SUMMARY: "none", low_SUMMARY: "none" }, {}, mA);
  expect(
    "counts_guard_mutant_falsely_passes",
    "with only the counts guard deleted, a leg whose tallies never parsed prints PASS on fabricated zeros while its durations are valid",
    () => falsePass(a) && /RAM_SENS_VERDICT=PASS identical counts \(0 passed, 0 skipped/.test(a.out) && !a.out.includes("counts_missing"),
    `rc=${a.rc} line=${verdictLine(a)}`
  );
}
const mB = dropOnce(block, GUARD_DURATION, "duration");
if (mB) {
  const durOnly = both(H6.high, H6.low);
  durOnly.high_DURATION = "na";
  const b = runReplay("mutant-b", durOnly, {}, mB);
  expect(
    "duration_guard_mutant_falsely_passes",
    "with only the duration guard deleted, an unassigned elapsed time passes untouched while the counts parse normally",
    () => falsePass(b) && !b.out.includes("duration_missing") && /78 passed, 188 skipped/.test(b.out),
    `rc=${b.rc} line=${verdictLine(b)}`
  );
}
// The pair together, against the exact state the original defect produced: every RAM_SENS_* variable unset.
const mAB = mA === null || mB === null ? null : dropOnce(dropOnce(block, GUARD_COUNTS, "counts_pair"), GUARD_DURATION, "duration_pair");
if (mAB) {
  const mm = runReplay("mutant-ab", {}, {}, mAB);
  expect(
    "both_guards_mutant_falsely_passes",
    "with both guards deleted the unset state prints PASS on invented zeros (0 passed, 0 skipped) instead of refusing, which is what the guards exist to prevent",
    () => falsePass(mm) && /RAM_SENS_VERDICT=PASS identical counts \(0 passed, 0 skipped/.test(mm.out),
    `rc=${mm.rc} line=${verdictLine(mm)}`
  );
}

// 6. The OS-dependent read path. Windows-only; recorded as skipped elsewhere, never as a pass.
if (withHostRead && IS_WIN) {
  const ro = run("powershell", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", READOUT.replace(/\//g, "\\")]);
  const fg = (ro.out.match(/free_phys_gb=([0-9.]+)/) || [])[1];
  const cg = (ro.out.match(/commit_gb=([0-9.]+)/) || [])[1];
  const cim = (ro.out.match(/cim_free_gb=([0-9.]+)/) || [])[1];
  expect(
    "globalmemorystatusex_readout_numeric",
    "the Win32 GlobalMemoryStatusEx readout must return parseable free-physical and commit numbers, and agree with the CIM read within 1 GB",
    () => ro.rc === 0 && /^[0-9.]+$/.test(fg || "") && /^[0-9.]+$/.test(cg || "") && /^[0-9.]+$/.test(cim || "") && Math.abs(Number(fg) - Number(cim)) < 1,
    `rc=${ro.rc} free_phys_gb=${fg} commit_gb=${cg} cim_free_gb=${cim}`
  );
  const fnStart = src.findIndex((l) => l.startsWith("free_gb() {"));
  const fnEnd = fnStart < 0 ? -1 : src.findIndex((l, i) => i > fnStart && l === "}");
  const fn = fnStart < 0 || fnEnd < 0 ? "" : src.slice(fnStart, fnEnd + 1).join("\n");
  fs.writeFileSync(path.join(TMP, "free-fn.sh"), "#!/usr/bin/env bash\n" + fn + "\nfree_gb\n", { encoding: "utf8" });
  const fr = run("bash", [path.join(TMP, "free-fn.sh").replace(/\\/g, "/")]);
  expect(
    "instrument_free_gb_function_numeric",
    "the instrument's own free_gb() must yield a two-decimal number on a Windows host",
    () => fr.rc === 0 && /^[0-9]+\.[0-9]{2}$/.test(fr.out.trim()),
    `rc=${fr.rc} read=${fr.out.trim().slice(0, 20)}`
  );
} else if (withHostRead) {
  skip("globalmemorystatusex_readout_numeric", "requires a Windows runner; not executed and not claimed here");
  skip("instrument_free_gb_function_numeric", "requires a Windows runner; the PowerShell read is not portable");
} else {
  skip("globalmemorystatusex_readout_numeric", "host read not requested on this job (ubuntu job runs the portable logic only)");
  skip("instrument_free_gb_function_numeric", "host read not requested on this job (ubuntu job runs the portable logic only)");
}

// --- rollup ---
const ids = records.map((r) => r.id);
const required = [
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
const missing = required.filter((id) => !ids.includes(id));
const failed = records.filter((r) => r.result === "FAIL" || r.result === "ERROR");
const skipped = records.filter((r) => r.result === "SKIP");
const head = run("git", ["-C", path.resolve(HERE, "../../../../.."), "rev-parse", "HEAD"]).out.trim();
const summary =
  `RAM_CI head=${head} platform=${process.platform} node=${process.version} runner=${process.env.RUNNER_NAME || "local"} ` +
  `image=${process.env.ImageOS || "n/a"} assertions=${records.length} pass=${records.length - failed.length - skipped.length} ` +
  `fail=${failed.length} skip=${skipped.length} missing=${missing.length ? missing.join(",") : "none"}`;
console.log(summary);
console.log(
  `LOCAL_RESOURCE_GATE=not_proven_here reason=this job exercises the comparison logic and, on Windows, the host read path only; ` +
    `the free-RAM grant that funded the real gate is measured on the instrumented host (see logs/ram-sensitivity.log)`
);
fs.writeFileSync(
  OUT,
  JSON.stringify(
    { contract: "cubi-ram-instrument-ci.v1", head, platform: process.platform, node: process.version, runner: process.env.RUNNER_NAME || "local", image: process.env.ImageOS || "n/a", fixtures: H6, summary, records },
    null,
    2
  ) + "\n",
  { encoding: "utf8" }
);
console.log(`RAM_CI_RECORD=${OUT}`);
if (failed.length || missing.length) {
  console.log(`RAM_CI_VERDICT=FAIL failed=${failed.map((r) => r.id).join(",") || "none"} missing=${missing.join(",") || "none"}`);
  process.exit(1);
}
console.log(`RAM_CI_VERDICT=PASS assertions=${records.length} host_read=${withHostRead && IS_WIN ? "executed" : "not_claimed"}`);
fs.rmSync(TMP, { recursive: true, force: true });
process.exit(0);
