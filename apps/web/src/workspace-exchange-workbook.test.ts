import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { sha256Hex } from "./workspace-activity-export.js";
import {
  EXCHANGE_API_VERSION,
  WORKBOOK_SCHEMA_VERSION,
  applyWorkbook,
  downloadProjectWorkbook,
  encodeWorkbookBase64,
  mountWorkspaceExchangePage,
  parseWorkbookCheck,
  previewWorkbook,
} from "./workspace-exchange.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 3 };
const BASE = "/api/projects/P-1/exchange";

type Call = { method: string; path: string; body?: unknown };

function transport(
  handler: (call: Call) => ApiResult<unknown>,
): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send =
    (method: string) =>
    async (path: string, body?: unknown, _context?: ProjectContext) => {
      const call = { method, path, body };
      calls.push(call);
      return handler(call);
    };
  return {
    calls,
    transport: {
      get: send("GET"),
      post: send("POST"),
    } as unknown as ApiTransport,
  };
}

const catalogue = {
  contract_version: EXCHANGE_API_VERSION,
  datasets: [
    { dataset: "activities", columns: ["activity_id", "name"], importable: false },
    { dataset: "resources", columns: ["resource_id", "name"], importable: true },
  ],
  max_import_chars: 1000000,
};

const runs = { contract_version: EXCHANGE_API_VERSION, runs: [] };

const COMMITTED = {
  records_persisted: 12,
  entities_persisted: { resources: 3 },
  transaction_id: "s-1",
  committed_at: "2026-12-11T08:00:01+00:00",
  errors: [],
  rolled_back: false,
};

function workbookStaging(
  overrides: Record<string, unknown> = {},
  commit: Record<string, unknown> | null = COMMITTED,
): Record<string, unknown> {
  return {
    session_id: "s-1",
    project_id: "P-1",
    tenant_id: "T-1",
    current_stage: "results",
    status: "completed",
    started_at: "2026-12-11T08:00:00+00:00",
    completed_at: "2026-12-11T08:00:01+00:00",
    upload: {
      file_name: "P-1-exchange.xlsx",
      file_format: "xlsx",
      sheet_count: 7,
      total_rows: 12,
      errors: [],
    },
    mapping: {
      entity_mappings_applied: 7,
      fields_mapped: 60,
      fields_unmapped: 2,
      unmapped_fields: [],
      errors: [],
    },
    validation: {
      total_checks: 12,
      passed: 12,
      warnings: 1,
      errors: 0,
      issues: [],
      warning_list: [],
    },
    conflict_detection: {
      calendar_conflicts: 0,
      baseline_conflicts: 0,
      blocked_operations: 0,
      errors: [],
    },
    preview: {
      entities_to_import: { resources: 3 },
      total_records: 12,
      estimated_duration_seconds: 0.4,
      warnings: [],
    },
    commit,
    results: {
      stage_results: {},
      total_errors: 0,
      total_warnings: 1,
      final_status: "completed",
      completed_at: "2026-12-11T08:00:01+00:00",
      audit_entries: [],
    },
    error_count: 0,
    warning_count: 1,
    audit_entries: [],
    ...overrides,
  };
}

function workbookCheckPayload(
  overrides: Record<string, unknown> = {},
): Record<string, unknown> {
  return {
    contract_version: EXCHANGE_API_VERSION,
    kind: "workbook",
    schema_version: WORKBOOK_SCHEMA_VERSION,
    format: "xlsx",
    sheets: ["project", "calendars", "resources", "wbs"],
    datasets: [
      {
        sheet: "project",
        dataset: "project",
        columns: ["project_id"],
        row_count: 1,
        accepted: 0,
        rejected: 0,
        importable: false,
        valid: true,
        errors: [],
        reason: "read-only project sheet",
      },
      {
        sheet: "resources",
        dataset: "resources",
        columns: ["resource_id", "name"],
        row_count: 3,
        accepted: 3,
        rejected: 0,
        importable: true,
        valid: true,
        errors: [],
        unknown_columns: ["spare"],
        missing_columns: [],
      },
    ],
    row_count: 4,
    accepted: 3,
    rejected: 0,
    valid: true,
    errors: [],
    warnings: ["project: 1 row(s) not imported (read-only project sheet)"],
    conflicts: [],
    staging: workbookStaging(),
    created: { resources: ["R-9"] },
    created_count: 1,
    atomic: true,
    replayed: false,
    rolled_back: false,
    run_id: "EXR-workbook-1",
    ...overrides,
  };
}

const BLOCKED_STAGING = {
  current_stage: "validation",
  status: "blocked",
  validation: {
    total_checks: 4,
    passed: 0,
    warnings: 1,
    errors: 1,
    issues: [],
    warning_list: [],
  },
  conflict_detection: null,
  preview: null,
  commit: null,
  results: null,
};

