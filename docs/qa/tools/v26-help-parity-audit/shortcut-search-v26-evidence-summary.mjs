// Generate the CB-35 shortcut-search evidence summary.md straight from the witness artifact, so every number
// in the committed document is one the harness wrote (same discipline as page-setup-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md>
// Contract cubi-activity-shortcuts-v26.v1. The file refuses to render a run that was not clean: a failed or
// missing scenario, an exception, a console error, an API failure, a frame the directory lacks, or an artifact
// whose gitHead and testedCodeSha disagree - the last one is what makes the document name the tree that was
// actually measured instead of the tree that happens to be checked out when someone reads it.
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { execSync } from "node:child_process";

const [artifactPath, framesDir, outPath, runLabel] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/shortcut-search-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md> [run number]");
  process.exit(2);
}

const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const len = (list) => (Array.isArray(list) ? list.length : 0);
const fail = (msg) => { console.error(`REFUSED: ${msg}`); process.exit(1); };

if (art.contract !== "cubi-activity-shortcuts-v26.v1") fail(`unexpected contract ${art.contract}`);
if (!Array.isArray(art.scenarios) || art.scenarios.length !== 9) fail(`scenarios must be an array of 9, got ${JSON.stringify(art.scenarios?.length)}`);
if (art.passed !== 9 || art.failed !== 0) fail(`passed=${art.passed} failed=${art.failed}`);
for (const s of art.scenarios) if (s.status !== "pass") fail(`scenario ${s.id} is ${s.status}: ${s.error ?? ""}`);
if (len(art.exceptions) || len(art.consoleErrors) || len(art.apiFailures)) {
  fail(`unclean run: exceptions=${len(art.exceptions)} consoleErrors=${len(art.consoleErrors)} apiFailures=${len(art.apiFailures)}`);
}
if (!art.gitHead || art.gitHead !== art.testedCodeSha) fail(`gitHead ${art.gitHead} != testedCodeSha ${art.testedCodeSha}`);
// Eight frames: scenarios 01-07 (07 shoots both viewports) plus 02b. Scenario 08 is the run-wide cleanliness
// assertion and has no page of its own, so the rule is "the frames the artifact lists are all here, and the
// CB-35 frame among them", not a frame-per-scenario count.
if (len(art.screenshots) < 8) fail(`only ${len(art.screenshots)} frames listed for a 9-scenario run`);
if (!art.screenshots.some((f) => String(f).startsWith("02b-"))) fail("the 02b repaint frame is not in the artifact");
const missing = art.screenshots.map((f) => path.basename(String(f))).filter((f) => !fs.existsSync(path.join(framesDir, f)));
if (missing.length) fail(`frames absent from ${framesDir}: ${missing.join(", ")}`);
const byId = Object.fromEntries(art.scenarios.map((s) => [s.id, s]));
for (const id of ["01", "02", "02b", "03", "04", "05", "06", "07", "08"]) if (!byId[id]) fail(`scenario ${id} is absent from the artifact`);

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

// Which main was folded into the measured tree is a fact the commit graph already carries. It used to be a
// literal here, which went quietly stale the moment the branch merged a newer main - so read the second parent
// of the measured head and refuse to name a tree the graph does not confirm.
const git = (args) => { try { return execSync(`git ${args}`, { encoding: "utf8" }).trim(); } catch { return ""; } };
// The SHA reaches a shell command below, so it must be exactly what a commit id is and nothing else.
if (!/^[0-9a-f]{40}$/.test(art.gitHead)) fail(`gitHead is not a 40-char sha: ${JSON.stringify(art.gitHead)}`);
const parents = git(`rev-list --parents -n 1 ${art.gitHead}`).split(/\s+/).filter(Boolean).slice(1);
const mergedMain = parents.length > 1 ? git(`rev-parse --short=9 ${parents.at(-1)}`) : "";
if (!mergedMain) fail(`cannot read the merged main parent of ${art.gitHead} from this checkout`);

