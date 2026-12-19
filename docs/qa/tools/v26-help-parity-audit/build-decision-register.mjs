/* ==========================================================================
   CUBI Engineering — decision register builder
   --------------------------------------------------------------------------
   Reads the 2026-12-05 analysis export (cross-reference.csv) and writes one
   row per decision-bound Help topic: status not VERIFIED and not one of the 11
   rows that already carry a dedicated test (those are engineering work with a
   named test, not decisions).

   The register separates what needs the product owner from what is engineering
   work. It never invents a decision: every owner row carries "awaiting owner".
   Input is the audit export; the repo copy is committed next to the matrix so
   the plan can be reviewed without the external folder.

   Run:
     node docs/qa/tools/v26-help-parity-audit/build-decision-register.mjs \
       [path/to/cross-reference.csv]
   Writes: docs/branding/design-system/evidence/engineering-decision-register-2026-12-05.tsv
   ========================================================================== */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(here, "../../../..");
const SRC = process.argv[2] || "C:/Users/SAAM FF/Documents/cubi-audit-analysis/cross-reference.csv";
const OUT = path.join(REPO, "docs/branding/design-system/evidence/engineering-decision-register-2026-12-05.tsv");

const DEDICATED = new Set(["T076", "T536", "T559", "T688", "T713", "T720", "T721", "T727", "T729", "T734", "T740"]);

/* Minimal RFC-4180 reader: the export quotes every field and may embed commas. */
function parseCsv(text) {
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i += 1; }
      else if (ch === '"') quoted = false;
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(field); field = ""; }
    else if (ch === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
    else if (ch !== "\r") field += ch;
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  return rows;
}

const text = fs.readFileSync(SRC, "utf8").replace(/^\uFEFF/, "");
const [header, ...body] = parseCsv(text);
const idx = Object.fromEntries(header.map((h, i) => [h, i]));
const pick = (r, k) => r[idx[k]] || "";

const OWNER = "product owner";
const ENG = "engineering (this line)";

function classify(basis, bundle) {
  switch (basis) {
    case "section-write-blocked":
    case "section-write-session":
      return {
        blocker: "write contract", approver: OWNER, status: "awaiting owner",
        decision: "Approve or decline an in-session write contract for this procedure; Activities and WBS authoring already have one (D-42), the rest of the prototype stays display-only (D-22).",
        next: "Owner decision, then implement and evidence it with its own checks.",
      };
    case "reference-rule":
    case "reference-unlisted":
      return {
        blocker: "preference / chrome model", approver: OWNER, status: "awaiting owner",
        decision: "Decide whether this product preference/chrome surface (menus, docks, tabs, layout files) is in scope for the prototype.",
        next: "Scope decision; if in scope, one shared preference model plus per-row evidence.",
      };
    case "section-none":
    case "section-no-surface":
      return {
        blocker: "surface / workspace scope", approver: OWNER, status: "awaiting owner",
        decision: "Confirm that this surface stays out of the Engineering prototype (it belongs to another workspace or is not a browser surface).",
        next: "Scope decision; if out, keep it REMAINING with the reason rather than a fake PASS.",
      };
    case "capability-rule":
      return {
        blocker: "implementation / test gap", approver: ENG, status: "open - engineering",
        decision: "None — this is engineering work, not a product decision.",
        next: "Implement the behaviour, then add or extend a check that drives it.",
      };
    case "section-display":
      return {
        blocker: "display procedure not reproduced", approver: ENG, status: "open - engineering",
        decision: "None — the surface shows the data; only the printed procedure is missing.",
        next: "Reproduce the printed procedure or keep it PARTIAL with the gap named.",
      };
    default:
      return {
        blocker: "unclassified", approver: ENG, status: "open - engineering",
        decision: "Classify this row before acting on it.", next: "Review basis and decide.",
      };
  }
}

const out = [[
  "help_id", "chapter", "section", "help_page", "topic", "bundle", "current_status", "basis",
  "blocker_type", "decision_needed", "approver", "existing_evidence", "decision_status", "next_action",
]];
const counts = { rows: 0, owner: 0, eng: 0, excludedVerified: 0, excludedDedicated: 0 };
const byBlocker = {};

