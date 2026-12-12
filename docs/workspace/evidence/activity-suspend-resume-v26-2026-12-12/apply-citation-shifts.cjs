#!/usr/bin/env node
/**
 * Applies the remapped citation ranges to the living parity registers.
 *
 * Every range below comes from citation-remap.cjs, which derives the shift from `git diff -U0 8a9a7a7f3..HEAD`
 * for the file the citation points into, so a number is only changed when the unit's own insert moved it. The
 * three ranges the diff could not map mechanically (they straddle the inserted line at 926) were compared by
 * hand against the base blob before being listed here. The script refuses to write unless each old string is
 * found exactly the expected number of times, so a typo cannot silently rewrite the wrong row.
 */
const fs = require("fs");

const root = process.argv[2];
if (!root) {
  console.error("usage: apply-citation-shifts.cjs <repo root>");
  process.exit(2);
}

const edits = [
  { file: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", pairs: [
    ["workspace-activity-details.ts:85-101,796-808", "workspace-activity-details.ts:92-108,888-900", 2],
    ["workspace-activity-details.ts:234,1456", "workspace-activity-details.ts:241,1553", 2],
    ["workspace-activity-details.ts:34,764", "workspace-activity-details.ts:34,773", 1],
    ["workspace-activity-details.ts:812-841", "workspace-activity-details.ts:904-934", 2],
    ["workspace-activity-details.ts:808-841,1170-1176", "workspace-activity-details.ts:900-934,1267-1273", 1],
    ["workspace-activity-details.ts:821-827", "workspace-activity-details.ts:913-919", 1],
    ["workspace-activity-details.ts:1143-1164", "workspace-activity-details.ts:1240-1261", 1],
    ["workspace-activity-details.ts:1170-1176", "workspace-activity-details.ts:1267-1273", 1],
    ["workspace-activity-details.ts:800", "workspace-activity-details.ts:892", 2],
    ["workspace-activity-details.ts:803", "workspace-activity-details.ts:895", 1],
    ["workspace-activity-details.ts:839", "workspace-activity-details.ts:932", 1],
    ["activity_master_repository.py:333", "activity_master_repository.py:419", 1],
    ["project_lifecycle_routes.py:6584-6646", "project_lifecycle_routes.py:6596-6658", 4],
    ["project_lifecycle_routes.py:7209-7216", "project_lifecycle_routes.py:7221-7228", 1],
    ["project_lifecycle_routes.py:7275-7310", "project_lifecycle_routes.py:7287-7322", 7],
    ["project_lifecycle_routes.py:7307-7310", "project_lifecycle_routes.py:7319-7322", 1],
  ] },
  { file: "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv", pairs: [
    ["project_lifecycle_routes.py:6847", "project_lifecycle_routes.py:6859", 1],
  ] },
  { file: "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md", pairs: [
    ["workspace-activity-details.ts:653", "workspace-activity-details.ts:662", 1],
  ] },
];

let total = 0;
for (const { file, pairs } of edits) {
  const path = `${root}/${file}`;
  let text = fs.readFileSync(path, "utf8");
  for (const [before, after, expected] of pairs) {
    const hits = text.split(before).length - 1;
    if (hits !== expected) {
      console.error(`ABORT ${file}: "${before}" found ${hits}, expected ${expected}`);
      process.exit(1);
    }
    text = text.split(before).join(after);
    total += hits;
  }
  fs.writeFileSync(path, text, "utf8");
  console.log(`patched ${file} (${pairs.length} patterns)`);
}
console.log(`CITATION-SHIFTS-APPLIED ${total} citations`);
