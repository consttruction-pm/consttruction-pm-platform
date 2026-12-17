// Generate the CB-34 currencies-rail evidence summary.md straight from the witness artifact, so every number
// in the committed document is one the harness wrote (same discipline as
// shortcut-search-v26-evidence-summary.mjs and page-setup-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// Contract cubi-admin-currencies-rail-v26.v2. The file refuses to render a run that was not clean: a failed or
// missing scenario, an exception, a console error, an API failure, a frame the directory lacks, or an artifact
// whose gitHead and testedCodeSha disagree. It also re-derives the two claims the unit is built on rather than
// repeating them: the server row list must equal the row list the rail table rendered, and no node, button or
// write may carry the retired id anywhere in the artifact.
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/admin-currencies-rail-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}

const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const len = (list) => (Array.isArray(list) ? list.length : 0);
const fail = (msg) => { console.error(`REFUSED: ${msg}`); process.exit(1); };
const RETIRED = "enterprise.currencies";
const KEEP = "admin.currencies";
const PROJECT_WRITE = /\/activities|\/global-change|\/layout-revisions|\/dissolve|\/workbook/;

if (art.contract !== "cubi-admin-currencies-rail-v26.v2") fail(`unexpected contract ${art.contract}`);
if (!Array.isArray(art.scenarios) || art.scenarios.length !== 6) fail(`scenarios must be an array of 6, got ${JSON.stringify(art.scenarios?.length)}`);
if (art.passed !== 6 || art.failed !== 0) fail(`passed=${art.passed} failed=${art.failed}`);
for (const s of art.scenarios) if (s.status !== "pass") fail(`scenario ${s.id} is ${s.status}: ${s.error ?? ""}`);
if (len(art.exceptions) || len(art.consoleErrors) || len(art.apiFailures)) {
  fail(`unclean run: exceptions=${len(art.exceptions)} consoleErrors=${len(art.consoleErrors)} apiFailures=${len(art.apiFailures)}`);
}
if (!art.gitHead || art.gitHead !== art.testedCodeSha) fail(`gitHead ${art.gitHead} != testedCodeSha ${art.testedCodeSha}`);
if (len(art.screenshots) < 4) fail(`only ${len(art.screenshots)} frames listed for a 6-scenario run`);
if (!art.screenshots.some((f) => String(f).startsWith("02-"))) fail("the rail click-through frame is not in the artifact");
const missing = art.screenshots.map((f) => path.basename(String(f))).filter((f) => !fs.existsSync(path.join(framesDir, f)));
if (missing.length) fail(`frames absent from ${framesDir}: ${missing.join(", ")}`);

const byId = Object.fromEntries(art.scenarios.map((s) => [s.id, s]));
for (const id of ["01", "02", "03", "04", "05", "06"]) if (!byId[id]) fail(`scenario ${id} is absent from the artifact`);

