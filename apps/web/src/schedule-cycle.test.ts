import assert from "node:assert/strict";
import test from "node:test";

import {
  cachedAuthoritativeScheduleRun,
  extractScheduleCheck,
  extractScheduleCompleteness,
  filterScheduleReferences,
  renderScheduleCheck,
  renderSchedulePopulation,
  runAuthoritativeSchedule,
  schedulePopulationLabels,
  type ScheduleCodeReferenceCatalog,
} from "./schedule-cycle.js";
import type { ApiResult, ApiTransport } from "./client.js";

const catalog: ScheduleCodeReferenceCatalog = {
  contract_version: "schedule-code-reference.v1",
  reference_version: "0.8.7",
  as_of: "2026-10-23",
  summary: {
    requirement_count: 2,
    formula_count: 1,
    option_count: 1,
    option_status: { mapped_unverified: 1, known_gap: 0, not_inventoried: 0 },
    option_registry_valid: true,
    requirement_status: { mapped_unverified: 1, known_gap: 1, not_inventoried: 0 },
    documentation_review: {},
    parity_claimed_complete: false,
  },
  requirements: [
    {
      id: "SCH-001", area: "Scheduling / CPM", feature: "Early dates",
      description: "Calculate early start and finish from immutable inputs.",
      options: ["Data Date", "Schedule mode"], status: "mapped_unverified",
      known_gap: "", acceptance_evidence: [],
    },
    {
      id: "RES-001", area: "Resources", feature: "Resource leveling",
      description: "Respect resource calendars and effective capacity.",
      options: ["Capacity", "Priority"], status: "known_gap",
      known_gap: "Persistent capacity facts are not yet wired to the production query.",
      acceptance_evidence: [],
    },
  ],
  option_reference_version: "0.9.2",
  option_reference_as_of: "2026-10-23",
  formulas: [
    {
      id: "FRM-TF-001", feature: "Total Float",
      algorithm: "Selected late boundary minus early boundary.",
      inputs: ["early start", "late start"], options: ["Start Float", "Finish Float"],
      calendar_rules: "Use the project calculation calendar.", edge_cases: [],
      status: "unverified", known_gap: "",
    },
  ],
  options: [
    {
      id: "OPT-SCH-001", requirement_id: "SCH-001", area: "Scheduling / CPM",
      menu_path: "Schedule > Options", name: "Total Float calculation",
      values: ["Start Float", "Finish Float"], behavior: "Selects which early/late boundary drives float.",
      inputs: ["Early Start", "Late Start"], outputs: ["Total Float"],
      status: "mapped_unverified", known_gap: "",
      implementation_mapping_count: 2, regression_test_count: 1,
    },
  ],
  schedule_options_schema: [],
};

test("reference explorer searches feature, option and gap text", () => {
  const byOption = filterScheduleReferences(catalog, "data date", "all", "all");
  assert.deepEqual(byOption.requirements.map((item) => item.id), ["SCH-001"]);
  assert.deepEqual(byOption.formulas, []);

  const byGap = filterScheduleReferences(catalog, "persistent capacity", "all", "all");
  assert.deepEqual(byGap.requirements.map((item) => item.id), ["RES-001"]);
});

test("reference explorer filters evidence status and area separately", () => {
  const knownGaps = filterScheduleReferences(catalog, "", "known_gap", "all");
  assert.deepEqual(knownGaps.requirements.map((item) => item.id), ["RES-001"]);
  assert.deepEqual(knownGaps.formulas, []);
  assert.deepEqual(knownGaps.options, []);

  const resourceOnly = filterScheduleReferences(catalog, "", "all", "Resources");
  assert.deepEqual(resourceOnly.requirements.map((item) => item.id), ["RES-001"]);
  assert.deepEqual(resourceOnly.formulas, []);
  assert.deepEqual(resourceOnly.options.map((item) => item.id), []);
});

test("reference explorer can show formula-only results", () => {
  const result = filterScheduleReferences(catalog, "total float", "all", "all", "formulas");
  assert.deepEqual(result.requirements, []);
  assert.deepEqual(result.formulas.map((item) => item.id), ["FRM-TF-001"]);
  const optionResult = filterScheduleReferences(catalog, "total float", "all", "all", "options");
  assert.deepEqual(optionResult.options.map((item) => item.id), ["OPT-SCH-001"]);
  assert.deepEqual(optionResult.requirements, []);
  assert.deepEqual(optionResult.formulas, []);
});

