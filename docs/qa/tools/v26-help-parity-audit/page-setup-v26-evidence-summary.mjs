// Generate the Page Setup parity evidence summary.md straight from the witness artifact, so every
// number in the committed document is one the harness wrote (same discipline as
// print-letters-v26-evidence-summary.mjs and chart-box-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// Contract v1 is CB-29 (Page and Margins tabs); v2 is CB-30, which adds the Header and Footer tabs and
// the printed-sheet measurements, so this file requires the four PDFs and the extra scenarios it names.
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an
// API failure, a missing commit, a frame the directory lacks, or a bundle served differently from this
// checkout's build.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/page-setup-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const isBandContract = art.contract === "cubi-page-setup-v26.v2";
const unit = isBandContract ? "CB-30" : "CB-29";
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const code = (value) => (value === undefined || value === null ? "not recorded" : `\`${JSON.stringify(value)}\``);
// A candidate list is joined with " | " in the press label, which is a table cell separator in
// Markdown, so every cell is escaped on the way out rather than trusting what the harness recorded.
const cell = (value) => String(value ?? "").replace(/\|/g, "\\|");

const blows = [];
if (art.contract !== "cubi-page-setup-v26.v1" && art.contract !== "cubi-page-setup-v26.v2") blows.push(`contract is "${art.contract}"`);
if (art.failed) blows.push(`${art.failed} failed scenario(s)`);
if (art.passed !== len(art.scenarios)) blows.push(`passed ${art.passed} but ${len(art.scenarios)} scenario records`);
for (const key of ["exceptions", "consoleErrors", "apiFailures"]) {
  if (!Array.isArray(art[key])) blows.push(`${key} is not an array`);
  else if (art[key].length) blows.push(`${key} ${art[key].length}`);
}
if (!/^[0-9a-f]{7,40}$/.test(String(art.testedCodeSha || ""))) blows.push(`testedCodeSha "${art.testedCodeSha}" is not a commit`);
if (art.gitHead !== art.testedCodeSha) blows.push(`gitHead ${art.gitHead} is not the tested code ${art.testedCodeSha}`);
if (!/^\d{4}-\d{2}-\d{2}T/.test(String(art.capturedAt || ""))) blows.push(`capturedAt "${art.capturedAt}" is not an ISO timestamp`);
const served = Array.isArray(art.servedBundles) ? art.servedBundles : [];
if (!served.length) blows.push("no served-bundle comparison recorded");
const drifted = served.filter((entry) => entry && entry.matchesDisk !== true);
if (drifted.length) blows.push(`${drifted.length} bundle(s) served differently from this checkout's build`);
// CB-30's red run failed inside a styles.css rule, so for the band contract the stylesheet's served
// bytes are part of the provenance: a witness green about stale CSS says nothing about the print rules.
if (isBandContract) {
  const css = art.servedCss;
  if (!css) blows.push("servedCss is not recorded");
  else if (css.matchesDisk !== true) blows.push(`styles.css served ${css.servedSha256} is not the disk copy ${css.diskSha256}`);
}
const bundles = Array.isArray(art.bundleFiles) ? art.bundleFiles : [];
if (!bundles.length) blows.push("no built bundles were hashed");
if (!/^[0-9a-f]{16,64}$/.test(String(art.bundleFingerprint || ""))) blows.push(`bundleFingerprint "${art.bundleFingerprint}" is not a digest`);
if (blows.length) {
  console.error(`ABORT: this run is not a clean witness: ${blows.join("; ")}`);
  console.error("The summary documents a passing witness; fix the run, do not soften the document.");
  process.exit(1);
}

const scenarios = art.scenarios || [];
const byId = Object.fromEntries(scenarios.map((entry) => [entry.id, entry]));
const REQUIRED_IDS = isBandContract
  ? ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12", "S13", "S14"]
  : ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"];
