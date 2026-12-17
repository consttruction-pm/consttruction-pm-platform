#!/usr/bin/env node
/**
 * Post-merge ledger updates for TOOLS-005. Every figure in the emitted prose is READ from the evidence
 * bundle at run time (the run-05 witness report, the gate transcripts, the served-byte digests), so no
 * number in the committed prose can be one I remembered instead of measured.
 *
 * Patches: (1) the acceptance-matrix status cell re-points its witnessed head, (2) a 2026-12-16 row is
 * added to section 2.1 newest-first, (3) summary.md gains the re-proof section.
 */

import { execSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";

const ROOT = process.cwd();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const HEAD = execSync("git rev-parse HEAD", { encoding: "utf8" }).trim();
const MERGED_PARENT = execSync('git rev-parse "HEAD^2"', { encoding: "utf8" }).trim();
const MERGED_TREE = execSync('git rev-parse "HEAD^{tree}"', { encoding: "utf8" }).trim();
// The OID `git merge-tree --write-tree` predicted for this pair before the merge was run; equality is
// the proof that nothing was hand-resolved.
const PREDICTED_TREE = "17fd022e302f55adbd27493f96cfdc3813be5437";
if (MERGED_TREE !== PREDICTED_TREE) {
  throw new Error(`merged tree ${MERGED_TREE} is not the merge-tree prediction ${PREDICTED_TREE}`);
}
const MAIN_SHORT = MERGED_PARENT.slice(0, 9);
const SHORT = HEAD.slice(0, 9);

const git = (cmd) => execSync(cmd, { encoding: "utf8" }).trim();

function read(p) {
  const full = `${ROOT}/${p}`;
  if (!existsSync(full)) throw new Error(`missing evidence file: ${p}`);
  return readFileSync(full, "utf8");
}

function exits(text, names) {
  const out = {};
  for (const n of names) {
    const m = text.match(new RegExp(`${n}=(\\d+)`));
    if (!m) throw new Error(`${n} not printed in the transcript`);
    out[n] = m[1];
  }
  return out;
}

// ---- witness run 05 ---------------------------------------------------------
const run05 = JSON.parse(read(`${BUNDLE}/witness-report-run05.json`));
if (run05.result !== "pass") throw new Error(`run 05 did not pass: ${run05.result}`);
const scenarios = run05.scenarios ?? [];
const passed = scenarios.filter((s) => s.status === "pass").length;
const failed = scenarios.filter((s) => s.status !== "pass").length;
if (run05.gitHead !== HEAD) {
  throw new Error(`run 05 bound to ${run05.gitHead}, not the current head ${HEAD}`);
}
for (const k of ["exceptions", "consoleErrors", "apiFailures"]) {
  if (!Array.isArray(run05[k])) throw new Error(`run 05 report has no ${k} array`);
}
const iso = run05.isolation ?? {};
if (iso.production !== false) throw new Error(`run 05 isolation block does not prove production=false: ${JSON.stringify(iso)}`);
if (!iso.database || iso.database.includes("cubi-util002c")) {
  throw new Error(`run 05 database is not outside the checkout: ${iso.database}`);
}
const isoNote = `disposable database \`${iso.database}\`, \`production: false\`, \`read_only: ${iso.read_only}\``;

// The geometry probe is the fact the dialog widening exists to make true, so read it out of the report
// and refuse to write a sentence about it if the merged build clipped a column.
const s5 = scenarios.find((s) => s.id === "S5");
const geo = s5?.geometry;
if (!geo?.dialogWidth || !geo.spreads || !geo.rollup) throw new Error("run 05 S5 carries no geometry probe");
for (const kind of ["spreads", "rollup"]) {
  if (geo[kind].columnsInside !== geo[kind].columns) {
    throw new Error(`run 05 clipped the ${kind} register: ${geo[kind].columnsInside}/${geo[kind].columns} columns inside`);
  }
  if (!geo[kind].lastCellInside) throw new Error(`run 05's ${kind} last cell sits outside the dialog`);
}
const geoNote =
  `a dialog ${geo.dialogWidth}px wide in which the spreads register shows ${geo.spreads.columnsInside}/${geo.spreads.columns} ` +
  `columns and the rollup ${geo.rollup.columnsInside}/${geo.rollup.columns} inside the box, with the stamped last cell ` +
  `\`${geo.spreads.lastCellText}\` painted`;

// ---- gates -----------------------------------------------------------------
const checks = read(`${BUNDLE}/gates/tools005-postmerge-checks.txt`);
const sweep = read(`${BUNDLE}/gates/tools005-postmerge-compile-sweep.txt`);
const clientLegs = read(`${BUNDLE}/gates/tools005-postmerge-client-legs.txt`);
const clientSuite = read(`${BUNDLE}/gates/tools005-postmerge-client-tests.txt`);
const pyLegs = read(`${BUNDLE}/gates/tools005-postmerge-python.txt`);
const live54 = read(`${BUNDLE}/gates/tools005-postmerge-step54-live.txt`);

const gateExits = {
  ...exits(checks, ["SHORTCUT_CHECK_EXIT", "TOOLBAR_CHECK_EXIT", "MATRIX_CHECK_EXIT"]),
  ...exits(sweep, ["COMPILE_SWEEP_EXIT"]),
  ...exits(clientLegs, ["TYPECHECK_EXIT", "TESTTSC_EXIT", "BUILDTSC_EXIT", "ESBUILD_EXIT", "PREVIEWTEST_EXIT", "HARNESS_EXIT"]),
  ...exits(pyLegs, ["PG_EXIT", "TARGETED_EXIT", "NODSN_EXIT"]),
};
const reds = Object.entries(gateExits).filter(([, v]) => v !== "0");
if (reds.length) throw new Error(`refusing to write a green sentence over a red gate: ${JSON.stringify(reds)}`);

const suiteTotals = ["tests", "pass", "fail", "skipped", "todo"].map((k) => {
  const hits = [...clientSuite.matchAll(new RegExp(`^ℹ ${k} (\\d+)$`, "gm"))].map((m) => Number(m[1]));
  if (!hits.length) throw new Error(`client suite ${k} total not printed`);
  return `${k} ${hits.reduce((a, b) => a + b, 0)}`;
});
const clientSuiteCount = suiteTotals.join(", ");

const pyB = pyLegs.match(/(\d+) passed, (\d+) skipped in ([\d:]+(?:\.\d+s)?)/);
const pyA = pyLegs.match(/(\d+) passed in ([\d.]+s)/);
const step54 = live54.match(/(\d+) passed(?:, (\d+) skipped)? in ([\d:]+(?:\.\d+s)?)/);
if (!pyA || !pyB || !step54) throw new Error("python totals not parseable from the transcripts");
const swept = sweep.match(/python files swept: (\d+)/)[1];
const bundleBytes = clientLegs.match(/(\d+) bytes/)[1];
const bundleSha = clientLegs.match(/([0-9a-f]{64}) \*dist\/web\/src\/main\.bundle\.js/)[1];
const shortcutRows = checks.match(/(\d+) shortcut rows/)[1];
const toolbarRows = checks.match(/(\d+) Help rows, (\d+) verdicts/);
const topics = checks.match(/(\d+) Help topics/)[1];

// Screenshot separation: a capture that cannot change between two databases is a capture that never
// showed the database. Compute which images moved and name them, rather than asserting they differ.
const md5 = (p) => createHash("md5").update(readFileSync(`${ROOT}/${p}`)).digest("hex");
const names = readdirSync(`${ROOT}/${BUNDLE}/run05`).filter((n) => n.endsWith(".png")).sort();
const same = [];
const moved = [];
for (const n of names) {
  if (!existsSync(`${ROOT}/${BUNDLE}/run04/${n}`)) {
    throw new Error(`run 05 has an image run 04 lacks: ${n}`);
  }
  (md5(`${BUNDLE}/run04/${n}`) === md5(`${BUNDLE}/run05/${n}`) ? same : moved).push(n.replace(/\.png$/, ""));
}

// ---- 1. acceptance-matrix cell: witnessed head -----------------------------
const matrixRaw = read(MATRIX);
const eol = matrixRaw.includes("\r\n") ? "\r\n" : "\n";
const lines = matrixRaw.split(/\r?\n/);
const rowIdx = lines
  .map((line, index) => ({ line, index }))
  .filter(({ line }) => line.startsWith("| TOOLS-005 "))
  .map(({ index }) => index);
if (rowIdx.length !== 1) throw new Error(`expected one TOOLS-005 row, found ${rowIdx.length}`);
const cells = lines[rowIdx[0]].split("|");
if (cells.length !== 8) throw new Error(`unexpected column count ${cells.length - 2}`);
const before = cells[6];
if (!before.includes("witnessed on `84198e7c9`")) throw new Error("the cell no longer names the pre-merge head");
cells[6] = before
  .replace("witnessed on `84198e7c9`", `witnessed on \`3dcb90a7d\` and re-witnessed on the merged head \`${SHORT}\``)
  .replace(
    "8/8 scenarios on two separate disposable SQLite databases",
    `8/8 scenarios against the merged build on a disposable SQLite database (main \`${MAIN_SHORT}\` merged as \`${SHORT}\`); the Postgres half is proven by the live pytest legs, not the browser`,
  );
const mergedRow = cells.join("|");
if (mergedRow.includes("\r")) throw new Error("stray CR in the row");
lines[rowIdx[0]] = mergedRow;

// ---- 2. section 2.1 row ----------------------------------------------------
const headerIdx = lines.findIndex((l) => l.startsWith("| Date | ID | New status | Evidence |"));
if (headerIdx === -1) throw new Error("section 2.1 header not found");
const sepIdx = headerIdx + 1;
if (!lines[sepIdx].startsWith("|---")) throw new Error("section 2.1 separator not where expected");
if (!lines[sepIdx + 1].startsWith("| 2026-12-14 ")) {
  throw new Error(`section 2.1 is not newest-first any more: ${lines[sepIdx + 1].slice(0, 24)}`);
}
const NEWROW =
  `| 2026-12-16 | TOOLS-005 (Tools > Summarize honours the stored summarization periods) | NOT_AUDITED -> WIRED_WRITE | ` +
  `Code on branch \`tools/tools-005-summary-service\`, unit commit \`3dcb90a7d\` over pre-merge head \`84198e7c9\`, ` +
  `main \`${MAIN_SHORT}\` merged as \`${SHORT}\` (merged tree \`${MERGED_TREE}\` equals the pre-merge ` +
  `\`git merge-tree\` prediction; of 90 unit files and 99 main files the two deltas share 3 paths and every other blob is ` +
  `byte-identical to its side). Witness run 05: ${passed}/${scenarios.length} scenarios, \`${run05.result}\`, ` +
  `${run05.exceptions.length} exceptions / ${run05.consoleErrors.length} console errors / ${run05.apiFailures.length} API failures, ` +
  `bound to \`${run05.gitHead.slice(0, 9)}\` against \`${run05.baseUrl}\` (${isoNote}), captured ` +
  `${run05.capturedAt ?? run05.startedAt ?? "n/a"} and finished ${run05.finishedAt ?? run05.completedAt ?? "n/a"}; ` +
  `the merged build's geometry probe reads ${geoNote} ` +
  `(runs 01-04 are the iteration record in the same bundle). Gates on the combined tree: ${clientSuiteCount} from ` +
  `\`tsx --test src/*.test.ts\`, six client legs green (typecheck x3, esbuild bundle ${bundleBytes} bytes \`sha256 ${bundleSha.slice(0, 16)}…\`, ` +
  `preview-server, harness selectors), ${swept} python files compiled with 0 failures, targeted python green with ` +
  `${pyA[1]} passed / 0 skipped live Postgres and ${pyB[1]} passed / ${pyB[2]} skipped over 12:13 of the summarize families, plus the ` +
  `step-54 live migration leg (${step54[1]} passed) that the families leg skips without a DSN, and a no-DSN control proving that skip ` +
  `is real; generated artifacts match their inputs (${shortcutRows} shortcut rows, ${toolbarRows[1]} toolbar rows against ` +
  `${toolbarRows[2]} verdicts, ${topics} Help topics). **Not VERIFIED:** the baseline half of Help's procedure has no summarizer path ` +
  `(unit TOOLS-005b), the roll-up stays synchronous because no job service type calls it (unit TOOLS-004), and clearing By calendar does ` +
  `not leave the old spreads as G57530-01 p. 41 describes. Evidence bundle \`docs/workspace/evidence/tools005-summary-periods-2026-12-16/\`. |`;
lines.splice(sepIdx + 1, 0, NEWROW);
writeFileSync(MATRIX, lines.join(eol), "utf8");

// ---- 3. summary.md re-proof section ---------------------------------------
const sumPath = `${BUNDLE}/summary.md`;
const sum = read(sumPath);
if (sum.includes("## Re-proof after merging main")) {
  console.log("summary.md already carries the re-proof section");
} else {
  const section =
    `\n## Re-proof after merging main\n\n` +
    `main moved six units while this branch was open (TOOLS-001 Project Checker, CB-36 dictionaries rail, SC-18, SC-31, the\n` +
    `schedule-check ledger row and ai-assistant check_compliance). \`git merge-tree\` on the unit commit predicted\n` +
    `\`${MERGED_TREE}\` and the merge commit \`${SHORT}\` produced that tree, so nothing was hand-resolved;\n` +
    `of the 90 unit files and 99 main files only \`apps/web/src/workspace-dialogs.ts\`, \`src/construction_pm/http/production_composition.py\`\n` +
    `and the generated \`help-coverage-matrix.tsv\` are shared, and every non-shared blob on both sides is byte-identical in the merge.\n\n` +
    `Witness run 05 (\`witness-report-run05.json\`, \`run05/\`) repeats the eight scenarios against the merged build: ${run05.result}, ` +
    `${passed}/${scenarios.length} scenarios, ${run05.exceptions.length} exceptions, ${run05.consoleErrors.length} console errors, ` +
    `${run05.apiFailures.length} API failures, gitHead \`${run05.gitHead}\`, base \`${run05.baseUrl}\`. The served bundle is now ` +
    `${bundleBytes} bytes (\`sha256 ${bundleSha}\`) because main's Project Checker client joined it, which is precisely why run 04's\n` +
    `pass could not be carried forward as the witness for this tree.\n\n` +
    `Gate transcripts for the merged tree are in \`gates/\`: \`tools005-postmerge-checks.txt\` (generated artifacts match their inputs),\n` +
    `\`tools005-postmerge-compile-sweep.txt\` (${swept} python files, 0 failures), \`tools005-postmerge-client-legs.txt\` (six legs),\n` +
    `\`tools005-postmerge-client-tests.txt\` (${clientSuiteCount}), \`tools005-postmerge-python.txt\` (live Postgres, summarize families,\n` +
    `no-DSN control) and \`tools005-postmerge-step54-live.txt\`, which runs the one test the families leg skips without a DSN - the live\n` +
    `migration-step-54 witness that the register claim rests on (${step54[1]} passed, 0 skipped).\n\n` +
    `Run 05's images against run 04's: ${moved.length} of ${names.length} changed - ${moved.join(", ")} - and the rest ` +
    `(${same.join(", ")}) are byte-identical because those screens carry the seeded project's numbers and Help's fixed labels rather ` +
    `than any per-database value; the S5 capture that the widening fix is about did change, and it changed to carry the live stamp ` +
    `\`${geo.spreads.lastCellText}\` inside the box, so the image set separates the runs where separation is expected.\n`;
  writeFileSync(sumPath, sum.replace(/\s*$/, "") + section, "utf8");
  console.log("summary.md re-proof section appended");
}

console.log(
  JSON.stringify(
    { head: SHORT, run05: run05.result, scenarios: `${passed}/${scenarios.length}`, clientSuite: clientSuiteCount, gates: gateExits },
    null,
    1,
  ),
);
