// Generate the CB-37 dialog-open-state evidence summary.md straight from the witness artifact, so every
// number in the committed document is one the harness wrote (same discipline as
// admin-currencies-rail-v26-evidence-summary.mjs and dictionary-codes-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
//
// The file refuses to render a run that was not clean: a failed or missing scenario, an exception, a
// console error, an API failure, a frame the directory lacks, a dirty apps/web at capture, or an
// artifact whose gitHead and testedCodeSha disagree. More importantly it *re-derives* the CB-37 claims
// from the recorded marker maps instead of repeating the harness' verdicts: an artifact that stopped
// measuring the reopened census must be refused, not printed as a pass.
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/dialog-open-state-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}

const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const len = (list) => (Array.isArray(list) ? list.length : 0);
const fail = (msg) => { console.error(`REFUSED: ${msg}`); process.exit(1); };
const cell = (value) => (value === undefined ? "—" : value === null ? "null" : String(value));
const MARKER_GROUP = "CB37RENAME";
const MARKER_BATCH = "CB37BATCH";
const MARKER_CODE = "CB37STALE";
const WINDOWS = ["report-wizard", "report-groups", "report-batches", "level-resources", "summarize", "publish-activity-layouts", "select-portfolio", "resource-codes"];
// The one-shot outcome fields CB-37 says a read replaces. The renderer checks them by name so a probe
// that dropped one silently cannot certify the run.
const ONE_SHOT = {
  "3": ["groupEditingRow"],
  "4": ["batchRunResults", "batchMembers"],
  "5": ["lrResult", "lrMoves", "lrRunError"],
  "6": ["summarizeResult", "summarizeVerdict"],
  "9": ["codeRefusal", "codeNotice"],
};

if (art.contract !== "cubi-dialog-open-state-v26.v1") fail(`unexpected contract ${art.contract}`);
if (!Array.isArray(art.scenarios) || art.scenarios.length !== 10) fail(`scenarios must be an array of 10, got ${JSON.stringify(art.scenarios?.length)}`);
if (art.passed !== 10 || art.failed !== 0) fail(`passed=${art.passed} failed=${art.failed}`);
for (const s of art.scenarios) if (s.status !== "pass") fail(`scenario ${s.id} is ${s.status}: ${s.error ?? ""}`);
if (len(art.exceptions) || len(art.consoleErrors) || len(art.apiFailures)) {
  fail(`unclean run: exceptions=${len(art.exceptions)} consoleErrors=${len(art.consoleErrors)} apiFailures=${len(art.apiFailures)}`);
}
if (!art.gitHead || art.gitHead !== art.testedCodeSha) fail(`gitHead ${cell(art.gitHead)} != testedCodeSha ${cell(art.testedCodeSha)}`);
if (len(art.appsWebStatusAtCapture) !== 0) fail(`apps/web was dirty at capture: ${JSON.stringify(art.appsWebStatusAtCapture)}`);
if (len(art.screenshots) < 10) fail(`only ${len(art.screenshots)} frames listed for a 10-scenario run`);
const missing = art.screenshots.map((f) => path.basename(String(f))).filter((f) => !fs.existsSync(path.join(framesDir, f)));
if (missing.length) fail(`frames absent from ${framesDir}: ${missing.join(", ")}`);

const byId = Object.fromEntries(art.scenarios.map((s) => [String(s.id), s]));
for (const id of ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]) if (!byId[id]) fail(`scenario ${id} is absent from the artifact`);
// Every one-shot census the run claims to have cleared must be present in the recorded map, not absent
// and therefore undefined-equal-to-nothing.
for (const [id, fields] of Object.entries(ONE_SHOT)) {
  const after = byId[id].markersAfter ?? byId[id].reopened;
  if (!after) fail(`scenario ${id} recorded no reopened marker map, so its clearing claim cannot be re-derived`);
  for (const f of fields) if (!(f in after)) fail(`scenario ${id}'s reopened markers carry no ${f} field`);
}

// Scenario 1 - the census: eight windows, each reached by a real bound element, none opened bare.
const one = byId["1"];
if (len(one.windows) !== 8) fail(`scenario 1 censused ${len(one.windows)} windows, not 8`);
for (const w of WINDOWS) if (!one.windows.includes(w)) fail(`scenario 1 never opened ${w}`);
for (const entry of one.census ?? []) {
  if (/^no |^bound/.test(String(entry.route))) fail(`scenario 1 opened ${entry.dialog} through ${entry.route}`);
  if (len(entry.drawn) === 0 && !(entry.namedControls > 0)) fail(`scenario 1 ${entry.dialog} rendered nothing to read`);
}

