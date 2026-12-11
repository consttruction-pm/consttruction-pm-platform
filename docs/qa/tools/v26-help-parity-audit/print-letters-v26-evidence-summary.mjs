// Generate CB-19's Page Setup / Print Setup evidence summary.md straight from the witness artifact, so every
// number in the committed document is one the harness wrote (same discipline as
// portfolio-v26-evidence-summary.mjs and reports-flyout-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an API
// failure, a confirm prompt, a frame that did not write, a missing commit, or a bundle served differently
// from this checkout's build.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/print-letters-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const blows = [];
if (art.contract !== "cubi-page-setup-print.v1") blows.push(`contract is "${art.contract}"`);
if (art.failed) blows.push(`${art.failed} failed scenario(s)`);
if (art.passed !== len(art.scenarios)) blows.push(`passed ${art.passed} but ${len(art.scenarios)} scenario records`);
for (const key of ["exceptions", "consoleErrors", "apiFailures", "confirmPrompts", "framesMissing"]) {
  if (!Array.isArray(art[key])) blows.push(`${key} is not an array`);
  else if (art[key].length) blows.push(`${key} ${art[key].length}`);
}
if (!/^[0-9a-f]{7,40}$/.test(String(art.testedCodeSha || ""))) blows.push(`testedCodeSha "${art.testedCodeSha}" is not a commit`);
if (art.gitHead !== art.testedCodeSha) blows.push(`gitHead ${art.gitHead} is not the tested code ${art.testedCodeSha}`);
if (!/^\d{4}-\d{2}-\d{2}T/.test(String(art.capturedAt || ""))) blows.push(`capturedAt "${art.capturedAt}" is not an ISO timestamp`);
const servedMismatch = (Array.isArray(art.bundle?.served) ? art.bundle.served : []).filter((entry) => entry && entry.matchesDisk === false);
if (servedMismatch.length) blows.push(`${servedMismatch.length} bundle(s) served differently from this checkout's build`);
if (blows.length) {
  console.error(`ABORT: this run is not a clean witness: ${blows.join("; ")}`);
  console.error("The summary documents a passing witness; fix the run, do not soften the document.");
  process.exit(1);
}

const scenarios = art.scenarios || [];
const byId = Object.fromEntries(scenarios.map((sc) => [sc.id, sc]));
const framesOnDisk = fs.readdirSync(framesDir).filter((n) => n.endsWith(".png")).sort();
const reported = (art.screenshots || []).map((s) => path.basename(typeof s === "string" ? s : s.file || s.path || "")).filter(Boolean);
const missing = reported.filter((n) => !framesOnDisk.includes(n));
const extra = framesOnDisk.filter((n) => !reported.includes(n));
if (missing.length) console.error(`WARNING: the report lists frames the directory lacks: ${missing.join(", ")}`);
if (extra.length) console.error(`NOTE: frames on disk that the report does not list: ${extra.join(", ")}`);

const bundleFiles = Array.isArray(art.bundle?.files) ? art.bundle.files : [];
const servedList = Array.isArray(art.bundle?.served) ? art.bundle.served : [];
const digestOf = (name) => bundleFiles.find((f) => f.name === name)?.sha256 ?? "";

function pair(value) {
  return Array.isArray(value) ? `${value[0]} -> ${value[1]}` : String(value);
}
function listOf(value) {
  return Array.isArray(value) ? (value.length ? value.map((item) => `\`${item}\``).join(", ") : "none") : String(value ?? "not recorded");
}

const S1 = byId.S1 || {};
const pageRow = S1.pageSetup || {};
const printRow = S1.printSetup || {};
const S2 = byId.S2 || {};
const S3 = byId.S3 || {};
const S4 = byId.S4 || {};
const S5 = byId.S5 || {};
const S6 = byId.S6 || {};
const S7 = byId.S7 || {};
const S8 = byId.S8 || {};

const lines = [];
const p = (text = "") => lines.push(text);

