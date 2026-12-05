import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  ADMIN_API_VERSION,
  CENTRAL_AUDIT_API_VERSION,
  PERIOD_API_VERSION,
  autoSelectedPrivileges,
  assignUserProfile,
  createFinancialPeriod,
  createUser,
  createSecurityProfile,
  deleteCategoryValue,
  deleteDictionary,
  deleteUser,
  deleteSecurityProfile,
  loadAdminCategoryGrid,
  loadCategoryTabs,
  loadDictionaries,
  loadFinancialPeriods,
  loadPermissionMatrix,
  loadPreferences,
  loadPrivilegeCatalogue,
  loadProjectAudit,
  loadSecurityProfiles,
  loadUdfDefinitions,
  loadUsers,
  loginNameError,
  missingPrivilegePrerequisites,
  mountWorkspaceAdministrationPage,
  moveCategoryEntry,
  parseCategoryGrid,
  parseCategoryTabs,
  parseDictionaryEntry,
  parseDictionaryList,
  parseDirectoryUser,
  parseFinancialPeriodList,
  parsePermissionMatrix,
  parsePreferences,
  parsePrivilegeCatalogue,
  parseSecurityPrivilege,
  parseSecurityProfile,
  parseSecurityProfilesView,
  parseUdfDefinitionList,
  parseUsersView,
  passwordRuleError,
  passwordsMatch,
  renameWbsCategory,
  saveDictionary,
  savePreferences,
  saveUdfDefinition,
  securityFailure,
  securityProfilesPath,
  setUserModules,
  setUserPassword,
  updateUser,
  updateSecurityProfile,
  usersFailure,
  usersListPath,
  usersPath,
  UDF_API_VERSION,
  UDF_REGISTRY_VERSION,
  type DictionaryDraft,
  type FinancialPeriodDraft,
  type SecurityProfileDraft,
  type SecurityPrivilege,
  type UdfDraft,
  type UserDraft,
} from "./workspace-administration.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 3 };
const BASE = "/api/projects/P-1/administration";
const PERIOD_BASE = "/api/projects/P-1/p6/financial-periods";

type Call = { method: string; path: string; body?: unknown; idempotencyKey?: string };

function transport(
  handler: (call: Call) => ApiResult<unknown>,
): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send = (method: string) =>
    async (path: string, body?: unknown, _context?: ProjectContext, idempotencyKey?: string) => {
      const call = { method, path, body, idempotencyKey };
      calls.push(call);
      return handler(call);
    };
  return {
    calls,
    transport: {
      get: send("GET"),
      post: send("POST"),
      patch: send("PATCH"),
      put: send("PUT"),
      delete: send("DELETE"),
    } as unknown as ApiTransport,
  };
}

function preferences(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    currency: "USD",
    unit_of_measure: "day",
    date_display: "gregorian",
    decimal_places: 2,
    fiscal_year_start_month: 1,
    password_policy_enabled: false,
    revision: 1,
    updated_at: "2026-11-12T08:00:00+00:00",
    updated_by: "preview-admin",
    ...overrides,
  };
}

const matrix = {
  contract_version: ADMIN_API_VERSION,
  permissions: ["project.read", "project.write", "form.read", "form.create"],
  roles: [
    { role: "viewer", permissions: ["project.read", "form.read"] },
    { role: "planner", permissions: ["project.read", "form.read", "form.create"] },
    {
      role: "project_admin",
      permissions: ["project.read", "project.write", "form.read", "form.create"],
    },
  ],
};

const entry = {
  contract_version: ADMIN_API_VERSION,
  dictionary_code: "cost_category",
  entry_id: "MAT",
  label: "Materials",
  sequence: 10,
  is_active: true,
  revision: 1,
  updated_at: null,
  updated_by: "preview-admin",
};

const dictionaryList = {
  contract_version: ADMIN_API_VERSION,
  dictionary_codes: [
    "cost_category",
    "risk_category",
    "issue_type",
    "document_type",
    "expense_category",
  ],
  entries: [entry],
};

const auditList = {
  contract_version: CENTRAL_AUDIT_API_VERSION,
  events: [
    {
      audit_id: 7,
      tenant_id: "T-1",
      project_id: "P-1",
      actor_user_id: "preview-admin",
      action: "project.create",
      entity_kind: "project",
      entity_id: "P-1",
      detail: { project_id: "P-1", name: "Project One" },
      occurred_at: "2026-12-04T08:00:00+00:00",
    },
  ],
};

const udfResponse = {
  udf_id: "activity.vendor",
  subject_area: "Activity",
  display_name: "Vendor",
  data_type: "string",
  writable: true,
  nullable: true,
  unit: null,
  allowed_values: [],
};

const udfList = {
  contract_version: UDF_API_VERSION,
  registry_version: UDF_REGISTRY_VERSION,
  udfs: [udfResponse],
};

const udfDraft: UdfDraft = {
  udfId: "activity.vendor",
  subjectArea: "Activity",
  displayName: "Vendor",
  dataType: "string",
  writable: true,
  nullable: true,
  unit: null,
  allowedValues: [],
};

const periodList = {
  contract_version: PERIOD_API_VERSION,
  financial_periods: [
    {
      contract_version: PERIOD_API_VERSION,
      kind: "p6_financial_period",
      scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
      financial_period: {
        period_id: "2026-01",
        name: "January 2026",
        start_date: "2026-01-01",
        end_date: "2026-01-31",
        status: "OPEN",
      },
    },
  ],
};

const draft: DictionaryDraft = {
  dictionaryCode: "cost_category",
  entryId: "MAT",
  label: "Materials",
  sequence: 10,
  isActive: true,
};

const periodDraft: FinancialPeriodDraft = {
  periodId: "2026-02",
  name: "February 2026",
  startDate: "2026-02-01",
  endDate: "2026-02-28",
  status: "OPEN",
};

/**
 * A cut of the global catalogue that keeps both coupling kinds the guide uses:
 * "This privilege also selects …" (p. 63) and "You must assign … before you can
 * select this privilege" (p. 69). Written in the server's wire shape, because the
 * dialog only ever sees the response through the parsers.
 */
const securityPrivilegeRows = [
  {
    key: "global.add_delete_secure_codes",
    label_en: "Add/Delete Secure Codes",
    label_fa: "افزودن/حذف کدهای امنیتی",
    group: "Secure Codes",
    page: 63,
    summary_en: "This privilege also selects Edit, Assign and View Secure Codes.",
    implies: ["global.edit_secure_codes", "global.assign_secure_codes", "global.view_secure_codes"],
    requires: [] as string[],
    also_requires: [] as string[],
  },
  {
    key: "global.edit_secure_codes",
    label_en: "Edit Secure Codes",
    label_fa: "ویرایش کدهای امنیتی",
    group: "Secure Codes",
    page: 63,
    summary_en: "Edit secure codes.",
    implies: ["global.view_secure_codes"],
    requires: [] as string[],
    also_requires: [] as string[],
  },
  {
    key: "global.assign_secure_codes",
    label_en: "Assign Secure Codes",
    label_fa: "اختصاص کدهای امنیتی",
    group: "Secure Codes",
    page: 63,
    summary_en: "Assign secure codes.",
    implies: [] as string[],
    requires: [] as string[],
    also_requires: [] as string[],
  },
  {
    key: "global.view_secure_codes",
    label_en: "View Secure Codes",
    label_fa: "مشاهده کدهای امنیتی",
    group: "Secure Codes",
    page: 63,
    summary_en: "View secure codes.",
    implies: [] as string[],
    requires: [] as string[],
    also_requires: [] as string[],
  },
  {
    key: "global.add_edit_delete_template_documents",
    label_en: "Add/Edit/Delete Template Documents",
    label_fa: "افزودن/ویرایش/حذف اسناد الگو",
    group: "Documents",
    page: 69,
    summary_en: "Requires Add/Edit/Delete Documents.",
    implies: [] as string[],
    requires: ["global.add_edit_delete_documents"],
    also_requires: [] as string[],
  },
  {
    key: "global.add_edit_delete_documents",
    label_en: "Add/Edit/Delete Documents",
    label_fa: "افزودن/ویرایش/حذف اسناد",
    group: "Documents",
    page: 69,
    summary_en: "Manage project documents.",
    implies: [] as string[],
    requires: [] as string[],
    also_requires: [] as string[],
  },
];

/** The parsed half, which is what the coupling helpers take. */
const securityPrivileges: SecurityPrivilege[] = securityPrivilegeRows.map(parseSecurityPrivilege);

const securityProfileRow = {
  contract_version: ADMIN_API_VERSION,
  profile_id: "sp-codes",
  tenant_id: "T-1",
  scope: "global" as const,
  name: "Secure Codes",
  privileges: [] as string[],
  is_builtin: false,
  is_default: false,
  revision: 3,
  assigned_users: 0,
  editable: true,
};

function securityViewPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    scope: "global",
    profiles: [
      {
        ...securityProfileRow,
        profile_id: "sp-global-admin-superuser",
        name: "Admin Superuser",
        privileges: securityPrivileges.map((privilege) => privilege.key),
        is_builtin: true,
        revision: 1,
        assigned_users: 2,
        editable: false,
      },
      {
        ...securityProfileRow,
        profile_id: "sp-global-read-only",
        name: "Read Only",
        privileges: ["global.view_secure_codes"],
        is_default: true,
        revision: 1,
        assigned_users: 1,
      },
      securityProfileRow,
    ],
    privileges: securityPrivilegeRows,
    groups: ["Secure Codes", "Documents"],
    can_edit_security_profiles: true,
    can_edit_users: true,
    assigned_profile_ids: ["sp-global-read-only"],
    effective_privileges: ["global.view_secure_codes"],
    ...overrides,
  };
}

function securityProfilePayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    ...securityProfileRow,
    privileges: [
      "global.add_delete_secure_codes",
      "global.assign_secure_codes",
      "global.edit_secure_codes",
      "global.view_secure_codes",
    ],
    revision: 4,
    ...overrides,
  };
}

const cataloguePayload = {
  contract_version: ADMIN_API_VERSION,
  scope: "global",
  privileges: securityPrivilegeRows,
  groups: ["Secure Codes", "Documents"],
  modules: [
    { key: "engineering", label_en: "Engineering", label_fa: "مهندسی", route: "/app" },
    { key: "enterprise", label_en: "Enterprise", label_fa: "سازمانی", route: "/enterprise" },
  ],
  password_policy: {
    login_name_max_length: 255,
    policy_on_min_length: 8,
    policy_on_max_length: 20,
    policy_off_max_length: 20,
  },
  can_edit_security_profiles: true,
  can_edit_users: true,
};

/** One account row, shaped exactly as /administration/users returns it (pp. 73-76). */
function directoryUserRow(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: "cubi-user-directory.v1",
    user_id: "usr-1",
    login_name: "qa.user",
    personal_name: "QA User",
    email: "qa@example.com",
    status: "active",
    roles: ["viewer"],
    office_phone: "555-0134",
    calendar_resource_id: "R-7",
    resource_all_access: false,
    resource_nodes: [],
    module_access: { engineering: true, enterprise: false },
    global_profile_id: "sp-global-read-only",
    project_profiles: [],
    protected: false,
    created_at: "2026-12-05T00:45:08+00:00",
    last_login_at: "",
    revision: 1,
    ...overrides,
  };
}

function usersViewPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    users: [directoryUserRow()],
    modules: [
      {
        key: "engineering",
        label: "Engineering",
        label_fa: "مهندسی",
        route: "/app",
        page: 60,
        summary: "Controls whether the user can attempt to sign into the Engineering environment.",
      },
      {
        key: "enterprise",
        label: "Enterprise",
        label_fa: "سازمانی",
        route: "/enterprise",
        page: 60,
        summary: "Controls whether the user can attempt to sign into the Enterprise environment.",
      },
    ],
    counts: {
      engineering: { total: 1, login_names: ["qa.user"] },
      enterprise: { total: 0, login_names: [] },
    },
    password_policy: { enabled: false, login_name_max_length: 255, resource_node_max: 5 },
    can_edit_users: true,
    current_user_id: "usr-1",
    ...overrides,
  };
}

type UsersStub = {
  overrides?: Record<string, unknown>;
  failure?: { code: string; on: string };
  /** Stands in for a runtime whose migrations stop before step 32. */
  unavailable?: boolean;
};

/**
 * Serves the /users routes the way the preview runtime does, so the panel is driven
 * against the real paths and bodies rather than a paraphrase of them.
 */
function usersStub(call: Call, state: UsersStub = {}): ApiResult<unknown> {
  const overrides = state.overrides ?? {};
  const suffix = call.path.slice(`${BASE}/users`.length);
  const accountPath = suffix.split("?")[0];
  const failed = state.failure && state.failure.on === call.method + accountPath;
  if (state.unavailable) {
    return {
      ok: false,
      error: {
        code: "USER_DIRECTORY_UNAVAILABLE",
        retryable: false,
        message_key: "error.admin.unavailable",
        available_actions: [],
      },
    };
  }
  if (failed) {
    return {
      ok: false,
      error: {
        code: state.failure?.code ?? "BOOM",
        retryable: false,
        message_key: "error.admin.conflict",
        available_actions: [],
      },
    };
  }
  if (call.method === "GET") {
    return { ok: true, data: usersViewPayload(overrides) };
  }
  if (call.method === "POST") {
    const body = call.body as Record<string, unknown>;
    return {
      ok: true,
      data: {
        contract_version: "cubi-user-directory.v1",
        user: directoryUserRow({
          user_id: "usr-new",
          login_name: body.login_name,
          personal_name: body.personal_name,
          email: body.email,
          office_phone: body.office_phone,
          calendar_resource_id: body.calendar_resource_id,
          global_profile_id: body.global_profile_id,
          resource_all_access: body.resource_all_access,
          module_access: {
            engineering: (body.modules as string[]).includes("engineering"),
            enterprise: (body.modules as string[]).includes("enterprise"),
          },
          revision: 1,
        }),
        assigned_default_profile: body.global_profile_id === null,
      },
    };
  }
  if (call.path.endsWith("/password")) {
    return {
      ok: true,
      data: { user_id: "usr-1", password_changed: true, contract_version: "cubi-user-directory.v1" },
    };
  }
  if (call.path.endsWith("/modules")) {
    const body = call.body as Record<string, unknown>;
    const wanted = (body.modules as string[]) ?? [];
    return {
      ok: true,
      data: {
        user_id: "usr-1",
        module_access: { engineering: wanted.includes("engineering"), enterprise: wanted.includes("enterprise") },
      },
    };
  }
  if (call.path.endsWith("/profiles")) {
    const body = call.body as Record<string, unknown>;
    return {
      ok: true,
      data: {
        user: directoryUserRow({
          global_profile_id: body.remove ? "sp-global-read-only" : body.profile_id,
          revision: 3,
        }),
        effective_privileges: body.remove ? [] : ["global.view_secure_codes"],
        unassigned: body.remove === true,
      },
    };
  }
  if (call.method === "PUT") {
    const body = call.body as Record<string, unknown>;
    return {
      ok: true,
      data: {
        user: directoryUserRow({
          personal_name: body.personal_name,
          email: body.email,
          status: body.status,
          office_phone: body.office_phone,
          resource_nodes: body.resource_nodes,
          resource_all_access: body.resource_all_access,
          revision: 2,
        }),
      },
    };
  }
  const removedId = accountPath.replace(/^\//, "");
  return {
    ok: true,
    data: {
      deleted: {
        user_id: removedId,
        login_name: LOGIN_NAMES_BY_ID[removedId] ?? `user-${removedId}`,
      },
    },
  };
}

/** The names the stub directory knows, so a delete can report the right one (p. 76). */
const LOGIN_NAMES_BY_ID: Record<string, string> = {
  "usr-1": "qa.user",
  "usr-2": "other.user",
  GLOBAL_ADMIN: "GLOBAL_ADMIN",
};

test("security view and profile parsers pin the contract and fail closed", () => {
  const view = parseSecurityProfilesView(securityViewPayload());
  assert.equal(view.scope, "global");
  assert.equal(view.profiles.length, 3);
  assert.equal(view.canEdit, true);
  assert.equal(view.canEditUsers, true);
  assert.deepEqual(view.assigned, ["sp-global-read-only"]);
  assert.equal(view.profiles[0].isBuiltin, true);
  assert.equal(view.profiles[0].editable, false);
  assert.equal(view.profiles[2].revision, 3);

  assert.equal(parseSecurityProfile(securityProfilePayload()).name, "Secure Codes");

  for (const bad of [
    securityViewPayload({ contract_version: "p6-administration-api.v2" }),
    securityViewPayload({ scope: "nonsense" }),
    securityViewPayload({ profiles: "none" }),
    securityViewPayload({ privileges: [] }),
    securityViewPayload({ groups: "Secure Codes" }),
    securityViewPayload({ assigned_profile_ids: undefined }),
    securityViewPayload({ effective_privileges: "global.view_secure_codes" }),
  ]) {
    assert.throws(() => parseSecurityProfilesView(bad));
  }
  for (const bad of [
    { ...securityProfileRow, profile_id: " " },
    { ...securityProfileRow, scope: "tenant" },
    { ...securityProfileRow, privileges: undefined },
    { ...securityProfileRow, revision: "3" },
    { ...securityProfileRow, name: "" },
    { ...securityProfileRow, assigned_users: null },
  ]) {
    assert.throws(() => parseSecurityProfile(bad));
  }
  // Only a real `true` unlocks a row: a stray truthy flag must not make the
  // shipped superuser profile editable.
  assert.equal(parseSecurityProfile({ ...securityProfileRow, editable: "yes" }).editable, false);

  const catalogue = parsePrivilegeCatalogue(cataloguePayload);
  assert.deepEqual(catalogue.modules.map((module) => module.key), ["engineering", "enterprise"]);
  assert.equal(catalogue.passwordPolicy.policyOnMinLength, 8);
  assert.equal(catalogue.privileges.length, securityPrivileges.length);
  assert.throws(() => parsePrivilegeCatalogue({ ...cataloguePayload, modules: [] }));
  assert.throws(() =>
    parsePrivilegeCatalogue({
      ...cataloguePayload,
      password_policy: { ...cataloguePayload.password_policy, policy_on_min_length: "8" },
    }),
  );
});

test("the privilege grid applies the guide's coupling rules before saving", () => {
  // p. 63: Add/Delete Secure Codes "also selects" Edit, Assign and View, and the
  // closure is transitive through Edit -> View.
  assert.deepEqual(
    [...autoSelectedPrivileges(securityPrivileges, ["global.add_delete_secure_codes"])].sort(),
    [
      "global.add_delete_secure_codes",
      "global.assign_secure_codes",
      "global.edit_secure_codes",
      "global.view_secure_codes",
    ],
  );
  // Unknown keys are never invented, and an already closed set does not grow.
  assert.deepEqual(
    [...autoSelectedPrivileges(securityPrivileges, ["global.not_a_privilege"])],
    [],
  );

  // p. 69: Template Documents cannot be selected before Documents is.
  const refused = missingPrivilegePrerequisites(securityPrivileges, [
    "global.add_edit_delete_template_documents",
  ]);
  assert.deepEqual(
    refused.map((item) => [item.privilege.key, item.requires.map((need) => need.key)]),
    [["global.add_edit_delete_template_documents", ["global.add_edit_delete_documents"]]],
  );
  assert.deepEqual(
    missingPrivilegePrerequisites(securityPrivileges, [
      "global.add_edit_delete_template_documents",
      "global.add_edit_delete_documents",
    ]),
    [],
  );
  // The implied half of a pair never counts as a missing prerequisite.
  assert.deepEqual(
    missingPrivilegePrerequisites(securityPrivileges, ["global.add_delete_secure_codes"]),
    [],
  );
});

test("security reads, writes and deletes use the administration routes", async () => {
  const stub = transport((call) => {
    if (call.method === "GET" && call.path.endsWith("/privileges?scope=project")) {
      return { ok: true, data: { ...cataloguePayload, scope: "project" } };
    }
    if (call.method === "GET" && call.path.endsWith("/security-profiles?scope=global")) {
      return { ok: true, data: securityViewPayload() };
    }
    if (call.method === "POST") {
      assert.equal(call.path, `${BASE}/security-profiles`);
      assert.deepEqual(call.body, {
        scope: "global",
        name: "Secure Codes",
        privileges: ["global.add_delete_secure_codes"],
        is_default: false,
      });
      return { ok: true, data: { profile: securityProfilePayload() } };
    }
    if (call.method === "PUT") {
      assert.equal(call.path, `${BASE}/security-profiles/sp-codes`);
      assert.deepEqual(call.body, {
        expected_revision: 3,
        name: "Renamed",
        // An empty selection is a valid save, so the field is never dropped.
        privileges: [],
        is_default: false,
      });
      return { ok: true, data: { profile: securityProfilePayload({ name: "Renamed" }) } };
    }
    assert.equal(call.method, "DELETE");
    assert.equal(call.path, `${BASE}/security-profiles/sp-codes`);
    assert.deepEqual(call.body, {});
    return { ok: true, data: { deleted: "sp-codes" } };
  });

  assert.equal(securityProfilesPath(context, "global"), `${BASE}/security-profiles?scope=global`);
  const view = await loadSecurityProfiles(stub.transport, context, "global");
  assert.equal(view.ok, true);
  if (view.ok) assert.equal(view.data.profiles[0].name, "Admin Superuser");

  const catalogue = await loadPrivilegeCatalogue(stub.transport, context, "project");
  assert.equal(catalogue.ok, true);
  if (catalogue.ok) assert.equal(catalogue.data.scope, "project");

  const created = await createSecurityProfile(stub.transport, context, {
    profileId: null,
    scope: "global",
    name: "Secure Codes",
    privileges: ["global.add_delete_secure_codes"],
    isDefault: false,
    revision: null,
  });
  assert.equal(created.ok, true);
  if (created.ok) assert.equal(created.data.revision, 4);

  const updated = await updateSecurityProfile(stub.transport, context, {
    profileId: "sp-codes",
    scope: "global",
    name: "Renamed",
    privileges: [],
    isDefault: false,
    revision: 3,
  } satisfies SecurityProfileDraft);
  assert.equal(updated.ok, true);
  if (updated.ok) assert.equal(updated.data.name, "Renamed");

  const removed = await deleteSecurityProfile(stub.transport, context, "sp-codes");
  assert.equal(removed.ok, true);
  if (removed.ok) assert.equal(removed.data.deleted, "sp-codes");

  // A malformed success answer is refused rather than rendered as a profile.
  const broken = transport(() => ({ ok: true, data: { profile: { name: "Ghost" } } }));
  const rejected = await createSecurityProfile(broken.transport, context, {
    profileId: null,
    scope: "global",
    name: "Ghost",
    privileges: [],
    isDefault: false,
    revision: null,
  });
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_SECURITY_PROFILE");
});

test("refusals are said in the guide's own terms", () => {
  const say = (en: string, _fa: string): string => en;
  assert.match(securityFailure(say, "PROFILE_IS_BUILTIN"), /cannot be edited or deleted/);
  assert.match(securityFailure(say, "PROFILE_IS_DEFAULT"), /Default checkbox/);
  assert.match(securityFailure(say, "PROFILE_IN_USE"), /assigned to users/);
  assert.match(securityFailure(say, "PRIVILEGE_PREREQUISITE_MISSING"), /p\. 69/);
  assert.match(securityFailure(say, "SUPERUSER_PROFILE_REQUIRES_OWNER"), /Admin Superuser/);
  assert.match(securityFailure(say, "GLOBAL_ADMIN_PROTECTED"), /platform owner/);
  assert.match(securityFailure(say, "ADMIN_PERMISSION_DENIED"), /Add\/Edit\/Delete Security Profiles/);
  assert.equal(
    securityFailure(say, "SOMETHING_ELSE"),
    "Security profile was not saved (SOMETHING_ELSE)",
  );
});

test("preference parser accepts the administrative defaults and fails closed", () => {
  const parsed = parsePreferences(preferences());
  assert.equal(parsed.currency, "USD");
  assert.equal(parsed.dateDisplay, "gregorian");
  assert.equal(parsed.revision, 1);

  for (const bad of [
    preferences({ contract_version: "p6-administration-api.v2" }),
    preferences({ currency: "usd" }),
    preferences({ currency: "US" }),
    preferences({ date_display: "hijri" }),
    preferences({ decimal_places: 5 }),
    preferences({ fiscal_year_start_month: 0 }),
    preferences({ fiscal_year_start_month: 13 }),
    preferences({ unit_of_measure: "" }),
    preferences({ revision: "1" }),
  ]) {
    assert.throws(() => parsePreferences(bad));
  }
});

test("permission matrix rejects grants outside the known permission set and duplicate roles", () => {
  const parsed = parsePermissionMatrix(matrix);
  assert.deepEqual(parsed.roles.map((role) => role.role), [
    "viewer",
    "planner",
    "project_admin",
  ]);
  assert.equal(parsed.permissions.length, 4);

  for (const bad of [
    { ...matrix, contract_version: "v2" },
    { ...matrix, permissions: [] },
    { ...matrix, permissions: ["project.read", "project.read"] },
    { ...matrix, roles: [{ role: "viewer", permissions: ["project.delete"] }], permissions: ["project.read"] },
    {
      ...matrix,
      roles: [
        { role: "viewer", permissions: [] },
        { role: "viewer", permissions: [] },
      ],
    },
    { ...matrix, roles: [{ role: "", permissions: [] }] },
  ]) {
    assert.throws(() => parsePermissionMatrix(bad));
  }
});

test("dictionary parsers fail closed on code, sequence and duplicate identity drift", () => {
  const parsed = parseDictionaryEntry(entry);
  assert.equal(parsed.dictionaryCode, "cost_category");
  assert.equal(parsed.sequence, 10);
  assert.equal(parsed.isActive, true);

  for (const bad of [
    { ...entry, contract_version: "v2" },
    { ...entry, dictionary_code: "resource_type" },
    { ...entry, entry_id: "  " },
    { ...entry, sequence: 10000 },
    { ...entry, sequence: -1 },
    { ...entry, is_active: "true" },
  ]) {
    assert.throws(() => parseDictionaryEntry(bad));
  }

  const list = parseDictionaryList(dictionaryList);
  assert.equal(list.codes.length, 5);
  assert.equal(list.entries[0].entryId, "MAT");

  assert.throws(() =>
    parseDictionaryList({ ...dictionaryList, dictionary_codes: ["cost_category", "unknown_code"] }),
  );
  assert.throws(() =>
    parseDictionaryList({
      ...dictionaryList,
      entries: [entry, { ...entry, label: "Duplicate" }],
    }),
  );
  assert.throws(() => parseDictionaryList({ ...dictionaryList, entries: "none" }));
});

test("financial period parser requires the period contract and calendar dates", () => {
  const parsed = parseFinancialPeriodList(periodList);
  assert.equal(parsed[0].periodId, "2026-01");
  assert.equal(parsed[0].status, "OPEN");

  const shell = periodList.financial_periods[0];
  for (const bad of [
    { ...periodList, contract_version: "p6-financial-period-api.v2" },
    { ...periodList, financial_periods: [{ ...shell, financial_period: { ...shell.financial_period, start_date: "01/01/2026" } }] },
    { ...periodList, financial_periods: [{ ...shell, financial_period: { ...shell.financial_period, status: "DRAFT" } }] },
    { ...periodList, financial_periods: [{ ...shell, financial_period: undefined }] },
  ]) {
    assert.throws(() => parseFinancialPeriodList(bad));
  }
});

test("preferences are read per project and saved with an expected revision", async () => {
  const stub = transport((call) => {
    if (call.method === "GET") {
      assert.equal(call.path, `${BASE}/preferences`);
      return { ok: true, data: preferences() };
    }
    assert.equal(call.method, "PUT");
    assert.equal(call.path, `${BASE}/preferences`);
    const body = call.body as Record<string, unknown>;
    assert.deepEqual(body, {
      currency: "EUR",
      unit_of_measure: "hour",
      date_display: "jalali",
      decimal_places: 3,
      fiscal_year_start_month: 4,
      wbs_category_name: "Project Phase",
      password_policy_enabled: true,
      expected_revision: 7,
    });
    return {
      ok: true,
      data: preferences({ currency: "EUR", revision: 8, password_policy_enabled: true }),
    };
  });

  const read = await loadPreferences(stub.transport, context);
  assert.equal(read.ok, true);
  // A runtime without migration step 33 has no key to read; the panel still loads
  // and shows the guide's un-checked default (p. 59).
  const legacy = transport(() => ({
    ok: true,
    data: preferences({ password_policy_enabled: undefined }),
  }));
  const legacyRead = await loadPreferences(legacy.transport, context);
  assert.equal(legacyRead.ok, true);
  assert.equal(legacyRead.data.passwordPolicyEnabled, false);
  assert.equal(
    parsePreferences(preferences({ password_policy_enabled: true })).passwordPolicyEnabled,
    true,
  );
  assert.equal(read.data.passwordPolicyEnabled, false);

  const saved = await savePreferences(
    stub.transport,
    context,
    {
      currency: "EUR",
      unitOfMeasure: "hour",
      dateDisplay: "jalali",
      decimalPlaces: 3,
      fiscalYearStartMonth: 4,
      wbsCategoryName: "Project Phase",
      passwordPolicyEnabled: true,
    },
    7,
  );
  assert.equal(saved.ok, true);
  assert.deepEqual(
    stub.calls.map((call) => call.method),
    ["GET", "PUT"],
  );
});

test("permission matrix and dictionary reads forward filters", async () => {
  const stub = transport((call) => {
    if (call.path.endsWith("/permission-matrix")) {
      return { ok: true, data: matrix };
    }
    assert.equal(call.path, `${BASE}/dictionaries?dictionary_code=risk_category&search=steel`);
    return { ok: true, data: dictionaryList };
  });

  assert.equal((await loadPermissionMatrix(stub.transport, context)).ok, true);
  const filtered = await loadDictionaries(stub.transport, context, {
    code: "risk_category",
    search: "steel",
  });
  assert.equal(filtered.ok, true);
  assert.deepEqual(
    stub.calls.map((call) => call.path),
    [
      `${BASE}/permission-matrix`,
      `${BASE}/dictionaries?dictionary_code=risk_category&search=steel`,
    ],
  );
});

test("dictionary writes create with an idempotency key and patch with an expected revision", async () => {
  const stub = transport((call) => {
    if (call.method === "POST") {
      assert.equal(call.path, `${BASE}/dictionaries`);
      assert.deepEqual(call.body, {
        dictionary_code: "cost_category",
        entry_id: "MAT",
        label: "Materials",
        sequence: 10,
        is_active: true,
        parent_entry_id: null,
        attributes: {},
      });
      assert.equal(call.idempotencyKey, "key-1");
      return { ok: true, data: entry };
    }
    assert.equal(call.method, "PATCH");
    assert.equal(call.path, `${BASE}/dictionaries/cost_category/MAT`);
    assert.deepEqual(call.body, {
      label: "Materials and supplies",
      sequence: 11,
      is_active: false,
      parent_entry_id: null,
      attributes: {},
      expected_revision: 2,
    });
    return {
      ok: true,
      data: { ...entry, label: "Materials and supplies", sequence: 11, is_active: false, revision: 3 },
    };
  });

  const created = await saveDictionary(stub.transport, context, draft, undefined, "key-1");
  assert.equal(created.ok, true);
  const updated = await saveDictionary(
    stub.transport,
    context,
    { ...draft, label: "Materials and supplies", sequence: 11, isActive: false },
    2,
  );
  assert.equal(updated.ok, true);
  assert.equal(stub.calls[0].idempotencyKey, "key-1");
});

test("central audit loader reads the project trail and rejects a foreign contract", async () => {
  const stub = transport((call) => {
    assert.equal(call.path, "/api/projects/P-1/audit?limit=200");
    return { ok: true, data: auditList };
  });
  const result = await loadProjectAudit(stub.transport, context);
  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.data[0].action, "project.create");
    assert.equal(result.data[0].detail.project_id, "P-1");
  }

  const bad = transport(() => ({
    ok: true,
    data: { contract_version: "other.v1", events: [] },
  }));
  const rejected = await loadProjectAudit(bad.transport, context);
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_CENTRAL_AUDIT");
});

