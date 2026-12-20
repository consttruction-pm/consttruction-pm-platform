// Extracts the verdict-relevant lines of one Actions job log into the evidence directory.
// Reads the unzipped per-job log, drops the runner's timestamp prefix and ANSI colour codes, and keeps the
// first occurrence of each distinct message, so the recorded transcript is the harness's own output lines.
const fs = require("node:fs");
const path = require("node:path");
const PATTERNS = [
  "pinned_to=", "checkout_head=", "result=", "scenarios=", "witness_exit=", "harness_exit=",
  "FILE ", "VERDICT ", "WITNESS_ACCEPTABLE", "NO_VERDICT_INSTRUMENT", "HARNESS_NOT_ON_TARGET",
  "exceptions=", "captured scenario",
];
const run = process.argv[2];
// node.exe reads "/tmp" as C:\tmp, so the caller passes the Windows path that msys actually maps to.
const dir = process.argv[3] || `C:/tmp/w${run}`;
const alt = `${process.env.TEMP || ""}/w${run}`;
const base = fs.existsSync(dir) ? dir : alt;
if (!fs.existsSync(base)) { console.log(`NO_LOG_DIR ${base}`); process.exit(3); }
const files = [];
(function walk(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p);
    else if (/\.(txt|log)$/i.test(e.name)) files.push(p);
  }
})(base);
const seen = new Set();
const kept = [];
for (const f of files.sort()) {
  const text = fs.readFileSync(f, "latin1");
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/\x1b\[[0-9;]*m/g, "").replace(/^\d+:/, "").replace(/^20\d\d-\d\d-\d\dT[\d:.]+Z\s*/, "").trimEnd();
    if (!line.trim()) continue;
    if (!PATTERNS.some((p) => line.includes(p))) continue;
    if (line.trimStart().startsWith("#") || line.includes("echo ") || line.includes("grep ")) continue;
    const key = line.trim();
    if (seen.has(key)) continue;
    seen.add(key);
    kept.push(key);
  }
}
console.log(`run=${run} base=${base} files=${files.length} kept=${kept.length}`);
console.log(kept.join("\n"));