p(`# CB-19: File > Page Setup (\`Alt-F, U\`) and File > Print Setup (\`Alt-F, S\`) witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit CB-19. Harness \`apps/web/e2e/print-letters-v26.mjs\` (contract \`${art.contract}\`).`);
p("The scored rows are `ENG-KEY-K004` and `ENG-KEY-K005` in");
p("`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.");
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\`. The shell was measured only after`);
p(`it stopped rebuilding its menubar: ${art.shellSettle?.renders} render(s) seen, settled after`);
p(`${art.shellSettle?.settledAfterMs} ms.`);
p(`Result **${art.passed} pass / ${art.failed} fail** across ${scenarios.length} scenarios, with \`apiFailures ${len(art.apiFailures)},`);
p(`\`consoleErrors ${len(art.consoleErrors)}\`, \`exceptions ${len(art.exceptions)}\`, \`confirmPrompts ${len(art.confirmPrompts)},`);
p(`\`framesMissing ${len(art.framesMissing)}\` and ${servedMismatch.length} bundle(s) served differently from this checkout. The page issued`);
p(`${len(art.apiCalls)} recorded \`/api/\` calls.`);
p();
p("## Scenarios");
p();
p(`| id | claim | status |`);
p(`| --- | --- | --- |`);
for (const sc of scenarios) p(`| ${sc.id} | ${one(sc.name)} | ${sc.status} |`);
p();
p("## Frames, in capture order");
p();
for (const name of reported) p(`- \`${name}\``);
p();
p("## The two letters (S1)");
p();
p(`The File menu as the live shell rendered it (${S1.rows} rows, ${S1.paintedRows} of them painted on`);
p("screen while the model was read), taken from the row model rather than from the source table:");
p();
p(`| row | access key | command | shortcut text | label | visible | disabled |`);
p(`| --- | --- | --- | --- | --- | --- | --- |`);
p(`| ${one(pageRow.id)} | \`${one(pageRow.access)}\` | \`${one(pageRow.command)}\` | ${one(pageRow.shortcut)} | ${one(pageRow.label)} | ${pageRow.visible} | ${pageRow.disabled} |`);
p(`| ${one(printRow.id)} | \`${one(printRow.access)}\` | \`${one(printRow.command)}\` | ${one(printRow.shortcut)} | ${one(printRow.label)} | ${printRow.visible} | ${printRow.disabled} |`);
p();
p(`Which row sits on each letter: \`u\` -> ${listOf(S1.letters?.u)}, \`s\` -> ${listOf(S1.letters?.s)}.`);
p(`The two premises the BLOCKED cells recite are answered here: \`file.save-layout\` is`);
p(`\`${one(S1.saveLayout?.command ?? S1.saveLayout)}\`${S1.saveLayout?.access ? ` on \`${one(S1.saveLayout.access)}\`` : ""}, and`);
p(`\`file.settings\` is ${typeof S1.settingsRow === "string" ? one(S1.settingsRow) : `on \`${one(S1.settingsRow?.access)}\``} - neither row is the`);
p("Page Setup or Print Setup binding the 2026-12-01 cut recorded.");
p();
p("## The surface the chord raises (S2)");
p();
p(`Alt-F, U opened \`${one(S2.title)}\` with field groups ${listOf(S2.groups)}. Paper sizes offered:`);
p(`${listOf(S2.sizeOptions)}; orientations: ${listOf(S2.orientationOptions)}. The margin inputs, one column per`);
p("input, each as `edge=value (min-max)` as the page reported it:");
p();
p(`| margin input |`);
p(`| --- |`);
for (const margin of S2.margins || []) p(`| ${one(margin)} |`);
p();
p(`Dialog opened on \`${one(S2.opened?.size)}\` \`${one(S2.opened?.orientation)}\`; other dialogs open at that`);
p(`moment: ${listOf(S2.otherOpenDialogs)}. Footer buttons OK/Cancel/Default all present (asserted in S2).`);
p();
p("## What the dialog does not carry (S3)");
p();
p(`Help's File-menu paragraph (engineering-v26 \`pages.txt:2758-2765\`, PDF p.55 / printed p.26) also promises`);
p("scaling, a header and a footer, and *Page Setup dialog box* (`:33748-33753`) lists a Header, Footer and");
p("Options tab. The run counted the dialog's own controls for those words - the note sentence is excluded,");
p(`because it names the tabs it says are missing. ${S3.controlCount} control nodes were counted, ${len(S3.controlNames)}`);
p("of them carrying a `name` attribute:");
p();
p(`| control name | in the dialog |`);
p(`| --- | --- |`);
for (const name of S3.controlNames || []) p(`| \`${one(name)}\` | yes |`);
p();
p(`Offered: paper size ${S3.offered?.paperSize}, orientation ${S3.offered?.orientation}, four margins ${S3.offered?.margins}.`);
p(`Groups: ${listOf(S3.legends)}. Control-level absences - scaling ${S3.notOffered?.scaling}, header`);
p(`${S3.notOffered?.header}, footer ${S3.notOffered?.footer}, options ${S3.notOffered?.options},`);
p(`printer ${S3.notOffered?.printer}; tabs rendered: ${listOf(S3.tabs)}.`);
p(`The same words appear in the dialog's prose note, which is a disclaimer and not a capability:`);
p(`scaling ${S3.noteMentions?.scaling}, header ${S3.noteMentions?.header}, footer ${S3.noteMentions?.footer},`);
p(`options ${S3.noteMentions?.options}, printer ${S3.noteMentions?.printer}.`);
p();
p(`> ${one(S3.noteText)}`);
p();
p("## OK writes the paper the print pass reads (S4, S5)");
p();
p(`OK stored \`${one(S4.key)}\` = \`${one(S4.stored)}\` and rewrote \`document.head\`'s`);
p(`\`style[data-cubi-page-setup]\` from ${JSON.stringify(S4.cssBefore)} to ${JSON.stringify(S4.cssAfter)}.`);
p(`The dialog reopened on the applied paper (${one(S4.reopened?.size)} ${one(S4.reopened?.orientation)}`);
p(`margins ${one(S4.reopened?.margins)}), and API writes during OK went ${pair(S4.apiWrites)} - Page Setup is a`);
p("browser-local contract, so a write here would have been the bug.");
p();
p(`After a full reload the same rule was re-injected without the dialog being opened`);
p(`(${JSON.stringify(S5.cssAfterReload)}), on project \`${one(S5.project)}\` - ${one(S5.reachedBy)}, and the`);
p(`record re-read was the one OK wrote, \`${one(S5.storedKey)}\`. Re-opening through the chord`);
p(`read ${one(S5.reopened?.size)} ${one(S5.reopened?.orientation)} margins ${one(S5.reopened?.margins)}.`);
p(`Projects that refused to mount on the way: ${listOf(S5.unopenableProjects)}.`);
p();
p("## Cancel, Default (S6, S7)");
p();
p(`- Cancel after choosing \`${one(S6.attempted?.size)}\` / top margin \`${one(S6.attempted?.top)}\` left the stored`);
p(`  record and the rule untouched (still ${Number(S6.keys) || 0} page-setup record(s) in storage, rule ${JSON.stringify(S6.css)}).`);
p(`- Default restored \`${one(S7.restored?.size)}\` \`${one(S7.restored?.orientation)}\`: the rule went`);
p(`  ${JSON.stringify(S7.cssBefore)} -> ${JSON.stringify(S7.cssAfter)}, stored \`${one(S7.stored)}\`.`);
p();
p("## The print rows (S8)");
p();
p("`window.print` was replaced by a counter first, because a headless browser shows no print sheet; the");
p("scenario claims only that each row reaches the print path and raises no in-app surface:");
p();
p(`| chord | print calls before -> after | dialogs left open |`);
p(`| --- | --- | --- |`);
for (const key of ["s", "v", "p"]) {
  const entry = (S8.results || {})[key] || {};
  p(`| Alt-F, ${key.toUpperCase()} | ${pair(entry.before !== undefined ? [entry.before, entry.after] : "not recorded")} | ${listOf(entry.openDialogs)} |`);
}
p();
p(`Probe state at the end: \`${JSON.stringify(S8.probe)}\`; confirm prompts during the whole run:`);
p(`${len(art.confirmPrompts)}.`);
p();
p("## Launcher re-entries");
p();
p(`Recorded with the projects that refused to mount (${len(art.reentryLog)} ${len(art.reentryLog) === 1 ? "re-entry" : "re-entries"}):`);
p();
p(`| where | project | did not mount |`);
p(`| --- | --- | --- |`);
for (const entry of art.reentryLog || []) p(`| ${one(entry.at)} | ${one(entry.id)} | ${listOf(entry.unopenable)} |`);
p();
p("## Bundle provenance");
p();
p(`Fingerprint \`${art.bundle?.fingerprint}\` over ${bundleFiles.length} built bundles; each was hashed on disk and`);
p("again as the preview served it.");
p();
p(`| bundle | bytes | sha256 (disk) | served identical |`);
p(`| --- | --- | --- | --- |`);
for (const entry of servedList) p(`| ${entry.name} | ${(bundleFiles.find((f) => f.name === entry.name) || {}).bytes} | ${digestOf(entry.name).slice(0, 16)} | ${entry.matchesDisk} |`);
p();
p("## What this evidence does not claim");
p();
p("Nothing here shows a printer being chosen or a sheet of paper coming out: `window.print()` is counted,");
p("not observed, and Help's Print Setup dialog box (`pages.txt:2766-2770` - \"select a printer and define");
p("printer properties\") has no CUBI counterpart. Header, footer, scaling and the Options tab stay absent");
p("(S3), so the row's parity is the key binding plus the paper contract, not Help's whole dialog. The");
p("register moves in the commit after this artifact, from the numbers above; `ENG-KEY-K005` stays BLOCKED");
p("with both options costed, because whether CUBI should raise its own Print Setup surface is the owner's");
p("decision rather than this unit's.");

fs.writeFileSync(outPath, lines.join("\n") + "\n");
console.log(`wrote ${outPath}: ${scenarios.length} scenarios, ${reported.length} frames, ${len(art.apiCalls)} api calls, ${len(art.apiFailures)} api failures`);
