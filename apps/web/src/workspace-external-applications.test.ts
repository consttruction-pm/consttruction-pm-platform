import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  EXTERNAL_APPLICATION_API_VERSION,
  NO_OPEN_PROJECT_REASON,
  buildExternalApplicationPayload,
  deleteExternalApplication,
  disabledReasonLabel,
  externalApplicationPath,
  launchNotice,
  loadExternalApplicationMenu,
  parseExternalApplication,
  parseExternalApplicationLaunch,
  parseExternalApplicationMenuRow,
  resolveExternalApplicationLaunch,
  saveExternalApplication,
  validateEntryName,
  type ExternalApplicationInput,
} from "./workspace-external-applications.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const RECORD = {
  contract_version: EXTERNAL_APPLICATION_API_VERSION,
  tenant_id: "t1",
  scope: "global",
  project_id: "",
  entry_name: "status-report",
  menu_name: "Status Report",
  api_application: "N",
  application: "p6report.exe",
  enable_if_no_projects: "Y",
  parameters: '/user="$USER"',
  visible_in_menu: "Y",
  working_dir: "C:\\p6",
  sort_order: 10,
  revision: 2,
};

const MENU_ROW = {
  entry_name: "status-report",
  scope: "global",
  project_id: "",
  label_en: "Status Report",
  label_fa: "Status Report",
  sort_order: 10,
  revision: 2,
  api_application: false,
  enabled: true,
  disabled_reason: "",
};

const LAUNCH = {
  contract_version: EXTERNAL_APPLICATION_API_VERSION,
  entry_name: "status-report",
  scope: "global",
  project_id: "",
  menu_name: "Status Report",
  api_application: "N",
  application: "p6report.exe",
  working_dir: "C:\\p6",
  parameters: '/user="$USER" /db=$CURRENT_DBNAME /pw=$AESPASSWORD',
  resolved_parameters: '/user="u-1" /db=$CURRENT_DBNAME /pw=$AESPASSWORD',
  substituted: { $USER: "u-1" },
  withheld: ["$AESPASSWORD"],
  unresolved: ["$CURRENT_DBNAME"],
  revision: 2,
  execution: "not_performed",
  execution_reason: "EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1",
};

type Calls = {
  gets: string[];
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  patches: { path: string; request: unknown }[];
  deletes: { path: string; request: unknown }[];
};

function calls(): Calls {
  return { gets: [], posts: [], patches: [], deletes: [] };
}

function transportWith(result: ApiResult<unknown>, log: Calls = calls()): ApiTransport {
  return {
    async get(path) {
      log.gets.push(path);
      return result as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      log.posts.push({ path, request, idempotencyKey });
      return result as ApiResult<never>;
    },
    async patch(path, request) {
      log.patches.push({ path, request });
      return result as ApiResult<never>;
    },
    async delete(path, request) {
      log.deletes.push({ path, request });
      return result as ApiResult<never>;
    },
  };
}

function ok(data: unknown): ApiResult<unknown> {
  return { ok: true, data };
}

const INPUT: ExternalApplicationInput = {
  entryName: "status-report",
  menuName: "Status Report",
  apiApplication: false,
  application: "p6report.exe",
  enableIfNoProjects: true,
  parameters: '/user="$USER"',
  visibleInMenu: true,
  workingDir: "C:\\p6",
  sortOrder: 10,
};

test("the two privilege boxes are two paths, not one list", () => {
  assert.equal(
    externalApplicationPath(CONTEXT, "global"),
    "/api/projects/project-1/external-applications",
  );
  assert.equal(
    externalApplicationPath(CONTEXT, "project"),
    "/api/projects/project-1/external-applications/project",
  );
  assert.equal(
    externalApplicationPath(CONTEXT, "project", "site tool", "resolve"),
    "/api/projects/project-1/external-applications/project/site%20tool/resolve",
  );
  // An entry whose name merely starts with the segment stays in the tenant list.
  assert.equal(
    externalApplicationPath(CONTEXT, "global", "project-sync"),
    "/api/projects/project-1/external-applications/project-sync",
  );
});

