#!/usr/bin/env node
/**
 * CB-42: the print-letter drift census (ENG-KEY-K004, ENG-KEY-K005).
 *
 * CB-19 re-probed these two File hot keys on 2026-12-11 (docs/workspace/evidence/line5-print-letters-v26-2026-12-11)
 * and moved both rows off the 2026-12-01 reading. Its K004 row is honest for that head and says so out loud:
 * "18 control nodes contain no scaling, header, footer, Options tab or printer control (S3)". Since then CB-29
 * (page tab + scaling, eaa91b13d), CB-30 (Header/Footer bands, f03b9526e / e99cd6407) and CB-31 (Options tab,
 * b5d7692d8) merged, each with its own browser witness. The row therefore now asserts four absences that shipped
 * code fills, while its verdict still reads VERIFIED - the same drift class CB-33 closed for GAP rows, just
 * pointing the other way (an understated parity rather than an overstated gap).
 *
 * This file is the instrument, not the note: it parses the claim out of the register row, measures the served
 * sources, and checks each claimed absence against a merged browser witness. It refuses to report anything when
 * its own scans look broken, so a green run means the vocabulary was really collected.
 *
 *   node docs/qa/tools/v26-help-parity-audit/print-letters-drift-census.mjs
 *   CB42_ASSERT_RESOLVED=1 node ... # exits non-zero while the drift survives, so the same tool proves the fix
 */
