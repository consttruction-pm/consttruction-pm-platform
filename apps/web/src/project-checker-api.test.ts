/**
 * The Project Checker client's reading of the wire contract.
 *
 * These documents are the shapes `src/construction_pm/project_checker_api.py` answers, copied from
 * `tests/test_project_checker_routes.py`'s assertions rather than invented: a parser that accepts a
 * shape the server does not answer is a bug, and a parser that refuses the real shape is worse.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  PROJECT_CHECKER_API_VERSION,
  listProjectCheckerRuns,
  loadProjectCheckerCatalogue,
  loadProjectCheckerRow,
  openProjectCheckerRun,
  projectCheckerFindingsOf,
  projectCheckerListLimit,
  projectCheckerPath,
  projectCheckerRequestBody,
  projectCheckerReportPath,
  runProjectChecker,
} from "./project-checker-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const PC = "/api/projects/P-1/p6/project-checker";
const DIGEST = "50544991e0513d3f2a1a0d9d1a5d0c4e2f6a7b8c9d0e1f2a3b4c5d6e7f8091a2";

const totals = {
  checks_selected: 22,
  checks_run: 10,
  checks_not_run: 12,
  checks_skipped: 0,
  violations: 1,
  activities_scanned: 3,
};

function rowDocument(overrides: Record<string, unknown> = {}) {
  return {
    contract: PROJECT_CHECKER_API_VERSION,
    tenant_id: "T-1",
    project_id: "P-1",
    available_projects: [
      { project_id: "P-1", name: "RPS Plant" },
      { project_id: "P-2", name: "Gate 3" },
    ],
    defaults: {
      groups: ["business_rule", "foreign_key", "unique_key"],
      group_by_options: true,
      priority_only: false,
      errors_only: false,
      overwrite_existing: true,
    },
    last_run: null,
    runs_recorded: 0,
    ...overrides,
  };
}

function checkDocument(overrides: Record<string, unknown> = {}) {
  return {
    check_id: "BR-07",
    title: "An activity has assignments but no primary resource recorded",
    severity: 4,
    severity_label: "Low",
    status: "ran",
    sql: "SELECT ra.activity_id AS subject FROM p6_resource_assignment ra",
    basis: "Help index 453: one of them must be assigned as the primary resource",
    violation_count: 1,
    per_project: { "P-1": 1 },
    findings: [{ subject: "A1", detail: "1 assignment(s), none marked primary", activity_id: "A1" }],
    number: 7,
    ...overrides,
  };
}

function runDocument(overrides: Record<string, unknown> = {}) {
  return {
    contract: PROJECT_CHECKER_API_VERSION,
    run_id: "pc-173989a85623",
    generated_at: "2026-12-10T09:30:42",
    report_file_name: "ProjectCheckReport.html",
    overwrite_existing: true,
    tenant_id: "T-1",
    projects: ["P-1"],
    options: {
      groups: ["business_rule", "foreign_key", "unique_key"],
      group_by_options: true,
      priority_only: false,
      errors_only: false,
    },
    overview: [
      {
        group: "business_rule",
        group_label: "Business Rules",
        severity: 4,
        severity_label: "Low",
        checks: 1,
        violations: 1,
      },
    ],
    sections: [
      { group: "business_rule", group_label: "Business Rules", checks: [checkDocument()] },
    ],
    totals,
    digest: DIGEST,
    summary: "10/22 checks ran over 1 project(s) [business_rule+foreign_key+unique_key], 1 violation(s)",
    actor_user_id: "u-1",
    report_html_path: `${PC}/runs/pc-173989a85623/report.html`,
    register: { run_id: "pc-173989a85623" },
    stored: true,
    ...overrides,
  };
}

function summaryDocument(overrides: Record<string, unknown> = {}) {
  return {
    run_id: "pc-173989a85623",
    actor_user_id: "u-1",
    requested_at: "2026-12-10T09:30:42",
    contract: PROJECT_CHECKER_API_VERSION,
    groups: ["business_rule", "foreign_key", "unique_key"],
    options: {
      group_by_options: true,
      priority_only: false,
      errors_only: false,
      overwrite_existing: true,
    },
    report_file_name: "ProjectCheckReport.html",
    projects: ["P-1"],
    totals,
    digest: DIGEST,
    ...overrides,
  };
}

function catalogueDocument(overrides: Record<string, unknown> = {}) {
  return {
    contract: PROJECT_CHECKER_API_VERSION,
    groups: [
      { group: "business_rule", label: "Business Rules", checks: 7 },
      { group: "foreign_key", label: "Foreign Keys", checks: 8 },
      { group: "unique_key", label: "Unique Keys", checks: 7 },
    ],
    severities: [
      { severity: 1, label: "Important" },
      { severity: 2, label: "Significant" },
      { severity: 3, label: "Moderate" },
      { severity: 4, label: "Low" },
    ],
    priority_threshold: 3,
    checks: [
      {
        check_id: "BR-07",
        group: "business_rule",
        group_label: "Business Rules",
        severity: 4,
        severity_label: "Low",
        title: "An activity has assignments but no primary resource recorded",
        basis: "Help index 453",
        sql: "SELECT 1",
        requires: ["p6_resource_assignment"],
      },
    ],
    report_file_default: "ProjectCheckReport.html",
    open_decisions: [
      {
        topic: "report medium",
        clause: "Help index 454",
        implemented_today: "served from the register",
        option_a_implement: "add Save Report To",
        option_a_cost: "about 70 lines",
        option_b_diverge: "keep serving",
        option_b_consequence: "no file in Documents",
      },
    ],
    ...overrides,
  };
}

/** A transport that answers the routes the client names, and records what it was asked for. */
function transport(documents: Record<string, unknown>): {
  transport: ApiTransport;
  calls: { method: string; path: string; body?: unknown }[];
} {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const answer = (path: string): ApiResult<unknown> => {
    // The client names routes with query strings (`…/runs?limit=50`), so the fixture
    // matches on the path alone. Longest suffix wins: `/runs` must not swallow
    // `/runs/pc-1`, which is a different answer with a different shape.
    const route = path.split("?")[0];
    const key = Object.keys(documents)
      .filter((candidate) => route.endsWith(candidate))
      .sort((left, right) => right.length - left.length)[0];
    const found = key === undefined ? undefined : documents[key];
    return found === undefined
      ? {
          ok: false,
          error: {
            code: "PROJECT_CHECKER_RUN_NOT_FOUND",
            retryable: false,
            message_key: "error.project_checker.run_not_found",
            available_actions: [],
          },
        }
      : { ok: true, data: found };
  };
  return {
    calls,
    transport: {
      get: async (path: string) => {
        calls.push({ method: "GET", path });
        return answer(path);
      },
      post: async (path: string, body: unknown) => {
        calls.push({ method: "POST", path, body });
        return answer(path);
      },
    } as unknown as ApiTransport,
  };
}