test("Help's Y/N flags are read as booleans and written back as flags", () => {
  const parsed = parseExternalApplication(RECORD);
  assert.equal(parsed.apiApplication, false);
  assert.equal(parsed.enableIfNoProjects, true);
  assert.equal(parsed.visibleInMenu, true);
  assert.equal(parsed.scope, "global");
  assert.equal(parsed.projectId, "");
  // The revision is what the next PATCH or DELETE must name, so a read that dropped it would make
  // every guarded write impossible from the register alone.
  assert.equal(parsed.revision, 2);
  assert.equal(parsed.sortOrder, 10);

  const payload = buildExternalApplicationPayload(INPUT);
  assert.equal(payload.api_application, "N");
  assert.equal(payload.enable_if_no_projects, "Y");
  assert.equal(payload.visible_in_menu, "Y");
  assert.equal(payload.parameters, '/user="$USER"');
  assert.equal(payload.sort_order, 10);
});

test("a foreign contract version, a third flag value and a zero revision are refused", () => {
  assert.throws(
    () => parseExternalApplication({ ...RECORD, contract_version: "2.0" }),
    /EXTERNAL_APPLICATION_CONTRACT_VERSION/,
  );
  assert.throws(() => parseExternalApplication({ ...RECORD, visible_in_menu: "maybe" }), /VISIBLE_IN_MENU/);
  assert.throws(() => parseExternalApplication({ ...RECORD, revision: 0 }), /REVISION/);
  assert.throws(() => parseExternalApplication({ ...RECORD, menu_name: "  " }), /MENU_NAME/);
});

test("entry names that would impersonate a route segment are refused before the request", () => {
  assert.equal(validateEntryName("project-sync"), "project-sync");
  for (const name of ["project", "menu", "resolve", "history", "Menu"]) {
    assert.throws(() => validateEntryName(name), /EXTERNAL_APPLICATION_ENTRY_NAME_RESERVED/);
  }
  assert.throws(() => validateEntryName("Status Report"), /INVALID_EXTERNAL_APPLICATION_ENTRY_NAME/);
  assert.throws(() => validateEntryName(""), /INVALID_EXTERNAL_APPLICATION_ENTRY_NAME/);
  assert.throws(() => buildExternalApplicationPayload({ ...INPUT, entryName: "menu" }), /RESERVED/);
});

test("the menu read carries Help's disabled state and the list rejects a malformed envelope", async () => {
  const log = calls();
  const transport = transportWith(ok({ contract_version: EXTERNAL_APPLICATION_API_VERSION, items: [MENU_ROW] }), log);
  const menu = await loadExternalApplicationMenu(transport, CONTEXT, {
    openProjects: ["p1", "p2"],
    projectCodes: ["CUBI-1"],
    language: "fa",
  });
  assert.equal(menu.ok, true);
  if (menu.ok) {
    assert.deepEqual(menu.data[0], {
      entryName: "status-report",
      scope: "global",
      projectId: "",
      label: "Status Report",
      sortOrder: 10,
      revision: 2,
      apiApplication: false,
      enabled: true,
      disabledReason: "",
    });
  }
  assert.deepEqual(log.gets, [
    "/api/projects/project-1/external-applications/menu?open_projects=p1%2Cp2&project_codes=CUBI-1&language=fa",
  ]);

  const bad = await loadExternalApplicationMenu(transportWith(ok({ items: [] }), calls()), CONTEXT);
  assert.equal(bad.ok, false);

  // A row without the enabled pair is a contract change, not a row to guess at.
  const { enabled: _enabled, disabled_reason: _reason, ...withoutState } = MENU_ROW;
  assert.throws(() => parseExternalApplicationMenuRow(withoutState), /MENU_ROW/);
  assert.equal(
    parseExternalApplicationMenuRow({ ...MENU_ROW, enabled: false, disabled_reason: NO_OPEN_PROJECT_REASON })
      .disabledReason,
    NO_OPEN_PROJECT_REASON,
  );
});

test("a server error is passed through untouched instead of rewritten as an empty list", async () => {
  const denied: ApiResult<unknown> = {
    ok: false,
    error: {
      code: "PRIVILEGE_DENIED",
      retryable: false,
      message_key: "error.privilege.denied",
      available_actions: [],
      details: { privilege: "global.administer_global_external_applications" },
    },
  };
  const result = await saveExternalApplication(transportWith(denied, calls()), CONTEXT, "global", INPUT);
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "PRIVILEGE_DENIED");
});

