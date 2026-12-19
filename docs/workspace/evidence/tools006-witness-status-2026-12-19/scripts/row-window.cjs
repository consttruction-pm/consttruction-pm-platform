// Prints a byte window of one matrix line: node row-window.cjs <line> <from> <len>
const fs = require("node:fs");
const P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const lines = fs.readFileSync(P, "latin1").split(/\r?\n/);
const n = Number(process.argv[2]);
const from = Number(process.argv[3] || 0);
const len = Number(process.argv[4] || 1200);
const s = lines[n - 1];
console.log("line " + n + " bytes=" + s.length + " window=" + from + ".." + (from + len));
console.log(s.slice(from, from + len));