function blockedCheck(): Record<string, unknown> {
  return workbookCheckPayload({
    valid: false,
    accepted: 0,
    rejected: 4,
    errors: [{ sheet: "wbs", row: 2, field: "row", code: "EXCHANGE_ROW_ARITY" }],
    staging: workbookStaging(BLOCKED_STAGING, null),
    created: undefined,
    created_count: undefined,
    rolled_back: undefined,
    run_id: undefined,
  });
}

test("workbook parser reads the staging trail and fails closed on drift", () => {
  const check = parseWorkbookCheck(workbookCheckPayload());
  assert.equal(check.schemaVersion, WORKBOOK_SCHEMA_VERSION);
  assert.equal(check.sheets.length, 4);
  assert.deepEqual(
    check.stages.map((stage) => `${stage.stage}:${stage.status}`),
    [
      "upload:completed",
      "mapping:completed",
      "validation:completed",
      "conflict_detection:completed",
      "preview:completed",
      "commit:completed",
      "results:completed",
    ],
  );
  assert.deepEqual(
    check.stages[0].counters.find((counter) => counter.key === "total_rows"),
    { key: "total_rows", value: 12 },
  );
  assert.deepEqual(check.created, { resources: ["R-9"] });
  assert.equal(check.createdCount, 1);
  assert.equal(check.datasets[1].unknownColumns[0], "spare");
  assert.equal(check.datasets[0].reason, "read-only project sheet");

  const blocked = parseWorkbookCheck(blockedCheck());
  assert.equal(blocked.errors[0].sheet, "wbs");
  assert.deepEqual(
    blocked.stages.map((stage) => stage.status),
    ["completed", "completed", "blocked", "pending", "pending", "pending", "pending"],
  );
  assert.equal(blocked.createdCount, 0);
  assert.equal(blocked.rolledBack, null);
  assert.equal(blocked.runId, null);

  const rolledBack = parseWorkbookCheck(
    workbookCheckPayload({
      rolled_back: true,
      staging: workbookStaging(
        { status: "rolled_back", current_stage: "commit" },
        {
          records_persisted: 0,
          entities_persisted: {},
          transaction_id: "s-1",
          committed_at: "",
          errors: [],
          rolled_back: true,
        },
      ),
    }),
  );
  assert.equal(
    rolledBack.stages.find((stage) => stage.stage === "commit")?.status,
    "rolled_back",
  );

  for (const bad of [
    { ...workbookCheckPayload(), contract_version: "p6-exchange-api.v2" },
    { ...workbookCheckPayload(), kind: "dataset" },
    { ...workbookCheckPayload(), schema_version: "p6-exchange-workbook.v2" },
    { ...workbookCheckPayload(), datasets: [{}] },
    { ...workbookCheckPayload(), row_count: -1 },
    { ...workbookCheckPayload(), errors: [{ row: 1, field: "x" }] },
    { ...workbookCheckPayload(), created: { resources: "R-9" } },
  ]) {
    assert.throws(() => parseWorkbookCheck(bad));
  }
});

test("workbook base64 matches what the route expects to decode", () => {
  const bytes = new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0xff, 0x00, 0x7f]);
  assert.equal(encodeWorkbookBase64(bytes), Buffer.from(bytes).toString("base64"));
  const long = new Uint8Array(70000).fill(65);
  assert.equal(
    encodeWorkbookBase64(long),
    Buffer.from(long).toString("base64"),
    "chunked encoding must survive a payload larger than one step",
  );
});

test("workbook preview and apply target the workbook routes", async () => {
  const client = transport((call) => {
    if (call.path.endsWith("/workbook/preview")) {
      return {
        ok: true,
        data: workbookCheckPayload({ created: undefined, created_count: undefined }),
      };
    }
    if (call.path === `${BASE}/workbook`) {
      return { ok: true, data: workbookCheckPayload() };
    }
    return { ok: true, data: runs };
  });

  const preview = await previewWorkbook(client.transport, context, "YWJj", "map");
  assert.equal(preview.ok, true);
  assert.deepEqual(
    {
      method: client.calls[0].method,
      path: client.calls[0].path,
      body: client.calls[0].body,
    },
    {
      method: "POST",
      path: `${BASE}/workbook/preview`,
      body: { content: "YWJj", wbs_root_policy: "map" },
    },
  );

  const applied = await applyWorkbook(client.transport, context, "YWJj", "key-7", "reject");
  assert.equal(applied.ok, true);
  if (!applied.ok) return;
  assert.equal(applied.data.createdCount, 1);
  assert.deepEqual(client.calls[1].body, {
    content: "YWJj",
    idempotency_key: "key-7",
    wbs_root_policy: "reject",
  });

  const refused = await previewWorkbook(
    transport(() => ({
      ok: true,
      data: { ...workbookCheckPayload(), schema_version: "other" },
    })).transport,
    context,
    "YWJj",
    "reject",
  );
  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "UNSUPPORTED_EXCHANGE_WORKBOOK");
});

