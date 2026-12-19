/**
 * CB-52 — proof that witness noise attribution separates deliberate refusals from real defects.
 *
 * The problem this instrument guards. `ci-witness-verdict.mjs` refuses any artifact whose `exceptions`,
 * `consoleErrors` or `apiFailures` array is non-empty. A harness that walks a negative path — Help's
 * suspend-date ordering, the WBS hierarchy-cycle refusal — makes the product log that refusal *on purpose*, so
 * the walk passes every scenario and the artifact is still refused. `apps/web/e2e/witness-boot.mjs` gained
 * `attributeWitnessNoise` for that: an entry is consumed against a claim the harness registers exactly where it
 * asserts the refusal, and the judged array keeps only what nobody claimed.
 *
 * That is one edit away from cheating. A helper that absorbed everything, or a harness that emptied its noise
 * array, would turn every negative-path walk green while proving nothing. So this instrument decides three
 * things and fails loudly on each:
 *
 *   1. decision table — `attributeWitnessNoise` over planted captures and claims, asserting the exact
 *      claimed/unclaimed/unused split, including the traps that would let one assertion excuse a failure it
 *      never claimed (activity ids that nest, a sub-resource route, another scenario, another status, a capture
 *      site that forgot the scenario field, claim capacity).
 *   2. the real gate — each synthetic artifact is handed to the untouched `ci-witness-verdict.mjs`, so the
 *      instrument measures the verdict CI would print rather than this file's opinion of it. An attributed run
 *      must exit 0, a leftover refusal must exit 1 naming the field, and the raw unattributed run must stay 1.
 *   3. harness wiring — for each converted harness: the capture site records the active scenario, every claim is
 *      pushed after the assertion that names its rule, the attribution runs before the stamp, and nothing clears
 *      a judged array by hand. Each rule is exercised against a planted mutant of the harness text, so a rule
 *      that stopped matching is caught instead of trusted.
 *
 * Usage: `node docs/qa/tools/v26-help-parity-audit/witness-noise-attribution.mjs`
 * Exit 0 = `NOISE ok ... red=0`. Exit 1 = a real red. Exit 2 = the instrument could not measure (a missing
 * file): measuring nothing never prints a pass.
 */

import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const selfPath = fileURLToPath(import.meta.url);
const ROOT = resolve(dirname(selfPath), "..", "..", "..", "..");
const BOOT = join(ROOT, "apps", "web", "e2e", "witness-boot.mjs");
const GATE = join(ROOT, "docs", "qa", "tools", "v26-help-parity-audit", "ci-witness-verdict.mjs");
const SHA = "0123456789abcdef0123456789abcdef01234567";
const A130 = "/api/projects/preview-rps-01/p6/activities/A130";

const rows = [];
let red = 0;
let mutantRows = 0;

function record(name, ok, detail) {
  rows.push({ name, ok: Boolean(ok), detail });
  if (!ok) red++;
  process.stdout.write(`${ok ? "  PASS" : "  FAIL"} ${name}${detail ? ` ${detail}` : ""}\n`);
}

for (const path of [BOOT, GATE]) {
  if (!existsSync(path)) {
    process.stdout.write(`NOISE ABORT missing=${path}\nHINT run this from a checkout; measuring nothing is not a pass.\n`);
    process.exit(2);
  }
}

const boot = await import(pathToFileURL(BOOT).href);
if (typeof boot.attributeWitnessNoise !== "function" || typeof boot.stampWitnessReport !== "function") {
  process.stdout.write("NOISE ABORT witness_boot_exports=missing\nHINT apps/web/e2e/witness-boot.mjs lost attributeWitnessNoise or stampWitnessReport.\n");
  process.exit(2);
}
const { attributeWitnessNoise, stampWitnessReport } = boot;

/** Entries as the harnesses record them: `{url, status, scenario}` for a response, `{text, scenario}` for console. */
const resp = (path, status, scenario) => ({ url: `http://127.0.0.1:4173${path}`, status, scenario });
const con = (text, scenario) => ({ text, scenario });
const dateClaims = (count = 1) => Array.from({ length: count }, (_, i) => i)
  .map((i) => ({ scenario: "08", status: 400, urlPath: A130, reason: `date rule ${i + 1} asserted in scenario 08` }));

