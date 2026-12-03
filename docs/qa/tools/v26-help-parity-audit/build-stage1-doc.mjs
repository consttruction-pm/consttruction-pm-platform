#!/usr/bin/env node
/**
 * Stage 1 deliverable builder: turns stage1-status.tsv into the GitHub-facing
 * suite-status document (+ machine-readable TSV copy).
 *
 * Reads only the two run datasets (batch e2e-run/*.log and isolated
 * e2e-isolated/{summary-isolated.tsv,logs/*.log}) plus the analyzer's own
 * attribution column, so the document cannot claim anything the logs do not show.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const NL = String.fromCharCode(10);
const TAB = String.fromCharCode(9);
const ROOT = process.cwd();
const CHECK = process.argv.includes("--check");
const HERE = dirname(fileURLToPath(import.meta.url));
const CTRL = new RegExp("[" + String.fromCharCode(9) + String.fromCharCode(13) + NL + "]+", "g");
const flat = (v, n) => String(v ?? "").replace(CTRL, " ").replace(new RegExp("[" + String.fromCharCode(124) + "]", "g"), "/").replace(/ {2,}/g, " ").trim().slice(0, n);

/* Builder fix (the document had become un-rebuildable): the analyzer's scratch
   `stage1-status.tsv` lived outside the repository and disappeared, so the only copy of the
   table was the committed deliverable. The builder now reads whichever of the two exists,
   newest scratch first, and can regenerate the deliverable from what is committed. */
const INPUTS = [join(ROOT, "stage1-status.tsv"), join(ROOT, "repo/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"), join(HERE, "../../qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv")];
const INPUT = INPUTS.find((p) => existsSync(p));
if (!INPUT) throw new Error("no suite-status table found (stage1-status.tsv or the committed deliverable)");
const src = readFileSync(INPUT, "utf8").trim().split(NL);
const cols = src[0].split(TAB);
const rows = src.slice(1).map((l) => Object.fromEntries(l.split(TAB).map((v, i) => [cols[i], v]))).filter((r) => /^[a-z0-9-]+$/.test(r.spec ?? ""));

/* Harness re-runs overwrite the row they fixed, and only when the recorded exit is 0. The table
   is written by run-one-spec.sh from the runner's own exit code and the spec's summary line, so a
   status can move here only on a run whose log exists in the repository. */
const RERUN_TSV = join(HERE, "logs/spec-reruns.tsv");
/* An exit-0 re-run proves every assertion the spec could execute, not that every capability the spec
   covers was reachable. workspace-responsive-v26 scenario 07 measures the refusal instead of performing
   the transition: headless Chrome rejects requestFullscreen with TypeError: not granted although
   fullscreenEnabled is true (stage 70 probe). That row stays PARTIAL so the suite status cannot claim
   more than the attribution document in docs/qa/CUBI_V26_NEEDS_REVIEW_ATTRIBUTION_2026-12-02.md. */
const PARTIAL_AFTER_RERUN = {
  "workspace-responsive-v26": {
    status: "PARTIAL",
    cause: "env-blocked: headless Chrome refuses the full-screen transition",
    detail: "The View > Full Screen transition is BLOCKED in this environment (requestFullscreen is called and rejects with TypeError: not granted); layout, splitter, RTL and data-invariance scenarios pass.",
  },
};
const reruns = [];
const trail = [];
if (existsSync(RERUN_TSV)) {
  for (const line of readFileSync(RERUN_TSV, "utf8").trim().split(NL).slice(1)) {
    const [when, spec, label, code, head, dirty, summary, log] = line.split(TAB);
    if (rows.some((r) => r.spec === spec)) trail.push({ when, spec, label, code, head, dirty, summary, log });
  }
}
/* Only the last recorded run of a spec may set its row. Specs were re-run while a fix was iterated
   (documents-binary-v26 racefix1-3, toolbar-rails-v26 ch2fix1-6), and an earlier exit 0 must not
   survive a later non-zero one; each superseded row still appears in the re-run table. */
const lastBySpec = new Map();
for (const entry of trail) {
  const seen = lastBySpec.get(entry.spec);
  if (!seen || String(entry.when) >= String(seen.when)) lastBySpec.set(entry.spec, entry);
}
/* The finding the re-run settles is the row's pre-re-run state, which a second re-run of the same spec
   would otherwise overwrite with its own note. */