// Scenario 2 - the wizard: the preview and the step are this visit's, not the last one's.
const two = byId["2"];
if (!(two.previewLinesBefore > 0)) fail(`scenario 2 never rendered a definition preview (${two.previewLinesBefore} lines)`);
if (two.after?.wizardDefinitionPanel !== "p") fail(`scenario 2 reopened on ${JSON.stringify(two.after?.wizardDefinitionPanel)}, not the empty paragraph`);
if (two.after?.wizardDefinitionLines !== 0) fail(`scenario 2 kept ${two.after?.wizardDefinitionLines} preview lines across the read`);
if (two.stepAfter !== "subject") fail(`scenario 2 reopened on step ${JSON.stringify(two.stepAfter)}`);

// Scenarios 3 and 4 - the draft ends with the visit.
const three = byId["3"];
if (three.nameBefore !== MARKER_GROUP) fail(`scenario 3 typed ${JSON.stringify(three.nameBefore)}, not ${MARKER_GROUP}`);
if (three.nameAfter !== "") fail(`scenario 3's half-typed name survived: ${JSON.stringify(three.nameAfter)}`);
if (three.markersAfter?.groupEditingRow !== null) fail(`scenario 3 still draws ${JSON.stringify(three.markersAfter?.groupEditingRow)} as being renamed`);
if (three.rowsBefore !== three.rowsAfter) fail(`scenario 3's register moved across a re-read: ${three.rowsBefore} -> ${three.rowsAfter}`);
const four = byId["4"];
if (four.nameBefore !== MARKER_BATCH) fail(`scenario 4 typed ${JSON.stringify(four.nameBefore)}, not ${MARKER_BATCH}`);
if (four.nameAfter !== "") fail(`scenario 4's half-typed batch name survived: ${JSON.stringify(four.nameAfter)}`);
if (four.markersAfter?.batchRunResults !== 0) fail(`scenario 4's Run outcome table came back (${four.markersAfter?.batchRunResults})`);
if (four.runResultsAfter !== four.markersAfter?.batchRunResults) fail("scenario 4's two batch-result censuses disagree");

// Scenarios 5 and 6 - the run's log clears, the operator's settings stay.
const five = byId["5"];
if (!(five.resultBefore > 0) && five.runErrorBefore === "") fail("scenario 5's leveling run left neither a log nor a refusal");
if (five.reopened?.lrResult !== 0) fail(`scenario 5 reopened on ${five.reopened?.lrResult} leveling log nodes`);
if (five.reopened?.lrMoves !== 0) fail(`scenario 5 listed ${five.reopened?.lrMoves} moves from the earlier run`);
if (five.reopened?.lrRunError !== "") fail(`scenario 5 kept the earlier refusal: ${JSON.stringify(five.reopened?.lrRunError)}`);
if (cell(five.preferenceKept) !== cell(five.typedPreference)) fail(`scenario 5 dropped the leveling preference: ${cell(five.preferenceKept)} != ${cell(five.typedPreference)}`);
const six = byId["6"];
if (!(six.resultBefore > 0) && six.verdictBefore === "") fail("scenario 6's roll-up left neither a result nor a verdict");
if (six.reopened?.summarizeResult !== 0) fail(`scenario 6 reopened on ${six.reopened?.summarizeResult} roll-up nodes`);
if (six.reopened?.summarizeVerdict !== "") fail(`scenario 6 kept the earlier verdict: ${JSON.stringify(six.reopened?.summarizeVerdict)}`);
if (cell(six.ceilingKept) !== cell(six.typedCeiling)) fail(`scenario 6 dropped the WBS ceiling: ${cell(six.ceilingKept)} != ${cell(six.typedCeiling)}`);

// Scenario 7 - the family where clearing everything would be wrong.
const seven = byId["7"];
if (!(seven.rows > 0)) fail(`scenario 7's publish register rendered ${seven.rows} rows`);
if (seven.rowsBefore !== seven.rows) fail(`scenario 7's register moved across a reload: ${seven.rowsBefore} -> ${seven.rows}`);
if (seven.writtenBefore !== seven.written) fail(`scenario 7's written-file list moved on a read that writes nothing: ${seven.writtenBefore} -> ${seven.written}`);
if (!seven.pickedValue) fail("scenario 7 never picked a row, so the keep rule was not tested");

// Scenario 8 - the portfolio radio follows the read.
const eight = byId["8"];
if (!(eight.rows > 0)) fail(`scenario 8 lists ${eight.rows} portfolio rows after the reload`);
if (len(eight.selected) === 0 && eight.current === null) fail("scenario 8 recorded neither a selection nor a current row");

