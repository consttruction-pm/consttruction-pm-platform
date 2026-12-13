import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  RESOURCE_DICTIONARY_API_VERSION,
  type ResourceDictionaryEntry,
} from "./resource-dictionary.js";
import {
  ADMIN_API_VERSION,
  CENTRAL_AUDIT_API_VERSION,
  PERIOD_API_VERSION,
  autoSelectedPrivileges,
  assignUserProfile,
  batchDraftError,
  chooseViewCurrency,
  convertAmount,
  createFinancialPeriod,
  createFinancialPeriodBatch,
  createUser,
  createSecurityProfile,
  deleteCategoryValue,
  deleteCurrency,
  deleteDictionary,
  deleteFinancialPeriod,
  deleteFinancialPeriods,
  deleteUser,
  deleteSecurityProfile,
  loadAdminCategoryGrid,
  loadCategoryTabs,
  loadCurrencies,
  loadDictionaries,
  loadFinancialPeriods,
  loadPermissionMatrix,
  loadPreferences,
  loadPrivilegeCatalogue,
  loadProjectAudit,
  loadSecurityProfiles,
  loadUdfDefinitions,
  loadUsers,
  loadUserProjectAccess,
  loginNameError,
  missingPrivilegePrerequisites,
  mountWorkspaceAdministrationPage,
  moveCategoryEntry,
  parseCategoryGrid,
  parseCategoryTabs,
  parseCurrency,
  parseDictionaryEntry,
  parseDictionaryList,
  parseDirectoryUser,
  parseFinancialPeriodBatch,
  parseFinancialPeriodDelete,
  parseFinancialPeriodList,
  parsePermissionMatrix,
  parsePreferences,
  parsePrivilegeCatalogue,
  parseSecurityPrivilege,
  parseSecurityProfile,
  parseSecurityProfilesView,
  parseUdfDefinitionList,
  parseUsersView,
  parseUserProjectAccess,
  passwordRuleError,
  passwordsMatch,
  periodFailure,
  projectAccessPath,
  projectAccessSummary,
  resourceModeOf,
  resourceNodeTree,
  renameWbsCategory,
  saveDictionary,
  saveCurrency,
  savePreferences,
  saveUdfDefinition,
  securityFailure,
  securityProfilesPath,
  setUserModules,
  setUserPassword,
  toggleResourceNode,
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

/** G57530-01 §6 pp. 52-53: one base row (rate 1.0) and its view currencies. */
function currencyBase(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    currency_id: "USD",
    name: "US Dollar",
    symbol: "$",
    exchange_rate: "1.0",
    is_base: true,
    decimal_separator: ".",
    thousands_separator: ",",
    decimal_places: 2,
    negative_format: "minus",
    revision: 4,
    updated_at: "2026-11-12T08:00:00+00:00",
    updated_by: "preview-admin",
    ...overrides,
  };
}

function currencyRow(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    currency_id: "EUR",
    name: "Euro",
    symbol: "€",
    exchange_rate: "0.75",
    is_base: false,
    decimal_separator: ".",
    thousands_separator: ",",
    decimal_places: 2,
    negative_format: "minus",
    revision: 1,
    updated_at: "2026-11-12T08:00:00+00:00",
    updated_by: "preview-admin",
    ...overrides,
  };
}

function currencyList(rows: Record<string, unknown>[]): Record<string, unknown> {
  return { contract_version: ADMIN_API_VERSION, currencies: rows };
}

/** The §6 p.52 example: base USD, view EUR at 0.75, so 10 displays as 7.5. */
function conversion(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    amount: "10",
    currency_id: "EUR",
    currency_name: "Euro",
    symbol: "€",
    exchange_rate: "0.75",
    is_base: false,
    decimal_places: 2,
    display_amount: "7.50",
    display_text: "€7.50",
    stored_amount: "13.3333333333",
    base_currency: "USD",
    view_currency: "EUR",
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

const february = {
  contract_version: PERIOD_API_VERSION,
  kind: "p6_financial_period",
  scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
  financial_period: {
    period_id: "2026-02",
    name: "February 2026",
    start_date: "2026-02-01",
    end_date: "2026-02-28",
    status: "OPEN",
  },
};

const periodListTwo = {
  contract_version: PERIOD_API_VERSION,
  financial_periods: [...periodList.financial_periods, february],
};

const periodBatchReply = {
  contract_version: PERIOD_API_VERSION,
  kind: "p6_financial_period_batch_create",
  scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
  batch: {
    batch_start: "2026-01-01",
    batch_end: "2026-02-28",
    interval: "MONTHS",
    every: 1,
    ends_on: "",
  },
  financial_periods: periodListTwo.financial_periods,
};

function periodDeleteReply(ids: string[]) {
  return {
    contract_version: PERIOD_API_VERSION,
    kind: "p6_financial_period_batch_delete",
    scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 3 },
    deleted_period_ids: ids,
  };
}

function refusal(code: string): ApiResult<unknown> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.p6.financial_period.refused", available_actions: [] },
  } as ApiResult<unknown>;
}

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

/**
 * One Project Access row, shaped as `security_profiles.py:project_access` returns it:
 * keyed on the OBS element, labelled by its responsible manager, citing p. 75 for the
 * Assign/Remove commands the row exists for.
 */
function projectAccessRow(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    obs_id: "obs-1",
    element: { obs_id: "obs-1", name: "Civil Division", code: "CIV", manager_user_id: "usr-2" },
    element_missing: false,
    responsible_manager: { user_id: "usr-2", personal_name: "Other User" },
    profile: {
      profile_id: "sp-project-1",
      name: "Project Editor",
      is_builtin: false,
      is_project_superuser: false,
    },
    governs_projects: [{ project_id: "P-1", name: "Tower A" }],
    page: 75,
    ...overrides,
  };
}

function projectAccessPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    contract_version: ADMIN_API_VERSION,
    user_id: "usr-1",
    rows: [projectAccessRow()],
    project_rows: [],
    access: {
      mode: "project-profiles",
      reason: "assigned-rows",
      help_page: 60,
      decision: "",
      all_projects: false,
      accessible_projects: ["P-1"],
      project_count: 1,
    },
    elements_without_a_row: [{ obs_id: "obs-2", name: "Building Division" }],
    global_profile_id: "sp-global-read-only",
    ...overrides,
  };
}

/** p. 77, step 4: the Assign dialog offers "an existing project security profile". */
function projectProfileRow(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    ...securityProfileRow,
    profile_id: "sp-project-1",
    scope: "project",
    name: "Project Editor",
    is_default: false,
    assigned_users: 1,
    ...overrides,
  };
}

/** The resource master the picker draws (p. 79): a root, a branch and a leaf. */
function resourceDictionaryPayload(
  rows?: Array<Record<string, unknown>>,
): Record<string, unknown> {
  return {
    contract_version: RESOURCE_DICTIONARY_API_VERSION,
    resources: (
      rows ?? [
        { resource_id: "R-ROOT", name: "Construction", resource_type: "labor", is_active: true, parent_resource_id: null },
        { resource_id: "R-BRANCH", name: "Civil Crew", resource_type: "labor", is_active: true, parent_resource_id: "R-ROOT" },
        { resource_id: "R-LEAF", name: "Carpenters", resource_type: "labor", is_active: true, parent_resource_id: "R-BRANCH" },
        { resource_id: "R-ORPHAN", name: "Retired Crew", resource_type: "nonlabor", is_active: true, parent_resource_id: "R-GONE" },
      ]
    ).map((resource) => ({
      contract_version: RESOURCE_DICTIONARY_API_VERSION,
      kind: "p6_resource",
      scope: { tenant_id: "T-1", project_id: "P-1" },
      resource,
    })),
  };
}

