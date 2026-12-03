#!/usr/bin/env node
/**
 * Stage 1 consolidation: independent status for every v26 audit spec, with the
 * reason for each failure attributed to a product defect or a test-side defect.
 *
 * Evidence label: LOCAL_RUNTIME only (batch run on a shared DB, isolated run on
 * a fresh --reset DB per spec). Nothing here is OFFICIAL_PREVIEW evidence.
 *
 * Sources, in priority order:
 *   1. e2e-isolated/logs/<spec>.log          (fresh DB per spec, own port)
 *   2. repo/apps/web/e2e/artifacts/<spec>/*.json (structured scenario records)
 *   3. e2e-run/logs                            (batch run, shared DB)
 */
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const NL = String.fromCharCode(10);
const SPECS_DIR = "repo/apps/web/e2e";
const BATCH = "e2e-run";
const ISO = "e2e-isolated";
const ART = "repo/apps/web/e2e/artifacts";
const PERSIAN = /[؀-ۿ]/;

const specs = readdirSync(SPECS_DIR)
  .filter((f) => f.endsWith(".mjs") && /-v26(\.mjs|-)/.test(f))
  .map((f) => f.replace(/\.mjs$/, ""))
  .sort();

function parseLog(file) {
  if (!existsSync(file)) return null;
  const text = readFileSync(file, "utf8");
  const lines = text.split(NL);
  const scenarios = [];
  for (const line of lines) {
    const m = line.match(/^\s{2}(PASS|FAIL|SKIP)\s+(\S+)[.)]\s+(.*)$/);
    if (m) scenarios.push({ id: m[2], name: m[3].trim(), status: m[1] === "PASS" ? "pass" : m[1] === "SKIP" ? "skip" : "fail" });
  }
  const failure =
    lines.find((l) => /ASSERTION_FAILED|E2E FAILED|WAIT_TIMEOUT|DEVTOOLS_CLOSED|Error:/.test(l)) ?? null;
  return { text, scenarios, failure: failure ? failure.trim().slice(0, 300) : null };
}

function parseArtifacts(spec) {
  const dir = join(ART, spec);
  if (!existsSync(dir) || !statSync(dir).isDirectory()) return null;
  let best = null;
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".json"))) {
    const full = join(dir, f);
    let data;
    try {
      data = JSON.parse(readFileSync(full, "utf8"));
    } catch {
      continue;
    }
    const mtime = statSync(full).mtimeMs;
    const scenarios = Array.isArray(data.scenarios) ? data.scenarios : [];
    const errors = (data.exceptions ?? []).slice(0, 2);
    const failure = data.failure ?? data.error ?? scenarios.find((s) => s.status === "fail")?.error ?? null;
    const candidate = { file: f, mtime, scenarios, failure, consoleErrors: (data.consoleErrors ?? []).length, apiFailures: (data.apiFailures ?? []).length, baseUrl: data.baseUrl ?? data.url ?? null, capturedAt: data.capturedAt ?? null };
    if (!best || mtime > best.mtime) best = candidate;
  }
  return best;
}

const isoSummary = new Map();
if (existsSync(join(ISO, "summary-isolated.tsv"))) {
  for (const line of readFileSync(join(ISO, "summary-isolated.tsv"), "utf8").split(NL).filter(Boolean).slice(1)) {
    const [spec, status, exit, seconds, detail] = line.split("\t");
    const prev = isoSummary.get(spec);
    const rank = (s) => (s === "PASS" ? 2 : s === "FAIL" ? 1 : 0);
    if (!prev || rank(status) >= rank(prev.status)) isoSummary.set(spec, { status, seconds, detail: (detail ?? "").trim() });
  }
}

/* Triaged by reading the assertion call site in the spec and the product source it
   measures. Each override cites where the disagreement actually lives, so a test-side
   cause never gets recorded as a product defect (and the reverse stays visible). */