const checkLabels = {
  checkTitle: "Schedule check",
  checkIntro: "Explicit checks.",
  checkRerunHint: "Re-run after fixes.",
  checkScope: "Scope",
  checkTotal: "Findings",
  checkErrors: "Errors",
  checkWarnings: "Warnings",
  checkInfo: "Info",
  checkRule: "Condition",
  checkSeverity: "Severity",
  checkCount: "Count",
  checkFindings: "Affected facts",
  checkNoFindings: "No findings.",
  checkOpenActivity: "Open activity",
  checkNotAnalysed: "Analyses that did not run",
  severityError: "Error",
  severityWarning: "Warning",
  severityInfo: "Info",
  ruleNegativeFloat: "Negative total float",
  ruleOpenStart: "No predecessor",
  ruleOpenFinish: "No successor",
  ruleActivityConstraint: "Activity constraint",
  ruleMandatoryConstraint: "Mandatory constraint",
  ruleNegativeLag: "Negative relationship lag",
  rulePositiveLag: "Positive relationship lag",
  ruleLongLag: "Long relationship lag",
  ruleNonFinishToStart: "Non Finish-to-Start relationship",
  ruleOutOfSequence: "Out of sequence progress",
  ruleDanglingStart: "Dangling start",
  ruleDanglingFinish: "Dangling finish",
  ruleInvalidProgressDate: "Invalid progress date",
  ruleLargeFloat: "Large total float",
  ruleLargeDuration: "Large remaining duration",
  ruleResourceCost: "No resource, role or expense assigned",
  ruleLateActivities: "Scheduled later than its baseline or planned finish",
  ruleMissingBaseline: "No row in the assigned baseline",
  ruleBaselineExecutionIndex: "Baseline work not completed by the data date",
};

const checkDocument = {
  schedule_check: {
    contract_version: "p6-schedule-check.v1",
    kind: "schedule_check",
    scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 4 },
    snapshot_id: "SNAP-1",
    snapshot_hash: "a".repeat(64),
    calculation_run_identity: "b".repeat(64),
    counts: { total: 2, ERROR: 0, WARNING: 1, INFO: 1 },
    rules: [
      { rule_id: "NEGATIVE_FLOAT", severity: "WARNING", count: 0 },
      { rule_id: "OPEN_START", severity: "WARNING", count: 1 },
      { rule_id: "OPEN_FINISH", severity: "WARNING", count: 0 },
      { rule_id: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 1 },
      { rule_id: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 0 },
      { rule_id: "NEGATIVE_LAG", severity: "INFO", count: 0 },
      { rule_id: "POSITIVE_LAG", severity: "INFO", count: 0 },
      { rule_id: "LONG_LAG", severity: "WARNING", count: 0 },
      { rule_id: "NON_FINISH_TO_START", severity: "INFO", count: 0 },
      { rule_id: "OUT_OF_SEQUENCE", severity: "WARNING", count: 0 },
      { rule_id: "DANGLING_START", severity: "WARNING", count: 0 },
      { rule_id: "DANGLING_FINISH", severity: "WARNING", count: 0 },
    ],
    // Declared but unrunnable: the engine leaves the rule out of `rules` and says why here.
    not_run: [
      { rule_id: "INVALID_PROGRESS_DATE", reason: "no data date is set, so Help's progress-date cases have no reference date" },
    ],
    findings: [
      {
        rule_id: "OPEN_START",
        severity: "WARNING",
        message: "activity A100 has no predecessor",
        activity_id: "A100",
        relationship_id: null,
        constraint_id: null,
        details: { predecessor_count: 0 },
      },
      {
        rule_id: "ACTIVITY_CONSTRAINT",
        severity: "INFO",
        message: "activity A140 carries START_NO_EARLIER_THAN on 2026-10-20",
        activity_id: "A140",
        relationship_id: null,
        constraint_id: null,
        details: { constraint_types: "START_NO_EARLIER_THAN", constraint_dates: "2026-10-20", constraint_count: 1 },
      },
    ],
  },
};