type UsersStub = {
  overrides?: Record<string, unknown>;
  failure?: { code: string; on: string };
  /** Stands in for a runtime whose migrations stop before step 32. */
  unavailable?: boolean;
  /** Overrides for the Project Access tab of the selected account (pp. 59, 75). */
  access?: Record<string, unknown>;
  /** A runtime whose users routes answer the tab with a foreign contract. */
  accessUnavailable?: boolean;
  /** Resource rows behind the picker; `null` stands in for no dictionary at all. */
  resources?: Array<Record<string, unknown>> | null;
  /** Project-scope profiles the Assign select lists; unset keeps the old behaviour. */
  projectProfiles?: Array<Record<string, unknown>>;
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
  if (accountPath.endsWith("/project-access")) {
    if (state.accessUnavailable) {
      return { ok: true, data: { contract_version: "some-other-api.v9", rows: [] } };
    }
    return { ok: true, data: projectAccessPayload(state.access ?? {}) };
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
      // The rename writes the whole preferences row, so it carries the current
      // view currency instead of resetting amounts to the base (§6 p.52).
      view_currency: "EUR",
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
    parsePreferences(preferences({ view_currency: "EUR" })),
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
  periods: {
    list?: unknown;
    batch?: (call: Call) => ApiResult<unknown>;
    create?: (call: Call) => ApiResult<unknown>;
    del?: (call: Call) => ApiResult<unknown>;
  } = {},
): { transport: ApiTransport; calls: Call[] } {
  const stub = transport((call) => {
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.startsWith(`${BASE}/users`)) return usersStub(call, users);
    if (
      call.path.includes("security-profiles?scope=project") &&
      users.projectProfiles &&
      call.method === "GET"
    ) {
      return {
        ok: true,
        data: securityViewPayload({
          scope: "project",
          profiles: users.projectProfiles,
          assigned_profile_ids: [],
          effective_privileges: [],
        }),
      };
    }
    if (call.path.endsWith("/p6/resources")) {
      if (users.resources === null) {
        return {
          ok: false,
          error: {
            code: "RESOURCE_DIRECTORY_UNAVAILABLE",
            retryable: false,
            message_key: "error.admin.unavailable",
            available_actions: [],
          },
        };
      }
      return { ok: true, data: resourceDictionaryPayload(users.resources) };
    }
    if (call.path.endsWith("/preferences/view-currency")) {
      return { ok: true, data: preferences({ view_currency: "EUR", revision: 2 }) };
    }
    if (call.path.includes("/currencies/convert")) {
      return { ok: true, data: conversion() };
    }
    if (call.path.endsWith("/currencies")) {
      if (call.method === "POST") return { ok: true, data: currencyRow() };
      return { ok: true, data: currencyList([currencyBase(), currencyRow()]) };
    }
    if (call.path.includes("/currencies/")) {
      if (call.method === "DELETE") {
        return {
          ok: true,
          data: { deleted: true, currency_id: "EUR", cleared_view_currency: true },
        };
      }
      return { ok: true, data: currencyRow() };
    }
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
    if (call.path.includes("/p6/financial-periods")) {
      if (call.path.endsWith("/batch-create")) {
        return periods.batch ? periods.batch(call) : { ok: true, data: periodBatchReply };
      }
      if (call.method === "DELETE") {
        if (periods.del) return periods.del(call);
        const tail = call.path.split("/p6/financial-periods")[1].replace("/", "");
        return { ok: true, data: periodDeleteReply(tail ? [tail] : ["2026-01", "2026-02"]) };
      }
      if (call.method === "POST") {
        return periods.create
          ? periods.create(call)
          : { ok: true, data: periods.list ?? periodList };
      }
      return { ok: true, data: periods.list ?? periodList };
    }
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
    resourceMode: "none",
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
    // `assign_user_profile` takes exactly one of project_id and obs_id; a global row
    // sends neither, so the element field travels empty rather than absent.
    obs_id: "",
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
    { scope: "global", profile_id: "sp-resource-manager", project_id: "", obs_id: "", remove: false },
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

const httpError = (code: string): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable: false, message_key: "error.not_found", available_actions: [] },
});

test("the currency table reads a base row and its view currencies, and fails closed", async () => {
  const stub = transport(() => ({
    ok: true,
    data: currencyList([currencyBase(), currencyRow({ negative_format: "parentheses" })]),
  }));
  const loaded = await loadCurrencies(stub.transport, context);
  assert.equal(loaded.ok, true);
  if (loaded.ok) {
    assert.deepEqual(
      loaded.data.map((row) => [
        row.currencyId,
        row.isBase,
        row.exchangeRate,
        row.decimalPlaces,
        row.negativeFormat,
        row.revision,
      ]),
      [
        ["USD", true, "1.0", 2, "minus", 4],
        ["EUR", false, "0.75", 2, "parentheses", 1],
      ],
    );
  }
  assert.deepEqual(
    stub.calls.map((call) => [call.method, call.path]),
    [["GET", `${BASE}/currencies`]],
  );

  // A row that repeats an ID cannot be addressed for a revision write.
  const duplicated = await loadCurrencies(
    transport(() => ({ ok: true, data: currencyList([currencyRow(), currencyRow()]) })).transport,
    context,
  );
  assert.equal(duplicated.ok, false);
  if (!duplicated.ok) assert.equal(duplicated.error.code, "INVALID_ADMIN_CURRENCY_LIST");

  // §6 stores the ID as three uppercase characters, so a table that answers with
  // anything else is a contract break rather than a row to display.
  assert.throws(() => parseCurrency(currencyRow({ currency_id: "eur" })), /INVALID_ADMIN_CURRENCY_LIST/);
  assert.throws(() => parseCurrency(currencyRow({ decimal_places: 9 })), /INVALID_ADMIN_CURRENCY_LIST/);
  assert.throws(() => parseCurrency(currencyRow({ is_base: "true" })), /INVALID_ADMIN_CURRENCY_LIST/);
});

test("currency writes create by POST, re-key the base row by PATCH and delete with its revision", async () => {
  const draft = {
    currencyId: "aed",
    name: "UAE Dirham",
    symbol: "AED",
    exchangeRate: "0.92",
    isBase: false,
    decimalSeparator: ",",
    thousandsSeparator: " ",
    decimalPlaces: 3,
    negativeFormat: "trailing_minus" as const,
  };

  const created = transport((call) => {
    assert.equal(call.method, "POST");
    assert.equal(call.path, `${BASE}/currencies`);
    // The ID is normalised where it is read back, but the separators keep their
    // meaning: " " is the thousands separator §6 offers, not an accidental space.
    assert.deepEqual(call.body, {
      currency_id: "aed",
      name: "UAE Dirham",
      symbol: "AED",
      exchange_rate: "0.92",
      is_base: false,
      decimal_separator: ",",
      thousands_separator: " ",
      decimal_places: 3,
      negative_format: "trailing_minus",
    });
    assert.match(call.idempotencyKey ?? "", /^admin-cur-/);
    return {
      ok: true,
      data: currencyRow({
        currency_id: "AED",
        name: "UAE Dirham",
        symbol: "AED",
        exchange_rate: "0.92",
        decimal_separator: ",",
        thousands_separator: " ",
        decimal_places: 3,
        negative_format: "trailing_minus",
      }),
    };
  });

  const saved = await saveCurrency(created.transport, context, draft, {
    idempotencyKey: "admin-cur-test",
  });
  assert.equal(saved.ok, true);

  // p. 53 changes the base currency by reconfiguring its row, so the write
  // addresses the ID the row holds today and may store a new one.
  const rekeyed = transport((call) => {
    assert.equal(call.method, "PATCH");
    assert.equal(call.path, `${BASE}/currencies/USD`);
    const body = call.body as Record<string, unknown>;
    assert.equal(body.currency_id, "IRR");
    assert.equal(body.is_base, true);
    assert.equal(body.expected_revision, 4);
    return { ok: true, data: currencyBase({ currency_id: "IRR", revision: 5 }) };
  });
  const updated = await saveCurrency(
    rekeyed.transport,
    context,
    { ...draft, currencyId: "IRR", exchangeRate: "1", isBase: true },
    { currentCurrencyId: "USD", expectedRevision: 4 },
  );
  assert.equal(updated.ok, true);
  if (updated.ok) assert.equal(updated.data.currencyId, "IRR");

  const removed = transport((call) => {
    assert.equal(call.method, "DELETE");
    assert.equal(call.path, `${BASE}/currencies/EUR`);
    assert.deepEqual(call.body, { expected_revision: 1 });
    return {
      ok: true,
      data: { deleted: true, currency_id: "EUR", cleared_view_currency: true },
    };
  });
  const row = parseCurrency(currencyRow());
  const deleted = await deleteCurrency(removed.transport, context, row);
  assert.equal(deleted.ok, true);
  if (deleted.ok) {
    assert.deepEqual(deleted.data, {
      deleted: true,
      currencyId: "EUR",
      clearedViewCurrency: true,
    });
  }

  // A reply that does not confirm the deletion is not reported as a success.
  const unconfirmed = await deleteCurrency(
    transport(() => ({ ok: true, data: { currency_id: "EUR" } })).transport,
    context,
    row,
  );
  assert.equal(unconfirmed.ok, false);
  if (!unconfirmed.ok) assert.equal(unconfirmed.error.code, "INVALID_ADMIN_CURRENCY_DELETE");
});