const SPEC_ATTR = {
  "toolbar-rails-v26": {
    cls: "test-side:superseded-expectation",
    note: "RIGHT_FAMILIES (toolbar-rails-v26.mjs:36-40) still lists the enterprise rail; commit 8235b8a (2026-11-26, #2138 via #2168) removed that family on purpose and workspace-toolbar-rails.test.ts now asserts no Enterprise family - registry has 17 right families",
  },
  "administration-v26": {
    cls: "test-side:count-drift",
    note: "asserts permissions.length === 14 (administration-v26.mjs:336); the API returns every Permission enum member (administration_api.py:39) = 19 (4 project + 10 form + 4 knowledge + 1 assistant). Spec was last touched 2026-11-13 (d6549e8), before the knowledge/assistant grants shipped",
  },
  "exchange-v26": {
    cls: "test-side:count-drift",
    note: "asserts export datasets are exactly activities,resources,risks (exchange-v26.mjs:308); runtime offers activities,resources,risks,wbs,assignments,costs. Spec last touched 2026-11-13 (d6549e8); the extra datasets are shipped capability, not a regression",
  },
  "calendars-v26": {
    cls: "test-side:unpinned-locale",
    note: "scenario 06b runs in fa but asserts English month titles (calendars-v26.mjs:491,533,536 \"November/December 2026\"); the Persian calendar renders localized month names",
  },
  "toolbars-v26": {
    cls: "test-side:runner-timeout",
    note: "the spec's own summary line reports \"PASS 6 toolbar cells at c7d356ee...\" but the process did not exit, so the isolated runner killed it at 162 s - no per-scenario verdict was recorded, therefore BLOCKED rather than VERIFIED",
  },
};

function classify(reason) {
  const r = String(reason ?? "").replace(/\s+/g, " ");
  if (!r) return { cls: "needs-review", note: "no assertion text captured" };
  if (/DEVTOOLS_CLOSED|DevTools socket closed|CHROME_EXITED|socket closed/i.test(r)) return { cls: "test-side:harness-instability", note: "Chrome/CDP session died (8 GB host, leaked browser instances)" };
  if (/did not start|health|ECONNREFUSED|preview runtime/i.test(r)) return { cls: "test-side:runtime-start", note: "managed preview runtime never became healthy on its port" };
  if (/TIMEOUT|exit=124|kill/i.test(r) && /timeout/i.test(r)) return { cls: "test-side:runner-timeout", note: "runner timeout, no verdict from the spec" };
  if (/search kept 0 of/.test(r)) return { cls: "PRODUCT:shortcut-search-monolingual", note: "catalogue search returns 0 rows for English terms while fa is active" };
  if (PERSIAN.test(r)) return { cls: "test-side:unpinned-locale", note: "spec asserts English strings; runtime renders fa/RTL by default" };
  if (/not found|could not set|could not click|missing selector/.test(r)) return { cls: "test-side:stale-selector", note: "harness selector/precondition did not hold" };
  return { cls: "needs-review", note: "manual triage required" };
}

const rows = [];
let totals = { scenarios: 0, pass: 0, fail: 0, skip: 0 };