const lines = [
  `# CB-35 — Keyboard Shortcuts search: functional witness${runLabel ? ` (run ${runLabel})` : ""}`,
  "",
  `- Contract: \`${art.contract}\``,
  `- Measured tree: \`gitHead\` = \`testedCodeSha\` = \`${art.gitHead}\` (a merge of main \`${mergedMain}\`, read from that commit's second parent, so everything main carried at capture time is inside the tree that was run).`,
  `- Captured: ${art.capturedAt}; preview ${art.baseUrl}; scenarios ${art.passed} pass / ${art.failed} fail; exceptions ${len(art.exceptions)}; console errors ${len(art.consoleErrors)}; API failures ${len(art.apiFailures)}.`,
  `- \`evidenceCommitSha\` was ${cell(art.evidenceCommitSha)} at capture time, as it must be: the commit that holds this directory does not exist while the run is being measured. It is recorded by \`git log\` for this path.`,
  `- Writes the page issued during the run (${len(art.interactionWrites)}), from \`interactionWrites\`:`,
  "",
  ...[...new Set((art.interactionWrites ?? []).map((w) => `\`${w.method} ${String(w.url).replace(art.baseUrl, "")}\``))].map((u) => `  - ${u}`),
  "",
  "## Scenarios, with the fields the harness wrote",
  "",
  "| id | what it scores | measured |",
  "| --- | --- | --- |",
  row("01", ["rows", "unavailable", "withHelp"]),
  row("02"),
  row("02b", ["attempts", "trigger", "repaintAfterMs", "rowsBeforeRepaint", "rowsAfterRepaint", "hiddenAfterRepaint", "caretRestored", "reopenedRows", "reopenedHidden"]),
  row("03"),
  row("04"),
  row("05"),
  row("06"),
  row("07"),
  row("08"),
  "",
  "## Why 02b is the CB-35 assertion",
  "",
  `- The query is typed into \`[data-shortcut-search]\` and the live node is stamped \`data-cb35-typed\`. The scenario then clicks the app's own enabled \`[data-desktop-command="workspace.refresh"]\` control - reported above as \`trigger\` - and passes only when the stamped node is gone, i.e. the shell really rebuilt the dialogue.`,
  `- After that rebuild the catalogue must be filtered by the query that is still in the field: \`rowsBeforeRepaint\` ${byId["02b"].rowsBeforeRepaint} → \`rowsAfterRepaint\` ${byId["02b"].rowsAfterRepaint} with \`hiddenAfterRepaint\` ${byId["02b"].hiddenAfterRepaint}, and \`caretRestored\` ${byId["02b"].caretRestored} is the caret offset inside the typed word, which is the difference between a restored value and a usable one.`,
  `- The dismissal half runs on the same node: after Close and reopen, \`reopenedRows\` ${byId["02b"].reopenedRows} and \`reopenedHidden\` ${byId["02b"].reopenedHidden} must return to the whole catalogue, because \`form method="dialog"\` and Escape hide the node without a render and only the capture-phase \`close\` listener retires the query. Run 4 failed exactly here before the listener shipped.`,
  `- \`attempts\` ${byId["02b"].attempts} is printed rather than hidden: it is how many refresh clicks the scenario needed before the dialog node was replaced inside its drain window, and a value above 1 means the first one did not (run 8 needed two).`,
  "",
  "## Frames",
  "",
  ...frames.map((f) => `- \`${f.name}\` — ${f.bytes} bytes, sha256 \`${f.sha}\`…`),
  "",
  ...(dupes.length
    ? [`Duplicate frames, disclosed rather than deleted: ${dupes.map((n) => `\`${n}\``).join(" and ")} hold the same bytes. That is expected here - 02b screenshots the dialogue while its query is active, which is the view 02 also ends on - and it is why 02b's proof is the measured node identity above (the stamped input had to be replaced by the rebuild) rather than a second picture of the same screen.`]
    : ["Every frame is byte-distinct."]),
  "",
];

fs.writeFileSync(outPath, lines.join("\r\n") + "\r\n");
console.log(`wrote ${outPath} from ${artifactPath} (${art.passed}/${art.scenarios.length} scenarios, ${len(art.screenshots)} frames verified on disk)`);