test("the display currency saves through preferences and the amount check reads both directions", async () => {
  const stub = transport((call) => {
    assert.equal(call.method, "PUT");
    assert.equal(call.path, `${BASE}/preferences/view-currency`);
    assert.deepEqual(call.body, { currency_id: "EUR", expected_revision: 1 });
    return { ok: true, data: preferences({ view_currency: "EUR", revision: 2 }) };
  });
  const chosen = await chooseViewCurrency(
    stub.transport,
    context,
    parsePreferences(preferences()),
    "EUR",
  );
  assert.equal(chosen.ok, true);
  if (chosen.ok) assert.equal(chosen.data.viewCurrency, "EUR");

  const convert = transport((call) => {
    assert.equal(call.method, "GET");
    assert.equal(call.path, `${BASE}/currencies/convert?amount=10`);
    return { ok: true, data: conversion() };
  });
  const viewed = await convertAmount(convert.transport, context, "10");
  assert.equal(viewed.ok, true);
  if (viewed.ok) {
    // p. 52's rule read both ways: 10 base displays as 7.50, and 10 entered in
    // the view currency stores as its base equivalent.
    assert.deepEqual(
      [viewed.data.displayText, viewed.data.storedAmount, viewed.data.baseCurrency, viewed.data.viewCurrency],
      ["€7.50", "13.3333333333", "USD", "EUR"],
    );
  }

  assert.equal(
    (
      await convertAmount(
        transport(() => ({ ok: true, data: { contract_version: ADMIN_API_VERSION } })).transport,
        context,
        "10",
      )
    ).ok,
    false,
  );
});

test("the currencies tab offers the base row for reconfiguring and view rows for editing", async () => {
  const stub = mountTransport();
  const { host, click, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "currencies",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-tab="currencies"/);
  assert.match(host.innerHTML, /data-admin-currency-row data-currency="USD" data-base="1"/);
  assert.match(host.innerHTML, /data-admin-currency-row data-currency="EUR" data-base=""/);
  // The base row has no delete control and is labelled the way p. 53 describes it.
  assert.match(host.innerHTML, /data-admin-currency-edit="USD">Reconfigure</);
  assert.doesNotMatch(host.innerHTML, /data-admin-currency-delete="USD"/);
  assert.match(host.innerHTML, /data-admin-currency-delete="EUR">Delete</);
  assert.match(host.innerHTML, /data-admin-action="new-currency"/);
  // The stored preference is the base, so the empty choice is the only one that
  // reads as the display currency.
  assert.match(host.innerHTML, /<option value="">Base currency \(USD\)<\/option>/);
  assert.match(host.innerHTML, /<option value="EUR" >EUR — Euro<\/option>/);
  // The conversion preview is read with the table so the numbers shown are the
  // server's arithmetic, not a client-side guess.
  assert.equal(
    stub.calls.some((call) => call.path.startsWith(`${BASE}/currencies/convert`)),
    true,
  );
  assert.match(host.innerHTML, /data-admin-currency-conversion/);
  assert.match(
    host.innerHTML,
    /10 USD displays as €7\.50\. An amount entered as 10 EUR stores as 13\.3333333333 USD\./,
  );

  // Reconfiguring fills the dialog from the stored row, including the appearance
  // fields, and the base box stays what the guide calls it.
  clickAttr("[data-admin-currency-edit]", { adminCurrencyEdit: "USD" });
  assert.match(host.innerHTML, /data-admin-currency-form/);
  assert.match(host.innerHTML, /<input name="admin-cur-id" maxlength="3" value="USD"/);
  assert.match(host.innerHTML, /<input type="checkbox" name="admin-cur-base" checked disabled/);
  assert.match(host.innerHTML, /Rate is always 1\.0/);
  assert.match(host.innerHTML, /type="submit"[^>]*>Save currency</);

  clickAttr("[data-admin-currency-cancel]", {});
  assert.doesNotMatch(host.innerHTML, /data-admin-currency-form/);

  click("preferences");
  assert.match(host.innerHTML, /data-admin-preferences-form/);
});

test("a viewer reads the currency table without any write control", async () => {
  const stub = mountTransport();
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "fa",
    canAdmin: false,
    initialTab: "currencies",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-currency-table/);
  assert.match(host.innerHTML, /<select name="admin-currency-view" disabled>/);
  assert.doesNotMatch(host.innerHTML, /data-admin-currency-edit=/);
  assert.doesNotMatch(host.innerHTML, /data-admin-currency-delete=/);
  assert.doesNotMatch(host.innerHTML, /data-admin-action="new-currency"/);
  assert.doesNotMatch(host.innerHTML, /ارز جدید/);
});

test("a runtime without the currency table says so instead of showing an empty register", async () => {
  const stub = transport((call) => {
    if (call.path === `${BASE}/currencies`) return httpError("HTTP_404");
    if (call.path.endsWith("/preferences")) return { ok: true, data: preferences() };
    if (call.path.endsWith("/permission-matrix")) return { ok: true, data: matrix };
    if (call.path.includes("/privileges")) return { ok: true, data: cataloguePayload };
    if (call.path.includes("/security-profiles")) return { ok: true, data: securityViewPayload({}) };
    if (call.path.includes("/categories")) return { ok: true, data: categoryTabsFixture };
    if (call.path.includes("/dictionaries")) return { ok: true, data: dictionaryList };
    if (call.path.includes("/audit")) return { ok: true, data: auditList };
    if (call.path.includes("/p6/udfs/")) return { ok: true, data: udfList };
    return { ok: true, data: periodList };
  });
  const { host } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "currencies",
  });
  await settled();

  assert.match(host.innerHTML, /data-admin-currency-error/);
  assert.match(host.innerHTML, /The currency table is not available \(HTTP_404\)/);
  // Preferences stay usable: the missing table is an optional read.
  assert.equal(stub.calls.some((call) => call.path === `${BASE}/preferences`), true);
});

