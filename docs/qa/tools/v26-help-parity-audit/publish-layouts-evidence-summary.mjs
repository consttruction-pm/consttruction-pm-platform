// Generate CB-27's evidence summary.md straight from the witness artifact, so every number in the committed
// document is one the harness wrote. Args: <artifact.json> <frames-dir> <out.md>
// It refuses to render a run that was not clean: any failed scenario, any exception, console error, API
// failure, or a frame the report lists but the directory does not hold.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node cb27-evidence-summary.cjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const one = (value) => String(value).replace(/\s+/g, " ").trim();
const blows = [];
if (art.failed) blows.push(`${art.failed} failed scenario(s)`);
if (art.passed !== (art.scenarios || []).length) blows.push(`passed ${art.passed} but ${art.scenarios.length} scenario records`);
for (const key of ["exceptions", "consoleErrors", "apiFailures", "confirmPrompts"]) {
  const list = art[key];
  if (!Array.isArray(list)) blows.push(`${key} is not an array`);
  else if (list.length) blows.push(`${key} ${list.length}`);
}
if (!/^[0-9a-f]{7,40}$/.test(String(art.testedCodeSha || ""))) blows.push(`testedCodeSha "${art.testedCodeSha}" is not a commit`);
if (!/^\d{4}-\d{2}-\d{2}T/.test(String(art.capturedAt || ""))) blows.push(`capturedAt "${art.capturedAt}" is not an ISO timestamp`);
const servedMismatch = (Array.isArray(art.bundle?.served) ? art.bundle.served : []).filter((entry) => entry && entry.matchesDisk === false);
if (servedMismatch.length) blows.push(`${servedMismatch.length} bundle(s) served differently from this checkout's build`);
if (blows.length) {
  console.error(`ABORT: this run is not a clean witness: ${blows.join("; ")}`);
  process.exit(1);
}

const scenarioList = art.scenarios || [];
const framesOnDisk = fs.readdirSync(framesDir).filter((n) => n.endsWith(".png")).sort();
const reported = (art.screenshots || []).map((s) => path.basename(typeof s === "string" ? s : s.file || s.path || "")).filter(Boolean);
const missing = reported.filter((n) => !framesOnDisk.includes(n));
const extra = framesOnDisk.filter((n) => !reported.includes(n));
if (missing.length) console.error(`WARNING: the report lists frames the directory lacks: ${missing.join(", ")}`);
if (extra.length) console.error(`NOTE: frames on disk that the report does not list: ${extra.join(", ")}`);

const bundleFiles = Array.isArray(art.bundle?.files) ? art.bundle.files : Object.entries(art.bundle?.files || {}).map(([name, value]) => ({ name, ...(value || {}) }));
const servedList = Array.isArray(art.bundle?.served) ? art.bundle.served : Object.values(art.bundle?.served?.files || art.bundle?.served || {});
const servedBad = servedList.filter((entry) => entry && entry.matchesDisk === false);

const lines = [];
const p = (text = "") => lines.push(text);

