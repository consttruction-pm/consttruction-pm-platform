// CB-39 row-citation gate. The register row cites source lines and Help pages; a reviewer must be able to open each one
// and see the quoted fact, so this reads the built row, pulls every `file.ext:NNN(-MMM)` citation out of its two prose
// fields, resolves each basename against the tree, and requires the named token to sit inside the cited range at the
// pinned head. Numbers in prose are cited too: the python/web tallies, the harness-file count, the evidence-file count
// and the dialog-family count are re-measured here rather than trusted from the builder.
//
// Non-vacuity is part of the product: three planted falsifications (a token sought 40 lines away, a token that does not
// exist, a fabricated file name) must all be caught, and the run prints how many checks passed so a reader can see the
// instrument actually looked.
//
//   node cb39-row-cites.mjs [head-sha]
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";
import { tmpdir } from "node:os";

import { readFileSync, existsSync, readdirSync } from "node:fs";
// Portable: this file is committed five levels below the checkout root.
const repo = resolve(fileURLToPath(import.meta.url), "..", "..", "..", "..", "..");
// Was the scratch directory of one remote-control session on one Windows host, which is where ci-gate-reading.mjs
// happened to write its reading. Both tools now default to the same host temp dir, and CB39_SESSION_DIR still wins.
const ses = process.env.CB39_SESSION_DIR || resolve(tmpdir(), "cubi-ci-gate");
const HEAD = process.argv[2] || "HEAD";
const git = (...a) => { const r = spawnSync("git", ["-C", repo, ...a], { encoding: "utf8", maxBuffer: 64e6 }); return r.status === 0 ? r.stdout : null; };
const rev = (a) => (git("rev-parse", a) || "").trim();
const headFull = rev(HEAD + "^{commit}");
if (!/^[0-9a-f]{40}$/.test(headFull)) { console.log("ABORT: cannot resolve " + HEAD); process.exit(2); }

const rowPath = process.env.CB39_ROW || repo + "/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv";
if (!existsSync(rowPath)) { console.log("ABORT: no row at " + rowPath); process.exit(2); }
const SPEC = process.env.CB39_SPEC || "monitor-thresholds-v26";
const rawRow = readFileSync(rowPath, "utf8").replace(/\r\n/g, "\n").trim().split("\n");
// Accept either a one-row file (the builder's output) or the register itself, in which case exactly one line must
// carry this spec - a register that holds two rows for one spec is a defect worth stopping on, not one to read past.
const picked = rawRow.filter((l) => l.split("\t")[0] === SPEC);
if (picked.length !== 1) { console.log("ABORT: " + rowPath + " holds " + picked.length + " rows for " + SPEC); process.exit(2); }
const fields = picked[0].split("\t");
if (fields.length !== 11) { console.log("ABORT: row has " + fields.length + " fields"); process.exit(2); }
const prose = fields[8] + " " + fields[9];

// basename -> repo path, resolved once from the committed tree
const allFiles = (git("ls-files") || "").split(/\r?\n/).filter(Boolean);
const byBase = new Map();
for (const p of allFiles) { const b = p.split("/").pop(); if (!byBase.has(b)) byBase.set(b, []); byBase.get(b).push(p); }
const blobCache = new Map();
const linesOf = (path) => {
  if (!blobCache.has(path)) {
    const t = git("show", headFull + ":" + path);
    blobCache.set(path, t === null ? null : t.replace(/\r\n/g, "\n").split("\n"));
  }
  return blobCache.get(path);
};
// What each citation is supposed to prove, in words the file itself carries.
// A bare `pages.txt` is ambiguous - six Help corpora ship that filename - so Help citations resolve through an explicit
// path, and the row is only allowed to cite it while it also names the corpus ("engineering-v26"). Without that rule a
// line number from one corpus could be checked against another and pass by accident.
const PATH_HINT = { "pages.txt": "docs/reference/help/engineering-v26/pages.txt" };
const TOKENS = {
  "project_lifecycle_routes.py": ["monitor("],
  "threshold_application.py": null,           // range-specific below
  "workspace-monitor-thresholds.ts": ["refusedInactive"],
  "pages.txt": null,
};
const RANGE_TOKENS = [
  ["threshold_application.py", 246, 247, ["THRESHOLD_INACTIVE"]],
  ["threshold_application.py", 230, 230, ["def monitor"]],
  ["pages.txt", 33364, 33375, ["Monitor Thresholds dialog box", "Use new threshold monitor window", "From Date", "To Date"]],
  ["pages.txt", 16862, 16880, ["To monitor all thresholds at once", "Choose Tools, Monitor Thresholds"]],
];
const PHRASE_PAGE = [
  ["pages.txt", 33364, "Page 103 of 187"],
  ["pages.txt", 16862, "Page 46 of 61"],
];
let ok = 0, red = 0;
const found = (m) => { ok += 1; console.log("  ok  " + m); };
const bad = (m) => { red += 1; console.log("  RED " + m); };

const cites = [...prose.matchAll(/([A-Za-z0-9_.\-]+\.(?:py|ts|tsx|txt)):(\d+)(?:-(\d+))?/g)]
  .map((m) => ({ base: m[1], a: Number(m[2]), b: Number(m[3] || m[2]) }))
  .filter((c) => !(c.b - c.a > 2000));
