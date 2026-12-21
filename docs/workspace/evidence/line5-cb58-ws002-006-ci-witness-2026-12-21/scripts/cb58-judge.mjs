// Judge the CB-58 witness artifacts with the repository's own verdict gate, then print what the register row
// must carry. Nothing here grades a product behaviour: it reads the artifacts and asks the committed gate.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

const REPO = "D:/CUBI/AppData/Local/cubi-l5-cb55";
const GATE = path.join(REPO, "docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs");
const HEAD = "4dd84a996d38d58e0f1d176bbd9aadb70712afe2";
const CASES = [
  ["workspace-window-tabs-v26", "D:/Temp/cb58-art-tabs/apps/web/e2e/artifacts/workspace-window-tabs-v26", "50697601965"],
  ["activity-multi-select-v26", "D:/Temp/cb58-art-multi/apps/web/e2e/artifacts/activity-multi-select-v26", "50697601965"],
  ["toolbars-v26", "D:/Temp/cb58-art-toolbars/apps/web/e2e/artifacts/toolbars-v26", "50697644153"],
];

for (const [name, dir, run] of CASES) {
  const gate = spawnSync(process.execPath, [GATE, dir, "--expect=" + HEAD], { encoding: "utf8" });
  const text = (gate.stdout || "") + (gate.stderr || "");
  console.log("==== " + name + " run=" + run + " gate_exit=" + gate.status);
  for (const line of text.trimEnd().split("\n")) console.log("   " + line);
  const report = JSON.parse(readFileSync(path.join(dir, "report.json"), "utf8"));
  const s = report.scenarios || [];
  console.log("   fields: gitHead=" + report.gitHead + " testedCodeSha=" + report.testedCodeSha +
    " status=" + report.status + " passed=" + report.passed + " failed=" + report.failed +
    " scenarios=" + s.length + " baseUrl=" + report.baseUrl + " finishedAt=" + (report.finishedAt || report.capturedAt));
  console.log("   noise: exceptions=" + (report.exceptions || []).length + " consoleErrors=" + (report.consoleErrors || []).length +
    " apiFailures=" + (report.apiFailures || []).length + " screenshots=" + (report.screenshots || []).length +
    " writes=" + JSON.stringify(report.writes || "n/a").slice(0, 60));
  console.log("   ids: " + s.map((x) => x.id + ":" + x.status).join(" "));
  const failed = s.filter((x) => x.status !== "pass");
  for (const f of failed) console.log("   FAILED " + f.id + " " + String(f.error ?? "").slice(0, 200));
}