test("saving a currency from the dialog posts the drafted row and reloads the table", async () => {
  const stub = mountTransport();
  const { host, fire, element, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "currencies",
  });
  await settled();

  clickAttr("[data-admin-action]", { adminAction: "new-currency" });
  assert.match(host.innerHTML, /type="submit"[^>]*>Add currency</);

  const fields: Record<string, string> = {
    "admin-cur-id": "irr",
    "admin-cur-name": "  Iranian Rial  ",
    "admin-cur-symbol": "﷼",
    "admin-cur-rate": "42000",
    "admin-cur-decimal-separator": ".",
    // A space is one of the thousands separators the dialog offers, so the write
    // must not trim it away.
    "admin-cur-thousands-separator": " ",
    "admin-cur-decimals": "0",
    "admin-cur-format": "parentheses",
  };
  const form = element(["[data-admin-currency-form]"], {
    querySelector: (selector: string) => {
      const name = /^\[name="(.+)"\]$/.exec(selector)?.[1] ?? "";
      return { value: fields[name] ?? "" };
    },
  });
  stub.calls.length = 0;
  fire("submit", form);
  await settled();

  const post = stub.calls.find((call) => call.method === "POST");
  assert.ok(post);
  assert.equal(post?.path, `${BASE}/currencies`);
  assert.deepEqual(post?.body, {
    currency_id: "IRR",
    name: "Iranian Rial",
    symbol: "﷼",
    exchange_rate: "42000",
    is_base: false,
    decimal_separator: ".",
    thousands_separator: " ",
    decimal_places: 0,
    negative_format: "parentheses",
  });
  // The dialog closes and the table is read again, so the row shown carries the
  // stored revision rather than the drafted one.
  assert.doesNotMatch(host.innerHTML, /data-admin-currency-form/);
  assert.equal(
    stub.calls.some((call) => call.method === "GET" && call.path === `${BASE}/currencies`),
    true,
  );
  assert.match(host.innerHTML, /EUR \(Euro\) saved\./);
});

test("choosing a display currency saves it and restates the preview amount in it", async () => {
  const stub = mountTransport();
  const { host, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "currencies",
  });
  await settled();
  stub.calls.length = 0;

  change(element([], { name: "admin-currency-view", value: "EUR" }));
  await settled();

  const put = stub.calls.find((call) => call.method === "PUT");
  assert.ok(put);
  assert.equal(put?.path, `${BASE}/preferences/view-currency`);
  assert.deepEqual(put?.body, { currency_id: "EUR", expected_revision: 1 });
  assert.match(host.innerHTML, /Amounts display in EUR\./);
  assert.equal(
    stub.calls.filter((call) => call.path.startsWith(`${BASE}/currencies/convert`)).length,
    1,
  );

  // An amount typed by the user is checked through the same server arithmetic.
  stub.calls.length = 0;
  change(element([], { name: "admin-currency-amount", value: "250" }));
  await settled();
  assert.equal(
    stub.calls.some((call) => call.path === `${BASE}/currencies/convert?amount=250`),
    true,
  );
});

test("deleting a view currency reports the display falling back to the base", async () => {
  const stub = mountTransport();
  const { host, clickAttr } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
    initialTab: "currencies",
  });
  await settled();
  stub.calls.length = 0;

  clickAttr("[data-admin-currency-delete]", { adminCurrencyDelete: "EUR" });
  await settled();

  const del = stub.calls.find((call) => call.method === "DELETE");
  assert.ok(del);
  assert.equal(del?.path, `${BASE}/currencies/EUR`);
  assert.deepEqual(del?.body, { expected_revision: 1 });
  assert.match(
    host.innerHTML,
    /Currency deleted; amounts display in the base currency again\./,
  );
});

test("the Project Access tab parses the stored rows and fails closed", async () => {
  const view = parseUserProjectAccess(projectAccessPayload());
  assert.equal(view.userId, "usr-1");
  assert.deepEqual(
    view.rows.map((row) => [row.obsId, row.elementName, row.managerName, row.profileName, row.page]),
    [["obs-1", "Civil Division", "Other User", "Project Editor", 75]],
  );
  assert.deepEqual(view.rows[0].projects, [{ projectId: "P-1", name: "Tower A" }]);
  assert.deepEqual(view.elementsWithoutRow, [{ obsId: "obs-2", name: "Building Division" }]);
  assert.equal(view.access.helpPage, 60);
  // The route is the one the tab reads, not a paraphrase of it.
  assert.equal(projectAccessPath(context, "usr-1"), `${BASE}/users/usr-1/project-access`);

  for (const bad of [
    { ...projectAccessPayload(), contract_version: "p6-administration-api.v2" },
    { ...projectAccessPayload(), rows: "none" },
    { ...projectAccessPayload(), project_rows: null },
    projectAccessPayload({ rows: [{ obs_id: " " }] }),
    projectAccessPayload({ rows: [{ obs_id: "obs-1", page: "75" }] }),
  ]) {
    assert.throws(() => parseUserProjectAccess(bad));
  }
  // A row outlives its element only in CUBI; the tab must be able to show that.
  const missing = parseUserProjectAccess(
    projectAccessPayload({ rows: [projectAccessRow({ element_missing: true })] }),
  );
  assert.equal(missing.rows[0].elementMissing, true);

  const stub = transport((call) =>
    call.path.endsWith("/project-access")
      ? { ok: true, data: { contract_version: "other", rows: [] } }
      : { ok: true, data: {} },
  );
  const read = await loadUserProjectAccess(stub.transport, context, "usr-1");
  assert.equal(read.ok, false);
  if (!read.ok) assert.equal(read.error.code, "INVALID_PROJECT_ACCESS");
  assert.deepEqual(stub.calls.map((call) => call.path), [
    `${BASE}/users/usr-1/project-access`,
  ]);
});

test("the summary sentence cites the page that decides it, or a decision id", () => {
  const assigned = projectAccessSummary({
    mode: "project-profiles",
    reason: "assigned-rows",
    helpPage: 60,
    decision: "",
    allProjects: false,
    accessibleProjects: ["P-1", "P-2"],
    projectCount: 2,
  });
  assert.equal(assigned.citation, "(p. 60)");
  assert.equal(
    assigned.en,
    "Project access follows the profiles listed below (2 projects).",
  );

  // p. 78's Note is the negative case: no profile, no project information.
  const none = projectAccessSummary({
    mode: "no-project-profile",
    reason: "no-assigned-row",
    helpPage: 78,
    decision: "",
    allProjects: false,
    accessibleProjects: [],
    projectCount: 0,
  });
  assert.equal(none.citation, "(p. 78)");
  assert.match(none.en, /cannot access project information/);

  // p. 61 / p. 78 for the Admin Superuser widening.
  const superuser = projectAccessSummary({
    mode: "all-projects",
    reason: "admin-superuser",
    helpPage: 78,
    decision: "",
    allProjects: true,
    accessibleProjects: ["P-1"],
    projectCount: 1,
  });
  assert.match(superuser.en, /Admin Superuser profile reaches all global information/);
  assert.equal(superuser.citation, "(p. 78)");

  // D-44: the owner's answer carries a decision because no page states it (p. 0).
  const owner = projectAccessSummary({
    mode: "all-projects",
    reason: "platform-owner",
    helpPage: 0,
    decision: "D-44",
    allProjects: true,
    accessibleProjects: ["P-1", "P-2"],
    projectCount: 2,
  });
  assert.equal(owner.citation, "(D-44)");
  assert.match(owner.en, /platform owner is not restricted by a project profile/);
});

test("the picker keeps p. 59's five nodes and p. 79's hierarchy", () => {
  // A sixth node is refused here rather than sent and bounced by the store.
  const full = ["R-1", "R-2", "R-3", "R-4", "R-5"];
  const sixth = toggleResourceNode(full, "R-6", 5);
  assert.deepEqual(sixth.nodes, full);
  assert.equal(sixth.refused, true);
  const fifth = toggleResourceNode(full.slice(0, 4), "R-5", 5);
  assert.deepEqual(fifth.nodes, full);
  assert.equal(fifth.refused, false);
  // Unticking is never capped, and the list stays sorted for a stable diff.
  assert.deepEqual(toggleResourceNode(full, "R-3", 5).nodes, ["R-1", "R-2", "R-4", "R-5"]);
  assert.deepEqual(toggleResourceNode(["b", "a"], "c", 5).nodes, ["a", "b", "c"]);

  const entries: ResourceDictionaryEntry[] = [
    { resourceId: "R-1", name: "Root", resourceType: "labor", parentResourceId: "", isActive: true },
    { resourceId: "R-2", name: "Branch", resourceType: "labor", parentResourceId: "R-1", isActive: true },
    { resourceId: "R-3", name: "Leaf", resourceType: "nonlabor", parentResourceId: "R-2", isActive: true },
    { resourceId: "R-4", name: "Detached", resourceType: "material", parentResourceId: "R-gone", isActive: true },
  ];
  // A parent that is not in the dictionary is treated as a root, so no node is hidden.
  assert.deepEqual(
    resourceNodeTree(entries).map((node) => [node.entry.resourceId, node.depth, node.descendants]),
    [["R-1", 0, 2], ["R-2", 1, 1], ["R-3", 2, 0], ["R-4", 0, 0]],
  );

  // p. 79's three modes come out of the two stored columns.
  assert.equal(resourceModeOf(true, []), "all");
  assert.equal(resourceModeOf(true, ["R-2"]), "all");
  assert.equal(resourceModeOf(false, ["R-2"]), "selected");
  assert.equal(resourceModeOf(false, []), "none");
});

