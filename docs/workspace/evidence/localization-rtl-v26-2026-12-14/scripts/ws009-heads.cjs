// Reads the WS-009 witness reports and prints the head/contract facts the README cites.
const fs = require("fs");
const path = require("path");
const ED = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/localization-rtl-v26-2026-12-14";
const runs = process.argv.slice(2);
if (!runs.length) runs.push("31", "32", "33", "34");
for (const r of runs) {
  const f = path.join(ED, `witness-report-run${r}.json`);
  if (!fs.existsSync(f)) { console.log(`run${r}: MISSING`); continue; }
  const j = JSON.parse(fs.readFileSync(f, "utf8"));
  const sc = (j.scenarios || []).map((s) => `${s.id}:${s.pass ? "P" : "F"}`).join(" ");
  const sb = j.servedBundle || {};
  console.log(
    `run${r} gitHead=${j.gitHead} codeSha=${j.testedCodeSha} contract=${j.contract} ` +
      `bundle=${sb.bytes || sb.size || "?"}/${String(sb.sha256 || "").slice(0, 8)} ` +
      `pass=${(j.counts && (j.counts.pass ?? j.counts.passed)) ?? "?"}/${(j.counts && (j.counts.total ?? j.counts.scenarios)) ?? "?"} ` +
      `shots=${(j.screenshots || []).length} ` +
      `capturedAt=${j.capturedAt}\n      scenarios: ${sc}`
  );
}