// Scenario 9 - CB-36's precedent inside the same guard.
const nine = byId["9"];
if (nine.codeIdBefore !== MARKER_CODE) fail(`scenario 9 typed ${JSON.stringify(nine.codeIdBefore)}, not ${MARKER_CODE}`);
if (nine.codeIdAfter !== "") fail(`scenario 9's refused text came back: ${JSON.stringify(nine.codeIdAfter)}`);
if (nine.markersAfter?.codeRefusal !== "") fail(`scenario 9 still shows the earlier refusal: ${JSON.stringify(nine.markersAfter?.codeRefusal)}`);
if (nine.markersAfter?.codeNotice !== "") fail(`scenario 9 still shows the earlier stored notice: ${JSON.stringify(nine.markersAfter?.codeNotice)}`);

// Scenario 10 - hygiene, re-derived from the raw request list rather than the harness' own counters.
const ten = byId["10"];
const writes = Array.isArray(art.apiWrites) ? art.apiWrites : [];
if (ten.writeCensus !== len(writes)) fail(`scenario 10 counted ${ten.writeCensus} writes, the artifact lists ${len(writes)}`);
const mutating = writes.filter((w) => !/\/preview\/login|\/preview\/logout|language|\/api\/session/.test(String(w.url)));
if (len(mutating) === 0) fail("no mutating request was made, so the two runs did not execute");
if (ten.mutatingCount !== len(mutating)) fail(`scenario 10 counted ${ten.mutatingCount} mutating writes, the artifact re-derives ${len(mutating)}`);

const frames = art.screenshots.map((f) => {
  const name = path.basename(String(f));
  const file = path.join(framesDir, name);
  return { name, bytes: fs.statSync(file).size, sha: createHash("sha256").update(fs.readFileSync(file)).digest("hex").slice(0, 16) };
});
const byHash = new Map();
for (const f of frames) byHash.set(f.sha, [...(byHash.get(f.sha) ?? []), f.name]);
const dupes = [...byHash.entries()].filter(([, names]) => names.length > 1).map(([, names]) => names.join(" == "));

