#!/usr/bin/env node
/* Lists every citation of the modules this unit edited, with the surrounding text, so each stale range can be
   patched to its remapped position instead of guessed. */
const fs = require("fs");
const files = [
  "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
  "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv",
  "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
  "docs/qa/CUBI_V26_BLOCKED_AND_DIVERGENCE_INVENTORY_2026-12-09.md",
  "docs/governance/PROJECT_STATE_LEDGER.md",
];
const targets = ["workspace-activity-details.ts", "activity_master_repository.py", "project_lifecycle_routes.py", "scheduling/activity.py"];
const root = process.argv[2];
for (const f of files) {
  const lines = fs.readFileSync(`${root}/${f}`, "utf8").replace(/\r/g, "").split("\n");
  lines.forEach((line, i) => {
    for (const t of targets) {
      const re = new RegExp(`${t.replace(/\./g, "\\.")}:([0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*)`, "g");
      let m;
      while ((m = re.exec(line))) {
        console.log(`${f}:${i + 1}  ${t}:${m[1]}`);
        console.log(`      …${line.slice(Math.max(0, m.index - 90), m.index + m[0].length + 20).replace(/\t/g, " | ").slice(0, 190)}`);
      }
    }
  });
}