test("dictionary delete carries the read revision and financial periods use the p6 register", async () => {
  const stub = transport((call) => {
    if (call.method === "DELETE") {
      assert.equal(call.path, `${BASE}/dictionaries/cost_category/MAT`);
      assert.deepEqual(call.body, {
        expected_revision: 4,
        cascade_children: false,
        confirm_in_use: true,
      });
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          deleted: true,
          deleted_entries: ["MAT"],
          children_removed: [],
          references: { MAT: 2 },
          detached_assignments: {},
        },
      };
    }
    if (call.method === "POST") {
      assert.equal(call.path, PERIOD_BASE);
      assert.deepEqual(call.body, {
        period_id: "2026-02",
        name: "February 2026",
        start_date: "2026-02-01",
        end_date: "2026-02-28",
        status: "OPEN",
      });
      return { ok: true, data: periodList.financial_periods[0] };
    }
    assert.equal(call.path, PERIOD_BASE);
    return { ok: true, data: periodList };
  });

  const removed = await deleteDictionary(
    stub.transport,
    context,
    {
      ...parseDictionaryEntry(entry),
      revision: 4,
    },
    { confirmInUse: true },
  );
  assert.equal(removed.ok, true);
  if (removed.ok) {
    assert.deepEqual(removed.data.deletedEntries, ["MAT"]);
    assert.deepEqual(removed.data.references, { MAT: 2 });
  }

  const periods = await loadFinancialPeriods(stub.transport, context);
  assert.equal(periods.ok, true);

  const created = await createFinancialPeriod(stub.transport, context, periodDraft);
  assert.equal(created.ok, true);
  if (created.ok) assert.equal(created.data.periodId, "2026-01");
});

