const fs = require("fs");
const M = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const lines = fs.readFileSync(M, "utf8").split("\n");
const i = lines.findIndex((l) => l.includes("WS-009 (RTL/LTR across windows"));
const row = lines[i];
console.log("line", i + 1, "pipes", (row.match(/\|/g) || []).length, "starts", row.startsWith("|"), "ends", row.trimEnd().endsWith("|"));
// non-ASCII inventory in the row
const set = new Map();
for (const ch of row) {
  const c = ch.codePointAt(0);
  if (c < 128) continue;
  const k = "U+" + c.toString(16).toUpperCase().padStart(4, "0");
  set.set(k, (set.get(k) || 0) + 1);
}
console.log("non-ascii:", [...set.entries()].map(([k, v]) => k + "x" + v).join(" "));
const suspicious = [...set.keys()].filter((k) => {
  const c = parseInt(k.slice(2), 16);
  return (c >= 0x3000 && c <= 0x30ff) || (c >= 0x4e00 && c <= 0x9fff) || (c >= 0x0660 && c <= 0x0669) || c === 0x06c0;
});
console.log("suspicious(CJK/Arabic-Indic/U+06C0):", suspicious.length ? suspicious.join(" ") : "none");
console.log("row cells:", row.split("|").slice(1, 5).map((s) => s.trim().slice(0, 60)));
