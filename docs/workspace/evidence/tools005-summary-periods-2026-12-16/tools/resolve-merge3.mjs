// Merge-3 conflict resolution: both conflicts are pure unions (an import list and two ledger rows), so the
// resolution is to keep both sides and drop the three marker lines. The script asserts the marker census
// before touching anything, prints what it removed, and refuses if any marker survives.
import { readFileSync, writeFileSync } from "node:fs";

const FILES = [
  "apps/web/src/workspace-administration.test.ts",
  "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
];
const PLAN = {
  "apps/web/src/workspace-administration.test.ts": { ours: ["  parseSummarizePeriods,"], theirs: ["  parseSiteDecisions,"] },
  "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md": { oursCount: 1, theirsCount: 1 },
};

for (const path of FILES) {
  const text = readFileSync(path, "utf8");
  const eol = text.includes("\r\n") ? "\r\n" : "\n";
  const lines = text.split(/\r?\n/);
  const starts = lines.filter((l) => l.trim().startsWith("<<<<<<<")).length;
  const seps = lines.filter((l) => l.trim() === "=======").length;
  const ends = lines.filter((l) => l.trim().startsWith(">>>>>>>")).length;
  if (starts !== 1 || seps !== 1 || ends !== 1) {
    throw new Error(`${path}: marker census ${starts}/${seps}/${ends}, expected 1/1/1`);
  }
  const iStart = lines.findIndex((l) => l.trim().startsWith("<<<<<<<"));
  const iSep = lines.findIndex((l) => l.trim() === "=======");
  const iEnd = lines.findIndex((l) => l.trim().startsWith(">>>>>>>"));
  if (!(iStart < iSep && iSep < iEnd)) throw new Error(`${path}: markers out of order`);
  const ours = lines.slice(iStart + 1, iSep);
  const theirs = lines.slice(iSep + 1, iEnd);
  const want = PLAN[path];
  if (want.ours) for (const needle of want.ours) if (!ours.some((l) => l.trim() === needle.trim())) throw new Error(`${path}: ours side lost "${needle}"`);
  if (want.theirs) for (const needle of want.theirs) if (!theirs.some((l) => l.trim() === needle.trim())) throw new Error(`${path}: theirs side lost "${needle}"`);
  if (want.oursCount && ours.filter((l) => l.trim()).length !== want.oursCount) throw new Error(`${path}: ours block has ${ours.filter((l) => l.trim()).length} rows, expected ${want.oursCount}`);
  if (want.theirsCount && theirs.filter((l) => l.trim()).length !== want.theirsCount) throw new Error(`${path}: theirs block has ${theirs.filter((l) => l.trim()).length} rows, expected ${want.theirsCount}`);
  // Alphabetical union for the import list; ledger order preserved for the matrix.
  const merged = path.endsWith(".test.ts") ? [...ours, ...theirs].sort((a, b) => a.trim().localeCompare(b.trim())) : [...ours, ...theirs];
  const out = [...lines.slice(0, iStart), ...merged, ...lines.slice(iEnd + 1)].join(eol);
  if (out.includes("<<<<<<<") || out.includes(">>>>>>>")) throw new Error(`${path}: markers survive`);
  writeFileSync(path, out);
  console.log(`${path}: union resolved ours=${ours.length} theirs=${theirs.length} eol=${eol === "\r\n" ? "CRLF" : "LF"}`);
}
