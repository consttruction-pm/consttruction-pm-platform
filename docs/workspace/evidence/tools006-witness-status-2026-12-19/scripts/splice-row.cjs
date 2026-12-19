// Assertion-guarded line splice for the CRLF matrix file. Reads ops from a JSON file so markdown prose,
// backticks and Persian text never pass through a shell string.
//
//   node splice-row.cjs ops.json            -> applies and writes
//   node splice-row.cjs ops.json --dry      -> reports only
//
// Each op: { "line": 82, "expect": "<exact substring that must appear once>", "replace": "<new text>" }
// A line whose structural pipe count changes is refused: the matrix is a table, and a stray pipe silently
// splits a row.
const fs = require("node:fs");
const P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const opsPath = process.argv[2];
const dry = process.argv.includes("--dry");
const ops = JSON.parse(fs.readFileSync(opsPath, "utf8"));
const PIPE = /(?<!\\)(?:\\\\)*\|/g;
const text = fs.readFileSync(P, "latin1");
const nl = text.includes("\r\n") ? "\r\n" : "\n";
const lines = text.split(/\r?\n/);
for (const op of ops) {
  const i = op.line - 1;
  const s = lines[i];
  if (typeof s !== "string") throw new Error(`line ${op.line} does not exist`);
  const hits = s.split(op.expect).length - 1;
  if (hits !== 1) throw new Error(`line ${op.line}: anchor appears ${hits} times, expected exactly 1 :: ${op.expect.slice(0, 60)}`);
  const before = (s.match(PIPE) || []).length;
  const after = (s.split(op.expect).join(op.replace).match(PIPE) || []).length;
  if (before !== after) throw new Error(`line ${op.line}: structural pipes would change ${before} -> ${after}`);
  lines[i] = s.split(op.expect).join(op.replace);
  console.log(`ok line ${op.line}: ${s.length} -> ${lines[i].length} bytes, pipes ${before}`);
}
if (!dry) fs.writeFileSync(P, Buffer.from(lines.join(nl), "latin1"));
console.log(dry ? "DRY: nothing written" : "written");
