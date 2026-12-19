// Prints the offset of every keyword of interest inside one matrix line, so an edit anchors on exact text.
const fs = require("node:fs");
const P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const lines = fs.readFileSync(P, "latin1").split(/\r?\n/);
const n = Number(process.argv[2]);
const words = (process.argv[3] || "BLOCKED,Not VERIFIED,witness,Witness,Chromium,5052").split(",");
const s = lines[n - 1];
console.log("line " + n + " bytes=" + s.length);
for (const w of words) {
  let i = -1;
  while ((i = s.indexOf(w, i + 1)) !== -1) console.log(`  "${w}" @ ${i}`);
}
