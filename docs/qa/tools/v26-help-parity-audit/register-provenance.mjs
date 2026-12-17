// CB-45 step 1: provenance of the coordinates written into help-coverage-matrix.tsv.
//
// The matrix is generated, so a coordinate in its audit_evidence column is a symptom: the citation is authored in
// some upstream register or in the generator's own AREAS table. Repairing the generated file would be overwritten by
// the next build and would leave the real drift in place, so this script answers one question only - for each
// coordinate the matrix carries, which committed source spells it verbatim?
//
// It also records, per coordinate, whether the cited line still exists, so a "found in upstream" answer can be read
// together with "and it is stale there too".
//
// Usage: node register-provenance.mjs [repo-root]      (defaults to the repository this file sits in)
// Exit: 0 when the attribution discriminates; throws when its planted control cannot be separated from a real cite.
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SELF_REPO = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const repo = path.resolve(process.argv.slice(2).find((a) => !a.startsWith("--")) || SELF_REPO).replace(/\\/g, "/");
const A = "docs/qa/tools/v26-help-parity-audit";
const MATRIX = A + "/help-coverage-matrix.tsv";

// Sources that the generator reads when it writes audit_evidence, in the order build-help-coverage-matrix.mjs does.
const SOURCES = [
  ["topic-verdicts", A + "/help-topic-verdicts.tsv"],
  ["generator-AREAS", A + "/build-help-coverage-matrix.mjs"],
  ["toolbar-parity", A + "/help-toolbar-parity.tsv"],
  ["toolbar-register", A + "/toolbar-verdicts.tsv"],
  ["e2e-suite", "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"],
  ["key-matrix", A + "/help-key-matrix.tsv"],
  ["command-register", A + "/cubi-command-register.tsv"],
];

const COORD = /([A-Za-z0-9_./-]+\.(?:ts|tsx|js|mjs|py|txt|json|md)):(\d{1,6})(?:\s*[-–]\s*(\d{1,6}))?/g;
const baseCache = {};
const body = {};
function lines(rel) {
  if (!(rel in body)) {
    try { body[rel] = readFileSync(path.join(repo, rel), "latin1").split(/\r?\n/); } catch { body[rel] = null; }
  }
  return body[rel];
}
const srcText = SOURCES.map(([k, rel]) => [k, rel, existsSync(path.join(repo, rel)) ? readFileSync(path.join(repo, rel), "latin1") : null]);

const rows = lines(MATRIX) || [];
const header = (rows[0] || "").split("\t");
const CI = header.indexOf("audit_evidence");
const seen = new Map();
for (let i = 1; i < rows.length; i++) {
  const f = (rows[i] || "").split("\t");
  const cell = f[CI] || "";
  let m; COORD.lastIndex = 0;
  while ((m = COORD.exec(cell))) {
    const rel = m[1].startsWith("docs/") || m[1].startsWith("src/") || m[1].startsWith("apps/") || m[1].includes("/") ? m[1] : guess(m[1]);
    const key = m[1] + ":" + m[2] + (m[3] ? "-" + m[3] : "");
    if (!seen.has(key)) seen.set(key, { written: key, bare: m[1], rel, line: Number(m[2]), to: Number(m[3] || m[2]), matrixRows: [], where: [] });
    const rec = seen.get(key);
    if (rec.matrixRows.length < 4) rec.matrixRows.push(i + 1);
    rec.count = (rec.count || 0) + 1;
  }
}
// cite "workspace-desktop-shell.ts:1303" is written without a directory; resolve it to the single shipped file of
// that basename, and say so when several share the name.
function guess(bare) {
  if (bare in baseCache) return baseCache[bare];
  const dirs = ["apps/web/src/", "src/construction_pm/", "src/construction_pm/http/", A + "/", "docs/reference/help/engineering-v26/", "docs/reference/help/administration-v26/", "docs/reference/help/user-guide-v26/"];
  let hit = null, n = 0;
  for (const d of dirs) { const p = d + bare; if (existsSync(path.join(repo, p))) { n++; hit = p; } }
  const out = n === 1 ? hit : "UNRESOLVED:" + bare;
  baseCache[bare] = out;
  return out;
}

let unresFile = 0, beyond = 0, okLine = 0, upstream = 0, orphan = 0;
const provenance = {};
for (const rec of seen.values()) {
  for (const [k, , text] of srcText) {
    if (text && (text.includes(rec.written) || text.includes(rec.bare + ":" + rec.line))) {
      (provenance[k] = provenance[k] || { coords: 0, matrixRows: 0 }).coords++;
      provenance[k].matrixRows += rec.matrixRows.length ? 1 : 0;
      rec.where.push(k);
    }
  }
  if (!rec.where.length) orphan++;
  const L = lines(rec.rel);
  if (!L) { unresFile++; rec.state = "file-unresolved"; continue; }
  if (rec.to > L.length - 1) { beyond++; rec.state = "beyond-end-of-file"; }
  else { okLine++; rec.state = "line-exists"; }
}
const byState = {};
for (const rec of seen.values()) byState[rec.state || "file-unresolved"] = (byState[rec.state || "file-unresolved"] || 0) + 1;

for (const rec of [...seen.values()].sort((a, b) => (b.count || 1) - (a.count || 1)).slice(0, 40)) {
  console.log(rec.written + "  -> " + (rec.rel === rec.bare ? "same" : rec.rel) + "  file=" + (rec.rel.startsWith("UNRESOLVED") ? "UNRESOLVED" : "ok") +
    " state=" + rec.state + " cites=" + (rec.count || 1) + " upstream=[" + rec.where.join(",") + "] matrixRows~" + rec.matrixRows.join("/"));
}
console.log("PROVENANCE coordinates=" + seen.size + " orphan_not_in_any_committed_source=" + orphan);
console.log("STATES " + Object.entries(byState).map(([k, v]) => k + "=" + v).join(" "));
for (const [k, v] of Object.entries(provenance).sort((a, b) => b[1].coords - a[1].coords)) console.log("source " + k + " coords=" + v.coords);
console.log("PROVENANCE done unique=" + seen.size + " unresolved_file=" + unresFile + " beyond_eof=" + beyond + " line_exists=" + okLine);

// Negative control: the attribution must be able to say "no source". A literal that exists nowhere is planted as a
// fake coordinate, and the same lookup must return zero sources for it while still returning topic-verdicts for a
// real one. Without this, "orphan=0" could mean "every citation traced" or "the matcher always answers yes".
const realProbe = [...seen.values()].find((r) => r.where.includes("topic-verdicts"));
const fakeKey = "nonexistent-file-for-control.ts:99999";
const fakeWhere = srcText.filter(([, , t]) => t && t.includes(fakeKey)).map(([k]) => k);
const realWhere = realProbe ? srcText.filter(([, , t]) => t && t.includes(realProbe.written)).map(([k]) => k) : [];
console.log("CONTROL planted_fake_sources=" + (fakeWhere.length ? "RED:" + fakeWhere.join(",") : "0 (correct)") +
  " real_probe=" + (realProbe ? realProbe.written : "none") + " sources=" + (realWhere.join(",") || "NONE-RED") +
  " verdict=" + (!fakeWhere.length && realWhere.includes("topic-verdicts") ? "ok" : "RED"));
if (fakeWhere.length > 0 || !realWhere.includes("topic-verdicts")) throw new Error("provenance control RED: the source matcher cannot discriminate a planted citation from a real one");
