// Generate CB-22's Chart Box Template evidence summary.md straight from the witness artifact, so every number
// in the committed document is one the harness wrote (same discipline as portfolio-v26-evidence-summary.mjs).
// Args: <artifact.json> <frames-dir> <out.md> [before-run]
// The optional fourth file is the same harness on the pre-fix head, as either its artifact or its console
// log. It is quoted, never scored: the document's account of the defect it fixed has to be made of numbers
// a harness wrote, not of prose.
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an API
// failure, a confirm prompt, a frame that did not write, a missing commit, or a bundle served differently from
// this checkout's build.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath, beforePath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/chart-box-v26-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
// The pre-fix run is quoted rather than gated, so a broken one is a loud warning and not a silent column.
// It arrives either as the artifact that run wrote or, when a later run has reused the artifact directory,
// as that run's console log: the numbers are the same because the harness printed them.
const loadBefore = (file) => {
  const raw = fs.readFileSync(file, "utf8");
  try {
    return JSON.parse(raw);
  } catch {
    const line = raw.match(/^ {2}note shell vs server after Shift Down: (\{.*\})$/m);
    if (!line) return null;
    let payload = null;
    try {
      payload = JSON.parse(line[1]);
    } catch {
      return null;
    }
    return {
      fromLog: path.basename(file),
      passed: (raw.match(/^ {2}PASS /gm) ?? []).length,
      failed: (raw.match(/^ {2}FAIL /gm) ?? []).length,
      scenarios: [{ id: "S4", notes: [{ "shell vs server after Shift Down": payload }] }],
    };
  }
};
const before = beforePath ? loadBefore(beforePath) : null;
if (beforePath && !before) console.error(`WARNING: no "shell vs server after Shift Down" note could be read from the before-fix file ${beforePath}`);
if (before && before.contract && before.contract !== art.contract) console.error(`WARNING: the before-fix run is contract "${before.contract}", the scored run is "${art.contract}"`);
const one = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const len = (list) => (Array.isArray(list) ? list.length : 0);
const blows = [];
if (art.contract !== "cubi-chart-box-template.v1") blows.push(`contract is "${art.contract}"`);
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
const pair = (value) => (Array.isArray(value) ? `${value[0]} -> ${value[1]}` : String(value));
const listOf = (value) => (Array.isArray(value) ? (value.length ? value.map((item) => `\`${item}\``).join(", ") : "none") : String(value ?? "not recorded"));
const px = (size) => (size ? `${size.width}x${size.height}` : "not stored");
// The stored size map as `[field, "WxH"]` pairs, which is how the harness writes them into its notes.
const sizeOf = (sizes) => Object.entries(sizes ?? {}).map(([field, size]) => [field, `${size.width}x${size.height}`]);

const baseline = art.baseline || {};
const baselinePainted = baseline.painted || {};
const baselineStored = baseline.stored || {};
const S1 = byId.S1 || {};
const S2 = byId.S2 || {};
const S3 = byId.S3 || {};
const S4 = byId.S4 || {};
const S5 = byId.S5 || {};
const S6 = byId.S6 || {};
const S7 = byId.S7 || {};
const S8 = byId.S8 || {};
const S9 = byId.S9 || {};
const cleanup = (art.cleanup || [])[0] || {};
const notesFor = (id) => (byId[id]?.notes || []);

const lines = [];
const p = (text = "") => lines.push(text);