test("UDF definitions read one subject area and save through the versioned registry", async () => {
  const stub = transport((call) => {
    if (call.method === "GET") {
      assert.equal(
        call.path,
        `/api/projects/P-1/p6/udfs/${UDF_REGISTRY_VERSION}?subject_area=Resource+Assignment`,
      );
      return { ok: true, data: udfList };
    }
    assert.equal(call.path, `/api/projects/P-1/p6/udfs/${UDF_REGISTRY_VERSION}`);
    assert.deepEqual(call.body, {
      udf_id: "activity.vendor",
      subject_area: "Activity",
      display_name: "Vendor",
      data_type: "string",
      writable: true,
      nullable: true,
      unit: null,
      allowed_values: [],
    });
    return { ok: true, data: { contract_version: UDF_API_VERSION, ...udfResponse } };
  });

  const loaded = await loadUdfDefinitions(stub.transport, context, "Resource Assignment");
  assert.equal(loaded.ok, true);
  if (loaded.ok) assert.equal(loaded.data[0]?.udfId, "activity.vendor");

  const saved = await saveUdfDefinition(stub.transport, context, udfDraft);
  assert.equal(saved.ok, true);
  if (saved.ok) assert.equal(saved.data.displayName, "Vendor");
});

test("UDF parsing fails closed on contract drift and unknown data types", () => {
  assert.equal(parseUdfDefinitionList(udfList)[0]?.subjectArea, "Activity");
  assert.throws(() => parseUdfDefinitionList({ ...udfList, contract_version: "other" }));
  assert.throws(() =>
    parseUdfDefinitionList({ ...udfList, udfs: [{ ...udfResponse, data_type: "gantt" }] }),
  );
  assert.throws(() =>
    parseUdfDefinitionList({ ...udfList, udfs: [{ ...udfResponse, allowed_values: "x" }] }),
  );
});

/** G57530-01 §5 pp.43-51: the Admin Categories dialog tabs and their commands. */
const categoryTabsFixture = {
  contract_version: ADMIN_API_VERSION,
  tabs: [
    {
      code: "unit_of_measure",
      en: "Units of Measure",
      fa: "واحدهای اندازه‌گیری",
      ordering: true,
      create: true,
      rename: true,
      delete: true,
      in_use_confirm: true,
      has_references: true,
    },
    {
      code: "risk_category",
      en: "Risk Categories",
      fa: "دسته‌های ریسک",
      ordering: true,
      hierarchy: true,
      create: true,
      rename: true,
      delete: true,
      cascade_delete: true,
      has_references: true,
    },
    {
      code: "wbs_category",
      en: "Project Phase",
      fa: "دستهٔ WBS",
      ordering: true,
      create: true,
      rename: true,
      delete: true,
      renameable_category: true,
      has_references: false,
    },
    {
      code: "notebook_topic",
      en: "Notebook Topics",
      fa: "موضوعات دفترچه",
      ordering: true,
      create: true,
      rename: true,
      delete: true,
      attributes: ["eps", "project", "wbs", "activity"],
      has_references: false,
    },
  ],
};

function categoryRow(overrides: Record<string, unknown>): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    dictionary_code: "unit_of_measure",
    entry_id: "KG",
    label: "Kilogram",
    sequence: 1,
    is_active: true,
    parent_entry_id: null,
    attributes: {},
    revision: 2,
    updated_at: null,
    updated_by: "preview-admin",
    depth: 0,
    child_count: 0,
    reference_count: 0,
    references_known: true,
    ...overrides,
  };
}

const unitGridFixture = {
  contract_version: ADMIN_API_VERSION,
  dictionary_code: "unit_of_measure",
  tab: categoryTabsFixture.tabs[0],
  movable: true,
  nestable: false,
  rows: [
    categoryRow({ entry_id: "KG", label: "Kilogram", reference_count: 3 }),
    categoryRow({ entry_id: "EA", label: "Each", revision: 1, reference_count: 0 }),
  ],
};

const riskGridFixture = {
  contract_version: ADMIN_API_VERSION,
  dictionary_code: "risk_category",
  tab: categoryTabsFixture.tabs[1],
  movable: true,
  nestable: true,
  rows: [
    categoryRow({
      dictionary_code: "risk_category",
      entry_id: "safety",
      label: "Safety",
      reference_count: 1,
      child_count: 1,
    }),
    categoryRow({
      dictionary_code: "risk_category",
      entry_id: "ppe",
      label: "PPE shortage",
      parent_entry_id: "safety",
      depth: 1,
      reference_count: null,
      references_known: false,
    }),
  ],
};

const notebookGridFixture = {
  contract_version: ADMIN_API_VERSION,
  dictionary_code: "notebook_topic",
  tab: categoryTabsFixture.tabs[3],
  movable: true,
  nestable: false,
  rows: [
    categoryRow({
      dictionary_code: "notebook_topic",
      entry_id: "hse",
      label: "HSE briefings",
      attributes: { eps: false, project: false, wbs: true, activity: false },
      references_known: false,
      reference_count: null,
    }),
  ],
};

const wbsGridFixture = {
  contract_version: ADMIN_API_VERSION,
  dictionary_code: "wbs_category",
  tab: categoryTabsFixture.tabs[2],
  movable: true,
  nestable: false,
  rows: [
    categoryRow({
      dictionary_code: "wbs_category",
      entry_id: "CONC",
      label: "Concrete",
      reference_count: 2,
    }),
    categoryRow({
      dictionary_code: "wbs_category",
      entry_id: "ELEC",
      label: "Electrical",
      revision: 1,
      reference_count: 0,
    }),
  ],
};

function categoryGridFor(path: string): Record<string, unknown> {
  if (path.includes("risk_category")) return riskGridFixture;
  if (path.includes("notebook_topic")) return notebookGridFixture;
  if (path.includes("wbs_category")) return wbsGridFixture;
  return unitGridFixture;
}

test("category tabs and grids parse the guide's commands and fail closed on drift", () => {
  const tabs = parseCategoryTabs(categoryTabsFixture);
  assert.equal(tabs.length, 4);
  assert.equal(tabs[0].inUseConfirm, true);
  assert.equal(tabs[1].cascadeDelete, true);
  assert.equal(tabs[2].renameableCategory, true);
  assert.deepEqual(tabs[3].attributes, ["eps", "project", "wbs", "activity"]);
  assert.throws(() => parseCategoryTabs({ ...categoryTabsFixture, tabs: [] }));
  assert.throws(() => parseCategoryTabs({ ...categoryTabsFixture, contract_version: "v2" }));
  assert.throws(() =>
    parseCategoryTabs({
      ...categoryTabsFixture,
      tabs: [categoryTabsFixture.tabs[0], categoryTabsFixture.tabs[0]],
    }),
  );

  const grid = parseCategoryGrid(unitGridFixture);
  assert.equal(grid.movable, true);
  assert.equal(grid.nestable, false);
  assert.equal(grid.rows[0].referenceCount, 3);
  assert.equal(grid.rows[1].referencesKnown, true);
  assert.equal(parseCategoryGrid(riskGridFixture).rows[1].parentEntryId, "safety");
  assert.equal(parseCategoryGrid(notebookGridFixture).rows[0].attributes.wbs, true);
  assert.throws(() => parseCategoryGrid({ ...unitGridFixture, rows: "none" }));
  assert.throws(() =>
    parseCategoryGrid({ ...unitGridFixture, tab: { ...unitGridFixture.tab, code: "unknown" } }),
  );
  assert.throws(() => parseCategoryGrid({ ...unitGridFixture, dictionary_code: "risk_category" }));
});

test("category writes move values, confirm an in-use delete and rename the WBS tab", async () => {
  const stub = transport((call) => {
    if (call.method === "GET" && call.path === `${BASE}/categories`) {
      return { ok: true, data: categoryTabsFixture };
    }
    if (call.method === "GET") {
      assert.equal(call.path, `${BASE}/categories/unit_of_measure?search=kg`);
      return { ok: true, data: unitGridFixture };
    }
    if (call.method === "POST" && call.path.endsWith("/move")) {
      assert.equal(call.path, `${BASE}/dictionaries/unit_of_measure/KG/move`);
      assert.deepEqual(call.body, { direction: "up" });
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          direction: "up",
          entries: unitGridFixture.rows,
        },
      };
    }
    if (call.method === "DELETE") {
      assert.deepEqual(call.body, {
        expected_revision: 2,
        cascade_children: true,
        confirm_in_use: true,
      });
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          deleted: true,
          deleted_entries: ["ppe", "KG"],
          children_removed: ["ppe"],
          references: { KG: 3 },
          detached_assignments: { resources: 3 },
        },
      };
    }
    assert.equal(call.method, "PUT");
    assert.deepEqual(call.body, {
      currency: "USD",
      unit_of_measure: "day",
      date_display: "gregorian",
      decimal_places: 2,
      fiscal_year_start_month: 1,
      wbs_category_name: "Discipline",
      // The Users password rule reads this flag, so the panel always sends it
      // rather than letting an omitted key mean "off" (G57530-01 p. 59).
      password_policy_enabled: false,
      expected_revision: 1,
    });
    return { ok: true, data: preferences({ wbs_category_name: "Discipline", revision: 2 }) };
  });

  const tabs = await loadCategoryTabs(stub.transport, context);
  assert.equal(tabs.ok, true);

  const grid = await loadAdminCategoryGrid(stub.transport, context, "unit_of_measure", "kg");
  assert.equal(grid.ok, true);
  if (grid.ok) assert.equal(grid.data.rows[0].entryId, "KG");

  const moved = await moveCategoryEntry(
    stub.transport,
    context,
    { code: "unit_of_measure", entryId: "KG" },
    "up",
  );
  assert.equal(moved.ok, true);
  if (moved.ok) assert.equal(moved.data.length, 2);

  const removed = await deleteCategoryValue(
    stub.transport,
    context,
    { dictionaryCode: "unit_of_measure", entryId: "KG", revision: 2 },
    { cascadeChildren: true, confirmInUse: true },
  );
  assert.equal(removed.ok, true);
  if (removed.ok) {
    assert.deepEqual(removed.data.childrenRemoved, ["ppe"]);
    assert.deepEqual(removed.data.detachedAssignments, { resources: 3 });
  }

  const renamed = await renameWbsCategory(
    stub.transport,
    context,
    parsePreferences(preferences()),
    "Discipline",
  );
  assert.equal(renamed.ok, true);
  if (renamed.ok) assert.equal(renamed.data.wbsCategoryName, "Discipline");
});

