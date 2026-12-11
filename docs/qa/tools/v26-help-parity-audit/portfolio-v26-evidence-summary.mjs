// Generate CB-20's Select-a-Portfolio evidence summary.md straight from the witness artifact, so every number
// in the committed document is one the harness wrote (same discipline as reports-flyout-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an API
// failure, a confirm prompt, a frame that did not write, a missing commit, or a bundle served differently from
// this checkout's build.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/portfolio-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const blows = [];
if (art.contract !== "cubi-portfolio-selection.v1") blows.push(`contract is "${art.contract}"`);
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

const lines = [];
const p = (text = "") => lines.push(text);
const S1 = byId.S1 || {};
const model = S1.model || {};
const S2 = byId.S2 || {};
const S4 = byId.S4 || {};
const S5 = byId.S5 || {};
const S6 = byId.S6 || {};
const S7 = byId.S7 || {};
const S8 = byId.S8 || {};

p(`# CB-20: File > Select Project Portfolio (\`Alt-F, L\`) witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit CB-20. Harness \`apps/web/e2e/portfolio-v26.mjs\` (contract \`${art.contract}\`).`);
p(`The scored row is \`ENG-KEY-K013\` in \`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md\`.`);
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\`.`);
p(`Result **${art.passed} pass / ${art.failed} fail** across ${scenarios.length} scenarios, with \`apiFailures ${len(art.apiFailures)},`);
p(`\`consoleErrors ${len(art.consoleErrors)}\`, \`exceptions ${len(art.exceptions)}\`, \`confirmPrompts ${len(art.confirmPrompts)},`);
p(`\`framesMissing ${len(art.framesMissing)}\` and ${servedMismatch.length} bundle(s) served differently from this checkout. The page issued`);
p(`${len(art.apiCalls)} recorded API calls.`);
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
p("## The letter (S1, S3)");
p();
p(`The File menu row this run read off the live model:`);
p();
p(`| field | value |`);
p(`| --- | --- |`);
p(`| access key | \`${one(model.access)}\` |`);
p(`| command | \`${one(model.command)}\` |`);
p(`| shortcut text | ${one(model.shortcut)} |`);
p(`| label | ${one(model.label)} |`);
p(`| rendered | ${model.visible} |`);
p(`| disabled | ${model.disabled} |`);
p();
p(`S3 reaches the same dialog through the real key cascade rather than a click, and the cascade is proved`);
p(`to have read the session: \`GET /api/session/portfolio\` went ${pair(byId.S3?.reads)} calls while the chord`);
p(`was pressed, and the dialog it observed held ${len(byId.S3?.rows)} row(s). Both scenarios assert the raised`);
p(`surface's title is exactly "Select a Portfolio", that a row is present with Help's unfiltered "all" row, that`);
p(`exactly one radio is checked, and that the effect note cites \`Help pages.txt:2853-2862\`; a scenario that`);
p(`saw anything else fails the run, and neither failed.`);
p();
p(`The row model S1 read back for the dialog opened from the menu: ${len(S1.rows)} rows, stored portfolio`);
p(`${JSON.stringify(S1.current)}.`);
p();
p("## The rows are the server's (S2)");
p();
p(`The dialog listed ${len(S2.domRows)} rows. Each one was compared with the catalogue answer and with the`);
p(`readable project register, so a row cannot be a label the page invented:`);
p();
p(`| key | label (dialog) | count (dialog) | count (server) |`);
p(`| --- | --- | --- | --- |`);
for (const row of S2.domRows || []) {
  const server = (S2.serverRows || []).find((item) => item.key === row.key) || {};
  p(`| ${one(row.key)} | ${one(row.label)} | ${row.count} | ${server.count} |`);
}
p();
p(`Readable projects behind those counts: ${S2.readableProjects}. Stored portfolio at that moment: ${JSON.stringify(S2.current)}.`);
p();
p("## Selecting a portfolio narrows the register (S4)");
p();
p(`Chose \`${one(S4.portfolio?.key)}\` (${one(S4.portfolio?.label)}, ${S4.portfolio?.projectCount} projects;`);
p(`picked from the ${one(S4.chosenFrom)}). Writes to the session route went ${pair(S4.writes)}; the Projects`);
p(`window then listed ${S4.registerRows} row(s) and \`/api/projects\` answered ${S4.serverRows}, with no foreign`);
p(`domain among them. Confirm prompts during the switch: ${S4.confirmPrompts}.`);
p();
p("## Opening a portfolio closes the open projects (S5)");
p();
p(`Project \`${one(S5.closedProject)}\` was open (${pair(S5.tabs)} tabs before -> after). Selecting the unfiltered`);
p(`"all" row wrote ${pair(S5.writes)} and the tab strip emptied; the register came back to ${S5.registerRows}`);
p(`row(s) client-side and ${S5.serverRows} from the server. Projects that refused to mount on the way: ${listOf(S5.unopenableProjects)}.`);
p();
p("## Refusals and no-ops (S6, S7, S8)");
p();
p(`- Cancel moved to \`${one(S6.movedTo)}\` and wrote ${pair(S6.writes)}; the stored portfolio stayed`);
p(`  ${JSON.stringify(S6.current)}.`);
p(`- Reload re-read the session (${pair(S7.reads)} GETs) and kept the draft \`${one(S7.draft)}\` while the stored`);
p(`  value stayed ${JSON.stringify(S7.current)}; total writes at that point ${S7.writes}.`);
p(`- OK on the portfolio that was already current wrote ${pair(S8.writes)} and closed nothing`);
p(`  (${pair(S8.tabs)} tabs before -> after); unmountable projects seen then: ${listOf(S8.unopenableProjects)}.`);
p();
p("## Launcher re-entries");
p();
p(`Every time a scenario had to walk the launcher to get back into the shell, with the projects that refused`);
p(`to mount (${len(art.reentryLog)} re-entries recorded):`);
p();
p(`| step | projects that did not mount |`);
p(`| --- | --- |`);
for (const entry of art.reentryLog || []) p(`| ${one(entry.id)} | ${listOf(entry.unopenable)} |`);
p();
p("## Bundle provenance");
p();
p(`Fingerprint \`${art.bundle?.fingerprint}\` over ${bundleFiles.length} built bundles; each was hashed on disk and`);
p(`again as the preview served it.`);
p();
p(`| bundle | bytes | sha256 (disk) | served identical |`);
p(`| --- | --- | --- | --- |`);
for (const entry of servedList) p(`| ${entry.name} | ${(bundleFiles.find((f) => f.name === entry.name) || {}).bytes} | ${digestOf(entry.name).slice(0, 16)} | ${entry.matchesDisk} |`);
p();
p("## What this evidence does not claim");
p();
p("`ENG-KEY-K013` is recorded as BLOCKED. The surface exists and works, so what is owed here is the owner's");
p("decision about the flip path, not a missing dialog: attach this artifact to the row as it stands, or wait");
p("for a full matrix regeneration (which needs the gitignored stage artefacts this run does not carry). Both");
p("options are costed in the register's divergence cell, and the row was not moved by this unit.");
p("Authoring portfolios (`Enterprise > Project Portfolios`) stays Missing by product decision; this witness");
p("covers the selector only. Closing the open projects is browser-local in CUBI - the tab strip empties in the");
p("client, and nothing here claims a server closed a project.");

function pair(value) {
  return Array.isArray(value) ? `${value[0]} -> ${value[1]}` : String(value);
}
function listOf(value) {
  return Array.isArray(value) ? (value.length ? value.map((item) => `\`${item}\``).join(", ") : "none") : String(value ?? "not recorded");
}

fs.writeFileSync(outPath, lines.join("\n") + "\n");
console.log(`wrote ${outPath}: ${scenarios.length} scenarios, ${reported.length} frames, ${len(art.apiCalls)} api calls, ${len(art.apiFailures)} api failures`);
