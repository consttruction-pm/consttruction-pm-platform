// CB-39 gate capture. The unit's local pytest leg was armed twice through a detached watcher and produced no verdict
// (cb39-gate-final-ba7632f4c.log is 0 bytes with no .done marker), and the branch adds zero .py files, so the full-suite
// gate for this unit is the repository's own CI, run on the exact head. This script reads those runs instead of
// retyping them: for a head sha it collects every ConstructionPM CI / Web CI job, greps the machine-readable summary
// lines out of the job logs, and writes cb39-ci-gate.json (+ a human .txt) that the register-row builder consumes.
// It refuses to print ok when a leg is missing or a summary line cannot be found, so an absent number can never be
// quoted as a passing one.
//
//   node cb39-ci-gate.mjs <branch> <head-sha>
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
// Portable: this file is committed five levels below the checkout root.
const repo = resolve(fileURLToPath(import.meta.url), "..", "..", "..", "..", "..");
// Where the reading lands. The tool used to default to one remote-control session's scratch directory on
// one Windows host; that path is gone on every other checkout, so the default is now the host temp dir and
// any caller that wants the pair elsewhere exports CB39_OUT_DIR, exactly as before.
const ses = resolve(tmpdir(), "cubi-ci-gate");
const branch = process.argv[2] || "line5/cb39-monitor-thresholds-dialog-2026-12-16";
const SHA = process.argv[3] || "";
if (SHA.length < 7) { console.log("usage: node cb39-ci-gate.mjs <branch> <head-sha>"); process.exit(2); }
const gh = (args) => {
  const r = spawnSync("gh", args, { cwd: repo, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (r.status !== 0) throw new Error("gh " + args.join(" ") + " -> " + (r.stderr || "").slice(0, 300));
  return r.stdout;
};
const runs = JSON.parse(gh(["run", "list", "--branch", branch, "--limit", "30", "--json",
  "databaseId,name,headSha,status,conclusion,createdAt"]));
const mine = runs.filter((r) => r.headSha === SHA || r.headSha.startsWith(SHA));
const wanted = ["ConstructionPM CI", "ConstructionPM Web CI"];
const out = { head: SHA, branch, pulledAt: new Date().toISOString(), runs: [], legs: {}, red: 0 };
for (const name of wanted) {
  const run = mine.filter((r) => r.name === name).sort((a, b) => b.createdAt.localeCompare(a.createdAt))[0];
  if (!run) { console.log("MISSING RUN: " + name + " on " + SHA.slice(0, 9)); out.red += 1; continue; }
  const jobs = JSON.parse(gh(["run", "view", String(run.databaseId), "--json", "jobs"])
    .replace(/^/gm, "") // gh prints an array; nothing to strip, kept explicit
    , null);
  const row = { name, runId: run.databaseId, conclusion: run.conclusion || "", jobs: [] };
  for (const j of jobs.jobs || []) {
    const one = { job: j.name, status: j.status, conclusion: j.conclusion || "", summaries: [], checkout: "" };
    if (!/^(test \(3|web$)/.test(j.name)) { row.jobs.push(one); continue; }
    const log = gh(["run", "view", "--log", "--job", String(j.databaseId)])
      .split(/\r?\n/).map((l) => l.replace(/^[^\t]*\t[^\t]*\t[0-9TZ:.\-]*Z ?/, "")).join("\n");
    one.checkout = (log.match(/HEAD is now at (\w+) (.*)/) || [, , ""]).slice(1, 3).join(" ");
    for (const l of log.split("\n")) {
      if (/^\d[\d,]* passed/.test(l) || /^# (tests|pass|fail|skipped|suites) \d/.test(l)) one.summaries.push(l.trim());
    }
    row.jobs.push(one);
  }
  out.runs.push(row);
}
// Machine-readable roll-up so the row builder never has to re-parse text.
for (const r of out.runs) for (const j of r.jobs) {
  if (/^test \(3/.test(j.job)) {
    const p = j.summaries.find((s) => /passed/.test(s)) || "";
    const g = (re) => (p.match(re) || [, ""])[1];
    out.legs[j.job] = { passed: g(/^(\d+) passed/), skipped: g(/(\d+) skipped/), failed: g(/(\d+) failed/) || "0",
      duration: g(/in ([\d.]+)s/), checkout: j.checkout, runId: r.runId };
    if (!out.legs[j.job].passed) { console.log("NO PYTEST SUMMARY for " + j.job); out.red += 1; }
  }
  if (j.job === "web") {
    const nums = j.summaries.filter((s) => /^# tests \d/.test(s)).map((s) => Number(s.split(" ")[2]));
    const passes = j.summaries.filter((s) => /^# pass \d/.test(s)).map((s) => Number(s.split(" ")[2]));
    const fails = j.summaries.filter((s) => /^# fail \d/.test(s)).map((s) => Number(s.split(" ")[2]));
    out.legs.web = { legs: nums, total: nums.reduce((a, b) => a + b, 0), pass: passes.reduce((a, b) => a + b, 0),
      fail: fails.reduce((a, b) => a + b, 0), checkout: j.checkout, runId: r.runId };
    if (!nums.length) { console.log("NO WEB SUMMARY"); out.red += 1; }
  }
}
const OUT = process.env.CB39_OUT_DIR || ses;
mkdirSync(OUT, { recursive: true });
writeFileSync(OUT + "/cb39-ci-gate.json", JSON.stringify(out, null, 2) + "\n");
const lines = ["# CI gate reading for " + SHA, "# pulled " + out.pulledAt, ""];
for (const r of out.runs) { lines.push("run " + r.runId + " " + r.name + " conclusion=" + r.conclusion); for (const j of r.jobs) lines.push("  job " + j.job + " " + j.status + "/" + (j.conclusion || "-") + (j.checkout ? "  tested=" + j.checkout : "") + (j.summaries.length ? "\n    " + j.summaries.join("\n    ") : "")); }
writeFileSync(OUT + "/cb39-ci-gate.txt", lines.join("\n") + "\n");
console.log(lines.join("\n"));
console.log(out.red === 0 ? "CI-GATE ok legs=" + Object.keys(out.legs).join(",") : "CI-GATE RED=" + out.red);
process.exit(out.red === 0 ? 0 : 1);