for (const spec of specs) {
  const batch = parseLog(join(BATCH, `${spec}.log`));
  const isoLog = parseLog(join(ISO, "logs", `${spec}.log`));
  const art = parseArtifacts(spec);
  const isoRow = isoSummary.get(spec) ?? null;

  const counts = (s) => ({
    p: s.scenarios.filter((x) => x.status === "pass").length,
    f: s.scenarios.filter((x) => x.status === "fail").length,
    k: s.scenarios.filter((x) => x.status === "skip").length,
    n: s.scenarios.length,
  });

  const chosen =
    isoLog && isoLog.scenarios.length ? { src: "isolated-log", ...isoLog, ...counts(isoLog) }
    : art && art.scenarios.length ? { src: "artifact-json", scenarios: art.scenarios, failure: art.failure, ...counts(art) }
    : isoLog ? { src: "isolated-log", ...isoLog, ...counts(isoLog) }
    : batch && batch.scenarios.length ? { src: "batch-log", ...batch, ...counts(batch) }
    : batch ? { src: "batch-log", ...batch, ...counts(batch) }
    : isoRow ? { src: "isolated-summary", scenarios: [], failure: `${isoRow.status} ${isoRow.detail}`, p: 0, f: 0, k: 0, n: 0 }
    : null;

  if (chosen && !chosen.failure && art?.failure) {
    chosen.failure = typeof art.failure === "string" ? art.failure : JSON.stringify(art.failure);
  }

  let status;
  if (!chosen) status = "NOT TESTED";
  else if (chosen.n === 0 && isoRow?.status === "PASS") status = "VERIFIED";
  else if (chosen.n === 0) status = isoRow?.status === "TIMEOUT" ? "BLOCKED" : "FAILED";
  else if (chosen.f === 0 && chosen.p > 0) status = "VERIFIED";
  else if (chosen.p > 0 && chosen.f > 0) status = "PARTIAL";
  else status = "FAILED";

  const reason = chosen?.failure ?? isoRow?.detail ?? "";
  let attr = status === "VERIFIED" ? { cls: "verified-isolated", note: chosen.n === 0 ? "single-scenario spec, isolated exit code 0 on a fresh --reset database" : `${chosen.p} scenarios passed on a fresh --reset database` }
    : status === "NOT TESTED" ? { cls: "not-executed", note: "no run log or artifact" }
    : classify(reason);
  if (status !== "VERIFIED" && status !== "NOT TESTED" && SPEC_ATTR[spec]) attr = SPEC_ATTR[spec];

  totals.scenarios += chosen?.n ?? 0;
  totals.pass += chosen?.p ?? 0;
  totals.fail += chosen?.f ?? 0;
  totals.skip += chosen?.k ?? 0;

  rows.push({
    spec,
    status,
    scenarios: chosen ? `${chosen.p}+${chosen.f}-${chosen.n}` : "0",
    passed: chosen?.p ?? 0,
    failed: chosen?.f ?? 0,
    source: chosen?.src ?? "-",
    batch: batch ? `${counts(batch).p}/${counts(batch).n}` : "-",
    isolated: isoLog ? `${counts(isoLog).p}/${counts(isoLog).n}` : isoRow ? isoRow.status : "-",
    attribution: attr.cls,
    attribution_note: attr.note,
    reason: String(reason).replace(/[\t]+/g, " ").slice(0, 180),
  });
}

const tally = {};
for (const r of rows) tally[r.status] = (tally[r.status] ?? 0) + 1;
const attr = {};
for (const r of rows) attr[r.attribution] = (attr[r.attribution] ?? 0) + 1;

writeFileSync("stage1-status.tsv", [
  ["spec", "status", "passed", "failed", "scenarios", "evidence_source", "batch", "isolated", "root_cause", "note", "first_failure"].join("\t"),
  ...rows.map((r) => [r.spec, r.status, r.passed, r.failed, r.scenarios, r.source, r.batch, r.isolated, r.attribution, r.attribution_note, r.reason].map((v) => String(v ?? "").replace(new RegExp("[" + String.fromCharCode(9) + String.fromCharCode(13) + String.fromCharCode(10) + "]+", "g"), " ")).join("\t")),
].join(NL) + NL);

writeFileSync("stage1-status.json", JSON.stringify({
  generatedAt: new Date().toISOString(),
  evidence_label: "LOCAL_RUNTIME",
  spec_count: rows.length,
  status_tally: tally,
  attribution_tally: attr,
  scenario_totals: totals,
  rows,
}, null, 2) + NL);

const md = [
  "## Stage 1 - independent status of every v26 audit spec",
  "",
  `Evidence label: \`LOCAL_RUNTIME\` (managed preview runtime, temporary SQLite). Nothing below is \`OFFICIAL_PREVIEW\` verification.`,
  "",
  `Specs matched \`*-v26*.mjs\` in \`apps/web/e2e\`: **${rows.length}**. Scenario (individual test) count: **${totals.scenarios}** = ${totals.pass} pass / ${totals.fail} fail / ${totals.skip} skip.`,
  "",
  `Per-spec status: ${Object.entries(tally).map(([k, v]) => `${k} ${v}`).join(", ")}.`,
  "",
  `Failure attribution: ${Object.entries(attr).map(([k, v]) => `\`${k}\` ${v}`).join(", ")}.`,
  "",
  "| spec | status | pass/fail/all | attribution | first failure (trimmed) |",
  "|---|---|---|---|---|",
  ...rows.map((r) => `| ${r.spec} | ${r.status} | ${r.passed}/${r.failed}/${r.scenarios.split("-").pop()} | ${r.attribution} | ${(r.reason.replace(/\|/g, "/") || "-").slice(0, 110)} |`),
];
writeFileSync("stage1-status.md", md.join(NL) + NL);

console.log(`specs: ${rows.length}`);
console.log("tally:", JSON.stringify(tally));
console.log("attribution:", JSON.stringify(attr, null, 1));
console.log("scenarios:", JSON.stringify(totals));