test("schedule check document is parsed as returned by the server", () => {
  const check = extractScheduleCheck(checkDocument);
  assert.ok(check);
  assert.equal(check.total, 2);
  assert.deepEqual(check.counts, { error: 0, warning: 1, info: 1 });
  assert.equal(check.rules.length, 12);
  assert.equal(check.rules[0].count, 0);
  assert.equal(check.findings[1].activityId, "A140");
  assert.equal(check.findings[1].details.constraint_types, "START_NO_EARLIER_THAN");
  assert.equal(check.findings[1].details.constraint_dates, "2026-10-20");
  assert.equal(check.snapshotId, "SNAP-1");
  assert.deepEqual(check.scope, { projectId: "P-1", projectRevision: 4 });
  assert.deepEqual(check.notRun, [
    { ruleId: "INVALID_PROGRESS_DATE", reason: "no data date is set, so Help's progress-date cases have no reference date" },
  ]);
  // A server older than the census answers without the key, and nothing ran unreported.
  const before: Record<string, unknown> = { ...checkDocument.schedule_check };
  delete before.not_run;
  assert.equal(extractScheduleCheck({ schedule_check: before })!.notRun.length, 0);
  // No `analysed` key on a rule means that rule read the block's whole population.
  assert.equal(check.rules[1].analysed, null);
  const shrunk = {
    schedule_check: {
      ...checkDocument.schedule_check,
      population: { activities: 100, relationships: 200 },
      rules: checkDocument.schedule_check.rules.map((rule) =>
        rule.rule_id === "OPEN_START" || rule.rule_id === "NEGATIVE_LAG"
          ? { ...rule, analysed: 12 }
          : rule,
      ),
    },
  };
  const parsed = extractScheduleCheck(shrunk)!;
  assert.equal(parsed.rules.find((rule) => rule.ruleId === "OPEN_START")!.analysed, 12);
  assert.equal(parsed.rules.find((rule) => rule.ruleId === "OPEN_FINISH")!.analysed, null);
  // A base that cannot hold its own count is a server that drifted, not a number to divide by.
  assert.throws(
    () =>
      extractScheduleCheck({
        schedule_check: {
          ...checkDocument.schedule_check,
          rules: [{ rule_id: "OPEN_START", severity: "WARNING", count: 6, analysed: 4 }],
        },
      }),
    /INVALID_SCHEDULE_CHECK_RULE/,
  );
  assert.throws(
    () =>
      extractScheduleCheck({
        schedule_check: {
          ...checkDocument.schedule_check,
          rules: [{ rule_id: "OPEN_START", severity: "WARNING", count: 0, analysed: "12" }],
        },
      }),
    /INVALID_SCHEDULE_CHECK_RULE/,
  );
  const malformed = {
    schedule_check: { ...checkDocument.schedule_check, not_run: [{ rule_id: "INVALID_PROGRESS_DATE" }] },
  };
  assert.throws(() => extractScheduleCheck(malformed), /INVALID_SCHEDULE_CHECK_NOT_RUN/);
});

test("missing schedule check blocks are ignored and malformed ones fail", () => {
  assert.equal(extractScheduleCheck({}), null);
  assert.equal(extractScheduleCheck({ schedule_check: { contract_version: "old" } }), null);
  const invalid = {
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [{ rule_id: "OPEN_START", severity: "SEVERE", count: 1 }],
    },
  };
  assert.throws(() => extractScheduleCheck(invalid), /INVALID_SCHEDULE_CHECK_SEVERITY/);
});

test("schedule check markup lists every rule and links a finding to its activity", () => {
  const check = extractScheduleCheck(checkDocument);
  assert.ok(check);
  const markup = renderScheduleCheck(check, checkLabels);
  assert.match(markup, /data-schedule-check/);
  assert.match(markup, /data-check-total="2"/);
  assert.match(markup, /data-check-scope="P-1@4"/);
  assert.match(markup, /data-check-rule="NEGATIVE_FLOAT"[^>]*data-check-count="0"/);
  assert.match(markup, /data-check-rule="OPEN_FINISH"/);
  assert.match(markup, /data-check-finding data-check-rule="OPEN_START"/);
  assert.match(markup, /data-check-focus="A100"/);
  assert.match(markup, /START_NO_EARLIER_THAN · 2026-10-20/);
  // Help's constraint analyses count activities, so an activity carrying two constraints of one
  // class arrives as a single finding that names both, and the count keeps it from reading as one.
  const doubled = renderScheduleCheck({
    ...check,
    findings: [{
      ...check.findings[1],
      ruleId: "MANDATORY_CONSTRAINT",
      details: {
        constraint_types: "MANDATORY_FINISH,MANDATORY_START",
        constraint_dates: "2026-10-20,2026-11-05",
        constraint_count: "2",
      },
    }],
  }, checkLabels);
  assert.match(doubled, /MANDATORY_FINISH,MANDATORY_START · 2026-10-20,2026-11-05 ×2/);
  assert.match(markup, />No predecessor</);
  // A rule the engine declared reads with its own label, not the raw id.
  assert.match(markup, /data-check-rule="DANGLING_START"[^>]*data-check-count="0"/);
  assert.match(markup, /data-check-rule="LONG_LAG"[^>]*><td>Long relationship lag<\/td>/);
  // And the analysis that did not run is named, with the server's reason, rather than
  // disappearing into a table of zeroes.
  assert.match(markup, /data-check-not-runs/);
  assert.match(markup, /data-check-not-run="INVALID_PROGRESS_DATE">[\s\S]*?<span class="cp-muted">no data date is set/);
  assert.ok(!markup.includes('data-check-rule="INVALID_PROGRESS_DATE"'), "an unrun analysis is not listed as a rule row");
});