test("the namespace and the report path are the router's own", () => {
  assert.equal(projectCheckerPath(context), PC);
  assert.equal(projectCheckerPath(context, "/runs/x"), `${PC}/runs/x`);
  assert.equal(projectCheckerReportPath(context, "pc-1/2"), `${PC}/runs/pc-1%2F2/report.html`);
});

test("the row is read, and a shape the server does not answer is refused", async () => {
  const stub = transport({ "p6/project-checker": rowDocument() });
  const result = await loadProjectCheckerRow(stub.transport, context);
  assert.ok(result.ok);
  assert.deepEqual(result.data.available_projects.map((project) => project.project_id), ["P-1", "P-2"]);
  assert.equal(result.data.defaults.errors_only, false);
  assert.equal(result.data.runs_recorded, 0);
  assert.equal(result.data.last_run, null);

  const broken = await loadProjectCheckerRow(
    transport({ "p6/project-checker": { ...rowDocument(), totals: undefined, contract: "other" } }).transport,
    context
  );
  assert.equal(broken.ok, false);
  if (!broken.ok) assert.equal(broken.error.code, "INVALID_PROJECT_CHECKER_RESPONSE");

  const noTenant = await loadProjectCheckerRow(
    transport({ "p6/project-checker": { ...rowDocument(), tenant_id: "" } }).transport,
    context
  );
  assert.equal(noTenant.ok, false);
});

test("the row carries the last run's summary because it is a column read", async () => {
  const stub = transport({ "p6/project-checker": rowDocument({ last_run: summaryDocument(), runs_recorded: 4 }) });
  const result = await loadProjectCheckerRow(stub.transport, context);
  assert.ok(result.ok);
  assert.equal(result.data.last_run?.digest, DIGEST);
  assert.deepEqual(result.data.last_run?.projects, ["P-1"]);
  assert.equal(result.data.runs_recorded, 4);
});