p(`# CB-22: View > Chart Box Template (\`Alt-V, X\`) witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit CB-22. Harness \`apps/web/e2e/chart-box-v26.mjs\` (contract \`${art.contract}\`).`);
p(`The scored rows are \`ENG-KEY-K051\` in \`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv\` and the`);
p(`"Chart Box Template" entry of \`docs/qa/tools/v26-help-parity-audit/help-toolbar-register.tsv\`, carried in`);
p(`\`help-toolbar-parity.tsv\` and \`toolbar-verdicts.tsv\` as row 139.`);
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
p(`The box the run scored from (layout revision ${baselineStored.revision ?? "none stored yet"}): the chart painted`);
p(`${len(baselinePainted.order)} elements ${listOf(baselinePainted.order)} and the stored layout held`);
p(`${listOf(baselineStored.template)}. Every number below is read from that state forward, not asserted against a fixture.`);
p();
if (baseline.primed) {
  p(`The box was found holding something other than the five documented per-element sizes (${JSON.stringify(baseline.asFound?.rows ?? null)},`);
  p(`${baseline.asFound?.stored ? `the server holding ${JSON.stringify(sizeOf(baseline.asFound.stored))}` : "no stored box at all"}). In that`);
  p("state a flattened map, a missing type or an already-boundary value is indistinguishable from a correct one,");
  p("and a typed value can coincide with what was there. Before scoring anything the run gave each element its");
  p(`documented default through the dialog itself, which wrote ${pair(baseline.primed.writes)}`);
  p(`and left the layout at revision ${baseline.primed.revision}; from there the grid, the sample box, the paint and`);
  p(`the stored layout have four different numbers to agree on: ${JSON.stringify(sizeOf(baseline.primed.sizes))}.`);
  if (Array.isArray(baseline.primed.setup?.adds) || baseline.primed.setup?.reopens) {
    p(`Setting that box up took ${len(baseline.primed.setup?.adds)} Add(s)`);
    p(`${baseline.primed.setup?.adds?.length ? ` (${baseline.primed.setup.adds.map(([field, outcome]) => `\`${field}\`: ${outcome}`).join(", ")})` : ""}`);
    p(`and ${baseline.primed.setup?.reopens ?? 0} menu reopen(s) to recover the dialog; setup is allowed to reopen,`);
    p("the scored Add/Delete rows in S6 are not.");
  }
  if (Array.isArray(baseline.primed.trail) && baseline.primed.trail.length) {
    p();
    p("Five Width controls share one `name`, so the run reads the whole grid back after each row it types:");
    p();
    p(`| typed | the grid held after that row | Total Width | dialogs |`);
    p(`| --- | --- | --- | --- |`);
    for (const step of baseline.primed.trail) p(`| ${one(step[0])} | ${one(step[1])} | ${step[2]} | ${step[3]} |`);
    p();
    const atOk = baseline.primed.atSubmit || {};
    if (Array.isArray(atOk.rows)) {
      p(`Immediately before OK the grid held ${JSON.stringify(atOk.rows.map((row) => [row[0], row[1], row[2]]))}`);
      p(`and FormData offered the shell fields ${JSON.stringify(atOk.fields)} with widths`);
      p(`${JSON.stringify(atOk.widths)} and heights ${JSON.stringify(atOk.heights)} for ${JSON.stringify(atOk.selected)}`);
      p(`selected - the zip that the stored map below had to reproduce.`);
    }
  }
  p();
} else {
  p(`The box already held the five information types at their documented distinct defaults, so no priming`);
  p(`write was needed: every size claim below is typed away from those defaults.`);
  p();
}
p("## Scenarios");
p();
p(`| id | claim | status |`);
p(`| --- | --- | --- |`);
for (const sc of scenarios) p(`| ${sc.id} | ${one(sc.name)} | ${sc.status} |`);
p();
// The scenario lists carry the status and flight time each write was answered with, but the priming
// publish the setup step issued sits outside any scenario, and summing only the scenario lists would
// quietly report twelve writes where the page sent thirteen. Take every entry the artifact's own
// ledger holds, answering the extras from the API log the way the harness answers them.
const answered = scenarios.flatMap((sc) => (sc.layoutWrites ?? []).map((w) => [sc.id, w]));
const seen = new Set(answered.map(([, w]) => w.requestId));
const answeredFromLog = (w) => {
  const response = (art.apiCalls || []).find((call) => call.kind === "response" && call.requestId === w.requestId);
  return {
    status: response?.status ?? w.status ?? null,
    ...(response && typeof response.at === "number" && typeof w.at === "number" ? { inFlightMs: response.at - w.at } : {}),
  };
};
const unattached = (Array.isArray(art.layoutWrites) ? art.layoutWrites : [])
  .filter((w) => !seen.has(w.requestId))
  .map((w) => [w.scenario ?? "setup", { ...w, ...answeredFromLog(w) }]);