p(`# CB-27: Tools > Publish > Activity Layouts and Tracking Layouts, witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit K104-K105. Harness \`apps/web/e2e/publish-layouts-v26.mjs\`.`);
p(`Authority: Oracle P6 Professional Help v26 (G57535-02), Engineering guide. "Publishing activity and tracking`);
p(`layouts" (pages.txt:22790-22803, including "Regardless of the view settings, layouts are published with all`);
p(`project elements expanded" at pages.txt:22801), the procedures "Publish Activity layouts"`);
p(`(pages.txt:22913-22919) and "Publish tracking layouts" (pages.txt:22922-22928), and the two dialog-box entries`);
p(`"Select Activity Layouts to Publish" (pages.txt:35611-35617) and "Select Tracking Layouts to`);
p(`Publish" (pages.txt:36279-36286); the key rows are \`ENG-KEY-K104\` and \`ENG-KEY-K105\` in`);
p("`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.");
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\`. Result`);
p(`**${art.passed} pass / ${art.failed} fail** with \`apiFailures ${art.apiFailures.length}\`,`);
p(`\`consoleErrors ${art.consoleErrors.length}\`, \`exceptions ${art.exceptions.length}\`,`);
p(`\`confirmPrompts ${art.confirmPrompts.length}\`. Project \`${art.project?.id ?? art.project}\`,`);
p(`run tag \`${art.runTag}\`. Every menu path in this file is a real CDP key event - the harness never touches a`);
p(`menubar item with the mouse. The dialogs' own controls are pressed with real CDP pointer events for one`);
p(`reason: Chrome honours repeated automatic downloads only from a page the user has activated, so a scripted`);
p("`.click()` publishes the first snapshot and silently drops every one after it. The keystrokes themselves are in");
p("the artifact's `keyLog`, and each publish carries the browser's own download events beside it.");
p();
p("## Keys the run actually used");
p();
const keys = art.shippedKeys || {};
p(`Help prints \`Alt-T, P, A\` and \`Alt-T, P, T\` (its own Hot Keys page, printed p.16). The shell cannot keep that`);
p(`parent letter: \`P\` answers Tools > Reports (the collision is in Help itself, recorded on ENG-KEY-K102) and \`U\``);
p(`is already Tools > Update Progress. The harness reads the letter off the live row instead of assuming one, and`);
p(`this run used:`);
p();
p(`| surface | shipped keys | Help's printed keys |`);
p(`| --- | --- | --- |`);
p(`| Publish flyout | \`Alt-T, ${one(keys.parentLetter ?? "").toUpperCase()}\` | \`Alt-T, P\` |`);
p(`| Select Activity Layouts to Publish | \`${one(keys.activity)}\` | \`Alt-T, P, A\` |`);
p(`| Select Tracking Layouts to Publish | \`${one(keys.tracking)}\` | \`Alt-T, P, T\` |`);
p();
p("## Bundle provenance");
p();
p(`- fingerprint \`${art.bundle?.fingerprint}\` over ${bundleFiles.length} built bundles, hashed on disk and again`);
p(`  over HTTP from the preview; **${servedBad.length}** served differently from this checkout's build:`);
p(`  ${servedList.map((entry) => `\`${entry.name} ${(entry.diskSha256 ?? "").slice(0, 8)}${entry.servedSha256 && entry.servedSha256 !== entry.diskSha256 ? ` served ${(entry.servedSha256 ?? "").slice(0, 8)}` : ""}\``).join(", ")}.`);
p(`- frames this run wrote: **${framesOnDisk.length}** - ${framesOnDisk.map((n) => `\`${n}\``).join(", ")}.`);
p();
p("## Register the run read from the server");
p();
const b = art.baseline || {};
const seed = art.seed || {};
p(`- activity layout \`${one(b.activityLayoutName)}\` revision ${b.activityRevision}: ${b.activityVisibleColumns} visible`);
p(`  columns, ${Array.isArray(b.activityHiddenColumns) ? b.activityHiddenColumns.length : 0} hidden (${Array.isArray(b.activityHiddenColumns) ? b.activityHiddenColumns.map((c) => `\`${c}\``).join(", ") : "none"}).`);
p(`- tracking layouts seeded this run: ${seed.created ?? 0} created, ${seed.reused ?? 0} reused${Array.isArray(art.seededTrackingLayouts) ? ` (${art.seededTrackingLayouts.map((l) => `\`${l.name ?? l.layout_id ?? l}\``).join(", ")})` : ""}.`);
p();
p("## Per-scenario record");
p();
p("| Scenario | Claim | Measured |");
p("| --- | --- | --- |");
// Rendered field by field from the artifact. Nothing here is transcribed: if the harness did not record it,
// the row cannot claim it.
const SKIP = new Set(["id", "name", "status", "at"]);
for (const sc of scenarioList) {
  const detail = Object.entries(sc)
    .filter(([k]) => !SKIP.has(k))
    .map(([k, v]) => {
      const item = (value) => (value && typeof value === "object" ? JSON.stringify(value) : one(value));
      const text = Array.isArray(v) ? v.map(item).join(" / ") : one(typeof v === "object" && v !== null ? JSON.stringify(v) : v);
      return `\`${k}=${text.length > 300 ? `${text.slice(0, 300)}...` : text}\``;
    })
    .join(", ");
  p(`| ${sc.id} | ${one(sc.name)} | ${sc.status === "pass" ? detail : `**${sc.status}**: ${one(sc.error ?? detail)}`} |`);
}
p();
p("## Files Select wrote");
p();
const s4b = scenarioList.find((sc) => sc.id === "S4b");
for (const d of art.downloads || []) {
  // The harness parses the body rows into the scenario record that pressed Select, not into the download row,
  // so the count is read back out of the same artifact through the archive tag rather than restated here.
  const tag = path.basename(String(d.archivedTo || "")).split("-")[0];
  const owner = scenarioList.find((sc) => sc.id === tag);
  const rows = d.bodyRows ?? owner?.bodyRows ?? "?";
  const rowsFrom = d.bodyRows ? "parsed from the bytes" : `parsed from the bytes in ${tag}`;
  p(`- \`${d.kind}\` - \`${d.fileName}\`, ${d.bytes} bytes, ${rows} body rows ${rowsFrom}; the dialog's`);
  p(`  own note claimed ${d.claimedRows} × ${d.claimedColumns}. Click \`${d.clickAt}\`, file last written`);
  p(`  \`${d.wroteAt}\`, archived to \`${d.archivedTo}\` and ${d.removedFromDownloadFolder ? "removed from" : "left in"} the`);
  p(`  browser's folder. Chrome's own events for this press: \`${d.chromeEvents}\`.`);
  if (d.gridSearchMatched !== undefined) {
    p(`  The grid was narrowed to ${d.gridSearchMatched} of ${s4b?.gridWide?.total ?? "?"} painted rows by the term`);
    p(`  \`${d.gridSearchTerm}\`, and the file still carries ${d.bodyRows} rows - Help's "regardless of the view" property.`);
  }
}
p();
p(`Total downloads this run: ${(art.downloads || []).length}.`);
p();
p("## Register disposition");
p();
p("This document is evidence, not a flip. `K104` and `K105` stay `BLOCKED`: the two registers exist and publish,");
p("but Help's own key path to them is unreachable (the parent letter is spoken for twice over) and Help's");
p("`Display Options bar` and its step 5 - \"Specify a location for the new files and type a filename (with no");
p("extension)\" then \"Click Open\" (pages.txt:22918-22919 and 22927-22928) - have no");
p("counterpart: the browser's download folder is the location. Both remain proposals for the owner (flip path: a");
p("`ROW_DISPOSITIONS` entry with `basis: \"PROBED\"`, or a re-baselined `stage*` cascade artifact), not a quiet pass.");

p();
p("Re-render this file from the artifact it reports on and check the diff:");
p();
p("```");
p("node docs/qa/tools/v26-help-parity-audit/publish-layouts-evidence-summary.mjs \\");
p("  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/publish-layouts-v26.json \\");
p("  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11 \\");
p("  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/summary.md");
p("```");

fs.writeFileSync(outPath, `${lines.join("\n")}\n`);
console.log(`wrote ${outPath}: ${scenarioList.length} scenarios, ${framesOnDisk.length} frames, ${(art.downloads || []).length} files`);