/**
 * Help's Late Activities analysis flags a comparison, not a date (engineering-v26 pages.txt:30742-30749,
 * printed p. 52 of 187): an activity is late against its baseline counterpart, or - when the baseline
 * has no counterpart - against its planned finish. The engine prints both sides and the case it used, so
 * the panel shows which reference the finding was measured against instead of a bare activity id.
 */
test("the check panel prints both sides of a late-activity comparison", () => {
  const withLate = {
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [
        ...checkDocument.schedule_check.rules,
        { rule_id: "LATE_ACTIVITIES", severity: "WARNING", count: 2, analysed: 40 },
      ],
      findings: [
        {
          rule_id: "LATE_ACTIVITIES",
          severity: "WARNING",
          message: "activity A9 is scheduled to finish later than the project baseline (scheduled 2026-03-05, reference 2026-02-20)",
          activity_id: "A9",
          details: {
            case: "LATER_THAN_BASELINE_FINISH",
            scheduled_finish: "2026-03-05",
            reference_finish: "2026-02-20",
            baseline_id: "BL-1",
          },
        },
        {
          rule_id: "LATE_ACTIVITIES",
          severity: "WARNING",
          message: "activity A12 has no counterpart in the project baseline and is scheduled past its planned finish (scheduled 2026-04-10, reference 2026-04-01)",
          activity_id: "A12",
          details: {
            case: "NO_BASELINE_COUNTERPART_LATER_THAN_PLAN",
            scheduled_finish: "2026-04-10",
            reference_finish: "2026-04-01",
            baseline_id: "BL-1",
          },
        },
      ],
    },
  };
  const markup = renderScheduleCheck(extractScheduleCheck(withLate)!, checkLabels);
  assert.match(markup, /data-check-rule="LATE_ACTIVITIES"[^>]*><td>Scheduled later than its baseline or planned finish<\/td>/);
  assert.match(markup, /data-check-finding data-check-rule="LATE_ACTIVITIES"/);
  // The baseline row names the assigned baseline; the orphan names the plan it fell back to, because
  // calling that reference a baseline finish would claim a counterpart the baseline does not have.
  assert.match(markup, /2026-03-05 &gt; 2026-02-20 · BL-1/);
  assert.match(markup, /2026-04-10 &gt; 2026-04-01 · plan/);
});

/**
 * Help states BEI as two counts, not as a share of the findings list (engineering-v26
 * pages.txt:30750-30764, printed p. 52 of 187): completed activities in the project against baseline
 * activities due by the data date. A reader that rebuilt one from the other would print the complement
 * of the index under BEI's name, so the panel keeps the pair the server states and shows it beside the
 * findings it also reports.
 */
test("the check panel keeps an index row's own two counts", () => {
  const withIndex = {
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [
        ...checkDocument.schedule_check.rules,
        { rule_id: "BASELINE_EXECUTION_INDEX", severity: "WARNING", count: 2, numerator: 1, denominator: 3, analysed: 3 },
      ],
      findings: [
        {
          rule_id: "BASELINE_EXECUTION_INDEX",
          severity: "WARNING",
          message: "baseline activity A9 was due by the data date and is not completed",
          activity_id: "A9",
          details: {
            case: "BASELINE_ACTIVITY_NOT_COMPLETED",
            baseline_finish: "2026-09-28",
            data_date: "2026-10-01",
            baseline_id: "BL-1",
            bei_numerator: 1,
            bei_denominator: 3,
            status: "Not Started",
          },
        },
      ],
    },
  };
  const check = extractScheduleCheck(withIndex)!;
  const rule = check.rules.find((item) => item.ruleId === "BASELINE_EXECUTION_INDEX")!;
  assert.deepEqual(
    { count: rule.count, analysed: rule.analysed, numerator: rule.numerator, denominator: rule.denominator },
    { count: 2, analysed: 3, numerator: 1, denominator: 3 },
  );
  // A rule that states no index keeps both keys as null rather than inheriting the finding count, which
  // is what tells the sheet this row is a plain share.
  assert.deepEqual(
    check.rules.find((item) => item.ruleId === "NEGATIVE_FLOAT")!.numerator,
    null,
  );
  const markup = renderScheduleCheck(check, checkLabels);
  assert.match(markup, /data-check-rule="BASELINE_EXECUTION_INDEX"[^>]*data-check-numerator="1" data-check-denominator="3"/);
  assert.match(markup, /<td>Baseline work not completed by the data date<\/td>/);
  assert.match(markup, /data-check-denominator="3">[\s\S]*?<td>2<span class="cp-muted"> · 1\/3<\/span><\/td>/);
  // The outstanding activity names the ratio it came out of, so one row cannot be read as the index.
  assert.match(markup, /2026-09-28 ≤ 2026-10-01 · 1\/3/);
});

