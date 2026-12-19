// Structural sweep: every pipe-led line in the matrix should be a table row with the section's column count.
const fs = require("node:fs");
const P = process.argv[2] || "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const L = fs.readFileSync(P, "latin1").split(/\r?\n/);
const PIPE = /(?<!\\)(?:\\\\)*\|/g;
const hist = {};
const bad = [];
for (let i = 0; i < L.length; i++) {
  const s = L[i];
  if (!s.startsWith("|")) continue;
  const n = (s.match(PIPE) || []).length;
  hist[n] = (hist[n] || 0) + 1;
  if (n < 3) bad.push(i + 1 + ":" + n);
}
let sec2 = 0;
for (let i = 25; i < 136; i++) if ((L[i].match(PIPE) || []).length === 7) sec2++;
console.log("pipe histogram", JSON.stringify(hist));
console.log("rows with <3 pipes:", bad.length, bad.slice(0, 6).join(" "));
console.log("requirement rows (lines 26-136) with exactly 7 pipes:", sec2);
console.log("total lines", L.length);
