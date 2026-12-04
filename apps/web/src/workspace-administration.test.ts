import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  ADMIN_API_VERSION,
  CENTRAL_AUDIT_API_VERSION,
  PERIOD_API_VERSION,
  autoSelectedPrivileges,
  createFinancialPeriod,
  createSecurityProfile,
  deleteCategoryValue,
  deleteDictionary,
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
  missingPrivilegePrerequisites,
  mountWorkspaceAdministrationPage,
  moveCategoryEntry,
  parseCategoryGrid,
  parseCategoryTabs,
  parseDictionaryEntry,
  parseDictionaryList,
  parseFinancialPeriodList,
  parsePermissionMatrix,
  parsePreferences,
  parsePrivilegeCatalogue,
  parseSecurityPrivilege,
  parseSecurityProfile,
  parseSecurityProfilesView,
  parseUdfDefinitionList,
  renameWbsCategory,
  saveDictionary,
  savePreferences,
  saveUdfDefinition,
  securityFailure,
  securityProfilesPath,
  updateSecurityProfile,
  UDF_API_VERSION,
  UDF_REGISTRY_VERSION,
  type DictionaryDraft,
  type FinancialPeriodDraft,
  type SecurityProfileDraft,
  type SecurityPrivilege,
  type UdfDraft,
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
      expected_revision: 7,
    });
    return { ok: true, data: preferences({ currency: "EUR", revision: 8 }) };
  });

  const read = await loadPreferences(stub.transport, context);
  assert.equal(read.ok, true);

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
): { transport: ApiTransport; calls: Call[] } {
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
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