function mountHost(): {
  host: HTMLElement;
  click: (tab: string) => void;
  fire: (type: string, target: Record<string, unknown>) => void;
  element: (selectors: string[], props?: Record<string, unknown>) => Record<string, unknown>;
  clickAttr: (selector: string, dataset: Record<string, string>) => void;
  change: (target: Record<string, unknown>) => void;
  submit: (selector: string) => void;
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
  };
  /** An element that answers the selectors the page handlers look for. */
  const element = (
    selectors: string[],
    props: Record<string, unknown> = {},
  ): Record<string, unknown> => {
    const wanted = new Set(selectors);
    const node: Record<string, unknown> = {
      dataset: {},
      name: "",
      value: "",
      checked: false,
      closest: (selector: string) => (wanted.has(selector) ? node : null),
      matches: (selector: string) => wanted.has(selector),
      querySelector: () => null,
      ...props,
    };
    return node;
  };
  const fire = (type: string, target: Record<string, unknown>): void => {
    listeners.get(type)?.({ target, preventDefault: () => {} } as unknown as Event);
  };
  const click = (tab: string): void => {
    fire("click", element(["[data-admin-tab]"], { dataset: { adminTab: tab } }));
  };
  /** Click a control the page resolves with `closest(selector)`. */
  const clickAttr = (selector: string, dataset: Record<string, string>): void => {
    fire("click", element([selector], { dataset }));
  };
  const change = (target: Record<string, unknown>): void => {
    fire("change", target);
  };
  const submit = (selector: string): void => {
    fire("submit", element([selector]));
  };
  return { host: host as unknown as HTMLElement, click, clickAttr, change, submit, fire, element };
}

function mountTransport(
  securityOverrides: Record<string, unknown> = {},
  users: UsersStub = {},
): { transport: ApiTransport; calls: Call[] } {
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.startsWith(`${BASE}/users`)) return usersStub(call, users);
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) {
      return { ok: true, data: cataloguePayload };
    }
    if (call.path.includes("/security-profiles/sp-codes") && call.method === "PUT") {
      return { ok: true, data: { profile: securityProfilePayload() } };
    }
    if (call.path.includes("/security-profiles")) {
      if (call.method === "POST") return { ok: true, data: { profile: securityProfilePayload() } };
      return { ok: true, data: securityViewPayload(securityOverrides) };
    }
    if (call.path.endsWith("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/categories/")) {
      return { ok: true, data: categoryGridFor(call.path) };
    }
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    return { ok: true, data: periodList };
  });
  return stub;
}

test("viewer mode renders the authoritative tabs read-only", async () => {
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport().transport,
    context,
    locale: "en",
    canAdmin: false,
  });
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.match(host.innerHTML, /data-admin-tab="preferences"/);
  assert.match(host.innerHTML, /data-admin-tab="dictionaries"/);
  assert.match(host.innerHTML, /data-admin-tab="udfs"/);
  assert.match(host.innerHTML, /data-admin-tab="matrix"/);
  assert.match(host.innerHTML, /data-admin-tab="periods"/);
  assert.match(host.innerHTML, /data-admin-tab="audit"/);
  assert.match(host.innerHTML, /data-admin-preferences-form/);
  assert.doesNotMatch(host.innerHTML, /Save preferences/);
  assert.match(host.innerHTML, /<input name="admin-currency"[^>]*disabled/);

  click("udfs");
  assert.match(host.innerHTML, /data-admin-udf-row/);
  assert.match(host.innerHTML, /activity.vendor/);
  assert.doesNotMatch(host.innerHTML, /Create field/);
  assert.doesNotMatch(host.innerHTML, /data-admin-udf-error/);

  click("matrix");
  assert.match(host.innerHTML, /data-admin-matrix/);
  assert.match(host.innerHTML, /project_admin/);

  click("periods");
  assert.match(host.innerHTML, /data-admin-period-form/);
  assert.match(host.innerHTML, /data-admin-period-row/);
  assert.doesNotMatch(host.innerHTML, /Save period/);

  click("audit");
  assert.match(host.innerHTML, /data-admin-audit-row/);
  assert.match(host.innerHTML, /data-audit-action="project.create"/);
  assert.doesNotMatch(host.innerHTML, /data-admin-audit-error/);
});

test("administrator mode exposes write controls and the matrix keeps every policy grant", async () => {
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport().transport,
    context,
    locale: "fa",
    canAdmin: true,
  });
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.match(host.innerHTML, /مدیریت/);
  assert.match(host.innerHTML, /ذخیره ترجیحات/);
  assert.match(host.innerHTML, /<input name="admin-currency"[^>]*value="USD"/);

  click("dictionaries");
  assert.match(host.innerHTML, /data-admin-dict-form/);
  assert.match(host.innerHTML, /data-admin-dict-row/);
  assert.match(host.innerHTML, /ورودی جدید/);

  click("udfs");
  assert.match(host.innerHTML, /data-admin-udf-form/);
  assert.match(host.innerHTML, /data-admin-udf-row/);
  assert.match(host.innerHTML, /ایجاد فیلد/);

  click("matrix");
  assert.match(host.innerHTML, /data-admin-permission="project.write"/);
  assert.match(host.innerHTML, /data-admin-grant="viewer"/);
});

const tick = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

test("the security tab presents the shipped profiles and the documented grid", async () => {
  const stub = mountTransport();
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "security",
  });
  await tick();

  assert.equal(stub.calls.some((call) => call.path === `${BASE}/security-profiles?scope=global`), true);
  assert.match(host.innerHTML, /data-admin-tab="security"/);
  assert.match(host.innerHTML, /data-admin-security-profile="sp-global-admin-superuser"/);
  assert.match(host.innerHTML, /data-admin-security-profile="sp-codes"/);
  // p. 61: the shipped superuser profile is listed, marked locked and read-only.
  assert.match(host.innerHTML, /Admin Superuser <span>locked<\/span>/);
  assert.match(host.innerHTML, /Read Only <span>default<\/span>/);
  assert.match(host.innerHTML, /is shipped by the product and cannot be edited/);
  assert.match(
    host.innerHTML,
    /<input type="checkbox" data-admin-privilege="global\.view_secure_codes" checked disabled/,
  );
  // The dialog states what is actually applied to the signed-in account, which is
  // the difference between a stored matrix and an enforced one.
  assert.match(host.innerHTML, /Applied to your session: 1 privilege\(s\) from the assigned profile/);
  assert.match(host.innerHTML, /data-admin-privilege-count>6 \/ 6</);
  assert.match(host.innerHTML, /type="submit" disabled>Save privileges/);
});

test("ticking a privilege applies the guide's auto-select and prerequisite rules", async () => {
  const stub = mountTransport();
  const { host, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "security",
  });
  await tick();

  // Move onto the editable "Secure Codes" profile, which stores nothing yet.
  fire(
    "click",
    element(["[data-admin-security-profile]"], {
      dataset: { adminSecurityProfile: "sp-codes" },
    }),
  );
  // p. 69: Template Documents cannot be held without Documents, so ticking it
  // alone is refused in the dialog before any request is made.
  fire(
    "change",
    element([], {
      dataset: { adminPrivilege: "global.add_edit_delete_template_documents" },
      checked: true,
    }),
  );
  assert.match(
    host.innerHTML,
    /You must assign these privileges before you can select the marked ones/,
  );
  assert.match(host.innerHTML, /data-admin-priv-blocked="Add\/Edit\/Delete Documents"/);
  fire(
    "change",
    element([], {
      dataset: { adminPrivilege: "global.add_edit_delete_template_documents" },
      checked: false,
    }),
  );
  assert.doesNotMatch(host.innerHTML, /data-admin-priv-blocked=/);

  // p. 63: Add/Delete Secure Codes also selects Edit, Assign and View, so the grid
  // shows the closed set and the save carries it.
  fire(
    "change",
    element([], {
      dataset: { adminPrivilege: "global.add_delete_secure_codes" },
      checked: true,
    }),
  );
  assert.match(
    host.innerHTML,
    /<input type="checkbox" data-admin-privilege="global\.edit_secure_codes" checked/,
  );
  assert.match(host.innerHTML, /data-admin-privilege-count>4 \/ 6</);
  assert.match(host.innerHTML, /<em>also selected<\/em>/);

  fire("submit", element(["[data-admin-profile-form]"]));
  await tick();
  const saved = stub.calls.filter((call) => call.method === "PUT").at(-1);
  assert.equal(saved?.path, `${BASE}/security-profiles/sp-codes`);
  assert.deepEqual(saved?.body, {
    expected_revision: 3,
    name: "Secure Codes",
    privileges: [
      "global.add_delete_secure_codes",
      "global.assign_secure_codes",
      "global.edit_secure_codes",
      "global.view_secure_codes",
    ],
    is_default: false,
  });
});

test("Add opens an empty draft and posts the new profile", async () => {
  const stub = mountTransport();
  const { host, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "security",
  });
  await tick();

  fire(
    "click",
    element(["[data-admin-action]"], { dataset: { adminAction: "new-profile" } }),
  );
  // The create draft is its own profile: the locked shipped row must not bleed
  // into the new form, and Add waits for a name (p. 76).
  assert.match(host.innerHTML, /<button type="submit" disabled>Add profile<\/button>/);
  assert.match(host.innerHTML, /data-admin-action="cancel-profile"/);
  assert.match(host.innerHTML, /name="admin-profile-name" value="" maxlength="80"/);
  assert.doesNotMatch(host.innerHTML, /is shipped by the product and cannot be edited/);
  assert.match(host.innerHTML, /data-admin-privilege-count>0 \/ 6</);

  fire("input", element([], { name: "admin-profile-name", value: "Planner Codes" }));
  fire(
    "change",
    element([], { name: "admin-profile-default", checked: true }),
  );
  fire("submit", element(["[data-admin-profile-form]"]));
  await tick();

  const created = stub.calls.find(
    (call) => call.method === "POST" && call.path === `${BASE}/security-profiles`,
  );
  assert.deepEqual(created?.body, {
    scope: "global",
    name: "Planner Codes",
    privileges: [],
    is_default: true,
  });
});

test("without Add/Edit/Delete Security Profiles the dialog stays read-only", async () => {
  const stub = mountTransport({ can_edit_security_profiles: false, can_edit_users: false });
  const { host, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "fa",
    canAdmin: true,
    initialTab: "security",
  });
  await tick();

  assert.match(host.innerHTML, /data-admin-action="new-profile" disabled/);
  assert.match(host.innerHTML, /data-admin-privilege="global\.view_secure_codes"[^>]*disabled/);
  assert.doesNotMatch(host.innerHTML, /type="submit">ذخیرهٔ دسترسی‌ها/);
  assert.match(host.innerHTML, /type="submit" disabled>ذخیرهٔ دسترسی‌ها/);
  // Deleting a profile is refused the same way the server would refuse it.
  fire(
    "click",
    element(["[data-admin-security-delete]"], {
      dataset: { adminSecurityDelete: "sp-codes" },
    }),
  );
  fire("submit", element(["[data-admin-profile-form]"]));
  await tick();
  assert.deepEqual(
    stub.calls.filter((call) => call.method !== "GET").map((call) => call.method),
    [],
  );

  // The scope switch is a read, so it still works and asks for the project half.
  fire(
    "click",
    element(["[data-admin-security-scope]"], {
      dataset: { adminSecurityScope: "project" },
    }),
  );
  await tick();
  assert.equal(
    stub.calls.some((call) => call.path === `${BASE}/security-profiles?scope=project`),
    true,
  );
});