test("the Project Access tab renders the rows and their two commands", async () => {
  const stub = mountTransport({}, { projectProfiles: [projectProfileRow()] });
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();

  assert.equal(
    stub.calls.some((call) => call.path === `${BASE}/users/usr-1/project-access`),
    true,
  );
  assert.match(
    host.innerHTML,
    /Project access follows the profiles listed below \(1 project\)\. \(p\. 60\)/,
  );
  assert.match(host.innerHTML, /data-admin-access-row="obs-1"/);
  assert.match(host.innerHTML, /Civil Division <code>CIV<\/code>/);
  assert.match(host.innerHTML, /Other User/);
  assert.match(host.innerHTML, /Project Editor/);
  assert.match(host.innerHTML, /data-admin-access-remove="obs-1"/);
  assert.match(host.innerHTML, /data-admin-access-assign\s*>Assign<\/button>/);
  // The element's own citation travels with the row (p. 75 for Assign/Remove).
  assert.match(host.innerHTML, /data-admin-access-row="obs-1"[\s\S]*?<code>p\. 75<\/code>/);
});

test("an account with no row is told what p. 78 makes of it", async () => {
  const stub = mountTransport(
    {},
    {
      projectProfiles: [projectProfileRow()],
      access: projectAccessPayload({
        rows: [],
        elements_without_a_row: [{ obs_id: "obs-2", name: "Building Division" }],
        access: {
          mode: "no-project-profile",
          reason: "no-assigned-row",
          help_page: 78,
          decision: "",
          all_projects: false,
          accessible_projects: [],
          project_count: 0,
        },
      }),
    },
  );
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();
  assert.match(
    host.innerHTML,
    /Without a project profile this account cannot access project information\. \(p\. 78\)/,
  );
  assert.match(host.innerHTML, /No project access row is assigned \(p\. 78\)/);
});

test("the owner account shows the exemption instead of controls (D-44)", async () => {
  const stub = mountTransport(
    {},
    {
      overrides: {
        users: [
          directoryUserRow({ user_id: "GLOBAL_ADMIN", login_name: "GLOBAL_ADMIN", protected: true }),
        ],
        current_user_id: "GLOBAL_ADMIN",
      },
      access: projectAccessPayload({
        user_id: "GLOBAL_ADMIN",
        rows: [],
        access: {
          mode: "all-projects",
          reason: "platform-owner",
          help_page: 0,
          decision: "D-44",
          all_projects: true,
          accessible_projects: ["P-1", "P-2"],
          project_count: 2,
        },
      }),
    },
  );
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();

  // The exemption is stated, and no filter control is offered for it to contradict.
  assert.match(host.innerHTML, /data-admin-access-owner/);
  assert.match(host.innerHTML, /exempt from project profiles, resource filters and menu limits \(D-44\)/);
  assert.doesNotMatch(host.innerHTML, /data-admin-access-table/);
  assert.doesNotMatch(host.innerHTML, /data-admin-access-assign/);
  assert.doesNotMatch(host.innerHTML, /data-admin-access-remove=/);
  assert.match(host.innerHTML, /data-admin-resource-owner/);
  // Every project still reads through the exemption, so nothing is refused in the panel.
  assert.match(host.innerHTML, /data-admin-access-summary[^>]*>The platform owner is not restricted[^<]*\(D-44\)/);
});

