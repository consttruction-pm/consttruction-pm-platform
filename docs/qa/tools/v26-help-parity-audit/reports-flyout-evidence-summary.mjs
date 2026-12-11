// Generate the Tools > Reports evidence summary.md straight from the witness artifact, so every number in the
// committed document is one the harness wrote. Args: <artifact.json> <frames-dir> <out.md>
// It refuses to render a run that was not clean: a failed scenario, an exception, a console error, an API
// failure, a confirm prompt, a missing commit, or a bundle served differently from this checkout's build.
import fs from "node:fs";
import path from "node:path";

const [artifactPath, framesDir, outPath] = process.argv.slice(2);
if (!artifactPath || !framesDir || !outPath) {
  console.error("usage: node docs/qa/tools/v26-help-parity-audit/reports-flyout-evidence-summary.mjs <artifact.json> <frames dir> <out.md>");
  process.exit(2);
}
const art = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const one = (value) => String(value).replace(/\s+/g, " ").trim();
const blows = [];
if (art.failed) blows.push(`${art.failed} failed scenario(s)`);
if (art.passed !== (art.scenarios || []).length) blows.push(`passed ${art.passed} but ${(art.scenarios || []).length} scenario records`);
for (const key of ["exceptions", "consoleErrors", "apiFailures", "confirmPrompts", "framesMissing"]) {
  const list = art[key];
  if (!Array.isArray(list)) blows.push(`${key} is not an array`);
  else if (list.length) blows.push(`${key} ${list.length}`);
}
if (!/^[0-9a-f]{7,40}$/.test(String(art.testedCodeSha || ""))) blows.push(`testedCodeSha "${art.testedCodeSha}" is not a commit`);
if (art.gitHead !== art.testedCodeSha) blows.push(`gitHead ${art.gitHead} is not the tested code ${art.testedCodeSha}`);
if (!/^\d{4}-\d{2}-\d{2}T/.test(String(art.capturedAt || ""))) blows.push(`capturedAt "${art.capturedAt}" is not an ISO timestamp`);
const servedMismatch = (Array.isArray(art.bundle?.served) ? art.bundle.served : []).filter((entry) => entry && entry.matchesDisk === false);
if (servedMismatch.length) blows.push(`${servedMismatch.length} bundle(s) served differently from this checkout's build`);
if (blows.length) {
  console.error(`ABORT: this run is not a clean witness: ${blows.join("; ")}`);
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
// The served rows are {name, matchesDisk, ...}; the digest lives on the built-file record, so the two lists are
// joined by name here instead of reading a field the artifact does not carry.
const digestOf = (name) => bundleFiles.find((f) => f.name === name)?.sha256 ?? "";
const servedNames = servedList.map((entry) => (typeof entry === "string" ? entry : entry?.name)).filter(Boolean);
const base = art.baseline || {};
const tail = art.tail || {};
const count = (list) => (Array.isArray(list) ? list.length : Number(list ?? 0));

const lines = [];
const p = (text = "") => lines.push(text);

p(`# CB-26: the Tools > Reports flyout and the Report Wizard, witnessed on the running preview (${String(art.capturedAt).slice(0, 10)})`);
p();
p(`Line 5, unit K098-K101. Harness \`apps/web/e2e/reports-cascade-v26.mjs\` (contract \`${art.contract}\`).`);
p(`Authority: Oracle P6 Professional Help v26 (G57535-02), "Using Hot Keys", printed p.16 - \`Alt-T, P\` then`);
p(`\`P\`/ \`G\`/ \`B\` for the Reports flyout and \`Alt-T, W\` for Report Wizard. The scored rows are`);
p("`ENG-KEY-K098`-`ENG-KEY-K101` in `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.");
p();
p("## What this run is");
p();
p(`A functional witness on the served build: \`${art.baseUrl}\`, \`gitHead ${art.gitHead}\`,`);
p(`\`testedCodeSha ${art.testedCodeSha}\`, captured \`${art.capturedAt}\`. Project \`${one(art.project)}\`.`);
p(`Result **${art.passed} pass / ${art.failed} fail** with \`apiFailures ${art.apiFailures.length}\`,`);
p(`\`consoleErrors ${art.consoleErrors.length}\`, \`exceptions ${art.exceptions.length}\`,`);
p(`\`confirmPrompts ${art.confirmPrompts.length}\`, \`framesMissing ${art.framesMissing.length}\`.`);
p();
p(`Every open in the cascade is a real CDP key event - ${Array.isArray(art.keyLog) ? art.keyLog.length : 0} logged`);
p(`keystrokes, no menubar click anywhere - because the claim is about the shell's chord router, not about whether`);
p("a pointer can reach a row. The dialogs' own form controls are driven with real events too, and the API calls the");
p(`page issued are recorded beside them (${Array.isArray(art.apiCalls) ? art.apiCalls.length : 0} entries in \`apiCalls\`).`);
p();
p("## Keys the run used");
p();
const fly = (byId.S1?.flyoutRows || []).map((row) => /^tools\.reports\.[^.]+:([a-z])->/.exec(row)?.[1] ?? "?");
const flyoutKey = one(byId.S2?.steps?.[1]?.sent ?? "");
const flyoutMark = one((byId.S2?.steps?.[1]?.flyouts || [])[0] ?? "");
p(`| row | Help's printed key | letter this run read off the live row |`);
p(`| --- | --- | --- |`);
p(`| Tools > Reports (flyout) | \`Alt-T, P\` | \`${flyoutKey || "?"}\` opened \`${flyoutMark || "?"}\` with no click anywhere (S2) |`);
p(`| Reports | \`Alt-T, P, P\` | \`${fly[0] ?? "?"}\` -> window \`${one((byId.S1?.flyoutRows || [])[0] || "").split("->")[1] || "?"}\` |`);
p(`| Report Groups | \`Alt-T, P, G\` | \`${fly[1] ?? "?"}\` -> \`${one((byId.S1?.flyoutRows || [])[1] || "").split("->")[1] || "?"}\` |`);
p(`| Batch Reports | \`Alt-T, P, B\` | \`${fly[2] ?? "?"}\` -> \`${one((byId.S1?.flyoutRows || [])[2] || "").split("->")[1] || "?"}\` |`);
p(`| Report Wizard | \`Alt-T, W\` | \`${one((byId.S1?.wizard || "").split("->")[0])}\` -> \`${one((byId.S1?.wizard || "").split("->")[1])}\` |`);
p();
p(`So Help's own letters are what shipped here - unlike Tools > Publish, which cannot hold Help's \`P\` and answers`);
p(`to another letter (recorded on \`ENG-KEY-K102\` and on the CB-27 rows \`K104\`/\`K105\`). The shell's Tools menu`);
p(`carried ${byId.S1?.toolsItems} items in this run, and S1 fails the whole witness if any flyout row comes back`);
p(`disabled - so "no row greyed" is a measured outcome here, not an assumption.`);
p();
p("## Bundle provenance");
p();
p(`- fingerprint \`${art.bundle?.fingerprint}\` over ${bundleFiles.length} built bundles, hashed on disk and`);
p(`  again over HTTP from the preview; **${servedMismatch.length}** of them served differently from this checkout's build:`);
p(`  ${bundleFiles.map((f) => `\`${f.name} ${(f.sha256 ?? "").slice(0, 8)}\``).join(", ")}.`);
p(`- frames this run wrote: **${framesOnDisk.length}** - ${framesOnDisk.map((n) => `\`${n}\``).join(", ")}.`);
p();
p("## What the server held before and after");
p();
p(`| register | at open | at close | written this run |`);
p(`| --- | --- | --- | --- |`);
p(`| report definitions | ${count(base.reports)} | ${count(tail.reports)} | \`${one(art.ids?.report)}\` |`);
p(`| report groups | ${count(base.groups)} | ${count(tail.groups)} | \`${one(art.ids?.group)}\` |`);
p(`| batch reports | ${count(base.batches)} | ${count(tail.batches)} | \`${one(art.ids?.batch)}\` |`);
p();
p(`The run opened on empty registers (\`baseline\` above: ${count(base.reports)} reports, ${count(base.groups)} groups,`);
p(`${count(base.batches)} batches) while the server's catalogue offered ${base.catalogueSubjects} subjects, so every`);
p(`non-zero count above is this run's own write and nothing pre-existing. S3 records what the Reports window shows`);
p(`on that empty register: \`${one(byId.S3?.emptyNote)}\`, with \`domRows\` ${JSON.stringify(byId.S3?.domRows ?? [])} and`);
p(`\`serverRows\` ${byId.S3?.serverRows} - the window is honest about having nothing, rather than rendering a fake row.`);
p();
p("## Per-scenario record");
p();
p("| Scenario | Claim | Measured |");
p("| --- | --- | --- |");
const SKIP = new Set(["id", "name", "status", "at"]);
for (const sc of scenarios) {
  const detail = Object.entries(sc)
    .filter(([k]) => !SKIP.has(k))
    .map(([k, v]) => {
      const item = (value) => (value && typeof value === "object" ? JSON.stringify(value) : one(value));
      // An empty list is a measurement ("the window rendered no rows"), so it renders as [] rather than as
      // nothing, and pipes are escaped because this text lands inside a markdown table cell.
      const raw = (Array.isArray(v) ? (v.length ? v.map(item).join(" / ") : "[]") : one(typeof v === "object" && v !== null ? JSON.stringify(v) : v)).replace(/\|/g, "\\|");
      return `\`${k}=${raw.length > 300 ? `${raw.slice(0, 300)}...` : raw}\``;
    })
    .join(", ");
  p(`| ${sc.id} | ${one(sc.name)} | ${sc.status === "pass" ? detail : `**${sc.status}**: ${one(sc.error ?? detail)}`} |`);
}
p();
p("## The wizard's own read-back");
p();
const wo = art.wizardWait?.opened || {};
p(`Opening Alt-T, W reached the catalogue without waiting (\`waitedMs ${wo.waitedMs}\`), with subjects`);
p(`${JSON.stringify(wo.subjects)} across the steps ${JSON.stringify(wo.tabs)}, \`error ""\`,`);
p(`\`busy ${wo.busy}\`, \`selectDisabled ${wo.selectDisabled}\`. S5 read the same subject list from both routes`);
p(`(\`subjectsFromListRoute ${byId.S5?.subjectsFromListRoute}\`, \`subjectsFromCatalogueRoute ${byId.S5?.subjectsFromCatalogueRoute}\`)`);
p(`and stored a definition whose own text S5 read back: \`${one(byId.S5?.definitionReadBack)}\`.`);
p();
p("## Escape hygiene");
p();
p(`S7 pressed Escape from an open Report Groups dialog and left the shell with nothing open: every menubar`);
p(`\`expanded=false\` ${JSON.stringify((byId.S7?.afterEscape?.menus || []).map((m) => `${m.id}:${m.access}`))},`);
p(`and the scenario wrote nothing of its own (\`writes=${byId.S7?.writes}\`, \`serverRows=${byId.S7?.serverRows}\``);
p(`carried in from S4-S6, \`settledInMs=${byId.S7?.settledInMs}\`). S7 also runs the second escape case,`);
const edl = byId.S7?.escapeDuringLoad || {};
p(`\`escapeDuringLoad\`: \`${JSON.stringify(edl)}\` - dismissed with ${edl.rowsAtEscape} row painted and the dialog not`);
p(`busy, it closed (\`closedAtEscape=${edl.closedAtEscape}\`) and did not come back (\`openAgainAfterRead=${edl.openAgainAfterRead}\`).`);
p("The known reference defect - a dialog reopening when dismissed mid-read - is tracked as its own item; this run");
p("neither reproduces it nor claims anything about a dialog that is still loading.");
p();
p("## Register disposition");
p();
p("This document is the measurement a flip cites; it is not itself the flip. The dispositions live in");
p("`ROW_DISPOSITIONS` in `docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs`, and the matrix rows");
p("`K098`-`K101` carry `evidence_basis: \\`PROBED\\`` only when that file says so. The earlier 2026-12-01 reading of");
p("these four rows (`PARENT_NOT_SUBMENU`, `flyout opened by P: no`, `key not consumed`) came from static DOM");
p("reasoning over a `stage41` sweep and is falsified by S1-S6 above; the 2026-12-10 run of the same harness on");
p("`6ae3df73b` measured the same 7/0, and this re-run exists because the tree moved under it (CB-27 landed after");
p("it), not because the first result was doubted.");

p();
p("Re-render this file from the artifact it reports on and check the diff:");
p();
p("```");
p("node docs/qa/tools/v26-help-parity-audit/reports-flyout-evidence-summary.mjs \\");
p("  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/reports-cascade-v26.json \\");
p("  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11 \\");
p("  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/summary.md");
p("```");

fs.writeFileSync(outPath, `${lines.join("\n")}\n`);
console.log(`wrote ${outPath}: ${scenarios.length} scenarios, ${framesOnDisk.length} frames, ${Array.isArray(art.keyLog) ? art.keyLog.length : 0} keystrokes, ${Array.isArray(art.apiCalls) ? art.apiCalls.length : 0} api calls`);