/**
 * An index that states half of itself is not an index. A numerator with no denominator is a percentage
 * of nothing and a denominator of zero is a division that cannot happen, so the reader refuses the
 * answer the same way it refuses a base too small for its own count.
 */
test("an index row that states half its terms is refused", () => {
  const ruleWith = (extra: Record<string, unknown>) => ({
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [{ rule_id: "BASELINE_EXECUTION_INDEX", severity: "WARNING", count: 1, ...extra }],
    },
  });
  assert.deepEqual(
    extractScheduleCheck(ruleWith({ numerator: 1, denominator: 2 }))!.rules[0].denominator,
    2,
  );
  assert.throws(() => extractScheduleCheck(ruleWith({ numerator: 1 })), /INVALID_SCHEDULE_CHECK_RULE/);
  assert.throws(() => extractScheduleCheck(ruleWith({ denominator: 2 })), /INVALID_SCHEDULE_CHECK_RULE/);
  assert.throws(() => extractScheduleCheck(ruleWith({ numerator: 1, denominator: 0 })), /INVALID_SCHEDULE_CHECK_RULE/);
  assert.throws(() => extractScheduleCheck(ruleWith({ numerator: "1", denominator: 2 })), /INVALID_SCHEDULE_CHECK_RULE/);
  assert.throws(() => extractScheduleCheck(ruleWith({ numerator: 1, denominator: 2.5 })), /INVALID_SCHEDULE_CHECK_RULE/);
});

/**
 * Help's Baseline report prints "the project ID, activity ID, and activity name" for each activity the
 * assigned baseline has no row for (engineering-v26 pages.txt:16293-16294, printed p. 36 of 61), so the
 * finding row shows the name the engine read with the status and baseline it checked against.
 */
test("the check panel prints the activity name a missing baseline row is reported for", () => {
  const withGap = {
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [...checkDocument.schedule_check.rules, { rule_id: "MISSING_BASELINE", severity: "WARNING", count: 1 }],
      findings: [
        {
          rule_id: "MISSING_BASELINE",
          severity: "WARNING",
          message: "activity A7 has no row in the assigned baseline BL-1",
          activity_id: "A7",
          details: {
            activity_name: "Pour grade beam",
            baseline_id: "BL-1",
            activity_type: "Task Dependent",
            status: "Not Started",
          },
        },
      ],
    },
  };
  const markup = renderScheduleCheck(extractScheduleCheck(withGap)!, checkLabels);
  assert.match(markup, /data-check-rule="MISSING_BASELINE"[^>]*data-check-count="1"/);
  assert.match(markup, /Pour grade beam · Not Started · BL-1/);
});

// Help's Check Schedule Thresholds option lets the operator retune Long Lags, Large Float and Large
// Durations (engineering-v26 pages.txt:16284-16286, printed p. 36 of 61), so a rule row that only
// says "Large total float" leaves the reader guessing whether the project was checked over 10
// working days or 100. The answer's own echo is the only number the panel may print.
test("the check panel prints the threshold the engine says it counted against", () => {
  const retuned = {
    schedule_check: {
      ...checkDocument.schedule_check,
      thresholds: { LONG_LAG_WORKING_DAYS: "44", LARGE_FLOAT_WORKING_DAYS: "10" },
      rules: [
        ...checkDocument.schedule_check.rules,
        { rule_id: "LARGE_FLOAT", severity: "WARNING", count: 3, analysed: 100 },
        { rule_id: "LARGE_DURATION", severity: "WARNING", count: 0, analysed: 100 },
      ],
    },
  };
  const check = extractScheduleCheck(retuned)!;
  assert.deepEqual(check.thresholds, { LONG_LAG_WORKING_DAYS: "44", LARGE_FLOAT_WORKING_DAYS: "10" });
  assert.equal(check.thresholdsExposed, true);
  const markup = renderScheduleCheck(check, checkLabels);
  assert.match(markup, /data-check-rule="LONG_LAG"[^>]*><td>Long relationship lag \(over 44 wd\)<\/td>/);
  assert.match(markup, /data-check-rule="LARGE_FLOAT"[^>]*><td>Large total float \(over 10 wd\)<\/td>/);
  // The analysis the operator left blank was never counted against a number, so none is printed.
  assert.match(markup, /data-check-rule="LARGE_DURATION"[^>]*><td>Large remaining duration<\/td>/);
  // A server older than the echo answers without the key and the rows keep their bare labels;
  // inventing Help's printed default here would dress an unknown run up as a known one.
  const older = extractScheduleCheck({ schedule_check: checkDocument.schedule_check })!;
  assert.equal(older.thresholdsExposed, false);
  assert.deepEqual(older.thresholds, {});
  assert.match(
    renderScheduleCheck(older, checkLabels),
    /data-check-rule="LONG_LAG"[^>]*><td>Long relationship lag<\/td>/,
  );
  // And an echo that is not a number of days is a server that drifted, not a number to print.
  assert.throws(
    () => extractScheduleCheck({ schedule_check: { ...checkDocument.schedule_check, thresholds: { LONG_LAG_WORKING_DAYS: "44 wd" } } }),
    /INVALID_SCHEDULE_CHECK_THRESHOLDS/,
  );
  assert.throws(
    () => extractScheduleCheck({ schedule_check: { ...checkDocument.schedule_check, thresholds: [] } }),
    /INVALID_SCHEDULE_CHECK_THRESHOLDS/,
  );
});