async function settled(): Promise<void> {
  for (let round = 0; round < 6; round += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
}

function categoryStub(overrides: Record<string, unknown> = {}) {
  return transport((call) => {
    if (call.method === "GET" && call.path.endsWith("/categories")) {
      return { ok: true, data: categoryTabsFixture };
    }
    if (call.method === "GET" && call.path.includes("/categories/")) {
      return { ok: true, data: categoryGridFor(call.path) };
    }
    if (call.method === "DELETE") {
      return {
        ok: true,
        data: {
          contract_version: ADMIN_API_VERSION,
          deleted: true,
          deleted_entries: ["KG"],
          children_removed: [],
          references: { KG: 3 },
          detached_assignments: { resources: 3 },
          ...overrides,
        },
      };
    }
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.method === "PATCH") {
      return {
        ok: true,
        data: {
          ...categoryRow({ dictionary_code: "notebook_topic", entry_id: "hse" }),
          attributes: { eps: false, project: false, wbs: true, activity: true },
          revision: 6,
        },
      };
    }
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    return { ok: true, data: periodList };
  });
}

test("Admin Categories grid shows the guide's tabs, columns and commands", async () => {
  const stub = categoryStub();
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();

  assert.match(host.innerHTML, /data-admin-category-tabs/);
  assert.match(host.innerHTML, /data-admin-cat-tab="risk_category"/);
  assert.match(host.innerHTML, /data-admin-cat-tab="wbs_category"/);
  assert.match(host.innerHTML, /Unit Abbreviation/);
  assert.match(host.innerHTML, /Unit Name/);
  assert.match(host.innerHTML, /data-admin-cat-row data-entry="KG"/);
  assert.match(host.innerHTML, /data-admin-cat-refs="KG">3/);
  assert.match(host.innerHTML, /data-admin-cat-move="up"/);
  assert.doesNotMatch(host.innerHTML, /data-admin-cat-move="right"/);
  assert.match(host.innerHTML, /Add value/);

  click("preferences");
  await settled();
  click("categories");
  await settled();
  assert.equal(
    stub.calls.filter((call) => call.path.endsWith("/categories")).length,
    1,
    "the tab list is read once and reused",
  );
});

test("nested risk categories indent and cascade delete through the grid", async () => {
  const stub = categoryStub();
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();
  clickAttr("[data-admin-cat-tab]", { adminCatTab: "risk_category" });
  await settled();

  assert.match(host.innerHTML, /data-admin-cat-move="right"/);
  assert.match(host.innerHTML, /data-admin-cat-move="left"/);
  assert.match(
    host.innerHTML,
    /data-admin-cat-row data-entry="ppe"[^>]*style="padding-inline-start:14px"/,
  );
  clickAttr("[data-admin-cat-delete]", { adminCatDelete: "safety" });
  await settled();
  assert.match(host.innerHTML, /deletes all its children and their assignments/);
  assert.match(host.innerHTML, /data-admin-cat-confirm="yes"/);
  clickAttr("[data-admin-cat-confirm]", { adminCatConfirm: "no" });
  await settled();
  assert.doesNotMatch(host.innerHTML, /data-admin-cat-confirm="yes"/);
  assert.equal(
    stub.calls.filter((call) => call.method === "DELETE").length,
    0,
    "No answers the prompt without writing",
  );
  clickAttr("[data-admin-cat-delete]", { adminCatDelete: "safety" });
  await settled();
  clickAttr("[data-admin-cat-confirm]", { adminCatConfirm: "yes" });
  await settled();
  const deleted = stub.calls.find((call) => call.method === "DELETE");
  assert.ok(deleted, "Yes deletes the subtree");
  assert.deepEqual(deleted?.body, {
    expected_revision: 2,
    cascade_children: true,
    confirm_in_use: false,
  });
});

test("an in-use unit of measure asks, then reports the detached resources", async () => {
  const stub = categoryStub();
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();
  clickAttr("[data-admin-cat-delete]", { adminCatDelete: "KG" });
  await settled();
  assert.match(host.innerHTML, /Kilogram is still in use/);
  assert.match(host.innerHTML, /those records remain/);
  clickAttr("[data-admin-cat-confirm]", { adminCatConfirm: "yes" });
  await settled();
  const deleted = stub.calls.find((call) => call.method === "DELETE");
  assert.deepEqual(deleted?.body, {
    expected_revision: 2,
    cascade_children: false,
    confirm_in_use: true,
  });
  assert.match(host.innerHTML, /3 resources detached/);
});

test("notebook view columns and the WBS category name write through the grid", async () => {
  const stub = categoryStub();
  const { host, click, clickAttr, change } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();
  clickAttr("[data-admin-cat-tab]", { adminCatTab: "notebook_topic" });
  await settled();
  assert.match(host.innerHTML, /<th scope="col">EPS<\/th>/);
  assert.match(host.innerHTML, /data-attr-name="activity"/);
  change({
    name: "admin-cat-attr",
    checked: true,
    matches: (selector: string) => selector === "[data-admin-cat-attr]",
    dataset: { adminCatEntry: "hse", attrName: "activity", attrRevision: "2" },
  });
  await settled();
  const patched = stub.calls.find((call) => call.method === "PATCH");
  assert.ok(patched, "the checkbox writes the entry it belongs to");
  assert.equal(patched?.path, `${BASE}/dictionaries/notebook_topic/hse`);
  assert.deepEqual((patched?.body as Record<string, unknown>).attributes, {
    eps: false,
    project: false,
    wbs: true,
    activity: true,
  });

  clickAttr("[data-admin-cat-tab]", { adminCatTab: "wbs_category" });
  await settled();
  assert.match(host.innerHTML, /data-admin-wbs-form/);
  assert.match(host.innerHTML, /WBS category name/);
  assert.match(
    host.innerHTML,
    /data-admin-cat-row data-entry="CONC"/,
    "the WBS grid replaces the units grid",
  );
  assert.doesNotMatch(host.innerHTML, /data-admin-cat-row data-entry="KG"/);
});

test("a grid that answers another category fails closed instead of rendering", async () => {
  const stub = transport((call) => {
    if (call.method === "GET" && call.path.endsWith("/categories")) {
      return { ok: true, data: categoryTabsFixture };
    }
    if (call.method === "GET" && call.path.includes("/categories/")) {
      return { ok: true, data: unitGridFixture };
    }
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    return { ok: true, data: periodList };
  });
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await settled();
  click("categories");
  await settled();
  clickAttr("[data-admin-cat-tab]", { adminCatTab: "wbs_category" });
  await settled();
  assert.match(host.innerHTML, /data-admin-category-error/);
  assert.match(host.innerHTML, /INVALID_ADMIN_CATEGORY_GRID/);
  assert.doesNotMatch(host.innerHTML, /data-admin-category-grid/);
});

test("viewers read the categories grid without a single write control", async () => {
  const stub = categoryStub();
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "fa",
    canAdmin: false,
  });
  await settled();
  click("categories");
  await settled();
  assert.match(host.innerHTML, /data-admin-category-grid/);
  assert.match(host.innerHTML, /واحدهای اندازه‌گیری/);
  assert.doesNotMatch(host.innerHTML, /data-admin-cat-move/);
  assert.doesNotMatch(host.innerHTML, /data-admin-cat-delete/);
  assert.doesNotMatch(host.innerHTML, /Add value/);
  assert.doesNotMatch(host.innerHTML, /data-admin-wbs-form/);
});

test("an older runtime without the category routes still renders Administration", async () => {
  const stub = transport((call) => {
    if (call.path.endsWith("/categories")) {
      return {
        ok: false,
        error: {
          code: "HTTP_404",
          retryable: false,
          message_key: "error.not_found",
          available_actions: [],
        },
      } as ApiResult<unknown>;
    }
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    return { ok: true, data: periodList };
  });
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "categories",
  });
  await settled();
  click("preferences");
  await settled();
  assert.match(host.innerHTML, /data-admin-preferences-form/);
  click("categories");
  await settled();
  assert.match(host.innerHTML, /data-admin-category-error/);
  assert.match(host.innerHTML, /Admin Categories are not available \(HTTP_404\)/);
});

test("the users window parses account rows and fails closed on a broken contract", () => {
  const view = parseUsersView(usersViewPayload());
  assert.equal(view.users.length, 1);
  assert.equal(view.users[0].loginName, "qa.user");
  assert.equal(view.users[0].moduleAccess.engineering, true);
  assert.equal(view.users[0].moduleAccess.enterprise, false);
  assert.equal(view.users[0].globalProfileId, "sp-global-read-only");
  assert.equal(view.users[0].isProtected, false);
  assert.equal(view.counts.engineering?.total, 1);
  assert.deepEqual(view.counts.engineering?.loginNames, ["qa.user"]);
  assert.equal(view.modules[0].page, 60);
  assert.equal(view.passwordPolicy.enabled, false);
  assert.equal(view.passwordPolicy.resourceNodeMax, 5);
  assert.equal(view.canEditUsers, true);
  assert.equal(parseDirectoryUser(directoryUserRow({ protected: true })).isProtected, true);

  // An empty module list would silently erase every Module Access checkbox (p. 60),
  // so it counts as a broken contract rather than an empty window.
  for (const bad of [
    {},
    { ...usersViewPayload(), contract_version: "other" },
    { ...usersViewPayload(), users: {} },
    { ...usersViewPayload(), modules: [] },
    { ...usersViewPayload(), counts: { engineering: { total: 1 } } },
    null,
  ]) {
    assert.throws(() => parseUsersView(bad), /INVALID_USER_LIST/);
  }
  for (const bad of [{}, { user_id: "u" }, { ...directoryUserRow(), user_id: 7 }]) {
    assert.throws(() => parseDirectoryUser(bad), /INVALID_USER/);
  }
});

test("the user list is addressed through the documented query parameters", () => {
  assert.equal(usersPath(context), `${BASE}/users`);
  assert.equal(usersPath(context, "/usr-1/password"), `${BASE}/users/usr-1/password`);
  assert.equal(usersListPath(context, { query: "", status: "", module: "" }), `${BASE}/users`);
  assert.equal(
    usersListPath(context, { query: "  foroughi ", status: "active", module: "engineering" }),
    `${BASE}/users?q=foroughi&status=active&module=engineering`,
  );
});