// The claims this unit exists for, re-derived from the artifact fields.
const one = byId["01"];
if (one.currenciesRow?.id !== KEEP) fail(`scenario 01 kept row is ${one.currenciesRow?.id}, not ${KEEP}`);
if (one.currenciesRow?.disabled !== false) fail("scenario 01 kept row is disabled");
if (one.retiredNodes !== 0) fail(`scenario 01 found ${one.retiredNodes} nodes carrying the retired id`);
if (one.denialNodes !== 0) fail(`scenario 01 found ${one.denialNodes} surviving denial strings`);
const two = byId["02"];
if (two.adminTab !== "currencies") fail(`scenario 02 tab is ${two.adminTab}`);
if (!Array.isArray(two.rows) || two.rows.length < 1) fail("scenario 02 rendered no currency rows");
if (!(two.clickAttempts >= 1 && two.clickAttempts <= 2)) fail(`scenario 02 press count is ${two.clickAttempts}`);
// The press is only evidence if the row owned the point it was pressed at and the document saw the
// click land on it. Both are re-derived from the harness' own fields rather than assumed.
const geo = two.rowGeometry ?? {};
if (geo.ownsPoint !== true) fail(`scenario 02 pressed a row that does not own its press point: ${JSON.stringify(geo)}`);
if (!geo.rect || !geo.viewport || !(geo.rect.y >= 0 && geo.rect.y + geo.rect.h <= geo.viewport.h)) {
  fail(`scenario 02 press point is outside the viewport: ${JSON.stringify(geo)}`);
}
const presses = Array.isArray(two.pressClicks) ? two.pressClicks : [];
if (!presses.some((click) => click?.trusted && click?.onRow === KEEP)) {
  fail(`no trusted click on ${KEEP} was recorded by the page sensor: ${JSON.stringify(presses)}`);
}
const trustedOnRow = presses.filter((click) => click?.trusted && click?.onRow === KEEP).length;
const three = byId["03"];
if (three.endpointStatus !== 200) fail(`scenario 03 endpoint status ${three.endpointStatus}`);
if (JSON.stringify(three.serverRows) !== JSON.stringify(three.domRows)) {
  fail(`scenario 03 server ${JSON.stringify(three.serverRows)} != rail table ${JSON.stringify(three.domRows)}`);
}
if (three.serverBase !== two.baseRow) fail(`scenario 03 base ${three.serverBase} != rail base ${two.baseRow}`);
const four = byId["04"];
if (four.afterButtonIds?.includes(RETIRED)) fail("scenario 04 rendered the stale id after the reload");
if (four.afterCurrencies?.length !== 1 || four.afterCurrencies?.[0]?.id !== KEEP) {
  fail(`scenario 04's post-reload Currencies census is ${JSON.stringify(four.afterCurrencies)}, not exactly one enabled ${KEEP} row`);
}
if (!(four.preferenceWrittenByUi >= 1)) fail(`scenario 04 seeded through the UI on ${four.preferenceWrittenByUi} preference keys`);
// The preference has to be the product's own document, reached through the rail's Customize button
// from the family's rail scroll - not a key the witness invented.
if (four.railMenuAnchor?.found !== true) fail(`scenario 04 never reached the rail Customize button: ${JSON.stringify(four.railMenuAnchor)}`);
// A reload re-opens the project, so the reload is not silent; what must be silent is the preference
// degradation itself. Both classes are re-derived here rather than trusted from the harness counter.
const reloadWrites = Array.isArray(four.reloadWrites) ? four.reloadWrites : [];
const preferenceReloadWrites = reloadWrites.filter((w) => /toolbar|preference|customization|workspace-config/i.test(String(w.url)));
const projectReloadWrites = reloadWrites.filter((w) => PROJECT_WRITE.test(String(w.url)));
if (preferenceReloadWrites.length) fail(`the stale preference cost a server call: ${JSON.stringify(preferenceReloadWrites)}`);
if (projectReloadWrites.length) fail(`the stale-preference reload wrote project data: ${JSON.stringify(projectReloadWrites)}`);
if (four.preferenceWrites !== preferenceReloadWrites.length) {
  fail(`scenario 04 counted ${four.preferenceWrites} preference writes, the artifact re-derives ${preferenceReloadWrites.length}`);
}
const five = byId["05"];
if (five.label !== "ارزها") fail(`scenario 05 fa label is ${JSON.stringify(five.label)}`);
if (five.retiredNodes !== 0) fail(`scenario 05 found ${five.retiredNodes} retired-id nodes in fa`);
// The fa half of the unit is a direction claim as much as a label claim, so the fields that carry it are
// load-bearing here: an artifact that stopped measuring them must be refused rather than printed as "—".
if (five.disabled !== false) fail(`scenario 05 the fa row is disabled (${five.disabled}) while the dictionary is served`);
if (five.direction !== "rtl") fail(`scenario 05 document dir is ${JSON.stringify(five.direction)}, not rtl`);
if (five.railDirection !== "rtl") fail(`scenario 05 the fa rail computes ${JSON.stringify(five.railDirection)}, not rtl`);
if (!Number.isFinite(Number(five.overflow)) || Number(five.overflow) > 0) {
  fail(`scenario 05 fa rail overflow is ${JSON.stringify(five.overflow)}px`);
}
const six = byId["06"];
const writes = art.interactionWrites ?? [];
// Derived here rather than copied from scenario 06's own counters, so a harness that stopped classifying its
// writes cannot certify itself: the renderer applies the same patterns to the raw request list.
const projectWrites = writes.filter((w) => PROJECT_WRITE.test(w.url));
const dictionaryWrites = writes.filter((w) => /\/administration\/currencies/.test(w.url));
if (projectWrites.length) fail(`a project-data write was recorded: ${JSON.stringify(projectWrites)}`);
if (dictionaryWrites.length) fail(`the currency dictionary was written by the witness: ${JSON.stringify(dictionaryWrites)}`);
if (six.writeCount !== writes.length) fail(`scenario 06 counted ${six.writeCount} writes, the artifact lists ${writes.length}`);
// The retired id may appear in the artifact only where the artifact records the *stored* document the witness
// poisoned: the id scenario 04 planted, and the server echoing that same document back after the reload.
// Everywhere the artifact records what a surface rendered, it must be absent. A bare occurrence count was the
// wrong rule - it would have pushed the harness to stop recording storedIdsAfterLoad, which is the evidence
// that the preference still names the id while the rail ignores it.
if (four.planted !== RETIRED) fail(`scenario 04 planted ${JSON.stringify(four.planted)}, not ${RETIRED}`);
if (!Array.isArray(four.storedIdsAfterLoad) || !four.storedIdsAfterLoad.includes(RETIRED)) {
  fail("the stored preference did not come back naming the retired id, so the reload tested nothing");
}
const withoutStorage = JSON.stringify({
  ...art,
  scenarios: art.scenarios.map((s) => (s.id === "04" ? { ...s, planted: null, storedIdsAfterLoad: null } : s)),
});
if (withoutStorage.includes(RETIRED)) {
  const where = art.scenarios.filter((s) => s.id !== "04" && JSON.stringify(s).includes(RETIRED)).map((s) => s.id);
  fail(`the retired id is recorded outside the planted preference fields${where.length ? ` (scenarios ${where.join(",")})` : ""}`);
}