import { readFileSync, existsSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = resolve(fileURLToPath(new URL(".", import.meta.url)), "..", "..", "..", "..");
const webSrc = join(repoRoot, "apps", "web", "src");
const matrixPath = join(repoRoot, "docs", "qa", "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv");
const setupPath = join(webSrc, "workspace-page-setup.ts");
const dialogsPath = join(webSrc, "workspace-dialogs.ts");
const shellPath = join(webSrc, "workspace-desktop-shell.ts");
const evidenceRoot = join(repoRoot, "docs", "workspace", "evidence");
const ASSERT_RESOLVED = process.env.CB42_ASSERT_RESOLVED === "1";

/** The claim CB-19 recorded, in the row's own words. The census fails if the sentence is not there, because then
 *  there is nothing to review and a silent pass would be a lie about having checked.
 *  Anchored on CB-19's present-tense wording, not the bare list: the corrected row quotes the same five controls in
 *  the past tense ("the 18 control nodes of S3 carried no scaling..."), and a regex loose enough to match that would
 *  never let CB42_ASSERT_RESOLVED go green on a row that has been fixed. */
const CLAIM = /control nodes contain no scaling, header, footer, Options tab or printer control/;

function read(file) { return readFileSync(file, "utf8"); }

/** A literal `export const NAME = ["a", "b"] as const` vocabulary, read from its declaration. */
function listLiteral(source, name) {
  const hit = new RegExp(`export const ${name} = \\[([^\\]]*)\\]`, "m").exec(source);
  if (!hit) throw new Error(`REFUSE: ${name} is no longer a literal array in workspace-page-setup.ts - re-read the module`);
  return [...hit[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
}

const setup = read(setupPath);
const dialogs = read(dialogsPath);
const shell = read(shellPath);
const served = setup + dialogs + shell;
const tabs = listLiteral(setup, "PAGE_SETUP_TABS");
const scalingModes = listLiteral(setup, "PAGE_SETUP_SCALING_MODES");
const includeOn = listLiteral(setup, "PAGE_SETUP_INCLUDE_ON");

// Hooks a browser probe can actually see: a literal data-page-setup-* attribute, or a dataset assignment
// (element.dataset.pageSetupBand is the attribute data-page-setup-band). CB-41's harness parity test learned
// that reading only the literal form hides half the vocabulary.
const hooks = new Set();
for (const m of served.matchAll(/\bdata-page-setup[a-z0-9-]*/g)) hooks.add(m[0]);
for (const m of served.matchAll(/\.dataset\.(pageSetup[A-Za-z]+)\s*=/g)) {
  hooks.add("data-" + m[1].replace(/[A-Z]/g, (ch) => "-" + ch.toLowerCase()));
}
const identifiers = new Set();
for (const m of served.matchAll(/\bpageSetup[A-Za-z0-9]+/g)) identifiers.add(m[0]);

/** What the dialog carries for each of the five things CB-19 recorded as missing. Each item needs a control the
 *  dialog renders, not merely a type that exists in the module. */
const measured = {
  scaling: scalingModes.length >= 2 && /pageSetupScalingMode/.test(served) && /data-page-setup-scaling\b/.test(served),
  header: tabs.includes("header") && /pageSetupBandMarkup/.test(served) && includeOn.length >= 2,
  footer: tabs.includes("footer") && /PAGE_SETUP_FOOTER_INCLUDE_ON/.test(setup) && /pageSetupBandMarkup/.test(served),
  options: tabs.includes("options") && /pageSetupFitWide/.test(served) && /pageSetupFitTall/.test(served),
  // A printer chooser, specifically: something that names a printer or asks the platform for one.
  printer: /\b(printerName|selectPrinter|printer picker)/i.test(served),
};

/** The merged browser witness that backs each item, read out of its own artifact. A scenario "proves" an item only
 *  when its own title names it, so the counts below are quotable rather than a unit's overall scenario total. */
const WITNESSES = {
  scaling: { dir: "page-setup-v26-2026-12-13", unit: "CB-29", re: /percent|zoom|fit mode/i },
  header: { dir: "page-setup-v26-2026-12-14", unit: "CB-30", re: /Header tab|band/i },
  footer: { dir: "page-setup-v26-2026-12-14", unit: "CB-30", re: /Footer on the last|band/i },
  options: { dir: "page-setup-v26-2026-12-14-options", unit: "CB-31", re: /Options tab/i },
};
const witnessCache = new Map();
function witnessTitles(dir) {
  if (witnessCache.has(dir)) return witnessCache.get(dir);
  const file = join(evidenceRoot, dir, "page-setup-v26.json");
  if (!existsSync(file)) throw new Error(`REFUSE: ${dir}/page-setup-v26.json is gone - the row correction needs this witness`);
  const j = JSON.parse(read(file));
  const titles = (j.scenarios || []).map((s) => s.name || s.title || s.id || "");
  if (!titles.length) throw new Error(`REFUSE: ${dir} declares 0 scenarios - it cannot vouch for anything`);
  if (!/^[0-9a-f]{40}$/.test(String(j.testedCodeSha))) throw new Error(`REFUSE: ${dir} has no full tested sha`);
  const entry = { titles, sha: String(j.testedCodeSha) };
  witnessCache.set(dir, entry);
  return entry;
}
const witnessRows = [];
const proofCount = {};
for (const [name, w] of Object.entries(WITNESSES)) {
  const { titles, sha } = witnessTitles(w.dir);
  const hits = titles.filter((t) => w.re.test(t));
  proofCount[name] = hits.length;
  witnessRows.push(`${w.unit} ${w.dir} sha=${sha.slice(0, 9)} scenarios=${titles.length} ${name}_scenarios=${hits.length}`);
  if (!hits.length) throw new Error(`REFUSE: ${w.dir} has no scenario naming ${name} - the citation would be unsupported`);
}
// Deduplicate the per-unit line, since CB-30 proves both band tabs.
const witnessSummary = [...new Set(witnessRows.map((r) => r.split(" ")[1]))].map((dir) => {
  const row = witnessRows.find((r) => r.includes(dir));
  const unit = row.split(" ")[0];
  const names = Object.entries(WITNESSES).filter(([, w]) => w.dir === dir).map(([n]) => `${n}=${proofCount[n]}`);
  const { titles, sha } = witnessTitles(dir);
  return `${unit} ${dir} sha=${sha.slice(0, 9)} scenarios=${titles.length} ${names.join(" ")}`;
});

/** The register rows as they stand, so the report quotes the file it is reviewing. */
function rowFor(id) {
  const line = read(matrixPath).split(/\r?\n/).find((l) => l.startsWith(id + "\t"));
  if (!line) throw new Error(`REFUSE: ${id} is not in the keyboard matrix - wrong register or the row was renamed`);
  const cells = line.split("\t");
  return {
    claimsAbsent: CLAIM.test(line),
    verdict: (cells.find((c) => /^(VERIFIED|PARTIAL|BLOCKED|GAP|FAILED)$/.test(c.trim())) || "(none)").trim(),
    controlNodes: (/(?:^|\D)(\d+)\s+control nodes/.exec(line) || [])[1] || "(not stated)",
    fields: cells.length,
  };
}
const rows = { K004: rowFor("ENG-KEY-K004"), K005: rowFor("ENG-KEY-K005") };

// The instrument proves it can fail, in both directions: an invented identifier must read absent and a shipped one
// must read present. Otherwise a scan returning nothing would "confirm" CB-19's absence sentence forever.
if (identifiers.has("pageSetupNotAControl")) throw new Error("REFUSE: pageSetupNotAControl is painted after all - re-read the module");
if (!identifiers.has("pageSetupScalingMode")) throw new Error("REFUSE: the scan cannot see pageSetupScalingMode, which the dialog really renders - a zero here would fake the drift report");
if (tabs.length !== 5 || tabs[0] !== "page") throw new Error(`REFUSE: PAGE_SETUP_TABS reads ${JSON.stringify(tabs)} - Help's five tabs are the premise of this census`);
if (hooks.size < 20) throw new Error(`REFUSE: only ${hooks.size} dialog hooks found - the markup scan looks broken`);
if (identifiers.size < 40) throw new Error(`REFUSE: only ${identifiers.size} pageSetup identifiers found - the token scan looks broken`);
const claimCount = Object.values(measured).filter(Boolean).length;
const survivors = Object.entries(measured).filter(([, v]) => !v).map(([k]) => k);

const out = [];
out.push("# CB-42 print-letter drift census " + new Date().toISOString());
out.push("# repo " + repoRoot);
out.push("# tabs " + JSON.stringify(tabs) + " scaling_modes " + JSON.stringify(scalingModes) + " include_on " + JSON.stringify(includeOn));
out.push(`# dialog_hooks=${hooks.size} pageSetup_identifiers=${identifiers.size}`);
out.push("# " + witnessSummary.join("\n# "));
out.push("");
out.push("CB-19 asserted none of these exist | measured on this head | merged witness | register verdict");
for (const [name, present] of Object.entries(measured)) {
  const wit = WITNESSES[name];
  out.push("  " + name.padEnd(8) + " | " + (present ? "PRESENT" : "absent ").padEnd(7) + " | " +
    (wit ? wit.unit + " x" + proofCount[name] : "no picker").padEnd(14) + " | " + rows.K004.verdict +
    (present ? "  DRIFT: the row asserts an absence the product filled" : "  survives as a documented divergence"));
}
out.push("");
out.push("K004 recites the sentence: " + rows.K004.claimsAbsent + " (control nodes stated: " + rows.K004.controlNodes + ")");
out.push("K005 recites the sentence: " + rows.K005.claimsAbsent);
out.push("DRIFT-COUNT " + claimCount + "/5; survivors: " + (survivors.join(",") || "(none)"));
if (!rows.K004.claimsAbsent && !rows.K005.claimsAbsent) {
  out.push("NOTE: neither row still recites the sentence - the correction has landed, so this census is now a regression guard.");
}
if (ASSERT_RESOLVED && (rows.K004.claimsAbsent || rows.K005.claimsAbsent)) {
  console.log(out.join("\n"));
  console.error("CENSUS-RED: the register still asserts an absence that this head fills (" + claimCount + "/5)");
  process.exit(1);
}
if (!ASSERT_RESOLVED && claimCount === 0) {
  console.log(out.join("\n"));
  console.error("CENSUS-RED: nothing is filled any more - re-read the module before trusting the 'all absent' reading");
  process.exit(1);
}
console.log(out.join("\n"));
console.log(ASSERT_RESOLVED ? "CENSUS-GREEN: the rows no longer recite a filled absence" : "CENSUS-DONE");