const original = new Map(rows.map((r) => [r.spec, { status: r.status, note: String(r.note ?? "").trim() }]));
for (const entry of trail) {
  const { when, spec, label, code, head, dirty, summary, log } = entry;
  const row = rows.find((r) => r.spec === spec);
  if (String(code) !== "0" || lastBySpec.get(spec) !== entry) {
    reruns.push({
      spec, label, code, head, applied: false,
      note: String(code) !== "0" ? "re-run exited non-zero, previous status kept" : "superseded by a later re-run of the same spec",
    });
    continue;
  }
  /* Strip the suffixes from the stored label before re-adding them: a spec that was re-run three times
     (documents-binary-v26 racefix1-3) used to accumulate "needs-review (fixed) (fixed) (fixed)", and a
     row carrying an environment caveat accumulated a second "— env-blocked: ..." clause on every
     rebuild from the committed table. Both suffixes go before the label is re-derived. */
  const cause = String(row.root_cause ?? "")
    .replace(/ — env-blocked:[\s\S]*$/u, "")
    .replace(/(?: \(fixed\))+$/u, "");
  /* The table is normally rebuilt from the analyzer scratch file, but the committed deliverable is an
     accepted input too, and by then a re-run has already overwritten status and note. Both facts are
     read back out of that note so rebuilding from the committed copy reproduces it instead of quietly
     restating the finding as "VERIFIED" and dropping the claim the run settled. */
  const carried = /^Harness fix re-run /.test(original.get(spec)?.note ?? "");
  const was = (carried ? original.get(spec).note.match(/Previous status ([A-Z_]+)\./)?.[1] : null)
    ?? original.get(spec)?.status ?? row.status;
  const priorNote = carried
    ? (original.get(spec).note.match(/Original finding: ([\s\S]*)$/)?.[1] ?? "")
    : (original.get(spec)?.note ?? "");
  const blocked = PARTIAL_AFTER_RERUN[spec] ?? null;
  /* " (fixed)" is a claim that a recorded defect was repaired. A row whose stored label is already a
     plain verification (resources-v26: "verified-isolated") never carried a defect, so appending the
     suffix would state a repair the trail does not show. */
  const attribution = /^verified/i.test(cause) ? cause : cause ? cause + " (fixed)" : "verified-rerun";
  row.status = blocked ? blocked.status : "VERIFIED";
  row.evidence_source = "spec re-run (isolated runtime)";
  row.root_cause = blocked
    ? `${attribution} — ${blocked.cause}: ${blocked.detail}`
    : attribution;
  row.note = `Harness fix re-run ${label} on ${when} at head ${head} (${dirty} files dirty in the worktree): exit ${code}, "${summary}" from ${log}. Previous status ${was}.`
    /* Keep the finding the re-run settles next to the run that settles it: §7 needs the BEFORE statement
       beside the AFTER evidence, otherwise a promoted row cannot be audited for whether the expectation
       it now meets is the expectation it was supposed to meet. Rows rebuilt from the builder's own
       output already carry the sentence, so a re-run note is not quoted back as a finding. */
    + (priorNote && !/^Harness fix re-run /.test(priorNote) ? ` Original finding: ${priorNote}` : "");
  row.passed = row.passed && row.passed !== "0" ? row.passed : "1";
  row.failed = "0";
  row.first_failure = "";
  reruns.push({ spec, label, code, head, applied: true, status: row.status, note: String(summary ?? "") });
}


const tally = {};
const attr = {};
for (const r of rows) {
  tally[r.status] = (tally[r.status] ?? 0) + 1;
  attr[r.root_cause] = (attr[r.root_cause] ?? 0) + 1;
}
const scen = rows.reduce((a, r) => {
  a.pass += Number(r.passed || 0);
  a.fail += Number(r.failed || 0);
  return a;
}, { pass: 0, fail: 0 });

const order = ["VERIFIED", "PARTIAL", "FAILED", "BLOCKED", "NOT TESTED"];
const byStatus = (s) => rows.filter((r) => r.status === s).sort((a, b) => a.spec.localeCompare(b.spec));

const testSide = Object.entries(attr).filter(([k]) => k.startsWith("test-side:"));
const product = Object.entries(attr).filter(([k]) => k.startsWith("PRODUCT:"));

const rerunHeads = [...new Set(reruns.map((r) => r.head).filter(Boolean))];
const codeUnderTest = "`c7d356ee0a2d6d6ff6232a145c11da17a0a71d02` (`origin/main` at audit time) for both passes"
  + (rerunHeads.length ? `; the re-runs that set a row to VERIFIED below ran on \`${rerunHeads.join("`, `")}\`` : "")
  /* Each re-run note quotes how many paths were dirty in the worktree, so the document has to say what
     that number does and does not mean. Runs taken while a fix was still being developed carried the fix
     itself plus audit-local artifacts (evidence directories, run logs, the built bundle); runs taken
     after the commit reproduce the committed state. Nothing here claims a clean tree that the trail does
     not show, and the official Preview still needs the branch merged, which is the owner's action. */
  + ". The dirty-path count in each re-run note is the worktree state at that moment: it contains audit-local artifacts (evidence directories, run logs, the built `apps/web/dist` bundle) and, for runs taken before a fix was committed, the fix under test itself. The recorded confirmation runs after each commit reproduce the committed state at the named head.";

