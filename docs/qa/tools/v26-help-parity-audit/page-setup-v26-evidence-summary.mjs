// Generate the Page Setup parity evidence summary.md straight from the witness artifact, so every
// number in the committed document is one the harness wrote (same discipline as
// print-letters-v26-evidence-summary.mjs and chart-box-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// Contract v1 is CB-29 (Page and Margins tabs); v2 is CB-30, which adds the Header and Footer tabs and
// the printed-sheet measurements, so this file requires the four PDFs and the extra scenarios it names.
// v3 is CB-31, the Options tab: five more scenarios (S15-S19) and four more printed documents, judged on
// the sheets rather than on the DOM, because Help's Options controls are print-side behaviour.
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an
// API failure, a missing commit, a frame the directory lacks, or a bundle served differently from this
// checkout's build.
import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
// The sheets this unit is judged on are committed beside the artifact, so the summary re-reads them here
// rather than restating counts someone typed: a disclosed absence has to be a measurement.
import { pdfSheetTexts } from "../../../../apps/web/e2e/pdf-text.mjs";

/** git output for a read-only command, or null when this checkout cannot answer. */
function git(args) {
  try {
    return execSync(`git ${args}`, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return null;
  }
}

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/page-setup-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
// CB-67 is contract v4: the same nineteen scenarios, with S13 printing the applied state at two window heights and
// then with the shipped clip stamped back over the eight boxes. v4 carries every v3 requirement; what it adds is the
// proof that the sheet count came from the paper. Without that proof "2 sheets" was a measurement of the runner's
// 1440x757 viewport, which is how CI reported one sheet for a board a taller window prints on two.
// CB-67b is contract v5, and it is what the v4 run could not say: the language the sheets were measured in (the
// preview answers in the browser's own, and Persian paginates the demo board where English does not), the print
// chain read under @media print rather than named from a list, a document the leg shortened through the dialog's
// own Margins tab so that ">= 2 sheets" is produced instead of hoped for, the board's last row found on the paper,
// and the borrowed page handed back before the scenarios that state their geometry against it.
const isCB67bContract = art.contract === "cubi-page-setup-v26.v5";
const isCB67Contract = isCB67bContract || art.contract === "cubi-page-setup-v26.v4";
const isOptionsContract = art.contract === "cubi-page-setup-v26.v3" || isCB67Contract;
// CB-31 runs on top of CB-30's tab and sheet work, so everything this file requires for the band
// contract is also required here; only the section set and the unit label change.
const isBandContract = art.contract === "cubi-page-setup-v26.v2" || isOptionsContract;
const unit = isCB67bContract ? "CB-67b" : isCB67Contract ? "CB-67" : isOptionsContract ? "CB-31" : isBandContract ? "CB-30" : "CB-29";
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const code = (value) => (value === undefined || value === null ? "not recorded" : `\`${JSON.stringify(value)}\``);
// A candidate list is joined with " | " in the press label, which is a table cell separator in
// Markdown, so every cell is escaped on the way out rather than trusting what the harness recorded.
const cell = (value) => String(value ?? "").replace(/\|/g, "\\|");

const blows = [];
if (!["cubi-page-setup-v26.v1", "cubi-page-setup-v26.v2", "cubi-page-setup-v26.v3", "cubi-page-setup-v26.v4", "cubi-page-setup-v26.v5"].includes(art.contract)) blows.push(`contract is "${art.contract}"`);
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
const REQUIRED_IDS = isOptionsContract
  ? ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12", "S13", "S14", "S15", "S16", "S17", "S18", "S19"]
  : isBandContract
    ? ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11", "S12", "S13", "S14"]
    : ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"];
for (const id of REQUIRED_IDS) {
  if (!byId[id]) blows.push(`scenario ${id} is missing from the artifact`);
}
// The band scenarios are only a print-effect witness if the sheets they measured are here. The
// harness's own assertions already require the counts; this requires the artefacts behind them.
const printed = Array.isArray(art.printedPdfFiles) ? art.printedPdfFiles : [];

/**
 * An `observed` note the harness recorded under a label, or null. The lookup names its scenario because the
 * artifact files notes there: `record()` attaches `observed` to the scenario that took it and the harness
 * clears the list at every scenario boundary, so a label can only be found where it was noted. run 8 is the
 * lesson - the locale note belongs to S1 and the borrow legs and hand-backs to S14, and reading them out of
 * S13 made a 19/19 green run read as a run that recorded nothing.
 */
const obsOf = (id, label) => {
  const entry = (byId[id]?.observed || []).find((item) => item && Object.prototype.hasOwnProperty.call(item, label));
  return entry ? entry[label] : null;
};

/**
 * The tolerant form of a DOM token as it can reach the sheet, restated here from the harness's own rule
 * (apps/web/e2e/page-setup-v26.mjs:890) rather than imported, so this instrument can still disagree with the
 * run it documents. Chrome's PDF text layer can carry a separator glyph as an unmapped glyph id, and run 8
 * showed the stronger form of that: the band that reads 2026-12-24 in the DOM reaches the sheet as 20261224,
 * with the separators gone rather than merely unmapped.
 */
function paperTokenRegExp(token) {
  const groups = String(token).split(/[^0-9A-Za-z]+/).filter(Boolean);
  if (groups.length < 2) return null;
  if (groups.join("").length < 6) return null;
  return new RegExp(groups.join("[^0-9A-Za-z]{0,3}"));
}

/** True when extracted sheet text carries the token, mapped or unmapped - the pair `onPaper` allows. */
function onPaperText(text, token) {
  if (!token) return false;
  const body = String(text);
  if (body.includes(token)) return true;
  const re = paperTokenRegExp(token);
  return re !== null && re.test(body);
}

/**
 * Which sheets carry the token, by the sheet's own index. Map first and filter after, for the reason the
 * harness records at page-setup-v26.mjs:1182: a filtered index is the post-filter position, which reads as
 * sheet 0 for anything that matched once.
 */
function sheetsHoldingText(sheets, token) {
  return sheets
    .map((sheet, index) => (onPaperText(sheet?.text ?? "", token) ? index : -1))
    .filter((index) => index >= 0);
}

/** How many times an extracted document draws the token, sheet by sheet, on the same two matchers. */
function drawsText(sheets, token) {
  return sheets.reduce((total, sheet) => {
    const body = String(sheet?.text ?? "");
    const literal = token ? body.split(token).length - 1 : 0;
    if (literal > 0) return total + literal;
    const re = paperTokenRegExp(token);
    return total + (re ? (body.match(new RegExp(re.source, "g")) ?? []).length : 0);
  }, 0);
}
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
// CB-67's own requirements, and they are refusals rather than notes: a v4 run that did not measure the window, or
// measured it without putting the clip back, has not witnessed the thing this contract is for.
if (isCB67Contract) {
  const s13 = byId.S13;
  const token = s13?.token ?? "";
  if (!token) blows.push("CB-67: S13 carries no band token, so the sheet readings cannot be joined");
  for (const name of ["cb30-header-all-pages-tall-window", "cb30-header-all-pages-short-window",
    "cb30-reclipped-tall-window", "cb30-reclipped-short-window"]) {
    if (!printed.some((candidate) => candidate.name === name)) blows.push(`CB-67: no printed PDF recorded for ${name}`);
    else if (!fs.existsSync(path.join(framesDir, `${name}.pdf`))) blows.push(`CB-67: ${name}.pdf is not in the evidence directory`);
  }
  const windows = (s13?.windowPx || []).map(Number);
  if (!(windows.length === 2 && windows[0] > windows[1] && windows[1] > 0)) {
    blows.push(`CB-67: windowPx ${JSON.stringify(s13?.windowPx ?? null)} is not a tall window and a short one`);
  }
  // v5 prints the same state at the height its own CI runner boots at (1440x757), so that window joins the
  // trio the released counts have to agree across.
  const released = [["all-pages", s13?.repeated], ["tall", s13?.tall], ["short", s13?.short]]
    .concat(isCB67bContract ? [["ci-window", s13?.ciWindow]] : []);
  if (released.some(([, entry]) => !entry)) blows.push("CB-67: S13 recorded no released two-window print pair");
  else {
    const counts = released.map(([, entry]) => Number(entry.sheetCount));
    if (!(counts[0] >= 2 && counts.every((count) => count === counts[0]))) {
      blows.push(`CB-67: the released document printed ${JSON.stringify(counts)} sheets (all-pages, tall window, short window), so the sheet count still measures the viewport`);
    }
    for (const [label, entry] of [["tall", s13.tall], ["short", s13.short]]) {
      if (!(Number(entry.counts?.[token]) === Number(entry.sheetCount))) {
        blows.push(`CB-67: on the ${label}-window released print the band is on ${entry.counts?.[token]} of ${entry.sheetCount} sheets`);
      }
      const holding = entry.sheetsHolding?.[token] ?? [];
      if (JSON.stringify(holding) !== JSON.stringify(holding.map((_, index) => index))) {
        blows.push(`CB-67: the ${label}-window released print skipped a sheet: ${JSON.stringify(holding)}`);
      }
    }
  }
  const clipped = [["tall", s13?.clippedTall, "cb30-reclipped-tall-window"], ["short", s13?.clippedShort, "cb30-reclipped-short-window"]];
  if (clipped.some(([, entry]) => !entry)) blows.push("CB-67: S13 recorded no re-clipped control prints, so the release was never falsified");
  else {
    const [tallClip, shortClip] = clipped.map(([, entry]) => Number(entry.sheetCount));
    if (tallClip === shortClip) blows.push(`CB-67: with the clip stamped back the print stayed at ${tallClip} sheets for both windows, so nothing in the stylesheet was under witness`);
    if (isCB67bContract) {
      // v5 shortens the sheet on purpose, so the clip is no longer expected to cut the document below the
      // released count: it is expected to make the count the window's again. Both halves are refused.
      if (!(shortClip < tallClip)) blows.push(`CB-67b: with the clip stamped back the short window printed ${shortClip} sheets against the tall window's ${tallClip}, so the plant did not put the viewport back in charge`);
      if (shortClip === Number(s13?.short?.sheetCount) && tallClip === Number(s13?.tall?.sheetCount)) blows.push(`CB-67b: the re-clipped prints kept the released counts (${shortClip}/${tallClip} sheets), so nothing in the stylesheet was under witness`);
    } else if (!(shortClip < Number(s13?.tall?.sheetCount))) blows.push(`CB-67: the re-clipped short-window print made ${shortClip} sheets against the released ${s13?.tall?.sheetCount}, so the clip is not what was holding the sheet`);
    for (const [label, entry, name] of clipped) {
      const file = path.join(framesDir, `${name}.pdf`);
      let again = null;
      try { again = pdfSheetTexts(fs.readFileSync(file)).sheets.length; } catch { again = null; }
      if (again === null) blows.push(`CB-67: ${name}.pdf could not be re-read for its sheet count`);
      else if (again !== Number(entry.sheetCount)) blows.push(`CB-67: the ${label} re-clipped print records ${entry.sheetCount} sheets and the committed PDF has ${again}`);
    }
  }
}
// CB-67b's own refusals. v4 could report an agreeing sheet count that measured one sheet because the browser
// happened to speak a language whose captions wrap; each number below is either a note the run had to take or a
// count this file re-derives from the PDFs that the run is published with.
if (isCB67bContract) {
  const s13 = byId.S13;
  const token = s13?.token ?? "";
  // Every label below is read from the scenario that is required to note it.
  const noteOf = (label) => obsOf("S13", label);
  const locale = s13?.locale;
  if (typeof locale !== "string" || !locale) blows.push(`CB-67b: S13 recorded locale ${JSON.stringify(locale ?? null)}, so the sheets were measured in whatever language the browser happened to speak`);
  // The locale is noted where the language is pinned, which is the scenario that opens the dialog - not the one
  // that prints. The refusal asks the run to have recorded it anywhere and to still agree with S13's own reading.
  const localeNote = scenarios.map((rec) => obsOf(rec.id, "locale the print legs measure")).find((value) => value) ?? null;
  if (!localeNote) blows.push("CB-67b: the run never recorded the locale its print legs measure");
  else if (localeNote.lang !== locale) blows.push(`CB-67b: the leg claims locale ${JSON.stringify(locale)} and the page reports ${JSON.stringify(localeNote)}`);
  const chain = noteOf("print chain under @media print");
  if (!chain) blows.push("CB-67b: no @media print chain audit was recorded, so the release is named from a list rather than measured");
  else {
    if (!(Number(chain.boxes) >= 3)) blows.push(`CB-67b: the chain walk reached ${String(chain.boxes)} box(es), so it is not the chain the sheet paginates`);
    if ((chain.holds || []).length) blows.push(`CB-67b: under @media print ${chain.holds.map((node) => `${node.box} is ${node.overflowY} at ${node.client}/${node.scroll}px`).join("; ")}, so a box between the sheet and the rows still holds the printed page`);
    if ((chain.viewportPinned || []).length) blows.push(`CB-67b: ${JSON.stringify(chain.viewportPinned.map((node) => `${node.box} ${node.height}/${node.maxHeight}`))} still carries a viewport unit under @media print`);
  }
  const leg = noteOf("CB-67b sheet-lengthening leg");
  const steps = leg?.steps;
  if (!Array.isArray(steps) || !steps.length) blows.push("CB-67b: the sheet-lengthening leg recorded no steps, so the >= 2 sheets below was not produced by this run");
  else {
    const deepest = steps[steps.length - 1];
    if (!(Number(deepest.sheets) >= 2)) blows.push(`CB-67b: the deepest borrowed page (${JSON.stringify(deepest.appliedMm)}mm) still printed ${String(deepest.sheets)} sheet(s), so a band cannot be seen repeating on it`);
    const flowMm = Number(leg.flowMm ?? deepest.flowMm);
    if (!(Number(deepest.contentMm) > 0) || !(flowMm > Number(deepest.contentMm))) blows.push(`CB-67b: the leg reports a ${String(flowMm)}mm flow against ${String(deepest.contentMm)}mm of sheet, so the pagination it accepted does not follow from the geometry it measured`);
    if (!(Number(leg.flowPx) > 100 && Number(leg.measureWidthPx) > 200)) blows.push(`CB-67b: the flow was measured as ${String(leg.flowPx)}px over a ${String(leg.measureWidthPx)}px content box, which is not a printed board`);
    if (steps.length > 1 && steps.some((step, index) => index < steps.length - 1 && Number(step.sheets) >= 2)) blows.push("CB-67b: the leg kept shortening the sheet after the paper already paginated, so the published page is not the shortest one that proves the claim");
  }
  const lastToken = s13?.lastToken;
  if (!(typeof lastToken === "string" && lastToken.length >= 4)) blows.push(`CB-67b: S13 recorded no last-row token (${JSON.stringify(lastToken ?? null)}), so the sheets were never looked at for the row the document has to end on`);
  for (const [label, name, entry] of [["all-pages", "cb30-header-all-pages", s13?.repeated],
    ["ci-window", "cb30-header-all-pages-ci-window", s13?.ciWindow],
    ["tall-window", "cb30-header-all-pages-tall-window", s13?.tall],
    ["short-window", "cb30-header-all-pages-short-window", s13?.short]]) {
    if (!printed.some((candidate) => candidate.name === name)) blows.push(`CB-67b: no printed PDF recorded for ${name}`);
    const file = path.join(framesDir, `${name}.pdf`);
    if (!fs.existsSync(file)) {
      blows.push(`CB-67b: ${name}.pdf is not in the evidence directory`);
      continue;
    }
    let bundle = null;
    try {
      const read = pdfSheetTexts(fs.readFileSync(file));
      bundle = { count: read.sheets.length, unreadable: read.unreadableStreams, sheets: read.sheets,
        text: read.sheets.map((sheet) => String(sheet?.text ?? "")).join("\n"),
        texts: read.sheets.map((sheet) => String(sheet?.text ?? "")) };
    } catch {
      bundle = null;
    }
    if (!bundle) blows.push(`CB-67b: ${name}.pdf could not be re-read from the evidence directory`);
    else if (bundle.unreadable) blows.push(`CB-67b: ${name}.pdf has ${bundle.unreadable} unreadable content stream(s), so an absence on it proves nothing`);
    else {
      if (!entry) blows.push(`CB-67b: the ${label} print has no record beside ${name}.pdf`);
      else if (Number(entry.sheetCount) !== bundle.count) blows.push(`CB-67b: the ${label} print records ${String(entry.sheetCount)} sheets and the committed PDF has ${bundle.count}`);
      if (!(bundle.count >= 2)) blows.push(`CB-67b: the committed ${name}.pdf is ${bundle.count} sheet(s), so nothing on it repeats`);
      if (lastToken && !bundle.text.includes(lastToken)) blows.push(`CB-67b: the committed ${name}.pdf never carries the board's last row (${JSON.stringify(lastToken)}), so the document stops short of the rows it was given`);
      if (token) {
        // Measured the way the run measures: literal, or the tolerant matcher the artifact discloses. A
        // literal split here called a band that is on both sheets "drawn 0 times", because the sheet drops the
        // separators out of the band's date entirely.
        const lit = drawsText(bundle.sheets, token);
        const holding = sheetsHoldingText(bundle.sheets, token);
        const disclosed = entry?.paperMatchers?.[token];
        if (lit < bundle.count) blows.push(`CB-67b: the committed ${name}.pdf draws the band token ${lit} time(s) across ${bundle.count} sheet(s), so the band does not repeat on every sheet`);
        if (JSON.stringify(holding) !== JSON.stringify(holding.map((_, index) => index))) blows.push(`CB-67b: the committed ${name}.pdf carries the band token on sheet(s) ${JSON.stringify(holding)} of ${bundle.count}, so it is not on every sheet`);
        if (entry && JSON.stringify(holding) !== JSON.stringify((entry.sheetsHolding?.[token] ?? []).map(Number))) blows.push(`CB-67b: ${name}.pdf carries the band token on sheet(s) ${JSON.stringify(holding)} while the record publishes ${JSON.stringify(entry.sheetsHolding?.[token] ?? null)}`);
        // The PDF this file is published with has to be the PDF the run read, and the matcher it read it with
        // has to be the rule this instrument mirrors. Both are cheap and both were unchecked while the count
        // was literal.
        if (entry && Array.isArray(entry.sheetTexts) && JSON.stringify(entry.sheetTexts) !== JSON.stringify(bundle.texts)) blows.push(`CB-67b: ${name}.pdf does not carry the sheet text the record measured (${bundle.texts.length} sheet(s) re-read against ${(entry.sheetTexts || []).length} recorded) - the committed paper is not the paper of this run`);
        if (disclosed !== undefined && disclosed !== (paperTokenRegExp(token)?.source ?? token)) blows.push(`CB-67b: ${name} discloses the band matcher ${JSON.stringify(disclosed)}, which is not the tolerant form ${JSON.stringify(paperTokenRegExp(token)?.source ?? token)}`);
      }
    }
  }
  const handed = noteOf("page handed back");
  if (!handed) blows.push("CB-67b: S13 never recorded handing the shortened page back, so every later scenario measured a document this leg changed");
  else if (JSON.stringify((handed.marginsMm || []).map(Number)) !== JSON.stringify((s13?.handedBackMm || []).map(Number))) blows.push(`CB-67b: the leg says it restored ${JSON.stringify(s13?.handedBackMm ?? null)}mm and the page reports ${JSON.stringify(handed.marginsMm ?? null)}mm`);
  else if (!Number.isFinite(Number(handed.sheetsOnShippedPage))) blows.push("CB-67b: the handed-back page records no sheet count, so the shipped geometry is undisclosed");
  // v5: S14's claim is "exactly one sheet, the Header on the first and the Footer on the last", and on the
  // restored shipped page that document is one sheet long - which makes both halves vacuous rather than true.
  // The refusals below therefore require the same borrow on S14's record, and re-read S14's committed PDFs for
  // the sheet the band actually landed on.
  const s14 = byId.S14;
  const s14halves = [["Header", "CB-67b sheet-lengthening leg (S14 Header)", "cb30-header-first-page", s14?.first, 0],
    ["Footer", "CB-67b sheet-lengthening leg (S14 Footer)", "cb30-footer-last-page", s14?.last, "last"]];
  for (const [half, legLabel, pdfName, entry, want] of s14halves) {
    if (!entry) {
      blows.push(`CB-67b: S14 recorded no ${half} print`);
      continue;
    }
    if (!(Number(entry.sheetCount) >= 2)) blows.push(`CB-67b: S14's ${half} print is ${String(entry.sheetCount)} sheet(s), so "exactly one sheet, the ${half === "Header" ? "first" : "last"}" was measured on a document that has no such position`);
    const stepsOf = obsOf("S14", legLabel)?.steps;
    if (!Array.isArray(stepsOf) || !stepsOf.length) blows.push(`CB-67b: S14's ${half} half recorded no sheet-lengthening leg, so its >= 2 sheets came from the fixture or the language rather than from this run`);
    else if (!(Number(stepsOf[stepsOf.length - 1].sheets) >= 2)) blows.push(`CB-67b: S14's ${half} leg borrowed a page the probe still printed ${String(stepsOf[stepsOf.length - 1].sheets)} sheet(s)`);
    else {
      // run 6: the band this half counts lives in one margin box, so the leg has to shorten the sheet from the
      // other one. A borrowed page that moved the band's own edge is measuring a band the paper never showed.
      const edge = half === "Header" ? 0 : 2;
      const deepest = stepsOf[stepsOf.length - 1];
      const legNote = obsOf("S14", legLabel) || {};
      const shipped = (legNote.shippedMarginsMm || []).map(Number);
      if (legNote.kept !== (half === "Header" ? "top" : "bottom")) blows.push(`CB-67b: S14's ${half} leg recorded kept=${JSON.stringify(legNote.kept ?? null)}, so the run does not say which edge it shortened`);
      else if (shipped.length === 4 && Number(deepest.appliedMm?.[edge]) !== shipped[edge]) blows.push(`CB-67b: S14's ${half} leg moved the edge the band lives in (${JSON.stringify(deepest.appliedMm ?? null)}mm against the shipped ${JSON.stringify(shipped)}mm), so the band was counted on a page that had pushed it off the paper`);
    }
    const file = path.join(framesDir, `${pdfName}.pdf`);
    let read = null;
    try { read = pdfSheetTexts(fs.readFileSync(file)); } catch { read = null; }
    if (!read) blows.push(`CB-67b: ${pdfName}.pdf could not be re-read from the evidence directory`);
    else if (read.unreadableStreams) blows.push(`CB-67b: ${pdfName}.pdf has ${read.unreadableStreams} unreadable content stream(s)`);
    else {
      if (Number(entry.sheetCount) !== read.sheets.length) blows.push(`CB-67b: S14's ${half} print records ${String(entry.sheetCount)} sheets and the committed PDF has ${read.sheets.length}`);
      if (!(read.sheets.length >= 2)) blows.push(`CB-67b: the committed ${pdfName}.pdf is ${read.sheets.length} sheet(s), so a band on it is on its only sheet`);
      if (token) {
        const lit = sheetsHoldingText(read.sheets, token);
        const wanted = want === "last" ? [read.sheets.length - 1] : [0];
        if (JSON.stringify(lit) !== JSON.stringify(wanted)) blows.push(`CB-67b: in the committed ${pdfName}.pdf the band token is drawn on sheet(s) ${JSON.stringify(lit)} of ${read.sheets.length}, not ${JSON.stringify(wanted)}`);
        if (entry && JSON.stringify(lit) !== JSON.stringify((entry.sheetsHolding?.[token] ?? []).map(Number))) blows.push(`CB-67b: the committed ${pdfName}.pdf draws the band token on sheet(s) ${JSON.stringify(lit)} while S14's ${half} record publishes ${JSON.stringify(entry.sheetsHolding?.[token] ?? null)}`);
      }
    }
    const backNote = obsOf("S14", `page handed back (S14 ${half})`);
    if (!backNote) blows.push(`CB-67b: S14's ${half} half never recorded handing the shortened page back`);
    else if (!Number.isFinite(Number(backNote.sheetsOnShippedPage))) blows.push(`CB-67b: S14's ${half} hand-back records no sheet count for the shipped page`);
  }
  // The record and the notes are the same reading twice, so a run cannot claim a hand-back it did not note.
  if (s14) {
    for (const [index, half] of ["Header", "Footer"].entries()) {
      const noted = (obsOf("S14", `page handed back (S14 ${half})`)?.marginsMm || []).map(Number);
      const claimed = (s14.handedBackMm || [])[index] || [];
      if (claimed.length && JSON.stringify(claimed.map(Number)) !== JSON.stringify(noted)) blows.push(`CB-67b: S14's ${half} half claims it restored ${JSON.stringify(claimed)}mm and the run noted ${JSON.stringify(noted)}mm`);
    }
  }
}
if (blows.length) {
  console.error(`ABORT: the artifact is incomplete: ${blows.join("; ")}`);
  process.exit(1);
}

/**
 * Everything the S18 disclosure asserts about the dependency-type column, read off this run's own artifact
 * and this run's own PDFs. Two things are deliberately not typed by hand: the strings the record holds for
 * that column (the value token the run searched for, and the cell the diagnostic sampled) and the literal
 * word counts over the recovered sheet text. A run whose DOM readings agree gets a different sentence from
 * one whose readings differ, and a count of zero here is a measurement over the committed sheets rather
 * than a claim about them.
 */
const typeEvidence = (() => {
  if (!isOptionsContract) return null;
  const diag = obsOf("S18", "column cell forms") || [];
  const note = obsOf("S18", "all-columns") || {};
  const forms = byId.S18?.forms || {};
  const hexOf = (value) => [...String(value)].map((ch) => ch.codePointAt(0).toString(16).toUpperCase()).join(" ");
  const sampled = diag.find((entry) => entry?.id === "activity.type") || {};
  const cellText = (sampled.codes || []).map((hex) => String.fromCodePoint(parseInt(hex, 16))).join("");
  const word = String(forms["activity.type"] || "").replace(/^word\s+/, "");
  // The value form(s) the record offers for that column: whatever token carries the credited word but is
  // not the word itself.
  const tokens = word ? (note.tokens || []).filter((token) => token !== word && String(token).includes(word)) : [];
  const sheetsOf = (name) => {
    const file = path.join(framesDir, `${name}.pdf`);
    if (!fs.existsSync(file)) return null;
    try {
      const { sheets, unreadableStreams } = pdfSheetTexts(fs.readFileSync(file));
      return { text: sheets.map((sheet) => String(sheet?.text ?? "")).join("\n"), count: sheets.length, unreadable: unreadableStreams };
    } catch {
      return null;
    }
  };
  const lit = (bundle, needle) => (bundle && needle ? bundle.text.split(needle).length - 1 : null);
  const head = cellText.split(/[^0-9A-Za-z]+/).filter(Boolean)[0] || "";
  const marked = sheetsOf("cb31-all-columns-on");
  const control = sheetsOf("cb31-all-columns-off");
  let allSheets = 0;
  let headAll = 0;
  let unreadable = 0;
  for (const rec of printed) {
    const bundle = sheetsOf(rec.name);
    if (!bundle) continue;
    allSheets += bundle.count;
    headAll += lit(bundle, head) ?? 0;
    unreadable += bundle.unreadable;
  }
  return {
    diagCount: diag.length,
    filled: diag.filter((entry) => (entry?.codes || []).length).length,
    allEmpty: diag.filter((entry) => entry?.of && entry.empty === entry.of).map((entry) => `${entry.id} ${entry.empty}/${entry.of}`),
    sampledRow: sampled.row ?? null,
    sampledEmpty: sampled.empty ?? null,
    sampledOf: sampled.of ?? null,
    cellText,
    tokens,
    tokenText: tokens.join(", "),
    tokenHex: tokens.map((token) => hexOf(token)).join(" / "),
    cellHex: hexOf(cellText),
    word,
    head,
    markedWord: lit(marked, word),
    controlWord: lit(control, word),
    markedCell: lit(marked, cellText),
    controlCell: lit(control, cellText),
    markedToken: tokens.map((token) => lit(marked, token)),
    headAll,
    allSheets,
    docs: printed.length,
    unreadable,
    disagree: tokens.length > 0 && tokens.some((token) => token !== cellText),
    readable: Boolean(marked && control),
  };
})();

// The Options tab is a print-effect witness too: each control either changes the sheets or it does not,
// so the summary refuses to render unless the PDFs and the numbers behind the claims are in the artifact.
if (isOptionsContract) {
  for (const name of ["cb31-break-clear", "cb31-break-groups", "cb31-all-columns-off", "cb31-all-columns-on"]) {
    const entry = printed.find((candidate) => candidate.name === name);
    if (!entry) blows.push(`no printed PDF recorded for ${name}`);
    else if (!fs.existsSync(path.join(framesDir, `${name}.pdf`))) blows.push(`${name}.pdf is not in the evidence directory`);
  }
  const s15 = byId.S15;
  const opens15 = obsOf("S15", "options controls as they open") || {};
  // The re-read counts below are absences, so an unreadable stream would make an absence meaningless; the
  // run asserts this too, and the summary refuses to publish a number it cannot stand behind.
  if (typeEvidence && !typeEvidence.readable) blows.push("the All Columns PDFs could not be re-read for the sheet word counts");
  if (typeEvidence && typeEvidence.unreadable) blows.push(`${typeEvidence.unreadable} content stream(s) unreadable when the committed PDFs were re-read`);
  for (const need of ["activityTable", "allColumns", "gridLines", "ganttChart"]) {
    if (!(opens15.available || []).includes(need)) blows.push(`S15 does not list ${need} among the available controls`);
  }
  if ((s15?.kinds || []).length !== 5) blows.push(`S15 read ${String((s15?.kinds || []).length)} timescale kinds, not Help's five`);
  const s16 = byId.S16;
  if (!(s16?.paper?.grid === "none" && s16?.paper?.sight === "none")) blows.push("S16's cleared-grid print layout is not grid:none/sight:none");
  if (!(Number(s16?.sightLinesLit) >= 1)) blows.push("S16 lit no sight lines before clearing them, so the control was never on");
  const s17 = byId.S17;
  const cleared17 = obsOf("S17", "group-break print with the mark cleared");
  if (!(Number(s17?.sheets) > Number(s17?.controlSheets))) blows.push("S17's group-break print is not longer than the control print");
  if (!Array.isArray(s17?.held) || s17.held.length < 3) blows.push("S17 credits fewer than three groups with their own sheet");
  if (new Set(s17?.held || []).size !== (s17?.held || []).length) blows.push("S17's group sheets are not one per group");
  // run 7: "Commissioning" sat on one sheet of the control and was drawn twice there, because the next
  // group's clipped band also contains it. One sheet is not one drawing, and a token drawn twice names no
  // group, so a run that cannot say how often each credited token is drawn cannot be credited either.
  if (!Array.isArray(s17?.draws) || s17.draws.length !== (s17?.tokens || []).length) blows.push("S17 does not record how many times its credited tokens are drawn on the control and the marked paper");
  else for (const [token, control, marked] of s17.draws) {
    if (!(Number(control) === 1)) blows.push(`S17 credits a group with ${JSON.stringify(String(token))}, which the control paper draws ${String(control)} time(s)`);
    else if (!(Number(marked) === 1)) blows.push(`S17 credits a group with ${JSON.stringify(String(token))}, which the marked paper draws ${String(marked)} time(s)`);
  }
  if (!cleared17 || !(Number(cleared17.sheets) < Number(s17?.sheets))) blows.push("S17 has no cleared-mark print to compare the group breaks against");
  const s18 = byId.S18;
  if (!(Number(s18?.of) >= 3)) blows.push(`S18 measured ${String(s18?.of)} column(s) on the paper`);
  if (!(Number(s18?.reached) === Number(s18?.of))) blows.push("S18 did not reach every print-only column it claimed");
  if (!(Number(s18?.sheets) >= 1 && Number(s18?.controlSheets) >= 1)) blows.push("S18 has no marked or unmarked sheet count");
  if (Number(s18?.wordReached) > 0 && !Object.keys(s18?.forms || {}).some((key) => String(s18.forms[key]).startsWith("word "))) {
    blows.push("S18 credits a column by word without recording which word in forms");
  }
  const s19 = byId.S19;
  const twin19 = obsOf("S19", "windowed twin") || {};
  if (!(Number(s19?.differing) >= 1)) blows.push("S19 recorded no bar whose geometry differs, so the window bound nothing");
  if (!(Number(s19?.rows) >= 1)) blows.push("S19 measured no rows");
  if (!(twin19.printedLayerDisplay === "block" && twin19.screenLayerDisplay === "none")) blows.push("S19's printed timescale layer is not a print-only layer");
  if (blows.length) {
    console.error(`ABORT: the Options-tab witness is incomplete: ${blows.join("; ")}`);
    process.exit(1);
  }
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

p(`# ${unit}: File > Page Setup (\`Alt-F, U\`) ${isOptionsContract ? "the Options tab's five controls measured on the printed sheets" : isBandContract ? "five-control Header and Footer tabs measured on the printed sheets" : "tabbed dialog and print contract"} witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit ${unit}. Harness \`apps/web/e2e/page-setup-v26.mjs\` (contract \`${art.contract}\`).`);
if (isOptionsContract) {
  p("Scored rows: `help-toolbar-parity.tsv` row 92 (File > Page Setup), closed against Help's Options");
  p("section (`docs/reference/help/engineering-v26/pages.txt:33649-33682`), and row 93 (File > Print");
  p("Setup, `pages.txt:5320-5325`). Row 93 stays open for the printer-selection half, which CUBI has no");
  p("surface for; the Timescale-window twin on this tab is what row 93 can and does record.");
} else if (isBandContract) {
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
  if (isCB67Contract) {
    p("## CB-67: the sheet count is the paper's, not the window's (S13)");
    p();
    p("CB-67 is what lets the repetition above be read as a property of the document. The shipped print pass");
    p("released the scroller chain only while `Break Page Every Group` was stamped, so an unmarked print could");
    p("never be longer than the window it was printed from: CI's 1440x757 runner put the witnessed demo board");
    p("on exactly one sheet where a taller local window fits two, and Help's Header/Footer");
    p("`Include on: Select which pages to apply the header.` (`pages.txt:32471`, footer twin `:31597`) had one");
    p("page on paper to apply to. The applied state is therefore printed three more times - at a tall window,");
    p("at a short one, and at both again with the shipped clip stamped back over the eight boxes:");
    p();
    const [clipTallPx, clipShortPx] = (s13?.windowPx || []).map(Number);
    p(`| print | window | sheets | sheets carrying ${code(token)} | PDF |`);
    p(`| --- | --- | --- | --- | --- |`);
    const rows = [
      ["Include on: All Pages (released)", "the run's own", s13?.repeated],
      ...(isCB67bContract ? [["released at the CI runner's height", `${(obs("S13", "window-independence") || {}).ciPx ?? "?"}px`, s13?.ciWindow]] : []),
      ["released at a tall window", `${clipTallPx}px`, s13?.tall],
      ["released at a short window", `${clipShortPx}px`, s13?.short],
      ["clip stamped back, tall window", `${clipTallPx}px`, s13?.clippedTall],
      ["clip stamped back, short window", `${clipShortPx}px`, s13?.clippedShort],
    ];
    for (const [label, window, entry] of rows) {
      if (!entry) continue;
      p(`| ${label} | ${window} | ${entry.sheetCount} | ${entry.counts?.[token] ?? "n/a"} (${cell(JSON.stringify(entry.sheetsHolding?.[token] ?? []))}) | \`${entry.pdf}\` ${String(entry.sha256 || "").slice(0, 12)} |`);
    }
    p();
    p(`${isCB67bContract ? "The four released rows" : "The three released rows"} are the same document at ${
      isCB67bContract ? "three windows plus the height this workflow's runner boots at" : "three windows"}, and they read ${code(
      (isCB67bContract
        ? [s13?.repeated?.sheetCount, s13?.ciWindow?.sheetCount, s13?.tall?.sheetCount, s13?.short?.sheetCount]
        : [s13?.repeated?.sheetCount, s13?.tall?.sheetCount, s13?.short?.sheetCount]))}: the paper decides`);
    p("how many sheets a band belongs on, not the viewport. The two clipped rows are the same document with the");
    p("release put back, and they are what says the release was doing the work - a clip returns the count to the");
    p(`window: ${s13?.clippedTall?.sheetCount} sheets at ${(s13?.windowPx || [])[0]}px against ${
      s13?.clippedShort?.sheetCount} at ${(s13?.windowPx || [])[1]}px${isCB67bContract
        ? `, against the released ${s13?.tall?.sheetCount} at both. A sheet shortened on purpose cannot be cut below its own count by a taller clip, so what this leg requires of the plant is that the two windows disagree with each other and that at least one of them leaves the released number behind.`
        : `, the short one below the released ${s13?.tall?.sheetCount}.`} Those two counts were then re-derived from the committed PDFs with`);
    p("`apps/web/e2e/pdf-text.mjs`, and this file refuses the run if either disagrees with the record above.");
    p();
    p("The rule CB-67 ships is `#workspace .cp-p6-workspace, ...` releasing `overflow`/`height`/`max-height` for");
    p("every print instead of only the marked one, pinned name by name in `apps/web/src/ui-layout.test.ts` - which");
    p("now also refuses the release going back under the mark, so the shape that failed cannot silently return.");
    p();
  }
  if (isCB67bContract) {
    const leg = obs("S13", "CB-67b sheet-lengthening leg") || {};
    const chain = obs("S13", "print chain under @media print") || {};
    const handed = obs("S13", "page handed back") || {};
    const windows = obs("S13", "window-independence") || {};
    const deepest = (leg.steps || [])[Math.max(0, (leg.steps || []).length - 1)] || {};
    p("## CB-67b: the document, the language, and the page this leg borrowed (S13)");
    p();
    p("CB-67 made the sheet count the paper's, and run 51545018759 still answered one sheet for a board the local");
    p("witness answered two. The reason was not a box that had kept its clip: with the chain walked under");
    p("`@media print` this run reports **" + chain.boxes + " boxes, holds " + code(chain.holds || []) + ", viewport-pinned " +
      code(chain.viewportPinned || []) + "**, and the sheet count agrees at " + windows.ciPx + "px (the height this");
    p("workflow's runner boots at), 1400px and 600px. What differed was the language: the preview takes its captions");
    p("from the browser, and the same 14-row board wraps taller in Persian than in English. This leg therefore");
    p(`measures one named locale, \`${code(s13?.locale)}\`, recorded on the run itself.`);
    p();
    p(`Pinned to that locale the shipped page (${code(leg.shippedMarginsMm)} mm margins, a ${one(leg.paperMm?.join(" x "))} mm`)
    p(`sheet) holds the whole board on one sheet: the printed flow measures ${code(leg.flowPx)} px (${code(leg.flowMm)} mm)`);
    p(`across a ${code(leg.measureWidthPx)} px content box, and the completeness probe - the last row's own finish date,`)
    p(`${code(s13?.lastToken)}, the one thing on that row the layout cannot truncate - is on paper. A band cannot be`)
    p("seen repeating on a single sheet, so the leg lengthens the document with the dialog's own Margins tab rather");
    p("than with a stylesheet it is not testing; S7 is the scenario that proves those numbers reach the print pass.");
    p();
    p(`| step | asked | applied top/bottom | mm of sheet | mm of flow | sheets |`);
    p(`| --- | --- | --- | --- | --- | --- |`);
    for (const step of leg.steps || []) {
      p(`| ${step.askedMm} mm | ${step.askedMm} | ${cell(JSON.stringify(step.appliedMm))} | ${step.contentMm} | ${step.flowMm} | ${step.sheets} |`);
    }
    p();
    p(`The published document is therefore the ${code(deepest.appliedMm)} page: ${code(deepest.contentMm)} mm of sheet`);
    p(`under a ${code(leg.flowMm)} mm flow, which the paper answers as ${code(deepest.sheets)} sheets before any of the`);
    p("assertions below run. Each of the four committed PDFs was then re-read by this file with");
    p("`apps/web/e2e/pdf-text.mjs`: its own sheet count, the band token once per sheet, and the board's last row on")
    p("it - so the repetition, the whole board and the number of sheets all come off the paper this evidence ships with.");
    p();
    p(`The borrow is returned: the leg restored ${code(s13?.handedBackMm)} mm and the page handed back reads`)
    p(`${code(handed.marginsMm)} mm with ${code(handed.sheetsOnShippedPage)} sheet(s) on the shipped geometry, and the`)
    p("`@page` rule is asserted byte for byte against the one S12 left, because S14 states its -6 mm pull-up as")
    p('"through the 12 mm top margin by 12 - 6 = 6 mm" and would otherwise be reading a sheet this unit shortened.');
    p();
  }
  p("## The printed sheets: one page only (S14)");
  p();
  p(`Switching the Header to "first page" takes the band out of the fixed layer and into the flow,`)
  p(`pulled up through the top margin; S14 asserts that rule and the node's computed geometry, and the`)
  p("printed document then carries the band on exactly one sheet:");
  p();
  if (isCB67bContract) {
    const halves = [["Header", "CB-67b sheet-lengthening leg (S14 Header)", "cb30-header-first-page", s14?.first, "first"],
      ["Footer", "CB-67b sheet-lengthening leg (S14 Footer)", "cb30-footer-last-page", s14?.last, "last"]];
    p("`Exactly one sheet` is a claim about a document with more than one, and the shipped English page prints")
    p("one sheet, so each half borrows a shortened page the way S13 does and hands it back before the other")
    p("half's rule is written. Both borrows and both hand-backs are on the run:");
    p();
    p(`| half | applied top/right/bottom/left | mm of sheet | mm of flow | probe sheets | print sheets | token sheet(s) | shipped sheets after the hand-back |`);
    p(`| --- | --- | --- | --- | --- | --- | --- | --- |`);
    for (const [half, legLabel, pdfName, entry, position] of halves) {
      const leg = obsOf("S14", legLabel) || {};
      const deepest = (leg.steps || [])[(leg.steps || []).length - 1] || {};
      const holding = entry?.sheetsHolding?.[token] ?? [];
      p(`| ${half} (${position} page) | ${cell(JSON.stringify(deepest.appliedMm ?? null))} | ${one(deepest.contentMm)} | ${one(leg.flowMm ?? (leg.steps || [])[0]?.flowMm)} | ${one(deepest.sheets)} | ${one(entry?.sheetCount)} | ${cell(JSON.stringify(holding))} | ${one((obsOf("S14", `page handed back (S14 ${half})`) || {}).sheetsOnShippedPage)} |`);
    }
    p();
    p(`The two committed PDFs were re-read here for the sheet the band is really on, and the rule literals`)
    p(`\`margin-top: -6mm\` and \`margin-bottom: -5mm\` were asserted while the shipped 12/9 mm margins were`)
    p(`applied, before either borrow - so the geometry CB-30 claims is stated on the page CB-30 was written for`)
    p(`and the counting is done on a page this run made. S13's >= 2 and S14's two sheets-on-one claims now rest`)
    p(`on the same control rather than on how tall the fixture happens to be or which language the browser`)
    p("speaks.");
    p();
  }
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

if (isOptionsContract) {
  const s15 = byId.S15;
  const s16 = byId.S16;
  const s17 = byId.S17;
  const s18 = byId.S18;
  const s19 = byId.S19;
  const opens = obsOf("S15", "options controls as they open") || {};
  const cleared16 = obsOf("S16", "grid lines cleared, printed layout") || {};
  const carriers = obsOf("S17", "group-break carriers as the print pass finds them") || {};
  const groups = obsOf("S17", "group-break print") || {};
  const cleared17 = obsOf("S17", "group-break print with the mark cleared") || {};
  const twin = obsOf("S19", "windowed twin") || {};
  const forms = s18.forms || {};
  const columnsNote = obsOf("S18", "all-columns") || {};

  p("## The paper this unit was measured on");
  p();
  p(`| printed set | sheets | PDF | sha256 |`);
  p(`| --- | --- | --- | --- |`);
  for (const name of ["cb31-break-clear", "cb31-break-groups", "cb31-all-columns-off", "cb31-all-columns-on"]) {
    const entry = printed.find((candidate) => candidate.name === name) || {};
    p(`| ${name} | ${entry.sheetCount ?? "n/a"} | ${name}.pdf | ${String(entry.sha256 || "").slice(0, 16)} |`);
  }
  p();
  p("Every number below is a count of text read back off those sheets, or a computed style taken while");
  p("Chrome's print media was emulated; none of them is a stylesheet comparison.");
  p();

  p("## What the Options tab holds when it opens (S15)");
  p();
  p("Help's Options section (`pages.txt:33649-33682`) gives the tab its controls: Grid Lines, Break Page");
  p("Every Group, the All Columns mark, and a timescale window whose choices depend on the view being");
  p("printed. The tab as it opens offers timescale kinds");
  p(`${code(opens.kinds)} - the empty "whole timescale" entry plus Help's four windows - and`)
  p(`the availability map follows the current view: ${code(opens.available)} are offered for the`)
  p(`activity table and Gantt, ${code(opens.unavailable)} are the ones that belong to a`)
  p("surface this view is not. The marks read");
  p(`${cell(Object.entries(opens.marks || {}).map(([k, v]) => `${k}=${v}`))} with group-breaking off,`)
  p(`and the read-out says ${one(s15?.readout)}.`);
  p();

  p("## Clearing Grid Lines removes the rules from the sheet, not just the screen (S16)");
  p();
  p(`With the sight lines lit (${code(s16?.sightLinesLit)} drawn on screen), clearing the checkbox and`)
  p("applying changes the printed layout under emulated print media to");
  p(`${cell([s16?.paper?.grid, s16?.paper?.sight])} for the grid and sight containers and`)
  p(`${cell([s16?.paper?.thRule, s16?.paper?.tdRule])} for the cell rules - transparent borders`)
  p(`rather than painted ones. The read-out follows the mark off: ${one(cleared16.readoutAfterClear)}.`);
  p("Re-checking it and applying again restores the rules, which is what makes the cleared numbers above");
  p("a control effect of the checkbox and not a static rule of the sheet.");
  p();

  p("## Break Page Every Group puts each group on its own sheet (S17)");
  p();
  p(`The document has ${code(s17?.labels?.length)} groups on this project`)
  p(`(${cell(s17?.labels)}). Before printing, the harness records where the`)
  p(`breaks actually landed: ${code(carriers.rows)} group rows, ${code(carriers.visibleRows)}`);
  p(`visible, ${code(carriers.inTable)} inside the table and ${code(carriers.inGantt)} inside`)
  p(`the Gantt, all carrying break-before ${code(carriers.breakBefore)} with the`)
  p(`table, split and pane chains overflow-visible at full height (${cell([carriers.wrap, carriers.split, carriers.pane])}).`);
  p();
  p(`| group | token that identifies it on paper | sheets holding it (marked) | sheets holding it (mark cleared) |`);
  p(`| --- | --- | --- | --- |`);
  for (const label of s17?.labels || []) {
    const marked = groups.holding?.[label];
    const off = cleared17.holding?.[label];
    if (!marked) continue;
    p(`| ${label} | ${one(marked.token)} | ${cell(marked.sheets)} of ${groups.sheets} | ${cell(Array.isArray(off) ? off : off?.sheets ?? [])} of ${cleared17.sheets ?? "n/a"} |`);
  }
  p();
  p(`Marked, the document prints ${code(groups.sheets ?? s17?.sheets)} sheets and every one of`)
  p(`${code(s17?.held)} carries its group's own token - a one-to-one mapping, so the`)
  p(`breaks are the group boundaries. Cleared, the same document prints ${code(cleared17.sheets)}`);
  p(`sheets with none of those tokens separated (${cell(Object.values(cleared17.holding || {}).map((v) => (Array.isArray(v) ? v : v?.sheets)))}),`)
  p(`which is the control that stops the sheet count from being credited to the layout. One group label is`);
  p(`reported as not carried (${code(s17?.dropped)}); it is the project name, which the`)
  p("header band owns rather than a group row, and the run discloses it instead of dropping the claim.");
  p();

  p("## All Columns carries registry fields the on-screen layout cannot show (S18)");
  p();
  p(`With the mark on, the grid renders ${code(s18?.headerCount)} print-only columns`)
  p(`(${cell(columnsNote.ids)}) across ${code(columnsNote.cells)} cells; on`)
  p("screen the same cells compute to `display: none`, which S18 asserts, so the columns are a sheet");
  p("object. Of those columns,");
  p(`${code(s18?.of)} offer a value the unmarked print does not already carry, and each is credited`)
  p(`on the marked sheet: ${code(s18?.reached)} of ${code(s18?.of)}. The counts are kept`)
  p(`apart on purpose - ${code(s18?.valuesReached)} of ${code(s18?.valuesOf)} value tokens`)
  p(`reached the paper directly, and ${code(s18?.wordReached)} column is credited through its own`)
  p("word rather than its full value:");
  p();
  p("| column | how it was credited |");
  p("| --- | --- |");
  for (const [id, form] of Object.entries(forms)) p(`| ${id} | ${one(form)} |`);
  p();
  p(`The unmarked control (\`cb31-all-columns-off.pdf\`) holds none of these tokens, so the counts belong`)
  p("to the mark. The layout behind them is recorded, not assumed: under print media the grid's overflow is");
  p(`${code(s18?.layout?.gridOverflow)} and the scroll window is`)
  p(`${code(s18?.layout?.wrapOverflow)} at client ${code(s18?.layout?.wrapClient)} px against`)
  p(`scroll ${code(s18?.layout?.wrapScroll)} px - a table ${code(s18?.layout?.tableWidth)} px wide`)
  p(`inside a ${code(s18?.layout?.wrapClient)} px window - which is exactly the overflow the`);
  p("release has to carry past, and why an earlier run failed on a column whose value was clipped.");
  p();
  const wordForm = Object.values(forms).find((f) => String(f).startsWith("word "));
  p("One credit is weaker than the others and is disclosed as such. The dependency-type column reaches the");
  p(`sheet through ${one(wordForm)} alone: the marked paper carries that word on every populated row`)
  p("and the unmarked paper carries it nowhere, but the contiguous two-word value does not appear in the");
  p("sheet text at all - the extraction merges neighbouring cells (\"CompletedActive\", \"DependentA\") and");
  p("the first word of the cell falls across the bidi reorder, so no value token can be matched for it.");
  p("The rule was written against this run's own PDFs and negative-controlled before the run counted");
  p("anything: a value the control already carries cannot be credited, a column with neither value nor word");
  p("still fails, and a word two columns share is refused, so one sheet placement cannot stand in for two");
  p("columns (7 assertions, 4 of them negatives).");
  p();
  p(`The per-cell diagnostic beside that credit samples the first populated cell of every print-only column`);
  p(`and says how many of its cells were empty: ${code(typeEvidence.diagCount)} columns, of which`)
  p(`${code(typeEvidence.filled)} carry codepoints and ${code(typeEvidence.allEmpty.join(", ") || "none")}`);
  p("is empty throughout - the one column that genuinely holds no values. An earlier run sampled the grid's");
  p("empty first row and recorded nothing usable; the witnessed code does not, so the note is evidence here");
  p("and not a gap.");
  p();
  if (typeEvidence.disagree) {
    p("Where this record disagrees with itself it is disclosed, not explained. The value token the run");
    p(`searched for the dependency-type column is ${code(typeEvidence.tokenText)} (codepoints`)
    p(`${typeEvidence.tokenHex}), while the cell it sampled from that same column in the same in-page`)
    p(`evaluation reads ${code(typeEvidence.cellText)} (codepoints ${typeEvidence.cellHex}) - one codepoint`)
    p(`apart. The sampled cell is row ${code(typeEvidence.sampledRow)}, one of the`)
    p(`${code(Number(typeEvidence.sampledOf) - Number(typeEvidence.sampledEmpty))} cells of that column that`)
    p(`carry text out of ${code(typeEvidence.sampledOf)}. The artifact does not establish the mechanism, and`)
    p("nothing in this summary or in the register row depends on it, because neither spelling could have");
    p("been matched on paper whatever the DOM held. That is measured, not argued: the leading word of the");
    p(`value, ${code(typeEvidence.head)}, appears ${code(typeEvidence.headAll)} time(s) across all`)
    p(`${code(typeEvidence.allSheets)} sheets of the ${code(typeEvidence.docs)} documents this run printed`)
    p(`(${code(typeEvidence.markedCell)} on the marked All Columns sheets, ${code(typeEvidence.controlCell)} on`)
    p("the unmarked control), while the column's own word sits on the marked sheets");
    p(`${code(typeEvidence.markedWord)} time(s) and on the control ${code(typeEvidence.controlWord)}. The word`)
    p("credit is therefore the only form the paper can carry for that column, and it is the weaker of the two");
    p("forms, which is why the counts are kept apart above.");
  } else {
    p(`The dependency-type column's recorded token and its sampled cell agree on this run's page`)
    p(`(${code(typeEvidence.cellText)}), and neither spelling is matchable on the sheets`)
    p(`(${code(typeEvidence.headAll)} occurrence(s) of ${code(typeEvidence.head)} across`)
    p(`${code(typeEvidence.allSheets)} sheets), which is why the column is credited by its word`)
    p(`${code(typeEvidence.word)} - present ${code(typeEvidence.markedWord)} time(s) on the marked sheets and`)
    p(`${code(typeEvidence.controlWord)} on the unmarked control.`);
  }
  p();

  p("## The Timescale window bounds the printed timescale and never the rows (S19)");
  p();
  p(`The windowed print twin carries ${code(s19?.rows)} rows with`)
  p(`${code(s19?.differing)} of them at different geometry from the screen twin, so the window`)
  p(`narrowed the scale rather than re-laying-out the table. The printed layer is a sheet object: it`)
  p(`computes to ${code(twin.printedLayerDisplay)} under print media and`)
  p(`${code(twin.screenLayerDisplay)} on screen, with the toolbar that hosts it`)
  p(`${code(twin.printedToolbarDisplay)} on the paper.`);
  p();
}

// The numbers above were taken on one commit; the document is read beside another. Compute the distance
// instead of asserting it, so a summary can never be carried across a product change unnoticed.
{
  const tested = String(art.testedCodeSha || "");
  const tip = git("rev-parse HEAD");
  p("## Code under witness");
  p();
  if (!/^[0-9a-f]{7,40}$/.test(tested) || !tip) {
    p(`The artifact names \`${tested || "no commit"}\` and the checkout could not report its own tip, so the`);
    p("distance between the witnessed code and this document is unknown.");
  } else if (tested === tip) {
    p(`The witnessed build and this checkout are the same commit: \`${tip}\`.`);
  } else {
    const ancestor = git(`merge-base --is-ancestor ${tested} HEAD`) !== null;
    const changed = (git(`diff --name-only ${tested} HEAD`) || "").split("\n").filter(Boolean);
    p(`The run tested \`${tested}\`; this document is committed on \`${tip}\`, which`);
    p(`${ancestor ? "descends from it" : "does NOT descend from it - the ancestry claim cannot be made"}.`);
    p(`Files that differ between the witnessed commit and this one (${changed.length}):${changed.length ? "" : " none"}`);
    for (const name of changed) p(`- \`${name}\``);
  }
  p();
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
if (isOptionsContract) {
  p("Nothing here shows a printer being chosen, a paper size coming from a driver, or a print dialogue");
  p("opening: the sheets are the ones `Page.printToPDF` renders for Chrome's print pipeline, and the");
  p("glyphs are recovered through `apps/web/e2e/pdf-text.mjs`, where a stream that cannot be inflated is");
  p("reported rather than counted as empty - an absence below is a measurement, not a decode failure.");
  p("");
  p("Two credits are narrower than the headline count and are recorded as such. A column credited through");
  p("its own word rather than its full value shows the sheet carries that word, not that the whole cell");
  p("string survived layout; the value/word counts are kept apart in the artifact for that reason. And the");
  if (typeEvidence.disagree) {
    p("same artifact holds two spellings of that column's value - the token the run searched");
    p(`(${code(typeEvidence.tokenText)}, codepoints ${typeEvidence.tokenHex}) and the cell the diagnostic`)
    p(`sampled (${code(typeEvidence.cellText)}, codepoints ${typeEvidence.cellHex}) - which differ by one`)
    p("codepoint. The cause is not established here and is not papered over: the discrepancy is recorded, it");
    p("reached the artifact through the run's own in-page read, and the register's follow-up note carries the");
    p("later reading of that column's cells. No judgement depends on it, because the value form was")
    p("unmatchable on paper in either spelling - the leading word of the sampled value sits");
    p(`${code(typeEvidence.headAll)} time(s) across all ${code(typeEvidence.allSheets)} sheets of the`)
    p(`${code(typeEvidence.docs)} printed documents, while the credited word ${code(typeEvidence.word)} is on`)
    p(`the marked sheets ${code(typeEvidence.markedWord)} time(s) and on the unmarked control`)
    p(`${code(typeEvidence.controlWord)}. The word credit is the only claim the sheets can carry for that`)
    p("column, and it is the mark's own effect: the unmarked print holds it nowhere.");
  } else {
    p(`recorded token for the dependency-type column agrees with the cell the diagnostic sampled`)
    p(`(${code(typeEvidence.cellText)}), and the column is still credited by its word`)
    p(`${code(typeEvidence.word)} because no value form of it is matchable on paper`)
    p(`(${code(typeEvidence.headAll)} occurrence(s) of ${code(typeEvidence.head)} across`)
    p(`${code(typeEvidence.allSheets)} sheets; the word appears ${code(typeEvidence.markedWord)} time(s) on the`)
    p(`marked sheets and ${code(typeEvidence.controlWord)} on the unmarked control).`);
  }
  p("");
  p("Register row 93 (File > Print Setup, `pages.txt:5320-5325`) keeps its printer-selection half open:");
  p("CUBI has no surface for choosing a device or its driver defaults, so that row is not closed here and");
  p("`MATCH` would overstate what the Options tab can witness.");
  p("");
} else if (isBandContract) {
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
