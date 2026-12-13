// Generate CB-28's WBS milestone row-name evidence summary.md straight from the witness contract, so every
// number in the committed document is one the harness wrote (same discipline as
// chart-box-v26-evidence-summary.mjs).
// Args: <contract.json> <frames-dir> <out.md> [pre-fix reproduction log]
// The optional fourth file is the focused reload reproduction as its own console log. It is quoted, never
// scored: the account of the defect this unit fixed has to be traceable to a run, and a document that
// restates numbers by hand is not.
// It refuses to render a run that was not clean: a failed scenario, a failed check, an exception, a console
// error, an API failure, a missing commit, or a bundle served differently from this checkout's build.
import fs from "node:fs";
import path from "node:path";

const [contractPath, framesDir, outPath, prefixPath] = process.argv.slice(2);
if (!contractPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/wbs-milestone-row-names-v26-evidence-summary.mjs <contract.json> <frames dir> <out.md> [prefix-run.log]");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(contractPath, "utf8"));
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const listOf = (list) => (Array.isArray(list) ? (list.length ? list.map((item) => `\`${item}\``).join(", ") : "none") : String(list ?? "not recorded"));

const blows = [];
if (art.contract !== "cubi-wbs-milestone-row-names.v1") blows.push(`contract is "${art.contract}"`);
if (art.failed) blows.push(`${art.failed} failed check(s)`);
if (art.scenarioFail) blows.push(`${art.scenarioFail} failed scenario(s)`);
if (art.passed !== len(art.checks)) blows.push(`passed ${art.passed} but ${len(art.checks)} check records`);
for (const key of ["exceptions", "consoleErrors", "apiFailures"]) {
  if (!Array.isArray(art[key])) blows.push(`${key} is not an array`);
  else if (art[key].length) blows.push(`${key} ${art[key].length}`);
}
if (!/^[0-9a-f]{7,40}$/.test(String(art.testedCodeSha || ""))) blows.push(`testedCodeSha "${art.testedCodeSha}" is not a commit`);
if (!String(art.gitHead || "").startsWith(String(art.testedCodeSha || ""))) blows.push(`gitHead ${art.gitHead} does not contain the tested code ${art.testedCodeSha}`);
if (!/^\d{4}-\d{2}-\d{2}T/.test(String(art.capturedAt || ""))) blows.push(`capturedAt "${art.capturedAt}" is not an ISO timestamp`);
const servedMismatch = (Array.isArray(art.bundle?.served) ? art.bundle.served : []).filter((entry) => entry && entry.matchesDisk === false);
if (servedMismatch.length) blows.push(`${servedMismatch.length} bundle(s) served differently from this checkout's build`);
if (blows.length) {
  console.error(`ABORT: this run is not a clean witness: ${blows.join("; ")}`);
  console.error("The summary documents a passing witness; fix the run, do not soften the document.");
  process.exit(1);
}

const scenarios = art.scenarios || [];
const checks = art.checks || [];
const byId = Object.fromEntries(scenarios.map((entry) => [entry.id, entry]));
const checksOf = (id) => checks.filter((entry) => entry.id.startsWith(`${id.toLowerCase()}-`));
const framesOnDisk = fs.readdirSync(framesDir).filter((name) => name.endsWith(".png")).sort();
const reported = (art.screenshots || []).map((name) => path.basename(String(name))).filter(Boolean);
const missing = reported.filter((name) => !framesOnDisk.includes(name));
const extra = framesOnDisk.filter((name) => !reported.includes(name));
if (missing.length) console.error(`WARNING: the contract lists frames the directory lacks: ${missing.join(", ")}`);
if (extra.length) console.error(`NOTE: frames on disk that the contract does not list: ${extra.join(", ")}`);

// Read the reproduction the unit was opened on, if a log is supplied. Only collapse lines are taken, and
// they are printed as the file wrote them.
let prefix = null;
if (prefixPath) {
  const raw = fs.readFileSync(prefixPath, "utf8");
  const rounds = [...raw.matchAll(/^round (\d+): server=(\[.*?\]) dom=(\[.*?\])$/gm)].map((m) => ({
    round: Number(m[1]),
    server: m[2],
    dom: m[3],
  }));
  const collapsed = [...raw.matchAll(/^round (\d+): .*distinctDomIds=(\d+) of (\d+) collapsed=(true|false)$/gm)].map((m) => ({
    round: Number(m[1]), distinct: Number(m[2]), rows: Number(m[3]), collapsed: m[4] === "true",
  }));
  prefix = rounds.length || collapsed.length ? { file: path.basename(prefixPath), rounds, collapsed } : null;
  if (!prefix) console.error(`WARNING: ${prefixPath} holds no "round N: … collapsed=" lines, so the pre-fix section will point at the fix log instead`);
}
if (prefix && prefix.rounds.length !== prefix.collapsed.length) {
  console.error(`NOTE: the reproduction log pairs ${prefix.rounds.length} grid lines with ${prefix.collapsed.length} verdict lines`);
}

const bundleFiles = Array.isArray(art.bundle?.files) ? art.bundle.files : [];
const servedList = Array.isArray(art.bundle?.served) ? art.bundle.served : [];
const digestOf = (name) => bundleFiles.find((entry) => entry.name === name)?.sha256 ?? "";
const writeRows = Array.isArray(art.writes) ? art.writes : [];
const reloadRounds = Array.isArray(art.reloadRounds) ? art.reloadRounds : [];
const S1 = byId.S1?.details || {};
const S2 = byId.S2?.details || {};
const S3 = byId.S3?.details || {};
const S4 = byId.S4?.details || {};
const S6 = byId.S6?.details || {};
const S7 = byId.S7?.details || {};
const s7wanted = (checks.find((entry) => entry.id === "s7-server-per-row")?.detail || {}).wanted || [];
const S8 = byId.S8?.details || {};
const seedRows = Array.isArray(art.seed?.grid?.rows) ? art.seed?.grid?.rows : [];
const cleanup = art.cleanup || {};

const lines = [];
const p = (text = "") => lines.push(text);

p(`# CB-28: the WBS milestone editor names every control for its row (\`wbs-milestone-row-names-v26\`)`);
p();
p(`Line 5, unit CB-28. Harness \`apps/web/e2e/wbs-milestone-row-names-v26.mjs\` (contract \`${art.contract}\`).`);
p(`Help v26, \`docs/reference/help/engineering-v26/pages.txt\`: the WBS milestone procedure at :7109 lists the`);
p(`steps - "Select the WBS element to which you want to assign weighted milestones, then click the Earned`);
p(`Value tab" (:7121-7122), "Click the WBS Milestones tab" (:7125), "Click Add, then type a name … in the WBS`);
p(`Milestone column" (:7126-7127), "Click the corresponding field in the Weight column, then type a number"`);
p(`(:7128-7129) and "Mark the checkbox in the Completed column when each milestone is complete" (:7130); the`);
p(`technique's own section (:7014-7019) says the user may "define as many milestones as you need and assign a`);
p(`level of significance or weight to each of them" (:7017-7018). One milestone is therefore one row with its`);
p(`own three fields and its own checkbox.`);
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\` and finished \`${art.finishedAt}\`.`);
p(`Result **${art.passed} pass / ${art.failed} fail** over ${len(checks)} checks in ${scenarios.length} scenarios`);
p(`(${art.scenarioPass} pass / ${art.scenarioFail} fail), with \`exceptions ${len(art.exceptions)}\`,`);
p(`\`consoleErrors ${len(art.consoleErrors)}\`, \`apiFailures ${len(art.apiFailures)}\`.`);
p(`Project \`${art.project}\`, WBS node \`${art.wbsNode}\`.`);
p();
p(`The node was seeded through the editor itself: ${len(writeRows)} non-GET request(s) in the run's own ledger,`);
p(`the first of them the seed write ${one(art.seed?.posted?.[0]?.method)} ${one(art.seed?.posted?.[0]?.url)} posting`);
p(`${listOf(art.seed?.posted?.[0]?.postedIds)}, and the grid it left was ${JSON.stringify((seedRows || []).map((row) => [row.id, row.name, row.weight]))}.`);
p(`Before the seed the node held ${JSON.stringify((art.startState?.stored || []).map((item) => [item.id, item.name, item.weight]))}.`);
p();
p("## Scenarios");
p();
p(`| id | claim | status | checks | time |`);
p(`| --- | --- | --- | --- | --- |`);
for (const entry of scenarios) {
  p(`| ${entry.id} | ${one(entry.name)} | ${entry.status} | ${checksOf(entry.id).length} | ${entry.durationMs} ms |`);
}
p();
p("## Every check, with the numbers it read");
p();
p(`| check | claim | result |`);
p(`| --- | --- | --- |`);
for (const entry of checks) p(`| ${entry.id} | ${one(entry.name)} | ${entry.ok ? "pass" : "FAIL"} |`);
p();
const detailOf = (id) => (checks.find((entry) => entry.id === id) || {}).detail || {};
const distinct = (list) => new Set(list || []).size;
const s1identity = detailOf("s1-form-identity");
const s1roles = detailOf("s1-role-fields");
const s6refusal = detailOf("s6-no-refusal");