const writeRows = [...answered, ...unattached].sort((a, b) => (a[1].at ?? 0) - (b[1].at ?? 0));
if (writeRows.length) {
  p("## The layout writes the page issued");
  p();
  p(`Every POST the dialog flow sent to the layout route, in the order the browser sent it, with the revision`);
  p(`the client posted and the status the server answered. A rejected write would leave the page looking`);
  p(`correct while burning a revision, so the row that issued it is named here rather than inferred.`);
  p();
  p(`| scenario | posted revision | status | the edit it posted | time the page waited on it |`);
  p(`| --- | --- | --- | --- | --- |`);
  for (const [id, w] of writeRows) {
    p(`| ${id} | ${w.revision ?? "not recorded"} | ${w.status ?? "unanswered"} | ${one(w.signature) || "not recorded"} | ${typeof w.inFlightMs === "number" ? `${w.inFlightMs} ms` : "not recorded"} |`);
  }
  p();
  const rejected = writeRows.filter(([, w]) => (w.status ?? 0) >= 400);
  p(`${writeRows.length} layout write(s) were issued and ${rejected.length} were rejected.`);
  p();
  const posted = writeRows.map(([, w]) => w.revision).filter((r) => r != null);
  const dupes = posted.filter((r, index) => posted.indexOf(r) !== index);
  if (dupes.length) {
    p(`Revisions posted more than once: ${[...new Set(dupes)].join(", ")}. Two writes carrying one revision is`);
    p(`the self-inflicted clash a serial publish closes.`);
    p();
  }
  for (const failure of (art.apiFailures ?? []).filter((f) => f.kind === "layout-write-rejected")) {
    p(`The ${failure.status} on revision ${failure.revision ?? "?"} (${one(failure.signature)}) came back as`);
    p(`\`${one(failure.body) || "a body the browser would not release"}\`.`);
    p();
  }
}
p("## Frames, in capture order");
p();
for (const name of reported) p(`- \`${name}\``);
p();
p("## The letter (S1)");
p();
p(`The View menu row this run read off the live shell, against Help v26 pages.txt:2119 (\`Alt-V, X\`) and the`);
p(`procedure at :7180:`);
p();
p(`| field | value |`);
p(`| --- | --- |`);
p(`| menu id | \`${one(S1.model?.id)}\` |`);
p(`| access key | \`${one(S1.model?.access)}\` |`);
p(`| command | \`${one(S1.model?.command)}\` |`);
p(`| icon | \`${one(S1.model?.icon)}\` |`);
p(`| label | ${one(S1.model?.label)} |`);
p(`| rendered | ${S1.model?.visible} |`);
p(`| disabled | ${S1.model?.disabled} |`);
p(`| position after the table-font rows | ${S1.model?.position} (font row ${S1.model?.afterFontRow}) |`);
p();
p(`The raised dialog is titled exactly "Chart Box Template" and S1 asserts Help's control set is present: the`);
p(`grid headers ${JSON.stringify(S1.headers ?? ["not recorded"])}, an Add, a Delete, a Shift Up and a Shift Down`);
p(`control, a Total Width row and a Sample Box fieldset. Its legend list came back as ${JSON.stringify(S1.legends ?? null)}`);
p(`over ${S1.rows} element row(s).`);
p();
p("## The chord writes nothing on open (S2)");
p();
p(`Alt-V then X, sent as real key events through CDP, raised the same dialog with ${S2.rows} row(s)`);
p(`(${listOf(S2.fields)}) and the layout route saw ${S2.writes} write(s) up to that point, which is the number`);
p(`the run counted before opening the dialog: opening a Chart Box Template is a read, not a save.`);
p();
p("## Grid, sample box and paint agree (S3)");
p();
p(`Order ${listOf(S3.order)}; Help's Total Width read ${S3.total} px and the box painted ${len(S3.painted)} lines.`);
p(`The widest element is ${S3.widest} px and the painted box gave its content ${S3.contentWidth} px`);
p(`(node layout width ${S3.boxLayoutWidth} px, \`box-sizing: ${S3.boxSizing}\`), which is the claim this unit's`);
p(`CSS change exists to satisfy: Help gives each element a Width (pages.txt:29789) and reports Total Width as`);
p(`the sum of them (:29791); that the box itself takes the width of its widest element is CUBI's own rendering`);
p(`rule, stated on the dialog's note at workspace-dialogs.ts:2378 and not quoted from Help, and the room for the`);
p(`text has to be that figure rather than the figure minus padding and border.`);
p();
p(`| element | painted size | painted layout width |`);
p(`| --- | --- | --- |`);
for (const line of S3.painted || []) p(`| ${one(line.field)} | ${one(line.reported)} | ${line.layoutWidth} |`);
p();
p(`S3 also reads Help's limits off the inputs themselves rather than trusting a constant: every width field`);
p(`carried min 40 / max 400 and every height field min 10 / max 60, and a scenario that saw anything else fails.`);
p();
p("## Order: Shift Down (S4)");
p();
p(`Selected \`${one(S4.moved)}\` and pressed Shift Down. The grid went ${JSON.stringify(S4.from)} ->`);
p(`${JSON.stringify(S4.to)}; the painted box was read back in the new order and the server stored the same list.`);
p(`Layout revision ${pair(S4.revision)}, layout writes ${pair(S4.writes)}: one action, one write.`);
p();
const s4shift = notesFor("S4").find((entry) => entry["shell vs server after Shift Down"])?.["shell vs server after Shift Down"];
if (s4shift) {
  p("A reorder repaints the dialog, and the repaint is where this unit's defect lived, so S4 scores the");
  p("grid once the page has settled rather than the first frame after the render. Settled, the controls,");
  p("the markup that wrote them, and the layout route agree:");
  p();
  p(`| element | markup declares | settled at | the layout holds |`);
  p(`| --- | --- | --- | --- |`);
  for (const [field, declared, shown] of s4shift.settledGrid ?? []) {
    const want = (s4shift.server ?? {})[field];
    p(`| ${one(field)} | ${one(declared)} | ${one(shown)} | ${want ? `${want.width}x${want.height}` : "not stored"} |`);
  }
  p();
  p(`Settled Total Width is ${s4shift.settledTotal}, the Width controls are named ${JSON.stringify(s4shift.settledNames ?? ["not recorded"])},`);
  p(`and the sample box still carries ${JSON.stringify((s4shift.settledSample ?? []).map(([field, style]) => `${field}:${style}`))}.`);
  p();
  const beforeS4 = before ? (before.scenarios ?? []).find((entry) => entry.id === "S4") : null;
  const beforeShift = beforeS4 ? (beforeS4.notes ?? []).find((entry) => entry["shell vs server after Shift Down"])?.["shell vs server after Shift Down"] : null;
  if (beforeShift) {
    const head = before.testedCodeSha
      ? `measured on ${String(before.testedCodeSha).slice(0, 9)} before the fix`
      : `measured before the fix, as logged in \`${before.fromLog}\``;
    // Two different defects ran through this harness: the shared `name` that flattened the grid, and a
    // second publish left in flight for one action. Which one an older run recorded is read from that
    // run's own numbers, because a document that asserts the other one is describing a build it never saw.
    const shownSizes = (beforeShift.settledGrid ?? beforeShift.grid ?? []).map(([, , shown]) => shown);
    const flattened = shownSizes.length > 1 && new Set(shownSizes).size < shownSizes.length;
    const beforeWrites = Array.isArray(before.layoutWrites) ? before.layoutWrites : [];
    const beforeRevs = beforeWrites.map((write) => write.revision);
    const dupRevs = [...new Set(beforeRevs.filter((rev, i) => beforeRevs.indexOf(rev) !== i))];
    const refused = beforeWrites.filter((write) => (write.status ?? 0) >= 400);
    const failedRows = (before.scenarios ?? []).filter((entry) => entry.status !== "pass").map((entry) => [entry.id, String(entry.error ?? "").split("\n")[0]]);
    if (flattened) {
      p(`### What the shared name did, ${head}`);
      p();
      p(`That build gave every Width control the same \`name\`, so one remembered value could reach the whole`);
      p(`group. Read after the page settled, the grid held one size for several elements while the markup the`);
      p(`render had written declared different ones:`);
      p();
      p(`| element | markup declared | value the control held | the layout held |`);
      p(`| --- | --- | --- | --- |`);
      for (const [field, declared, shown] of beforeShift.settledGrid ?? beforeShift.grid ?? []) {
        const want = (beforeShift.server ?? {})[field];
        p(`| ${one(field)} | ${one(declared)} | ${one(shown)} | ${want ? `${want.width}x${want.height}` : "not stored"}` + ` |`);
      }
      p();
      p(`Total Width read ${beforeShift.settledTotal ?? beforeShift.total} and the sample box read`);
      p(`${JSON.stringify((beforeShift.sample ?? []).map(([field, style]) => `${field}:${style}`))} against that grid, and the layout route held`);
      p(`${JSON.stringify(sizeOf(beforeShift.server))}, while the values the controls themselves carried were`);
      p(`${JSON.stringify((beforeShift.settledPosts ?? beforeShift.posts)?.widths)} for ${JSON.stringify((beforeShift.settledPosts ?? beforeShift.posts)?.fields ?? beforeShift.posts?.fields)}. The dialog was`);
      p(`therefore showing the user a grid its own preview contradicted, and the numbers the next Apply would`);
      p(`store were the flattened ones. That run scored ${before.passed} pass / ${before.failed} fail; the settled`);
      p(`read scored on ${String(art.testedCodeSha).slice(0, 9)} is what a user sees and posts, and naming each`);
      p(`control for its element (apps/web/src/workspace-dialogs.ts:2331) is the fix.`);
      p();
    } else {
      p(`### What the earlier run measured, on ${String(before.testedCodeSha ?? "the pre-fix build").slice(0, 9)}`);
      p();
      p(`That build's settled grid already carried ${new Set(shownSizes).size} distinct size(s) across`);
      p(`${shownSizes.length} element(s) - ${JSON.stringify(shownSizes)} - so the shared-\`name\` flattening is not`);
      p(`what this artifact records; giving each Width control its own name was already in the build it ran.`);
      p(`What it does record is the publish this unit serialised: ${beforeWrites.length} layout write(s) over the`);
      p(`${new Set(beforeRevs).size} distinct revision(s) ${beforeRevs[0]}-${beforeRevs[beforeRevs.length - 1]}, in which`);
      p(`${dupRevs.length} revision(s) appear twice (${JSON.stringify(dupRevs)}), and ${refused.length} write(s) came back refused:`);
      for (const write of refused) p(`- revision ${write.revision} answered ${write.status} from ${JSON.stringify(one(write.initiatedBy))} (${one(write.scenario)})`);
      for (const [id, error] of failedRows) p(`- the run put the failure on ${id}: ${JSON.stringify(one(error))}`);
      p(`The scored run on ${String(art.testedCodeSha).slice(0, 9)} issues ${writeRows.length} write(s) with no revision`);
      p(`repeated and nothing refused (the ledger above), because a second Apply while one is in flight now waits`);
      p(`for the first instead of racing it.`);
      p();
    }
  }
}
p("## Sizes: Width and Height typed on a row (S5)");
p();
p(`Typed the dialog's own boundary values (${S5.field} width 400, height 60) and pressed OK. Total Width went`);
p(`${S5.totalBefore} -> ${S5.totalAfter} px, the box painted the typed line at that size, and the stored layout`);
p(`kept it: revision ${pair(S5.revision)}, writes ${pair(S5.writes)}.`);
p();
const s5rows = notesFor("S5").find((entry) => entry["dialog rows"])?.["dialog rows"];
const s5attrs = notesFor("S5").find((entry) => entry["dialog render"])?.["dialog render"];
const s5paint = notesFor("S5").find((entry) => entry["painted at open"])?.["painted at open"];
const s5form = notesFor("S5").find((entry) => entry["form at submit"])?.["form at submit"];
if (s5rows) {
  p(`What the grid held when S5 opened it, rendered attribute beside live property:`);
  p();
  p(`| element | as rendered | as read |`);
  p(`| --- | --- | --- |`);
  for (const row of s5rows) p(`| ${one(row[0])} | ${one(row[1])} | ${one(row[2])} |`);
  p();
  p(`That dialog's own Total Width was ${s5attrs?.total} with ${s5attrs?.dialogs} chart-box dialog in the document, and the`);
  p(`chart at that moment painted ${JSON.stringify((s5paint?.sizes || []).map((line) => [line.field, line.reported]))}.`);
  p(`The form S5 posted carried ${JSON.stringify(s5form?.formFields)} / ${JSON.stringify(s5form?.formWidths)} /`);
  p(`${JSON.stringify(s5form?.formHeights)} for chartBoxField and each row's own Width and Height control,`);
  p(`which is the map the stored sizes had to come from.`);
  p();
}
p("## Add, Delete, and a one-element box that refuses to empty (S6)");
p();
const guard = S6.singleDelete && typeof S6.singleDelete === "object" ? S6.singleDelete : {};
p(`Add put \`${one(S6.added)}\` in the box, Delete took it back out, and the box was then driven down to a single`);
p(`element with the same control. Down to ${guard.rows} element (\`${one(guard.survivor)}\`) Delete, Shift Up and Shift`);
p(`Down report disabled ${JSON.stringify([guard.deleteDisabled, guard.shiftUpDisabled, guard.shiftDownDisabled])} and Delete carries the`);
p(`reason on the control (${JSON.stringify(one(guard.reason))}), so the refusal is stated rather than silent;`);
p(`the Delete pressed anyway reported ${JSON.stringify(one(guard.refusedWith))}. Re-adding through the same control left ${JSON.stringify(S6.order)} in the grid and`);
p(`${JSON.stringify(S6.stored)} on the server.`);
p();
if (S6.freed?.victim) {
  p(`The box already held all five information types when S6 opened, so the type to Add was made the way a`);
  p(`user makes one: Delete took \`${one(S6.freed.victim)}\` out at layout revision ${S6.freed.revision}, the`);
  // `adds` is the harness's count, not a list: len() would read a number as zero Add(s) and
  // understate the very round this paragraph exists to report.
  p(`palette offered it again, and the restore round then took ${Array.isArray(S6.adds) ? len(S6.adds) : (S6.adds ?? 0)} Add(s) through the same control.`);
  p(`Setup in the baseline was allowed to reopen the dialog through the menu; nothing in this row did.`);
  p();
}
const s6open = notesFor("S6").find((entry) => entry["shell vs server at S6 open"])?.["shell vs server at S6 open"];
const s6free = notesFor("S6").find((entry) => entry["grid after the freeing Delete"])?.["grid after the freeing Delete"];
const s6add = notesFor("S6").find((entry) => entry["sizes across the Add"])?.["sizes across the Add"];
const s6grown = notesFor("S6").find((entry) => entry["grid settled after the Add"])?.["grid settled after the Add"];
const s6steps = notesFor("S6").find((entry) => entry["restore adds"])?.["restore adds"];
if (s6open) {
  p(`The grid the shell rendered, beside the map the layout route held, before S6 touched either:`);
  p();
  p(`| element | as rendered | as read | on the server |`);
  p(`| --- | --- | --- | --- |`);
  const held = Object.fromEntries(s6open.server ?? []);
  for (const row of s6open.grid ?? []) p(`| ${one(row[0])} | ${one(row[1])} | ${one(row[2])} | ${one(held[row[0]] ?? "absent")} |`);
  p();
  p(`Rendered attribute and live property agreeing is the claim: a control the browser rewrote after the`);
  p(`render is the value a submit posts, and the CB-22 defect was exactly one remembered value reaching`);
  p(`every row of the stored map.`);
  p();
}
if (s6free || s6grown) {
  p(`Across the two list actions, the settled grid, the numbers it would post, and the layout:`);
  p();
  p(`| after | element | markup | settled |`);
  p(`| --- | --- | --- | --- |`);
  for (const [field, declared, shown] of s6free?.rows ?? []) p(`| the freeing Delete | ${one(field)} | ${one(declared)} | ${one(shown)} |`);
  for (const [field, declared, shown] of s6grown?.rows ?? []) p(`| the Add of \`${one(S6.added)}\` | ${one(field)} | ${one(declared)} | ${one(shown)} |`);
  p();
  p(`Total Width read ${s6free?.total ?? "not recorded"} after the Delete and ${s6grown?.total ?? "not recorded"} after the Add,`);
  p(`over Width controls named ${JSON.stringify(s6grown?.widthNames ?? ["not recorded"])}.`);
  p();
}
if (s6add) {
  p(`Add moved one line in and no others: the sizes the layout held for the elements already in the box went`);
  p(`${JSON.stringify(Object.entries(s6add.before ?? {}).map(([field, size]) => `${field}:${Array.isArray(size) ? size.join("x") : size}`))} ->`);
  p(`${JSON.stringify(s6add.after)}, the new element arriving at its documented default.`);
  p();
}
if (s6steps) {
  p(`| Add | dialog | stored revision | stored sizes |`);
  p(`| --- | --- | --- | --- |`);
  for (const step of s6steps) p(`| ${one(step[0])} | ${one(step[1])} | ${step[2]} | ${JSON.stringify(step[3])} |`);
  p();
}
p("## Survives a reload (S7)");
p();
p(`After a full reload of \`/app\` and re-entering the project, the chart painted ${listOf(S7.order)} at`);
p(`layout revision ${S7.revision}, each element at its stored size:`);
p();
p(`| element | stored size |`);
p(`| --- | --- |`);
for (const field of S7.order || []) p(`| ${one(field)} | ${px((S7.sizes || {})[field])} |`);
p();
p(`Reopening View > Chart Box Template listed the same order. Launcher re-entry was needed: ${S7.launcherReentry ? "yes" : "no"}.`);
p();
p("## Cancel writes nothing (S8)");
p();
p(`Width 333 typed on \`${one(S8.field)}\`, then Cancel. The layout route saw ${S8.writes} write(s) in total`);
p(`(the same count as before Cancel), the stored revision stayed ${S8.revision}, the painted order was unchanged`);
p(`(${S8.boxUnchanged}), and reopening the dialog showed ${S8.gridWidth} px for that row rather than the discarded`);
p(`draft. Cancel is a dismissal, not a partial save.`);
p();
p("## Reached from the Top Layout Toolbar (S9)");
p();
p(`Help's toolbar register carries the same command on the Top Layout Toolbar (pages.txt:3252-3253), so this`);
p(`row was scored on the rail control rather than on the menu row. The bar holds ${S9.model?.copies} copy/copies of`);
p(`it in group \`${one(S9.model?.group)}\`, labelled ${JSON.stringify(one(S9.model?.label))} with the tooltip`);
p(`${JSON.stringify(one(S9.model?.title))}, bound to \`${one(S9.model?.command)}\`, visible ${S9.model?.visible},`);
p(`disabled ${S9.model?.disabled}. Clicking it raised \`${one(S9.title)}\` - the same surface as the menu path,`);
p(`carrying headers Field Name / Width / Height / Selected, the Sample Box fieldset and all four list actions`);
p(`(${JSON.stringify(S9.actions)}), with the grid listing ${JSON.stringify(S9.fields)}: the order the layout route`);
p(`holds at revision ${S9.revision}. Opening it issued no write and Cancel left both the write count and the`);
p(`revision where they were (${S9.writesOnCancel} write(s), revision ${S9.revisionAfterCancel}). The rail label is`);
p(`CUBI's short form "Chart Box" against Help's "Chart Box Template"; the command, the surface and the behaviour`);
p(`are Help's, and the register says so on the toolbar row.`);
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
p("## What the run leaves behind");
p();
p(`The witness edits the demo project's own layout through the product, and the artifact says so rather than`);
p(`hand-restoring it: layout revision ${cleanup.revision} on \`${one(cleanup.layoutPath)}\` holds`);
p(`${JSON.stringify(cleanup.storedTemplate)} at ${JSON.stringify(cleanup.storedSizes)}. It started from`);
p(`${JSON.stringify(cleanup.baselineTemplate)}${cleanup.baselineHadStoredBox ? "" : " with no stored box at all"}.`);
p();
p("## What this evidence does not claim");
p();
p("Help introduces this dialog for another window too - pages.txt:29784-29785 describes it as the way to");
p("customize chart box content \"when you view information in the Activity Network\", and :3252-3253 carries the");
p("same command on the Top Layout Toolbar for \"Projects, Resources, Work Breakdown Structure\". This witness");
p("drives the WBS Chart View only, reached three ways: the View menu row, Help's chord, and the toolbar control");
p("(S9). The Activity Network window is not claimed and stays an untested surface. Help's rule that the");
p("row is disabled when a table or Gantt Chart is the active window is honoured at window level (the run reaches");
p("the chart through the real WBS navigation control), not per activity row.");
p("The five information types are CUBI's stored WBS fields, because the product draws one stored fact per line");
p("(pages.txt:7180: \"To change the displayed information, choose View, Chart Box Template, then an information");
p("type\"); the palette never offers a type the chart cannot draw.");

fs.writeFileSync(outPath, lines.join("\n") + "\n");
console.log(`wrote ${outPath}: ${scenarios.length} scenarios, ${reported.length} frames, ${len(art.apiCalls)} api calls, ${len(art.apiFailures)} api failures`);