test("workbook download refuses a body that does not match the declared digest", async () => {
  const bytes = new Uint8Array([1, 2, 3, 4]);
  const blob = new Blob([bytes]);
  const digest = await sha256Hex(bytes.buffer);
  const client = {
    get: async () => ({ ok: true, data: {} }),
    post: async () => ({ ok: true, data: {} }),
    download: async () => ({
      ok: true,
      data: {
        blob,
        contentType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        contentDisposition: "attachment; filename*=UTF-8''P-1-exchange.xlsx",
        contentSha256: digest ?? "",
        documentVersion: "",
      },
    }),
  } as unknown as ApiTransport;

  const good = await downloadProjectWorkbook(client, context);
  assert.equal(good.ok, true);
  if (!good.ok) return;
  assert.equal(good.data.filename, "P-1-exchange.xlsx");
  assert.equal(good.data.byteSize, 4);
  assert.equal(good.data.sha256, digest);

  const tampered = {
    ...client,
    download: async () => ({
      ok: true,
      data: {
        blob,
        contentType: "application/octet-stream",
        contentDisposition: "attachment; filename=P-1-exchange.xlsx",
        contentSha256: "0".repeat(64),
        documentVersion: "",
      },
    }),
  } as unknown as ApiTransport;
  const bad = await downloadProjectWorkbook(tampered, context);
  assert.equal(bad.ok, false);
  if (bad.ok) return;
  assert.equal(bad.error.code, "EXCHANGE_WORKBOOK_DIGEST_MISMATCH");

  const none = await downloadProjectWorkbook(
    {
      ...client,
      download: async () => ({
        ok: true,
        data: {
          blob: new Blob([]),
          contentType: "application/octet-stream",
          contentDisposition: "",
          contentSha256: "",
          documentVersion: "",
        },
      }),
    } as unknown as ApiTransport,
    context,
  );
  assert.equal(none.ok, false);
  if (none.ok) return;
  assert.equal(none.error.code, "EXCHANGE_WORKBOOK_EMPTY");

  const unsupported = await downloadProjectWorkbook(
    { get: async () => ({ ok: true, data: {} }) } as unknown as ApiTransport,
    context,
  );
  assert.equal(unsupported.ok, false);
  if (unsupported.ok) return;
  assert.equal(unsupported.error.code, "TRANSPORT_DOWNLOAD_UNSUPPORTED");
});

function mountHost(): {
  host: HTMLElement;
  click: (target: Record<string, unknown>) => void;
  change: (target: Record<string, unknown>) => void;
} {
  const listeners = new Map<string, (event: Event) => void>();
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) =>
      listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, target: Record<string, unknown>): void => {
    const withClosest = {
      ...target,
      closest: (selector: string) => {
        const dataset = (target.dataset ?? {}) as Record<string, string>;
        if (selector === "[data-exchange-tab]" && dataset.exchangeTab) return withClosest;
        if (selector === "[data-exchange-action]" && dataset.exchangeAction) return withClosest;
        return null;
      },
    };
    listeners.get(type)?.({ target: withClosest } as unknown as Event);
  };
  return {
    host: host as unknown as HTMLElement,
    click: (target) => fire("click", target),
    change: (target) => fire("change", target),
  };
}

function pageTransport(validWorkbook: boolean): { transport: ApiTransport; calls: Call[] } {
  return transport((call) => {
    if (call.path.endsWith("/workbook/preview")) {
      return {
        ok: true,
        data: validWorkbook
          ? workbookCheckPayload({ created: undefined, created_count: undefined })
          : blockedCheck(),
      };
    }
    if (call.path === `${BASE}/workbook`) {
      return { ok: true, data: workbookCheckPayload() };
    }
    if (call.path.endsWith("/datasets")) return { ok: true, data: catalogue };
    if (call.path.endsWith("/imports")) return { ok: true, data: runs };
    return {
      ok: true,
      data: {
        contract_version: EXCHANGE_API_VERSION,
        dataset: "resources",
        columns: ["resource_id", "name"],
        rows: [{ resource_id: "R-1", name: "Crew" }],
        row_count: 1,
        content: "resource_id,name\nR-1,Crew\n",
        project_revision: 3,
        generated_at: "2026-12-11T08:00:00+00:00",
      },
    };
  });
}