test("every account write lands on the route the guide describes", async () => {
  const stub = transport((call) => usersStub(call));

  const list = await loadUsers(stub.transport, context, { query: "", status: "", module: "" });
  assert.equal(list.ok, true);
  assert.equal(stub.calls[0]?.path, `${BASE}/users`);

  const draft: UserDraft = {
    userId: null,
    loginName: "  hasan.foroughi  ",
    personalName: "  Hasan  ",
    email: " hasan@example.com ",
    officePhone: "555-0134",
    calendarResourceId: "R-7",
    status: "active",
    modules: ["enterprise", "engineering"],
    resourceAllAccess: false,
    resourceNodes: [],
    globalProfileId: "",
    revision: null,
  };
  const created = await createUser(stub.transport, context, draft, "Passw0rd");
  assert.equal(created.ok, true);
  if (created.ok) assert.equal(created.data.loginName, "hasan.foroughi");
  // The Add User dialog sends the credential with the account, and no confirm field
  // travels (p. 73).
  assert.deepEqual(stub.calls.at(-1)?.body, {
    login_name: "hasan.foroughi",
    personal_name: "Hasan",
    password: "Passw0rd",
    email: "hasan@example.com",
    office_phone: "555-0134",
    calendar_resource_id: "R-7",
    global_profile_id: null,
    modules: ["engineering", "enterprise"],
    resource_all_access: false,
  });

  const edited = await updateUser(stub.transport, context, {
    ...draft,
    userId: "usr-1",
    revision: 1,
    resourceNodes: ["A", "B"],
  });
  assert.equal(edited.ok, true);
  assert.equal(stub.calls.at(-1)?.path, `${BASE}/users/usr-1`);
  assert.deepEqual(stub.calls.at(-1)?.body, {
    expected_revision: 1,
    personal_name: "Hasan",
    email: "hasan@example.com",
    status: "active",
    office_phone: "555-0134",
    calendar_resource_id: "R-7",
    resource_all_access: false,
    resource_nodes: ["A", "B"],
  });
  // Without a revision the optimistic write has no chance, so no request is made.
  const putsBefore = stub.calls.filter((call) => call.method === "PUT").length;
  const refused = await updateUser(stub.transport, context, {
    ...draft,
    userId: "usr-1",
    revision: null,
  });
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "INVALID_USER");
  assert.equal(stub.calls.filter((call) => call.method === "PUT").length, putsBefore);

  const password = await setUserPassword(stub.transport, context, "usr 1", "Passw0rd");
  assert.equal(password.ok, true);
  assert.equal(stub.calls.at(-1)?.path, `${BASE}/users/usr%201/password`);
  assert.deepEqual(stub.calls.at(-1)?.body, { password: "Passw0rd" });

  const modules = await setUserModules(stub.transport, context, "usr-1", ["enterprise"]);
  assert.equal(modules.ok, true);
  if (modules.ok) assert.deepEqual(modules.data, { engineering: false, enterprise: true });

  const profile = await assignUserProfile(stub.transport, context, {
    userId: "usr-1",
    scope: "global",
    profileId: "sp-resource-manager",
  });
  assert.equal(profile.ok, true);
  if (profile.ok) {
    assert.equal(profile.data.user.globalProfileId, "sp-resource-manager");
    assert.deepEqual(profile.data.effective, ["global.view_secure_codes"]);
  }
  assert.equal(stub.calls.at(-1)?.path, `${BASE}/users/usr-1/profiles`);
  assert.deepEqual(stub.calls.at(-1)?.body, {
    scope: "global",
    profile_id: "sp-resource-manager",
    project_id: "",
    remove: false,
  });

  const removed = await deleteUser(stub.transport, context, "usr-1");
  assert.equal(removed.ok, true);
  if (removed.ok) assert.equal(removed.data.loginName, "qa.user");

  // A success answer that carries no usable row is refused rather than rendered.
  const broken = transport(() => ({ ok: true, data: { user: {} } }));
  const rejected = await createUser(broken.transport, context, draft, "x");
  assert.equal(rejected.ok, false);
  if (!rejected.ok) assert.equal(rejected.error.code, "INVALID_USER");
  const noChange = transport(() => ({ ok: true, data: { user_id: "usr-1" } }));
  const unreadable = await setUserPassword(noChange.transport, context, "usr-1", "x");
  assert.equal(unreadable.ok, false);
});

test("password and login-name rules follow the Admin Preferences checkbox", () => {
  // p. 59, p. 75: with the policy off a password is simply 1-20 characters.
  assert.equal(passwordRuleError("", false), "PASSWORD_REQUIRED");
  assert.equal(passwordRuleError("x", false), null);
  assert.equal(passwordRuleError("x".repeat(21), false), "PASSWORD_TOO_LONG");
  // With it on, eight characters including one letter and one numeric are required.
  assert.equal(passwordRuleError("abc", true), "PASSWORD_POLICY_TOO_SHORT");
  assert.equal(passwordRuleError("abcdefgh", true), "PASSWORD_POLICY_NEEDS_DIGIT");
  assert.equal(passwordRuleError("12345678", true), "PASSWORD_POLICY_NEEDS_ALPHA");
  assert.equal(passwordRuleError("A1".padEnd(21, "b"), true), "PASSWORD_POLICY_TOO_LONG");
  assert.equal(passwordRuleError("Passw0rd", true), null);
  assert.equal(passwordRuleError("رمز۱۲۳۴۵۶۷", true), null);
  assert.equal(passwordsMatch("Passw0rd", "Passw0rd"), true);
  assert.equal(passwordsMatch("Passw0rd", "passw0rd"), false);

  // p. 59: 1-255 characters, and separators are not allowed.
  assert.equal(loginNameError(""), "USER_LOGIN_NAME_INVALID");
  assert.equal(loginNameError("   "), "USER_LOGIN_NAME_INVALID");
  assert.equal(loginNameError("a".repeat(255)), null);
  assert.equal(loginNameError("a".repeat(256)), "USER_LOGIN_NAME_INVALID");
  assert.equal(loginNameError("hasan foroughi"), "USER_LOGIN_NAME_INVALID");
  assert.equal(loginNameError("hasan@example.com"), "USER_LOGIN_NAME_INVALID");
  assert.equal(loginNameError(" hasan.foroughi "), null);
});

test("account refusals are said in the guide's own terms", () => {
  const en = (_en: string, _fa: string): string => _en;
  const fa = (_en: string, _fa: string): string => _fa;
  // The rules the guide states get their page number, so the operator can look it up.
  for (const code of [
    "USER_LOGIN_NAME_INVALID",
    "USER_LOGIN_NAME_TAKEN",
    "USER_PERSONAL_NAME_INVALID",
    "USER_EMAIL_INVALID",
    "USER_PASSWORD_REJECTED",
    "PASSWORD_POLICY_TOO_SHORT",
    "PASSWORD_POLICY_NEEDS_ALPHA",
    "PASSWORD_POLICY_NEEDS_DIGIT",
    "PASSWORD_TOO_LONG",
    "PASSWORD_REQUIRED",
    "USER_RESOURCE_NODES_LIMIT",
    "SUPERUSER_PROFILE_REQUIRES_OWNER",
    "PROFILE_NOT_FOUND",
    "ADMIN_PERMISSION_DENIED",
  ]) {
    assert.match(usersFailure(en, code), /p\. \d+/, code);
    assert.match(usersFailure(fa, code), /ص [۰-۹0-9]+/, code);
  }
  // Consequences are still prose, never a bare code dumped at the operator.
  for (const code of [
    "USER_EMAIL_TAKEN",
    "USER_STATUS_INVALID",
    "USER_NOT_FOUND",
    "USER_REVISION_CONFLICT",
    "USER_DELETE_SELF",
    "GLOBAL_ADMIN_PROTECTED",
    "USER_DIRECTORY_UNAVAILABLE",
  ]) {
    const message = usersFailure(en, code);
    assert.ok(message.length > 20, code);
    assert.notEqual(message, code, code);
    assert.doesNotMatch(message, new RegExp(`\\(${code}\\)`), code);
    assert.match(usersFailure(fa, code), /[؀-ۿ]/, code);
  }
  // An unexpected code is still reported, with the code kept for the log.
  assert.match(usersFailure(en, "USER_SOMETHING_NEW"), /User was not saved \(USER_SOMETHING_NEW\)/);
});

test("the users tab renders the directory, module boxes and the count panel", async () => {
  const stub = mountTransport();
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();

  click("users");
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/users`), true);
  assert.match(host.innerHTML, /data-admin-tab="users"/);
  assert.match(host.innerHTML, /data-admin-user="usr-1"/);
  assert.match(host.innerHTML, /QA User <span class="cp-user-login">qa\.user<\/span>/);
  // The signed-in account is marked, so Remove cannot be pressed by surprise.
  assert.match(host.innerHTML, /<span>you<\/span>/);
  // p. 60: each module is a named checkbox carrying the page that documents it.
  assert.match(host.innerHTML, /data-admin-user-module="engineering" checked/);
  assert.doesNotMatch(host.innerHTML, /data-admin-user-module="enterprise" checked/);
  assert.match(host.innerHTML, /Module Access<\/h4>/);
  // p. 74: the Count figures come from the same window, not a separate report.
  assert.match(
    host.innerHTML,
    /data-admin-user-count="engineering"><strong>Engineering<\/strong>: 1 — qa\.user/,
  );
  assert.match(
    host.innerHTML,
    /data-admin-user-count="enterprise"><strong>Enterprise<\/strong>: 0/,
  );
  // p. 74: the default profile is named in the picker, not applied invisibly.
  assert.match(host.innerHTML, /<option value="">Default — Read Only<\/option>/);
  assert.match(host.innerHTML, /data-admin-user-meta>Revision 1/);
  assert.match(host.innerHTML, /type="submit" >Save user/);
});

test("Add posts the account with its modules and profile in one write", async () => {
  const stub = mountTransport();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-action]"], { dataset: { adminAction: "new-user" } }));
  assert.match(host.innerHTML, /type="submit" >Add user/);
  assert.match(host.innerHTML, /data-admin-action="cancel-user"/);
  // p. 59: an account exists before any module is granted, so Add starts unchecked.
  assert.doesNotMatch(host.innerHTML, /data-admin-user-module="engineering" checked/);

  fire("input", element([], { name: "admin-user-login", value: "hasan.foroughi" }));
  fire("input", element([], { name: "admin-user-name", value: "Hasan Foroughi" }));
  fire("input", element([], { name: "admin-user-email", value: "hasan@example.com" }));
  fire("input", element([], { name: "admin-user-password", value: "Passw0rd" }));
  fire("input", element([], { name: "admin-user-password-confirm", value: "Passw0rd" }));
  fire("change", element([], { dataset: { adminUserModule: "enterprise" }, checked: true }));
  assert.match(host.innerHTML, /data-admin-user-module="enterprise" checked/);
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();

  const post = stub.calls.find((call) => call.method === "POST");
  assert.equal(post?.path, `${BASE}/users`);
  assert.deepEqual(post?.body, {
    login_name: "hasan.foroughi",
    personal_name: "Hasan Foroughi",
    password: "Passw0rd",
    email: "hasan@example.com",
    office_phone: "",
    calendar_resource_id: "",
    // The empty choice means "let the server apply the default profile" (p. 74).
    global_profile_id: null,
    modules: ["enterprise"],
    resource_all_access: false,
  });
  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}/users`),
    true,
  );
  // The credential is never left in the rendered panel.
  assert.doesNotMatch(host.innerHTML, /Passw0rd/);
});