// ---------------------------------------------------------------------------
// Unit 19 — the thresholds travel with the request, and the answer they produced
// stays with the sheet that asked for it.

class RecordingTransport implements ApiTransport {
  posts: Array<{ path: string; request: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(): Promise<ApiResult<T>> {
    return this.next<T>();
  }
  async post<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
    this.posts.push({ path, request });
    return this.next<TResponse>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}

const scheduleRunData = {
  activities: { A100: { start: "2026-10-01T00:00:00", finish: "2026-10-05T00:00:00", total_float: 4 } },
  schedule_check: { ...checkDocument.schedule_check },
};

function scheduleRunTransport(): RecordingTransport {
  const transport = new RecordingTransport();
  transport.responses = [
    { ok: true, data: { session_id: "S-1", user_id: "U-1", tenant_id: "tenant-1", roles: ["planner"] } },
    { ok: true, data: { snapshot_id: "SNAP-1", snapshot_hash: "a".repeat(64) } },
    { ok: true, data: { answer: { data: scheduleRunData } } },
  ];
  return transport;
}

test("a thresholded check asks for its numbers and keeps its answer to itself", async () => {
  const context = { tenant_id: "tenant-1", project_id: "thr-1", revision: 3 };
  const transport = scheduleRunTransport();
  const run = await runAuthoritativeSchedule(transport, context, "en", { LARGE_FLOAT_WORKING_DAYS: 12 });
  assert.equal(run.activityCount, 1);
  const query = transport.posts[1];
  assert.equal(query.path, "/api/v1/schedule/query");
  assert.deepEqual(
    (query.request as { constraints: Record<string, unknown> }).constraints,
    { snapshot_id: "SNAP-1", schedule_check_thresholds: { LARGE_FLOAT_WORKING_DAYS: 12 } },
  );
  // The plain panel reads this project next and must not be handed an answer counted over 12 days.
  assert.equal(cachedAuthoritativeScheduleRun(context), null);

  const second = scheduleRunTransport();
  second.responses[1] = { ok: true, data: { snapshot_id: "SNAP-2", snapshot_hash: "b".repeat(64) } };
  await runAuthoritativeSchedule(second, context, "en");
  assert.deepEqual(
    (second.posts[1].request as { constraints: Record<string, unknown> }).constraints,
    { snapshot_id: "SNAP-2" },
  );
  // The unthresholded run is what the shared cache now serves, and only under its own key.
  assert.equal(cachedAuthoritativeScheduleRun(context)!.snapshotId, "SNAP-2");
});

// ---------------------------------------------------------------------------
// SCH-006 — the population line the schedule surface shows with its counts.

const servedCompleteness = {
  contract: "cubi-schedule-completeness.v1",
  counts: {
    stored: 2100, snapshot: 2100, output: 2100, returned_facts: 2100,
    requested: null, cpm_network: 1900, cpm_network_excluded: 200,
  },
  equality: {
    stored_equals_snapshot: true, snapshot_equals_output: true, output_equals_facts: true,
  },
  excluded: [
    {
      activity_id: "W-0001", stage: "snapshot_to_output",
      reason_code: "activity_type_out_of_cpm_network",
      reason_detail: "activity_type=WBS Summary: outside the predecessor-driven network",
    },
  ],
  unexplained_activity_ids: [],
  unnamed_stored_shortfall: 0,
  cpm_network_excluded_activity_ids: ["W-0001"],
  activity_count: 2100,
  consistent: true,
  stored_count_source: "activity_master_count",
  identity: { calculation_run_identity: "run-1" },
  digest: "d".repeat(64),
};

test("completeness block is read as the server returned it", () => {
  const block = extractScheduleCompleteness({ schedule_completeness: servedCompleteness });
  assert.ok(block);
  assert.equal(block.stored, 2100);
  assert.equal(block.snapshot, 2100);
  assert.equal(block.calculated, 2100);
  assert.equal(block.returned, 2100);
  assert.equal(block.cpmNetworkExcluded, 200);
  assert.equal(block.storedCountSource, "activity_master_count");
  assert.equal(block.digest, "d".repeat(64));
  assert.deepEqual(block.excluded, [
    {
      activityId: "W-0001",
      stage: "snapshot_to_output",
      reasonCode: "activity_type_out_of_cpm_network",
    },
  ]);
});

test("an absent or malformed population block yields nothing rather than invented zeros", () => {
  assert.equal(extractScheduleCompleteness({}), null);
  assert.equal(extractScheduleCompleteness({ schedule_completeness: {} }), null);
  assert.equal(
    extractScheduleCompleteness({ schedule_completeness: { ...servedCompleteness, contract: "other.v1" } }),
    null,
  );
  // A null stored side is a legitimate answer ("not measured"), never a zero.
  const unmeasured = extractScheduleCompleteness({
    schedule_completeness: {
      ...servedCompleteness,
      counts: { ...servedCompleteness.counts, stored: null },
      stored_count_source: "not_supplied",
    },
  });
  assert.ok(unmeasured);
  assert.equal(unmeasured.stored, null);
  assert.equal(unmeasured.storedCountSource, "not_supplied");
  // Anything that is not a non-negative integer is refused outright.
  assert.equal(
    extractScheduleCompleteness({
      schedule_completeness: {
        ...servedCompleteness,
        counts: { ...servedCompleteness.counts, snapshot: -3 },
      },
    }),
    null,
  );
  assert.equal(
    extractScheduleCompleteness({
      schedule_completeness: {
        ...servedCompleteness,
        excluded: [{ activity_id: "X", stage: "somewhere_else", reason_code: "guess" }],
      },
    }),
    null,
  );
});

test("english population line names all four numbers and the network exclusion", () => {
  const block = extractScheduleCompleteness({ schedule_completeness: servedCompleteness });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /data-schedule-population="consistent"/);
  assert.match(markup, /data-population-digest="d{64}"/);
  assert.match(markup, /Population of this calculation/);
  assert.match(markup, /stored: <bdi dir="ltr">2,100<\/bdi>/);
  assert.match(markup, /in the snapshot: <bdi dir="ltr">2,100<\/bdi>/);
  assert.match(markup, /calculated: <bdi dir="ltr">2,100<\/bdi>/);
  assert.match(markup, /returned: <bdi dir="ltr">2,100<\/bdi>/);
  assert.match(markup, /<bdi dir="ltr">200<\/bdi> of them are Level of Effort or WBS Summary rows/);
  assert.match(markup, /Completeness source: <bdi dir="ltr">activity_master_count<\/bdi>/);
  // The rows outside the CPM network are still in the answer, so the line must not
  // read as though they were lost.
  assert.doesNotMatch(markup, /without a stated reason/);
});