test("the catalogue carries the checks, the severities and both options of every open decision", async () => {
  const stub = transport({ "/catalogue": catalogueDocument() });
  const result = await loadProjectCheckerCatalogue(stub.transport, context);
  assert.ok(result.ok);
  assert.equal(result.data.checks.length, 1);
  assert.equal(result.data.priority_threshold, 3);
  assert.deepEqual(result.data.groups.map((group) => group.checks), [7, 8, 7]);
  const decision = result.data.open_decisions[0];
  assert.ok(decision);
  assert.equal(decision.option_a_cost, "about 70 lines");
  assert.equal(decision.option_b_consequence, "no file in Documents");

  const missingCost = await loadProjectCheckerCatalogue(
    transport({ "/catalogue": { ...catalogueDocument(), open_decisions: [{ topic: "x" }] } }).transport,
    context
  );
  // The decision's own line is what the dialog shows, so a decision that lost an
  // option renders that line empty rather than taking the 22 checks down with it.
  // What the client refuses outright is a decision with no topic, or one that is not
  // a record: without an identity there is nothing to show, and that is a broken
  // catalogue rather than an incomplete sentence.
  assert.ok(missingCost.ok);
  assert.equal(missingCost.data.open_decisions[0]?.option_a_cost, "");
  assert.equal(missingCost.data.open_decisions[0]?.topic, "x");
  const noTopic = await loadProjectCheckerCatalogue(
    transport({ "/catalogue": { ...catalogueDocument(), open_decisions: [{ clause: "no identity" }] } }).transport,
    context
  );
  assert.equal(noTopic.ok, false);
  const notARecord = await loadProjectCheckerCatalogue(
    transport({ "/catalogue": { ...catalogueDocument(), open_decisions: ["topic only"] } }).transport,
    context
  );
  assert.equal(notARecord.ok, false);
});

test("a run answer is the stored document plus the register's own lines", async () => {
  const stub = transport({ "/run": runDocument() });
  const result = await runProjectChecker(stub.transport, context, {
    project_ids: ["P-1"],
    groups: ["business_rule", "foreign_key", "unique_key"],
    group_by_options: true,
    priority_only: false,
    errors_only: false,
    overwrite_existing: true,
  });
  assert.ok(result.ok);
  assert.equal(result.data.stored, true);
  assert.equal(result.data.report_html_path, `${PC}/runs/pc-173989a85623/report.html`);
  assert.equal(projectCheckerFindingsOf(result.data), 1);
  assert.deepEqual(stub.calls, [
    {
      method: "POST",
      path: `${PC}/run`,
      body: {
        project_ids: ["P-1"],
        groups: ["business_rule", "foreign_key", "unique_key"],
        group_by_options: true,
        priority_only: false,
        errors_only: false,
        overwrite_existing: true,
      },
    },
  ]);
  const check = result.data.sections[0]?.checks[0];
  assert.equal(check?.status, "ran");
  assert.equal(check?.number, 7);
  assert.deepEqual(check?.per_project, { "P-1": 1 });
});

test("a check whose table is absent keeps its own status", async () => {
  const absent = runDocument({
    sections: [
      {
        group: "business_rule",
        group_label: "Business Rules",
        checks: [checkDocument({ status: "table_absent", violation_count: 0, number: null, findings: [] })],
      },
    ],
  });
  const result = await runProjectChecker(transport({ "/run": absent }).transport, context, {
    project_ids: ["P-1"],
    groups: ["business_rule"],
    group_by_options: true,
    priority_only: false,
    errors_only: false,
    overwrite_existing: true,
  });
  assert.ok(result.ok);
  assert.equal(result.data.sections[0]?.checks[0]?.status, "table_absent");
  assert.equal(result.data.sections[0]?.checks[0]?.number, null);
  assert.equal(projectCheckerFindingsOf(result.data), 0);

  const nonsense = await runProjectChecker(
    transport({ "/run": runDocument({ sections: [{ group: "business_rule", checks: [{ ...checkDocument(), status: "gone" }] }] }) }).transport,
    context,
    { project_ids: ["P-1"], groups: ["business_rule"], group_by_options: true, priority_only: false, errors_only: false, overwrite_existing: true }
  );
  assert.equal(nonsense.ok, false);
});