/* The audit export predates the prototype work on this line: a topic can still read PARTIAL/REMAINING here
   after the matrix proved it, and it can still carry the D-12 write-blocked basis that the owner's 2026-12-05
   amendment removed. The matrix is the live report for the prototype, so every field the matrix measures —
   status, basis and evidence — is taken from it. The export still supplies the topic list and the rows the
   matrix does not cover. Nothing is invented here: a row only leaves "awaiting owner" when the matrix carries
   a different, evidenced basis for it. */
const MATRIX_TSV = path.join(REPO, "docs/branding/design-system/evidence/engineering-help-parity.tsv");
const matrixRows = new Map();
if (fs.existsSync(MATRIX_TSV)) {
  const [mh, ...mb] = fs.readFileSync(MATRIX_TSV, "utf8").replace(/^\uFEFF/, "").split(/\r?\n/).filter(Boolean).map((l) => l.split("\t"));
  const mi = Object.fromEntries(mh.map((h, i) => [h, i]));
  for (const r of mb) matrixRows.set(`${r[mi.topic]}|${r[mi.page]}`, {
    status: r[mi.prototype_status] || "", basis: r[mi.basis] || "", evidence: r[mi.evidence] || "",
  });
}
const live = (topic, page) => matrixRows.get(`${topic}|${page}`);
let basisFollowed = 0;

for (const r of body) {
  if (!pick(r, "topic_id")) continue;
  const id = pick(r, "topic_id");
  if (pick(r, "status") === "VERIFIED") { counts.excludedVerified += 1; continue; }
  if (DEDICATED.has(id)) { counts.excludedDedicated += 1; continue; }
  const topic = pick(r, "topic");
  const m = live(topic, pick(r, "help_page"));
  const basis = (m && m.basis) || pick(r, "basis");
  const status = (m && m.status) || pick(r, "status");
  const evidence = m ? m.evidence || "-" : pick(r, "evidence") || "-";
  if (m && m.basis && m.basis !== pick(r, "basis")) basisFollowed += 1;
  const c = classify(basis, pick(r, "bundle_id"));
  if (status === "VERIFIED") {
    counts.rows += 1;
    counts.eng += 1;
    byBlocker["closed - implemented and evidenced"] = (byBlocker["closed - implemented and evidenced"] || 0) + 1;
    out.push([
      id, pick(r, "chapter"), pick(r, "section"), pick(r, "help_page"), topic, pick(r, "bundle_id"),
      "VERIFIED", basis, "closed - implemented and evidenced",
      "None — Help v26 defines this as a standard Engineering capability, and the owner's 2026-12-05 direction put it inside the session write contract (D-42).",
      ENG, evidence, "closed - verified in prototype",
      `None — verified in the prototype by ${(evidence === "-" ? "-" : evidence).replace(/\s+/g, ", ")}.`,
    ]);
    continue;
  }
  counts.rows += 1;
  counts[c.approver === OWNER ? "owner" : "eng"] += 1;
  byBlocker[c.blocker] = (byBlocker[c.blocker] || 0) + 1;
  out.push([
    id, pick(r, "chapter"), pick(r, "section"), pick(r, "help_page"), topic, pick(r, "bundle_id"),
    status, basis, c.blocker, c.decision, c.approver, evidence, c.status, c.next,
  ]);
}

const tsv = out.map((row) => row.map((v) => String(v).replace(/[\t\n\r]+/g, " ").trim()).join("\t")).join("\n") + "\n";
fs.writeFileSync(OUT, tsv, "utf8");

console.log(JSON.stringify({
  source: SRC, out: OUT, rows: counts.rows, owner: counts.owner, engineering: counts.eng,
  excludedVerified: counts.excludedVerified, excludedDedicated: counts.excludedDedicated,
  basisFollowedMatrix: basisFollowed, byBlocker,
}, null, 2));