p("## The field names on the live form (S1)");
p();
p(`The milestone form on \`${one(s1identity.forNode)}\` (revision ${s1identity.revision ?? "not recorded"}) held ${len(S1.rows)} row(s)`);
p(`and ${len(S1.names)} named controls, ${distinct(S1.names)} of them distinct. The names as the page wrote them:`);
p();
p(`\`${one((S1.names || []).join(", "))}\``);
p();
p(`| row | token | ordinal | Milestone ID | Name | Weight | Completed |`);
p(`| --- | --- | --- | --- | --- | --- | --- |`);
for (const row of S1.rows || []) p(`| ${row.n} | ${row.token} | ${row.ordinal} | ${row.id} | ${one(row.name)} | ${row.weight} | ${row.completed} |`);
p();
p(`Selected by role rather than by name, the same four fields read ${listOf(s1roles.roleFields)} - which is what the`);
p(`editor's own readers use, so nothing in the shipped path depends on the \`name\` attribute at all.`);
p(`The panel printed Total Weight ${S1.total} and the roll-up "${one(S1.rollup)}".`);
p();
p("## Add and Remove (S3, S4)");
p();
p(`Add appended row ${len(S3.rows || [])} with token ${S3.rows?.[S3.rows.length - 1]?.token ?? "not recorded"} arriving empty`);
p(`(\`id=""\`, \`name=""\`, weight \`${S3.rows?.[S3.rows.length - 1]?.weight ?? "not recorded"}\`) while the typed rows kept`);
p(`${JSON.stringify((S3.rows || []).slice(0, -1).map((row) => [row.id, row.name, row.weight]))}; its four controls were`);
p(`named with a token no live row used. Remove took the first row out and the ordinals read`);
p(`${listOf(S4.ordinals)} over tokens ${listOf(S4.tokens)}, so a later Add cannot inherit a freed name;`);
p(`the form still held ${len(S4.names)} names with ${distinct(S4.names)} distinct.`);
p();
p("## The reload, three rounds (S5)");
p();
p(`Each round is a real document reload followed by re-entering the project and reopening this node's`);
p(`milestone tab, so the rows are re-rendered from the server exactly the way a returning user sees them:`);
p();
p(`| round | rows | distinct IDs | matches the record | names unique | re-entered through the project card |`);
p(`| --- | --- | --- | --- | --- | --- |`);
for (const round of reloadRounds) {
  p(`| ${round.round} | ${round.rowCount} | ${round.distinctDomIds} | ${round.matchesRecord} | ${round.namesUnique} | ${round.reentered?.usedProjectCard ?? "not recorded"} |`);
}
p();
p(`The grid after each reload held ${JSON.stringify(reloadRounds.map((round) => round.dom.map((row) => [row.id, row.name, row.weight])))},`);
p(`against the server's ${JSON.stringify(reloadRounds[0]?.server?.map((item) => [item.id, item.name, item.weight]) ?? [])}.`);
p(`Collapsed rounds: ${len(reloadRounds.filter((round) => round.rowCount > 1 && round.distinctDomIds !== round.rowCount))} of ${len(reloadRounds)}.`);
p(`The unsaved text the earlier scenario typed ("Edited first only") came back in ${reloadRounds.filter((round) => (round.dom || []).some((row) => /Edited first only/.test(row.name ?? ""))).length} of ${len(reloadRounds)} rounds -`);
p(`a reload shows the stored list, not the draft the user left.`);
p();
p("## Save straight after a reload (S6) and per-row edits (S7)");
p();
p(`S6 pressed Save once on the reloaded grid: ${len(S6.posted || [])} write(s), ids`);
p(`${listOf((S6.after || []).map((item) => item.id))} - one record per row. The editor's own error field read`);
p(`"${one(s6refusal.error)}" with ${len(s6refusal.failures)} refused request(s) in that scenario, so no duplicate-ID`);
p(`refusal had to stand between the grid and the write. What the rows showed`);
p(`before the save was ${JSON.stringify((S6.before || []).map((item) => [item.id, item.name, item.weight]))} and the`);
p(`route afterwards holds ${JSON.stringify((S6.after || []).map((item) => [item.id, item.name, item.weight]))}.`);
p();
p(`S7 typed a different value into each row, in each of the three text fields, and toggled Completed both ways:`);
p();
p(`| row | typed ID | typed Name | typed Weight | Completed | tries over that row's three text cells |`);
p(`| --- | --- | --- | --- | --- | --- |`);
for (let index = 0; index < len(S7.typed); index += 1) {
  const cells = (S7.typedCells || []).slice(index * 3, index * 3 + 3);
  const wanted = s7wanted[index] || {};
  p(`| ${index + 1} | ${one(wanted.id)} | ${one(wanted.name)} | ${wanted.weight} | ${wanted.completed} | ${cells.map((cell) => cell.attempt ?? "?").join(" / ") || "not recorded"} |`);
}
p();
p(`Those are the values the harness typed; the last column is how many typed tries each of the row's three`);
p(`text cells needed before the live row carried the value, and a cell that never took is an error the run`);
p(`throws rather than a row it reports. The grid held ${JSON.stringify((S7.typed || []).map((row) => [row.id, row.name, row.weight, row.completed]))}`);
p(`and after the single write in S7's ledger the route returned`);
p(`${JSON.stringify((S7.record || []).map((item) => [item.id, item.name, item.weight, item.completed]))}. Every cell was`);
p(`read back from its own row before the next one was touched, which is how this run separates a lost edit from`);
p(`a lost claim.`);
p();
p("## Persian (S8)");
p();
p(`With \`document.documentElement.dir === "${one(S8.dir)}"\` the same editor listed`);
p(`${JSON.stringify((S8.rows || []).map((row) => [row.id, row.name, row.weight]))} over tokens`);
p(`${listOf((S8.rows || []).map((row) => row.token))} - per-row identity does not depend on writing direction.`);
p();
p("## How the defect was measured before the fix");
p();
if (prefix) {
  p(`Quoted from the focused reload reproduction logged in \`${prefix.file}\` (that run is the reason this unit`);
  p(`exists; it is not scored by this contract, and it ran against the pre-fix served build):`);
  p();
  p(`| round | distinct IDs of rows | collapsed |`);
  p(`| --- | --- | --- |`);
  for (const entry of prefix.collapsed) p(`| ${entry.round} | ${entry.distinct} of ${entry.rows} | ${entry.collapsed} |`);
  p();
  for (const entry of prefix.rounds) p(`- round ${entry.round}: server ${entry.server}`);
  for (const entry of prefix.rounds) p(`- round ${entry.round}: dom ${entry.dom}`);
  p();
  p(`The mechanism is the one CB-22's fix log records for the Chart Box dialog: a browser putting a form back`);
  p(`after a document reload matches fields by \`name\` alone, so controls that share one name come back holding`);
  p(`one remembered value. \`docs/audit/fix-log-commandbar.md\` section CB-28 carries the same figures with the`);
  p(`code references.`);
} else {
  p(`The pre-fix reproduction is recorded in \`docs/audit/fix-log-commandbar.md\`, section CB-28: on the served`);
  p(`pre-fix build a node holding two distinct milestones re-rendered after a document reload as two rows`);
  p(`carrying the same values, in three reload rounds out of three. It is quoted there rather than re-scored`);
  p(`here, because this contract's \`testedCodeSha\` already contains the fix - re-running the collapse against`);
  p(`this build would measure the remedy, not the defect. Pass that run's log as the fourth argument of this`);
  p(`tool to render the numbers as a table instead.`);
}
p();
p("## The write ledger");
p();
p(`Every non-GET request the page issued, in order, with the milestone ids its own body carried:`);
p();
p(`| scenario | method | route | posted ids |`);
p(`| --- | --- | --- | --- |`);
for (const entry of writeRows) p(`| ${one(entry.scenario)} | ${one(entry.method)} | ${one(entry.url)} | ${listOf(entry.postedIds)} |`);
p();
p(`${writeRows.filter((entry) => /milestones$/.test(entry.url ?? "")).length} of them went to the milestone route.`);
p(`Nothing in this run was refused: \`apiFailures ${len(art.apiFailures)}\`.`);
p();
p("## Bundle provenance");
p();
p(`Fingerprint \`${art.bundle?.fingerprint}\` over ${bundleFiles.length} built bundles; each was hashed on disk and`);
p(`again as the preview served it, and ${servedMismatch.length} came back different.`);
p();
p(`| bundle | bytes | sha256 (disk) | served identical |`);
p(`| --- | --- | --- | --- |`);
for (const entry of servedList) {
  p(`| ${entry.name} | ${(bundleFiles.find((f) => f.name === entry.name) || {}).bytes} | ${digestOf(entry.name).slice(0, 16)} | ${entry.matchesDisk} |`);
}
p();
p("## What the run leaves behind");
p();
p(`The witness edits the demo project's own milestone list through the product and restores it through the same`);
p(`editor: \`${art.wbsNode}\` now holds ${JSON.stringify((cleanup.restoredTo || []).map((item) => [item.id, item.name, item.weight, item.completed]))}`);
p(`(the restore write posted ids ${listOf(cleanup.wanted)}). Before the run the node held`);
p(`${JSON.stringify((art.startState?.stored || []).map((item) => [item.id, item.name, item.weight]))}. Those two probe rows are`);
p(`left in place on purpose: they are the state the reproduction of this defect ran against, and the next`);
p(`WBS-002 pass reads them back rather than rewriting them.`);
p();
p("## What this evidence does not claim");
p();
p("Help puts the milestone table on the Earned Value tab of the WBS element (pages.txt:7121-7125: select the");
p("element, then the Earned Value tab, then choose WBS Milestones Percent Complete, then click the WBS");
p("Milestones tab). CUBI renders it as a");
p("'Milestones' tab on the same node details surface, and that placement is documented as a divergence in");
p("`docs/audit/fix-log-commandbar.md`, not claimed as parity by this witness. This run scores the milestone");
p("rows only: it does not re-verify the technique selection, the percent-complete arithmetic across the whole");
p("WBS roll-up, or the four status types - those are WBS-002's rows, re-measured on this same head as");
p("`docs/workspace/evidence/wbs-002-status-milestones-2026-12-13/contract.json`.");

fs.writeFileSync(outPath, `${lines.join("\n")}\n`);
console.log(`wrote ${outPath}: ${scenarios.length} scenarios, ${checks.length} checks, ${len(writeRows)} writes, ${reported.length} frames, ${len(art.apiFailures)} api failures, prefix=${prefix ? "quoted" : "pointing at the fix log"}`);
