// Splice the WS-009 §2.1 row into the acceptance matrix, directly after the §2.1 table separator.
// Fails loudly if the anchor lines are not what this unit measured.
const fs = require("fs");
const MATRIX = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const ROW = "C:/Users/SAAM FF/AppData/Local/cubi-pro004/ws009-matrix-row-final.md";
const src = fs.readFileSync(MATRIX, "utf8");
const lines = src.split("\n");
const h = lines.findIndex((l) => l.startsWith("### 2.1 Status updates"));
if (h < 0) throw new Error("no 2.1 heading");
let sep = -1;
for (let i = h; i < lines.length; i++) {
  if (lines[i].trim() === "|---|---|---|---|") { sep = i; break; }
}
if (sep < 0) throw new Error("no separator after 2.1");
if (!lines[sep + 1].startsWith("| 2026-12-14 | SCH-006")) {
  throw new Error("unexpected first data row: " + lines[sep + 1].slice(0, 80));
}
const row = fs.readFileSync(ROW, "utf8").replace(/\s+$/, "");
if (row.includes("<") && /<[A-Z][A-Z0-9-]*>/.test(row)) throw new Error("placeholder left in row");
if (!row.startsWith("| 2026-12-14 | WS-009")) throw new Error("row does not start as expected");
if (!row.trimEnd().endsWith("|")) throw new Error("row does not end with a pipe");
if (src.includes("WS-009 (RTL/LTR across windows")) throw new Error("row already present");
lines.splice(sep + 1, 0, row);
fs.writeFileSync(MATRIX, lines.join("\n"), "utf8");
console.log("inserted after matrix line", sep + 1, "row length", row.length, "chars");
console.log("next rows now:");
for (let i = sep; i <= sep + 2; i++) console.log(" ", i + 1, lines[i].slice(0, 110));
