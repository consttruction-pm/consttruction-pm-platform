// Inserts one §2.1 row directly under the header separator of the "Status updates" table, newest-first.
// Guards: the heading must be where it was measured, the separator must be the next non-empty line, and the
// inserted line must be a 4-column row. Refuses to insert twice (idempotence check on a fingerprint).
//   node insert-row21.cjs <row-file> [--dry]
const fs = require("node:fs");
const P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const rowFile = process.argv[2];
const dry = process.argv.includes("--dry");
if (!rowFile) throw new Error("usage: node insert-row21.cjs <row-file> [--dry]");
const row = fs.readFileSync(rowFile, "utf8").replace(/\r?\n+$/, "");
const text = fs.readFileSync(P, "latin1");
const nl = text.includes("\r\n") ? "\r\n" : "\n";
const lines = text.split(/\r?\n/);
const h = lines.findIndex((s) => s.startsWith("### 2.1 Status updates"));
if (h === -1) throw new Error("section 2.1 heading not found");
if (lines[h + 2] !== "| Date | ID | New status | Evidence |") {
  throw new Error(`unexpected header at line ${h + 3}: ${JSON.stringify(lines[h + 2])}`);
}
if (lines[h + 3] !== "|---|---|---|---|") {
  throw new Error(`unexpected separator at line ${h + 4}: ${JSON.stringify(lines[h + 3])}`);
}
const cells = (row.match(/(?<!\\)(?:\\\\)*\|/g) || []).length;
if (cells !== 5) throw new Error(`row has ${cells} structural pipes, expected 5 for a 4-column table`);
const fingerprint = row.slice(0, 200);
if (lines.some((s) => s.includes(fingerprint.slice(60)))) throw new Error("row already inserted - refusing to duplicate");
lines.splice(h + 4, 0, row);
console.log(`inserting at 1-based line ${h + 5}, pipes ${cells}, bytes ${row.length}`);
console.log("first 160: " + row.slice(0, 160));
if (!dry) fs.writeFileSync(P, Buffer.from(lines.join(nl), "latin1"));
console.log(dry ? "DRY: nothing written" : "written");
