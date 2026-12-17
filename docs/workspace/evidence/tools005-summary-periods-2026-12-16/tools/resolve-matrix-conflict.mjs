// The matrix conflict is two lines added to the top of the same table by two lines of work: ours is the
// TOOLS-005 status row, main's (PR #2492, the ledger reconciliation) is its five entries. Neither side removed
// anything, so the resolution is the union, ordered by the section's own rule (newest first) — the
// reconciliation landed later in the day, so its rows go above ours. The script refuses if the block is not
// exactly that shape, so a surprise in either side stops the merge instead of being silently reordered.
import { readFileSync, writeFileSync } from "node:fs";

const PATH = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const raw = readFileSync(PATH, "utf8");
const nl = raw.includes("\r\n") ? "\r\n" : "\n";
const lines = raw.replace(/\r\n/g, "\n").split("\n");

const starts = lines.map((l, i) => [l, i]).filter(([l]) => l.startsWith("<<<<<<<")).map(([, i]) => i);
if (starts.length !== 1) throw new Error(`expected 1 conflict block, found ${starts.length}`);
const s = starts[0];
let sep = -1, end = -1;
for (let i = s + 1; i < lines.length; i += 1) {
  if (sep < 0 && lines[i] === "=======") sep = i;
  if (lines[i].startsWith(">>>>>>>")) { end = i; break; }
}
if (sep < 0 || end < 0) throw new Error("block has no ======= or >>>>>>> line");

const ours = lines.slice(s + 1, sep);
const theirs = lines.slice(sep + 1, end);
if (ours.length !== 1 || !/^\| 2026-12-16 \| TOOLS-005 \(Tools > Summarize honours the stored summarization periods\)/.test(ours[0])) {
  throw new Error(`ours is not the single TOOLS-005 row (lines=${ours.length}): ${ours.map((l) => l.slice(0, 60))}`);
}
if (theirs.length !== 5 || !theirs.every((l) => l.startsWith("| 2026-12-16 |"))) {
  throw new Error(`theirs is not the five reconciliation rows (lines=${theirs.length}): ${theirs.map((l) => l.slice(0, 60))}`);
}

const merged = [...lines.slice(0, s), ...theirs, ...ours, ...lines.slice(end + 1)].join("\n");
if (/^(<<<<<<<|=======|>>>>>>>)/m.test(merged)) throw new Error("a marker survived");
writeFileSync(PATH, merged.replace(/\n/g, nl));
console.log(`resolved matrix: kept_theirs=${theirs.length} kept_ours=${ours.length} order=reconciliation_then_TOOLS-005 rows_total=${merged.split("\n").filter((l) => l.startsWith("| 2026-")).length}`);