test("create posts an idempotency key and update patches with the expected revision", async () => {
  const log = calls();
  const transport = transportWith(ok(RECORD), log);
  const created = await saveExternalApplication(transport, CONTEXT, "project", INPUT);
  assert.equal(created.ok, true);
  assert.equal(log.posts.length, 1);
  assert.equal(log.posts[0].path, "/api/projects/project-1/external-applications/project");
  assert.match(String(log.posts[0].idempotencyKey ?? ""), /.+/);
  assert.deepEqual(log.posts[0].request, buildExternalApplicationPayload(INPUT));

  const updated = await saveExternalApplication(transport, CONTEXT, "global", INPUT, 2);
  assert.equal(updated.ok, true);
  assert.deepEqual(log.patches, [
    {
      path: "/api/projects/project-1/external-applications/status-report",
      request: { ...buildExternalApplicationPayload(INPUT), expected_revision: 2 },
    },
  ]);

  const noPatch: ApiTransport = {
    get: async (): Promise<ApiResult<never>> => ok(RECORD) as ApiResult<never>,
    post: async (): Promise<ApiResult<never>> => ok(RECORD) as ApiResult<never>,
  };
  const noPatchResult = await saveExternalApplication(
    noPatch,
    CONTEXT,
    "global",
    INPUT,
    2,
  );
  assert.equal(noPatchResult.ok, false);
  if (!noPatchResult.ok) assert.equal(noPatchResult.error.code, "TRANSPORT_UNAVAILABLE");
});

test("delete names the row and the revision it destroys", async () => {
  const log = calls();
  const transport = transportWith(ok({ contract_version: EXTERNAL_APPLICATION_API_VERSION, deleted: true }), log);
  const result = await deleteExternalApplication(transport, CONTEXT, "project", "status report", 3);
  assert.equal(result.ok, true);
  assert.deepEqual(log.deletes, [
    {
      path: "/api/projects/project-1/external-applications/project/status%20report?expected_revision=3",
      request: {},
    },
  ]);
});

test("a launch is the payload, and a payload claiming execution is never displayed", async () => {
  const log = calls();
  const transport = transportWith(ok(LAUNCH), log);
  const resolved = await resolveExternalApplicationLaunch(transport, CONTEXT, "global", "status-report", {
    openProjects: ["p1"],
  });
  assert.equal(resolved.ok, true);
  if (resolved.ok) {
    assert.equal(resolved.data.execution, "not_performed");
    assert.deepEqual(resolved.data.unresolved, ["$CURRENT_DBNAME"]);
    assert.deepEqual(resolved.data.withheld, ["$AESPASSWORD"]);
  }
  assert.deepEqual(log.gets, [
    "/api/projects/project-1/external-applications/status-report/resolve?open_projects=p1",
  ]);

  assert.throws(() => parseExternalApplicationLaunch({ ...LAUNCH, execution: "started" }), /UNEXPECTED_EXECUTION/);
  const lying = await resolveExternalApplicationLaunch(
    transportWith(ok({ ...LAUNCH, execution: "spawned" }), calls()),
    CONTEXT,
    "global",
    "status-report",
  );
  assert.equal(lying.ok, false);
  if (!lying.ok) assert.equal(lying.error.code, "EXTERNAL_APPLICATION_UNEXPECTED_EXECUTION");
});

test("the launch notice states what was not run and why, in the operator's language", async () => {
  const launch = parseExternalApplicationLaunch(LAUNCH);
  const english = launchNotice(launch, "en-US");
  assert.match(english, /not executed/);
  assert.match(english, /\$CURRENT_DBNAME/);
  assert.match(english, /\$AESPASSWORD/);
  assert.doesNotMatch(english, /launched the application/i);
  assert.match(launchNotice(launch, "fa-IR"), /اجرا نشد/);
  assert.equal(disabledReasonLabel(NO_OPEN_PROJECT_REASON, "en-US"), "No project is open");
  assert.equal(disabledReasonLabel(NO_OPEN_PROJECT_REASON, "fa-IR"), "هیچ پروژه‌ای باز نیست");
});