for (const id of REQUIRED_IDS) {
  if (!byId[id]) blows.push(`scenario ${id} is missing from the artifact`);
}
// The band scenarios are only a print-effect witness if the sheets they measured are here. The
// harness's own assertions already require the counts; this requires the artefacts behind them.
const printed = Array.isArray(art.printedPdfFiles) ? art.printedPdfFiles : [];
if (isBandContract) {
  const expectedPdfs = ["cb30-bands-cleared", "cb30-header-all-pages", "cb30-header-first-page", "cb30-footer-last-page"];
  for (const name of expectedPdfs) {
    const entry = printed.find((candidate) => candidate.name === name);
    if (!entry) blows.push(`no printed PDF recorded for ${name}`);
    else if (!fs.existsSync(path.join(framesDir, `${name}.pdf`))) blows.push(`${name}.pdf is not in the evidence directory`);
  }
  const s13 = byId.S13;
  const s14 = byId.S14;
  const token = s13?.token ?? "";
  if (!token) blows.push("S13 recorded no band token");
  if (s13 && !(Number(s13.control?.counts?.[token]) === 0)) blows.push("S13's control print holds the band token, so the counts measure the layout rather than the header");
  if (s13 && !(Number(s13.repeated?.counts?.[token]) >= 2 && Number(s13.repeated?.counts?.[token]) === Number(s13.repeated?.sheetCount))) blows.push("S13's all-pages print does not repeat the band on every sheet");
  if (s14 && !(Number(s14.first?.counts?.[token]) === 1)) blows.push("S14's first-page band is not on exactly one sheet");
  if (s14 && !(Number(s14.last?.counts?.[token]) === 1)) blows.push("S14's last-page footer is not on exactly one sheet");
}
if (blows.length) {
  console.error(`ABORT: the artifact is incomplete: ${blows.join("; ")}`);
  process.exit(1);
}

// S9 only means something if a read actually landed while the dialog was open and the repaint it
// queued was replayed after the release; a run where the page happened to be idle would otherwise
// read as a clean pass.
const s9 = byId.S9;
if (!(Number(s9.fetchesWhileOpen) >= 1)) console.error("NOTE: S9 recorded no read resolving while the dialog was open; the carry is untested by that run.");
if (!(Number(s9.writesAfterRelease) >= 1)) console.error("NOTE: S9 recorded no repaint landing after the release; the parked render is untested by that run.");

const framesOnDisk = fs.readdirSync(framesDir).filter((name) => name.endsWith(".png")).sort();
const reported = (art.screenshots || []).map((shot) => path.basename(typeof shot === "string" ? shot : shot.file || shot.path || "")).filter(Boolean);
const missingFrames = reported.filter((name) => !framesOnDisk.includes(name));
const extraFrames = framesOnDisk.filter((name) => !reported.includes(name));
if (missingFrames.length) {
  console.error(`ABORT: the report lists frames the directory lacks: ${missingFrames.join(", ")}`);
  process.exit(1);
}
if (extraFrames.length) console.error(`NOTE: frames on disk that the report does not list: ${extraFrames.join(", ")}`);

const lines = [];
const p = (text = "") => lines.push(text);

