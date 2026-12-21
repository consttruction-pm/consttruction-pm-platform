// WS-009: judge a downloaded CI witness artifact with the repository's own verdict gate, then print the fields the
// register row must carry. Nothing here grades a product behaviour — it reads the artifact and asks the committed gate.
//
//   node ws009-judge.mjs <extracted-artifact-root> <run-id> <witnessed-sha>
//
// <extracted-artifact-root> is the directory the Actions zip unpacked to (it contains
// apps/web/e2e/artifacts/command-surface-locale-v26/report.json), so the same script judges a fresh download or, with
// the bundle's own reports/ directory as a one-level root, the committed copy.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";

const [root, run, head] = process.argv.slice(2);
if (!root || !run || !head) {
  console.log("usage: node ws009-judge.mjs <extracted-artifact-root> <run-id> <witnessed-sha>");
  process.exit(2);
}
const repo = path.resolve(import.meta.dirname, "..", "..", "..", "..", "..");
const gate = path.join(repo, "docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs");
const leaf = path.join(root, "apps/web/e2e/artifacts/command-surface-locale-v26");
const judged = existsSync(leaf) ? leaf : root;

const out = spawnSync(process.execPath, [gate, judged, "--expect=" + head], { encoding: "utf8" });
console.log("==== command-surface-locale-v26 run=" + run + " judged=" + judged + " gate_exit=" + out.status);
console.log(((out.stdout || "") + (out.stderr || "")).trimEnd());

const files = readdirSync(judged).filter((f) => f.endsWith(".json"));
for (const f of files) {
  const report = JSON.parse(readFileSync(path.join(judged, f), "utf8"));
  const s = report.scenarios || [];
  if (!s.length) continue;
  console.log("   file=" + f + " gitHead=" + report.gitHead + " testedCodeSha=" + report.testedCodeSha +
    " status=" + report.status + " passed=" + report.passed + " failed=" + report.failed + " scenarios=" + s.length +
    " finishedAt=" + (report.finishedAt || report.capturedAt));
  console.log("   noise: exceptions=" + (report.exceptions || []).length +
    " consoleErrors=" + (report.consoleErrors || []).length +
    " apiFailures=" + (report.apiFailures || []).length +
    " screenshots=" + (report.screenshots || []).length);
  console.log("   ids: " + s.map((x) => x.id + ":" + x.status).join(" "));
  for (const bad of s.filter((x) => x.status !== "pass")) {
    console.log("   FAILED " + bad.id + " " + String(bad.error ?? "").slice(0, 300));
  }
}