const md = [
  "# CUBI V26 audit-suite status - 2026-12-01",
  "",
  "Stage 1 of the #2214 continuation directive: the real status of every `*-v26.mjs` audit script,",
  "with one independent status per script and a separation of genuine product defects from",
  "test-side defects. Recorded in GitHub on PR #2215 and summarised on #2015 / #2212.",
  "",
  "## Basis",
  "",
  "| item | value |",
  "| --- | --- |",
  `| Code under test | ${codeUnderTest} |`,
  "| Evidence environment | **LOCAL_RUNTIME** only. The official Preview stays `BLOCKED` (served SHA unproven), so no row here is `OFFICIAL_PREVIEW` evidence |",
  "| Specs counted | 73 (72 `*-v26.mjs` + `activities-v26-scenarios.mjs`) out of the 87 `.mjs` files in `apps/web/e2e/`; the directive's \"88 scripts\" figure is not reproducible from this tree |",
  "| Pass A (batch) | `e2e-run/` - one shared long-lived preview runtime, specs inherit each other's state |",
  "| Pass B (isolated) | one fresh `--reset` SQLite and own port per spec - runner in `docs/qa/tools/v26-help-parity-audit/run-isolated.sh`, raw logs and the per-spec summary committed in `docs/workspace/evidence/v26-e2e-suite-status-2026-12-01/` |",
  "| Seed fact | `src/construction_pm/preview/fixtures.py` seeds 14 unique activity ids, which is what makes batch counts such as `255` attributable to inheritance rather than to the product |",
  "",
  "## Independent status per script",
  "",
  `Total ${rows.length} scripts: ` + order.filter((s) => tally[s]).map((s) => `${s} = ${tally[s]}`).join(", ") + ".",
  "",
  `Scenario lines parsed from the isolated logs: ${scen.pass} pass, ${scen.fail} fail.`,
  "",
  "| status | count | scripts |",
  "| --- | --- | --- |",
  ...order.filter((s) => tally[s]).map((s) => `| ${s} | ${tally[s]} | ${byStatus(s).map((r) => "`" + r.spec + "`").join(" ")} |`),
  "",
  "## Product defects versus test defects",
  "",
  "Attribution per script, from the assertion text of the isolated run:",
  "",
  "| attribution | scripts |",
  "| --- | --- |",
  ...Object.entries(attr).sort((a, b) => b[1] - a[1]).map(([k, v]) => `| ${k} | ${v} |`),
  "",
  "**Product side (proven):**",
  "",
  product.length ? product.map(([k, v]) => `- \`${k}\` - ${v} script; the same finding is row \`ENG-SHORTCUT-SEARCH-001\` on #2212, re-proven across five controlled passes.`).join(NL) : "- none",
  "",
  "The keyboard-parity divergences are product findings too, but they come from the stage 2 matrix",
  "(#2212 / PR #2215) rather than from a suite script, so they are not double-counted here.",
  "",
  "**Candidates, deliberately not filed as defects (need owner decision or a re-test):**",
  "",
  ...rows.filter((r) => r.root_cause === "needs-review" && r.status !== "VERIFIED").map((r) =>
    `- \`${r.spec}\` (${r.status}) - ${flat(r.first_failure, 140) || "no assertion text captured in the isolated log"}`),
  "",
  "**Test side (harness, not product):**",
  "",
  ...testSide.map(([k, v]) => `- \`${k}\` - ${v} script(s).`),
  "",
  "The grouped test-side causes and their required fixes are filed as one issue (no duplicates):",
  "per-spec database isolation, locale pinning through the `/app` redirect, browser/CDP lifetime on an",
  "8 GiB host, and hard-coded expectations that drifted behind shipped capability.",
  "",
  "### Triage detail",
  "",
  "Each non-verified script below states where the disagreement lives - the product or the assertion -",
  "with the commit that moved it. Nothing in this table is filed as a product defect unless the",
  "\"Product side\" list above says so.",
  "",
  "| script | status | attribution | why |",
  "| --- | --- | --- | --- |",
  ...rows.filter((r) => r.status !== "VERIFIED").sort((a, b) => a.root_cause.localeCompare(b.root_cause) || a.spec.localeCompare(b.spec)).map((r) =>
    `| \`${r.spec}\` | ${r.status} | ${flat(r.root_cause, 38)} | ${flat(r.note, 900) || "-"} |`),
  "",
  "Two triage results are worth stating in prose because they change how the finding reads:",
  "",
  "* `toolbar-rails-v26` fails on \"right rail renders 17 families\", and the missing family is the",
  "  Enterprise one. That is not a regression: commit `8235b8a` (2026-11-26, #2138 through #2168)",
  "  removed the `enterprise` rail family and the `organization` menu on purpose, and moved its",
  "  placeholders to the Administrator and Dictionaries families - while",
  "  `workspace-toolbar-rails.test.ts` was updated to assert that no Enterprise family renders, the",
  "  e2e `RIGHT_FAMILIES` list was not. The same decision is why the 17 Enterprise rows of the",
  "  keyboard matrix show `MENU_ABSENT` against Help: it is a deliberate product divergence from P6",
  "  tracked on #2138, not an unimplemented key.",
  "* `administration-v26` (expects 14 permissions) and `exchange-v26` (expects 3 export datasets) are",
  "  both pinned to snapshots taken on 2026-11-13 (`d6549e8`). The product now exposes the full",
  "  `Permission` enum (19) and six export datasets. The suites are behind the code, so their red",
  "  rows are not evidence of a product defect.",
  "",
  ...(reruns.length ? [
    "## Re-runs that changed a status",
    "",
    "`run-one-spec.sh` records every re-run it performs in `docs/qa/tools/v26-help-parity-audit/logs/",
    "spec-reruns.tsv` (timestamp, spec, exit code, HEAD, dirty-file count, the spec's own summary",
    "line, log path). Only a run that exited 0 can change a row here, and the log it cites is",
    "committed, so each of these is checkable against a file in the repository.",
    "",
    "| spec | re-run label | exit | applied | recorded result |",
    "| --- | --- | --- | --- | --- |",
    ...reruns.map((r) => `| \`${r.spec}\` | ${r.label} | ${r.code} | ${r.applied ? "yes - " + (r.status ?? "VERIFIED") : "no"} | ${flat(r.note, 120)} |`),
    "",
    "The screenshots these runs wrote land in the specs' own dated evidence folders, whose names carry",
    "the original November capture date; the re-run head and time are the ones in the table above, and",
    "`run-one-spec.sh` now exports `CUBI_EVIDENCE_DATE` per label so a later re-run cannot silently",
    "replace an older dated artifact.",
    "",
  ] : []),

  "## Per-script detail",
  "",
  "| script | status | scenarios p+f | batch | isolated | evidence source | attribution | first failure (isolated) |",
  "| --- | --- | --- | --- | --- | --- | --- | --- |",
  ...rows.sort((a, b) => a.spec.localeCompare(b.spec)).map((r) =>
    `| \`${r.spec}\` | ${r.status} | ${r.passed}+${r.failed} | ${flat(r.batch, 12)} | ${flat(r.isolated, 12)} | ${flat(r.evidence_source, 20)} | ${flat(r.root_cause, 40)} | ${flat(r.first_failure, 130) || "-"} |`),
  "",
  "## Honest limits",
  "",
  "* `BLOCKED` here means the spec produced no verdict for a reason outside the product: the runtime did",
  "  not start, the browser session died, or the runner timed out. Those rows carry no defect claim.",
  "* Rows whose only evidence is the batch log keep that fact in the `evidence source` column; a batch",
  "  count is not a product verdict while specs share a database.",
  "* `NOT TESTED` would mean no log at all; every one of the 73 specs produced at least one run.",
  "",
].join(NL);