p(`# ${unit}: File > Page Setup (\`Alt-F, U\`) ${isBandContract ? "five-control Header and Footer tabs measured on the printed sheets" : "tabbed dialog and print contract"} witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit ${unit}. Harness \`apps/web/e2e/page-setup-v26.mjs\` (contract \`${art.contract}\`).`);
if (isBandContract) {
  p("Scored row: `help-toolbar-parity.tsv` row 92 (File > Page Setup), extended with Help's own Header");
  p("(`pages.txt:32468-32474`) and Footer (`:31594-31600`) tab sections and the Margins-tab band distances");
  p("(`:33105-33106`, `:33124-33125`). The Options tab (`:33649-33682`) and row 93 (File > Print Setup,");
  p("`pages.txt:5320-5325`) stay open and are `CB-31`.");
} else {
  p("Scored rows: `help-toolbar-parity.tsv` row 92 (File > Page Setup: tabs, Page-tab scaling,");
  p("Margins-tab sample) and the button contract Help gives at `pages.txt:33747-33756`. Row 93");
  p("(File > Print Setup) is deliberately left open here; it is `CB-31`.");
}
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\`.`);
p(`Result **${art.passed} pass / ${art.failed} fail** across ${len(scenarios)} scenarios, with`);
p(`\`exceptions ${len(art.exceptions)}\`, \`consoleErrors ${len(art.consoleErrors)}\`,`);
p(`\`apiFailures ${len(art.apiFailures)}\` and ${drifted.length} bundle(s) served differently from this checkout.`);
p();
p("## Scenarios");
p();
p("| id | claim | status |");
p("| --- | --- | --- |");
for (const entry of scenarios) p(`| ${entry.id} | ${one(entry.name)} | ${entry.status} |`);
p();
p("## The dialog opens tabbed and shows the page it will print (S1)");
p();
p(`Tab strip ${code(byId.S1.tabs)}, reopened from the File menu row. The contract read-out on the Page`);
p(`tab read \`${one(byId.S1.contract)}\` for paper ${code(byId.S1.paper)} - Help \`pages.txt:33782-33783\`.`);
p("Width and Height are things the dialog *displays* for the selected paper, and A4 landscape reads the");
p("long side as width.");
p();
p("## The Margins tab answers a pointer, and draws the sample (S2)");
p();
p(`A real CDP click on \`[data-page-setup-tab="margins"]\` put the Margins panel on screen and hid the`);
p(`Page panel; the submitted tab field followed to \`${one(byId.S2.tabField)}\` (CB-22's class: a named`);
p("control inside a form that survives a reload, so the hidden field is re-pointed from the visible panel).");
p(`The sample read \`${one(byId.S2.sampleLabel)}\` with insets ${code(byId.S2.insets)} - top/bottom are`);
p("the vertical margins over the 210 mm height, left/right the horizontal margins over the 297 mm width,");
p('so the drawing is the landscape sheet and not a portrait one inside it. Help `pages.txt:33109`:');
p('"Sample: Shows how the selected margins will appear on the printed page".');
p();
p("Every pointer click the harness sent is recorded with the element the hit test found at its centre,");
p("so no scenario credits an effect to a control the cursor never touched:");
p();
p("| scenario | control | centre | box (t,l,w,h) | viewport | hit |");
p("| --- | --- | --- | --- | --- | --- |");
for (const entry of scenarios) {
  for (const note of entry.observed || []) {
    for (const [label, value] of Object.entries(note)) {
      if (!label.startsWith("press ") || !value || value.error) continue;
      p(`| ${entry.id} | ${cell(label.slice(6, -4))} | ${value.x},${value.y} | ${cell(code(value.box))} | ${cell(code(value.viewport))} | ${cell(one(value.hit))} |`);
    }
  }
}
p();
p("## The contract the browser's print pass reads (S3, S4)");
p();
p(`Apply with a declared percent (the harness typed 150) left the dialog open, per Help`);
p(`\`pages.txt:33756\` - "Apply: Click to see your selections without closing this dialog box" - wrote the`);
p(`storage key, and the injected \`style[data-cubi-page-setup]\` read ${code(byId.S3.css)} with`);
p(`\`zoom=${code(byId.S3.zoom)}\` basis ${code(byId.S3.basis)} on the rule, ${byId.S3.storedKeys}`);
p("page-setup key(s) in localStorage.");
p();
p(`A fit mode is judged against the measured page, not against a number this file picked:`);
p(`\`fit-pages 2x2\` resolved to ${code(byId.S4.resolved)}% where the recomputation from the paper, the`);
p(`margins and the measured surface says ${code(byId.S4.expected)}% over a surface measured as`);
p(`${code(byId.S4.surfaceFirst)} before the rule and ${code(byId.S4.surfaceSecond)} after it. Applying the same selection twice produced the same percent,`);
p("which is what proves the measurement is taken from the unscaled content and does not feed on its own");
p("zoom.");
p();
p("## Survives a real reload, and Default (S5, S6)");
p();
p(`After \`Page.reload\` and reopening from the Print rail the rule still carried ${code(byId.S5.zoom)}%`);
p(`(basis ${code(byId.S5.basis)}) over ${byId.S5.keys} stored key(s), and the reopened dialog read`);
p(`\`${one(byId.S5.contract)}\`. Default returned \`${one(byId.S6.contract)}\` and the rule went back to`);
p(`${code(byId.S6.css)} - no zoom rule, because 100% needs none.`);
p();
p("## The Margins numbers are the page the print pass gets (S7)");
p();
p(`Top/Right/Bottom/Left 5/6/7/8 submitted \`margin\` as ${code(one(byId.S7.css))}, the sample read`);
p(`\`${one(byId.S7.sampleLabel)}\` (297-6-8 by 210-5-7), and OK stored ${code(byId.S7.stored)}.`);
p();
p("OK is the button this unit had to fix. The host reopened the dialog after every Page Setup");
p("notify, so the render that Apply needs also undid OK's close and made the press look ineffective;");
p("the shell now hands the host its own keep-open split, and only Apply - Help `pages.txt:33756`,");
p("\"see your selections *without closing* this dialog box\" - is reopened.");
p();
p("## Cancel discards (S8)");
p();
p(`With the S7 page on screen, a hit-verified Cancel press left the dialog closed and the rule`);
p(`${code(one(byId.S8.before))} unchanged: \`${one(byId.S8.after)}\`, with stored top margins`);
p(`${code(byId.S8.storedTop)}. Cancel is a \`type="button"\`, so no submit reaches the apply path at`);
p("all; Help gives the same button the same contract elsewhere in this dialog family");
p("(`pages.txt:30296`, `:36870`: \"close the dialog box without saving changes\").");
p();
p("## A background read that lands while the dialog is open (S9)");
p();
p("The document was reloaded with 1400 ms of emulated network latency so that the boot reads resolve");
p(`*after* the dialog is on screen: ${byId.S9.fetchesWhileOpen} read(s) answered while it was open, the last`);
p(`being \`${one(byId.S9.lastUrl)}\`. This is the class of render that used to answer a real pointer press`);
p("with a node that had already been thrown away, so the run holds the button down until the shell has");
p(`something to hold back: the press was kept down for ${Math.max(0, Number(byId.S9.pointerUpAt) - Number(byId.S9.pointerDownAt))} ms`)
p(`(down at ms ${code(byId.S9.pointerDownAt)}, up at ms ${code(byId.S9.pointerUpAt)}), of which ${byId.S9.waitedForPark} ms`);
p(`were spent waiting for the shell to report its first parked repaint.`);
p();
p(`With the mouse still down, the control being pressed was still the live node inside the dialog`);
p(`(${code(byId.S9.pressedNodeLivesHere)}) and the dialog was still in the document's top layer`);
p(`(${code(byId.S9.modalDuring)}); it was still showing the Margins tab (${code(byId.S9.tabBeforeRelease)}) with the`);
p(`typed margin in hand (${code(byId.S9.typedTopDuring)}). The shell parked ${byId.S9.deferredDuringHold} repaint(s)`);
p(`while the button was down and wrote ${byId.S9.writesHeld} rebuilds of this dialog in that window: a render`)
p("that would take the mouse-down node out of the document is held back, because Chrome then delivers");
p("the release without a click. The park is not a loss - the shell replayed");
p(`${byId.S9.flushedAfterRelease} held render(s) after the release, and ${byId.S9.writesAfterRelease} rebuild(s) of this`)
p(`dialog landed from ms ${code(byId.S9.pointerUpAt)} onward, out of ${byId.S9.destructiveWrites} across the run.`);
p(`The release moved the tab to ${code(byId.S9.tabAfterRelease)} - a click, not a stranded mouse-down - the`);
p(`typed margin stayed ${code(byId.S9.typedTop)}, and the read's own value reached the page in the same`);
p(`window (${code(one(byId.S9.dataDateCell))}${byId.S9.dataDateWaitedMs ? `, after ${byId.S9.dataDateWaitedMs} ms of waiting on the read` : ""}).`);
p();
if (isBandContract) {
  const obs = (id, label) => {
    const entry = (byId[id]?.observed || []).find((item) => item && Object.prototype.hasOwnProperty.call(item, label));
    return entry ? entry[label] : null;
  };
  const s10 = byId.S10;
  const s11 = byId.S11;
  const s12 = byId.S12;
  const s13 = byId.S13;
  const s14 = byId.S14;
  const token = s13?.token ?? "";
  const opened = obs("S10", "header tab as it opens");
  const sources = obs("S10", "the page's own values");

  p("## What the Header tab holds when it opens, and what it writes (S10)");
  p();
  p(`Help's Header tab gives five controls - "Divide into section(s)", "Include on", "Height … in`);
  p(`inches", "Define Header" and "Show Section Divider Lines" (\`pages.txt:32468-32474\`) - and puts the`);
  p("band's distance from the paper edge on the *Margins* tab (\"Header:\", `:33105-33106`). The run");
  p("types Top/Left/Right/Bottom 12/14/16/9 mm there with Header 6 mm and Footer 4 mm, then opens the");
  p("Header tab. As it opens it reads");
  p(`${code(opened?.readout)} with section rows ${code(opened?.rows)} - one live row, two`);
  p("hidden and disabled - and it offers exactly");
  p(`${code(opened?.include)} for "Include on" (\`pages.txt:32471\` gives the Header the`);
  p(`first page, Help's Footer entry gives the Footer the last). Authoring 3 sections`)
  p(`with project name / data date / none, 0.75 in and dividers on, the read-out becomes`);
  p(`${one(s10?.readout)}: the inch height is converted onto the millimetre sheet (6 mm + 19.05 mm,`);
  p("reported to one decimal as the 6–25 mm span) and the read-out says the band crosses the 12 mm top");
  p("margin, which is the case Help's two units make possible and no stylesheet comparison would surface.");
  p();
  p(`Apply wrote \`${one(s10?.rule)}\` - the fixed-position band rule with the Margins tab's left/right`);
  p("insets, and no footer rule at all: a footer *distance* with nobody authored in the band is a");
  p("distance, not a switch.");
  p(`Under emulated print media the live node is the first child of \`document.body\`, computes to`);
  p(`\`position: fixed\` at the 6 mm the Margins tab was given, is 72 px`)
  p(`(0.75 in) tall, copies the document direction (${code(sources?.documentDir)}), and its three sections`);
  p(`carry ${code(s10?.sectionTexts)} - the project name the title bar itself shows and a`);
  p("real data date, not placeholders. On screen the same node computes to `display: none`, so the band");
  p("is a sheet object and not a stray strip on the workspace.");
  p(`The stored record repeats it: ${code(s10?.storedHeader)}.`);
  p();
  p("## The section count and the divider lines change the printed strip (S11, S12)");
  p();
  p(`Dropping the Header to 2 sections leaves the third row hidden and disabled`)
  p(`(${code(obs("S11", "sections back to two"))}), and the applied band carries`)
  p(`${code(s11?.twoSections)}; raising it back to 3 and choosing the data date for the`)
  p(`revealed section prints ${code(s11?.threeSections)} - the section that was`);
  p("excluded is genuinely absent from the strip, and the one that returns carries live data.");
  p();
  const dividerNote = obs("S12", "three sections across the band");
  p(`With dividers on, the three sections measure ${code(s12?.widths)} px across a band of`)
  p(`${code(dividerNote?.bandWidth)} px, with leading rules ${code(s12?.bordersOn)} - none on the`)
  p(`first section, because a rule at the paper edge is not a divider. Clearing the checkbox gives`)
  p(`${code(s12?.bordersOff)} with the same text in every section, so the control removes the`)
  p("lines and nothing else.");
  p();
  p("## The printed sheets: repetition (S13)");
  p();
  p(`"Include on: All Pages" (\`pages.txt:32471\`) is a claim about the paper, so the harness prints the`);
  p("running document with `Page.printToPDF` and reads the text back off each sheet. Chrome writes glyph");
  p("codes rather than characters, so `apps/web/e2e/pdf-text.mjs` walks each page's content stream and");
  p("decodes every string through the ToUnicode map of the font that the preceding `Tf` selected.");
  p(`The token is the printed date \`${code(token)}\`, a subject the band generates at print time.`);
  p();
  const control = obs("S13", "control print");
  const repeated = obs("S13", "all-pages print");
  p(`| print | sheets | sheets carrying the token | PDF |`);
  p(`| --- | --- | --- | --- |`);
  for (const [label, entry] of [["band cleared (control)", s13?.control], ["Include on: All Pages", s13?.repeated]]) {
    if (!entry) continue;
    p(`| ${label} | ${entry.sheetCount} | ${entry.counts?.[token] ?? "n/a"} (${cell(JSON.stringify(entry.sheetsHolding?.[token] ?? []))}) | \`${entry.pdf}\` ${String(entry.sha256 || "").slice(0, 12)} |`);
  }
  p();
  p(`The control print matters more than the pass: with no band in the document the token is on`)
  p(`${code(s13?.control?.counts?.[token])} sheet(s), so the count below belongs to the header and not to`);
  p("the layout behind it. With the band authored, the same document puts it on every sheet");
  p(`(${code(s13?.repeated?.counts?.[token])} of ${code(s13?.repeated?.sheetCount)}), in order and with none skipped`);
  p(`(${code(s13?.repeated?.sheetsHolding?.[token] ?? [])}).`);
  p();
  p("## The printed sheets: one page only (S14)");
  p();
  p(`Switching the Header to "first page" takes the band out of the fixed layer and into the flow,`)
  p(`pulled up through the top margin; S14 asserts that rule and the node's computed geometry, and the`)
  p("printed document then carries the band on exactly one sheet:");
  p();
  p(`| band | include on | sheets carrying the token | which sheet |`);
  p(`| --- | --- | --- | --- |`);
  for (const [label, entry, mode] of [["Header", s14?.first, "First Page"], ["Footer", s14?.last, "Last Page"]]) {
    if (!entry) continue;
    const holding = entry.sheetsHolding?.[token] ?? [];
    p(`| ${label} | ${mode} | ${entry.counts?.[token] ?? "n/a"} of ${entry.sheetCount} | ${cell(JSON.stringify(holding))} |`);
  }
  p();
  const footerAuthored = obs("S14", "footer tab after authoring");
  p(`The Footer tab is authored after the header is cleared, so a count of one sheet is attributable to`);
  p(`one band. Its "Include on" list is asserted against Help's Footer entry (\`pages.txt:31597\`), the`)
  p(`read-out reads \`${one(footerAuthored?.readout)}\` for the 4 mm distance and a 0.5 in height, and the`)
  p(`sample strip is placed at ${code([footerAuthored?.strip?.bottom, footerAuthored?.strip?.height, footerAuthored?.strip?.placement])}`);
  p(`- a flow strip at the bottom of the sheet rather than a repeated band. The footer node is the last`)
  p("child of `document.body`, which is what puts it on the last sheet rather than the first.");
  p();
  p(`Clearing both tabs takes the bands off the paper as well: the applied rule goes back to`)
  p(`\`${one(s14?.clearedCss)}\` with both stamps off, no band node remains in the document, and the stored`)
  p(`record holds ${code([s14?.storedRecord?.header?.subjects, s14?.storedRecord?.footer?.subjects])}.`);
  p();
  const ready = obs("S10", "status cells before the band scenarios") || obs("S14", "status cells before the band scenarios");
  if (ready) {
    p(`The band subjects read the project record the shell fetches at boot, which is not always in hand`);
    p(`when the dialog opens; this run waited ${code(ready.waitedForSources)} ms for the status bar to carry`)
    p(`the dates it prints: ${code(ready.cells)}.`);
    p();
  }
}