test("a weak or mistyped password never reaches the network", async () => {
  const stub = mountTransport(
    {},
    {
      overrides: {
        password_policy: { enabled: true, login_name_max_length: 255, resource_node_max: 5 },
      },
    },
  );
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-action]"], { dataset: { adminAction: "new-user" } }));
  // p. 59: the panel states which regime is in force.
  assert.match(host.innerHTML, /At least 8 characters, with one letter and one digit \(p\. 59\)/);
  const posts = (): number => stub.calls.filter((call) => call.method === "POST").length;
  const before = posts();

  fire("input", element([], { name: "admin-user-login", value: "hasan foroughi" }));
  fire("input", element([], { name: "admin-user-name", value: "Hasan" }));
  fire("input", element([], { name: "admin-user-password", value: "Passw0rd" }));
  fire("input", element([], { name: "admin-user-password-confirm", value: "Passw0rd" }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.equal(posts(), before);
  assert.match(host.innerHTML, /login name is 1-255 characters/);

  fire("input", element([], { name: "admin-user-login", value: "hasan.foroughi" }));
  fire("input", element([], { name: "admin-user-password", value: "abcdefgh" }));
  fire("input", element([], { name: "admin-user-password-confirm", value: "abcdefgh" }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.equal(posts(), before);
  assert.match(host.innerHTML, /password does not match the rule set in Admin Preferences/);

  // p. 73: the Add dialog asks for the same password twice.
  fire("input", element([], { name: "admin-user-password", value: "Passw0rd" }));
  fire("input", element([], { name: "admin-user-password-confirm", value: "Passw0rd!" }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.equal(posts(), before);
  assert.match(host.innerHTML, /two passwords do not match/);

  // p. 59: more than five resource nodes are refused here as well as by the store.
  fire("input", element([], { name: "admin-user-password-confirm", value: "Passw0rd" }));
  fire("input", element([], { name: "admin-user-nodes", value: "a, b, c, d, e, f" }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.equal(posts(), before);
  assert.match(host.innerHTML, /up to five resource nodes/);
});

test("saving an account writes module access and the profile separately", async () => {
  const stub = mountTransport();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-user]"], { dataset: { adminUser: "usr-1" } }));
  // p. 59: the login name identifies the account, so the field is read-only.
  assert.match(host.innerHTML, /name="admin-user-login"[^>]*readonly/);

  fire("input", element([], { name: "admin-user-name", value: "Renamed QA" }));
  fire("change", element([], { dataset: { adminUserModule: "enterprise" }, checked: true }));
  fire("change", element([], { name: "admin-user-profile", value: "sp-resource-manager" }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();

  assert.deepEqual(
    stub.calls
      .filter((call) => call.method !== "GET")
      .map((call) => `${call.method} ${call.path}`),
    [`PUT ${BASE}/users/usr-1`, `PUT ${BASE}/users/usr-1/modules`, `PUT ${BASE}/users/usr-1/profiles`],
  );
  const account = stub.calls.find((call) => call.path === `${BASE}/users/usr-1`);
  assert.deepEqual((account?.body as Record<string, unknown>)?.personal_name, "Renamed QA");
  assert.deepEqual((account?.body as Record<string, unknown>)?.expected_revision, 1);
  assert.deepEqual(
    (stub.calls.find((call) => call.path.endsWith("/modules"))?.body as Record<string, unknown>)
      ?.modules,
    ["engineering", "enterprise"],
  );
  assert.deepEqual(
    stub.calls.find((call) => call.path.endsWith("/profiles"))?.body,
    { scope: "global", profile_id: "sp-resource-manager", project_id: "", remove: false },
  );
});

test("an untouched form writes nothing, so no spurious revision bump is stored", async () => {
  const stub = mountTransport();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-user]"], { dataset: { adminUser: "usr-1" } }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  // The account write still happens (it carries the revision), but neither the
  // module nor the profile endpoint is called when nothing moved.
  assert.deepEqual(
    stub.calls
      .filter((call) => call.method !== "GET")
      .map((call) => call.path.replace(`${BASE}/users/usr-1`, "account")),
    ["account"],
  );
});

test("the Password button changes the credential and then forgets it", async () => {
  const stub = mountTransport();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-user]"], { dataset: { adminUser: "usr-1" } }));
  fire("input", element([], { name: "admin-user-password", value: "NewPass1" }));
  fire("input", element([], { name: "admin-user-password-confirm", value: "NewPass1" }));
  fire(
    "click",
    element(["[data-admin-user-password]"], { dataset: { adminUserPassword: "usr-1" } }),
  );
  await tick();

  const call = stub.calls.find((item) => item.path.endsWith("/password"));
  assert.deepEqual(call?.body, { password: "NewPass1" });
  // p. 75: the new password is never echoed back into the panel.
  assert.doesNotMatch(host.innerHTML, /NewPass1/);
  assert.match(host.innerHTML, /data-admin-notice[^]*Password changed/);

  // An empty field is not sent: the button refuses instead of clearing a password.
  fire(
    "click",
    element(["[data-admin-user-password]"], { dataset: { adminUserPassword: "usr-1" } }),
  );
  await tick();
  assert.equal(stub.calls.filter((item) => item.path.endsWith("/password")).length, 1);
});

test("a stale account revision reloads the directory instead of saving twice", async () => {
  const stub = mountTransport({}, { failure: { code: "USER_REVISION_CONFLICT", on: "PUT/usr-1" } });
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  fire("click", element(["[data-admin-user]"], { dataset: { adminUser: "usr-1" } }));
  fire("input", element([], { name: "admin-user-name", value: "Too Late" }));
  const putsBefore = stub.calls.filter((call) => call.method === "PUT").length;
  const readsBefore = stub.calls.filter((call) => call.method === "GET").length;
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.equal(stub.calls.filter((call) => call.method === "PUT").length, putsBefore + 1);
  assert.match(host.innerHTML, /Someone saved this account first/);
  // The panel re-read the directory, so the next save carries the stored revision.
  assert.equal(stub.calls.filter((call) => call.method === "GET").length > readsBefore, true);
  assert.match(host.innerHTML, /data-admin-user-meta>Revision 1/);
});

test("the owner account is listed but no control can touch it", async () => {
  const stub = mountTransport(
    {},
    {
      overrides: {
        users: [
          directoryUserRow({
            user_id: "GLOBAL_ADMIN",
            login_name: "GLOBAL_ADMIN",
            personal_name: "Product Owner",
            protected: true,
            roles: ["owner"],
            module_access: { engineering: true, enterprise: true },
          }),
        ],
        current_user_id: "usr-1",
      },
    },
  );
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");

  assert.match(host.innerHTML, /data-admin-user="GLOBAL_ADMIN"/);
  assert.match(host.innerHTML, /<span>owner<\/span>/);
  assert.match(host.innerHTML, /data-admin-user-protected/);
  assert.match(
    host.innerHTML,
    /platform owner[^<]*account is not managed from this window/,
  );
  // The whole dialog is locked: password, email, status, modules and profile stay as
  // the product owner left them.
  assert.match(host.innerHTML, /type="submit" disabled>Save user/);
  assert.match(host.innerHTML, /data-admin-user-password="GLOBAL_ADMIN" disabled/);
  assert.match(host.innerHTML, /data-admin-user-delete="GLOBAL_ADMIN" disabled/);
  assert.match(host.innerHTML, /data-admin-user-module="engineering"[^>]*disabled/);

  // Even a scripted interaction cannot put a write through.
  fire(
    "click",
    element(["[data-admin-user-delete]"], { dataset: { adminUserDelete: "GLOBAL_ADMIN" } }),
  );
  fire(
    "click",
    element(["[data-admin-user-password]"], { dataset: { adminUserPassword: "GLOBAL_ADMIN" } }),
  );
  fire("change", element([], { dataset: { adminUserModule: "enterprise" }, checked: false }));
  fire("submit", element(["[data-admin-user-form]"]));
  await tick();
  assert.deepEqual(
    stub.calls.filter((call) => call.method !== "GET").map((call) => call.method),
    [],
  );
});

test("deleting an account is offered for others and refused for the signed-in user", async () => {
  const stub = mountTransport();
  const { host, fire, click, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  // The row is the signed-in account (current_user_id is usr-1), so Remove is inert.
  assert.match(host.innerHTML, /data-admin-user-delete="usr-1" disabled/);
  fire("click", element(["[data-admin-user-delete]"], { dataset: { adminUserDelete: "usr-1" } }));
  await tick();
  assert.equal(
    stub.calls.some((call) => call.method === "DELETE"),
    false,
  );

  // Another account is removable, and the list is re-read afterwards (p. 76).
  const other = mountTransport(
    {},
    {
      overrides: {
        users: [directoryUserRow({ user_id: "usr-2", login_name: "other.user" })],
        current_user_id: "usr-1",
      },
    },
  );
  const second = mountHost();
  mountWorkspaceAdministrationPage(second.host, {
    transport: other.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  second.click("users");
  second.fire(
    "click",
    second.element(["[data-admin-user-delete]"], { dataset: { adminUserDelete: "usr-2" } }),
  );
  await tick();
  const del = other.calls.find((call) => call.method === "DELETE");
  assert.equal(del?.path, `${BASE}/users/usr-2`);
  assert.match(second.host.innerHTML, /User other\.user removed/);
});

test("filters reload the directory through the documented query", async () => {
  const stub = mountTransport();
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");

  fire("change", element([], { name: "admin-user-search", value: "foroughi" }));
  fire("change", element([], { name: "admin-user-status", value: "inactive" }));
  fire("change", element([], { name: "admin-user-module-filter", value: "enterprise" }));
  await tick();
  assert.match(host.innerHTML, /name="admin-user-search" value="foroughi"/);
  const queries = stub.calls
    .filter((call) => call.method === "GET" && call.path.startsWith(`${BASE}/users?`))
    .map((call) => call.path);
  assert.equal(queries.includes(`${BASE}/users?q=foroughi`), true);
  assert.equal(queries.includes(`${BASE}/users?q=foroughi&status=inactive`), true);
  assert.equal(
    queries.includes(`${BASE}/users?q=foroughi&status=inactive&module=enterprise`),
    true,
  );
});

test("a viewer sees the directory without any write control", async () => {
  const stub = mountTransport({}, { overrides: { can_edit_users: false } });
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");

  assert.match(host.innerHTML, /data-admin-user="usr-1"/);
  assert.match(host.innerHTML, /data-admin-action="new-user" disabled/);
  assert.match(host.innerHTML, /type="submit" disabled>Save user/);
  assert.match(host.innerHTML, /data-admin-user-module="engineering"[^>]*disabled/);
  assert.match(host.innerHTML, /name="admin-user-name"[^>]*disabled/);
  fire("submit", element(["[data-admin-user-form]"]));
  fire("click", element(["[data-admin-user-delete]"], { dataset: { adminUserDelete: "usr-1" } }));
  fire(
    "click",
    element(["[data-admin-user-password]"], { dataset: { adminUserPassword: "usr-1" } }),
  );
  await tick();
  assert.deepEqual(
    stub.calls.filter((call) => call.method !== "GET").map((call) => call.method),
    [],
  );
});

test("the users tab reports a directory the runtime cannot serve", async () => {
  const stub = mountTransport({}, { unavailable: true });
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "fa",
    canAdmin: true,
  });
  await tick();
  click("users");
  assert.match(host.innerHTML, /data-admin-users-error/);
  assert.match(host.innerHTML, /فهرست کاربران در این محیط در دسترس نیست/);
});