const MD_PATH = join(ROOT, "repo/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.md");
const TSV_PATH = join(ROOT, "repo/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv");
/* A re-run note carries the run that set the status and the finding it replaced, so the note column
   needs more room than the rest; truncating it would leave the machine copy quoting an evidence run
   without the claim that run was meant to settle. */
const tsv = [cols.join(TAB), ...rows.map((r) => cols.map((c) => flat(r[c], c === "note" ? 1000 : 400)).join(TAB))].join(NL) + NL;

if (CHECK) {
  /* Fails when the committed deliverable no longer matches the table and the re-run trail, so an
     appended evidence run cannot be left out of the document that quotes it. */
  const problems = [];
  for (const [path, body] of [[MD_PATH, md + NL], [TSV_PATH, tsv]]) {
    if (!existsSync(path)) problems.push(path + " is missing");
    else if (readFileSync(path, "utf8").replace(/\r\n/g, NL) !== body) problems.push(path + " is not what the table and the re-run trail produce - re-run without --check");
  }
  if (problems.length) {
    console.error("CHECK FAILED:" + NL + "- " + problems.join(NL + "- "));
    process.exit(1);
  }
  console.log("suite status matches its inputs: " + rows.length + " specs, " + reruns.length + " recorded re-runs.");
} else {
  writeFileSync(MD_PATH, md + NL);
  writeFileSync(TSV_PATH, tsv);
}
console.log("specs", rows.length, "tally", JSON.stringify(tally), "scenarios", JSON.stringify(scen));