test("a finding about no single activity keeps its null, and a finding about a wrong type is refused", async () => {
  // The engine writes `"activity_id": null` for every finding that is not about one
  // activity: a check whose table is absent, a duplicate that spans the project. Those
  // lines are the majority of a first run over a fresh database, so a client that
  // treated null as a broken document would show an error where Help shows findings.
  const absent = await openProjectCheckerRun(
    transport({
      "/runs/pc-1": runDocument({
        sections: [
          {
            group: "business_rule",
            group_label: "Business Rules",
            checks: [
              checkDocument({
                check_id: "BR-01",
                status: "table_absent",
                violation_count: 0,
                findings: [{ subject: "BR-01", detail: "table p6_baseline is absent", activity_id: null }],
              }),
            ],
          },
        ],
      }),
    }).transport,
    context,
    "pc-1"
  );
  assert.ok(absent.ok);
  assert.equal(absent.data.sections[0]?.checks[0]?.findings[0]?.activity_id, null);

  const omitted = await openProjectCheckerRun(
    transport({
      "/runs/pc-2": runDocument({
        sections: [
          {
            group: "business_rule",
            group_label: "Business Rules",
            checks: [
              checkDocument({
                findings: [{ subject: "BR-02", detail: "no activity named" }],
              }),
            ],
          },
        ],
      }),
    }).transport,
    context,
    "pc-2"
  );
  assert.ok(omitted.ok);
  assert.equal(omitted.data.sections[0]?.checks[0]?.findings[0]?.activity_id, null);

  // A number where an identifier belongs is not the server's shape, and is refused
  // rather than stringified into the row the user would then trust.
  const wrongType = await openProjectCheckerRun(
    transport({
      "/runs/pc-3": runDocument({
        sections: [
          {
            group: "business_rule",
            group_label: "Business Rules",
            checks: [checkDocument({ findings: [{ subject: "A1", detail: "d", activity_id: 7 }] })],
          },
        ],
      }),
    }).transport,
    context,
    "pc-3"
  );
  assert.equal(wrongType.ok, false);
  if (!wrongType.ok) assert.equal(wrongType.error.code, "INVALID_PROJECT_CHECKER_RESPONSE");
});

test("the run list, the reopened run and a missing run id behave as the register does", async () => {
  const list = await listProjectCheckerRuns(
    transport({ "/runs": { contract: PROJECT_CHECKER_API_VERSION, project_id: "P-1", runs: [summaryDocument()], limit: 50, limit_max: 200 } }).transport,
    context
  );
  assert.ok(list.ok);
  assert.equal(list.data.runs[0]?.run_id, "pc-173989a85623");
  assert.equal(list.data.limit_max, 200);

  const opened = await openProjectCheckerRun(transport({ "/runs/pc-1": runDocument({ run_id: "pc-1" }) }).transport, context, "pc-1");
  assert.ok(opened.ok);
  assert.equal(opened.data.digest, DIGEST);

  const blank = await openProjectCheckerRun(transport({}).transport, context, "");
  assert.equal(blank.ok, false);
  if (!blank.ok) assert.equal(blank.error.code, "PROJECT_CHECKER_RUN_ID_REQUIRED");
  const gone = await openProjectCheckerRun(transport({}).transport, context, "pc-nope");
  assert.equal(gone.ok, false);
  if (!gone.ok) assert.equal(gone.error.message_key, "error.project_checker.run_not_found");
});

test("the limit never asks the router for a 400", () => {
  assert.equal(projectCheckerListLimit(undefined), 50);
  assert.equal(projectCheckerListLimit(0), 50);
  assert.equal(projectCheckerListLimit(-3), 50);
  assert.equal(projectCheckerListLimit(1.5), 50);
  assert.equal(projectCheckerListLimit(400), 200);
  assert.equal(projectCheckerListLimit(10), 10);
});

test("the body sends only projects the row offered, and never an empty selection", async () => {
  const loaded = await loadProjectCheckerRow(
    transport({ "p6/project-checker": rowDocument() }).transport,
    context
  );
  assert.ok(loaded.ok);
  const row = loaded.data;
  const body = projectCheckerRequestBody(row, { project_ids: ["P-2"] });
  assert.deepEqual(body?.project_ids, ["P-2"]);
  assert.equal(body?.groups.length, 3);
  // Help index 453: "Select at least one project from the list of available projects".
  assert.deepEqual(projectCheckerRequestBody(row, { project_ids: [] })?.project_ids, ["P-1"]);
  assert.equal(projectCheckerRequestBody(row, { project_ids: ["P-GHOST"] }), null);
  assert.equal(projectCheckerRequestBody(row, { groups: [] }), null);
  assert.deepEqual(projectCheckerRequestBody(row, { project_ids: ["P-2", "P-2"] })?.project_ids, ["P-2"]);
});