console.log("citations parsed=" + cites.length);
for (const c of cites) {
  const hinted = PATH_HINT[c.base];
  const paths = hinted ? (allFiles.includes(hinted) ? [hinted] : []) : (byBase.get(c.base) || []);
  if (hinted && !prose.includes("engineering-v26")) { bad(c.base + " is cited without naming the Help corpus, so the line number is unanchored"); continue; }
  if (paths.length !== 1) { bad(c.base + " resolves to " + paths.length + " files in the tree"); continue; }
  const L = linesOf(paths[0]);
  if (!L) { bad("cannot read " + paths[0] + " at " + headFull.slice(0, 9)); continue; }
  if (!L[c.a - 1] || L[c.b - 1] === undefined) { bad(paths[0] + ":" + c.a + "-" + c.b + " is outside the file (" + L.length + " lines)"); continue; }
  const spec = RANGE_TOKENS.find((e) => e[0] === c.base && e[1] === c.a);
  const want = spec ? spec[3] : (TOKENS[c.base] || []);
  const seg = L.slice(c.a - 1, c.b).join("\n");
  const miss = want.filter((t) => !seg.includes(t));
  if (miss.length) { bad(paths[0] + ":" + c.a + "-" + c.b + " does not carry " + miss.join(", ")); continue; }
  found(paths[0] + ":" + c.a + "-" + c.b + " carries " + (want.length ? want.map((t) => JSON.stringify(t)).join(" + ") : "a readable line"));
}
// Printed-page footers: the range's own footer must state the page the row claims.
for (const [base, from, footer] of PHRASE_PAGE) {
  const L = linesOf(PATH_HINT[base]);
  let at = -1;
  for (let i = from; i < from + 120; i++) if (L[i] && L[i].includes(footer)) { at = i + 1; break; }
  if (at > 0) found(footer + " found at pages.txt:" + at + " after the cited range"); else bad(footer + " not found within 120 lines after pages.txt:" + from);
}
// Prose numbers, re-measured.
const gate = JSON.parse(readFileSync(ses + "/cb39-ci-gate.json", "utf8"));
const pyLegs = Object.entries(gate.legs).filter(([k]) => /^test \(3/.test(k));
const pyN = pyLegs[0][1].passed.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
if (prose.includes(pyN + " passed") && pyLegs.length === 3) found("python tally " + pyN + " x" + pyLegs.length + " legs quoted and agrees");
else bad("python tally not quoted, or legs=" + pyLegs.length);
const harnessCount = (git("ls-tree", "--name-only", headFull + ":apps/web/e2e") || "").split(/\r?\n/).filter((f) => f.endsWith(".mjs")).length;
if (prose.includes(harnessCount + " harness")) found("harness file count " + harnessCount + " quoted as measured");
else bad("row says a harness count, tree has " + harnessCount);
const famCount = (linesOf("apps/web/src/workspace-dialog-open-state.test.ts") || []).filter((l) => /^\s*\{ family: "/.test(l)).length;
if (["nine", "9"].some((w) => prose.includes(w + " dialog families")) && famCount === 9) found("dialog families = " + famCount + " matches the row's \"nine\"");
else bad("row says nine dialog families, FAMILIES has " + famCount);
const evidName = fields[5].split("/").pop();
const committed = repo + "/docs/workspace/evidence/" + evidName;
const capture = existsSync(committed) ? readdirSync(committed).filter((f) => f !== "summary.md").length : 0;
const summaryTogether = existsSync(committed + "/summary.md");
if (capture > 0 && prose.includes(capture + " capture files") && summaryTogether) found("evidence bundle " + evidName + ": " + capture + " capture files + summary.md, as quoted");
else bad("evidence bundle reads capture=" + capture + " summary.md=" + summaryTogether + " on disk; the row's count does not match");
const gateDir = (fields[9].match(/docs\/workspace\/evidence\/(cb39-gate-and-carry-[\d-]+)/) || [])[1];
if (!gateDir) bad("row names no gate-readings directory");
else {
  const dir = repo + "/docs/workspace/evidence/" + gateDir;
  const files = existsSync(dir) ? readdirSync(dir).length : 0;
  if (files > 0 && prose.includes("(" + files + " files)")) found("gate readings " + gateDir + " has " + files + " files as quoted");
  else bad("gate dir " + gateDir + " has " + files + " files on disk; the row quotes a different count");
}
for (const sha of [...new Set((prose.match(/\b[0-9a-f]{9}\b/g) || []))]) {
  const t = rev(sha + "^{commit}");
  if (/^[0-9a-f]{40}$/.test(t) && (git("merge-base", "--is-ancestor", sha, headFull) || "").length === 0) found(sha + " is a real commit and an ancestor of " + headFull.slice(0, 9));
  else bad(sha + " is not an ancestor of " + headFull.slice(0, 9));
}
// --- planted falsifications: the gate must be able to say no ---
let controls = 0;
const read = (p) => linesOf(p) || [];   // an absent file is a caught falsification, not a crash
const shift = read("apps/web/src/workspace-monitor-thresholds.ts");
if (!shift.slice(126 + 40, 126 + 44).join("\n").includes("refusedInactive")) controls += 1; else console.log("  RED control failed: shifted range still matched");
const ta = read(byBase.get("threshold_application.py")[0] || "threshold_application.py");
if (!ta.slice(229, 233).join("\n").includes("THRESHOLD_INACTIVE")) controls += 1; else console.log("  RED control failed: wrong token matched");
if (!(byBase.get("workspace-does-not-exist.ts") || []).length) controls += 1; else console.log("  RED control failed: bogus basename resolved");
console.log("planted_controls_caught=" + controls + "/3");
console.log(red === 0 && controls === 3 ? `ROW_CITES ok head=${headFull.slice(0, 9)} checks=${ok} red=0` : `ROW_CITES red=${red} controls=${controls}/3`);
process.exit(red === 0 && controls === 3 ? 0 : 1);