/**
 * name, field, entries, claims, expected split, expected gate verdict.
 * `gate` is GREEN only when the judged array ends up empty, so the cases that must stay red are the evidence
 * that this is attribution and not erasure.
 */
const cases = [
  {
    name: "three asserted refusals consume three captured 400s",
    field: "apiFailures",
    entries: [resp(A130, 400, "08"), resp(A130, 400, "08"), resp(A130, 400, "08")],
    claims: dateClaims(3),
    expect: { claimed: 3, unclaimed: 0, unusedClaims: 0 },
    gate: "GREEN",
  },
  {
    name: "a fourth refusal nobody asserted stays unexplained",
    field: "apiFailures",
    entries: [resp(A130, 400, "08"), resp(A130, 400, "08"), resp(A130, 400, "08"), resp(A130, 400, "08")],
    claims: dateClaims(1),
    expect: { claimed: 1, unclaimed: 3, unusedClaims: 0 },
    gate: "RED",
    gateProblem: "apiFailures=3",
  },
  {
    name: "two refusals against three claims leaves one claim unused, and the artifact says so",
    field: "apiFailures",
    entries: [resp(A130, 400, "08"), resp(A130, 400, "08")],
    claims: dateClaims(3),
    expect: { claimed: 2, unclaimed: 0, unusedClaims: 1 },
    gate: "GREEN",
  },
  {
    name: "a claim cannot excuse the same error in another scenario",
    field: "consoleErrors",
    entries: [con("WBS mutation failed Error: WBS_HIERARCHY_CYCLE", "05")],
    claims: [{ scenario: "03", token: "WBS_HIERARCHY_CYCLE", reason: "wbs3-cycle-notice" }],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 1 },
    gate: "RED",
    gateProblem: "consoleErrors=1",
  },
  {
    name: "the hierarchy-cycle console line is consumed in the scenario that asserts the notice",
    field: "consoleErrors",
    entries: [con("WBS mutation failed Error: WBS_HIERARCHY_CYCLE\n    at Object.onWbsUpdate", "03")],
    claims: [{ scenario: "03", token: "WBS_HIERARCHY_CYCLE", reason: "wbs3-cycle-notice" }],
    expect: { claimed: 1, unclaimed: 0, unusedClaims: 0 },
    gate: "GREEN",
  },
  {
    name: "an unrelated console error in the claiming scenario is not absorbed",
    field: "consoleErrors",
    entries: [con("WBS mutation failed Error: WBS_HIERARCHY_CYCLE", "03"), con("TypeError: cannot read x", "03")],
    claims: [{ scenario: "03", token: "WBS_HIERARCHY_CYCLE", reason: "wbs3-cycle-notice" }],
    expect: { claimed: 1, unclaimed: 1, unusedClaims: 0 },
    gate: "RED",
    gateProblem: "consoleErrors=1",
  },
  {
    name: "activity ids that nest: a claim on A13 cannot consume A130's refusal",
    field: "apiFailures",
    entries: [resp("/api/projects/preview-rps-01/p6/activities/A130", 400, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: "/api/projects/preview-rps-01/p6/activities/A13", reason: "the activity-type rule" }],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 1 },
    gate: "RED",
    gateProblem: "apiFailures=1",
  },
  {
    name: "a sub-resource route is not the asserted route",
    field: "apiFailures",
    entries: [resp(`${A130}/links`, 400, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: A130, reason: "the date rule" }],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 1 },
    gate: "RED",
    gateProblem: "apiFailures=1",
  },
  {
    name: "a query string on the asserted path is still that route",
    field: "apiFailures",
    entries: [resp(`${A130}?fields=x`, 400, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: A130, reason: "the date rule" }],
    expect: { claimed: 1, unclaimed: 0, unusedClaims: 0 },
    gate: "GREEN",
  },
  {
    name: "a trailing slash on the recorded url is the same route",
    field: "apiFailures",
    entries: [resp(`${A130}/`, 400, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: A130, reason: "the date rule" }],
    expect: { claimed: 1, unclaimed: 0, unusedClaims: 0 },
    gate: "GREEN",
  },
  {
    name: "a claimed status of 400 does not excuse a 409",
    field: "apiFailures",
    entries: [resp(A130, 409, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: A130, reason: "the date rule" }],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 1 },
    gate: "RED",
    gateProblem: "apiFailures=1",
  },
  {
    name: "a capture site that omits the scenario field cannot be excused by a scenario claim",
    field: "apiFailures",
    entries: [{ url: `http://127.0.0.1:4173${A130}`, status: 400 }],
    claims: [{ scenario: "08", status: 400, urlPath: A130, reason: "the date rule" }],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 1 },
    gate: "RED",
    gateProblem: "apiFailures=1",
  },
  {
    name: "one claim with count 3 consumes three identical entries",
    field: "apiFailures",
    entries: [resp(A130, 400, "08"), resp(A130, 400, "08"), resp(A130, 400, "08")],
    claims: [{ scenario: "08", status: 400, urlPath: A130, count: 3, reason: "three refusals asserted" }],
    expect: { claimed: 3, unclaimed: 0, unusedClaims: 0 },
    gate: "GREEN",
  },
  {
    name: "an empty claim pool leaves every entry unexplained",
    field: "consoleErrors",
    entries: [con("WBS mutation failed Error: WBS_HIERARCHY_CYCLE", "03")],
    claims: [],
    expect: { claimed: 0, unclaimed: 1, unusedClaims: 0 },
    gate: "RED",
    gateProblem: "consoleErrors=1",
  },
  {
    name: "the judged field is a copy: attribution never mutates the harness's live capture array",
    field: "apiFailures",
    entries: [resp(A130, 400, "08"), resp(A130, 400, "08")],
    claims: dateClaims(1),
    expect: { claimed: 1, unclaimed: 1, unusedClaims: 0 },
    gate: "RED",
    gateProblem: "apiFailures=1",
  },
];