test("persian population line is full sentences with locale-grouped numbers", () => {
  const block = extractScheduleCompleteness({ schedule_completeness: servedCompleteness });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("fa"), "fa");
  assert.match(markup, /جامعهٔ این محاسبه/);
  assert.match(markup, /ذخیره‌شده: <bdi dir="ltr">۲٬۱۰۰<\/bdi>/);
  assert.match(markup, /محاسبه‌شده: <bdi dir="ltr">۲٬۱۰۰<\/bdi>/);
  assert.match(markup, /<bdi dir="ltr">۲۰۰<\/bdi> ردیف از آن‌ها سطح تلاش یا خلاصهٔ WBS است/);
  // Numbers and the repository identifier are isolated so an RTL paragraph does not
  // reorder them; the identifier itself stays Latin because it is a code.
  assert.match(markup, /<bdi dir="ltr">activity_master_count<\/bdi>/);
});

test("a stored table that outgrew the snapshot is shown as a difference", () => {
  const block = extractScheduleCompleteness({
    schedule_completeness: {
      ...servedCompleteness,
      counts: { ...servedCompleteness.counts, stored: 2140 },
      equality: { ...servedCompleteness.equality, stored_equals_snapshot: false },
      unnamed_stored_shortfall: 40,
      consistent: false,
    },
  });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /data-schedule-population="shortfall"/);
  assert.match(markup, /The activity table now holds <bdi dir="ltr">2,140<\/bdi> rows against the <bdi dir="ltr">2,100<\/bdi>/);
  assert.match(markup, /Activities left a population without a stated reason: <bdi dir="ltr">40<\/bdi>\./);
});