p("## Bundle provenance");
p(`Fingerprint \`${art.bundleFingerprint}\` over ${bundles.length} built bundles; each was hashed on disk`);
p("and again as the preview served it.");
p();
p("| bundle | bytes | sha256 (disk) | served identical |");
p("| --- | --- | --- | --- |");
for (const entry of served) {
  const file = bundles.find((candidate) => candidate.name === entry.name) || {};
  p(`| ${entry.name} | ${file.bytes} | ${String(entry.diskSha256 || "").slice(0, 16)} | ${entry.matchesDisk} |`);
}
p();
if (art.servedCss) {
  p(`\`${art.servedCss.name}\` carries the print rules this unit is judged on (\`@page\`, the band rules, and`);
  p(`the box the flow band hangs from), so it is hashed the same way: ${art.servedCss.bytes} bytes, sha256`);
  p(`\`${String(art.servedCss.diskSha256 || "").slice(0, 16)}\` on disk, served identical: ${art.servedCss.matchesDisk}.`);
  p();
}
p("## What this evidence does not claim");
p();
if (isBandContract) {
  p("Nothing here shows a printer being chosen or a sheet of paper coming out of one: the sheets are the");
  p("ones `Page.printToPDF` renders for Chrome's print pipeline, which is the same layout the browser's");
  p("print pass paints but not a driver's output. The band text is recovered from each sheet through");
  p("`apps/web/e2e/pdf-text.mjs`, and a stream that cannot be inflated is reported rather than counted as");
  p("an empty sheet, so an absence here is a measurement and not a decode failure.");
  p("");
  p("Help's Options tab (`pages.txt:33649-33682`) is still not on the surface, and its Print Setup row");
  p("(`:5320-5325`) names printer selection that CUBI has no surface for; register row 92 therefore");
  p("stays `PARTIAL` rather than `MATCH`, and row 93 stays `GAP` as `CB-31`.")
} else {
  p("Nothing here shows a printer being chosen or a sheet of paper coming out: the harness reads the");
  p("`@page` rule and the zoom rule the print pass consumes, and counts `window.print` nowhere. Help's");
  p("Page Setup dialog also carries Header, Footer and Options tabs (`pages.txt:33751-33753`, with the");
  p("sections at `:32468`, `:31594`, `:33649`), and its Print Setup row (`:5320-5325`) names printer");
  p("selection; CUBI ships none of those surfaces, which is exactly why register row 92 is scored");
  p("`PARTIAL` here instead of `MATCH` and why row 93 stays `GAP` as `CB-31` - a control with no effect");
  p("on the printed page is not parity, and per the unit's honesty rule the tabs are absent from the");
  p("surface rather than being rendered dead. Scaling is verified as a CSS contract; how a given printer");
  p("driver renders it is outside what any browser witness can show.");
}

fs.writeFileSync(outPath, lines.join("\n") + "\n");
console.log(`wrote ${outPath}: ${len(scenarios)} scenarios, ${reported.length} frames, ${len(art.exceptions)} exceptions, ${len(art.apiFailures)} api failures`);