const gateRoot = mkdtempSync(join(tmpdir(), "cubi-noise-gate-"));

/** Run the untouched CI verdict gate over one report and return { code, out }. */
function verdictOn(report, label) {
  const dir = mkdtempSync(join(gateRoot, `${label}-`));
  writeFileSync(join(dir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const run = spawnSync(process.execPath, [GATE, dir, `--expect=${SHA}`], { encoding: "utf8" });
  if (run.error) {
    process.stdout.write(`NOISE ABORT gate_spawn=${run.error.message}\n`);
    process.exit(2);
  }
  return { code: run.status, out: `${run.stdout ?? ""}${run.stderr ?? ""}` };
}

function reportWith(field, entries, claims) {
  const report = {
    kind: "noise-attribution-fixture",
    gitHead: SHA,
    testedCodeSha: SHA,
    scenarios: [{ id: "01", name: "the fixture walk", status: "pass", at: "2026-12-19T00:00:00.000Z" }],
    exceptions: [],
    consoleErrors: [],
    apiFailures: [],
    [field]: entries,
  };
  const split = attributeWitnessNoise(report, field, claims);
  report.noiseClaims = { [field]: claims };
  report.noiseAttribution = { [field]: split };
  stampWitnessReport(report, report.scenarios);
  return { report, split, entries };
}

process.stdout.write(`\n[1] decision table over the shipped attributeWitnessNoise (${cases.length} cases, each also run through the CI gate)\n`);
for (const [index, testCase] of cases.entries()) {
  const { report, split, entries } = reportWith(testCase.field, testCase.entries, testCase.claims);
  const got = { claimed: split.claimed, unclaimed: split.unclaimed, unusedClaims: split.unusedClaims };
  const splitOk = ["claimed", "unclaimed", "unusedClaims"].every((key) => got[key] === testCase.expect[key]);
  const cap = testCase.field.charAt(0).toUpperCase() + testCase.field.slice(1);
  const rawKey = `raw${cap}`;
  const claimedKey = `claimed${cap}`;
  const unclaimedKey = `unclaimed${cap}`;
  const published = Array.isArray(report[rawKey]) && report[rawKey].length === entries.length
    && report[testCase.field].length === split.unclaimed
    && Array.isArray(report[claimedKey]) && report[claimedKey].length === split.claimed
    && Array.isArray(report[unclaimedKey]) && report[unclaimedKey] === report[testCase.field]
    && report[claimedKey].every((pair) => pair && pair.entry && typeof pair.claimedBy === "string");
  const verdict = verdictOn(report, `case-${index}`);
  const gateOk = testCase.gate === "GREEN"
    ? verdict.code === 0 && verdict.out.includes("VERDICT ok")
    : verdict.code === 1 && verdict.out.includes(`problems=[${testCase.gateProblem}]`);
  record(
    testCase.name,
    splitOk && published && gateOk,
    `split=${got.claimed}/${got.unclaimed}/${got.unusedClaims} want=${testCase.expect.claimed}/${testCase.expect.unclaimed}/${testCase.expect.unusedClaims}`
      + ` gate_exit=${verdict.code} want=${testCase.gate === "GREEN" ? 0 : 1} published=${published ? "raw+claimed+judged" : "MISSING"}`,
  );
}

process.stdout.write("\n[2] the untouched gate, the scenarios, and what attribution must never do\n");
{
  const raw = {
    kind: "noise-attribution-fixture",
    gitHead: SHA,
    testedCodeSha: SHA,
    scenarios: [{ id: "01", name: "the fixture walk", status: "pass", at: "2026-12-19T00:00:00.000Z" }],
    exceptions: [],
    consoleErrors: [],
    apiFailures: [resp(A130, 400, "08"), resp(A130, 400, "08"), resp(A130, 400, "08")],
  };
  stampWitnessReport(raw, raw.scenarios);
  const scenariosBefore = JSON.stringify(raw.scenarios);
  const before = verdictOn(raw, "raw-unattributed");
  record(
    "three deliberate 400s with no claim pool are refused exactly as before (apiFailures=3)",
    before.code === 1 && before.out.includes("problems=[apiFailures=3]"),
    `gate_exit=${before.code}`,
  );
  const { report } = reportWith("apiFailures", raw.apiFailures,
    [{ scenario: "08", status: 400, urlPath: A130, count: 3, reason: "three refusals asserted" }]);
  const after = verdictOn(report, "attributed");
  record(
    "attribution changes the noise array only, never a scenario, counter or status",
    after.code === 0 && JSON.stringify(report.scenarios) === scenariosBefore
      && report.passed === 1 && report.failed === 0 && report.status === "passed",
    `gate_exit=${after.code} status=${report.status} passed=${report.passed}`,
  );
  const mixed = reportWith("apiFailures", [resp(A130, 400, "08")],
    [{ scenario: "08", status: 400, urlPath: A130, reason: "asserted" }]);
  mixed.report.scenarios.push({ id: "02", name: "a scenario that failed", status: "fail", at: "2026-12-19T00:00:00.000Z" });
  stampWitnessReport(mixed.report, mixed.report.scenarios);
  const mixedRun = verdictOn(mixed.report, "mixed-red");
  record(
    "a failing scenario is still refused after attribution (the helper is not a verdict override)",
    mixedRun.code === 1 && mixedRun.out.includes("scenarios_not_passing fail=1")
      && !mixedRun.out.includes("apiFailures="),
    `gate_exit=${mixedRun.code} problems_cleaned=${mixedRun.out.includes("apiFailures=") ? "noise still named" : "noise gone, scenario named"}`,
  );
  const dirty = reportWith("apiFailures", [resp(A130, 400, "08")], []);
  dirty.report.exceptions.push("TypeError: leaked in the walk");
  stampWitnessReport(dirty.report, dirty.report.scenarios);
  const dirtyRun = verdictOn(dirty.report, "exception-red");
  record(
    "an exception is never attributable here, so a genuine crash stays refused",
    dirtyRun.code === 1 && dirtyRun.out.includes("exceptions=1"),
    `gate_exit=${dirtyRun.code}`,
  );
}

process.stdout.write("\n[3] the helper refuses to be used wrongly\n");
{
  const throws = (fn) => {
    try {
      fn();
      return false;
    } catch {
      return true;
    }
  };
  record("a field that was never captured throws instead of reporting a clean run",
    throws(() => attributeWitnessNoise({ kind: "x" }, "consoleErrors", [])), "");
  record("a non-array field throws",
    throws(() => attributeWitnessNoise({ consoleErrors: "oops" }, "consoleErrors", [])), "");
  record("a field name that is not a report field throws",
    throws(() => attributeWitnessNoise({ consoleErrors: [] }, "Console Errors", [])), "");
  record("an entry that is a bare string carries no scenario, so only an unscoped claim can take it",
    (() => {
      const scoped = attributeWitnessNoise({ consoleErrors: ["Error: WBS_HIERARCHY_CYCLE"] }, "consoleErrors",
        [{ scenario: "03", token: "WBS_HIERARCHY_CYCLE", reason: "scoped" }]);
      const open = attributeWitnessNoise({ consoleErrors: ["Error: WBS_HIERARCHY_CYCLE"] }, "consoleErrors",
        [{ token: "WBS_HIERARCHY_CYCLE", reason: "unscoped" }]);
      return scoped.claimed === 0 && scoped.unclaimed === 1 && open.claimed === 1;
    })(),
    "scoped=0 absorbed, unscoped=1 absorbed",
  );
  record("a claim that names only a scenario would absorb any error in it — so the harness gate forbids one",
    (() => {
      const split = attributeWitnessNoise({ consoleErrors: [con("TypeError: x", "03")] }, "consoleErrors",
        [{ scenario: "03", reason: "no token at all" }]);
      return split.claimed === 1 && split.unclaimed === 0;
    })(),
    "claimed=1 (helper is permissive on purpose; wiring rule is what stops it)",
  );
}

const SPECS = [
  {
    file: "wbs-cut-copy-paste-v26.mjs",
    field: "consoleErrors",
    claimsVar: "consoleClaims",
    pushSite: "consoleErrors.push({",
    claims: [{
      rule: "WBS_HIERARCHY_CYCLE",
      reason: "wbs3-cycle-notice asserts the hierarchy-cycle refusal Help documents",
      guard: "if (cycleStated)",
    }],
    // This harness claims a console line, so the refusal is named by `token:` — strip it and the claim would
    // absorb any error the scenario happened to produce.
    ownMutant: { name: "the claim stops naming the console token", apply: (t) => t.replace(/token: "WBS_HIERARCHY_CYCLE",\n\s*/, "") },
    orderPattern: /check\(\s*\n\s*"wbs3-cycle-notice",[\s\S]{0,240}?\n\s*\);/,
  },
  {
    file: "activity-suspend-resume-v26.mjs",
    field: "apiFailures",
    claimsVar: "apiClaims",
    pushSite: "apiFailures.push(",
    claims: [
      { rule: "SUSPEND_DATE_NOT_AFTER_ACTUAL_START", reason: "scenario 08 asserts 400 SUSPEND_DATE_NOT_AFTER_ACTUAL_START on the target activity" },
      { rule: "RESUME_DATE_WITHOUT_SUSPEND_DATE", reason: "scenario 08 asserts 400 RESUME_DATE_WITHOUT_SUSPEND_DATE on the target activity" },
      { rule: "RESUME_DATE_NOT_AFTER_SUSPEND_DATE", reason: "scenario 08 asserts 400 RESUME_DATE_NOT_AFTER_SUSPEND_DATE on the target activity" },
    ],
    ownMutant: { name: "the claim drops back to a substring url match", apply: (t) => t.replace(/urlPath: /g, "urlIncludes: ") },
    orderPattern: /assert\(rejected\.resumeWithoutSuspend[^\n]*\n/,
  },
];

/**
 * The first occurrence of a rule name that sits in an assertion.
 *
 * Scanning for any occurrence would let a rule that only ever appears in the claim's own reason string pass, so
 * the token must be found inside (or immediately around) an `assert(`/`check(` call. The window is on both sides
 * because a harness may compute the condition first and assert it on the next line, as the WBS notice check does.
 */
function assertionIndex(text, rule) {
  let at = text.indexOf(rule);
  while (at >= 0) {
    const around = text.slice(Math.max(0, at - 240), at) + text.slice(at, at + 240);
    if (/assert\(|check\(/.test(around)) return at;
    at = text.indexOf(rule, at + rule.length);
  }
  return -1;
}

function wiringFindings(text, spec) {
  const findings = [];
  const need = (ok, why) => { if (!ok) findings.push(why); };
  need(/import \{[^}]*attributeWitnessNoise[^}]*\} from "\.\/witness-boot\.mjs"/.test(text), "no_attribute_import");
  need(new RegExp(`const ${spec.claimsVar} = \\[\\];`).test(text), "no_claims_pool");
  const scenarioFn = text.match(/async function scenario\([\s\S]*?\n\}/);
  need(Boolean(scenarioFn) && /activeScenario = id;/.test(scenarioFn[0]), "scenario_not_tracked");
  need(Boolean(scenarioFn) && /finally \{[\s\S]*?activeScenario = null;/.test(scenarioFn[0]), "scenario_never_cleared");
  const pushIndex = text.indexOf(spec.pushSite);
  need(pushIndex >= 0, "capture_site_missing");
  if (pushIndex >= 0) {
    const window = text.slice(pushIndex, pushIndex + 400);
    need(/scenario: activeScenario/.test(window), "capture_drops_scenario");
  }
  const pushBlocks = [];
  const blockRe = new RegExp(`${spec.claimsVar}\\.push\\(\\{([\\s\\S]{0,500}?)\\}\\)`, "g");
  let block;
  while ((block = blockRe.exec(text))) pushBlocks.push(block[1]);
  need(pushBlocks.length >= spec.claims.length, `claims_never_pushed (${pushBlocks.length}/${spec.claims.length})`);
  const unnamed = pushBlocks.filter((body) => !/token:|urlPath:/.test(body)).length;
  need(unnamed === 0, `claim_without_a_refusal_token (${unnamed} of ${pushBlocks.length})`);
  for (const claim of spec.claims) {
    const claimAt = text.indexOf(claim.reason);
    need(claimAt >= 0, `claim_absent ${claim.rule}`);
    const ruleAt = assertionIndex(text, claim.rule);
    need(ruleAt >= 0, `rule_not_asserted ${claim.rule}`);
    need(ruleAt >= 0 && claimAt > ruleAt, `claim_not_after_assertion ${claim.rule}`);
    if (claim.guard) need(text.includes(claim.guard), `claim_guard_missing ${claim.rule}`);
  }
  const attrIndex = Math.max(
    text.indexOf(`${spec.field}: attributeWitnessNoise(`),
    text.indexOf(`attributeWitnessNoise(report, "${spec.field}"`),
    text.indexOf(`attributeWitnessNoise(summary, "${spec.field}"`),
  );
  const stampIndex = text.indexOf("stampWitnessReport(report, scenarios);") >= 0
    ? text.indexOf("stampWitnessReport(report, scenarios);") : text.indexOf("stampWitnessReport(summary, scenarios);");
  need(attrIndex >= 0, `no_attribution_call ${spec.field}`);
  need(stampIndex >= 0, `no_stamp_call ${spec.field}`);
  need(attrIndex >= 0 && stampIndex >= 0 && attrIndex < stampIndex, `attribution_after_stamp ${spec.field}`);
  need(/noiseClaims/.test(text), "claims_not_published");
  need(!/\.length = 0/.test(text) && !/\.splice\(0/.test(text), "judged_array_cleared_by_hand");
  need(!/urlIncludes/.test(text), "claim_uses_substring_url_field");
  return findings;
}

process.stdout.write("\n[4] harness wiring on this tree\n");
const wired = [];
for (const spec of SPECS) {
  const path = join(ROOT, "apps", "web", "e2e", spec.file);
  if (!existsSync(path)) {
    record(`${spec.file} present`, false, "missing on this tree");
    continue;
  }
  const text = readFileSync(path, "utf8");
  const findings = wiringFindings(text, spec);
  record(`${spec.file} wiring (${spec.field})`, findings.length === 0,
    findings.join(", ") || "import+scenario-track+capture-attr+claim-after-assert+attribute-before-stamp+published");
  wired.push({ spec, text, findings: findings.length });
}

process.stdout.write("\n[4b] controls — the pairing rules are capable of failing\n");
for (const { spec, text } of wired) {
  const fabricated = { ...spec, claims: [{ rule: "NO_RULE_ANYWHERE_IN_THIS_FILE", reason: spec.claims[0].reason }] };
  const invented = wiringFindings(text, fabricated);
  record(`${spec.file}: control — a claim naming a rule that appears nowhere is reported`,
    invented.includes("rule_not_asserted NO_RULE_ANYWHERE_IN_THIS_FILE"), `findings=${invented.length}`);
  const stripped = text.replace(spec.orderPattern, "");
  if (stripped === text) {
    record(`${spec.file}: control — deleting the assertion leaves the claim unsupported`, false,
      "the order pattern matched nothing, so the control never ran");
    continue;
  }
  const orphaned = wiringFindings(stripped, spec);
  const named = orphaned.filter((finding) => finding.startsWith("rule_not_asserted "));
  record(`${spec.file}: control — deleting the assertion leaves the claim unsupported`, named.length === 1,
    `findings ${orphaned.length} [${named.join(", ") || orphaned.slice(0, 3).join(", ")}]`);
}

process.stdout.write("\n[5] every wiring rule is exercised against a planted mutant\n");
const MUTANTS = [
  { name: "capture site stops recording the scenario", apply: (t) => t.replace(/scenario: activeScenario/g, "scenario: null") },
  { name: "the stamp moves above the attribution", apply: (t) => {
      const attr = t.match(/(?:judgedNoise = |[\w]+: )attributeWitnessNoise\([^)]*\)[,;]?/);
      const stamp = t.match(/stampWitnessReport\((?:report|summary), scenarios\);/);
      if (!attr || !stamp || attr.index > stamp.index) return t;
      return t.slice(0, attr.index) + t.slice(attr.index + attr[0].length)
        .replace(stamp[0], "") + stamp[0] + attr[0];
    } },
  { name: "claims are built but never pushed", apply: (t) => t.replace(/Claims\.push\(\{/g, "void ({") },
  { name: "the harness clears the judged array by hand", apply: (t) => `${t}\napiFailures.length = 0;\n` },
];

for (const { spec, text, findings } of wired) {
  for (const mutant of [...MUTANTS, ...(spec.ownMutant ? [spec.ownMutant] : [])]) {
    const mutated = mutant.apply(text);
    mutantRows++;
    if (mutated === text) {
      record(`${spec.file}: mutant "${mutant.name}"`, false, "the mutation is a no-op on this file, so the rule was never tested");
      continue;
    }
    const after = wiringFindings(mutated, spec);
    record(`${spec.file}: mutant "${mutant.name}" is caught`, after.length > findings,
      `findings ${findings} -> ${after.length} [${after.slice(0, 3).join(", ")}]`);
  }
}

process.stdout.write(`\nshared module exports: ${(() => {
  const bootText = readFileSync(BOOT, "utf8");
  const found = ["ensurePreview", "witnessGateStatus", "stampWitnessReport", "attributeWitnessNoise"]
    .filter((name) => new RegExp(`export (async )?function ${name}\\b`).test(bootText));
  return `${found.length}/4 [${found.join(", ")}]`;
})()}\n`);

rmSync(gateRoot, { recursive: true, force: true });

process.stdout.write(
  red === 0
    ? `NOISE ok cases=${cases.length} specs=${SPECS.length} mutants=${mutantRows} checks=${rows.length} red=0\n`
    : `NOISE FAIL red=${red} of ${rows.length} checks (cases=${cases.length} specs=${SPECS.length} mutants=${mutantRows})\n`,
);
for (const row of rows.filter((entry) => !entry.ok)) process.stdout.write(`  RED ${row.name} :: ${row.detail}\n`);
process.exit(red === 0 ? 0 : 1);