test("an unexplained drop is stated, not smoothed over", () => {
  const block = extractScheduleCompleteness({
    schedule_completeness: {
      ...servedCompleteness,
      counts: { ...servedCompleteness.counts, output: 2099, returned_facts: 2099, cpm_network_excluded: 0 },
      equality: { ...servedCompleteness.equality, snapshot_equals_output: false },
      excluded: [],
      unexplained_activity_ids: ["A-0777"],
      consistent: false,
    },
  });
  assert.ok(block);
  assert.deepEqual(block.unexplained, ["A-0777"]);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /data-schedule-population="shortfall"/);
  assert.match(markup, /Activities left a population without a stated reason: <bdi dir="ltr">1<\/bdi>\./);
});

test("a fully consistent chain states that nothing was lost", () => {
  const block = extractScheduleCompleteness({
    schedule_completeness: {
      ...servedCompleteness,
      counts: { ...servedCompleteness.counts, cpm_network_excluded: 0 },
      excluded: [],
      cpm_network_excluded_activity_ids: [],
    },
  });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /Every activity in the snapshot was calculated and returned/);
  assert.match(markup, /data-schedule-population="consistent"/);
});

test("both locales ship the same population copy keys", () => {
  const english = schedulePopulationLabels("en");
  const persian = schedulePopulationLabels("fa");
  const keys = [
    "populationTitle", "populationStored", "populationSnapshot", "populationCalculated",
    "populationReturned", "populationNotMeasured", "populationNetwork", "populationGrowth",
    "populationShortfall", "populationConsistent", "populationSource",
    "populationExcluded", "populationMore",
  ] as const;
  for (const key of keys) {
    assert.ok(english[key].length > 0, key);
    assert.ok(persian[key].length > 0, key);
    // A template placeholder must survive translation or the number disappears.
    const braces = (value: string) => (value.match(/\{\w+\}/g) ?? []).sort().join(",");
    assert.equal(braces(english[key]), braces(persian[key]), key);
  }
});

test("a stated exclusion is listed with its reason and its ids", () => {
  const block = extractScheduleCompleteness({ schedule_completeness: servedCompleteness });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /data-population-exclusion="activity_type_out_of_cpm_network"/);
  assert.match(markup, /<bdi dir="ltr">activity_type_out_of_cpm_network<\/bdi> × <bdi dir="ltr">1<\/bdi>/);
  assert.match(markup, /<bdi dir="ltr">W-0001<\/bdi>/);
  assert.doesNotMatch(markup, /further ids/);
  // Persian carries the same machine identifiers; only the prose is translated.
  const persian = renderSchedulePopulation(block, schedulePopulationLabels("fa"), "fa");
  assert.match(persian, /دلایل ثبت‌شدهٔ حذف — <bdi dir="ltr">activity_type_out_of_cpm_network<\/bdi> × <bdi dir="ltr">۱<\/bdi>/);
  assert.match(persian, /<bdi dir="ltr">W-0001<\/bdi>/);
});

test("a long exclusion list states the full count and only lists what it shows", () => {
  const entries = Array.from({ length: 30 }, (_, index) => ({
    activity_id: `X-${String(index + 1).padStart(4, "0")}`,
    stage: "snapshot_to_output",
    reason_code: "stated_by_input",
    reason_detail: "excluded by the request",
  }));
  const block = extractScheduleCompleteness({
    schedule_completeness: { ...servedCompleteness, excluded: entries },
  });
  assert.ok(block);
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  // The count is the whole group, never the number of ids printed.
  assert.match(markup, /<bdi dir="ltr">stated_by_input<\/bdi> × <bdi dir="ltr">30<\/bdi>/);
  assert.match(markup, /X-0001/);
  assert.match(markup, /X-0012/);
  assert.doesNotMatch(markup, /X-0013/);
  assert.match(markup, /<bdi dir="ltr">18<\/bdi> further ids are not listed here/);
});

test("a row invented by the returned side is a stage the client understands", () => {
  const block = extractScheduleCompleteness({
    schedule_completeness: {
      ...servedCompleteness,
      counts: { ...servedCompleteness.counts, returned_facts: 2101 },
      excluded: [
        {
          activity_id: "GHOST",
          stage: "facts_outside_output",
          reason_code: "activity_outside_calculated_output",
          reason_detail: "the answer returned an activity the calculation never produced",
        },
      ],
    },
  });
  assert.ok(block, "the returned-facts stage must not read as a malformed block");
  assert.equal(block.excluded[0]?.stage, "facts_outside_output");
  const markup = renderSchedulePopulation(block, schedulePopulationLabels("en"), "en");
  assert.match(markup, /data-population-exclusion="activity_outside_calculated_output"/);
  assert.match(markup, /<bdi dir="ltr">GHOST<\/bdi>/);
});