function chooseWorkbook(change: (target: Record<string, unknown>) => void): void {
  change({
    dataset: {},
    matches: (selector: string) => selector === "[data-exchange-workbook-file]",
    files: [
      {
        name: "P-1-exchange.xlsx",
        arrayBuffer: async () => new Uint8Array([0x50, 0x4b, 0x03, 0x04]).buffer,
      },
    ],
  });
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("the export tab offers the complete workbook, not only a dataset", async () => {
  const { host, click } = mountHost();
  mountWorkspaceExchangePage(host, {
    transport: pageTransport(true).transport,
    context,
    locale: "en",
    canWrite: false,
  });
  await tick();
  assert.match(host.innerHTML, /data-exchange-action="workbook-export"/);
  assert.doesNotMatch(host.innerHTML, /data-exchange-workbook-meta[^<]*undefined/);
  click({ dataset: { exchangeTab: "export" } });
  assert.match(host.innerHTML, /data-exchange-workbook-meta/);
});

test("an invalid workbook preview is shown with its staging trail and cannot be applied", async () => {
  const client = pageTransport(false);
  const { host, click, change } = mountHost();
  mountWorkspaceExchangePage(host, {
    transport: client.transport,
    context,
    locale: "en",
    canWrite: true,
  });
  await tick();

  click({ dataset: { exchangeTab: "import" } });
  assert.match(host.innerHTML, /data-exchange-workbook-block/);
  assert.match(host.innerHTML, /data-exchange-action="workbook-validate"[^>]*disabled/);

  chooseWorkbook(change);
  await tick();
  assert.match(host.innerHTML, /P-1-exchange\.xlsx/);

  click({ dataset: { exchangeAction: "workbook-validate" } });
  await tick();
  assert.match(
    host.innerHTML,
    /data-exchange-workbook-summary[^>]*data-valid="false"[^>]*data-rejected="4"/,
  );
  assert.match(
    host.innerHTML,
    /data-exchange-workbook-error-row[^>]*data-code="EXCHANGE_ROW_ARITY"/,
  );
  assert.match(host.innerHTML, /data-exchange-stage="commit" data-status="pending"/);
  assert.match(host.innerHTML, /data-exchange-action="workbook-apply"[^>]*disabled/);

  click({ dataset: { exchangeAction: "workbook-apply" } });
  await tick();
  assert.equal(
    client.calls.filter((call) => call.path === `${BASE}/workbook`).length,
    0,
    "an invalid preview must never reach the apply route",
  );
});

test("a valid workbook applies with the chosen root policy and reports the commit", async () => {
  const client = pageTransport(true);
  const { host, click, change } = mountHost();
  mountWorkspaceExchangePage(host, {
    transport: client.transport,
    context,
    locale: "en",
    canWrite: true,
  });
  await tick();

  click({ dataset: { exchangeTab: "import" } });
  chooseWorkbook(change);
  await tick();
  change({
    dataset: {},
    matches: (selector: string) => selector === "[data-exchange-root-policy]",
    value: "map",
  });
  click({ dataset: { exchangeAction: "workbook-validate" } });
  await tick();
  assert.match(host.innerHTML, /data-exchange-workbook-summary[^>]*data-valid="true"/);
  assert.doesNotMatch(host.innerHTML, /data-exchange-action="workbook-apply"[^>]*disabled/);

  click({ dataset: { exchangeAction: "workbook-apply" } });
  await tick();
  const applyCall = client.calls.find((call) => call.path === `${BASE}/workbook`);
  assert.ok(applyCall, "the apply route was never called");
  const body = applyCall?.body as Record<string, unknown>;
  assert.equal(body.wbs_root_policy, "map");
  assert.equal(typeof body.idempotency_key, "string");
  assert.equal(body.content, "UEsDBA==");
  assert.match(host.innerHTML, /data-exchange-stage="commit" data-status="completed"/);
  assert.match(host.innerHTML, /data-exchange-workbook-created/);
  assert.match(host.innerHTML, /resources: 1/);
});

test("a viewer cannot apply a workbook", async () => {
  const client = pageTransport(true);
  const { host, click, change } = mountHost();
  mountWorkspaceExchangePage(host, {
    transport: client.transport,
    context,
    locale: "fa",
    canWrite: false,
  });
  await tick();
  click({ dataset: { exchangeTab: "import" } });
  assert.match(host.innerHTML, /data-exchange-workbook-file disabled/);
  assert.match(host.innerHTML, /data-exchange-action="workbook-apply"[^>]*disabled/);
  chooseWorkbook(change);
  await tick();
  click({ dataset: { exchangeAction: "workbook-apply" } });
  await tick();
  assert.equal(client.calls.filter((call) => call.path === `${BASE}/workbook`).length, 0);
});