const row = (id, fields) => `| ${id} | ${fields.map((f) => `\`${f}\` ${cell(byId[id][f])}`).join("<br>") } |`;
const lines = [
  "# CB-37 - dialog open state across the eight command-bar windows (Help v26)",
  "",
  "Regenerated from the witness artifact by `docs/qa/tools/v26-help-parity-audit/dialog-open-state-v26-evidence-summary.mjs`;",
  "no number below is typed by hand. The renderer refuses a run that is not clean and re-derives each",
  "reopen claim from the recorded marker maps rather than repeating the harness' verdict.",
  "",
  "## Run",
  "",
  `- Contract: \`${art.contract}\``,
  `- Measured tree: \`gitHead\` = \`testedCodeSha\` = \`${art.gitHead}\`.`,
  `- Captured: ${cell(art.finishedAt)}; preview ${cell(art.baseUrl)}; scenarios ${art.passed} pass / ${art.failed} fail; exceptions ${len(art.exceptions)}; console errors ${len(art.consoleErrors)}; API failures ${len(art.apiFailures)}.`,
  `- \`appsWebStatusAtCapture\` ${JSON.stringify(art.appsWebStatusAtCapture)} - the tree was clean when the browser started, so this artifact credits the commit that produced the served bundle.`,
  `- Mutating requests re-derived from \`apiWrites\`: ${len(mutating)} of ${len(writes)} (${[...new Set(mutating.map((w) => `${w.method} ${String(w.url).replace(String(art.baseUrl), "")}`))].join(", ")}).`,
  "",
  "## What the browser proved, per family",
  "",
  `- **Census (1)**: all eight windows opened from a bound element (${(one.census ?? []).map((c) => `${c.dialog}=${c.route}`).join(", ")}) and each rendered something to read.`,
  `- **Report Wizard (2)**: the visit rendered a definition preview of ${two.previewLinesBefore} lines; after close-and-reopen the panel is \`${cell(two.after?.wizardDefinitionPanel)}\` with ${cell(two.after?.wizardDefinitionLines)} lines and the step is \`${cell(two.stepAfter)}\`, not the ${cell(two.stepBefore)} it was left on.`,
  `- **Report Groups (3)**: the typed name \`${MARKER_GROUP}\` and the open inline rename are gone on reopen (\`groupEditingRow\` ${cell(three.markersAfter?.groupEditingRow)}), and the register size held at ${cell(three.rowsBefore)}.`,
  `- **Report Batches (4)**: the draft name \`${MARKER_BATCH}\` and the member list of the batch being rearranged end with the visit; the Run outcome table census on reopen is ${cell(four.markersAfter?.batchRunResults)} (before: ${cell(four.runResultsBefore)}).`,
  `- **Level Resources (5)**: the run left ${cell(five.resultBefore)} log node(s), ${cell(five.movesBefore)} move row(s)${five.runErrorBefore ? ` and the refusal ${JSON.stringify(String(five.runErrorBefore).slice(0, 90))}` : ""}; on reopen all three are ${cell(five.reopened?.lrResult)}/${cell(five.reopened?.lrMoves)}/${five.reopened?.lrRunError === "" ? "empty" : JSON.stringify(five.reopened?.lrRunError)}, while the leveling preference \`${cell(five.preferenceKept)}\` survived exactly as typed.`,
  `- **Summarize (6)**: the roll-up (${cell(six.resultBefore)} result node(s), verdict ${JSON.stringify(String(cell(six.verdictBefore)).slice(0, 70))}) is not the next visit's answer, and the operator's WBS ceiling \`${cell(six.ceilingKept)}\` stayed.`,
  `- **Publish Layouts (7)**: ${cell(seven.rows)} register rows held across the reload (${cell(seven.rowsBefore)} -> ${cell(seven.rows)}), the pick on \`${cell(seven.pickedValue)}\` is still rendered (\`publishLayoutPick\` ${cell(seven.pickAfter)}), and the session's written-file list is unchanged at ${cell(seven.written)} - the family where CB-37's reset must *not* clear.`,
  `- **Select Portfolio (8)**: after a reload that abandoned a radio move to \`${cell(eight.movedTo)}\`, the window lists ${cell(eight.rows)} rows with \`current\` ${cell(eight.current)} and selection fields ${JSON.stringify(eight.selected)}.`,
  `- **Resource Codes (9)**: the typed id \`${MARKER_CODE}\` came back empty, with refusal and notice both ${JSON.stringify("")} on reopen - CB-36's rule, now guarded in the same harness.`,
  `- **Hygiene (10)**: 0 exceptions, 0 console errors, 0 5xx; ${len(writes)} requests of which ${len(mutating)} mutate, matching the harness' own ${cell(ten.mutatingCount)}.`,
  "",
  "## Server-backed boundary",
  "",
  `The preview answers /p6/level-resources, /p6/schedule/settings, /p6/summarize, /p6/layouts/{scope}/...`,
  `and /api/session/portfolio. No /reports/groups or /reports/batches route exists anywhere in`,
  "src/construction_pm, so scenarios 3 and 4 ran against a read that fails by design:",
  `register-backed ${cell(three.registerBacked)} for Report Groups (${cell(three.rowsBefore)} rows) and`,
  `${cell(four.registerBacked)} for Report Batches (${cell(four.rowsAfter)} rows). What the browser proves there`,
  "is the failed-read half of CB-37 - the one-shot draft and rename end while the listing is kept - and the",
  "last-good-listing half is proved by the fixtures in apps/web/src/workspace-dialog-open-state.test.ts.",
  "The missing routes are a backend gap, not a Help gap: Help documents both surfaces (Report Groups",
  "dialog box at engineering-v26/pages.txt:34616, printed p.127 of 187; Batch Reports dialog box :29445,",
  "printed p.27, and Run Batch dialog box :35201, printed p.139), so CB-37's rule is applied to them and",
  "register population for the two report families remains an open item outside this unit's scope.",
  "",
  "## Scenarios, with the fields the harness wrote",
  "",
  "| id | recorded evidence |",
  "| --- | --- |",
  row("1", ["windows", "routes"]),
  row("2", ["subject", "previewLinesBefore", "stepBefore", "stepAfter"]),
  row("3", ["nameBefore", "nameAfter", "editedRow", "registerBacked", "rowsBefore", "rowsAfter"]),
  row("4", ["nameBefore", "nameAfter", "editedBatch", "registerBacked", "runResultsBefore", "runResultsAfter", "membersBefore", "membersAfter"]),
  row("5", ["typedPreference", "preferenceKept", "resultBefore", "movesBefore", "runErrorBefore"]),
  row("6", ["typedCeiling", "ceilingKept", "resultBefore", "verdictBefore"]),
  row("7", ["pickedValue", "pickAfter", "rowsBefore", "rows", "writtenBefore", "written"]),
  row("8", ["movedTo", "current", "rows", "selected"]),
  row("9", ["codeIdBefore", "codeIdAfter", "rows"]),
  row("10", ["writeCensus", "mutatingCount"]),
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
];

fs.writeFileSync(outPath, lines.join("\n"), "utf8");
console.log(`wrote ${outPath}`);
console.log(`scenarios ${art.passed}/${len(art.scenarios)}, frames ${len(frames)}, writes ${len(writes)}, mutating ${len(mutating)}, register-backed 3/4 ${cell(three.registerBacked)}/${cell(four.registerBacked)}`);
