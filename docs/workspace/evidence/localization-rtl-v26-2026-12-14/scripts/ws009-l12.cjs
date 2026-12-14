// Print L12 + L10 + foreignText/shell claims from a witness report so the matrix row cites a named run.
const fs = require("fs");
const path = require("path");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const run = process.argv[2] || "33";
const j = JSON.parse(fs.readFileSync(path.join(ED, "witness-report-run" + run + ".json"), "utf8"));
for (const s of j.scenarios || []) {
  if (s.id === "L12") {
    console.log("=== L12 run" + run + " ===");
    console.log(JSON.stringify(s, null, 1).slice(0, 2200));
  }
}
console.log("=== foreignText/shell ===");
console.log(JSON.stringify(j.foreignText || null).slice(0, 400));
console.log(JSON.stringify(j.harnessBanner || null).slice(0, 400));
console.log("=== counts ===", JSON.stringify(j.counts));
console.log("=== exceptions/consoleErrors/apiFailures ===",
  JSON.stringify(j.exceptions), JSON.stringify(j.consoleErrors), JSON.stringify(j.apiFailures));