test("Assign writes the element row and Remove takes it off again", async () => {
  const stub = mountTransport({}, { projectProfiles: [projectProfileRow()] });
  const { host, click, clickAttr, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();

  clickAttr("[data-admin-access-assign]", { adminAccessAssign: "" });
  await settled();
  assert.match(host.innerHTML, /data-admin-access-assign-panel/);
  assert.match(host.innerHTML, /name="admin-project-access-profile"/);
  // The Assign list is the complement, not a demand that every element hold a row (p. 78).
  assert.match(host.innerHTML, /data-admin-access-element="obs-2"/);

  stub.calls.length = 0;
  clickAttr("[data-admin-access-element]", { adminAccessElement: "obs-2" });
  await settled();
  const put = stub.calls.find((call) => call.method === "PUT");
  assert.equal(put?.path, `${BASE}/users/usr-1/profiles`);
  assert.deepEqual(put?.body, {
    scope: "project",
    profile_id: "sp-project-1",
    project_id: "",
    obs_id: "obs-2",
    remove: false,
  });
  assert.match(host.innerHTML, /Project profile assigned to the OBS element \(p\. 77\)/);

  stub.calls.length = 0;
  clickAttr("[data-admin-access-remove]", { adminAccessRemove: "obs-1" });
  await settled();
  const removed = stub.calls.find((call) => call.method === "PUT");
  assert.deepEqual(removed?.body, {
    scope: "project",
    profile_id: "",
    project_id: "",
    obs_id: "obs-1",
    remove: true,
  });
  assert.match(
    host.innerHTML,
    /Project access for that OBS element was removed \(p\. 75\)/,
  );

  // A refusal on the element is reported, not swallowed.
  const refused = mountTransport(
    {},
    {
      failure: { on: "PUT/usr-1/profiles", code: "OBS_ELEMENT_NOT_FOUND" },
      projectProfiles: [projectProfileRow()],
    },
  );
  const second = mountHost();
  mountWorkspaceAdministrationPage(second.host, {
    transport: refused.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  second.click("users");
  await settled();
  second.clickAttr("[data-admin-access-assign]", { adminAccessAssign: "" });
  await settled();
  second.clickAttr("[data-admin-access-element]", { adminAccessElement: "obs-2" });
  await settled();
  assert.match(second.host.innerHTML, /That OBS element no longer exists \(p\. 60\)/);
  void fire;
  void element;
});

test("the resource picker offers p. 79's three modes and the hierarchy behind one", async () => {
  const stub = mountTransport(
    {},
    {
      overrides: { users: [directoryUserRow({ resource_nodes: ["R-BRANCH"] })] },
      projectProfiles: [projectProfileRow()],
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
  await settled();

  // The three modes are radio choices, and the stored pair reads back as one of them.
  assert.match(host.innerHTML, /name="admin-user-resource-mode" value="all"/);
  assert.match(host.innerHTML, /name="admin-user-resource-mode" value="none"/);
  assert.match(host.innerHTML, /name="admin-user-resource-mode" value="selected" checked/);
  assert.equal(
    stub.calls.some((call) => call.path === "/api/projects/P-1/p6/resources"),
    true,
  );
  // The branch is listed under its root and says how many children a tick carries (p. 79).
  assert.match(host.innerHTML, /data-admin-user-node="R-ROOT"/);
  assert.match(host.innerHTML, /data-admin-user-node="R-BRANCH" checked/);
  assert.match(host.innerHTML, /2 children \(p\. 79\)/);
  // A node outside the dictionary is kept and ticked, so a save cannot drop it quietly.
  assert.match(host.innerHTML, /data-admin-resource-count>1 \/ 5 nodes \(p\. 59/);

  // p. 59, step 4: switching to All Resources empties the node list, and No Resources
  // is the same pair with the flag cleared.
  fire("change", element([], { name: "admin-user-resource-mode", value: "all" }));
  await tick();
  assert.match(host.innerHTML, /value="all" checked/);
  assert.doesNotMatch(host.innerHTML, /data-admin-resource-tree/);
  fire("change", element([], { name: "admin-user-resource-mode", value: "none" }));
  await tick();
  assert.match(host.innerHTML, /value="none" checked/);

  fire("change", element([], { name: "admin-user-resource-mode", value: "selected" }));
  await tick();
  assert.match(host.innerHTML, /data-admin-resource-tree/);
});

test("a sixth resource node is refused in the panel before it can be saved", async () => {
  const five = ["R-1", "R-2", "R-3", "R-4", "R-5"];
  const stub = mountTransport(
    {},
    {
      overrides: { users: [directoryUserRow({ resource_nodes: five })] },
      resources: [
        ...five.map((id) => ({
          resource_id: id,
          name: `Node ${id}`,
          resource_type: "labor",
          is_active: true,
          parent_resource_id: null,
        })),
        { resource_id: "R-6", name: "Node R-6", resource_type: "labor", is_active: true, parent_resource_id: null },
      ],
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
  await settled();

  assert.match(host.innerHTML, /data-admin-resource-count>5 \/ 5 nodes/);
  fire("change", element([], { dataset: { adminUserNode: "R-6" }, checked: true }));
  await tick();
  // The panel says why, and the sixth node is not rendered as selected.
  assert.match(host.innerHTML, /Select up to five resource nodes for this user \(p\. 59\)/);
  assert.match(host.innerHTML, /data-admin-user-node="R-6"(?! checked)/);
  assert.doesNotMatch(host.innerHTML, /data-admin-user-node="R-6" checked/);

  fire("change", element([], { dataset: { adminUserNode: "R-1" }, checked: false }));
  await tick();
  assert.match(host.innerHTML, /data-admin-resource-count>4 \/ 5 nodes/);
  assert.doesNotMatch(host.innerHTML, /data-admin-user-node="R-1" checked/);
});

test("an Admin Superuser is told the resource settings are ignored (p. 79)", async () => {
  const stub = mountTransport(
    {},
    {
      access: projectAccessPayload({
        rows: [],
        access: {
          mode: "all-projects",
          reason: "admin-superuser",
          help_page: 78,
          decision: "",
          all_projects: true,
          accessible_projects: ["P-1", "P-2"],
          project_count: 2,
        },
      }),
    },
  );
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();
  assert.match(host.innerHTML, /data-admin-resource-superuser/);
  assert.match(
    host.innerHTML,
    /An Admin Superuser is always granted All Resources; these settings are ignored \(p\. 79\)/,
  );
  assert.match(
    host.innerHTML,
    /The Admin Superuser profile reaches all global information and all projects\. \(p\. 78\)/,
  );
});

test("Resource nodes opens the picker before a node is ticked (p. 79)", async () => {
  const stub = mountTransport({}, { projectProfiles: [projectProfileRow()] });
  const { host, click, fire, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();
  // The stored pair reads as No Resources, so that is the mode shown (p. 79).
  assert.match(host.innerHTML, /value="none" checked/);
  assert.doesNotMatch(host.innerHTML, /data-admin-resource-tree/);

  fire("change", element([], { name: "admin-user-resource-mode", value: "selected" }));
  await tick();
  // The picker opens on the hierarchy with nothing chosen yet, which is the screen
  // p. 59, step 4 describes before the operator has picked any of the five nodes.
  assert.match(host.innerHTML, /data-admin-resource-tree/);
  assert.match(host.innerHTML, /data-admin-resource-count>0 \/ 5 nodes/);
  assert.match(host.innerHTML, /data-admin-user-node="R-ROOT"  >/);
});

test("a directory without the tab still renders the users window", async () => {
  const stub = mountTransport({}, { accessUnavailable: true });
  const { host, click } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  await tick();
  click("users");
  await settled();
  // Fails closed with the code, and the rest of the form is untouched.
  assert.match(host.innerHTML, /data-admin-access-summary[^>]*>Project access is not available in this workspace \(INVALID_PROJECT_ACCESS\)/);
  assert.match(host.innerHTML, /data-admin-user="usr-1"/);
  assert.match(host.innerHTML, /Module Access<\/h4>/);
});

// --------------------------------------------------------------------------- //
// Financial Periods dialog: G57530-01 Chapter 7, pp. 54-57.
// --------------------------------------------------------------------------- //

test("the batch client sends the dialog's cadence and reads back the created periods", async () => {
  const stub = transport((call) => {
    if (call.method === "POST") {
      assert.equal(call.path, `${PERIOD_BASE}/batch-create`);
      assert.deepEqual(call.body, {
        batch_start: "2026-01-01",
        batch_end: "2026-06-30",
        interval: "MONTHS",
        every: 2,
        ends_on: "",
      });
      return { ok: true, data: periodBatchReply };
    }
    return { ok: true, data: periodList };
  });
  const result = await createFinancialPeriodBatch(stub.transport, context, {
    batchStart: "2026-01-01",
    batchEnd: "2026-06-30",
    interval: "MONTHS",
    every: "2",
    endsOn: "",
  });
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(
    result.data.created.map((period) => period.periodId),
    ["2026-01", "2026-02"],
  );
  assert.equal(result.data.interval, "MONTHS");
  assert.equal(result.data.every, 1);

  // An empty count reaches the register as the dialog's own default of one.
  const defaults = transport((call) =>
    call.method === "POST" ? { ok: true, data: periodBatchReply } : { ok: true, data: periodList },
  );
  await createFinancialPeriodBatch(defaults.transport, context, {
    batchStart: "2026-01-01",
    batchEnd: "2026-02-28",
    interval: "MONTHS",
    every: "",
    endsOn: "",
  });
  assert.deepEqual((defaults.calls[0].body as Record<string, unknown>).every, 1);

  assert.throws(() => parseFinancialPeriodBatch({ ...periodBatchReply, kind: "other" }));
  assert.throws(() => parseFinancialPeriodBatch({ ...periodBatchReply, batch: { every: 0 } }));
  assert.throws(() =>
    parseFinancialPeriodBatch({ ...periodBatchReply, financial_periods: undefined }),
  );
});

test("the batch form refuses the shapes the documented dialog cannot produce", () => {
  const base = { batchStart: "2026-01-01", batchEnd: "2026-02-28", every: "1", endsOn: "" };
  // p. 56 step 5: months need no Period Ends On, because each period ends on the last
  // day of the month.
  assert.equal(batchDraftError({ ...base, interval: "MONTHS" }), null);
  assert.equal(
    batchDraftError({ ...base, interval: "WEEKS", endsOn: "friday" }),
    null,
  );
  assert.equal(batchDraftError({ ...base, interval: "WEEKS" }), "MISSING_PERIOD_ENDS_ON");
  assert.equal(
    batchDraftError({ ...base, interval: "WEEKS", endsOn: "april" }),
    "INVALID_PERIOD_ENDS_ON",
  );
  assert.equal(batchDraftError({ ...base, interval: "YEARS" }), "MISSING_PERIOD_ENDS_ON");
  assert.equal(
    batchDraftError({ ...base, interval: "YEARS", endsOn: "december" }),
    null,
  );
  assert.equal(batchDraftError({ ...base, batchStart: "", interval: "MONTHS" }), "INVALID_BATCH_START_DATE");
  assert.equal(
    batchDraftError({ ...base, batchEnd: "2025-12-31", interval: "MONTHS" }),
    "BATCH_END_BEFORE_BATCH_START",
  );
  assert.equal(
    batchDraftError({ ...base, interval: "DAYS" as "MONTHS" }),
    "INVALID_BATCH_INTERVAL",
  );
});

test("an invalid batch never reaches the register, and a delete answer has to name every row", async () => {
  const stub = transport(() => ({ ok: true, data: periodList }));
  const refused = await createFinancialPeriodBatch(stub.transport, context, {
    batchStart: "",
    batchEnd: "",
    interval: "MONTHS",
    every: "1",
    endsOn: "",
  });
  assert.equal(refused.ok, false);
  if (refused.ok) return;
  assert.equal(refused.error.code, "INVALID_BATCH_START_DATE");
  assert.deepEqual(stub.calls, []);

  const partial = transport((call) =>
    call.method === "DELETE"
      ? { ok: true, data: periodDeleteReply(["2026-01"]) }
      : { ok: true, data: periodList },
  );
  const short = await deleteFinancialPeriods(partial.transport, context, ["2026-01", "2026-02"]);
  assert.equal(short.ok, false);
  if (short.ok) return;
  assert.equal(short.error.code, "INVALID_FINANCIAL_PERIOD_DELETE");

  const one = transport(() => ({ ok: true, data: periodList.financial_periods[0] }));
  const single = await deleteFinancialPeriod(one.transport, context, "2026-01");
  assert.equal(single.ok, true);
  assert.equal(one.calls[0].method, "DELETE");
  assert.equal(one.calls[0].path, `${PERIOD_BASE}/2026-01`);
  assert.deepEqual(one.calls[0].body, {});
  assert.throws(() => parseFinancialPeriodDelete({ contract_version: "other" }));
  assert.throws(() =>
    parseFinancialPeriodDelete({ ...periodDeleteReply(["2026-01"]), deleted_period_ids: [1] }),
  );
});

test("every refusal the register can answer is worded from Chapter 7", () => {
  const say = (en: string): string => en;
  assert.match(periodFailure(say, "OVERLAPPING_FINANCIAL_PERIOD"), /cannot overlap existing financial period dates \(p\. 56\)/);
  assert.match(periodFailure(say, "IMMUTABLE_FINANCIAL_PERIOD"), /create a new one with the new dates \(p\. 56\)/);
  assert.match(periodFailure(say, "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"), /holds past period actual data for at least one project/);
  assert.match(periodFailure(say, "BATCH_RANGE_SHORTER_THAN_ONE_WEEK"), /at least one week in duration \(p\. 56\)/);
  assert.match(periodFailure(say, "INVALID_BATCH_INTERVAL_COUNT"), /one year long and carries no count \(p\. 56\)/);
  assert.match(periodFailure(say, "FINANCIAL_PERIOD_NOT_FOUND"), /no longer in the register \(p\. 57\)/);
  assert.match(periodFailure(say, "SOMETHING_NEW"), /refused this action \(SOMETHING_NEW\)/);
});

test("the Financial Periods tab renders the batch section, the rules and the delete controls", async () => {
  const { host, click, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport({}, {}, { list: periodListTwo }).transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  assert.match(host.innerHTML, /data-admin-batch-form/);
  assert.match(host.innerHTML, /Batch Create Financial Periods \(p\. 56\)/);
  assert.match(host.innerHTML, /data-admin-period-rules/);
  assert.match(host.innerHTML, /cannot overlap existing financial period dates \(p\. 56\)/);
  assert.match(host.innerHTML, /midnight and end at 11:59 PM \(p\. 56\)/);
  assert.match(host.innerHTML, /Add\/Edit\/Delete Financial Period Calendars/);
  assert.match(host.innerHTML, /data-admin-period-check="2026-01"/);
  assert.match(host.innerHTML, /data-admin-period-check="2026-02"/);
  assert.match(host.innerHTML, /data-admin-period-check-all/);
  assert.match(host.innerHTML, /data-admin-period-delete="2026-01"/);
  assert.match(host.innerHTML, /data-admin-period-count>2 periods/);
  // p. 57 acts on the checked rows, so no delete-selected button stands without one.
  assert.doesNotMatch(host.innerHTML, /data-admin-period-delete-selected"/);
  change(element(["[data-admin-period-check-all]"], { checked: true }));
  assert.match(host.innerHTML, /data-admin-period-delete-selected/);
  assert.match(host.innerHTML, /Delete 2 selected/);
  change(element(["[data-admin-period-check-all]"], { checked: false }));
  assert.doesNotMatch(host.innerHTML, /data-admin-period-delete-selected"/);
});

test("Period Ends On follows the chosen duration and Every Year carries no count (p. 56)", async () => {
  const { host, click, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport().transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  const pickInterval = (value: string): void => {
    change(element([], { name: "admin-batch-interval", value }));
  };

  // Weeks: the picker holds the weekdays of step 5.
  pickInterval("WEEKS");
  assert.match(host.innerHTML, /<option value="friday"/);
  assert.doesNotMatch(host.innerHTML, /<option value="december"/);
  assert.match(host.innerHTML, /name="admin-batch-every"[^>]*min="1"/);

  // Months: the field is disabled because each period ends on the last day (step 5).
  pickInterval("MONTHS");
  assert.match(host.innerHTML, /name="admin-batch-ends-on"[^>]*disabled/);
  assert.match(host.innerHTML, /last day of the month/);

  // Years: a month is expected and the count disappears with the option (step 4).
  pickInterval("YEARS");
  assert.match(host.innerHTML, /<option value="december"/);
  assert.match(host.innerHTML, /name="admin-batch-every"[^>]*disabled/);
  assert.match(host.innerHTML, /one year long \(p\. 56\)/);
});

test("a stored period keeps its id, dates and status, and only offers the name (pp. 56-57)", async () => {
  const posted: Record<string, unknown>[] = [];
  const { host, click, clickAttr, change, submit, element, fire } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: mountTransport({}, {}, {
      list: periodListTwo,
      create: (call) => {
        posted.push(call.body as Record<string, unknown>);
        return { ok: true, data: february };
      },
    }).transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  clickAttr("[data-admin-period-pick]", { adminPeriodPick: "2026-02" });
  assert.match(
    host.innerHTML,
    /Editing 2026-02: only the Period Name column is editable \(p\. 57\)/,
  );
  assert.match(host.innerHTML, /name="admin-period-id" value="2026-02"[^>]*disabled/);
  assert.match(host.innerHTML, /name="admin-period-start" type="date" value="2026-02-01"[^>]*disabled/);
  assert.match(host.innerHTML, /name="admin-period-end" type="date" value="2026-02-28"[^>]*disabled/);
  assert.match(host.innerHTML, /name="admin-period-status"[^>]*disabled/);
  assert.match(host.innerHTML, /name="admin-period-name" value="February 2026"/);
  assert.match(host.innerHTML, /Save name/);
  assert.match(host.innerHTML, /data-admin-period-new/);

  // Even a scripted change cannot move the frozen fields, so no write can carry them.
  fire("input", element([], { name: "admin-period-start", value: "2026-02-05" }));
  fire("input", element([], { name: "admin-period-end", value: "2026-03-04" }));
  fire("input", element([], { name: "admin-period-id", value: "2026-03" }));
  change(element([], { name: "admin-period-status", value: "CLOSED" }));
  assert.match(host.innerHTML, /name="admin-period-id" value="2026-02"/);
  assert.match(host.innerHTML, /value="2026-02-01"/);
  assert.match(host.innerHTML, /value="2026-02-28"/);
  assert.match(host.innerHTML, /<option value="OPEN" selected>OPEN<\/option>/);

  // p. 57 Tip: "Click on a period in the Period Name column to edit the name."
  // The input handler keeps the caret instead of re-rendering, so the proof is the
  // write itself: the new name travelling with the dates the register already holds.
  fire("input", element([], { name: "admin-period-name", value: "2 Fiscal Month" }));
  submit("[data-admin-period-form]");
  await settled();
  assert.deepEqual(posted, [
    {
      period_id: "2026-02",
      name: "2 Fiscal Month",
      start_date: "2026-02-01",
      end_date: "2026-02-28",
      status: "OPEN",
    },
  ]);
  assert.match(host.innerHTML, /Financial period renamed\./);

  clickAttr("[data-admin-period-new]", {});
  assert.match(host.innerHTML, /New financial period \(p\. 55\)/);
  assert.match(host.innerHTML, /name="admin-period-id" value=""[^>]*>/);
  assert.match(host.innerHTML, /Add period/);
});

test("Batch Create writes the cadence once and the list reads the register again", async () => {
  const stub = mountTransport({}, {}, {
    list: periodListTwo,
    batch: (call) => {
      assert.equal(call.path, `${PERIOD_BASE}/batch-create`);
      assert.deepEqual(call.body, {
        batch_start: "2026-01-01",
        batch_end: "2026-02-28",
        interval: "MONTHS",
        every: 1,
        ends_on: "",
      });
      return { ok: true, data: periodBatchReply };
    },
  });
  const { host, click, change, submit, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  const before = stub.calls.length;
  change(element([], { name: "admin-batch-start", value: "2026-01-01" }));
  change(element([], { name: "admin-batch-end", value: "2026-02-28" }));
  assert.equal(stub.calls.length, before);
  submit("[data-admin-batch-form]");
  await settled();

  assert.equal(stub.calls.filter((call) => call.path.endsWith("/batch-create")).length, 1);
  assert.match(host.innerHTML, /Financial periods created \(2\)/);
  // p. 56 step 6: the created periods are displayed in the list of financial periods.
  assert.equal(stub.calls.filter((call) => call.path === PERIOD_BASE).length >= 2, true);
});

test("a refused batch is answered with the guide's rule, not a code", async () => {
  const stub = mountTransport({}, {}, {
    list: periodListTwo,
    batch: () => refusal("OVERLAPPING_FINANCIAL_PERIOD"),
  });
  const { host, click, change, submit, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();
  change(element([], { name: "admin-batch-start", value: "2026-01-01" }));
  change(element([], { name: "admin-batch-end", value: "2026-01-31" }));
  submit("[data-admin-batch-form]");
  await settled();

  assert.match(
    host.innerHTML,
    /cannot overlap existing financial period dates \(p\. 56\)/,
  );
  assert.doesNotMatch(host.innerHTML, /Financial periods created/);
});

test("one delete takes the checked rows out in a single request, and actuals block it (p. 57)", async () => {
  const stub = mountTransport({}, {}, {
    list: periodListTwo,
    del: (call) => {
      assert.deepEqual(call.body, { period_ids: ["2026-01", "2026-02"] });
      return { ok: true, data: periodDeleteReply(["2026-01", "2026-02"]) };
    },
  });
  const { host, click, clickAttr, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  change(element(["[data-admin-period-check]"], { dataset: { adminPeriodCheck: "2026-01" }, checked: true }));
  change(element(["[data-admin-period-check]"], { dataset: { adminPeriodCheck: "2026-02" }, checked: true }));
  assert.match(host.innerHTML, /Delete 2 selected/);
  clickAttr("[data-admin-period-delete-selected]", {});
  await settled();

  assert.equal(stub.calls.filter((call) => call.method === "DELETE").length, 1);
  assert.match(host.innerHTML, /Financial periods deleted \(2\)/);

  // p. 57: a period that holds past period actuals is refused by name.
  const blocked = mountTransport({}, {}, {
    list: periodListTwo,
    del: () => refusal("FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"),
  });
  const second = mountHost();
  mountWorkspaceAdministrationPage(second.host, {
    transport: blocked.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  second.click("periods");
  await settled();
  second.clickAttr("[data-admin-period-delete]", { adminPeriodDelete: "2026-01" });
  await settled();
  assert.match(
    second.host.innerHTML,
    /holds past period actual data for at least one project, so it cannot be deleted \(p\. 57\)/,
  );
  // The row stays listed, because the refusal left the register as it stood.
  assert.match(second.host.innerHTML, /data-admin-period-delete="2026-01"/);
});

test("a period that disappears from the register is dropped from the selection", async () => {
  let listed = periodListTwo;
  const bodies: unknown[] = [];
  const stub = mountTransport({}, {}, {
    get list() {
      return listed;
    },
    // The register answers for whatever it is asked to remove, so a stale tick left in
    // the dialog's state would show up in the next body instead of hiding here.
    del: (call) => {
      const body = (call.body ?? {}) as { period_ids?: string[] };
      const tail = call.path.split("/p6/financial-periods")[1].replace("/", "");
      const ids = body.period_ids ?? (tail ? [tail] : []);
      bodies.push(ids);
      listed = {
        contract_version: PERIOD_API_VERSION,
        financial_periods: periodListTwo.financial_periods.filter(
          (row) => !ids.includes(row.financial_period.period_id),
        ),
      };
      if (tail) {
        const row = periodListTwo.financial_periods.find(
          (item) => item.financial_period.period_id === tail,
        );
        return { ok: true, data: row };
      }
      return { ok: true, data: periodDeleteReply(ids) };
    },
  });
  const { host, click, clickAttr, change, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  change(element(["[data-admin-period-check]"], { dataset: { adminPeriodCheck: "2026-01" }, checked: true }));
  change(element(["[data-admin-period-check]"], { dataset: { adminPeriodCheck: "2026-02" }, checked: true }));
  clickAttr("[data-admin-period-pick]", { adminPeriodPick: "2026-01" });
  assert.match(host.innerHTML, /Editing 2026-01/);
  clickAttr("[data-admin-period-delete]", { adminPeriodDelete: "2026-01" });
  await settled();

  assert.match(host.innerHTML, /data-admin-period-count>1 periods/);
  assert.doesNotMatch(host.innerHTML, /Editing 2026-01/);
  // The stale tick is gone, so only the surviving row can be selected again.
  assert.doesNotMatch(host.innerHTML, /data-admin-period-check="2026-01"/);
  assert.match(host.innerHTML, /data-admin-period-check="2026-02"[^>]*>/);
  assert.deepEqual(bodies, [["2026-01"]]);

  // The tick carried over from the deleted row is what a second Delete would send, so
  // the surviving selection has to be exactly the row the register still lists.
  clickAttr("[data-admin-period-delete-selected]", {});
  await settled();
  assert.deepEqual(bodies, [["2026-01"], ["2026-02"]]);
});

test("a batch the documented dialog cannot produce is stopped before the register (p. 56)", async () => {
  const sent: { path: string; body: unknown }[] = [];
  const stub = mountTransport({}, {}, {
    list: periodListTwo,
    batch: (call) => {
      sent.push({ path: call.path, body: call.body });
      return { ok: true, data: periodBatchReply };
    },
  });
  const { host, click, change, submit, element } = mountHost();
  mountWorkspaceAdministrationPage(host, {
    transport: stub.transport,
    context,
    locale: "en",
    canAdmin: true,
  });
  click("periods");
  await settled();

  // Step 5: a weekly batch has to name a weekday, and the dialog has not.
  change(element([], { name: "admin-batch-start", value: "2026-01-01" }));
  change(element([], { name: "admin-batch-end", value: "2026-03-31" }));
  change(element([], { name: "admin-batch-interval", value: "WEEKS" }));
  submit("[data-admin-batch-form]");
  await settled();
  assert.deepEqual(sent, []);
  assert.match(
    host.innerHTML,
    /Period Ends On needs a weekday for a weekly batch and a month for a yearly one \(p\. 56\)/,
  );

  // Step 3 names the two dates, so a range that closes before it opens is refused here;
  // how short a range has to be to hold no period is the register's arithmetic, not this
  // dialog's, and that refusal is answered by the next test.
  change(element([], { name: "admin-batch-interval", value: "MONTHS" }));
  change(element([], { name: "admin-batch-end", value: "2025-12-31" }));
  submit("[data-admin-batch-form]");
  await settled();
  assert.deepEqual(sent, []);
  assert.match(host.innerHTML, /Batch End Date falls before Batch Start Date \(p\. 56\)/);
});