const cell = (value) => (typeof value === "object" && value !== null ? JSON.stringify(value) : String(value ?? "—"));
const row = (id, extra) => {
  const s = byId[id];
  const keys = extra ?? Object.keys(s).filter((k) => !["id", "name", "status", "at"].includes(k));
  return `| ${id} | ${s.name} | ${keys.map((k) => `\`${k}\` ${cell(s[k])}`).join("<br>")} |`;
};

const frames = art.screenshots.map((f) => {
  const name = path.basename(String(f));
  const file = path.join(framesDir, name);
  return { name, bytes: fs.statSync(file).size, sha: createHash("sha256").update(fs.readFileSync(file)).digest("hex").slice(0, 16) };
});
const shaCount = new Map();
for (const f of frames) shaCount.set(f.sha, (shaCount.get(f.sha) ?? 0) + 1);
const dupes = frames.filter((f) => (shaCount.get(f.sha) ?? 0) > 1).map((f) => f.name);

const lines = [
  "# CB-34 — Administrator rail Currencies row: functional witness",
  "",
  `- Contract: \`${art.contract}\``,
  `- Measured tree: \`gitHead\` = \`testedCodeSha\` = \`${art.gitHead}\`.`,
  `- Captured: ${art.capturedAt}; preview ${art.baseUrl}; scenarios ${art.passed} pass / ${art.failed} fail; exceptions ${len(art.exceptions)}; console errors ${len(art.consoleErrors)}; API failures ${len(art.apiFailures)}.`,
  `- \`evidenceCommitSha\` was ${cell(art.evidenceCommitSha)} at capture time, as it must be: the commit that holds this directory does not exist while the run is being measured.`,
  `- Requests the page issued during the run (${writes.length}), from \`interactionWrites\`:`,
  "",
  ...[...new Set(writes.map((w) => `\`${w.method} ${String(w.url).replace(art.baseUrl, "")}\``))].map((u)  => `  - ${u}`),
  "",
  "## Scenarios, with the fields the harness wrote",
  "",
  "| id | what it scores | measured |",
  "| --- | --- | --- |",
  row("01", ["buttonCount", "currenciesRow", "retiredNodes", "denialNodes"]),
  row("02", ["heading", "adminTab", "rows", "baseRow", "editControls", "clickAttempts", "rowGeometry", "pressClicks", "clickWrites"]),
  row("03", ["endpointStatus", "contractVersion", "serverRows", "domRows", "serverBase"]),
  row("04", ["preferenceKeyShape", "preferenceWrittenByUi", "beforeIds", "afterButtonIds", "afterCurrencies", "storedIdsAfterLoad", "railMenuAnchor", "reloadWrites", "preferenceWrites"]),
  row("05", ["label", "direction", "railDirection", "disabled", "overflow", "buttonCount", "retiredNodes"]),
  row("06", ["writeCount", "writes"]),
  "",
  "## What the numbers settle",
  "",
  `- The rail renders one Currencies row and it is \`${KEEP}\` (enabled, visible, \`retiredNodes\` ${one.retiredNodes}, \`denialNodes\` ${one.denialNodes}); the family keeps ${one.buttonCount} rows.`,
  `- Pressing it selected the \`currencies\` tab of the Administration window over ${two.rows.length} stored rows (${two.rows.join(", ")}), base \`${cell(two.baseRow)}\`, no \`[data-admin-currency-error]\` — ${two.clickAttempts} press(es). The row owned its press point: rect ${JSON.stringify(geo.rect)} inside a ${geo.viewport.w}×${geo.viewport.h} viewport, rail side \`${cell(geo.rail?.side)}\`, scroller ${JSON.stringify(geo.scroller)}, and the page's own click sensor recorded ${trustedOnRow} trusted click(s) landing on \`${KEEP}\` out of ${presses.length} the document saw${two.firstPressStuck ? `; the first press did not take, and the harness recorded why: ${JSON.stringify(two.firstPressStuck)}` : ""}.`,
  `- The same ids came back from \`GET /api/projects/preview-rps-01/administration/currencies\` at status ${three.endpointStatus} with contract \`${cell(three.contractVersion)}\`, in the same order - which is the runtime form of \"the currency dictionary has a server contract\", the claim the removed row made the opposite of.`,
  `- A stored preference that still names \`${RETIRED}\` came back after a reload as ${four.afterButtonIds.length} rows with no trace of it: the document was written by the product through the rail's own Customize button (reached from the family's \`.cp-tool-rail-scroll\`, rail side \`${cell(four.railMenuAnchor?.side)}\`, icon \`${cell(four.railMenuAnchor?.locked)}\`) on ${four.preferenceWrittenByUi} preference key, the retired id was planted in it, and the degradation made ${preferenceReloadWrites.length} toolbar/preference request out of ${reloadWrites.length} the reload issued (project-data writes: ${projectReloadWrites.length}) - localStorage is the only store (apps/web/src/workspace-toolbar-config.ts has no server mirror).`,
  `- fa/RTL rendered the same single enabled row as \"${five.label}\" across ${five.buttonCount} rail rows: \`direction\` \`${five.direction}\` on the document and \`${five.railDirection}\` computed on the family, \`disabled\` ${five.disabled}, \`overflow\` ${five.overflow}px, \`retiredNodes\` ${five.retiredNodes}.`,
  `- The run wrote ${writes.length} request(s) total, ${projectWrites.length} to a project-data path and ${dictionaryWrites.length} to the dictionary itself.`,
  "",
  "## Frames",
  "",
  "| file | bytes | sha256 (first 16) |",
  "| --- | --- | --- |",
  ...frames.map((f) => `| ${f.name} | ${f.bytes} | ${f.sha} |`),
  "",
  dupes.length
    ? `Duplicate-frame disclosure: ${dupes.join(", ")} share a hash, so those pages did not change between captures; the assertions above are read from the DOM, not from the frames.`
    : "No two frames share a hash, so every capture is a distinct page state.",
  "",
  `\`${RETIRED}\` appears in exactly two kinds of field in this artifact, both of them records of the *stored* preference: \`planted\` (the id the witness wrote through the rail's own Customize menu) and \`storedIdsAfterLoad\` (${four.storedIdsAfterLoad.filter((x) => x === RETIRED).length} of ${four.storedIdsAfterLoad.length} ids the product read back). It is in no rendered field - the renderer refuses the artifact if it is - and the retired-node census is ${one.retiredNodes} in en, ${five.retiredNodes} in fa.`,
  "",
];

fs.writeFileSync(outPath, lines.join("\n"), "utf8");
console.log(`wrote ${outPath}`);
console.log(`scenarios ${art.passed}/${art.scenarios.length}, frames ${frames.length}, writes ${writes.length}, retired nodes 01/05 ${one.retiredNodes}/${five.retiredNodes}`);
